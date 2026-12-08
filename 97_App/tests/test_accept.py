"""Only an accepted, nested, released app plan becomes open demand: a preview / auto build never records (UI thread 03-12)."""
import inspect, json, os, sys, tempfile, unittest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core import db, runner


def _w(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8', newline='') as f:
        f.write(text)


class Accept(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(); self.cfg = dict(library_root=self.root)
        self.c = db.connect(':memory:'); db.migrate(self.c)

    def plan(self, name, nesting, release):
        f = os.path.join(self.root, '90_Plans', name)
        _w(os.path.join(f, f'Cutting_Plan_TX_{name}_v1.xlsx'), 'x')
        _w(os.path.join(f, f'{name}_v1_release_check.txt'), f'item 1 PASS\n{release}\n')
        _w(os.path.join(f, 'demand_all.csv'), 'model,so,mo,assy,open_units,source,due,kind\nM1,S1,MO1,CF,2,weekly plan,2026-12-05,new\n')
        _w(os.path.join(f, 'app_run_params.json'), json.dumps(dict(run_id=f'R_{name}', demand='WEEK.xlsx', mode='auto', nesting=nesting, sheet='WEEK-49')))
        return f'90_Plans/{name}/Cutting_Plan_TX_{name}_v1.xlsx'

    def rows(self):
        return self.c.execute('SELECT COUNT(*) FROM open_demand').fetchone()[0] + self.c.execute('SELECT COUNT(*) FROM open_demand_pieces').fetchone()[0]

    def test_preview_never_records(self):
        rel = self.plan('PREV', False, 'RELEASE OK (8/8)')
        with self.assertRaises(ValueError):
            runner.accept_plan(self.cfg, rel, self.c)
        self.assertEqual(self.rows(), 0)

    def test_build_end_does_not_record(self):
        src = inspect.getsource(runner.start)                      # the build's wait() must not touch the backlog
        self.assertNotIn('after_release', src); self.assertNotIn('record_plan', src)

    def test_blocked_refused(self):
        rel = self.plan('BLK', True, 'RELEASE BLOCKED (7/8)')
        with self.assertRaises(ValueError):
            runner.accept_plan(self.cfg, rel, self.c)
        self.assertEqual(self.rows(), 0)

    def test_nested_ok_records_once(self):
        rel = self.plan('NEST', True, 'RELEASE OK (8/8)')
        r = runner.accept_plan(self.cfg, rel, self.c)
        self.assertEqual(r['recorded'], 1)
        self.assertEqual(self.c.execute('SELECT plan_id, source_plan FROM open_demand').fetchone()[:], ('R_NEST', 'WEEK.xlsx / WEEK-49'))
        with self.assertRaises(RuntimeError):
            runner.accept_plan(self.cfg, rel, self.c)

    def test_later_days_without_the_earlier_ones_refused(self):
        # D184: pieces of its units are cut on an earlier day of the week plan that this build does not make
        rel = self.plan('LATE', True, 'RELEASE OK (8/8)'); f = os.path.join(self.root, '90_Plans', 'LATE', 'cut_on_earlier_day.csv')
        _w(f, 'model,so,mo,assy,part_id,qty,day,cut_day\nM1,S1,MO1,CF,Plate,4,2026-12-07,2026-12-06\n')
        with self.assertRaisesRegex(ValueError, '4 pieces .* 2026-12-06'):
            runner.accept_plan(self.cfg, rel, self.c)
        self.assertEqual(self.rows(), 0)
        _w(f, 'model,so,mo,assy,part_id,qty,day,cut_day\n')                # header only = complete on its own
        self.assertEqual(runner.accept_plan(self.cfg, rel, self.c)['recorded'], 1)


if __name__ == '__main__':
    unittest.main()
