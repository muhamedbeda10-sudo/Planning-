"""A1 to A4: the lab by hand, the tools, the conversation with a model that follows a script, and the Claude client against a
transport that answers here. Nothing goes over the network. The client's tests need the package anthropic."""
import contextlib
import csv
import errno
import io
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from dataclasses import replace
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(os.path.dirname(HERE)))

from nestlab.copilot import (TOOLS, Budget, Call, Claude, Config, Copilot, LabError, Reply, Unavailable, Usage, load, unsourced, use)  # noqa: E402
from nestlab.copilot.__main__ import main                              # noqa: E402
from nestlab.copilot.lab import _hold, no_paths                                # noqa: E402
from nestlab.place import EngineError, Rectangles                       # noqa: E402
from nestlab.rules import LineRule, Margins, Profile                    # noqa: E402

try: import anthropic
except ImportError: anthropic = None

HEAD = 'part_id model_id plan_group design_code assembly part_name size_text thk_mm L_mm W_mm area_mm2 material qty_per_assy qty_per_unit kind machine in_cut_set source drawing confidence'.split()
A, B = '10001E11M11', '10002E11M11'
#        id, model, assembly, thickness, length, width, for a unit, sure
PARTS = (('A-1', A, 'CF', 4, 100, 60, 1, True), ('A-2', A, 'TN', 4, 50, 40, 1, True), ('A-3', A, 'TN', 5, 100, 50, 1, True), ('B-1', B, 'CF', 4, 100, 40, 1, True), ('B-2', B, 'CF', 4, 50, 20, 2, False))


def write(where, **more):
    path = lambda n: os.path.join(where, n)
    with open(path('table.csv'), 'w', newline='') as f:
        w = csv.DictWriter(f, HEAD); w.writeheader()
        for i, m, g, t, l, b, n, _ in PARTS: w.writerow(dict.fromkeys(HEAD, '') | dict(part_id=i, model_id=m, plan_group=g, part_name=i, thk_mm=t, L_mm=l, W_mm=b, material='MS HR', qty_per_unit=n, kind='Sheet part', in_cut_set='Yes', confidence='High'))
    with open(path('index.csv'), 'w', newline='') as f: csv.writer(f).writerows([['part_id', 'geom_id', 'geometry_confidence', 'net_area_mm2', 'nest_check'], *([p[0], p[0], 'High' if p[7] else 'Low', '', ''] for p in PARTS)])
    with open(path('shapes.json'), 'w') as f: json.dump({p[0]: {'outer': [[0, 0], [p[4], 0], [p[4], p[5]], [0, p[5]]], 'holes': [], 'circles': []} for p in PARTS}, f)
    with open(path('operator.json'), 'w') as f: json.dump({'programs': [{'file': 'x/one.nsds', 'thk': 4.0, 'mat': 'MS HR', 'W': 100.0, 'H': 200.0, 'plan': 7, 'models': [A], 'pieces': [{'area': 6000.0}] * 3}]}, f)
    with open(path('profile.json'), 'w') as f: f.write(Profile('factory', lines=LineRule(sheet_edge=True)).to_json())
    d = {'table': 'table.csv', 'index': 'index.csv', 'shapes': 'shapes.json', 'patterns': 'operator.json', 'folder': 'kept', 'profiles': {'factory': 'profile.json'}, 'sheets': {'4mm MS': ['100x100', '200x100'], '5mm MS': ['100x100']},
         'units': {A: {'CF': 4, 'TN': 5}}} | more
    with open(path('settings.json'), 'w') as f: json.dump(d, f)
    return path('settings.json')


