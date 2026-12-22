"""Library database (Beda 2026-12-02: the database is the source of truth, CSVs are exported automatically).

One SQLite table per library CSV (db/migrations), values kept as TEXT exactly as in the file. Each table has two
internal columns: _ord (row position in the file) and _fmt (the row's own quoting / line ending when it differs
from the file). With the file style kept in csv_sync.format_json (BOM, line ending, quoting, last newline) an
export gives the CSV back byte for byte, so the build scripts and the plan thread keep reading and writing the
CSVs as today.

WHERE WRITES GO (D070, Beda 02-12 14:01 "write directly to the app database"): every library write goes to the
  database (app, tools/db_write.py, or upsert_row / insert_row / delete_row with an actor + note) and is audited; the
  CSVs are GENERATED, read-only exports (file attribute read-only) that the build scripts keep reading.
HOW THE DATABASE AND ITS CSV MEET (D171, laptop test 03-12: the CSVs travel in git, the database does not):
  same content on both sides             -> in sync (line endings are not a change: git on Windows checks the LF
                                            files out with CRLF)
  CSV changed, no database edit waiting  -> the CSV is taken in (a git pull, a fresh install), every row difference
                                            audited as 'csv-import'
  CSV went back to a content a database  -> 'csv_older': the database keeps its rows and writes the file again (a server
  export already replaced (csv_superseded)  redeploy restores the image's CSVs; a checkout over an uncommitted export).
                                            To undo a library edit, edit the database, do not revert the CSV.
  database changed, CSV not              -> the CSV is exported (sync_all = publish)
  both changed, different rows           -> 'conflict': nothing done; resolve_conflict keep='db' (file backed up, then
                                            regenerated) or keep='csv' (import, audited). Never chosen silently.
  CSV missing                            -> regenerated from the database (CSV_OWNED tables: a conflict)
  CSV_OWNED tables (app_runs) are files the app's own code appends to; same rule, not marked read-only.
Every row change writes audit_log. Before the app overwrites a real CSV the day's first version is copied to
98_Backup/<date>_app_db/ (CLAUDE.md backup rule).

Paths: database = env ATC_DB_PATH or 97_App/data/atc.db; CSVs = env ATC_LIBRARY_ROOT or config.json library_root.
Threads: open one connection per thread (connect() is cheap); writes in this process are serialized by a lock,
other processes by SQLite (BEGIN IMMEDIATE, busy timeout)."""
import codecs, collections, csv, datetime as dt, hashlib, io, json, os, re, shutil, sqlite3, threading, time

from .common import APP_DIR, DATA_DIR, load_config

DB_DIR = os.path.join(APP_DIR, 'db')
MIGRATIONS_DIR = os.path.join(DB_DIR, 'migrations')
DEFAULT_DB = os.path.join(DATA_DIR, 'atc.db')
_WRITE = threading.RLock()
CSV_OWNED = {'app_runs'}        # files the app's own code appends to; still imported (two-way)
DEFAULT_FORMAT = dict(bom=False, eol='\n', final_newline=True, quoting='minimal', header_fmt=None)  # D059: LF


class FormatError(ValueError):
    """The CSV cannot be stored exactly (header changed, bad quoting, ragged row, not UTF-8)."""


class ConflictError(RuntimeError):
    """The CSV and the database both changed since the last sync; Beda must choose (resolve_conflict)."""


# ---------------- paths, connection, migrations ----------------
def db_path():
    return os.environ.get('ATC_DB_PATH') or DEFAULT_DB


def library_root():
    return os.path.abspath(os.environ.get('ATC_LIBRARY_ROOT') or load_config()['library_root'])


def now_utc():
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds').replace('+00:00', 'Z')


