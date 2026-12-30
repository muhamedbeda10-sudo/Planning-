"""The Nesting lab screen's service (core/nest_lab.py) over HTTP, on a small made-up library: what a person decides, trials laid by a
program of their own, the queue, stopping, comparing, pictures, and the copilot switched off and with a model that follows a script."""
import contextlib, csv, json, os, shutil, sys, tempfile, threading, time, unittest, urllib.error, urllib.request
from http.server import ThreadingHTTPServer
from unittest import mock
APP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [APP, os.path.join(APP, 'engine'), os.path.join(APP, 'engine', 'nestlab', 'tests')]
import app  # noqa: E402
from core import nest_lab, runner  # noqa: E402
import test_a_copilot as made  # noqa: E402  (its made-up parts: A is sure, B has one open part)

A, B = made.A, made.B
RULES = os.path.join(os.path.dirname(APP), '10_TX_Library', 'nesting', 'tx_nest_rules.csv')


def library(root):
    tx = os.path.join(root, '10_TX_Library'); os.makedirs(os.path.join(tx, 'geometry')); os.makedirs(os.path.join(tx, 'nesting'))
    made.write(root)
    for a, b in (('table.csv', 'tx_cut_parts.csv'), ('index.csv', 'geometry/tx_part_geometry_index.csv'), ('shapes.json', 'geometry/tx_geometry.json')): shutil.move(os.path.join(root, a), os.path.join(tx, b))
    shutil.copy(RULES, os.path.join(tx, 'nesting', 'tx_nest_rules.csv'))
    with open(os.path.join(tx, 'nesting', 'tx_nest_util.csv'), 'w', newline='') as f:
        csv.writer(f).writerows([['material', 'thk_mm', 'sheet', 'layout_type', 'sheets', 'confidence'], ['MS', 4, '200x300', 'all', 9, 'High'], ['MS', 4, '200x400', 'all', 20, 'Medium'], ['MS', 4, '900x900', 'all', 1, 'Low'], ['MS', 4, '800x800', 'single', 50, 'High']])