class Case(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory(); self.addCleanup(d.cleanup); self.folder = d.name
        keep = os.environ.pop('NESTBOLT', None)                                # boxes are enough here
        if keep: self.addCleanup(os.environ.__setitem__, 'NESTBOLT', keep)

    def lab(self, **more): return load(write(self.folder, **more))

    def done(self, lab, **c):
        e = lab.run(lab.configure(Config(**{'model': A, 'units': 4, **c}))['id'])
        self.assertEqual(e['status'], 'done', e['why'])
        return e


class ByHand(Case):                                                       # A1
    def test_an_experiment(self):
        lab = self.lab()
        e = self.done(lab, strategy='operator')
        self.assertEqual((e['progress'], e['totals']), ('2 of 2 stocks', {'complete': 4, 'kept_back_by': [], 'sheets': 6, 'programs': 2, 'utilisation': round((4 * 8000 + 4 * 5000) / 60000, 4), 'cut_length': e['totals']['cut_length'], 'pierces': e['totals']['pierces'], 'pulled': 0, 'ok': True}))
        self.assertEqual([(s, r['sheets'], r['kit']) for s, r in e['by_stock'].items()], [('4mm MS', 4, 1), ('5mm MS', 2, 2)])
        self.assertEqual(lab.completeness(e['id'])['complete'], 4); self.assertEqual(lab.validation(e['id'])['by_stock']['4mm MS']['violations'], {})
        self.assertAlmostEqual(lab.utilisation(e['id'])['by_stock'][0]['waste_m2'], 0.008)
        self.assertEqual(len(lab.pictures(e['id'], os.path.join(self.folder, 'png'))), 2)

    def test_the_same_settings_are_the_same_experiment(self):
        lab = self.lab(); a, b = lab.configure(Config(A, 4)), lab.configure(Config(A, 4, stocks=None, seconds=10), by='copilot')
        self.assertEqual(a, b); self.assertNotEqual(a['id'], lab.configure(Config(A, 5))['id'])
        lab.run(a['id']); lab._begin = None                               # a finished one is not laid again
        self.assertEqual(lab.run(a['id'])['status'], 'done')

    def test_kept(self):
        lab = self.lab(); e = self.done(lab)
        lab.propose('preference', 'few programs')
        again = self.lab()
        self.assertEqual(again.results(e['id']), lab.results(e['id'])); self.assertEqual(again.proposals(), lab.proposals()); self.assertEqual(len(again.experiments(A)), 1); self.assertEqual(again.experiments(B), [])
        with self.assertRaisesRegex(LabError, 'not kept'): again.pictures(e['id'], self.folder)
        path = os.path.join(self.folder, 'kept', e['id'] + '.json')
        with open(path) as f: self.assertNotIn('outer', f.read())
        with open(path, 'w') as f: f.write('{')
        self.assertEqual((self.lab().damaged, self.lab().experiments()), ([e['id'] + '.json'], []))

    def test_other_data_is_another_experiment(self):
        lab = self.lab(); id = lab.configure(Config(A, 4))['id']
        with open(os.path.join(self.folder, 'profile.json'), 'w') as f: f.write(Profile('factory', Margins.all(1.0)).to_json())
        with self.assertRaisesRegex(LabError, 'changed since'): load(os.path.join(self.folder, 'settings.json')).run(id)

    def test_what_is_not_approved(self):
        lab = self.lab()
        for c, why in ((Config('x', 1), 'no model'), (Config(A, 0), 'units'), (Config(A, True), 'units'), (Config(A, 1001), 'units'), (Config(A, 1, strategy='x'), 'strategy'), (Config(A, 1, profile='x'), 'profile'), (Config(A, 1, engine='x'), 'engine'), (Config(A, 1, sheet='300x300'), 'not approved'),
                       (Config(A, 1, sheet='200x100'), '5mm MS'), (Config(A, 1, stocks=('9mm MS',)), 'has no parts'), (Config(A, 1, assemblies=('XX',)), 'no parts'), (Config(A, 2, kit=3), 'kit'), (Config(A, 2, strategy='hybrid', kit=1), 'no kit'), (Config(A, 1, seconds=61), 'seconds'), (Config(A, 1, seconds=float('nan')), 'seconds'),
                       (Config(A, 1, seed=-1), 'seed'), (Config(A, 1, strategy='operator', later=((A, 1, 1),)), 'takes nothing'), (Config(A, 1, later=((A, 1, 0),)), 'day'), (Config(A, 1, later=((A, 1, 1), (A, 2, 1))), 'twice'), (Config(B, 1), 'a person has to decide'), (Config(A, 1, later=((B, 1, 1),)), 'a person has to decide')):
            self.assertRegex((lab.check(c) or [''])[0], why); self.assertRaises(LabError, lab.configure, c)
        self.assertEqual((lab.experiments(), lab.check(Config(A, 1, sheet='200x100', stocks=('4mm MS',)))), ([], []))
        self.assertRegex(self.lab(sheets={'4mm MS': ['100x100']}).check(Config(A, 1))[0], 'no sheet size')

    def test_open_parts(self):
        """What a person decided is used, and what waits is named."""
        lab = self.lab()
        self.assertEqual(lab.parts(B)['waiting_for_a_person'], ['B-2']); self.assertEqual(lab.parts(A)['waiting_for_a_person'], [])
        for told, pieces in (({'accept': ['B-2']}, 2), ({'accept': ['B-2'], 'given': {'B-2': 3}}, 3), ({'leave': ['B-2']}, 0)):
            lab = self.lab(parts={B: told}, folder=None)
            self.assertEqual(lab.parts(B)['waiting_for_a_person'], [])
            e = self.done(lab, model=B, units=1)
            self.assertAlmostEqual(e['totals']['utilisation'], (4000 + 1000 * pieces) / 10000)

    def test_later_work(self):
        lab = self.lab(fillers={B: ['B-1']}, parts={B: {'accept': ['B-2']}})
        e = self.done(lab, units=1, strategy='repeat_fill', stocks=('4mm MS',), later=((A, 1, 1), (B, 1, 2)))
        self.assertEqual((e['totals']['pulled'], e['by_stock']['4mm MS']['later_left']), (1, 4))         # the half that is free takes A-2; B-1 is too long for the rest
        self.assertEqual(self.done(lab, units=1, stocks=('4mm MS',))['totals']['pulled'], 0)

    def test_compare_and_recommend(self):
        lab = self.lab(); a, b = self.done(lab, stocks=('4mm MS',)), self.done(lab, stocks=('4mm MS',), sheet='200x100')
        c = lab.compare([a['id'], b['id']], operator=True)
        self.assertEqual((c['against_the_first'][0]['sheets'], c['best_of_each']['sheets']), (-2, [b['id']])); self.assertEqual(c['operator']['programs'], [{'file': 'one.nsds', 'thickness': 4.0, 'material': 'MS HR', 'sheet': '200x100', 'runs': 7, 'pieces': 3, 'utilisation': 0.9}])
        r = lab.recommend([a['id'], b['id']], ['sheets'])
        self.assertEqual((r['recommended'], r['ranking'][1]['behind_the_first'], r['ranking'][1]['no_better_in_anything_than']), (b['id'], {'sheets': 2}, b['id']))
        self.assertEqual(lab.recommend([a['id'], b['id']], ['complete'])['equal'], [b['id']])
        lab._experiments[b['id']]['totals']['ok'] = False
        r = lab.recommend([a['id'], b['id']], ['sheets'])
        self.assertEqual((r['recommended'], [x['id'] for x in r['left_out']]), (a['id'], [b['id']])); self.assertEqual(lab.compare([a['id'], b['id']])['best_of_each']['sheets'], [a['id']])
        other = self.done(lab, units=3, stocks=('4mm MS',)); fresh = lab.configure(Config(A, 9))
        for bad in (lambda: lab.compare([a['id'], other['id']]), lambda: lab.compare([]), lambda: lab.compare([a['id']] * 2), lambda: lab.compare(['E0']), lambda: lab.compare([fresh['id']]), lambda: lab.recommend([a['id']], ['x']), lambda: lab.recommend([a['id']], [])):
            with self.assertRaises(LabError): bad()

    def test_a_failure_is_told(self):
        lab = self.lab(); id = lab.configure(Config(A, 1))['id']
        for x, why in ((EngineError('it is gone'), 'it is gone'), (RuntimeError('odd'), 'RuntimeError: odd')):
            lab._ready[id]['engines'] = [type('E', (), {'name': 'e', 'version': '1', 'place': lambda self, *a, x=x: (_ for _ in ()).throw(x)})()]
            r = lab.run(id); self.assertEqual(r['status'], 'failed'); self.assertIn(why, r['why'])
        lab._ready[id]['engines'] = [Rectangles()]
        self.assertEqual(lab.run(id)['status'], 'done')

    def test_progress(self):
        lab, go = self.lab(), threading.Event(); id = lab.configure(Config(A, 1))['id']

        class Slow(Rectangles):
            def place(self, *a): go.wait(10); return super().place(*a)
        lab._ready[id]['engines'] = [Slow()]
        r = lab.run(id, wait=0.05); self.assertEqual((r['status'], r['progress']), ('running', '0 of 2 stocks'))
        other = self.lab(); self.assertEqual(other.results(id)['status'], 'running')           # another program sees it and does not lay it again
        self.assertEqual(other.run(id, wait=0.3)['status'], 'running'); self.assertEqual(other._running, {})
        with self.assertRaisesRegex(LabError, 'is running'): lab.compare([id])
        go.set(); self.assertEqual(lab.run(id)['status'], 'done'); self.assertEqual(other.run(id)['status'], 'done')

    def test_a_person_decides(self):
        lab = self.lab(); p = lab.propose('preference', ' few programs '); lab.propose('rule', 'gap 2 mm')
        self.assertEqual((p['number'], lab.rules()['preferences']), (1, []))
        lab.decide(1, True, 'someone'); lab.decide(2, True, 'someone')
        self.assertEqual((lab.rules()['preferences'], lab.approved.profiles['factory'].gap), (['few programs'], 0.0))
        for bad in (lambda: lab.decide(1, False, 'x'), lambda: lab.decide(9, True, 'x'), lambda: lab.decide(2, True, ' '), lambda: lab.propose('x', 'y'), lambda: lab.propose('rule', ' ')):
            with self.assertRaises(LabError): bad()

    def test_two_programs_and_one_folder(self):
        a, b = self.lab(), self.lab()
        a.propose('preference', 'one'); b.propose('preference', 'two'); b.decide(1, True, 'someone'); a.propose('rule', 'three')
        self.assertEqual([(p['number'], p['text'], p['status']) for p in a.proposals()], [(1, 'one', 'approved'), (2, 'two', 'waits for a person'), (3, 'three', 'waits for a person')]); self.assertEqual((a.preferences(), a.proposals()), (['one'], b.proposals()))
        with self.assertRaisesRegex(LabError, 'already'): a.decide(1, False, 'someone else')
        e = self.done(a); self.assertEqual(b.experiments()[0]['totals'], e['totals'])
        self.assertFalse([n for n in os.listdir(a.folder) if n.endswith('.new')])

    def test_one_of_two_programs_lays_it(self):
        labs, laid = [self.lab() for _ in range(4)], []

        class Counted(Rectangles):
            def place(self, *a): laid.append(1); time.sleep(0.05); return super().place(*a)
        for lab in labs: id = lab.configure(Config(A, 1, strategy='operator'))['id']; lab._ready[id]['engines'] = [Counted()]
        ts = [threading.Thread(target=lab.run, args=(id,)) for lab in labs]
        for t in ts: t.start()
        for t in ts: t.join()
        self.assertEqual([lab.results(id)['status'] for lab in labs], ['done'] * 4)
        n = len(laid); self.assertEqual(sum(bool(lab._made.get(id)) for lab in labs), 1); alone = self.lab(folder=None); alone._ready = {alone.configure(Config(A, 1, strategy='operator'))['id']: labs[0]._ready[id]}
        laid.clear(); alone.run(id); self.assertEqual(n, len(laid))

    def test_a_program_that_was_killed(self):
        """It is seen at once, and the next run lays the experiment."""
        lab = self.lab(); id = lab.configure(Config(A, 1))['id']; path = os.path.join(lab.folder, id)
        with open(path + '.json') as f: e = json.load(f)
        with open(path + '.json', 'w') as f: json.dump(e | {'status': 'running'}, f)
        code = 'import sys, time; from nestlab.copilot.lab import _hold; h = _hold(sys.argv[1], 0); print("held", flush=True); time.sleep(60)'
        p = subprocess.Popen([sys.executable, '-c', code, path + '.lock'], stdout=subprocess.PIPE, text=True, env=os.environ | {'PYTHONPATH': os.pathsep.join(sys.path)}); self.addCleanup(p.stdout.close); self.addCleanup(p.kill)
        self.assertEqual(p.stdout.readline(), 'held\n'); other = self.lab()
        seen = []; prepare = other._prepare; other._prepare = lambda c: seen.append(c) or prepare(c)
        self.assertEqual((other.results(id)['status'], other.run(id, 0.5)['status'], seen), ('running', 'running', []))       # whoever only waits prepares nothing
        t = threading.Timer(0.3, p.kill); t.start(); self.assertEqual(other.run(id, 20)['status'], 'done'); t.join(); p.wait()
        with open(path + '.json') as f: e = json.load(f)
        with open(path + '.json', 'w') as f: json.dump(e | {'status': 'running'}, f)
        self.assertEqual(self.lab().results(id)['status'], 'failed'); self.assertEqual(self.lab().run(id)['status'], 'done')

    def test_a_folder_that_cannot_hold_files(self):
        lab = self.lab(); id = lab.configure(Config(A, 1))['id']
        with mock.patch('nestlab.copilot.lab.fcntl') as f:
            f.flock.side_effect = OSError(errno.ENOLCK, 'No locks available')
            with self.assertRaisesRegex(LabError, 'No locks available'): lab.run(id)
            self.assertEqual(self.lab().results(id)['status'], 'configured')

    @unittest.skipIf(os.name == 'nt', 'reading is not enough there')
    def test_a_lock_of_another_user(self):
        path = os.path.join(self.folder, 'x.lock'); opened = open

        def refuse(p, mode='r', **k):
            if p == path and 'a' in mode: raise PermissionError(13, 'no')
            return opened(p, mode, **k)
        opened(path, 'w').close()
        with mock.patch('builtins.open', refuse):
            with _hold(path, 0): self.assertIsNone(_hold(path, 0))
            _hold(path, 0).close()

    def test_a_full_disk(self):
        lab = self.lab(); id = lab.configure(Config(A, 1))['id']; store = lab._store

        def full(e):
            if e['status'] != 'running' or e['stocks']: raise OSError('no space left')
            store(e)
        lab._store = full; r = lab.run(id); self.assertEqual((r['status'], 'no space' in r['why']), ('failed', True))
        self.assertEqual(self.lab().results(id)['status'], 'failed')                 # it is not held any more
        lab._store = store; self.assertEqual(lab.run(id)['status'], 'done')

    def test_other_pieces_are_not_compared(self):
        a = self.done(self.lab(parts={B: {'accept': ['B-2']}}), model=B); lab = self.lab(parts={B: {'leave': ['B-2']}}); b = self.done(lab, model=B)
        self.assertEqual((a['not_laid']['parts'], b['not_laid']['parts']), ([], ['B-2']))
        with self.assertRaisesRegex(LabError, 'different pieces'): lab.recommend([a['id'], b['id']], ['cut_length'])

    def test_what_was_not_laid_is_said(self):
        lab = self.lab(); e = self.done(lab, stocks=('4mm MS',), assemblies=('CF',))
        self.assertEqual(lab.completeness(e['id'])['not_laid'], {'stocks': [], 'parts': [], 'assemblies': ['TN']})
        e = self.done(lab, stocks=('4mm MS',)); self.assertEqual((e['not_laid']['stocks'], lab.compare([e['id']])['experiments'][0]['not_laid']['stocks']), (['5mm MS'], ['5mm MS']))

    def test_a_row_without_a_drawing(self):
        """Its assembly is named, and leaving it out is another experiment."""
        lab = self.lab(); id = lab.configure(Config(A, 1, assemblies=('CF', 'TN')))['id']
        with open(os.path.join(self.folder, 'table.csv'), newline='') as f: rows = list(csv.DictReader(f))
        with open(os.path.join(self.folder, 'table.csv'), 'a', newline='') as f: csv.DictWriter(f, HEAD).writerow(rows[0] | {'part_id': 'A-9', 'plan_group': 'TC'})
        path = os.path.join(self.folder, 'settings.json'); lab = load(path)
        self.assertEqual(lab.configure(Config(A, 1, assemblies=('CF', 'TN')))['not_laid']['assemblies'], ['TC'])
        with open(path) as f: d = json.load(f)
        with open(path, 'w') as f: json.dump(d | {'parts': {A: {'leave': ['A-9']}}}, f)
        e = load(path).configure(Config(A, 1, assemblies=('CF', 'TN'))); self.assertNotEqual(e['id'], id); self.assertEqual(e['not_laid']['parts'], ['A-9'])

    def test_a_rule_that_is_not_approved_any_more(self):
        e = self.done(self.lab()); lab = self.lab()
        lab.approved.profiles['factory'] = Profile('factory', Margins.all(1.0))
        r = lab.recommend([e['id']]); self.assertIsNone(r['recommended']); self.assertIn('not approved', r['left_out'][0]['why'])

    def test_a_part_without_material_or_count(self):
        s = write(self.folder); path = os.path.join(self.folder, 'table.csv')
        with open(path, newline='') as f: rows = list(csv.DictReader(f))
        next(r for r in rows if r['part_id'] == 'B-2').update(material='', qty_per_unit='')
        with open(path, 'w', newline='') as f: w = csv.DictWriter(f, HEAD); w.writeheader(); w.writerows(rows)

        def lab(**told):
            with open(s) as f: d = json.load(f)
            with open(s, 'w') as f: json.dump(d | {'parts': {B: told}, 'folder': None}, f)
            return load(s)
        for told in ({'accept': ['B-2']}, {'accept': ['B-2'], 'stock': {'B-2': '4mm MS'}}, {'accept': ['B-2'], 'given': {'B-2': 2}}, {'accept': ['B-2'], 'given': {'B-2': 2}, 'stock': {'B-2': '5mm MS'}}):
            self.assertTrue(lab(**told).check(Config(B, 1)), told)
            if told.get('stock') != {'B-2': '5mm MS'}: self.assertEqual(lab(**told).parts(B)['waiting_for_a_person'], ['B-2'], told)
        x = lab(accept=['B-2'], given={'B-2': 2}, stock={'B-2': '4mm MS'})
        self.assertEqual((x.check(Config(B, 1)), x.parts(B)['waiting_for_a_person']), ([], [])); self.assertEqual(self.done(x, model=B, units=1)['totals']['utilisation'], 0.6)

    def test_settings(self):
        for more in ({'key': 'x'}, {'sheets': {'4mm MS': ['100']}}, {'parts': {A: {'x': 1}}}):
            with self.assertRaises(LabError): self.lab(**more)

    def test_command_line(self):
        s = write(self.folder)

        def say(*a):
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err): code = main([s, *a])
            return code, json.loads(out.getvalue()) if out.getvalue() else err.getvalue()
        code, e = say('try', A, '2', '--strategy', 'operator', '--set', 'stocks=["4mm MS"]', '--png', os.path.join(self.folder, 'p'))
        self.assertEqual((code, e['totals']['sheets'], len(e['pictures'])), (0, 2, 1))
        self.assertEqual(say('show', e['id'])[1]['id'], e['id']); self.assertEqual(say('recommend', e['id'])[1]['recommended'], e['id']); self.assertEqual(say('models')[1], [A, B])
        self.assertEqual(say('try', A, '0')[0], 1); self.assertIn('no experiment', say('show', 'E1')[1])


