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
            shutil.copy2(src, dst)
            self.orig[tid] = rd(src)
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
        self.assertEqual([r[0] for r in self.conn.execute('SELECT name FROM schema_migrations')], ['0001_init.sql', '0002_open_demand.sql', '0003_actual_cuts.sql'])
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
        # parts: plain LF file; sources: one CRLF line among LF; app_runs: BOM + CRLF + all quoted;
        # assemblies: key not unique -> addressed by _ord
        cases = [('parts', None, 'confidence'), ('sources', None, 'used_for'),
                 ('app_runs', None, 'status'), ('assemblies', 5, 'erp_desc')]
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
        self.assertEqual(cur[-1], b'TEST1,"Test, machine"' + b',' * 12 + b'\n')
        db.delete_row(self.conn, 'machines', {'machine_id': 'TEST1'}, 'test')
        self.assertEqual(rd(self.path('machines')), self.orig['machines'])
        self.assertEqual([a['op'] for a in db.audit(self.conn, 'machines', 2)], ['delete', 'insert'])
        with self.assertRaises(ValueError):                    # duplicate key in a non-unique table needs _ord
            db.upsert_row(self.conn, 'assemblies', {'model_id': '14005E18M15', 'erp_fb_code': 'FB-068-00003D11'},
                          {'erp_desc': 'x'}, 'test')

    def test_csv_changed_outside_is_not_imported(self):        # D070: database only
        raw = self.orig['products'].replace(b'\n', b' (outside)\n', 2).replace(b' (outside)\n', b'\n', 1)  # edit line 2
        wr(self.path('products'), raw)
        r = db.sync_all(self.conn)
        self.assertEqual(r['imported'], [])
        self.assertEqual([(c['table'], c['state']) for c in r['conflicts']], [('products', 'outside_edit')])
        self.assertEqual(rd(self.path('products')), raw)                    # file left for Beda to resolve
        with self.assertRaises(db.ConflictError):                          # no DB write over an unresolved outside edit
            db.upsert_row(self.conn, 'products', {'product_id': 'TX'}, {'notes': 'x'}, 'test')
        res = db.resolve_conflict(self.conn, 'products', 'csv', 'test')    # explicit one-time import, audited
        self.assertEqual(res['updated'], 1)
        a = db.audit(self.conn, 'products', 1)[0]
        self.assertEqual((a['op'], a['source']), ('update', 'csv-import'))
        db.export_csv(self.conn, 'products', out_path=self.out('products'))
        self.assertEqual(rd(self.out('products')), raw)

    def test_export_is_read_only_and_insert_appends(self):
        db.insert_row(self.conn, 'products', {'product_id': 'NEW1', 'notes': 'appended'}, 'test', 'D070 test')
        p = self.path('products')
        self.assertFalse(os.access(p, os.W_OK))
        self.assertIn(b'NEW1', rd(p).splitlines()[-1])
        self.assertTrue(os.path.exists(db.backup_db('unit_test', self.conn)))

    def test_replace_from_generator_file(self):                # db_write.py replace (audit source must pass the CHECK)
        gen = os.path.join(self.tmp.name, 'gen_products.csv')
        with open(gen, 'wb') as f:
            f.write(self.orig['products'] + b'GEN1,generated row,active,,,\n')
        r = db.replace_table(self.conn, 'products', gen, 'test', 'unit test')
        self.assertEqual(r['inserted'], 1, r)
        a = db.audit(self.conn, 'products', 1)[0]
        self.assertEqual((a['op'], a['source'], a['note']), ('insert', 'csv-import', 'generator: unit test'))
        self.assertEqual(rd(self.path('products')), rd(gen))
        self.assertFalse(os.access(self.path('products'), os.W_OK))
        self.assertEqual(db.table_state(self.conn, 'products')['state'], 'unchanged')

    def test_db_changed_is_exported(self):
        db.upsert_row(self.conn, 'products', {'product_id': 'TX'}, {'notes': 'db edit'}, 'test', export=False)
        self.assertEqual(rd(self.path('products')), self.orig['products'])
        self.assertEqual(db.table_state(self.conn, 'products')['state'], 'db_changed')
        r = db.sync_all(self.conn)
        self.assertEqual([i['table'] for i in r['exported']], ['products'])
        self.assertIn(b'db edit', rd(self.path('products')))

    def test_conflict_detected_and_nothing_chosen(self):
        cols, rows = db.get_rows(self.conn, 'products')
        pid = rows[0]['product_id']
        db.upsert_row(self.conn, 'products', {'product_id': pid}, {'notes': 'db side'}, 'test', export=False)
        outside = self.orig['products'] + b'ZZ,outside row,active,,,\n'
        wr(self.path('products'), outside)
        r = db.sync_all(self.conn)
        self.assertEqual([c['table'] for c in r['conflicts']], ['products'])
        self.assertEqual(r['conflicts'][0]['db_changes'], 1)
        self.assertEqual(rd(self.path('products')), outside)       # CSV untouched
        self.assertEqual(db.get_rows(self.conn, 'products')[1][0]['notes'], 'db side')   # DB untouched
        with self.assertRaises(db.ConflictError):
            db.upsert_row(self.conn, 'products', {'product_id': pid}, {'notes': 'again'}, 'test')
        with self.assertRaises(db.ConflictError):
            db.export_csv(self.conn, 'products')
        # Beda's choice: keep the database; the outside CSV is backed up first
        res = db.resolve_conflict(self.conn, 'products', 'db', 'test')
        self.assertEqual(rd(res['backup']), outside)
        self.assertNotIn(b'ZZ,outside', rd(self.path('products')))
        self.assertEqual(db.table_state(self.conn, 'products')['state'], 'unchanged')

    def test_header_change_is_an_error_not_an_import(self):
        raw = self.orig['products'].replace(b'notes', b'notes,extra', 1)
        wr(self.path('products'), raw)
        r = db.sync_all(self.conn)                       # D070: an outside edit, never read automatically
        self.assertEqual([c['table'] for c in r['conflicts']], ['products'])
        with self.assertRaises(db.FormatError) as e:     # taking the file in on purpose still refuses a changed header
            db.resolve_conflict(self.conn, 'products', 'csv', 'test')
        self.assertIn('columns changed', str(e.exception))
        self.assertEqual(rd(self.path('products')), raw)

    def test_typed(self):
        self.assertEqual([db.typed(v) for v in ('12', '1.5', '', '022', 'abc', '-3')], [12, 1.5, None, '022', 'abc', -3])


if __name__ == '__main__':
    unittest.main()
