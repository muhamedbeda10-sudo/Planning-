"""D253 a laser down or an urgent order in a running plan (core/plan_change.py): what was cut is read piece by piece from page Today, the
accepted plan is taken over from its next day, and nothing changes before Accept. Store and runner; the engine that works the days out has
its own tests (engine/scheduler/tests/test_keep_plan.py)."""
import datetime as dt, json, os, shutil, sys, unittest
from unittest import mock
APP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, APP); sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from core import backlog, db, plans, runner, today, plan_change as PC
import test_replan as TR
from test_replan import DAYS, LINES, PLAN, _w

SAT, SUN, MON = '2026-12-12', '2026-12-13', '2026-12-14'
NEED = {m: dict(Side=2, Top=1) for m in PLAN}           # pieces a unit


class _Day(dt.date):
    now = dt.date(2026, 12, 13)
    @classmethod
    def today(cls): return cls(cls.now.year, cls.now.month, cls.now.day)


class Change(unittest.TestCase):
    folder, rows, nest = TR.Replan.folder, TR.Replan.rows, TR.Replan.nest

    def plan(self, name, units, days=(), **kw):
        out = TR.Replan.plan(self, name, units, days, **kw)
        _w(os.path.join(self.folder(name), 'schedule_report.json'), json.dumps(dict(per_day=[dict(day=d[5:], date=d) for d, _ in days]))); return out

    def setUp(self):
        import tempfile
        t = tempfile.TemporaryDirectory(); self.addCleanup(t.cleanup); self.root = t.name; self.cfg = dict(library_root=self.root, engine_dir=os.path.join(APP, 'engine'))
        self.c = db.open_db(os.path.join(self.root, 'atc.db')); self.addCleanup(self.c.close); self.runs = os.path.join(self.root, 'app_runs.csv')
        for p in (mock.patch.object(runner, 'RUNS_CSV', self.runs), mock.patch.object(PC, 'ROOT', os.path.join(self.root, 'changes')), mock.patch.object(plans, 'read_plan', self.read), mock.patch.object(PC.dt, 'date', _Day), mock.patch.dict(os.environ, ATC_DB_PATH=os.path.join(self.root, 'atc.db'))):
            p.start(); self.addCleanup(p.stop)
        _Day.now = dt.date(2026, 12, 13)
        self.a = self.plan('A', PLAN, DAYS, method='by_model'); runner.accept_plan(self.cfg, self.a, self.c)

    def read(self, cfg, path):
        """the plan's laser rows: every line's pieces of each day it has units on, some of them cut already"""
        with open(os.path.join(self.root, os.path.dirname(path), 'demand_days.csv')) as f: rows = [x.rstrip('\n').split(',') for x in f][1:]
        out = []
        for day, iso, m, so, mo, a, n in rows:
            for part, q in NEED[m].items(): out.append({'Day': day, 'Model (BOM)': m, 'MO': mo, 'Assy': a, 'Part': f'{part} (500×400)', 'Part size (mm)': '500×400', 'Units': int(n), 'Qty (pcs)': int(n) * q, 'Cut already (pcs)': 0})
        return dict(bodor=out, issue={})

    def done(self, day, sheets=1, plan='R_A', part2='', **pieces):
        """a program recorded as cut; pieces = {model: (sides, tops)} of one sheet"""
        P = [dict(model=m, mo=LINES[m][1], assy=LINES[m][2], part=f'{part} (500×400){part2}', qty=q) for m, qs in pieces.items() for part, q in zip(('Side', 'Top'), qs) if q]
        self.c.execute("INSERT INTO program_cuts (at, actor, plan, day, program, mark, file, machine, material, thk_mm, sheet, sheets, pieces_json) VALUES ('x','x',?,?,'P','m','f','Bodor 1','MS HR',5,'1220x2440',?,?)", (plan, day, sheets, json.dumps(P, ensure_ascii=False)))

    def sync(self, of='R_A'):
        with backlog.Tx(self.c): PC.sync(self.cfg, self.c, of)
        return {r['model']: (r['cut_units'], r['open_units']) for r in self.c.execute("SELECT * FROM open_demand WHERE plan_id='R_A'")}

    def pieces(self): return {(r['model'], r['part_id'][:4].strip()): r['qty'] for r in self.c.execute('SELECT * FROM open_demand_paper_pieces')}

    # ---- what was cut
    def test_a_unit_is_cut_when_all_its_parts_are_and_the_rest_is_not_cut_again(self):
        self.done(SAT, 2, M1=(4, 1)); self.done(SUN, 1, M1=(0, 1), M2=(3, 0), part2=' - pull-ahead from 14-Dec Mon')
        got = self.sync()                                             # M1: 8 sides + 3 tops = 3 units, 2 sides over; M2: 3 sides, no top
        self.assertEqual((got['M1'], got['M2'], got['M3']), ((3, 7), (0, 4), (0, 3))); self.assertEqual(self.pieces(), {('M1', 'Side'): 2, ('M2', 'Side'): 3})
        self.assertEqual(self.sync(), got); self.assertEqual(self.pieces(), {('M1', 'Side'): 2, ('M2', 'Side'): 3})     # read twice: the same
        self.c.execute('UPDATE program_cuts SET undone_at=1 WHERE day=?', (SUN,)); self.sync(); self.assertEqual(self.pieces(), {('M1', 'Side'): 2})          # taken back: the units an accept has kept stay

    def test_a_count_a_person_entered_that_says_more_stands(self):
        self.done(SAT, 1, M1=(2, 1), M5=(3, 1)); backlog.set_actuals(self.c, 'R_A', [dict(zip(('model', 'so', 'mo', 'assy'), (m, *LINES[m])), cut=dict(M1=4, M5=1).get(m, 0)) for m in PLAN])
        got = self.sync(); self.assertEqual((got['M1'], got['M5']), ((4, 6), (1, 0))); self.assertEqual(self.pieces(), {})      # M5's side over: no unit of it is open

    def test_another_plans_cuts_wait_until_its_days_are_over(self):
        self.done(SAT, 1, M1=(3, 1)); self.sync(None); self.assertEqual(self.pieces(), {}); self.assertEqual(self.sync(None)['M1'], (0, 10))
        _Day.now = dt.date(2026, 12, 20); self.sync(None); self.assertEqual(self.pieces(), {('M1', 'Side'): 1})        # its count is a person's: only the pieces of no whole unit

    def count(self, **n): backlog.set_actuals(self.c, 'R_A', [dict(zip(('model', 'so', 'mo', 'assy'), (m, *LINES[m])), cut=n.get(m, 0)) for m in PLAN])

    def test_a_persons_lower_count_is_never_raised(self):
        self.done(SAT, 1, M1=(13, 6)); self.count(M1=4)                 # 6 units recorded, 2 were scrapped
        with self.assertRaisesRegex(ValueError, 'the actual cuts say 4 units.*make 6'): self.sync()
        _Day.now = dt.date(2026, 12, 20); self.sync(None); self.assertEqual(self.pieces(), {('M1', 'Side'): 1})         # the scrapped units are cut again whole

    def test_pieces_an_earlier_plan_cut_make_units_whole(self):
        _w(os.path.join(self.folder('A'), 'cut_already.csv'), 'day,model,so,mo,assy,part_id,qty,kind,source_plan\n12-12,M4,S4,MO4,TC,Side (500×400),2,sheet,R_OLD\n12-12,M4,S4,MO4,TC,Side (500×400),9,sheet,R_A\n12-12,M4,S4,MO4,TC,Rod,9,profile,R_OLD\n')
        self.done(SUN, 1, M4=(2, 2)); self.assertEqual(self.sync()['M4'], (2, 0)); self.assertEqual(self.pieces(), {})

    def test_an_old_plan_that_cannot_be_read_stops_nobody_else(self):
        self.done(SAT, 1, M1=(3, 1)); _Day.now = dt.date(2026, 12, 20); self.sync(None); was = self.pieces()
        with mock.patch.object(plans, 'read_plan', side_effect=KeyError('bodor')):
            self.sync(None); self.assertEqual(self.pieces(), was)
            with self.assertRaisesRegex(ValueError, 'plan R_A cannot be read'): self.sync()

    def test_pieces_pulled_ahead_count_only_where_somebody_said_they_were_cut(self):
        self.nest('N', [SAT], [f'M3,S3,MO3,CB,Side (500×400),4,6,{SAT},{MON}']); rp = dict(of='R_A', frozen=SAT, whole=True)
        self.assertEqual(runner._replan_ctx(self.cfg, self.c, rp)['sure'], {}); self.assertEqual(list(runner._replan_ctx(self.cfg, self.c, rp, SUN)['sure'].values()), [4])
        self.done(SAT, 1, M1=(2, 1)); self.assertEqual(runner._replan_ctx(self.cfg, self.c, rp, SUN)['sure'], {})         # the programs tell of that day

    # ---- a new plan in its place
    def make(self, name='B'):
        rp = dict(of='R_A', frozen=SAT, whole=True); f = self.folder(name); os.makedirs(f)
        runner._write_backlog(self.cfg, f, replan=rp)
        with open(os.path.join(f, 'backlog_in.csv')) as h: return rp, {(r := x.split(','))[0]: int(r[4]) for x in list(h)[1:]}

    def test_the_new_plan_takes_what_is_not_cut_and_nothing_stands_before_accept(self):
        self.done(SAT, 1, M1=(6, 3), M5=(2, 1))
        rp, got = self.make()
        self.assertEqual({m: n for m, n in got.items() if n}, dict(M1=7, M2=4, M3=3, M4=2))         # Sunday's units come too: the plan keeps no day to come
        self.assertEqual(self.c.execute("SELECT SUM(cut_units), COUNT(actual_at) FROM open_demand").fetchone()[:], (0, 0)); self.assertEqual(self.pieces(), {})
        b = self.plan('B', [f'{m},{",".join(LINES[m])},{n},x,2026-12-13,replan R_A' for m, n in got.items() if n], [(SUN, dict(M1=7, M2=4)), (MON, dict(M3=3, M4=2))], method='manual', as_of=SUN, replan=rp, change_of=dict(plan='R_A', way='keep'))
        self.assertTrue((x := runner.accept_check(self.cfg, b, self.c))['ok'], x); self.assertEqual(runner.plan_replan(self.cfg, b, self.c)['change']['way'], 'keep')
        n = os.path.join(self.cfg['library_root'], os.path.dirname(b)); f = os.path.join(n, 'app_run_params.json')
        with open(f, encoding='utf-8') as h: was = h.read()
        nest = dict(json.loads(was), run_id='R_N', nest_of='R_B', snapshot_from='base'); nest.pop('change_of'); base = os.path.join(self.cfg['library_root'], 'base'); os.makedirs(base); shutil.copy(f, base)
        with open(f, 'w', encoding='utf-8') as h: json.dump(nest, h)
        c = runner.plan_replan(self.cfg, b, self.c)['change']; self.assertEqual((c['way'], bool(c['accept_by'])), ('keep', True))          # its nesting says so too
        with open(f, 'w', encoding='utf-8') as h: h.write(was)
        runner.accept_plan(self.cfg, b, self.c); rows = {r['model']: r for r in self.c.execute("SELECT * FROM open_demand WHERE plan_id='R_A'")}
        self.assertEqual((rows['M1']['cut_units'], rows['M1']['open_units'], rows['M2']['status']), (3, 7, 'carried'))
        self.assertEqual(self.c.execute("SELECT SUM(open_units) FROM open_demand WHERE plan_id='R_B'").fetchone()[0], 16)
        self.assertEqual(self.c.execute("SELECT replaced_by FROM plan_replans WHERE plan_id='R_A'").fetchone()[0], 'R_B')
        with self.assertRaisesRegex(RuntimeError, 'in no plan'): today.undo(self.c, 1)          # the new plan counts with it
        self.done(SAT, 1, M5=(2, 1)); today.undo(self.c, 2)           # recorded after it: nobody counts with it yet
        # cut in the new plan: the units its older plan cut are not counted again
        self.done(SUN, 1, plan='R_B', M1=(2, 1)); self.assertEqual(self.sync('R_B')['M1'], (3, 7)); self.assertEqual(self.c.execute("SELECT cut_units FROM open_demand WHERE plan_id='R_B' AND model='M1'").fetchone()[0], 1)

    def test_units_counted_by_hand_in_the_older_plan_take_no_piece_of_the_new_one(self):
        self.count(M1=4); rp, got = self.make(); self.assertEqual(got['M1'], 6)
        b = self.plan('B', [f'{m},{",".join(LINES[m])},{n},x,2026-12-13,replan R_A' for m, n in got.items() if n], [(SUN, dict(M1=6, M2=4)), (MON, dict(M3=3, M4=2, M5=1))], method='manual', as_of=SUN, replan=rp)
        runner.accept_plan(self.cfg, b, self.c); self.done(SUN, 1, plan='R_B', M1=(12, 6)); self.sync('R_B')
        self.assertEqual(tuple(self.c.execute("SELECT cut_units, open_units FROM open_demand WHERE plan_id='R_B' AND model='M1'").fetchone()), (6, 0)); self.assertEqual(self.pieces(), {})

    def test_a_sheet_cut_after_it_was_built_refuses_the_accept(self):
        rp, got = self.make()
        b = self.plan('B', [f'{m},{",".join(LINES[m])},{n},x,2026-12-13,replan R_A' for m, n in got.items() if n], [(SUN, dict(M1=10, M2=4)), (MON, dict(M3=3, M4=2, M5=1))], method='manual', as_of=SUN, replan=rp)
        _Day.now = dt.date(2026, 12, 14); self.assertIn('that day is over', runner.accept_check(self.cfg, b, self.c)['reason']); _Day.now = dt.date(2026, 12, 13); self.assertTrue(runner.accept_check(self.cfg, b, self.c)['ok'])
        self.done(SUN, 1, M1=(2, 1)); self.assertFalse(runner.accept_check(self.cfg, b, self.c)['ok'])
        with self.assertRaises(Exception): runner.accept_plan(self.cfg, b, self.c)
        self.assertEqual(self.c.execute("SELECT COUNT(*) FROM plan_replans").fetchone()[0], 0); self.assertEqual(self.sync(None)['M1'], (0, 10))        # the refused accept left nothing

    # ---- what the page asks
    def test_which_plan_can_be_changed_and_from_when(self):
        v = PC.view(self.cfg, self.c, self.a); self.assertEqual((v['accepted'], v['first_day'], v['reason']), (True, SUN, None))
        self.assertEqual({o['model']: (sum(o['units'].values()), o['last_day']) for o in v['orders']}, dict(M1=(5, MON), M2=(4, MON), M3=(3, MON), M4=(2, SUN)))
        c = self.plan('C', PLAN, DAYS, method='by_model', week='WEEK-51'); v = PC.view(self.cfg, self.c, c); self.assertEqual((v['accepted'], v['first_day']), (False, SAT))
        _Day.now = dt.date(2026, 12, 20); self.assertIn('days are over', PC.view(self.cfg, self.c, self.a)['reason'])

    def test_what_is_asked_is_checked(self):
        lines = {('M1', 'S1', 'MO1'), ('M1', 'S9', 'MO1')}; ask = lambda **b: PC.asked(b, lines, {'M1', 'M2'}, SUN)
        for b, why in ((dict(), 'Say what changed'), (dict(laser_down=[dict(machine='X', **{'from': SUN})]), 'which laser'), (dict(laser_down=[{'machine': 'BOD1', 'from': '2026-12-18'}]), 'Friday'),
                       (dict(laser_down=[{'machine': 'BOD1', 'from': MON, 'to': SUN}]), 'before the first'), (dict(laser_down=[{'machine': 'BOD1', 'from': SAT}]), 'can still change'), (dict(laser_down='x'), 'a list'),
                       (dict(urgent=[dict(model='M7', CF=1, due=MON)]), 'not a model'), (dict(urgent=[dict(model='M1', due=MON)]), 'how many'), (dict(urgent=[dict(model='M1', CF=-1, due=MON)]), 'CF'), (dict(urgent=[dict(model='M1', CF=1)]), 'a day is needed'),
                       (dict(urgent=[dict(model='M1', so='S1', mo='MO1', CF=1, due=MON)]), 'in the plan already'), (dict(first=[dict(model='M1', mo='MO1', due=MON)]), 'say its SO'), (dict(first=[dict(model='M2', mo='MO1', due=MON)]), 'still to cut'), (dict(first=[dict(model='M1', so='S1', mo='MO1', due=d) for d in (SUN, MON)]), 'picked twice')):
            with self.assertRaisesRegex(ValueError, why): ask(**b)
        got = ask(laser_down=[{'machine': 'bod1', 'from': SAT, 'to': MON}], urgent=[dict(model='m2', CF=2, TC='1', due=SAT)], first=[dict(model='M1', so='S9', mo='MO1', due=MON)])
        self.assertEqual(got['laser_down'], [{'machine': 'BOD1', 'from': SAT, 'to': MON}]); self.assertEqual(got['urgent'], [dict(model='M2', so='URGENT', CF=2, TC=1, TN=0, CB=0, due=SUN, added=True)]); self.assertEqual(got['first'][0]['so'], 'S9')

    def test_days_nobody_said_anything_about(self):
        g = dict(id='R_A'); left = [(SAT, 0, 4, 0), (SUN, 0, 5, 0)]
        with mock.patch.object(today, '_groups', lambda *a: []), mock.patch.object(today, '_pick', lambda *a: g), mock.patch.object(today, '_days', lambda *a: []), mock.patch.object(today, '_left', lambda *a: left):
            self.assertEqual(PC.not_told(self.cfg, self.c, 'R_A', SUN), {SAT: 4})
            self.c.execute("UPDATE open_demand SET actual_at='2026-12-13T06:00:00'"); self.assertEqual(PC.not_told(self.cfg, self.c, 'R_A', SUN), {})        # the actual cuts were entered

    def test_units_added_once_are_the_plans_own_after_it_is_accepted(self):
        was = dict(scenario=dict(urgent=[dict(model='M9', added=True)], first=[], laser_down=[1])); new = dict(urgent=[dict(model='M2', added=True)], first=[], laser_down=[2])
        self.assertEqual([u['added'] for u in PC._scenario(was, new, True)['urgent']], [False, True]); self.assertEqual([u['added'] for u in PC._scenario(was, new, False)['urgent']], [True, True]); self.assertEqual(PC._scenario(was, new, True)['laser_down'], [1, 2])

    def test_the_way_put_forward(self):
        w = lambda ok, later, late=0: dict(ok=ok, later=later, summary=dict(late_unit_days=late))
        for keep, again, want in ((w(1, 2), w(1, 5), 'keep'), (w(1, 2), w(1, 0), 'again'), (w(1, 2), w(1, 2), 'keep'), (w(1, 2, 9), w(1, 2, 1), 'again'), (w(0, 0), w(1, 9), 'again'), (w(0, 0), w(0, 0), None)):
            self.assertEqual(PC.best(dict(ways=dict(keep=keep, again=again))), want)


    def test_the_nests_a_hand_changed_are_named_with_the_days_that_change(self):
        e = lambda d: dict(day=d, machine='Bodor 1', material='MS', thk=3, size='1500x3000', sheets=[]); L = lambda n: [dict(model='M1', so='S', mo='', CB=0, TC=0, CF=0, TN=n)]; D = ['2027-01-0%d' % i for i in range(2, 7)]
        now = {d: L(2) for d in D}; r = dict(first_day=D[1], ways=dict(keep=dict(layout=dict(now, **{D[2]: L(1)})), again=dict(layout={d: [dict(L(2)[0], mo=None)] for d in D})))
        with mock.patch.object(PC.runner, '_folder_of_run', return_value='x'), mock.patch.object(PC.runner, 'built_days', return_value=[('d%d' % i, d) for i, d in enumerate(D)]), mock.patch.object(PC.hand_nest, 'older', return_value=[]), mock.patch.object(PC.hand_nest, 'lasts', return_value=[e('d%d' % i) for i in range(4)] + [e('gone')]):
            PC.by_hand(self.cfg, self.c, dict(plan='R_A', change=dict(laser_down=[{'machine': 'BOD1', 'from': D[3], 'to': D[3]}])), r, now)
        self.assertEqual([(h['day'], h['same']) for h in r['ways']['keep']['hand']], [(D[1], True), (D[2], False), (D[3], False)]); self.assertEqual([h['same'] for h in r['ways']['again']['hand']], [True, True, False])


if __name__ == '__main__': unittest.main()