class Tools(Case):                                                        # A2
    CONFIG = dict(model=A, units=4, strategy='operator', profile=None, engine=None, assemblies=None, stocks=None, sheet=None, kit=None, later=[], seconds=5, seed=1)

    def test_every_tool(self):
        lab = self.lab(); ask = lambda name, **d: (json.loads(use(lab, name, d)[0]), use(lab, name, d)[1])
        id = ask('configure_experiment', **self.CONFIG)[0]['id']
        self.assertEqual(ask('run_nesting', id=id, wait_seconds=60)[0]['status'], 'done')
        given = {'get_model_parts': {'model': A}, 'get_production_demand': {'model': A}, 'get_operator_patterns': {'model': A}, 'validate_configuration': self.CONFIG, 'configure_experiment': self.CONFIG, 'run_nesting': {'id': id, 'wait_seconds': 1}, 'list_experiments': {'model': None},
                 'compare_experiments': {'ids': [id], 'operator': True}, 'recommend_solution': {'ids': [id], 'goals': ['sheets']}, 'propose_to_a_person': {'kind': 'rule', 'text': 'x'}}
        for t in TOOLS:
            out, wrong = ask(t.name, **given.get(t.name, {'id': id} if t.schema['properties'] else {}))
            self.assertFalse(wrong, (t.name, out)); self.assertTrue(out)
        self.assertEqual(ask('get_production_demand', model=None)[0], {'known': True, 'units': {A: {'CF': 4, 'TN': 5}}}); self.assertEqual(lab.experiments()[0]['by'], 'copilot')
        self.assertFalse(json.loads(use(lab, 'validate_configuration', self.CONFIG | {'units': 0})[0])['ok'])

    def test_a_wrong_call_is_an_answer(self):
        lab = self.lab()
        for name, d in (('approve', {}), ('decide', {'number': 1}), ('get_model_parts', {}), ('get_model_parts', {'model': 1}), ('get_model_parts', {'model': A, 'x': 1}), ('get_model_parts', None), ('get_model_parts', {'model': 'x'}), ('configure_experiment', self.CONFIG | {'units': 1.5}), ('configure_experiment', self.CONFIG | {'units': True}),
                        ('configure_experiment', self.CONFIG | {'later': [{'model': A}]}), ('recommend_solution', {'ids': [], 'goals': ['profit']}), ('run_nesting', {'id': 'E1', 'wait_seconds': float('nan')}), ('run_nesting', {'id': 'E1', 'wait_seconds': 1})):
            out, wrong = use(lab, name, d); self.assertTrue(wrong, name); self.assertIn('error', json.loads(out))

    def test_a_problem_of_the_data_is_an_answer(self):
        lab = self.lab()
        with open(os.path.join(self.folder, 'operator.json'), 'w') as f: json.dump({'programs': [{'models': [A]}]}, f)
        out, wrong = use(lab, 'get_operator_patterns', {'model': A}); self.assertTrue(wrong); self.assertNotIn(self.folder, out)
        with open(os.path.join(self.folder, 'table.csv')) as f: rows = f.read().splitlines()
        with open(os.path.join(self.folder, 'table.csv'), 'a') as f: f.write(rows[1] + '\n')
        out, wrong = use(lab, 'list_models', {}); self.assertTrue(wrong)
        with open(os.path.join(self.folder, 'table.csv'), 'w') as f: f.write('x,y\n1,2\n')
        out, wrong = use(lab, 'list_models', {}); self.assertTrue(wrong); self.assertIn('table.csv: not a part table', out); self.assertNotIn(self.folder, out)
        out, wrong = use(lab, 'validate_configuration', dict(model=A, units=1, strategy='auto', profile=None, engine=None, assemblies=None, stocks=None, sheet=None, kit=None, later=[], seconds=5, seed=1)); self.assertNotIn(self.folder, out)
        for text, clean in (('/a/b c/d.csv: bad', 'd.csv: bad'), (r"it's 'C:\a\b\c.exe' x", "it's 'c.exe' x"), ('38 / 32 / 5 and CF/TN', '38 / 32 / 5 and CF/TN'), (str(FileNotFoundError(2, 'x', r'C:\Users\a\b.json')), "[Errno 2] x: 'b.json'"), (r'\\server\share\a b\c.csv: bad', 'c.csv: bad')): self.assertEqual(no_paths(text), clean)

    def test_many_experiments(self):
        lab = self.lab(folder=None); first = lab.configure(Config(A, 1))['id']
        for k in range(300): lab._experiments[f'x{k}'] = lab._experiments[first]
        out, wrong = use(lab, 'list_experiments', {'model': None}); self.assertEqual((wrong, json.loads(out)['older_ones_not_shown'], len(json.loads(out)['experiments'])), (False, 276, 25))

    def test_schemas(self):
        """What the strict mode of the provider asks for: every object is closed and names all its properties; no limits it does not know."""
        def walk(s):
            if s.get('type') == 'object': self.assertEqual((s['additionalProperties'], s['required']), (False, list(s['properties'])))
            self.assertLessEqual(set(s), {'type', 'properties', 'required', 'additionalProperties', 'items', 'enum', 'anyOf', 'description'})
            for x in (*s.get('properties', {}).values(), *s.get('anyOf', ()), *((s['items'],) if 'items' in s else ())): walk(x)
        for t in TOOLS: walk(t.schema)

    def test_nothing_that_decides(self):
        self.assertFalse([t.name for t in TOOLS if any(w in t.name for w in ('approve', 'decide', 'release', 'accept', 'delete', 'set_', 'change'))])


