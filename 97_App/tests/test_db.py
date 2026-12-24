"""Tests of core/db.py on temp copies only (never the real library CSVs or 97_App/data/atc.db).
Run: E:\\CL\\.venv\\Scripts\\python.exe -m unittest discover -s 97_App/tests -v"""
import csv, json, os, re, shutil, sqlite3, sys, tempfile, unittest

APP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, APP)
from core import db                     # noqa: E402
from core.common import load_config     # noqa: E402

REAL_ROOT = os.path.abspath(load_config()['library_root'])


def rd(path):
    with open(path, 'rb') as f:
        return f.read()


def wr(path, data):
    """an edit outside the database: the generated CSV is read-only (D070), so the 'outside' writer forces it"""
    if os.path.exists(path):
        os.chmod(path, 0o666)
    with open(path, 'wb') as f:
        f.write(data)


def eol(data):
    """the line ending of a CSV on this machine (its first line's): git on Windows may give the LF files of the library
    out with CRLF"""
    return b'\r\n' if data.split(b'\n', 1)[0].endswith(b'\r') else b'\n'


def other_eol(data):
    """the same rows with the other line ending"""
    lf = data.replace(b'\r\n', b'\n')
    return lf if lf != data else lf.replace(b'\n', b'\r\n')


def read_only(path):
    """the file's read-only mark (os.access is always True for root)"""
    return not os.stat(path).st_mode & 0o222


def _registry():
    """Registry (table -> csv_path) from the migrations, on an in-memory database."""
    conn = sqlite3.connect(':memory:'); conn.row_factory = sqlite3.Row
    conn.isolation_level = None
    db.migrate(conn)
    t = db.tables(conn)
    conn.close()
    return t


TABLES = _registry()


class DbTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.root = os.path.join(self.tmp.name, 'lib')
        self.orig = {}
        for tid, t in TABLES.items():
            src = os.path.join(REAL_ROOT, *t['csv_path'].split('/'))
            dst = os.path.join(self.root, *t['csv_path'].split('/'))
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            if tid in db.CSV_OWNED:     # the app's own file (git-ignored, absent on a clean checkout): always a fixture
                wr(dst, (','.join(t['columns']) + '\n' + ''.join(f'RUN{i}' + ',' * (len(t['columns']) - 1) + '\n' for i in (1, 2, 3))).encode())
            else:
                shutil.copy2(src, dst)
            self.orig[tid] = rd(dst)
        self.env = {k: os.environ.get(k) for k in ('ATC_DB_PATH', 'ATC_LIBRARY_ROOT')}
        os.environ['ATC_DB_PATH'] = os.path.join(self.tmp.name, 'atc.db')
        os.environ['ATC_LIBRARY_ROOT'] = self.root
        self.conn = db.open_db()
        r = db.sync_all(self.conn)
        self.assertEqual(r['errors'], []); self.assertEqual(r['conflicts'], [])
        self.assertEqual(sorted(i['table'] for i in r['imported']), sorted(TABLES))

    def tearDown(self):
        self.conn.close()
        for k, v in self.env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        self.tmp.cleanup()

    def path(self, tid):
        return os.path.join(self.root, *TABLES[tid]['csv_path'].split('/'))

    def out(self, tid):
        return os.path.join(self.tmp.name, 'out', os.path.basename(TABLES[tid]['csv_path']))

    def test_paths_are_temp(self):
        self.assertTrue(db.db_path().startswith(self.tmp.name))
        self.assertTrue(db.library_root().startswith(self.tmp.name))

    def test_migrations(self):
        self.assertEqual(db.migrate(self.conn), [])          # nothing pending on the second run
        self.assertEqual([r[0] for r in self.conn.execute('SELECT name FROM schema_migrations')], ['0001_init.sql', '0002_open_demand.sql', '0003_actual_cuts.sql', '0004_app_runs_error.sql', '0005_csv_superseded.sql', '0006_drop_decisions.sql', '0007_carried_units.sql', '0008_drop_unused_library.sql', '0009_paper_pieces.sql', '0010_plan_replans.sql', '0011_library_unused.sql', '0012_machines_plan_columns.sql'])
        # schema.sql = all migrations applied
        def norm(sql):      # same statement, ignoring comments and layout
            sql = re.sub(r'\s+', ' ', re.sub(r'--[^\n]*', '', sql or '')).strip()
            return re.sub(r'\s*([(),])\s*', r'\1', sql)
        a = sqlite3.connect(':memory:')
        try:
            a.executescript(rd(os.path.join(APP, 'db', 'schema.sql')).decode('utf-8'))
            q = "SELECT type, name, sql FROM sqlite_master WHERE name NOT LIKE 'sqlite_%' ORDER BY name"
            self.assertEqual([(t, n, norm(s)) for t, n, s in a.execute(q)],
                             [(t, n, norm(s)) for t, n, s in self.conn.execute(q)])
            reg = 'SELECT * FROM lib_tables ORDER BY table_id'
            self.assertEqual(a.execute(reg).fetchall(), [tuple(r) for r in self.conn.execute(reg)])
        finally:
            a.close()

    def test_roundtrip_every_table_byte_identical(self):
        for tid in TABLES:
            with self.subTest(table=tid):
                db.export_csv(self.conn, tid, out_path=self.out(tid))
                self.assertEqual(rd(self.out(tid)), self.orig[tid])
                n = self.conn.execute(f'SELECT COUNT(*) FROM {TABLES[tid]["sql_table"]}').fetchone()[0]
                with open(self.path(tid), encoding='utf-8-sig', newline='') as f:
                    self.assertEqual(n, len(list(csv.DictReader(f))))
        self.assertEqual(db.sync_all(self.conn)['unchanged'], list(TABLES))     # nothing to do after the import

    def _changed_lines(self, tid):
        a = self.orig[tid].splitlines(keepends=True)
        b = rd(self.path(tid)).splitlines(keepends=True)
        return a, b, [i for i in range(max(len(a), len(b))) if i >= len(a) or i >= len(b) or a[i] != b[i]]

    def test_update_audits_and_changes_one_row(self):
        """ADR 0010: a library write goes to the database with its actor and note in audit_log; the CSV is the export of it
        (only that row's line changes, and the file is in sync after the write)."""
        # parts: plain LF file; app_runs: BOM + CRLF + all quoted; gaps: key not unique -> addressed by _ord
        # (the sources log, the one file with a CRLF line among LF, left the library 12-12, #418)
        cases = [('parts', None, 'confidence'), ('app_runs', None, 'status'), ('gaps', 5, 'need')]
        for tid, ordn, col in cases:
            with self.subTest(table=tid):
                cols, rows = db.get_rows(self.conn, tid, with_ord=True)
                if len(rows) < (ordn or 3):         # a fresh install: app_runs.csv has only its header
                    self.skipTest(f'{tid}: needs {ordn or 3} rows, the library copy has {len(rows)}')
                row = rows[(ordn or 3) - 1]
                key = {'_ord': row['_ord']} if ordn else {k: row[k] for k in TABLES[tid]['key_cols']}
                new = row[col] + ' (edited, "quoted")'
                r = db.upsert_row(self.conn, tid, key, {col: new}, actor='test', note='unit test')
                self.assertTrue(r['changed'] and r['exported'], r)
                a = db.audit(self.conn, tid, limit=1)[0]
                self.assertEqual((a['op'], a['source'], a['actor'], a['note']), ('update', 'app', 'test', 'unit test'))
                self.assertEqual(json.loads(a['before_json'])[col], row[col])
                self.assertEqual(json.loads(a['after_json'])[col], new)
                old, cur, diff = self._changed_lines(tid)
                self.assertEqual(diff, [row['_ord']])            # only that line (line 0 = header)
                with open(self.path(tid), encoding='utf-8-sig', newline='') as f:
                    self.assertEqual(list(csv.DictReader(f))[row['_ord'] - 1][col], new)
                self.assertEqual(db.table_state(self.conn, tid)['state'], 'unchanged')
                self.assertTrue(os.path.exists(os.path.join(self.root, '98_Backup')))   # day backup before overwrite

    def test_insert_then_delete_restores_file(self):
        r = db.upsert_row(self.conn, 'machines', {'machine_id': 'TEST1'}, {'machine_name': 'Test, machine'}, 'test')
        self.assertEqual(r['op'], 'insert')
        old, cur, diff = self._changed_lines('machines')
        self.assertEqual(diff, [len(old)])
        self.assertEqual(cur[-1], b'TEST1,"Test, machine"' + b',' * 16 + eol(self.orig['machines']))
        db.delete_row(self.conn, 'machines', {'machine_id': 'TEST1'}, 'test')
        self.assertEqual(rd(self.path('machines')), self.orig['machines'])
        self.assertEqual([a['op'] for a in db.audit(self.conn, 'machines', 2)], ['delete', 'insert'])
        with self.assertRaises(ValueError):                    # duplicate key in a non-unique table needs _ord
            db.upsert_row(self.conn, 'gaps', {'BOM (model)': '10017E11M11', 'fb': 'FB-058-10017E11M11'},
                          {'need': 'x'}, 'test')

    def test_start_sync_leaves_the_apps_library_alone(self):
        """ADR 0043 (#418): the library's files stay files; the start's
        sync (app.db_sync, only CSV_OWNED) neither takes them in nor writes a database row back over them."""
        e = eol(self.orig['models'])
        sent = self.orig['models'].replace(e, b' (from the app)' + e, 2).replace(b' (from the app)' + e, e, 1)
        wr(self.path('models'), sent)
        cols, rows = db.get_rows(self.conn, 'fin_capacity')
        db.upsert_row(self.conn, 'fin_capacity', {'band_id': rows[0]['band_id']}, {cols[1]: 'db side'}, 'test', export=False)
        r = db.sync_all(self.conn, only=db.CSV_OWNED)
        self.assertEqual((r['imported'], r['exported'], r['conflicts'], r['errors']), ([], [], [], []))
        self.assertEqual(r['unchanged'], ['app_runs'])
        self.assertEqual(rd(self.path('models')), sent)
        self.assertEqual(rd(self.path('fin_capacity')), self.orig['fin_capacity'])

    def test_csv_changed_by_a_pull_is_taken_in(self):
        """ADR 0010 (D171): the CSV in git is how a library change reaches another machine: a pulled CSV is taken into the
        database once, audited as a csv-import, and the file stays a read-only export."""
        e = eol(self.orig['fin_capacity'])
        raw = self.orig['fin_capacity'].replace(e, b' (pulled)' + e, 2).replace(b' (pulled)' + e, e, 1)     # edit line 2
        wr(self.path('fin_capacity'), raw)
        r = db.sync_all(self.conn)
        self.assertEqual((r['conflicts'], r['errors']), ([], []))
        self.assertEqual([(i['table'], i['updated']) for i in r['imported']], [('fin_capacity', 1)])
        self.assertEqual(rd(self.path('fin_capacity')), raw)                    # the file itself is not rewritten
        self.assertTrue(read_only(self.path('fin_capacity')))
        a = db.audit(self.conn, 'fin_capacity', 1)[0]
        self.assertEqual((a['op'], a['source']), ('update', 'csv-import'))
        self.assertEqual(db.sync_all(self.conn)['imported'], [])            # once: the next start has nothing to do
        db.upsert_row(self.conn, 'fin_capacity', {'band_id': 'FIN-1000'}, {'notes': 'x'}, 'test')   # and edits go on
        self.assertEqual(db.table_state(self.conn, 'fin_capacity')['state'], 'unchanged')

    def test_an_edit_takes_a_pulled_csv_in_first(self):        # no "resolve it first" for a one-sided change
        for write in (lambda: db.upsert_row(self.conn, 'fin_capacity', {'band_id': 'FIN-1000'}, {'notes': 'x'}, 'test'),
                      lambda: db.insert_row(self.conn, 'fin_capacity', {'band_id': 'NEW2'}, 'test')):
            cur = rd(self.path('fin_capacity'))
            wr(self.path('fin_capacity'), cur + b'P%d,pulled row,active,,,,,\n' % len(cur))
            write()
            self.assertIn(b'pulled row', rd(self.path('fin_capacity')))
            self.assertEqual(db.table_state(self.conn, 'fin_capacity')['state'], 'unchanged')

    def test_csv_gone_back_does_not_undo_a_database_edit(self):
        """review 03-12: the server image restores its CSVs at every redeploy (the database is on a volume), and a git
        checkout can put an older file over an uncommitted export. That file is OLDER than the database edit, not a pull."""
        db.upsert_row(self.conn, 'fin_capacity', {'band_id': 'FIN-1000'}, {'notes': 'edited in the app'}, 'test')
        edited = rd(self.path('fin_capacity'))
        for old in (self.orig['fin_capacity'], other_eol(self.orig['fin_capacity'])):
            wr(self.path('fin_capacity'), old)
            r = db.sync_all(self.conn)
            self.assertEqual((r['conflicts'], r['errors'], r['imported']), ([], [], []))
            self.assertEqual([(i['table'], i.get('csv_older')) for i in r['exported']], [('fin_capacity', True)])
            self.assertEqual(rd(self.path('fin_capacity')), edited)
            self.assertEqual([x['notes'] for x in db.get_rows(self.conn, 'fin_capacity')[1] if x['band_id'] == 'FIN-1000'], ['edited in the app'])
        # a content the database never replaced is still a pull
        wr(self.path('fin_capacity'), edited + b'NEW9,pulled,active,,,,,\n')
        self.assertEqual([i['table'] for i in db.sync_all(self.conn)['imported']], ['fin_capacity'])

    def test_status_page_takes_pulled_csvs_in(self):
        """the Database page asks 'keep database or file' for every changed CSV it sees: a pull is settled before it looks,
        so only a real two-sided conflict is left to ask about"""
        wr(self.path('fin_capacity'), self.orig['fin_capacity'] + b'NEW8,pulled,active,,,,,\n')
        cols, rows = db.get_rows(self.conn, 'machines')
        db.upsert_row(self.conn, 'machines', {'machine_id': rows[0]['machine_id']}, {cols[1]: 'db side'}, 'test', export=False)
        wr(self.path('machines'), self.orig['machines'] + b'ZZ9' + b',' * (len(cols) - 1) + b'\n')
        self.assertEqual(db.table_state(self.conn, 'fin_capacity')['state'], 'csv_changed')
        st = {s['table']: s['state'] for s in db.status(self.conn, settle=True)}
        self.assertEqual((st['fin_capacity'], st['machines']), ('unchanged', 'conflict'))
        self.assertIn('NEW8', [x['band_id'] for x in db.get_rows(self.conn, 'fin_capacity')[1]])

    def test_line_endings_alone_are_not_a_change(self):
        """laptop 03-12: git on Windows checks the LF library CSVs out with CRLF, and 13 tables showed as edited outside
        the database. Same rows = in sync, with or without database edits waiting."""
        other = other_eol(self.orig['fin_capacity'])
        self.assertNotEqual(other, self.orig['fin_capacity'])
        wr(self.path('fin_capacity'), other)
        n = len(db.audit(self.conn, 'fin_capacity', 1000))
        r = db.sync_all(self.conn)
        self.assertEqual((r['conflicts'], r['errors'], r['imported']), ([], [], []))
        self.assertEqual(len(db.audit(self.conn, 'fin_capacity', 1000)), n)     # no row changed
        db.upsert_row(self.conn, 'machines', {'machine_id': 'TEST2'}, {}, 'test')                 # exported, then the file
        wr(self.path('machines'), other_eol(rd(self.path('machines'))))                           # comes back with the other ending
        db.upsert_row(self.conn, 'machines', {'machine_id': 'TEST2'}, {}, 'test', export=False)   # no change: no audit row
        self.assertEqual(db.table_state(self.conn, 'machines')['state'], 'unchanged')   # what the Database page shows
        self.assertEqual(rd(self.path('fin_capacity')), other)
        self.assertEqual(db.table_state(self.conn, 'fin_capacity')['state'], 'unchanged')
        db.upsert_row(self.conn, 'fin_capacity', {'band_id': 'FIN-1000'}, {'notes': 'after'}, 'test')
        self.assertIn(b'after', rd(self.path('fin_capacity')))

    def test_seed_database_takes_the_runs_file(self):
        """the server seed (deploy/seed_atc.db) has no app_runs rows and no sync row, but old audit rows: with a runs file
        on the machine that was a conflict at every start"""
        self.conn.execute('DELETE FROM app_runs'); self.conn.execute("DELETE FROM csv_sync WHERE table_name='app_runs'")
        self.conn.execute("INSERT INTO audit_log (ts, actor, table_name, row_key, op, source) VALUES ('t', 'old', 'app_runs', 'r0', 'insert', 'app')")
        head = ','.join(db.tables(self.conn)['app_runs']['columns'])
        wr(self.path('app_runs'), (head + '\nR1' + ',' * head.count(',') + '\n').encode())
        r = db.sync_all(self.conn)
        self.assertEqual((r['conflicts'], r['errors']), ([], []))
        self.assertEqual([x['run_id'] for x in db.get_rows(self.conn, 'app_runs')[1]], ['R1'])

    def test_export_is_read_only_and_insert_appends(self):
        """ADR 0010 (D070): the library CSV is a generated, read-only export of the database."""
        db.insert_row(self.conn, 'fin_capacity', {'band_id': 'NEW1', 'notes': 'appended'}, 'test', 'D070 test')
        p = self.path('fin_capacity')
        self.assertTrue(read_only(p))
        self.assertIn(b'NEW1', rd(p).splitlines()[-1])
        self.assertTrue(os.path.exists(db.backup_db('unit_test', self.conn)))

    def test_replace_from_generator_file(self):                # db_write.py replace (audit source must pass the CHECK)
        gen = os.path.join(self.tmp.name, 'gen_fin_capacity.csv')
        with open(gen, 'wb') as f:
            f.write(self.orig['fin_capacity'] + b'GEN1,generated row,active,,,,,\n')
        r = db.replace_table(self.conn, 'fin_capacity', gen, 'test', 'unit test')
        self.assertEqual(r['inserted'], 1, r)
        a = db.audit(self.conn, 'fin_capacity', 1)[0]
        self.assertEqual((a['op'], a['source'], a['note']), ('insert', 'csv-import', 'generator: unit test'))
        self.assertEqual(rd(self.path('fin_capacity')), rd(gen))
        self.assertTrue(read_only(self.path('fin_capacity')))
        self.assertEqual(db.table_state(self.conn, 'fin_capacity')['state'], 'unchanged')

    def test_db_changed_is_exported(self):
        db.upsert_row(self.conn, 'fin_capacity', {'band_id': 'FIN-1000'}, {'notes': 'db edit'}, 'test', export=False)
        self.assertEqual(rd(self.path('fin_capacity')), self.orig['fin_capacity'])
        self.assertEqual(db.table_state(self.conn, 'fin_capacity')['state'], 'db_changed')
        r = db.sync_all(self.conn)
        self.assertEqual([i['table'] for i in r['exported']], ['fin_capacity'])
        self.assertIn(b'db edit', rd(self.path('fin_capacity')))

    def test_conflict_detected_and_nothing_chosen(self):
        """ADR 0010: the sync never picks a side silently: a change on both sides is a conflict, neither side is touched
        and every write is refused until a person chooses (the losing CSV backed up first)."""
        cols, rows = db.get_rows(self.conn, 'fin_capacity')
        pid = rows[0]['band_id']
        db.upsert_row(self.conn, 'fin_capacity', {'band_id': pid}, {'notes': 'db side'}, 'test', export=False)
        outside = self.orig['fin_capacity'] + b'ZZ,outside row,active,,,,,\n'
        wr(self.path('fin_capacity'), outside)
        r = db.sync_all(self.conn)
        self.assertEqual([c['table'] for c in r['conflicts']], ['fin_capacity'])
        self.assertEqual(r['conflicts'][0]['db_changes'], 1)
        self.assertEqual(rd(self.path('fin_capacity')), outside)       # CSV untouched
        self.assertEqual(db.get_rows(self.conn, 'fin_capacity')[1][0]['notes'], 'db side')   # DB untouched
        with self.assertRaises(db.ConflictError):
            db.upsert_row(self.conn, 'fin_capacity', {'band_id': pid}, {'notes': 'again'}, 'test')
        with self.assertRaises(db.ConflictError):
            db.export_csv(self.conn, 'fin_capacity')
        # Beda's choice: keep the database; the outside CSV is backed up first
        res = db.resolve_conflict(self.conn, 'fin_capacity', 'db', 'test')
        self.assertEqual(rd(res['backup']), outside)
        self.assertNotIn(b'ZZ,outside', rd(self.path('fin_capacity')))
        self.assertEqual(db.table_state(self.conn, 'fin_capacity')['state'], 'unchanged')

    def test_header_change_is_an_error_not_an_import(self):
        raw = self.orig['fin_capacity'].replace(b'notes', b'notes,extra', 1)
        wr(self.path('fin_capacity'), raw)
        r = db.sync_all(self.conn)                       # a file the database cannot hold is reported, never half-read
        self.assertEqual(([e['table'] for e in r['errors']], r['conflicts'], r['imported']), (['fin_capacity'], [], []))
        self.assertIn('columns changed', r['errors'][0]['error'])
        with self.assertRaises(db.FormatError):
            db.resolve_conflict(self.conn, 'fin_capacity', 'csv', 'test')
        self.assertEqual(rd(self.path('fin_capacity')), raw)
        self.assertEqual(db.get_rows(self.conn, 'fin_capacity')[0], self.orig['fin_capacity'].decode().splitlines()[0].split(','))

    def test_typed(self):
        self.assertEqual([db.typed(v) for v in ('12', '1.5', '', '022', 'abc', '-3')], [12, 1.5, None, '022', 'abc', -3])


if __name__ == '__main__':
    unittest.main()
