"""The planner's database (SQLite): the plans' open demand and actual cuts, and the audit log of what the app changed.

Its tables are made by db/migrations, in order; db/schema.sql is the same as one reference copy. The library is not read
from here: it is the CSV files of the repository (ADR 0110), and a change of it is a change of those files. The library's
old tables stay in the database as they were left; nothing reads or writes them.

Paths: database = env ATC_DB_PATH or 97_App/data/atc.db; library = env ATC_LIBRARY_ROOT or config.json library_root.
Threads: open one connection per thread (connect() is cheap); writes in this process are serialized by a lock,
other processes by SQLite (BEGIN IMMEDIATE, busy timeout)."""
import datetime as dt, hashlib, json, os, re, sqlite3, threading, time

from .common import APP_DIR, DATA_DIR, load_config

MIGRATIONS_DIR = os.path.join(APP_DIR, 'db', 'migrations')
DEFAULT_DB = os.path.join(DATA_DIR, 'atc.db')
_WRITE = threading.RLock()
_ACTING = threading.local()       # .name: the token this thread answers now (app._door)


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
    """connect() + migrate(): what the app calls once at startup."""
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
        with open(os.path.join(MIGRATIONS_DIR, name), 'rb') as f:
            raw = f.read()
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


# ---------------- files, audit ----------------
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


def acting(name):
    """who the changes this thread writes from here on are by, whatever their code calls the actor; None = as the code says"""
    _ACTING.name = name


def _audit(conn, actor, table, row_key, op, before, after, source, note=''):
    actor = getattr(_ACTING, 'name', None) or actor
    j = lambda d: None if d is None else json.dumps(d, ensure_ascii=False)
    conn.execute('INSERT INTO audit_log (ts, actor, table_name, row_key, op, before_json, after_json, source, note) '
                 'VALUES (?,?,?,?,?,?,?,?,?)', (now_utc(), actor, table, row_key, op, j(before), j(after), source, note))
