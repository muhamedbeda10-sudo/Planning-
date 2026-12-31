"""Page Today: the programs of a plan's nestings and of a free nesting, the plate there is, what was cut (core/today.py). The files are
made here in the shapes the build writes; no engine runs but the rule of the minutes."""
import csv, json, os, re, shutil, sys, tempfile, unittest
from unittest import mock
APP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, APP)
from core import backlog, db, free_nest, plans, runner, sheet_paper, today as T, trash

COLS = ('day', 'block', 'machine', 'material', 'thk_mm', 'sheet', 'layout', 'repeat', 'plan_row', 'model_id', 'assy', 'part', 'L_mm', 'W_mm', 'x_mm', 'y_mm', 'w_mm', 'h_mm', 'geom_wkt')
D1, D2 = ('16-Dec Wed', '2026-12-16'), ('17-Dec Thu', '2026-12-17')


def put(path, rows, cols=COLS):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', newline='', encoding='utf-8') as f: w = csv.DictWriter(f, cols); w.writeheader(); w.writerows(rows)


def piece(day, n, row, model='M1', part='Side (500×400)', layout=1, repeat=3, x=0, machine='Bodor 1', thk=5, sheet='1220x2440', geom=''):
    return dict(zip(COLS, (day[0], f'{day[0][:3]} N{n:02d} B{machine[-1]} MS{thk} {sheet}', machine, 'MS HR', thk, sheet, layout, repeat, row, model, 'TN', part, 500, 400, x, 0, 500, 400, geom)))