class Script:
    """A model that says what is written down. A line is a text, a list of calls, or what is to be raised."""
    name = 'script'

    def __init__(self, *lines, usd=0.01): self.lines, self.usd, self.seen = list(lines), usd, []

    def reply(self, rules, tools, history):
        self.seen.append(list(history))
        x = self.lines.pop(0)
        if callable(x): x = x(history)
        if isinstance(x, Exception): raise x
        if isinstance(x, Reply): return x
        calls = tuple(Call(f'c{len(self.seen)}.{k}', n, d) for k, (n, d) in enumerate(x)) if isinstance(x, list) else ()
        return Reply('calls' if calls else 'end', '' if calls else x, calls, ('raw', x), Usage(100, 10, usd=self.usd))


class Conversation(Case):                                                 # A3
    RUN = Tools.CONFIG

    def test_a_whole_question(self):
        """Settings, two trials, a recommendation, and an answer in Arabic digits that is all from the engine."""
        lab = self.lab()
        id = lambda h, k: json.loads(h[-1][1][k][1])['id']
        m = Script([('get_model_parts', {'model': A}), ('get_engineering_rules', {})], [('configure_experiment', self.RUN), ('configure_experiment', self.RUN | {'strategy': 'hybrid'})], lambda h: [('run_nesting', {'id': id(h, k), 'wait_seconds': 60}) for k in (0, 1)],
                   lambda h: [('recommend_solution', {'ids': [id(h, 0), id(h, 1)], 'goals': ['sheets']})], 'أحسن حل ٦ ألواح لـ ٤ وحدات، والاستغلال ٨٧٪', 'تمام')
        c = Copilot(lab, m, log=os.path.join(self.folder, 'log', 'usage.jsonl'))
        a = c.ask('عايز أقل عدد ألواح لـ 4 وحدات')
        self.assertEqual((a.stop, a.unsourced, len(a.used)), ('end', (), 7)); self.assertAlmostEqual(c.spent, 0.05); self.assertEqual(c.started, 2)
        c.ask('شكرا'); self.assertEqual(m.seen[-1][:len(m.seen[-2])], m.seen[-2])       # only ever added to
        with open(c.log) as f: self.assertEqual([json.loads(x)['input'] for x in f], [100] * 6)
        with open(c.log) as f: self.assertNotIn('ألواح', f.read())

    def test_invented_numbers(self):
        lab = self.lab(); m = Script([('get_available_materials', {})], '37 sheets of 100x100', 'sheets of 100x100', '55% better', 'still 55%')
        c = Copilot(lab, m)
        a = c.ask('what is there?'); self.assertEqual((a.text, a.unsourced), ('sheets of 100x100', ())); self.assertIn('37', m.seen[2][-1][1])
        a = c.ask('and?'); self.assertEqual((a.text, a.unsourced), ('still 55%', ('55',)))

    def test_numbers(self):
        h = [('user', 'for 30 units, 1,200 mm'), ('results', [(Call('1', 'configure_experiment', {'units': 30, 'kit': 7, 'seconds': 12.5, 'later': [{'model': 'x', 'units': 45, 'day': 1}], 'seed': 58}), json.dumps({'u': 0.8725, 'cut': 437.41, 'd': -6, 'ids': ['E12ab', 'b'], 's': '4mm MS 2440x1220'}), False)])]
        for text in ('87%', '87.3 %', '87.25%', '0.87', '437 m', '437.4', '6 fewer', '30', '1200', '1,200.0', '2440×1220', '4mm', 'kit of 7', '45 units', 'الهالك 437 م2', '٤٣٧م٢', '437 m2', '437 m²', 'model 12007E17M15', '1. first\n2. second', '2 experiments', 'E99', '٨٧٫٣٪', '4 مم', 'لـ30 وحدة', 'و٣٠وحدة'): self.assertEqual(unsourced(text, h), [], text)
        for text, wrong in (('88%', ['88']), ('437.5', ['437.5']), ('5 fewer', ['5']), ('31 and 31', ['31']), ('9mm', ['9']), ('٩٠٪', ['90']), ('وفرنا بـ37 لوح', ['37']), ('و٣٧لوح', ['37']), ('600%', ['600']), ('seed 58', ['58'])): self.assertEqual(unsourced(text, h), wrong, text)

    def test_what_an_error_adds_is_a_source(self):
        lab = self.lab(); given = dict(model=A, units=37, strategy='auto', profile=None, engine=None, assemblies=None, stocks=['4mm MS'], sheet='100x300', kit=None, later=[], seconds=5, seed=1)
        def h(name, d): return [('results', [(Call('1', name, d), *use(lab, name, d))])]
        for name in ('validate_configuration', 'configure_experiment'):
            self.assertEqual(unsourced('100x100 or 200x100, not 300', h(name, given)), ['300']); self.assertEqual(unsourced('from 1 to 1000, not 5000', h(name, given | {'units': 5000})), ['5000']); self.assertEqual(unsourced('at most 60, not 61', h(name, given | {'units': 60, 'seconds': 61})), ['61'])
        self.assertEqual(unsourced('saves 37', h('run_nesting', {'id': 'E0000000000', 'wait_seconds': 37})), ['37'])

    def test_its_own_words_are_no_source(self):
        lab = self.lab(); m = Script([('propose_to_a_person', {'kind': 'rule', 'text': 'saves 37 sheets'}), ('get_model_parts', {'model': '37 sheets'})], 'it saves 37 sheets', 'it saves 37 sheets')
        a = Copilot(lab, m).ask('q'); self.assertEqual((a.unsourced, lab.proposals()), (('37',), []))
        self.assertEqual(json.loads(use(lab, 'list_experiments', {'model': None})[0])['experiments'], [])

    def test_the_answer_stands_when_the_check_fails(self):
        for x in (Unavailable('down'), Reply('length', '', (), 'raw', Usage()), Reply('refused', '', (), 'raw', Usage())):
            c = Copilot(self.lab(), Script('99 sheets', x, 'fine')); a = c.ask('q')
            self.assertEqual((a.text, a.stop, a.unsourced, [k for k, _ in c.history]), ('99 sheets', 'end', ('99',), ['user', 'model'])); self.assertEqual(c.ask('r').text, 'fine')
            c = Copilot(self.lab(), Script('99 sheets', [('list_models', {})], x, 'fine')); a = c.ask('q')
            self.assertEqual((a.text, [k for k, _ in c.history]), ('99 sheets', ['user', 'model']))
        c = Copilot(self.lab(), Script('99 sheets', [('list_models', {})], 'fine'), Budget(calls=2)); self.assertEqual((c.ask('q').text, len(c.history)), ('99 sheets', 2))

    def test_failed_experiments_count(self):
        lab = self.lab(); id = lab.configure(Config(A, 1))['id']; lab._ready[id]['engines'] = []
        run = [('run_nesting', {'id': id, 'wait_seconds': 60})]; m = Script(run, run, run, [('run_nesting', {'id': ['x'], 'wait_seconds': 1})], 'no'); c = Copilot(lab, m, Budget(experiments=2)); c.ask('q')
        self.assertEqual((c.started, [m.seen[k][-1][1][0][2] for k in (1, 2, 3, 4)]), (2, [False, False, True, True]))

    def test_budget(self):
        lab = self.lab(); look = [('list_models', {})]
        c = Copilot(lab, Script(look, look, 'x', usd=0.4), Budget(usd=0.8)); a = c.ask('q')
        self.assertEqual((a.stop, len(c.calls)), ('budget', 2)); self.assertEqual(c.ask('q').stop, 'budget'); self.assertEqual(len(c.calls), 2)
        self.assertEqual(Copilot(lab, Script(*[look] * 5), Budget(calls=3)).ask('q').stop, 'budget')
        a = Copilot(lab, Script('99 sheets', usd=2.0)).ask('q'); self.assertEqual((a.text, a.unsourced), ('99 sheets', ('99',)))                   # no money left to ask again: told, not hidden
        a = Copilot(lab, Script('99 sheets'), Budget(calls=1)).ask('q'); self.assertEqual((a.text, a.unsourced), ('99 sheets', ('99',)))
        ids = [lab.configure(Config(A, n, strategy='operator'))['id'] for n in (1, 2)]
        m = Script([('run_nesting', {'id': i, 'wait_seconds': 60}) for i in (*ids, ids[0])], 'done')
        Copilot(lab, m, Budget(experiments=1)).ask('q')
        self.assertEqual([wrong for _, _, wrong in m.seen[1][-1][1]], [False, True, False]); self.assertEqual(lab.results(ids[1])['status'], 'configured')

    def test_without_the_model(self):
        """The question can be asked again, and the work by hand goes on."""
        lab = self.lab(); m = Script(Unavailable('down'), 'hello', [('list_models', {})], Unavailable('down'), 'there it is'); c = Copilot(lab, m)
        a = c.ask('q'); self.assertEqual((a.stop, a.why, c.history), ('unavailable', 'down', [])); self.assertEqual(self.done(lab)['status'], 'done')
        self.assertEqual(c.ask('q').text, 'hello'); self.assertEqual(c.ask('r').stop, 'unavailable'); self.assertEqual(c.ask('r').text, 'there it is')
        self.assertEqual([k for k, _ in c.history], ['user', 'model', 'user', 'model', 'results', 'user', 'model'])

    def test_an_answer_that_was_cut_off(self):
        """Its calls are not carried out and it does not enter the conversation."""
        for stop in ('length', 'refused', 'broken'):
            lab = self.lab(folder=None); c = Copilot(lab, Script(Reply(stop, 'half', (Call('1', 'propose_to_a_person', {'kind': 'rule', 'text': 'x'}),), 'raw', Usage())))
            a = c.ask('q'); self.assertEqual((a.text, a.stop, lab.proposals(), [k for k, _ in c.history]), ('', stop, [], []))

    def test_it_only_proposes(self):
        lab = self.lab(); Copilot(lab, Script([('propose_to_a_person', {'kind': 'preference', 'text': 'few programs'})], 'a person decides')).ask('remember it')
        self.assertEqual((lab.preferences(), lab.proposals()[0]['status'], lab.proposals()[0]['by']), ([], 'waits for a person', 'copilot'))


