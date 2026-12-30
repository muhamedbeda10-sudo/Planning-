"""Tests of core/db.py on a temporary database only (never 97_App/data/atc.db).
Run: python -m pytest 97_App/tests/test_db.py"""
import os, re, sqlite3, sys, tempfile, unittest
from unittest import mock

APP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, APP)
from core import db                     # noqa: E402


def rd(path):
    with open(path, 'rb') as f:
        return f.read()


class DbTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True); self.addCleanup(tmp.cleanup)
        self.path = os.path.join(tmp.name, 'atc.db')
        p = mock.patch.dict(os.environ, ATC_DB_PATH=self.path); p.start(); self.addCleanup(p.stop)
        self.conn = db.open_db(); self.addCleanup(self.conn.close)

    def test_the_path_is_the_environments(self):
        self.assertEqual(db.db_path(), self.path); self.assertTrue(os.path.exists(self.path))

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

    def test_a_databases_old_library_rows_stay(self):
        """nothing reads the library's old tables any more: opening the database again leaves their rows as they are"""
        self.conn.execute("INSERT INTO lib_fin_capacity (band_id, _ord) VALUES ('KEPT', 1)")
        again = db.open_db(); self.addCleanup(again.close)
        self.assertEqual([r['band_id'] for r in again.execute('SELECT band_id FROM lib_fin_capacity')], ['KEPT'])


if __name__ == '__main__':
    unittest.main()