class Case(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory(ignore_cleanup_errors=True); self.addCleanup(d.cleanup)
        library(os.path.join(d.name, 'lib'))
        cfg = app.CFG | dict(library_root=os.path.join(d.name, 'lib'), nest_lab=dict(least_margin_mm=0.5, usd_per_conversation=1.0, usd_per_day=2.0))
        for p in (mock.patch.object(app, 'CFG', cfg), mock.patch.object(nest_lab, 'ROOT', os.path.join(d.name, 'data')), mock.patch.dict(nest_lab._LAB, sign=None, lab=None),
                  mock.patch.dict(os.environ, NESTBOLT=os.path.join(d.name, 'none'), PLANNING_SHARED_KEY=''), mock.patch.object(runner, 'busy', lambda real=runner.busy: real() | dict(run=self.building))): p.start(); self.addCleanup(p.stop)
        self.building = False; self.root = nest_lab.ROOT
        nest_lab._LAB['gone'] = None
        for x in (nest_lab._JOBS, nest_lab._SAID, nest_lab._TALKS, nest_lab._STOPPED): x.clear()
        s = ThreadingHTTPServer(('127.0.0.1', 0), app.H); self.addCleanup(s.server_close); self.addCleanup(s.shutdown)
        self.url = f'http://127.0.0.1:{s.server_address[1]}/api/'
        threading.Thread(target=s.serve_forever, daemon=True).start()
        self.addCleanup(self.quiet)

    def quiet(self):
        for i in list(nest_lab._JOBS):
            with contextlib.suppress(RuntimeError): nest_lab.stop(app.CFG, i)
        self.until(lambda: not nest_lab.running())

    def until(self, f, s=60):
        end = time.monotonic() + s
        while not (x := f()):
            self.assertLess(time.monotonic(), end, 'it did not happen'); time.sleep(0.05)
        return x

    def call(self, path, body=None):
        """(status, answer)"""
        r = urllib.request.Request(self.url + path, None if body is None else json.dumps(body).encode())
        try:
            with urllib.request.urlopen(r) as a: status, raw, kind = a.status, a.read(), a.headers['Content-Type']
        except urllib.error.HTTPError as e:
            with e: status, raw, kind = e.code, e.read(), 'json'
        return status, json.loads(raw) if 'json' in kind else raw

    def ok(self, what, body=None):
        s, a = self.call('nest_lab/' + what, body); self.assertEqual(s, 200, a); return a

    def refused(self, says, what, body=None, status=400):
        s, a = self.call('nest_lab/' + what, body); self.assertEqual(s, status, a); self.assertIn(says, a['error'])

    def start(self, **c): return self.ok('start', dict(configs=[dict(model=A, units=4, stocks=['4mm MS'], seconds=1) | c]))['ids'][0]

    def done(self, i):
        self.until(lambda: self.ok('experiment?id=' + i)['status'] in ('done', 'failed'))
        e = self.ok('experiment?id=' + i); self.assertEqual(e['status'], 'done', e['why']); return e


class Decide(Case):
    def test_overview(self):
        o = self.ok('overview')
        self.assertTrue(o['ready']); self.assertEqual(o['models'], [A, B])
        self.assertEqual(o['sheets'], {'4mm MS': ['400x200', '300x200']})      # the most used first; few sheets or a part of the layouts do not count
        self.assertEqual((o['added'], o['least_margin'], o['waiting'], o['true_shapes']), ({}, 0.5, 0, False)); self.assertIn('shape', o['reasons'])

    def test_no_library(self):
        app.CFG['library_root'] = os.path.join(self.root, 'nowhere')
        o = self.ok('overview'); self.assertFalse(o['ready']); self.assertTrue(o['why'])

    def test_an_open_part(self):
        self.assertEqual(self.ok('parts?model=' + B)['waiting_for_a_person'], ['B-2'])
        b = dict(configs=[dict(model=B, units=2)])
        self.refused('B-2', 'start', b); self.assertEqual(self.ok('experiments')['experiments'], [])
        d = dict(model=B, part='B-2', decision='use')
        self.refused('name', 'decide_part', d); self.refused('no part', 'decide_part', d | dict(part='B-9', by='x')); self.refused('whole number', 'decide_part', d | dict(by='x', count=0))
        self.refused('Unknown decision', 'decide_part', d | dict(by='x', decision='maybe')); self.refused('in the library', 'decide_part', d | dict(by='x', stock='5mm MS'))
        self.assertFalse(os.path.exists(os.path.join(self.root, 'decisions_log.jsonl')))
        self.assertEqual(self.ok('decide_part', d | dict(by='Someone', count=3))['waiting_for_a_person'], [])
        self.assertEqual([p['per_unit'] for p in self.ok('parts?model=' + B)['parts'] if p['part'] == 'B-2'], [3])
        self.ok('decide_part', d | dict(by='Someone', decision='open')); self.assertEqual(self.ok('parts?model=' + B)['waiting_for_a_person'], ['B-2'])
        self.ok('decide_part', d | dict(by='Other', decision='leave'))
        e = self.done(self.ok('start', b)['ids'][0]); self.assertEqual(e['not_laid']['parts'], ['B-2'])
        with open(os.path.join(self.root, 'decisions_log.jsonl'), encoding='utf-8') as f: log = [json.loads(x) for x in f]
        self.assertEqual([(x['by'], x['decision']) for x in log], [('Someone', 'use'), ('Someone', 'open'), ('Other', 'leave')])

    def test_a_sheet_size(self):
        d = dict(stock='5mm MS', size='150 x 300', on=True)
        self.refused('5mm MS', 'start', dict(configs=[dict(model=A, units=1)]))
        self.refused('name', 'decide_sheet', d); self.refused('written', 'decide_sheet', d | dict(by='x', size='big')); self.refused('written', 'decide_sheet', d | dict(by='x', stock='steel'))
        for size in ('000x1220', '1220x099'): self.refused('100 mm', 'decide_sheet', d | dict(by='x', size=size))
        o = self.ok('decide_sheet', d | dict(by='x')); self.assertEqual((o['sheets']['5mm MS'], o['added']), (['300x150'], {'5mm MS': ['300x150']}))
        self.assertEqual(self.done(self.start(stocks=None))['not_laid']['stocks'], [])
        self.refused('operator', 'decide_sheet', dict(stock='4mm MS', size='400x200', on=False, by='x'))
        self.assertNotIn('5mm MS', self.ok('decide_sheet', d | dict(by='x', on=False))['sheets'])

    def test_a_part_with_half_a_stock(self):
        with open(nest_lab._paths(app.CFG)['table'], newline='') as f: rows = list(csv.DictReader(f))
        for r in rows:
            if r['part_id'] == 'A-3': r['thk_mm'] = ''
        with open(nest_lab._paths(app.CFG)['table'], 'w', newline='') as f: w = csv.DictWriter(f, rows[0]); w.writeheader(); w.writerows(rows)
        self.assertEqual(self.ok('parts?model=' + A)['waiting_for_a_person'], ['A-3'])
        d = dict(model=A, part='A-3', decision='use', by='x')
        self.refused('not known', 'decide_part', d); self.refused('in the library', 'decide_part', d | dict(stock='5mm SS'))
        p, = [p for p in self.ok('decide_part', d | dict(stock='5mm MS'))['parts'] if p['part'] == 'A-3']; self.assertEqual((p['stock'], p['decided']), ('5mm MS', 'accepted'))

    def test_a_decided_part_that_left_the_library(self):
        self.ok('decide_part', dict(model=B, part='B-2', decision='use', by='x')); self.ok('decide_part', dict(model=A, part='A-1', decision='leave', by='x'))
        t = nest_lab._paths(app.CFG)['table']
        with open(t, newline='') as f: rows = [r for r in csv.DictReader(f) if r['part_id'] != 'B-2']
        with open(t, 'w', newline='') as f: w = csv.DictWriter(f, rows[0]); w.writeheader(); w.writerows(rows)
        self.assertEqual(self.done(self.start(model=B))['not_laid']['parts'], [])
        self.assertEqual([p['decided'] for p in self.ok('parts?model=' + A)['parts'] if p['part'] == 'A-1'], ['left out'])        # the others hold
        self.ok('decide_part', dict(model=A, part='A-2', decision='leave', by='x')); self.done(self.start(model=B, units=3))
        with open(os.path.join(self.root, 'decisions.json'), encoding='utf-8') as f: self.assertIn('B-2', json.load(f)['parts'][B])        # kept, not used

    def test_left_out_after_its_drawing_went(self):
        self.ok('decide_part', dict(model=B, part='B-2', decision='use', by='x'))
        p = nest_lab._paths(app.CFG)['shapes']
        with open(p) as f: d = json.load(f)
        d.pop('B-2')
        with open(p, 'w') as f: json.dump(d, f)
        self.assertEqual(self.ok('parts?model=' + B)['waiting_for_a_person'], ['B-2'])
        self.assertEqual(self.ok('decide_part', dict(model=B, part='B-2', decision='leave', by='x'))['waiting_for_a_person'], []); self.done(self.start(model=B))

    def test_wrong_data_of_one_model(self):
        self.ok('decide_part', dict(model=B, part='B-2', decision='leave', by='x'))
        i = nest_lab._paths(app.CFG)['index']
        with open(i, 'a', newline='') as f: csv.writer(f).writerow(['B-1', 'A-1', 'High', '', ''])
        self.assertTrue(self.ok('overview')['ready']); self.done(self.start()); self.assertEqual(self.call('nest_lab/parts?model=' + B)[0], 400)

    def test_the_log_holds_only_what_was_kept(self):
        with mock.patch.object(nest_lab, '_write', side_effect=OSError('disk')), self.assertRaises(OSError): nest_lab._decided({}, dict(what='part'), 'x')
        self.assertFalse(os.path.exists(os.path.join(self.root, 'decisions_log.jsonl')))

    def test_a_file_that_is_read(self):
        real, n = os.replace, []
        def replace(a, b):
            n.append(b)
            if len(n) < 3: raise PermissionError('in use')
            return real(a, b)
        with mock.patch.object(nest_lab.os, 'replace', replace): nest_lab._write(os.path.join(self.root, 'x.json'), 1)
        self.assertEqual(len(n), 3); self.assertEqual(os.listdir(self.root), ['x.json'])

    def test_a_proposal(self):
        nest_lab.lab(app.CFG).propose('preference', 'few programs')
        self.assertEqual(self.ok('overview')['waiting'], 1); self.refused('who', 'decide_proposal', dict(number=1, yes=True)); self.refused('Which', 'decide_proposal', dict(number=True, yes=True, by='x'))
        self.ok('decide_proposal', dict(number=1, yes=True, by='x')); self.refused('already', 'decide_proposal', dict(number=1, yes=False, by='y'))
        self.assertEqual([p['status'] for p in self.ok('proposals')], ['approved'])


class Trials(Case):
    def test_laid_compared_and_drawn(self):
        a, b = self.ok('start', dict(configs=[dict(model=A, units=4, stocks=['4mm MS'], seconds=1, seed=s) for s in (1, 2)]))['ids']
        x, y = self.done(a), self.done(b)
        self.assertTrue(x['totals']['ok']); self.assertEqual((x['totals']['complete'], x['not_laid']['stocks'], x['violations']), (4, ['5mm MS'], {'4mm MS': {}}))
        ps = x['programs']['4mm MS']; self.assertEqual(sum(p['runs'] for p in ps), x['totals']['sheets'])
        s, png = self.call(f"nest_lab/picture?id={a}&name={ps[0]['picture']}"); self.assertEqual((s, png[:4]), (200, b'\x89PNG'))
        for name in ('../../decisions.json', f'{a}_x.png', f'{b}_4mm_MS_1_x1.png', ''): self.assertEqual(self.call(f'nest_lab/picture?id={a}&name={name}')[0], 404, name)
        c = self.ok('compare', dict(ids=[a, b], goals=['sheets', 'programs'])); self.assertIn(c['recommendation']['recommended'], (a, b)); self.assertEqual(c['against_the_first'][0]['sheets'], y['totals']['sheets'] - x['totals']['sheets'])
        self.refused('goals', 'compare', dict(ids=[a, b], goals=['beauty'])); self.refused('lists', 'compare', dict(ids=a, goals=[]))
        self.assertEqual(self.start(), a); self.assertFalse(nest_lab.running())            # the same settings are the same trial: not laid again
        self.assertEqual([len(self.ok(q)['experiments']) for q in ('experiments', 'experiments?model=' + A, 'experiments?model=' + B)], [2, 2, 0])

    def test_none_starts_where_one_is_wrong(self):
        good = dict(model=A, units=4, stocks=['4mm MS'])
        for bad, says in ((dict(units=0), 'units'), (dict(strategy='operator'), 'strategy'), (dict(sheet='1x1'), '1x1'), (dict(colour='red'), 'colour'), (dict(stocks='4mm MS'), 'a list')): self.refused(says, 'start', dict(configs=[good, good | bad]))
        self.refused('1 to 6', 'start', dict(configs=[good] * 7)); self.refused('1 to 6', 'start', dict(configs=[])); self.refused('not complete', 'start', dict(configs=[dict(units=1)]))
        self.assertEqual(self.ok('experiments')['experiments'], [])

    def test_not_while_a_plan_is_built(self):
        self.building = True
        self.refused('plan is being built', 'start', dict(configs=[dict(model=A, units=4, stocks=['4mm MS'])]), status=409)

    def test_not_while_a_free_nesting_runs(self):
        go = self.slowly(); a, b = self.start(), self.start(units=5); self.until(lambda: nest_lab._PROC['id'] == a)
        with mock.patch.object(app.free_nest, 'running', lambda: True):
            self.refused('free nesting is running', 'start', dict(configs=[dict(model=A, units=6, stocks=['4mm MS'])]), status=409)
            go(); self.until(lambda: self.ok('experiment?id=' + a)['status'] == 'done'); time.sleep(0.5)
            self.assertIsNone(nest_lab._PROC['id']); self.assertEqual(self.ok('experiment?id=' + b)['status'], 'queued')
        self.done(b)

    def test_queue_and_stop(self):
        real, slow = nest_lab.subprocess.Popen, [sys.executable, '-c', 'import time; time.sleep(60)']
        with mock.patch.object(nest_lab.subprocess, 'Popen', lambda cmd, **k: real(slow, **k)):
            a, b = self.start(), self.start(units=5)
            self.until(lambda: nest_lab._PROC['id'] == a); p = nest_lab._PROC['proc']
            busy = self.call('busy')[1]; self.assertTrue(busy['nest_lab'] and busy['busy'])
            with self.assertRaisesRegex(RuntimeError, 'trial of the Nesting lab'): runner.start(app.CFG, 'none', '2026-01-04', [], False)
            with self.assertRaisesRegex(RuntimeError, 'trial of the Nesting lab'): app.free_nest._refuse_if_busy()
            self.assertEqual({e['id']: e['status'] for e in self.ok('experiments')['experiments']}[b], 'queued')
            self.ok('stop', dict(id=b)); self.ok('stop', dict(id=a)); self.until(lambda: not nest_lab.running())
            self.assertIsNotNone(p.poll())
        self.assertEqual({(e['status'], e['why']) for e in self.ok('experiments')['experiments']}, {('failed', 'stopped')})
        self.refused('is a text', 'stop', dict(id=[a])); self.refused('lists of texts', 'compare', dict(ids=[[a]], goals=[]))
        self.refused('is a text', 'start', dict(configs=[dict(model=[A], units=1)]))
        self.refused('any more', 'stop', dict(id=a), status=409); self.assertFalse(self.call('busy')[1]['nest_lab'])
        self.ok('again', dict(id=a)); self.done(a)

    def slowly(self):
        real = nest_lab.subprocess.Popen; go = os.path.join(self.root, 'go')
        wait = f'import os,sys,time\nwhile not os.path.exists({go!r}): time.sleep(0.05)\nfrom nestlab.copilot.__main__ import main\nsys.exit(main(sys.argv[1:]))'
        p = mock.patch.object(nest_lab.subprocess, 'Popen', lambda cmd, **k: real([*cmd[:cmd.index('-m')], '-c', wait, *cmd[cmd.index('-m') + 2:]], **k)); p.start(); self.addCleanup(p.stop)
        return lambda: open(go, 'w').close()

    def test_a_decision_while_trials_wait(self):
        go = self.slowly(); a, b = self.start(), self.start(units=5)
        self.until(lambda: nest_lab._PROC['id'] == a)
        self.ok('decide_part', dict(model=A, part='A-2', decision='leave', by='x')); go()
        self.assertEqual([self.done(i)['not_laid']['parts'] for i in (a, b)], [[], []])           # laid as they were checked
        self.until(lambda: not nest_lab.running()); self.assertEqual(os.listdir(os.path.join(self.root, 'queue')), [])

    def test_again_after_the_data_changed(self):
        go = self.slowly(); a = self.start(); self.until(lambda: nest_lab._PROC['id'] == a); self.ok('stop', dict(id=a)); go()
        self.until(lambda: not nest_lab.running())
        self.ok('decide_part', dict(model=A, part='A-2', decision='leave', by='x'))
        b, = self.ok('again', dict(id=a))['ids']; self.assertNotEqual(a, b); self.assertEqual(self.done(b)['not_laid']['parts'], ['A-2'])

    def test_drawings_that_are_missing(self):
        a = self.start(); e = self.done(a); self.assertEqual(self.ok('again', dict(id=a)), dict(ids=[a], started=False)); self.assertFalse(nest_lab.running())
        name = e['programs']['4mm MS'][0]['picture']; os.remove(os.path.join(self.root, 'pictures', a, name))
        self.assertIsNone(self.ok('experiment?id=' + a)['programs']['4mm MS'][0]['picture'])
        self.assertEqual(self.ok('again', dict(id=a)), dict(ids=[a], started=True)); self.until(lambda: not nest_lab.running())
        self.assertEqual(self.done(a)['programs']['4mm MS'][0]['picture'], name)

    def test_what_was_laid_is_not_lost(self):
        a = self.start(); e = self.done(a); self.until(lambda: not nest_lab.running()); shown = lambda: self.ok('experiment?id=' + a)
        os.remove(os.path.join(self.root, 'pictures', a, e['programs']['4mm MS'][0]['picture']))
        self.building = True; self.refused('plan', 'again', dict(id=a), status=409); self.assertEqual(shown()['totals'], e['totals']); self.building = False
        self.slowly(); self.ok('again', dict(id=a)); self.until(lambda: nest_lab._PROC['id'] == a); self.assertEqual(os.path.exists(os.path.join(self.root, 'pictures', a)), False)
        b = self.start(units=5); self.assertEqual(shown()['status'], 'queued')
        self.ok('stop', dict(id=a)); self.until(lambda: nest_lab._PROC['id'] == b); self.assertEqual((shown()['status'], shown()['totals']), ('done', e['totals']))
        self.ok('again', dict(id=a)); self.ok('stop', dict(id=a)); self.assertEqual((shown()['status'], shown()['totals']), ('done', e['totals']))      # stopped before its turn

    def test_the_app_ended_while_it_was_laid_again(self):
        a = self.start(); e = self.done(a); self.until(lambda: not nest_lab.running())
        before = os.path.join(self.root, 'before', a + '.json'); os.makedirs(os.path.dirname(before)); shutil.move(os.path.join(self.root, 'experiments', a + '.json'), before)
        nest_lab._LAB['lab'] = None                                                       # a new start of the app
        x = self.ok('experiment?id=' + a); self.assertEqual((x['status'], x['totals']), ('done', e['totals'])); self.assertFalse(os.path.exists(before))

    def test_not_stopped_while_it_is_drawn(self):
        a = self.start(); self.done(a); job = mock.Mock(done=lambda: False, cancel=lambda: False)
        with mock.patch.dict(nest_lab._JOBS, {a: job}):
            self.assertEqual(self.ok('experiment?id=' + a)['status'], 'running'); self.refused('drawings', 'stop', dict(id=a), status=409)
        self.assertEqual(self.ok('experiment?id=' + a)['status'], 'done')

    def test_a_plan_comes_first(self):
        go = self.slowly(); a, b, c = self.start(), self.start(units=5), self.start(units=6)
        self.until(lambda: nest_lab._PROC['id'] == a); self.building = True; go(); self.until(lambda: self.ok('experiment?id=' + a)['status'] == 'done')
        time.sleep(0.5); self.assertIsNone(nest_lab._PROC['id']); self.assertEqual(self.ok('experiment?id=' + b)['status'], 'queued')
        self.ok('stop', dict(id=b)); self.assertEqual(self.ok('experiment?id=' + c)['status'], 'queued'); self.building = False; self.done(c)
        self.assertEqual(self.ok('experiment?id=' + b)['why'], 'stopped')

    def test_the_app_ends(self):
        with mock.patch.object(nest_lab, '_QUEUE', nest_lab.ThreadPoolExecutor(1)), mock.patch.object(nest_lab, '_CLOSED', threading.Event()):
            self.slowly(); a = self.start(); self.start(units=5); self.until(lambda: nest_lab._PROC['id'] == a); p = nest_lab._PROC['proc']
            nest_lab.close(); self.until(lambda: not nest_lab.running(), 5); self.assertIsNotNone(p.poll())

    def test_a_program_that_breaks_is_said(self):
        real = nest_lab.subprocess.Popen
        with mock.patch.object(nest_lab.subprocess, 'Popen', lambda cmd, **k: real([sys.executable, '-c', 'raise SystemExit("no engine here")'], **k)):
            i = self.start(); self.until(lambda: not nest_lab.running())
        e = self.ok('experiment?id=' + i); self.assertEqual((e['status'], e['why']), ('failed', 'no engine here'))

    def test_the_engine_sees_no_keys(self):
        seen, real = {}, nest_lab.subprocess.Popen
        def popen(cmd, **k): seen.update(k['env']); return real(cmd, **k)
        with mock.patch.dict(os.environ, ANTHROPIC_API_KEY='secret-1'), mock.patch.object(nest_lab.subprocess, 'Popen', popen): self.done(self.start())
        self.assertNotIn('secret-1', seen.values())

    def test_deleted(self):
        a, b = self.start(), self.start(units=2); self.done(a); self.done(b); self.until(lambda: not nest_lab.running())
        p = mock.patch.object(app, 'conn', lambda: None); p.start(); self.addCleanup(p.stop)
        s, moved = self.call('nest_lab/delete', dict(id=a)); self.assertEqual(s, 200, moved)
        self.assertEqual([e['id'] for e in self.ok('experiments')['experiments']], [b])
        kept = [os.path.join(app.CFG['library_root'], m) for m in moved['moved_to']]
        self.assertEqual([os.path.isfile(kept[0]), os.path.isdir(kept[1]), len(kept)], [True, True, 2]); self.assertFalse(os.path.exists(nest_lab._stored(a)))
        self.assertNotEqual(self.call('nest_lab/delete', dict(id=a))[0], 200)
        self.assertEqual(self.start(), a); self.done(a)               # the same settings are laid anew
        self.refused('stop it first', 'delete', dict(id=self.start(units=3, seconds=20)), 409)

    def test_unknown(self):
        self.assertEqual(self.call('nest_lab/nothing')[0], 404); self.assertEqual(self.call('nest_lab/nothing', {})[0], 404); self.assertEqual(self.call('nest_lab/start', [1])[0], 400)
        self.assertEqual(self.call('nest_lab/experiment?id=E0000000000')[0], 400)


class OldTrials(Case):
    def test_a_trial_with_a_picked_way(self):
        """a trial of before 2026-12-30 names a strategy and a kit: it opens, stands in the list, is run again the way of now, and can be deleted"""
        id = self.start(); self.done(id); old = 'E0123456789'; path = nest_lab._stored(id)
        with open(path, encoding='utf-8') as f: e = json.load(f)
        e.update(id=old); e['config'].update(strategy='repeat_fill', kit=3, seconds=10.0)
        for r in e['stocks'].values(): r.pop('way'); r.pop('tried')
        with open(nest_lab._stored(old), 'w', encoding='utf-8') as f: json.dump(e, f)
        self.assertEqual(self.ok('experiment?id=' + old)['ways'], ['repeat_fill']); self.assertEqual(len(self.ok('experiments')['experiments']), 2)
        self.assertEqual({tuple(x['ways']) for x in self.ok('compare', dict(ids=[id, old], goals=['sheets']))['experiments']}, {('free',), ('repeat_fill',)})
        new, = self.ok('again', dict(id=old))['ids']; self.assertNotIn(new, (old,)); self.assertEqual(self.done(new)['ways'], ['free'])
        p = mock.patch.object(app, 'conn', lambda: None); p.start(); self.addCleanup(p.stop); self.until(lambda: not nest_lab.running())
        self.ok('delete', dict(id=old)); self.assertNotIn(old, [x['id'] for x in self.ok('experiments')['experiments']])


class Talking(Case):
    def test_off(self):
        with mock.patch.dict(os.environ, ANTHROPIC_API_KEY=''):
            c = self.ok('overview')['copilot']; self.assertFalse(c['available']); self.assertTrue(c['why']); self.refused('by hand', 'ask', dict(text='hello'), status=409)

    def on(self, *lines, **k):
        script = made.Script(*lines, **k)
        n = nest_lab._nestlab(app.CFG)
        for p in (mock.patch.dict(os.environ, ANTHROPIC_API_KEY='secret-1'), mock.patch.object(nest_lab.importlib.util, 'find_spec', lambda name: True), mock.patch.object(n, 'Claude', lambda *a: script)): p.start(); self.addCleanup(p.stop)
        return script

    def answer(self, text, talk=None):
        i = self.ok('ask', dict(text=text, talk=talk))['talk']
        return i, self.until(lambda: not (t := self.ok('talk?id=' + i))['busy'] and t)

    def test_a_trial_by_words(self):
        config = dict(model=A, units=4, profile=None, engine=None, assemblies=None, stocks=['4mm MS'], sheet=None, later=[], seconds=1, seed=1)
        run = lambda history: [('run_nesting', dict(id=nest_lab.lab(app.CFG).experiments()[0]['id'], wait_seconds=60))]
        self.on([('configure_experiment', config)], run, 'Done.', 'It takes 77 sheets.', 'It takes 77 sheets.')
        i, t = self.answer('try it'); self.assertEqual([m['role'] for m in t['messages']], ['user', 'copilot']); self.assertEqual((t['messages'][1]['text'], t['messages'][1]['stop']), ('Done.', 'end'))
        e, = self.ok('experiments')['experiments']; self.assertEqual((e['status'], e['by']), ('done', 'copilot')); self.assertTrue(self.ok('experiment?id=' + e['id'])['programs']['4mm MS'][0]['picture'])
        self.assertGreater(t['usd'], 0); self.assertGreater(self.ok('overview')['copilot']['usd_today'], 0)
        _, t = self.answer('how many?', i); self.assertEqual(len(t['messages']), 4); self.assertIn('77', ' '.join(t['messages'][3]['unsourced']))
        self.assertNotIn('secret-1', json.dumps(t))

    def test_the_day_is_paid_up(self):
        self.on('a', 'b', usd=3.0)
        i, _ = self.answer('one'); self.refused("today's", 'ask', dict(text='two', talk=i), status=409)

    def test_questions_at_once_count_together(self):
        self.on('a'); usd = nest_lab.copilot(app.CFG)
        def open_talks(**busy): return {k: dict(busy=b, messages=[], copilot=mock.Mock(spent=0.0)) for k, b in busy.items()}
        with mock.patch.dict(nest_lab._TALKS, open_talks(a=True, b=True, c=True, d=False)):
            self.refused('Three questions', 'ask', dict(text='x', talk='d'), status=409); self.refused('Three questions', 'ask', dict(text='x'), status=409)
            self.refused('last question', 'ask', dict(text='x', talk='a'), status=409)
        with mock.patch.dict(nest_lab._TALKS, open_talks(a=True, b=False)), mock.patch.object(nest_lab, '_today', lambda: usd['usd_day'] - usd['usd_talk'] / 2):
            self.refused("today's", 'ask', dict(text='x', talk='b'), status=409)          # what the other one may still cost counts

    def test_a_wrong_question(self):
        self.on('a')
        self.refused('characters', 'ask', dict(text='  ')); self.refused('characters', 'ask', dict(text='x' * 5000)); self.refused('over', 'ask', dict(text='x', talk='gone'), status=404)
        self.assertEqual(self.call('nest_lab/talk?id=gone')[0], 404)


if __name__ == '__main__':
    unittest.main()
