"""Two people with the Actual cuts of one plan open: the later save never writes over the earlier one unseen."""
import os, sys, tempfile, threading, unittest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core import backlog, db

ROWS = [('M1', 'S1', 'MO1', 'TN'), ('M1', 'S1', 'MO1', 'TC'), ('M2', 'S2', 'MO2', 'CF')]


class TwoPeople(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory(); self.addCleanup(d.cleanup); self.d = d.name
        self.c = db.connect(os.path.join(self.d, 't.db')); self.addCleanup(self.c.close); db.migrate(self.c)
        with open(os.path.join(self.d, 'demand_all.csv'), 'w', encoding='utf-8', newline='') as f:
            f.write('model,so,mo,assy,open_units,source,due,kind\n' + ''.join(f'{m},{s},{o},{a},4,weekly plan,2026-12-05,new\n' for m, s, o, a in ROWS))
        backlog.record_plan(self.c, 'P1', self.d)

    def screen(self): return backlog.actuals(self.c, 'P1', self.d)['seen']

    def save(self, seen, *cut, conn=None):
        return backlog.set_actuals(conn or self.c, 'P1', [dict(zip(('model', 'so', 'mo', 'assy'), k), cut=n) for k, n in zip(ROWS, cut)], seen=seen)

    def cut(self): return [r['cut_units'] for k in ROWS for r in backlog.actuals(self.c, 'P1', self.d)['rows'] if (r['model'], r['so'], r['mo'], r['assy']) == k]

    def test_the_later_save_is_refused_and_writes_nothing(self):
        a, b = self.screen(), self.screen()
        self.save(a, 4, 4, 1)
        with self.assertRaisesRegex(RuntimeError, 'saved from another screen'): self.save(b, 0, 4, 4)
        self.assertEqual(self.cut(), [4, 4, 1])
        self.save(self.screen(), 0, 4, 4); self.assertEqual(self.cut(), [0, 4, 4])       # read again: it goes

    def test_a_correction_too(self):
        self.save(self.screen(), 4, 4, 1); a, b = self.screen(), self.screen()
        self.save(a, 4, 4, 2)
        with self.assertRaises(RuntimeError): self.save(b, 3, 4, 1)
        self.assertEqual(self.cut(), [4, 4, 2])

    def test_the_same_figures_again_are_no_conflict(self):
        s = self.screen(); self.save(s, 4, 4, 1)
        self.assertEqual(self.save(s, 4, 4, 1)['updated'], 0)       # the answer of the first got lost and it was sent again

    def test_a_row_a_later_plan_took_meanwhile(self):
        self.save(self.screen(), 4, 4, 1); s = self.screen()
        self.c.execute("UPDATE open_demand SET carried_units=2 WHERE assy='CF'")
        with self.assertRaises(RuntimeError): self.save(s, 4, 4, 2)

    def test_both_at_the_same_moment(self):
        for _ in range(10):
            s = self.screen(); before = self.cut(); go = threading.Barrier(2); out = []

            def one(n):
                c = db.connect(os.path.join(self.d, 't.db')); go.wait()
                try: self.save(s, n, n, n, conn=c); out.append(n)
                except RuntimeError: pass
                finally: c.close()
            new = [n for n in range(5) if [n] * 3 != before][:2]
            ts = [threading.Thread(target=one, args=(n,)) for n in new]
            [t.start() for t in ts]; [t.join() for t in ts]
            self.assertEqual(len(out), 1); self.assertEqual(self.cut(), out * 3)


if __name__ == '__main__':
    unittest.main()