def connect(path=None):
    """Open the database (WAL, foreign keys on). Autocommit mode: this module opens its own transactions."""
    path = path or db_path()
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    conn = sqlite3.connect(path, timeout=30, isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute('PRAGMA journal_mode=WAL')
    conn.execute('PRAGMA foreign_keys=ON')
    conn.execute('PRAGMA busy_timeout=30000')
    conn.execute('PRAGMA synchronous=NORMAL')
    return conn


def open_db(path=None):
    """connect() + migrate(): what the app calls once at startup (then sync_all)."""
    conn = connect(path)
    migrate(conn)
    return conn


def migrate(conn):
    """Apply pending db/migrations/NNNN_name.sql in order, each in one transaction. Returns the applied names."""
    conn.execute('CREATE TABLE IF NOT EXISTS schema_migrations (version INTEGER PRIMARY KEY, name TEXT NOT NULL, '
                 'sha256 TEXT NOT NULL, applied_at TEXT NOT NULL)')
    done = {r[0] for r in conn.execute('SELECT version FROM schema_migrations')}
    applied = []
    for name in sorted(os.listdir(MIGRATIONS_DIR)):
        m = re.fullmatch(r'(\d{4})_[A-Za-z0-9_\-]+\.sql', name)
        if not m or int(m.group(1)) in done:
            continue
        raw = read_bytes(os.path.join(MIGRATIONS_DIR, name))
        sha = hashlib.sha256(raw).hexdigest()
        # executescript commits a pending transaction first, so BEGIN / COMMIT live inside the script
        script = (f"BEGIN IMMEDIATE;\n{raw.decode('utf-8')}\n;\nINSERT INTO schema_migrations VALUES "
                  f"({int(m.group(1))}, '{name}', '{sha}', '{now_utc()}');\nCOMMIT;")
        with _WRITE:
            try:
                conn.executescript(script)
            except Exception:
                if conn.in_transaction:
                    conn.execute('ROLLBACK')
                raise
        applied.append(name)
    return applied


# ---------------- registry ----------------
def _spec(conn, r):
    cols = [c[1] for c in conn.execute(f'PRAGMA table_info({r["sql_table"]})') if not c[1].startswith('_')]
    return dict(id=r['table_id'], sql_table=r['sql_table'], csv_path=r['csv_path'], key_cols=json.loads(r['key_cols']),
                key_unique=bool(r['key_unique']), kind=r['kind'], columns=cols)


def tables(conn):
    """{table_id: dict(sql_table, csv_path, key_cols, key_unique, kind, columns)} in registry order."""
    return {r['table_id']: _spec(conn, r) for r in conn.execute('SELECT * FROM lib_tables ORDER BY rowid').fetchall()}


def _table(conn, table):
    r = conn.execute('SELECT * FROM lib_tables WHERE table_id=?', (table,)).fetchone()
    if r is None:
        raise KeyError(f'unknown table {table!r}')
    return _spec(conn, r)


def csv_abspath(t):
    return os.path.join(library_root(), *t['csv_path'].split('/'))


def _q(name):
    return '"' + name.replace('"', '""') + '"'


# ---------------- exact CSV read / write ----------------
_UNQUOTED = re.compile(r'[^,\r\n]*')


def parse_csv_text(text):
    """[(fields, quoted flags, line ending)] per record; keeps what csv.reader drops (which field was quoted, which
    line ending ended the record) so the file can be written back exactly."""
    recs, i, n = [], 0, len(text)
    while i < n:
        fields, quoted = [], []
        while True:
            if i < n and text[i] == '"':
                buf, i = [], i + 1
                while True:
                    j = text.find('"', i)
                    if j < 0:
                        raise FormatError(f'unclosed quote in record {len(recs) + 1}')
                    buf.append(text[i:j])
                    if text.startswith('""', j):
                        buf.append('"'); i = j + 2
                    else:
                        i = j + 1; break
                if i < n and text[i] not in ',\r\n':
                    raise FormatError(f'text after a closing quote in record {len(recs) + 1}')
                fields.append(''.join(buf)); quoted.append(True)
            else:
                m = _UNQUOTED.match(text, i)
                fields.append(m.group()); quoted.append(False); i = m.end()
            if i >= n:
                eol = ''; break
            if text[i] == ',':
                i += 1; continue
            eol = '\r\n' if text.startswith('\r\n', i) else text[i]
            i += len(eol); break
        recs.append((fields, quoted, eol))
    return recs


def _needs_quote(v, ncols):
    """csv.QUOTE_MINIMAL rule (what csv / pandas writers produce)."""
    return any(c in v for c in ',"\r\n') or (ncols == 1 and v == '')


def _default_q(values, quoting):
    return [True] * len(values) if quoting == 'all' else [_needs_quote(v, len(values)) for v in values]


def _detect_format(recs, bom):
    eols = collections.Counter(e for _, _, e in recs if e)
    n_all = sum(all(q) for _, q, _ in recs)
    n_min = sum(q == _default_q(f, 'minimal') for f, q, _ in recs)
    fmt = dict(bom=bom, eol=eols.most_common(1)[0][0] if eols else '\n', final_newline=recs[-1][2] != '',
               quoting='all' if n_all > n_min else 'minimal', header_fmt=None)
    fmt['header_fmt'] = _row_fmt(*recs[0], fmt, last=len(recs) == 1)
    return fmt


def _row_fmt(fields, quoted, eol, fmt, last):
    """None when the record follows the file style, else JSON of what differs."""
    f = {}
    if quoted != _default_q(fields, fmt['quoting']):
        f['q'] = ''.join('1' if x else '0' for x in quoted)
    if eol != fmt['eol'] and not (last and eol == ''):
        f['eol'] = eol
    return json.dumps(f, sort_keys=True) if f else None


def render_csv(fmt, header, rows):
    """Bytes of a CSV: header + rows [(values, _fmt)], in the file style fmt."""
    recs = [(header, fmt.get('header_fmt'))] + list(rows)
    out = []
    for i, (vals, rf) in enumerate(recs):
        f = json.loads(rf) if rf else {}
        q = [c == '1' for c in f['q']] if len(f.get('q', '')) == len(vals) else _default_q(vals, fmt['quoting'])
        eol = f.get('eol') or fmt['eol']
        if i == len(recs) - 1 and not fmt['final_newline']:
            eol = ''
        out.append(','.join('"' + v.replace('"', '""') + '"' if x else v for v, x in zip(vals, q)) + eol)
    return (codecs.BOM_UTF8 if fmt['bom'] else b'') + ''.join(out).encode('utf-8')


def read_csv_exact(path, columns):
    """(raw bytes, sha256, format, rows [(values, _fmt)]). Raises FormatError unless the file can be stored
    exactly: same header as the table, same values as Python's csv reader, and rendered back byte for byte."""
    raw = read_bytes(path)
    if raw is None:
        raise FileNotFoundError(path)
    bom = raw.startswith(codecs.BOM_UTF8)
    try:
        text = raw[3 if bom else 0:].decode('utf-8')
    except UnicodeDecodeError as e:
        raise FormatError(f'{os.path.basename(path)} is not UTF-8: {e}')
    recs = parse_csv_text(text)
    if not recs:
        raise FormatError(f'{os.path.basename(path)} is empty')
    if [r[0] for r in recs] != list(csv.reader(io.StringIO(text, newline=''))):
        raise FormatError(f'{os.path.basename(path)}: values differ from the csv module (blank line or odd quoting)')
    if recs[0][0] != columns:
        raise FormatError(f'{os.path.basename(path)}: columns changed (file {recs[0][0]} vs database {columns}); '
                          'a new migration is needed')
    bad = [i + 1 for i, r in enumerate(recs) if len(r[0]) != len(columns)]
    if bad:
        raise FormatError(f'{os.path.basename(path)}: wrong number of fields in records {bad[:10]}')
    fmt = _detect_format(recs, bom)
    rows = [(f, _row_fmt(f, q, e, fmt, last=i == len(recs) - 1)) for i, (f, q, e) in enumerate(recs[1:], 1)]
    if render_csv(fmt, columns, rows) != raw:
        raise FormatError(f'{os.path.basename(path)}: cannot be written back byte for byte')
    return raw, hashlib.sha256(raw).hexdigest(), fmt, rows


def read_bytes(path):
    """File bytes, or None when the file does not exist."""
    try:
        with open(path, 'rb') as f:
            return f.read()
    except FileNotFoundError:
        return None


def _atomic_write(path, data, tries=10):
    """temp file in the same folder + os.replace; retries while Windows holds the file (e.g. open in Excel)."""
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    tmp = f'{path}.{os.getpid()}.{threading.get_ident()}.tmp'
    try:
        with open(tmp, 'wb') as f:
            f.write(data); f.flush(); os.fsync(f.fileno())
        for k in range(tries):
            try:
                os.replace(tmp, path); return
            except PermissionError:
                if k == tries - 1:
                    raise
                time.sleep(0.3)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


def _set_readonly(path, ro):
    """D070: generated library CSVs are read-only so no script edits them behind the database."""
    import stat
    if os.path.exists(path):
        os.chmod(path, stat.S_IREAD | stat.S_IRGRP | stat.S_IROTH if ro else stat.S_IREAD | stat.S_IWRITE)


def _sha_file(path):
    data = read_bytes(path)
    return None if data is None else hashlib.sha256(data).hexdigest()


def _lf_sha(data):
    """hash of CSV bytes whatever their line endings (git on Windows checks LF files out with CRLF)"""
    return hashlib.sha256(data.replace(b'\r\n', b'\n')).hexdigest()


def _backup(path, t, tag='app_db', stamp=False):
    """Copy the CSV to 98_Backup/<date>_<tag>/<csv_path> (kept: first copy of the day, unless stamp)."""
    if not os.path.exists(path):
        return None
    now = dt.datetime.now()
    dest = os.path.join(library_root(), '98_Backup', f'{now:%Y-%m-%d}_{tag}', *t['csv_path'].split('/'))
    if stamp:
        dest += f'.{now:%H%M%S}'
    if stamp or not os.path.exists(dest):
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        shutil.copy2(path, dest)
    return dest


# ---------------- rows ----------------
def _rows(conn, t):
    """[(rowid, _ord, values, _fmt)] in file order."""
    cols = ', '.join(_q(c) for c in t['columns'])
    return [(r[0], r[1], list(r[2:-1]), r[-1]) for r in
            conn.execute(f'SELECT rowid, _ord, {cols}, _fmt FROM {t["sql_table"]} ORDER BY _ord')]


def _keyed(t, rows):
    """{row_key: (rowid, values)}; a non-unique key gets '#n' (n-th row with that key in file order)."""
    idx = [t['columns'].index(k) for k in t['key_cols']]
    seen, out = collections.Counter(), {}
    for rowid, _, vals, _ in rows:
        k = '|'.join(vals[i] for i in idx)
        if not t['key_unique']:
            seen[k] += 1; k = f'{k}#{seen[k]}'
        out[k] = (rowid, vals)
    return out


def get_rows(conn, table, with_ord=False):
    """(columns, rows as dicts) like common.read_csv; with_ord adds '_ord' (the row id for non-unique tables)."""
    t = _table(conn, table)
    rows = []
    for _, o, vals, _ in _rows(conn, t):
        d = dict(zip(t['columns'], vals))
        if with_ord:
            d['_ord'] = o
        rows.append(d)
    return t['columns'], rows


def typed(v):
    """'12' -> 12, '1.5' -> 1.5, '' -> None; codes with leading zeros ('022') and text stay strings."""
    if v == '':
        return None
    if re.fullmatch(r'-?(0|[1-9]\d*)', v):
        return int(v)
    if re.fullmatch(r'-?(0|[1-9]\d*)?\.\d+([eE][-+]?\d+)?', v):
        return float(v)
    return v


def _audit(conn, actor, table, row_key, op, before, after, source, note=''):
    j = lambda d: None if d is None else json.dumps(d, ensure_ascii=False)
    conn.execute('INSERT INTO audit_log (ts, actor, table_name, row_key, op, before_json, after_json, source, note) '
                 'VALUES (?,?,?,?,?,?,?,?,?)', (now_utc(), actor, table, row_key, op, j(before), j(after), source, note))


def _audit_max(conn, table):
    return conn.execute('SELECT COALESCE(MAX(id), 0) FROM audit_log WHERE table_name=?', (table,)).fetchone()[0]


def _sync_row(conn, table):
    return conn.execute('SELECT * FROM csv_sync WHERE table_name=?', (table,)).fetchone()


def _set_sync(conn, t, **kw):
    conn.execute('INSERT OR IGNORE INTO csv_sync (table_name, csv_path) VALUES (?, ?)', (t['id'], t['csv_path']))
    sets = ', '.join(f'{k}=?' for k in kw)
    conn.execute(f'UPDATE csv_sync SET {sets}, csv_path=? WHERE table_name=?', (*kw.values(), t['csv_path'], t['id']))


# ---------------- import / export ----------------
def import_csv(conn, table, actor='system', source='csv-import', note='', path=None):
    """Load the CSV into its table in one transaction; every row difference becomes an audit row.
    path: another file with the same columns (D070: a generator such as lib.py writes its output there and the
    database takes it in; then export_csv regenerates the library CSV)."""
    t = _table(conn, table)
    path = path or csv_abspath(t)
    with _WRITE:
        raw, sha, fmt, new_rows = read_csv_exact(path, t['columns'])
        conn.execute('BEGIN IMMEDIATE')
        try:
            old = _keyed(t, _rows(conn, t))
            new = _keyed(t, [(None, i, v, f) for i, (v, f) in enumerate(new_rows, 1)])
            if t['key_unique'] and len(new) != len(new_rows):
                dup = [k for k, n in collections.Counter(
                    '|'.join(v[t['columns'].index(c)] for c in t['key_cols']) for v, _ in new_rows).items() if n > 1]
                raise FormatError(f'{t["csv_path"]}: key {"+".join(t["key_cols"])} is not unique: {dup[:5]}')
            cols = t['columns']
            n_ins = n_upd = n_del = 0
            for k, (_, vals) in new.items():
                if k not in old:
                    _audit(conn, actor, table, k, 'insert', None, dict(zip(cols, vals)), source, note); n_ins += 1
                elif old[k][1] != vals:
                    _audit(conn, actor, table, k, 'update', dict(zip(cols, old[k][1])), dict(zip(cols, vals)), source, note)
                    n_upd += 1
            for k, (_, vals) in old.items():
                if k not in new:
                    _audit(conn, actor, table, k, 'delete', dict(zip(cols, vals)), None, source, note); n_del += 1
            conn.execute(f'DELETE FROM {t["sql_table"]}')
            conn.executemany(f'INSERT INTO {t["sql_table"]} ({", ".join(_q(c) for c in cols)}, _ord, _fmt) '
                             f'VALUES ({", ".join("?" * (len(cols) + 2))})',
                             [(*v, i, f) for i, (v, f) in enumerate(new_rows, 1)])
            _set_sync(conn, t, sha256=sha, rows=len(new_rows), last_import_ts=now_utc(),
                      audit_mark=_audit_max(conn, table), format_json=json.dumps(fmt))
            conn.execute('COMMIT')
        except Exception:
            conn.execute('ROLLBACK')
            raise
    return dict(table=table, rows=len(new_rows), inserted=n_ins, updated=n_upd, deleted=n_del)


def render_table(conn, table):
    """(CSV bytes of the table in its file style, row count, audit id they contain)."""
    t = _table(conn, table)
    conn.execute('BEGIN')       # one snapshot for rows + audit mark
    try:
        st = _sync_row(conn, table)
        fmt = json.loads(st['format_json']) if st and st['format_json'] else dict(DEFAULT_FORMAT)
        rows = [(v, f) for _, _, v, f in _rows(conn, t)]
        mark = _audit_max(conn, table)
    finally:
        conn.execute('COMMIT')
    return render_csv(fmt, t['columns'], rows), len(rows), mark


def export_csv(conn, table, out_path=None, force=False):
    """Write the table as CSV. out_path given: only that file (no sync state). Otherwise the library CSV itself:
    refused (ConflictError) when the file changed outside since the last sync, unless force. Returns the path."""
    t = _table(conn, table)
    data, n, mark = render_table(conn, table)
    if out_path:
        _atomic_write(out_path, data)
        return out_path
    path = csv_abspath(t)
    with _WRITE:
        st = _sync_row(conn, table)
        cur = read_bytes(path)
        if cur is not None and not force and (st is None or st['sha256'] != hashlib.sha256(cur).hexdigest()):
            raise ConflictError(f'{t["csv_path"]} changed outside the app since the last sync')
        ro = table not in CSV_OWNED
        replaced = None
        if cur != data:
            old = None if cur is None else _lf_sha(cur)
            if old and old != _lf_sha(data):
                replaced = old                  # the content this database export replaces (csv_superseded)
            _backup(path, t)
            _set_readonly(path, False)
            _atomic_write(path, data)
        if ro:
            _set_readonly(path, True)
        conn.execute('BEGIN IMMEDIATE')
        try:
            _set_sync(conn, t, sha256=hashlib.sha256(data).hexdigest(), rows=n, last_export_ts=now_utc(), audit_mark=mark)
            if replaced:
                conn.execute('INSERT OR IGNORE INTO csv_superseded VALUES (?,?,?)', (table, replaced, now_utc()))
            conn.execute('COMMIT')
        except Exception:
            conn.execute('ROLLBACK')
            raise
    return path


# ---------------- sync ----------------
def table_state(conn, table):
    """dict(table, state, ...): state = unchanged | csv_changed | db_changed | conflict | csv_missing | missing (the sync
    rule of the module docstring, decided here once for the sync, the writes and the Database page). Two cases carry a
    flag: 'restyle' (unchanged: the same content with other line endings, the sync only notes the file) and 'csv_older'
    (db_changed: the file went back to a content a database export replaced, the sync writes it again)."""
    t = _table(conn, table)
    path = csv_abspath(t)
    st = _sync_row(conn, table)
    mark = st['audit_mark'] if st else 0
    db_changes = conn.execute('SELECT COUNT(*) FROM audit_log WHERE table_name=? AND id>?', (table, mark)).fetchone()[0]
    if st is None and not conn.execute(f'SELECT 1 FROM {t["sql_table"]} LIMIT 1').fetchone():
        db_changes = 0          # never synced and empty (the server seed's app_runs): old audit rows are not edits to keep
    data = read_bytes(path)
    sha = None if data is None else hashlib.sha256(data).hexdigest()
    info = dict(table=table, csv_path=t['csv_path'], csv_sha256=sha, synced_sha256=st['sha256'] if st else None,
                db_changes=db_changes, first=st is None)
    csv_changed = sha is not None and (st is None or sha != st['sha256'])
    if sha is None:
        n = conn.execute(f'SELECT COUNT(*) FROM {t["sql_table"]}').fetchone()[0]
        state = 'csv_missing' if (st is not None or n) else 'missing'
    elif csv_changed and st is not None and _lf_sha(data) == _lf_sha(render_table(conn, table)[0]):
        state, info['restyle'] = 'unchanged', True
    elif csv_changed and conn.execute('SELECT 1 FROM csv_superseded WHERE table_name=? AND sha256=?',
                                      (table, _lf_sha(data))).fetchone():
        state, info['csv_older'] = 'db_changed', True
    elif csv_changed and db_changes:
        state = 'conflict'
    else:
        state = 'csv_changed' if csv_changed else 'db_changed' if db_changes else 'unchanged'
    info['state'] = state
    return info


def _settles_itself(info):
    """a CSV that differs from the last sync where the rule leaves nothing to choose"""
    return info['state'] == 'csv_changed' or info.get('restyle') or info.get('csv_older')


def _sync_table(conn, table, info=None):
    """Apply the sync rule to one table (info: its table_state, when the caller holds the write lock and just read it).
    Returns (action, info)."""
    with _WRITE:
        info = info or table_state(conn, table)
        s = info['state']
        t = _table(conn, table)
        owned = table in CSV_OWNED
        if info.get('restyle'):
            conn.execute('BEGIN IMMEDIATE')
            try:
                _set_sync(conn, t, sha256=info['csv_sha256'], audit_mark=_audit_max(conn, table))
                conn.execute('COMMIT')
            except Exception:
                conn.execute('ROLLBACK')
                raise
            return 'unchanged', info
        if s == 'csv_changed':
            info.update(import_csv(conn, table, actor='system', source='migration' if info['first'] else 'csv-import',
                                   note='first load' if info['first'] else 'CSV changed outside the app (git pull)'))
            if not owned:
                _set_readonly(csv_abspath(t), True)
            changed = info['first'] or info['inserted'] or info['updated'] or info['deleted']
            return ('imported' if changed else 'unchanged'), info
        if s == 'db_changed' or (s == 'csv_missing' and not owned):
            export_csv(conn, table, force=not owned or bool(info.get('csv_older')))
            return 'exported', info
        if s in ('conflict', 'csv_missing'):
            return 'conflict', info
        if s == 'unchanged' and not owned:
            _set_readonly(csv_abspath(t), True)
        return s, info


def _settle(conn, table):
    """before a database write (the caller holds the write lock): take in a CSV that changed alone (a git pull), write
    again one that went back; a real conflict stops the write"""
    info = table_state(conn, table)
    if _settles_itself(info) or info['state'] in ('conflict', 'csv_missing'):
        action, info = _sync_table(conn, table, info)
        if action == 'conflict':
            raise ConflictError(f'{info["csv_path"]}: {info["state"]}; resolve it first (keep db or csv)')


def sync_all(conn, only=None):
    """App startup: sync every table (or those in `only`). Returns dict(imported, exported, unchanged, missing,
    conflicts, errors); a conflict or error leaves that table untouched (never chooses silently)."""
    res = dict(imported=[], exported=[], unchanged=[], missing=[], conflicts=[], errors=[])
    for table in tables(conn):
        if only is not None and table not in only:
            continue
        try:
            action, info = _sync_table(conn, table)
            if action in ('imported', 'exported', 'conflict'):
                res['conflicts' if action == 'conflict' else action].append(info)
            else:
                res['missing' if action == 'missing' else 'unchanged'].append(table)
        except (FormatError, OSError, sqlite3.Error, ConflictError) as e:
            res['errors'].append(dict(table=table, error=f'{e.__class__.__name__}: {e}'))
    return res


def status(conn, settle=False):
    """One line per table for a status page / the CLI. settle (the Database page): a CSV the rule settles by itself (a
    git pull while the app runs) is taken in first, so what the page asks about is a real conflict; a file that cannot
    be read stays as it is."""
    out = []
    for table, t in tables(conn).items():
        info = table_state(conn, table)
        if settle and _settles_itself(info):
            try:
                _sync_table(conn, table)
                info = table_state(conn, table)
            except (FormatError, OSError, sqlite3.Error, ConflictError):
                pass
        st = _sync_row(conn, table)
        info.update(rows=conn.execute(f'SELECT COUNT(*) FROM {t["sql_table"]}').fetchone()[0],
                    last_import_ts=st['last_import_ts'] if st else None, last_export_ts=st['last_export_ts'] if st else None)
        out.append(info)
    return out


def resolve_conflict(conn, table, keep, actor, note=''):
    """Beda's choice for a conflict. keep='csv': import the file (the DB edits stay in audit_log as 'before').
    keep='db': copy the file to 98_Backup/<date>_app_db_conflict/ then overwrite it from the DB."""
    with _WRITE:
        if keep == 'csv':
            return import_csv(conn, table, actor=actor, source='csv-import', note=note or 'conflict: CSV kept')
        if keep == 'db':
            t = _table(conn, table)
            bk = _backup(csv_abspath(t), t, tag='app_db_conflict', stamp=True)
            return dict(table=table, path=export_csv(conn, table, force=True), backup=bk)
    raise ValueError("keep must be 'csv' or 'db'")


# ---------------- app edits ----------------
def _clean(t, key, values):
    cols = set(t['columns'])
    key = dict(key or {})
    values = {k: '' if v is None else str(v) for k, v in (values or {}).items()}
    bad = [k for k in key if k not in cols and k != '_ord'] + [k for k in values if k not in cols]
    if bad:
        raise ValueError(f'unknown columns for {t["id"]}: {bad}')
    if not key:
        raise ValueError('key is empty')
    return {k: (int(v) if k == '_ord' else str(v)) for k, v in key.items()}, values


def _find(conn, t, key):
    where = ' AND '.join(('_ord' if k == '_ord' else _q(k)) + '=?' for k in key)
    cols = ', '.join(_q(c) for c in t['columns'])
    return conn.execute(f'SELECT rowid, {cols} FROM {t["sql_table"]} WHERE {where}', list(key.values())).fetchall()


def _key_of(conn, t, rowid):
    return next(k for k, (rid, _) in _keyed(t, _rows(conn, t)).items() if rid == rowid)


def _edit(conn, table, key, values, actor, note, export, delete):
    if not actor:
        raise ValueError('actor is required')
    t = _table(conn, table)
    key, values = _clean(t, key, values)
    cols = t['columns']
    with _WRITE:
        _settle(conn, table)
        conn.execute('BEGIN IMMEDIATE')
        try:
            found = _find(conn, t, key)
            if len(found) > 1:
                raise ValueError(f'key {key} matches {len(found)} rows of {table}; pass _ord')
            before = dict(zip(cols, found[0][1:])) if found else None
            if delete:
                if not found:
                    raise KeyError(f'no row {key} in {table}')
                row_key, after, op = _key_of(conn, t, found[0][0]), None, 'delete'
                conn.execute(f'DELETE FROM {t["sql_table"]} WHERE rowid=?', (found[0][0],))
            elif found:
                after = {**before, **values}
                if after == before:
                    conn.execute('COMMIT')
                    return dict(table=table, op=None, changed=False, exported=False, export_error=None)
                conn.execute(f'UPDATE {t["sql_table"]} SET {", ".join(_q(c) + "=?" for c in cols)}, _fmt=NULL '
                             'WHERE rowid=?', (*[after[c] for c in cols], found[0][0]))
                row_key, op = _key_of(conn, t, found[0][0]), 'update'
            else:
                if '_ord' in key or any(not key.get(k, values.get(k)) for k in t['key_cols']):
                    raise KeyError(f'no row {key} in {table} (a new row needs every key column: {t["key_cols"]})')
                after = {c: '' for c in cols}
                after.update(key); after.update(values)
                cur = conn.execute(f'INSERT INTO {t["sql_table"]} ({", ".join(_q(c) for c in cols)}, _ord) VALUES '
                                   f'({", ".join("?" * len(cols))}, (SELECT COALESCE(MAX(_ord), 0) + 1 FROM '
                                   f'{t["sql_table"]}))', [after[c] for c in cols])
                row_key, op = _key_of(conn, t, cur.lastrowid), 'insert'
            _audit(conn, actor, table, row_key, op, before, after, 'app', note)
            conn.execute('COMMIT')
        except sqlite3.IntegrityError as e:
            conn.execute('ROLLBACK')
            raise ValueError(f'{table}: {e}')
        except Exception:
            conn.execute('ROLLBACK')
            raise
        res = dict(table=table, op=op, row_key=row_key, changed=True, exported=False, export_error=None)
        if export:     # the DB change stays even if the CSV is locked; the next sync_all exports it
            try:
                export_csv(conn, table); res['exported'] = True
            except (OSError, ConflictError) as e:
                res['export_error'] = f'{e.__class__.__name__}: {e}'
    return res


def insert_row(conn, table, values, actor, note='', export=True):
    """Append a new row (tables whose key columns are not unique, e.g. gaps, sources appended in order).
    Audit row 'insert', then CSV export."""
    if not actor:
        raise ValueError('actor is required')
    t = _table(conn, table)
    _, values = _clean(t, {'_ord': 0}, values)
    cols = t['columns']
    with _WRITE:
        _settle(conn, table)
        conn.execute('BEGIN IMMEDIATE')
        try:
            after = {c: values.get(c, '') for c in cols}
            cur = conn.execute(f'INSERT INTO {t["sql_table"]} ({", ".join(_q(c) for c in cols)}, _ord) VALUES '
                               f'({", ".join("?" * len(cols))}, (SELECT COALESCE(MAX(_ord), 0) + 1 FROM '
                               f'{t["sql_table"]}))', [after[c] for c in cols])
            row_key = _key_of(conn, t, cur.lastrowid)
            _audit(conn, actor, table, row_key, 'insert', None, after, 'app', note)
            conn.execute('COMMIT')
        except sqlite3.IntegrityError as e:
            conn.execute('ROLLBACK'); raise ValueError(f'{table}: {e}')
        except Exception:
            conn.execute('ROLLBACK'); raise
        res = dict(table=table, op='insert', row_key=row_key, changed=True, exported=False, export_error=None)
        if export:
            try:
                export_csv(conn, table); res['exported'] = True
            except (OSError, ConflictError) as e:
                res['export_error'] = f'{e.__class__.__name__}: {e}'
    return res


def backup_db(topic, conn=None):
    """Copy the database (SQLite online backup) to 98_Backup/<date>_<topic>/97_App/data/atc.db before a batch of
    writes (CLAUDE.md backup rule). Returns the path."""
    dest = os.path.join(library_root(), '98_Backup', f'{dt.date.today():%Y-%m-%d}_{re.sub(r"[^\w-]", "_", topic)}',
                        '97_App', 'data', 'atc.db')
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    own = conn is None
    src = conn or connect()
    try:
        out = sqlite3.connect(dest); src.backup(out); out.close()
    finally:
        if own: src.close()
    return dest


def replace_table(conn, table, path, actor, note=''):
    """D070: whole-table write from a generated file (library generators: lib.py etc.): audited row diffs, then the
    read-only library CSV is regenerated from the database."""
    if not actor:
        raise ValueError('actor is required')
    r = import_csv(conn, table, actor=actor, source='csv-import', note=f'generator: {note}', path=os.path.abspath(path))
    r['csv'] = export_csv(conn, table, force=True)
    return r


def upsert_row(conn, table, key, values, actor, note='', export=True):
    """Update the row with this key (dict of key columns, or {'_ord': n}) or insert it. Writes an audit row and
    then exports the table's CSV (export=False: leave it to the next sync, e.g. for a batch of edits)."""
    return _edit(conn, table, key, values, actor, note, export, delete=False)


def delete_row(conn, table, key, actor, note='', export=True):
    """Delete the row with this key; audit row, then CSV export."""
    return _edit(conn, table, key, None, actor, note, export, delete=True)


def audit(conn, table=None, limit=200):
    """Latest audit rows (newest first)."""
    sql, args = 'SELECT * FROM audit_log', []
    if table:
        sql += ' WHERE table_name=?'; args.append(table)
    return [dict(r) for r in conn.execute(sql + ' ORDER BY id DESC LIMIT ?', (*args, limit))]


# ---------------- demand files ----------------
def register_demand_file(conn, stored_path, original_name, uploaded_at=None):
    """Record a demand file saved in data/demand_inbox (runner.save_upload). Returns its id."""
    rel = os.path.relpath(os.path.abspath(stored_path), DATA_DIR).replace(os.sep, '/')
    sha = _sha_file(stored_path)
    if sha is None:
        raise FileNotFoundError(stored_path)
    with _WRITE:
        conn.execute('INSERT OR IGNORE INTO demand_files (stored_path, original_name, uploaded_at, sha256) '
                     'VALUES (?,?,?,?)', (rel, original_name, uploaded_at or now_utc(), sha))
    return conn.execute('SELECT id FROM demand_files WHERE stored_path=?', (rel,)).fetchone()[0]


def scan_demand_inbox(conn, inbox=None):
    """Register inbox files not in demand_files yet (name '<YYYY-MM-DD_HHMMSS>__<original>', local time)."""
    inbox = inbox or os.path.join(DATA_DIR, 'demand_inbox')
    added = []
    for n in sorted(os.listdir(inbox)) if os.path.isdir(inbox) else []:
        if not n.lower().endswith(('.xlsx', '.xlsm')):
            continue
        rel = os.path.relpath(os.path.join(inbox, n), DATA_DIR).replace(os.sep, '/')
        if conn.execute('SELECT 1 FROM demand_files WHERE stored_path=?', (rel,)).fetchone():
            continue
        try:
            ts = dt.datetime.strptime(n.split('__', 1)[0], '%Y-%m-%d_%H%M%S').isoformat()
        except ValueError:
            ts = dt.datetime.fromtimestamp(os.path.getmtime(os.path.join(inbox, n))).isoformat(timespec='seconds')
        added.append(register_demand_file(conn, os.path.join(inbox, n), n.split('__', 1)[-1], ts))
    return added