@unittest.skipUnless(anthropic, 'the package anthropic is not installed')
class Provider(Case):                                                     # A4
    def client(self, *answers):
        import httpx2
        self.sent, answers = [], list(answers)

        def answer(request):
            self.sent.append((dict(request.headers), json.loads(request.content)))
            x = answers.pop(0)
            if isinstance(x, Exception): raise x
            code, body = x if isinstance(x, tuple) else (200, x)
            return httpx2.Response(code, json=body)
        return anthropic.Anthropic(api_key='not-a-key', max_retries=0, http_client=httpx2.Client(transport=httpx2.MockTransport(answer)))

    @staticmethod
    def message(stop, *content, model='claude-opus-5-6', **usage): return {'id': 'msg_1', 'type': 'message', 'role': 'assistant', 'model': model, 'content': list(content), 'stop_reason': stop, 'stop_sequence': None, 'usage': {'input_tokens': 1000, 'output_tokens': 100, **usage}}

    def test_a_conversation(self):
        think, call = {'type': 'thinking', 'thinking': '', 'signature': 'abc'}, {'type': 'tool_use', 'id': 'toolu_1', 'name': 'list_models', 'input': {}}
        client = self.client(self.message('tool_use', think, call, cache_read_input_tokens=2000, cache_creation_input_tokens=400), self.message('end_turn', {'type': 'text', 'text': 'two models'}))
        c = Copilot(self.lab(), Claude(client=client)); a = c.ask('which models?')
        self.assertEqual((a.text, a.used), ('two models', ('list_models',)))
        self.assertAlmostEqual(c.calls[0].usd, (1000 * 4 + 100 * 20 + 2000 * 0.2 + 400 * 5) / 1e6)
        (head, first), (_, second) = self.sent
        self.assertEqual({k: v for k, v in first.items() if k != 'messages'}, {k: v for k, v in second.items() if k != 'messages'}); self.assertEqual(second['messages'][:1], first['messages'])
        self.assertEqual((second['messages'][1]['role'], [{k: v for k, v in b.items() if v is not None} for b in second['messages'][1]['content']]), ('assistant', [think, call]))
        self.assertEqual(second['messages'][2]['content'][0]['tool_use_id'], 'toolu_1'); self.assertEqual(json.loads(second['messages'][2]['content'][0]['content']), [A, B])
        self.assertEqual((first['model'], first['output_config'], first['fallbacks']), ('claude-opus-5-6', {'effort': 'medium'}, 'default')); self.assertIn('server-side-fallback-2026-07-01', head['anthropic-beta'])
        self.assertTrue(all(t['strict'] for t in first['tools'])); self.assertNotIn('not-a-key', json.dumps(first))

    def test_stops(self):
        for stop, told in (('max_tokens', 'length'), ('refusal', 'refused'), ('schema_enforcement_failed', 'broken'), ('something_new', 'broken')):
            lab = self.lab(folder=None); a = Copilot(lab, Claude(client=self.client(self.message(stop, {'type': 'tool_use', 'id': 't', 'name': 'propose_to_a_person', 'input': {'kind': 'rule', 'text': 'x'}})))).ask('q')
            self.assertEqual((a.stop, lab.proposals()), (told, []))

    def test_another_model_took_over(self):
        text = lambda t: {'type': 'text', 'text': t}
        answer = self.message('end_turn', {'type': 'thinking', 'thinking': '', 'signature': 'a'}, text('one'), {'type': 'tool_use', 'id': 't', 'name': 'list_models', 'input': {}}, {'type': 'fallback', 'from': {'model': 'claude-opus-5-6'}, 'to': {'model': 'claude-opus-4-8'}}, text('two'),
                              model='claude-opus-4-8', iterations=[{'type': 'message', 'model': 'claude-opus-5-6', 'input_tokens': 1000, 'output_tokens': 50}, {'type': 'fallback_message', 'model': 'claude-opus-4-8', 'input_tokens': 1000, 'output_tokens': 100}])
        r = Claude(client=self.client(answer)).reply('r', TOOLS, [('user', 'q')])
        self.assertEqual((r.stop, r.text, r.calls, [b.type for b in r.raw]), ('end', 'one\n\ntwo', (), ['text', 'fallback', 'text'])); self.assertAlmostEqual(r.usage.usd, (2000 * 10 + 150 * 50) / 1e6)

    def test_errors(self):
        import httpx2
        error = lambda code: (code, {'type': 'error', 'error': {'type': 'x', 'message': 'no'}})
        for x, why in ((error(401), 'the key'), (error(403), 'the key'), (error(429), 'too many'), (error(400), '400'), (error(529), '529'), (httpx2.ConnectError('x'), 'cannot be reached')):
            a = Copilot(self.lab(folder=None), Claude(client=self.client(x))).ask('q'); self.assertEqual(a.stop, 'unavailable'); self.assertIn(why, a.why)


class WithoutThePackage(Case):
    def test_told(self):
        keep = sys.modules.get('anthropic'); sys.modules['anthropic'] = None
        try: self.assertIn('not installed', Copilot(self.lab(), Claude()).ask('q').why)
        finally: sys.modules.pop('anthropic') if keep is None else sys.modules.__setitem__('anthropic', keep)


if __name__ == '__main__':
    unittest.main()