class Today(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory(); self.addCleanup(t.cleanup); self.root = t.name
        shutil.copytree(os.path.join(APP, '..', '02_Machines'), os.path.join(self.root, '02_Machines'))
        self.cfg = dict(library_root=self.root, engine_dir=os.path.join(APP, 'engine')); self.plans, self.issue, self.bodor = [], {}, {}
        self.free = os.path.join(self.root, 'free')
        for p in (mock.patch.object(plans, 'list_plans', lambda cfg: list(self.plans)), mock.patch.object(free_nest, 'ROOT', self.free), mock.patch.dict(free_nest._DONE, clear=True),
                  mock.patch.object(plans, 'read_plan', lambda cfg, p: dict(issue=self.issue.get(p, {}), bodor=self.bodor.get(p, []))), mock.patch.dict(T._CACHE, clear=True)):
            p.start(); self.addCleanup(p.stop)
        self.c = db.open_db(os.path.join(self.root, 'atc.db')); self.addCleanup(self.c.close)

    def plan(self, rid, rows=(), nest_of=None, days=(D1,), issue=None, made='2026-12-10T10:00:00', name='WEEK-50', bodor=()):
        folder = os.path.join(self.root, '90_Plans', rid); path = f'90_Plans/{rid}/Cutting_Plan_TX_x.xlsx'; os.makedirs(folder); open(os.path.join(self.root, path), 'w').close()
        with open(os.path.join(folder, 'app_run_params.json'), 'w') as f: json.dump(dict(run_id=rid, nest_of=nest_of, nesting=bool(rows), sheet=name, created=made), f)
        with open(os.path.join(folder, 'schedule_report.json'), 'w') as f: json.dump(dict(per_day=[dict(day=a, date=b) for a, b in days]), f)
        self.issue[path] = issue or {}; self.bodor[path] = list(bodor)
        if rows:
            put(os.path.join(folder, '_run', 'out', 'nest_placements.csv'), rows)
            seen = {(r['block'], r['layout']): r for r in rows}
            put(os.path.join(folder, '_run', 'out', 'nest_dxf', 'index.csv'), [dict(file=f"{r['block'].replace(' ', '_')}_L{l}.dxf", block=b, layout=l, check_pieces=0, missing='') for (b, l), r in seen.items()], ('file', 'block', 'layout', 'check_pieces', 'missing'))
            open(os.path.join(folder, '_run', 'out', 'nest_dxf', f"{rows[0]['block'].replace(' ', '_')}_L1.dxf"), 'w').close()
        self.plans.insert(0, dict(name='x', folder=rid, path=path, app_run=True, check=dict(verdict='RELEASE OK')))
        return path

    def accept(self, rid):
        self.c.execute("INSERT INTO open_demand (plan_id, model, so, mo, assy, planned_units, cut_units, open_units, due, source_plan, status, cut_source, cut_confidence, updated_at) VALUES (?, 'M', '', '', 'TN', 1, 0, 1, '', '', 'open', 'assumed', 'Medium', 'x')", (rid,))

    def view(self, *a): return T.view(self.cfg, self.c, *a)
    def count(self, n, thk=5, sheet='1220x2440', **kw): return T.set_stock(self.c, dict(material='MS HR', thk=thk, sheet=sheet, count=n, **kw))
    def row(self, v, thk=5): return next(r for r in v['stock'] if r['thk'] == thk)
    def done(self, name, *a, **kw): return T.set_done(self.cfg, self.c, name, *a, **kw)

    # ---- whole assemblies (D259)
    def whole_plan(self, days=(D1, D2)):
        """16 Dec: two sheets of sides, one of ribs, one of beams; the core of 17 Dec is pulled ahead of its day"""
        row = lambda model, mo, assy, part, thk, units, qty, day=D1: {'Day': day[0], 'Model (BOM)': model, 'MO': mo, 'Assy': assy, 'Part': part, 'Thk (mm)': thk, 'Units': units, 'Qty (pcs)': qty, 'Cut already (pcs)': 0}
        rows = [row('M1', 'MO/1', 'TN', 'Side (500×400)', 5, 2, 4), row('M2', 'MO/2', 'TN', 'Beam', 5, 1, 2), row('M1', 'MO/1', 'TN', 'Rib', 3, 2, 2), row('M3', 'MO/3', 'TN', f'Foot - pull-ahead from {D2[0]}', 3, 0, 1), row('M3', 'MO/3', 'TN', 'Plate', 5, 1, 1, D2)]
        path = self.plan('R1', [piece(D1, 1, 1, repeat=4), piece(D1, 1, 2, model='M2', part='Beam', layout=2, repeat=2), piece(D1, 2, 3, part='Rib', thk=3, repeat=2),
                                piece(D1, 2, 4, model='M3', part='Foot', thk=3, layout=2, repeat=1), piece(D2, 1, 1, model='M3', part='Plate', repeat=1)], days=days, bodor=rows)
        folder = os.path.join(self.root, os.path.dirname(path)); put(os.path.join(folder, '_run', 'out', 'pull_ahead.csv'), [dict(to_day=D1[0], from_day=D2[0], thk_mm=3, model='M3', mo='MO/3', assy='TN', part='Foot', pieces=1)], ('to_day', 'from_day', 'thk_mm', 'model', 'mo', 'assy', 'part', 'pieces'))
        return path

    def test_a_piece_pulled_from_a_day_not_made_is_no_assembly(self):
        self.whole_plan((D1,)); a = self.view()['assemblies']; self.assertEqual((a['units'], {r['model'] for r in a['open']}), (3, {'M1', 'M2'}))
        self.assertNotIn('M3', {c['model'] for p in self.view()['lasers'][0]['programs'] for c in p['closes']})
        for n in ('16Dec-N01-L01', '16Dec-N01-L02', '16Dec-N02-L01', '16Dec-N02-L02'): self.done(n)
        a = self.view()['assemblies']; self.assertEqual((a['units'], a['whole'], a['open']), (3, 3, []))

    def test_units_all_pulled_ahead_keep_their_number(self):
        path = self.whole_plan(); folder = os.path.join(self.root, os.path.dirname(path))
        put(os.path.join(folder, 'demand_days.csv'), [dict(day=D2[0], model='M4', mo='MO/4', assy='CF', units=5)], ('day', 'model', 'mo', 'assy', 'units'))
        put(os.path.join(folder, '_run', 'out', 'pull_ahead.csv'), [dict(to_day=D1[0], from_day=D2[0], thk_mm=5, model='M4', mo='MO/4', assy='CF', part='Rib', pieces=10)], ('to_day', 'from_day', 'thk_mm', 'model', 'mo', 'assy', 'part', 'pieces'))
        r = next(r for r in self.view(None, D2[1])['assemblies']['open'] if r['model'] == 'M4'); self.assertEqual((r['open'], r['units'], r['day']), (5, 5, D2[1]))

    def test_the_order_of_a_day_makes_assemblies_whole(self):
        path = self.whole_plan(); v = self.view(); ps = v['lasers'][0]['programs']
        self.assertEqual([(p['name'], p['turn']) for p in ps], [('16Dec-N01-L02', 1), ('16Dec-N01-L01', 2), ('16Dec-N02-L01', 3), ('16Dec-N02-L02', 4)])
        self.assertEqual([[(c['model'], c['units']) for c in p['closes']] for p in ps], [[('M2', 1)], [], [('M1', 2)], []]); self.assertEqual(v['order'], 'whole')
        self.assertEqual([p['name'] for p in self.view(None, None, 'plate')['lasers'][0]['programs']], ['16Dec-N01-L01', '16Dec-N01-L02', '16Dec-N02-L01', '16Dec-N02-L02'])
        with self.assertRaises(ValueError): self.view(None, None, 'x')
        self.done('16Dec-N01-L02'); self.assertEqual([p['turn'] for p in self.view()['lasers'][0]['programs']], [1, 2, 3, 4])          # what is cut does not renumber the papers
        # an order that is late goes before one that closes sooner
        with open(os.path.join(self.root, os.path.dirname(path), 'demand_all.csv'), 'w', newline='') as f: w = csv.writer(f); w.writerows([('model', 'mo', 'assy', 'due'), ('M1', 'MO/1', 'TN', '2026-12-01')])
        now = [p['name'] for p in self.view()['lasers'][0]['programs']]; self.assertGreater(now.index('16Dec-N01-L02'), max(now.index('16Dec-N01-L01'), now.index('16Dec-N02-L01')))

    def test_what_an_open_assembly_lacks(self):
        self.whole_plan(); a = self.view()['assemblies']; self.assertEqual((a['units'], a['whole']), (3, 0))
        self.done('16Dec-N01-L01', 3); self.done('16Dec-N02-L01'); self.done('16Dec-N01-L02'); a = self.view()['assemblies']; r, = a['open']
        self.assertEqual((a['whole'], r['model'], r['mo'], r['open'], r['units']), (2, 'M1', 'MO/1', 1, 2)); self.assertEqual(r['lacks'], [dict(part='Side (500×400)', thk=5.0, pieces=1, programs=['16Dec-N01-L01'])])
        later = self.view(None, D2[1])['assemblies']; self.assertEqual({(x['model'], len(x['lacks'])) for x in later['open']}, {('M1', 1), ('M3', 2)})       # the days before are in it, a pulled piece is of its own day
        self.assertEqual([x['programs'] for r in later['open'] if r['model'] == 'M3' for x in r['lacks']], [['16Dec-N02-L02'], ['17Dec-N01-L01']])

    # ---- what a new nesting may take (D261)
    def test_a_new_nesting_gets_what_the_accepted_plans_leave(self):
        self.plan('R1', [piece(D1, 1, 1, repeat=3)], days=(D1,)); self.count(10); self.count(4, thk=3)
        of = lambda: {x['thk']: (x['have'], x['kept'], x['free']) for x in T.free(self.cfg, self.c)[0]}
        self.assertEqual(of(), {5.0: (10, 0, 10), 3.0: (4, 0, 4)})                      # a plan that is not accepted keeps nothing
        self.accept('R1'); self.assertEqual(of(), {5.0: (10, 3, 7), 3.0: (4, 0, 4)})
        self.done('16Dec-N01-L01', sheets=1); self.assertEqual(of()[5.0], (9, 2, 7))        # a sheet that is cut is off both
        self.count(1); self.assertEqual(of()[5.0], (1, 2, 0))
        with mock.patch.object(T, '_days', side_effect=ValueError('broken')): rows, unread = T.free(self.cfg, self.c)
        self.assertEqual((rows[0]['kept'], unread), (0, ['WEEK-50: broken']))

    # ---- the programs
    def test_an_order_is_read_from_the_rows_of_its_own_day(self):
        b = lambda d, mo, part='Side (500×400)': {'Day': d[0], 'Model (BOM)': 'M1', 'Assy': 'TN', 'Part': part, 'MO': mo}
        self.plan('R1', [piece(D1, 1, 1), piece(D2, 1, 1, part='Side (500×400) - pull-ahead from 18-Dec Fri'), piece(D2, 1, 2, x=600)], days=(D1, D2), bodor=[b(D1, 'MO/1'), b(D1, 'MO/9'), b(D2, 'MO/2'), b(D2, 'MO/3', 'Another')])
        one = self.view(None, D1[1])['lasers'][0]['programs'][0]; two = self.view(None, D2[1])['lasers'][0]['programs'][0]
        self.assertEqual([(o['letter'], o['mo']) for o in one['orders']], [('A', 'MO/1')])
        self.assertEqual({(o['mo']) for o in two['orders']}, {'MO/2', ''})          # a row that is another part gives no order, never a wrong one
        self.assertEqual((one['name'], one['sheet'], one['runs'], one['left'], two['parts'][0]['part']), ('16Dec-N01-L01', '1220x2440', 3, 3, 'Side (500×400)'))

    def test_the_newest_nesting_of_a_day_stands_and_a_day_without_one_is_an_estimate(self):
        self.plan('R1', days=(D1, D2), issue={D1[0]: [dict(machine='Bodor 1', material='MS HR', thk=5, size='1220 x 2440', issue=9)], D2[0]: [dict(machine='Bodor 1', material='MS HR', thk=5, size='1220 x 2440', issue=7), dict(machine='Total', issue=7)]})
        self.plan('R2', [piece(D1, 1, 1, repeat=3)], nest_of='R1'); self.plan('R3', [piece(D1, 1, 1, repeat=4)], nest_of='R1')
        v = self.view()
        self.assertEqual([(p['id'], p['nested']) for p in v['plans']], [('R1', True)])
        self.assertEqual([(d['day'], d['nested'], d['sheets']) for d in v['days']], [(D1[1], True, 4), (D2[1], False, 7)])
        self.assertEqual((self.row(v)['need'], self.row(v)['plan_need'], self.row(v)['estimate']), (4, 11, False)); self.assertTrue(self.row(self.view(None, D2[1]))['estimate'])
        with self.assertRaises(FileNotFoundError): self.view(None, '2026-12-20')
        with self.assertRaises(FileNotFoundError): self.view('R9')
        self.assertEqual(self.view('R2')['plan'], 'R1')

    def test_the_next_shift(self):
        self.plan('R1', [piece(D1, 1, 1, layout=k, repeat=20, x=k) for k in range(1, 5)] + [piece(D1, 2, 1, machine='Bodor 2', repeat=400)])
        a, b = self.view()['lasers']; m = a['programs'][0]['minutes']
        # 1800 mm at 35 % of the library's speed for 5 mm on this laser, one pierce, 8 min of handling a standard sheet
        self.assertGreater(m, 10); self.assertLess(m, 10.4); self.assertEqual(a['shift_h'], 11)
        self.assertEqual([p['next'] for p in a['programs']], [True] * int(660 // (20 * m)) + [False] * (4 - int(660 // (20 * m)))); self.assertEqual([p['next'] for p in b['programs']], [True])      # longer than a shift: still the next one

    def test_round_holes_take_their_time(self):
        """they lie beside the shape of a piece: the placements carry how many and how long; a nesting made before has no such column"""
        ct, tab, mach = T._times(self.cfg); r = dict(piece(D1, 1, 1), thk_mm=5); at = lambda **kw: T._minutes(self.cfg, 'Bodor 1', 'MS HR', 5, '1220x2440', [dict(r, **kw)] * 2)
        speed, pierce, _ = ct.figure(tab, T.capacity._bodor_id('Bodor 1'), ct.material_class('MS HR'), 5); more = sum(ct.terms(2 * 4000, 2 * 40, speed, pierce, mach[T.capacity._bodor_id('Bodor 1')][0]))
        self.assertGreater(more, 1); self.assertAlmostEqual(at(round_n='40', round_mm='4000.0') - at(), more, delta=0.11); self.assertEqual(at(round_n='', round_mm=''), at())

    def test_a_free_nesting_is_one_day(self):
        f = os.path.join(self.free, 'F20261231-061500'); os.makedirs(os.path.join(f, 'out')); r = piece(D1, 1, 4, repeat=2)
        put(os.path.join(f, 'out', 'nest_placements.csv'), [r]); put(os.path.join(f, 'out', 'nest_blocks.csv'), [r])
        with open(os.path.join(f, 'job.json'), 'w') as h: json.dump(dict(method='repeat_fill', created='2026-12-31T06:15:00', lines=[dict(model='M1', assy='TN', part='Side', thk=5, mat='MS HR', size='1220x2440', qty=2, units=1)]), h)
        with open(os.path.join(f, 'out', 'result.json'), 'w') as h: json.dump(dict(totals={}, seconds=1, blocks=[dict(block=r['block'], parts=[dict(no=4, mo='MO/7')])]), h)
        v = self.view(); p = v['lasers'][0]['programs'][0]
        self.assertEqual((v['plan'], v['day'], p['name'], p['orders'][0]['mo']), ('F20261231-061500', '2026-12-31', 'F1231-0615-N01-L01', 'MO/7'))
        with open(os.path.join(f, 'job.json')) as h: job = json.load(h)
        for draft, plans_ in ((dict(M1=dict(sign='x')), 0), ({}, 1)):                # of a drawing not confirmed: a trial, nothing is cut by it
            with open(os.path.join(f, 'job.json'), 'w') as h: json.dump(dict(job, draft=draft), h)
            free_nest._DONE.clear(); self.assertEqual(len(self.view()['plans']), plans_)
        self.done('f1231-0615 n1 l1'); self.assertEqual(self.view()['days'][0]['left'], 0)
        with self.assertRaisesRegex(RuntimeError, 'recorded as cut'): trash.delete_free_nest(self.cfg, 'F20261231-061500', self.c)
        with mock.patch.object(free_nest, 'KEEP', 0), mock.patch.dict(os.environ, ATC_DB_PATH=os.path.join(self.root, 'atc.db')):
            free_nest._prune(); self.assertTrue(os.path.isdir(f))
            T.undo(self.c, 1); free_nest._prune(); self.assertFalse(os.path.isdir(f))

    def test_two_orders_of_one_model_in_a_free_nesting(self):
        f = os.path.join(self.free, 'F20261231-061500'); os.makedirs(os.path.join(f, 'out')); r = piece(D1, 1, 4, repeat=5, part='Side')
        put(os.path.join(f, 'out', 'nest_placements.csv'), [r, dict(r, x_mm=600)]); put(os.path.join(f, 'out', 'nest_blocks.csv'), [r])
        line = dict(model='M1', assy='TN', part='Side', thk=5, mat='MS HR', size='1220x2440', qty=5, units=5)
        with open(os.path.join(f, 'job.json'), 'w') as h: json.dump(dict(method='repeat_fill', created='2026-12-31T06:15:00', lines=[dict(line, order=0), dict(line, order=1), dict(line, assy='', part='Loose', qty=40, units=0), dict(line, order=1, part='Rib', qty=7, units=0)]), h)
        with open(os.path.join(f, 'out', 'result.json'), 'w') as h: json.dump(dict(totals={}, seconds=1, blocks=[dict(block=r['block'], parts=[dict(no=4)])]), h)
        a = self.view()['assemblies']; self.assertEqual((a['units'], a['whole'], [x['order'] for x in a['open']]), (10, 0, [0, 1]))
        self.done('F1231-0615 n1 l1', 3); a = self.view()['assemblies']; self.assertEqual((a['whole'], [(x['order'], x['open']) for x in a['open']]), (5, [(1, 5)]))          # a part with loose pieces on top has no units, and is lacking all the same

    # ---- the plate
    def test_stock_against_need(self):
        self.plan('R1', [piece(D1, 1, 1, repeat=5)] + [piece(D2, 1, 1, repeat=4)], days=(D1, D2)); r = self.row(self.view())
        self.assertEqual((r['have'], r['short'], r['need'], r['plan_need']), (None, None, 5, 9))        # nobody counted: not checked
        self.count(0); r = self.row(self.view()); self.assertEqual((r['have'], r['short']), (0, 5))
        self.count(7); r = self.row(self.view()); self.assertEqual((r['short'], r['first_short']), (0, dict(day=D2[1], short=2)))
        self.assertEqual(self.row(self.view(None, D2[1]))['short'], 2)
        T.set_stock(self.c, dict(material='ms hr', thk='5.0', sheet='2440 X 1220', received=2)); self.assertIsNone(self.row(self.view())['first_short'])
        self.count(None); self.assertIsNone(self.row(self.view())['have'])

    def test_accepted_plans_take_the_plate_first_by_day(self):
        self.plan('R1', [piece(D2, 1, 1, repeat=4)], days=(D2,)); self.plan('R2', [piece(D1, 1, 1, repeat=3)], made='2026-12-11'); self.accept('R1'); self.count(5)
        r = self.row(self.view('R2')); self.assertEqual((r['reserved'], r['short'], self.view()['plan']), (4, 2, 'R1'))       # not accepted: after all of them
        self.accept('R2'); self.assertEqual((self.row(self.view('R2'))['short'], self.row(self.view('R1'))['short']), (0, 2))        # both accepted: the earlier day first
        self.c.execute("UPDATE open_demand SET actual_at='x' WHERE plan_id='R2'"); self.assertEqual(self.row(self.view('R1'))['short'], 0)     # its week is over

    def test_a_refused_count_changes_nothing(self):
        for bad, why in ((dict(count=-1), 'from 0'), (dict(count='3.5'), 'whole'), (dict(count=''), 'whole'), (dict(count=True), 'whole'), (dict(count='nan'), 'whole'), (dict(), 'Give count'), (dict(count=1, received=1), 'Give count'),
                         (dict(received=0), 'from 1'), (dict(received=4), 'never counted'), (dict(count=1, material='Gold'), 'Material'), (dict(count=1, thk='x'), 'Thickness'), (dict(count=1, sheet='A4'), 'Sheet size')):
            with self.assertRaisesRegex(ValueError, why): T.set_stock(self.c, {**dict(material='MS HR', thk=5, sheet='1220x2440'), **bad})
        self.assertEqual(self.c.execute('SELECT COUNT(*) FROM plate_counts').fetchone()[0], 0)
        a = self.count(5, seen=None)
        with self.assertRaisesRegex(RuntimeError, '5 now'): self.count(6, seen=None)
        self.plan('R1', [piece(D1, 1, 1)]); x = self.done('16Dec-N01-L01', 1)       # a cut, and one taken back, change the figure too
        with self.assertRaisesRegex(RuntimeError, '4 now'): self.count(6, seen=a['seen'])
        a = T.stock_list(self.cfg, self.c)['stock'][0]; T.undo(self.c, x['id'])
        with self.assertRaisesRegex(RuntimeError, '5 now'): self.count(6, seen=a['seen'])
        a = T.stock_list(self.cfg, self.c)['stock'][0]; self.count(6, seen=a['seen']); self.assertEqual(T.on_hand(self.c)[('MS HR', 5.0, '1220x2440')]['have'], 6)

    # ---- done
    def test_done_takes_the_sheets_off_and_a_part_of_it_leaves_it_open(self):
        self.plan('R1', [piece(D1, 1, 1, repeat=3)]); self.count(10)
        r = self.done('16dec n1 l1', 1, 42); self.assertEqual((r['cut'], r['left'], r['have']), (1, 2, 9))
        for bad, why in ((dict(sheets=3), '2 sheets left'), (dict(sheets=0), 'whole'), (dict(minutes=0), 'Minutes'), (dict(minutes='x'), 'Minutes')):
            with self.assertRaisesRegex(ValueError, why): self.done('16Dec-N01-L01', **bad)
        with self.assertRaisesRegex(RuntimeError, 'changed meanwhile'): self.done('16Dec-N01-L01', 1, cut_before=0)
        p = self.view()['lasers'][0]['programs'][0]; self.assertEqual((p['cut'], p['left'], p['cuts'][0]['minutes']), (1, 2, 42)); self.assertEqual(self.row(self.view())['need'], 2)
        self.assertEqual(self.done(p['file'], cut_before=1)['have'], 7)          # by the file's name; none said = all that is left
        with self.assertRaisesRegex(RuntimeError, 'already'): self.done('16Dec-N01-L01')
        self.assertEqual(T.set_time(self.c, 2, 80)['minutes'], 80); self.assertEqual(T.cuts(self.c)[0]['pieces'], [dict(model='M1', mo='', assy='TN', part='Side (500×400)', qty=1)])

    def test_taken_back_gives_the_sheets_back_but_not_over_a_later_count(self):
        self.plan('R1', [piece(D1, 1, 1, repeat=3)]); self.count(10); a = self.done('16Dec-N01-L01', 1); self.assertEqual((T.undo(self.c, a['id'])['have'], T.on_hand(self.c)[('MS HR', 5.0, '1220x2440')]['have']), (10, 10))
        b = self.done('16Dec-N01-L01', 2); self.count(9); r = T.undo(self.c, b['id']); self.assertEqual((r['have'], r['given_back']), (9, False))
        with self.assertRaisesRegex(RuntimeError, 'already'): T.undo(self.c, b['id'])
        with self.assertRaises(FileNotFoundError): T.undo(self.c, 99)
        self.assertEqual([m['what'] for m in T.stock_list(self.cfg, self.c)['moves']].count('taken back'), 2)
        self.assertEqual(self.c.execute("SELECT COUNT(*) FROM audit_log WHERE table_name='program_cuts'").fetchone()[0], 4)

    def test_a_new_nesting(self):
        path = self.plan('R1', days=(D1, D2)); self.plan('R2', [piece(D1, 1, 1), piece(D1, 1, 1, layout=2, x=7)], nest_of='R1'); old = self.view()['lasers'][0]['programs']
        self.done(old[0]['id'], 1); self.done(old[1]['id'], 1)
        with self.assertRaisesRegex(T.CutAlready, '2 sheet'): T.before_nest(self.c, 'R1', None)
        T.before_nest(self.c, 'R1', [D2[1]])           # the day after has nothing cut
        T.before_replan(self.c, 'R1', D1[1])           # it keeps the day that was cut
        with self.assertRaisesRegex(T.CutAlready, D1[1]): T.before_replan(self.c, 'R1', '2026-12-15')
        self.assertIn('recorded as cut', trash._refusal(self.cfg, self.c, path)['reason'])
        self.plan('R3', [piece(D1, 1, 1), piece(D1, 1, 1, layout=2, x=99)], nest_of='R1'); v = self.view(); new = v['lasers'][0]['programs']
        self.assertEqual([p['cut'] for p in new], [1, 0]); self.assertEqual([c['program'] for c in v['other_cuts']], ['16Dec-N01-L02'])       # the same sheet keeps its cut, another does not take it
        with self.assertRaisesRegex(FileNotFoundError, 'nested again'): self.done(old[1]['id'])

    def test_a_day_nested_again_can_take_pieces_of_a_later_day_that_was_cut(self):
        self.plan('R1', days=(D1, D2)); self.plan('R2', [piece(D1, 1, 1), piece(D2, 1, 1)], nest_of='R1', days=(D1, D2)); self.done('17Dec-N01-L01', 1)
        with self.assertRaisesRegex(T.CutAlready, D2[1]): T.before_nest(self.c, 'R1', [D1[1]])

    def test_a_plan_planned_again_keeps_only_its_days_up_to_the_frozen_one(self):
        self.plan('R1', [piece(D1, 1, 1, repeat=5), piece(D2, 1, 1, repeat=5)], days=(D1, D2)); self.accept('R1'); self.done('17Dec-N01-L01', 1); self.plan('R2', [piece(D2, 1, 1, repeat=5, x=3)], days=(D2,)); self.accept('R2'); self.count(10)
        self.assertEqual(self.row(self.view('R2'))['short'], 4)                    # both plans hold the day until the new one took it over
        self.c.execute("INSERT INTO plan_replans VALUES ('R1', 'R2', ?, 'x')", (D1[1],))
        v = self.view('R2'); r = self.row(v); self.assertEqual((r['need'], r['reserved'], r['short'], r['first_short']), (5, 5, 0, None))
        v = self.view('R1'); self.assertEqual([d['day'] for d in v['days']], [D1[1]]); self.assertEqual([(c['program'], c['sheets']) for c in v['other_cuts']], [('17Dec-N01-L01', 1)])
        with self.assertRaises(FileNotFoundError): self.view('R1', D2[1])

    def test_one_name_in_two_plans(self):
        self.plan('R1', [piece(D1, 1, 1)]); self.plan('R2', [piece(D1, 1, 1, model='M2')], made='2026-12-11')
        with self.assertRaisesRegex(ValueError, 'say which plan'): self.done('16Dec-N01-L01')
        self.accept('R1'); self.assertEqual(self.done('16Dec-N01-L01', 1)['plan'], 'R1'); self.assertEqual(self.done('16Dec-N01-L01', 1, plan='R2')['plan'], 'R2')
        with self.assertRaises(FileNotFoundError): self.done('N1')

    # ---- the paper
    def test_papers(self):
        import pypdf, io
        hole = 'POLYGON ((0 0, 500 0, 500 400, 0 400, 0 0), (10 10, 60 10, 60 60, 10 60, 10 10))'
        self.plan('R1', [piece(D1, 1, k, model=f'M{k}', part=f'Part {k}', x=k * 5, geom=hole if k == 1 else '') for k in range(1, 61)])
        data, name = T.papers(self.cfg, self.c, '16Dec-N01-L01'); book = pypdf.PdfReader(io.BytesIO(data)); text = [p.extract_text() for p in book.pages]
        self.assertEqual(len(text), 2); self.assertIn('16Dec-N01-L01', text[1]); self.assertIn('BH1', text[1]); self.assertIn('next page', text[0]); self.assertIn('Started', text[1])      # 60 orders: A to BH, none left out
        self.assertEqual(sum(len(re.findall(r'Part \d', t)) for t in text), 60); self.assertEqual(name, 'Papers_16Dec-N01-L01.pdf')
        for bad in ('', ' , '):
            with self.assertRaises(ValueError): T.papers(self.cfg, self.c, bad)

    def test_the_sheet_is_turned_and_never_mirrored(self):
        import matplotlib.figure as F
        from shapely.geometry import Polygon
        ax = F.Figure().add_axes((0, 0, 1, 1)); g = Polygon([(0, 0), (300, 0), (0, 900)])         # an L of three corners, seen on the machine with y up
        sheet_paper._sheet(ax, dict(sheet='1220x2440', orders=[dict(letter='A')]), [('A1', g)], 0)
        (ax_, ay), (bx, by), (cx, cy) = ax.patches[1].get_path().vertices[:3]; turn = (bx - ax_) * (cy - ay) - (by - ay) * (cx - ax_)
        self.assertLess(turn, 0)          # the page's y goes down: a turn that is not mirrored changes the sign


if __name__ == '__main__': unittest.main()
