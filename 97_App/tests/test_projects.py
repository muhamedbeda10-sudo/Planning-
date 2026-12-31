"""The projects (core/projects.py) over HTTP, on a small made-up library and drawings the test writes: an upload, its versions, what is
proposed from today's data, two screens, the confirmed list (docs/tasks/README.md, T015, T016)."""
import csv, json, os, sys, tempfile, threading, time, unittest, urllib.error, urllib.parse, urllib.request
from dataclasses import replace
from http.server import ThreadingHTTPServer
from unittest import mock
APP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [APP, os.path.join(APP, 'engine'), os.path.join(APP, 'engine', 'nestlab', 'tests')]
import app  # noqa: E402
from core import db, projects, runner  # noqa: E402
from nestlab.geometry import Line, write_dxf  # noqa: E402
from test_g2_topology import drawing  # noqa: E402
from test_g3_parts import box  # noqa: E402
from test_g7_grouping import plate, text  # noqa: E402
from test_project import gapped  # noqa: E402

M, OTHER = '12345E11M11', '54321E11M11'
COLS = 'part_id,model_id,plan_group,design_code,assembly,part_name,size_text,thk_mm,L_mm,W_mm,area_mm2,material,qty_per_assy,qty_per_unit,kind,machine,in_cut_set'.split(',')


def row(id, model, thk, L, W, pieces, name='', group='TN', material='M.S', machine='Bodor laser', cut='Yes'):
    return dict(zip(COLS, [id, model, group, 'D', group + ' Tank', name or id, '', thk, L, W, '', material, pieces, pieces, 'Sheet part', machine, cut]))


DATA = [row('A-1', M, 5, 200, 100, 2, 'Wall'), row('A-2', M, 5, 210, 100, 4, 'Base'), row('B-1', OTHER, 3, 220, 100, 6, 'Lid', 'TC')]
def ring(*pts): return [replace(plate(0, 0)[0], start=a, end=b) for a, b in zip(pts, pts[1:] + pts[:1])]


SHEET = [*plate(0, 0), *plate(0, -150, 210), text('5mm', 50, 160), *plate(1000, 0, 220), text('3mm', 1050, 160)]          # Wall, Base; Lid


class Case(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory(ignore_cleanup_errors=True); self.addCleanup(d.cleanup); self.d = d.name
        os.makedirs(os.path.join(self.d, 'lib', '10_TX_Library')); self.data(DATA)
        cfg = app.CFG | dict(library_root=os.path.join(self.d, 'lib'), python=sys.executable)
        for p in (mock.patch.object(app, 'CFG', cfg), mock.patch.object(projects, 'ROOT', os.path.join(self.d, 'projects')), mock.patch.dict(os.environ, PLANNING_SHARED_KEY='', ATC_DB_PATH=os.path.join(self.d, 'atc.db')), mock.patch.object(app, '_TL', threading.local())): p.start(); self.addCleanup(p.stop)
        db.open_db().close()
        projects._IN.clear()
        s = ThreadingHTTPServer(('127.0.0.1', 0), app.H); self.addCleanup(s.server_close); self.addCleanup(s.shutdown); self.addCleanup(self.quiet)
        self.url = f'http://127.0.0.1:{s.server_address[1]}/api/'
        threading.Thread(target=s.serve_forever, daemon=True).start()

    def quiet(self): self.until(lambda: not projects.running())

    def until(self, f, s=60):
        end = time.monotonic() + s
        while not (x := f()): self.assertLess(time.monotonic(), end, 'it did not happen'); time.sleep(0.02)
        return x

    def data(self, rows):
        with open(os.path.join(self.d, 'lib', '10_TX_Library', 'tx_cut_parts.csv'), 'w', newline='') as f: w = csv.DictWriter(f, COLS); w.writeheader(); w.writerows(rows)

    def call(self, path, body=None, name=None):
        raw = body if isinstance(body, bytes) else None if body is None else json.dumps(body).encode()
        r = urllib.request.Request(self.url + path, raw, {'X-Filename': urllib.parse.quote(name)} if name else {})
        try:
            with urllib.request.urlopen(r) as a: status, raw = a.status, a.read()
        except urllib.error.HTTPError as e:
            with e: status, raw = e.code, e.read()
        return status, raw

    def ok(self, what, body=None):
        s, a = self.call('projects/' + what, body); a = json.loads(a); self.assertEqual(s, 200, a); return a

    def refused(self, says, what, body, status=400):
        s, a = self.call('projects/' + what, body); a = json.loads(a); self.assertEqual(s, status, a); self.assertIn(says, a['error'])

    def bytes(self, *ents):
        f = os.path.join(self.d, 'w.dxf'); write_dxf(replace(drawing(*ents)), f)
        with open(f, 'rb') as x: return x.read()

    def upload(self, body, name='sheet.dxf'):
        s, a = self.call('projects/upload', body, name); a = json.loads(a)
        if s != 200: return a['error']
        return self.until(lambda: (r := self.ok('reading?id=' + a['id']))['state'] != 'reading' and r)

    def new(self, *ents, model=M): return self.ok('keep', dict(id=self.upload(self.bytes(*(ents or SHEET)))['id'], model=model))

    def one(self, v='', model=M): return self.ok(f'one?model={model}&version={v}')

    def ask(self, x, kind): return [q for q in x['questions'] if q['kind'] == kind]

    def settle(self, x):
        """the heading is right, whatever today's data has"""
        say = [(i, q['choices'][0]['value']) for q in x['questions'] if q['kind'] == 'thickness' for i in q['items']]; return self.say(x, *say) if say else x

    def part(self, x, L): return next(p for p in x['parts'] if abs(p['length'] - L) < 0.5)

    def say(self, x, *pairs): return self.ok('answer', dict(model=x['model'], version=x['version'], answers=[dict(key=i['key'], seen=i['seen'], value=v) for i, v in pairs]))

    def confirm(self, x): return self.ok('confirm', dict(model=x['model'], version=x['version'], sign=x['sign']))


class Store(Case):
    def test_upload_refused(self):
        for body, name, why in ((b'x', 'a.pdf', 'DXF or a DWG'), (b'', 'a.dxf', 'empty'), (b'nonsense', 'a.dwg', 'Save it as DXF')): self.assertIn(why, self.upload(body, name))
        for body in (b'nonsense', self.bytes(text('5mm', 0, 0))): r = self.upload(body); self.assertEqual(r['state'], 'refused'); self.assertTrue(r['why'])
        with mock.patch.object(app.H, 'MAX_BODY', 10): self.assertEqual(self.call('projects/upload', b'0\nSECTION\n  ', 'a.dxf')[0], 413)
        self.assertEqual(os.listdir(os.path.join(self.d, 'projects', '.incoming')), []); self.assertEqual(self.ok('list')['projects'], [])
        id = self.upload(self.bytes(*SHEET))['id']
        for m in ('', '../x', '12345', '12345E11M11/..'): self.refused('is no model', 'keep', dict(id=id, model=m))
        self.assertEqual(self.ok('list')['projects'], []); self.refused('gone', 'keep', dict(id='0' * 32, model=M), 404)

    def test_a_dwg_that_cannot_be_opened(self):
        with mock.patch.dict(os.environ, NESTLAB_DWG2DXF='/nowhere/dwg2dxf'): r = self.upload(b'AC1032 made up', 'a.dwg')
        self.assertEqual((r['state'], r['why']), ('refused', 'This DWG could not be opened. Save it as DXF and upload that'))

    def test_one_at_a_time_and_busy(self):
        with mock.patch.dict(projects._READ, id='x'):
            self.assertTrue(runner.busy()['busy']); s, a = self.call('projects/upload', self.bytes(*SHEET), 'a.dxf'); self.assertEqual(s, 409); self.assertIn('being read', json.loads(a)['error'])
        self.assertFalse(runner.busy()['project'])

    def test_too_long(self):
        with mock.patch.object(projects, 'READ_SECONDS', 0.01): r = self.upload(self.bytes(*SHEET))
        self.assertEqual(r['state'], 'refused')

    def test_versions(self):
        a = self.new(); self.assertEqual(a, dict(model=M, version=1, same=False)); one = self.one(); self.confirm(self.settle(one)); one = self.one(1)
        b = self.new(*SHEET, *plate(1000, -150, 230)); self.assertEqual(b['version'], 2); self.assertEqual({k: v for k, v in self.one(1).items() if k != 'versions'}, {k: v for k, v in one.items() if k != 'versions'})
        self.assertEqual((self.one()['version'], self.one()['use'], len(self.one()['parts'])), (2, 1, 4))
        self.refused('not confirmed', 'use', dict(model=M, version=2, seen=1), 409)
        x = self.one(); self.confirm(self.settle(x)); self.assertEqual(self.one()['use'], 2)
        self.assertEqual(self.ok('use', dict(model=M, version=1, seen=2))['use'], 1); self.refused('Another screen', 'use', dict(model=M, version=1, seen=2), 409)
        self.assertEqual([p['versions'] for p in self.ok('list')['projects']], [2])

    def settle(self, x):
        """types what nothing proposes"""
        while x['questions']:
            q = x['questions'][0]; v = dict(pieces=1, group='TN') if q['kind'] == 'pieces' else dict(keep=True)
            x = self.say(x, *[(i, v) for i in q['items']])
        return x

    def test_same_file(self):
        body = self.bytes(*SHEET); keep = lambda: self.ok('keep', dict(id=self.upload(body)['id'], model=M))
        self.assertEqual([keep(), keep()], [dict(model=M, version=1, same=False), dict(model=M, version=1, same=True)])

    def test_two_answers(self):
        self.new(); x = self.one(); p = self.part(x, 220); i = dict(key='part:' + p['key'], seen=0); self.say(x, (i, dict(pieces=7)))
        self.refused('pieces 7', 'answer', dict(model=M, version=1, answers=[dict(i, value=dict(pieces=8)), dict(key='part:' + self.part(x, 200)['key'], seen=0, value=dict(pieces=9))]), 409)
        x = self.one(); self.assertEqual([self.part(x, n)['pieces'] for n in (220, 200)], [7, 2])                   # none of the refused ones

    def test_wrong_answers(self):
        self.new(); x = self.one(); k = 'part:' + self.part(x, 200)['key']; send = lambda k, v: dict(model=M, version=1, answers=[dict(key=k, seen=0, value=v)])
        for v in (dict(pieces=0), dict(pieces=float('inf')), dict(pieces=1.5), dict(pieces=True), dict(thickness=5), dict(thickness=-1, material='MS'), dict(thickness=5, material='wood'), dict(group='XX'), dict(machine='axe'), dict(row='B-1'), dict(other=1), {}, 5): self.refused('', 'answer', send(k, v))
        for bad in ('part:nothing', 'gap:nothing', 'row:A-1', 'title:x', 'x'): self.refused('No such question', 'answer', send(bad, dict(keep=True)))
        self.refused('version', 'answer', send(k, dict(pieces=2)) | dict(version='1')); self.assertEqual(self.one()['parts'], x['parts'])

    def test_confirm_refused_while_open(self):
        self.new(*SHEET, *plate(1000, -300, 240)); x = self.one(); self.refused('pieces for a unit', 'confirm', dict(model=M, version=1, sign=x['sign']), 409)
        y = self.settle(x); self.refused('changed since', 'confirm', dict(model=M, version=1, sign=x['sign']), 409); done = self.confirm(y); self.assertTrue(done['confirmed'])
        self.assertEqual([p['label'] for p in done['parts']], ['5mm MS 1 Wall', '5mm MS 2 Base', '3mm MS 1 Lid', '3mm MS 2']); self.assertEqual(self.confirm(y)['confirmed'], done['confirmed'])
        self.refused('confirmed', 'answer', dict(model=M, version=1, answers=[dict(key='part:' + x['parts'][0]['key'], seen=0, value=dict(pieces=3))]), 409)

    def test_data_changed_before_confirm(self):
        self.new(); x = self.settle(self.one()); self.data([row('A-1', M, 5, 200, 100, 3, 'Wall'), *DATA[1:]]); self.refused('changed since', 'confirm', dict(model=M, version=1, sign=x['sign']), 409)

    def test_answers_carried(self):
        ents = [*SHEET, *plate(1000, -150, 240), *plate(1000, -300, 250)]; self.new(*ents); x = self.one()
        x = self.say(x, *[(dict(key='part:' + self.part(x, n)['key'], seen=0), dict(pieces=n // 10, group='TN')) for n in (240, 250)]); self.confirm(x)
        moved = [*plate(0, 0), *plate(0, -150, 210), text('5mm', 50, 160), *plate(1000, 0, 220), text('3mm', 1050, 160), *plate(1300, 0, 260), *plate(1000, -400, 240), *plate(0, -300, 250)]
        self.new(*moved); y = self.one(); self.assertEqual((self.part(y, 240)['pieces'], self.part(y, 250)['pieces']), (24, None))        # 250 stands under another thickness now
        self.assertEqual([len(q['items']) for q in self.ask(y, 'pieces')], [2]); z = self.confirm(self.settle(y))
        was, now = ({p['length']: p['label'] for p in v['parts']} for v in (self.one(1), z)); self.assertEqual([now[n] for n in (200, 210, 220, 240)], [was[n] for n in (200, 210, 220, 240)]); self.assertEqual((was[250], now[260], now[250]), ('3mm MS 3', '3mm MS 4', '5mm MS 3'))

    def test_change_a_confirmed_list(self):
        self.new(); self.confirm(self.settle(self.one())); self.assertEqual(self.ok('change', dict(model=M, version=1, newest=1)), dict(model=M, version=2)); y = self.one()
        self.assertEqual((y['version'], y['use'], y['questions']), (2, 1, [])); self.say(y, (dict(key='part:' + self.part(y, 200)['key'], seen=0), dict(pieces=9))); self.assertEqual((self.part(self.one(), 200)['pieces'], self.part(self.one(1), 200)['pieces']), (9, 2))
        self.assertEqual(self.ok('change', dict(model=M, version=2, newest=2))['version'], 2); self.refused('already', 'change', dict(model=M, version=1, newest=1), 409)

    def test_the_audit_names_the_project(self):
        self.new(); self.confirm(self.settle(self.one())); self.ok('change', dict(model=M, version=1, newest=1)); self.ok('use', dict(model=M, version=0, seen=1)); r = self.upload(self.bytes(*SHEET), 'other.dxf'); self.ok('drop', dict(id=r['id']))
        self.refused('Another screen', 'use', dict(model=M, version=1, seen=1), 409)                                                  # not done, not written
        c = db.connect(); self.addCleanup(c.close); said = [(x['note'], x['row_key'], x['op']) for x in c.execute("SELECT * FROM audit_log WHERE table_name='projects' ORDER BY rowid")]
        self.assertEqual([x for x in said if x[0] != 'answer'], [('keep', f'{M}/1', 'update'), ('confirm', f'{M}/1', 'update'), ('change', f'{M}/2', 'update'), ('use', f'{M}/0', 'update'), ('drop', 'other.dxf', 'delete')])
        self.assertTrue(all(x[1] == f'{M}/1' for x in said if x[0] == 'answer'))

    def test_an_earlier_drawing_again(self):
        """the right file, a wrong one, the right one again: it is taken up again with its own answers, and can be confirmed"""
        body = self.bytes(*SHEET); keep = lambda b: self.ok('keep', dict(id=self.upload(b)['id'], model=M)); keep(body); x = self.one(); self.say(x, (dict(key='part:' + self.part(x, 200)['key'], seen=0), dict(pieces=9))); x = self.one()
        keep(self.bytes(*plate(0, 0, 777), text('5mm', 50, 160))); self.refused('newer', 'confirm', dict(model=M, version=1, sign=x['sign']), 409)
        self.assertEqual(keep(body), dict(model=M, version=3, same=False)); y = self.one(); self.assertEqual(self.part(y, 200)['pieces'], 9); self.assertTrue(self.confirm(y)['confirmed'])
        self.assertEqual(self.ok('change', dict(model=M, version=2, newest=3))['version'], 4); self.assertTrue(self.part(self.one(), 777))

    def test_kept_twice(self):
        """the press on Save that is sent again gets the version it made"""
        id = self.upload(self.bytes(*SHEET))['id']; a, b = (self.ok('keep', dict(id=id, model=M)) for _ in range(2)); self.assertEqual((a, len(self.one()['versions'])), (b, 1)); self.assertEqual(self.ok('reading?id=' + id)['state'], 'kept')

    def test_alike_parts_moved(self):
        """two of one shape under two headings, one given to the laser, the drawing moved: the choice and the numbers stay. Moved so that
        nothing tells two answered ones apart: it is said"""
        two = lambda x=0, y=0: [*box(x, y, 400, 100), text('5mm', x + 50, y + 160), *box(x + 1000, y, 400, 100), text('3mm', x + 1050, y + 160)]
        self.new(*two()); x = self.settle(self.one()); p = next(p for p in x['parts'] if p['thickness'] == 5); x = self.say(x, (dict(key='part:' + p['key'], seen=p['seen']), dict(machine='laser'))); self.confirm(x)
        self.new(*two(1000, 40)); y = self.one(); on = lambda x: {p['thickness']: (p['machine'], p['pieces']) for p in x['parts']}; self.assertEqual((on(y), y['warnings']), (on(x), [])); self.assertEqual([p['label'] for p in self.confirm(y)['parts']], ['5mm MS 1', '3mm MS 1'])
        self.new(*box(0, 0, 400, 100), *box(0, -300, 400, 100), text('5mm', 50, 160), model=OTHER); z = self.settle(self.one(model=OTHER)); self.say(z, (dict(key='part:' + z['parts'][0]['key'], seen=z['parts'][0]['seen']), dict(machine='laser')))
        self.new(*box(700, 0, 400, 100), *box(0, -900, 400, 100), text('5mm', 50, 160), model=OTHER); self.assertIn('2 parts moved', self.one(model=OTHER)['warnings'][-1])

    def test_another_heading_keeps_the_machine(self):
        self.new(*box(0, 0, 400, 100), text('5mm', 50, 160)); x = self.one(); self.say(x, (dict(key='part:' + x['parts'][0]['key'], seen=0), dict(machine='laser', pieces=3, group='TN')))
        self.new(*box(0, 0, 400, 100), text('3mm', 50, 160)); y = self.one(); p, = y['parts']; self.assertEqual((p['machine'], p['pieces'], y['questions'][0]['kind']), ('laser', None, 'pieces'))

    def test_a_gap_that_grew_is_asked_again(self):
        self.new(*SHEET, *gapped(0.3, 0, -600)); x = self.one(); q, = self.ask(x, 'gap'); self.say(x, (q['items'][0], dict(close=True)))
        self.new(*SHEET, *gapped(0.3, 0, -600), text('n', 0, 900)); self.assertEqual(self.ask(self.one(), 'gap'), []); self.new(*SHEET, *gapped(0.4, 0, -600)); self.assertEqual(len(self.ask(self.one(), 'gap')), 1)

    def test_the_reader_gets_no_keys(self):
        with mock.patch.dict(os.environ, ANTHROPIC_API_KEY='secret', PLANNING_SHARED_KEY=''), mock.patch.object(projects.subprocess, 'Popen', side_effect=OSError('seen')) as p: self.upload(self.bytes(*SHEET))
        env = p.call_args[1]['env']; self.assertEqual([k for k in env if k.startswith('ANTHROPIC') or k == 'PLANNING_SHARED_KEY'], []); self.assertIn('.incoming', env['TMPDIR'])         # what a stopped reading leaves goes with the upload

    def test_back_to_todays_data(self):
        self.new(); self.assertIsNone(self.one()['use']); self.confirm(self.settle(self.one())); self.assertEqual(self.ok('use', dict(model=M, version=0, seen=1))['use'], 0); self.assertEqual(self.ok('use', dict(model=M, version=1, seen=0))['use'], 1)

    def test_the_whole_drawing_moved(self):
        """three alike under one heading, one answered: the answer goes with that one, though the drawing lies elsewhere"""
        three = lambda x, y: [*plate(x, y), *plate(x, y - 150), *plate(x, y - 300), *plate(x, y - 450, 210), text('5mm', x + 50, y + 160), *plate(x + 1000, y, 220), text('3mm', x + 1050, y + 160)]
        self.new(*three(0, 0)); x = self.one(); mine = next(p for p in x['parts'] if p['length'] == 200 and round(p['box'][1]) == -150); self.say(x, (dict(key='part:' + mine['key'], seen=0), dict(pieces=9)))
        self.new(*three(340, 150)); x = self.one(); self.assertEqual(([round(p['box'][1]) for p in x['parts'] if p['pieces'] == 9], x['warnings']), ([0], []))

    def test_left_out_is_not_carried_to_another_place(self):
        """a part left out stays out where it stood; one of the same shape at another place under another heading is a part"""
        self.new(); x = self.one(); self.say(x, (dict(key='part:' + self.part(x, 220)['key'], seen=0), dict(out=True)))
        self.new(*SHEET[:-6], *plate(2000, 0, 220), text('8mm', 2050, 160)); x = self.one(); self.assertEqual((self.part(x, 220)['open'], x['out']), ('thickness', []))

    def test_the_file_comes_back(self):
        body = self.bytes(*SHEET); self.ok('keep', dict(id=self.upload(body)['id'], model=M)); self.assertEqual(self.call(f'projects/file?model={M}&version=1'), (200, body)); self.assertEqual(self.call('projects/file?model=../..&version=1')[0], 400)


class Proposed(Case):
    def test_proposed_from_the_model(self):
        self.new(); x = self.one(); p = self.part(x, 200); self.assertEqual((p['pieces'], p['group'], p['assembly'], p['name'], p['basis'], p['row'], p['machine']), (2, 'TN', 'TN Tank', 'Wall', 'model', 'A-1', 'laser'))
        p = self.part(x, 220); self.assertEqual((p['pieces'], p['group'], p['name'], p['basis'], p['models']), (6, 'TC', 'Lid', 'others', 1)); self.assertEqual(x['questions'], [])

    def test_two_rows_fit(self):
        self.data([*DATA, row('A-3', M, 5, 201, 100, 1, 'Wall two')]); self.new(); x = self.one(); q, = x['questions']
        self.assertEqual((q['kind'], [c['name'] for c in q['choices']]), ('row', ['Wall', 'Wall two', 'Wall, Wall two'])); x = self.say(x, (q['items'][0], q['choices'][1]['value']))
        self.assertEqual((self.part(x, 200)['pieces'], x['questions']), (1, []))

    def test_drawn_once_for_two_rows(self):
        self.data([*DATA, row('A-3', M, 5, 200, 100, 1, 'Wall right')]); self.new(); x = self.one(); q, = x['questions']; both = q['choices'][-1]; self.assertEqual((both['of'], both['pieces']), ('together', 3))
        x = self.say(x, (q['items'][0], both['value'])); self.assertEqual((self.part(x, 200)['pieces'], x['questions']), (3, []))

    def test_counted_together_is_counted_once(self):
        """a left and a right one drawn once and counted together; the next version draws both: no row of theirs gives its count again. So too for an outline 3 mm longer"""
        pair = [row('A-1', M, 5, 200, 100, 1, 'Left'), row('A-3', M, 5, 200, 100, 1, 'Right')]; self.data(pair); self.new(*plate(0, 0), text('5mm', 50, 160)); x = self.one(); q, = x['questions']; self.confirm(self.say(x, (q['items'][0], q['choices'][-1]['value'])))
        self.new(*plate(0, 0), *plate(0, -150), text('5mm', 50, 160)); q, = self.one()['questions']; self.assertEqual(q['kind'], 'pieces')
        self.data([pair[0], row('A-3', M, 5, 203, 100, 1, 'Right')]); self.new(*plate(0, 0, 201.5), *plate(0, -150, 204.5), text('5mm', 50, 160)); x = self.one(); q = x['questions'][0]
        both = dict(row='A-1', pieces=2, also=['A-3']); x = self.say(x, (dict(key='part:' + self.part(x, 201.5)['key'], seen=q['items'][0]['seen']), both)); q, = x['questions']; self.assertEqual((q['kind'], self.part(x, 204.5)['pieces']), ('pieces', None))

    def test_no_other_row_stands_in(self):
        """the row of an outline was counted with its neighbour: its pieces are asked, not taken from another model or another thickness"""
        both = dict(row='A-1', pieces=2, also=['A-3']); pair = [row('A-1', M, 5, 200, 100, 1, 'Left'), row('A-3', M, 5, 203, 100, 1, 'Right')]
        for more in (row('A-8', M, 5, 205, 100, 6, 'Rib'), row('B-7', OTHER, 5, 205, 100, 6, 'Lid'), row('A-7', M, 10, 205, 100, 7, 'Foot')):
            with self.subTest(more['part_id']):
                self.data([*pair, more]); self.new(*plate(0, 0, 201.5), *plate(0, -150, 204.5), text('5mm', 50, 160), *([] if more['model_id'] == OTHER else plate(1000, 0, 300)))
                x = self.one(); i = lambda L: dict(key='part:' + self.part(x, L)['key'], seen=self.part(x, L)['seen']); x = self.settle(self.say(x, (i(204.5), None))); x = self.say(x, (i(201.5), both))
                self.assertEqual((self.part(x, 204.5)['open'], self.part(x, 204.5)['pieces']), ('pieces', None)); x = self.say(x, (i(204.5), dict(pieces=3, group='TN'))); self.assertEqual((self.part(x, 204.5)['pieces'], self.part(x, 204.5)['name'], self.part(x, 204.5).get('open')), (3, '', None))

    def test_typed_pieces_still_ask_which_row(self):
        """the pieces are typed, then the thickness: two own parts fit, so it is asked which one, and no other model gives its name"""
        self.data([*(row(f'A-{n}', M, t, 200, 100, k, n, 'CB') for n, t, k in (('Base', 5, 2), ('Left', 6, 1), ('Right', 6, 1))), row('B-1', OTHER, 6, 200, 100, 6, 'Lid')]); self.new(*plate(0, 0), text('5mm', 50, 160)); x = self.one(); i = lambda: dict(key='part:' + x['parts'][0]['key'], seen=x['parts'][0]['seen'])
        x = self.say(x, (i(), dict(pieces=4))); x = self.say(x, (i(), dict(thickness=6, material='MS'))); q, = x['questions']; self.assertEqual(q['kind'], 'row'); x = self.say(x, (i(), q['choices'][1]['value']))
        self.assertEqual((x['parts'][0]['name'], x['parts'][0]['group'], x['parts'][0]['pieces'], x['questions']), ('Right', 'CB', 4, []))

    def test_another_row_brings_its_own_count(self):
        self.data([row('A-1', M, 5, 200, 100, 1, 'Left'), row('A-3', M, 5, 200, 100, 1, 'Right')]); self.new(*plate(0, 0), text('5mm', 50, 160)); x = self.one(); q, = x['questions']; k = q['items'][0]['key']
        x = self.say(x, (dict(key=k, seen=0), q['choices'][-1]['value'])); x = self.say(x, (dict(key=k, seen=1), dict(row='A-3'))); self.assertEqual((x['parts'][0]['name'], x['parts'][0]['pieces']), ('Right', 1))
        x = self.say(x, (dict(key=k, seen=2), dict(pieces=7))); x = self.say(x, (dict(key=k, seen=3), dict(row='A-1'))); self.assertEqual((x['parts'][0]['name'], x['parts'][0]['pieces']), ('Left', 7))                       # a typed one stays

    def test_one_row_given_twice_is_asked_again(self):
        """two screens: one counts both rows on an outline, the other gives the other outline one of them, or both: never more than the two rows"""
        self.data([row('A-1', M, 5, 200, 100, 1, 'Left'), row('A-3', M, 5, 201, 100, 1, 'Right')]); both = dict(row='A-1', pieces=2, also=['A-3']); n = 0
        for late in (both, dict(row='A-3')):
            for first, then in ((both, late), (late, both)):
                n += 1; self.new(*plate(0, 0, 199), *plate(0, -150, 202), *plate(3000, 0, 300 + 10 * n), text('5mm', 50, 160)); x = self.one(); at = lambda L: next(p for p in x['parts'] if abs(p['length'] - L) < .5); i = lambda L: dict(key='part:' + at(L)['key'], seen=at(L)['seen'])
                x = self.say(x, (i(199), None), (i(202), None)); x = self.say(x, (i(199), first), (i(202), then))
                self.assertIn('open', at(202)); self.refused('wait', 'confirm', dict(model=M, version=x['version'], sign=x['sign']), 409)
                if at(202)['open'] == 'pieces': x = self.say(x, (i(202), dict(pieces=5, group='TN'))); self.assertEqual((at(202)['pieces'], at(202).get('open')), (5, None))

    def test_two_outlines_two_rows(self):
        """the second outline takes the row that is left"""
        self.data([*DATA, row('A-3', M, 5, 200, 100, 1, 'Wall right')]); self.new(*SHEET, *plate(0, -300, 200)); x = self.one(); self.assertEqual([(q['kind'], len(q['choices'])) for q in x['questions']], [('row', 2)] * 2)
        q = x['questions'][0]; x = self.say(x, (q['items'][0], q['choices'][0]['value'])); self.assertEqual((sorted(p['pieces'] for p in x['parts'] if p['length'] == 200), x['questions']), ([1, 2], []))

    def test_other_models_differ(self):
        self.data([*DATA, row('C-1', '11111E11M11', 3, 220, 100, 8, 'Lid', 'TC')]); self.new(); q, = self.one()['questions']; self.assertEqual((q['kind'], [c['pieces'] for c in q['choices']]), ('pieces', [6, 8]))

    def test_the_drawing_is_the_whole(self):
        """what today's data has and the drawing has not is not asked about and not in the list; an assembly with nothing drawn is said"""
        self.data([*DATA, row('A-4', M, 8, 500, 300, 1), row('A-5', M, 8, 400, 300, 1, group='CB')]); self.new(); x = self.one(); self.assertEqual((x['questions'], x['missing'], len(x['parts'])), ([], ['CF', 'CB'], 3))
        done = self.confirm(x); self.assertEqual((len(done['parts']), done['missing']), (3, ['CF', 'CB'])); self.assertEqual(self.ok('list')['without'], [OTHER])
        self.data(DATA); self.new(*SHEET, *plate(1000, -150, 230), model=OTHER); self.assertEqual(self.one(model=OTHER)['missing'], [])                 # one part has no assembly yet

    def test_other_thickness_in_the_data(self):
        """5 drawn, 10 in the data: asked; the drawing is right, so the name and the count come with it and the difference is said"""
        self.data([row('A-1', M, 10, 200, 100, 2, 'Wall'), *DATA[1:]]); self.new(); x = self.one(); self.ask(x, 'thickness'); x = self.settle(x); p = self.part(x, 200)
        self.assertEqual((x['questions'], p['thickness'], p['pieces'], p['name'], p['data']), ([], 5, 2, 'Wall', [10, 'MS']))
        self.data([row('A-1', M, 10, 200, 100, 2, 'Wall'), row('A-3', M, 8, 200, 100, 1, 'Eye'), *DATA[1:]]); q, = self.one()['questions']; self.assertEqual((q['kind'], [(c['name'], c['thickness']) for c in q['choices']]), ('row', [('Wall', 10), ('Eye', 8)]))

    def test_an_answer_changes_no_other_part(self):
        """5 and 8 mm drawn, 5 and 10 mm in the data: the 5 mm one is the Wall whatever is said of the other; said to be the Wall too, they share its count"""
        self.data([*DATA, row('A-3', M, 10, 200, 100, 4, 'Eye')]); self.new(*SHEET, *plate(2000, 0), text('8mm', 2050, 160)); x = self.settle(self.one()); q, = x['questions']; at = lambda x, t: next(p for p in x['parts'] if p['length'] == 200 and p['thickness'] == t)
        self.assertEqual((q['kind'], at(x, 5)['name'], at(x, 5)['pieces']), ('row', 'Wall', 2)); say = {c['name']: c['value'] for c in q['choices']}
        y = self.say(x, (q['items'][0], say['Eye'] | dict(thickness=8, material='MS'))); self.assertEqual((y['questions'], at(y, 5)['pieces'], at(y, 8)['pieces']), ([], 2, 4))
        y = self.say(y, (dict(key=q['items'][0]['key'], seen=2), say['Wall'] | dict(thickness=8, material='MS'))); q, = y['questions']; self.assertEqual((q['kind'], q['total'], at(y, 5)['name']), ('share', 2, 'Wall'))

    def test_left_out_then_confirmed(self):
        """also a part whose count came from other models"""
        self.new(); x = self.one(); done = self.confirm(self.say(x, (dict(key='part:' + self.part(x, 220)['key'], seen=0), dict(out=True)))); self.assertEqual((len(done['parts']), len(done['out'])), (2, 1))

    def test_nothing_without_a_count(self):
        self.new(); x = self.one()
        with mock.patch.object(projects, '_look', lambda *a: dict(parts=[dict(p, pieces=None) for p in x['parts']], out=[], missing=[], questions=[])): self.refused('no number of pieces', 'confirm', dict(model=M, version=1, sign='x'), 409)

    def test_one_count_for_outlines_near_one_size(self):
        """outlines up to 4 mm apart that one row of the data fits share its count, whichever comes first"""
        for sizes, L in (((399, 401.2), 400.1), ((398.3, 401.7, 400), 400)):
            with self.subTest(sizes): self.data([*DATA, row('B-9', OTHER, 5, L, 100, 6)]); self.new(*SHEET, *(e for i, w in enumerate(sizes) for e in plate(0, -300 - 150 * i, w))); q, = self.one()['questions']; self.assertEqual((q['kind'], q['total'], q['given'], len(q['items'])), ('share', 6, 0, len(sizes)))

    def test_two_outlines_share_a_count(self):
        self.new(*SHEET, *plate(0, -300, 200)); x = self.one(); q, = x['questions']; self.assertEqual((q['kind'], q['total'], q['each'], len(q['items'])), ('share', 2, 1, 2))
        x = self.say(x, *[(i, dict(pieces=1)) for i in q['items']]); self.assertEqual((x['questions'], sum(p['pieces'] for p in x['parts'] if p['length'] == 200)), ([], 2))

    def test_a_material_with_no_thickness_is_asked_once(self):
        self.data([*DATA, row('A-8', M, 5, 240, 100, 1, material='S.S')]); self.new(*SHEET, *plate(2000, 0, 240), *plate(2000, -150, 250), text('S.S', 2050, 160)); x = self.one(); q, = self.ask(x, 'material')
        self.assertEqual((len(q['items']), q['choices'][0]['value']), (2, dict(thickness=5, material='SS'))); x = self.say(x, *[(i, q['choices'][0]['value']) for i in q['items']]); self.assertEqual((self.part(x, 240)['pieces'], [q['kind'] for q in x['questions']]), (1, ['pieces']))

    def test_a_shape_that_leans_is_found_by_its_drawn_box(self):
        """the data has the box as drawn and the area; the least rectangle round the shape is another size, which fits a part of another model"""
        rib = ring((0, -400), (40, -400), (110, -350), (110, -340), (70, -340), (0, -390)); wide, high = 110, 60
        self.data([*DATA, dict(row('A-7', M, 5, wide, high, 12, 'Rib'), area_mm2=3100)]); self.new(*SHEET, *rib); x = self.one(); p = next(p for p in x['parts'] if p['name'] == 'Rib')
        self.assertEqual((p['pieces'], p['basis'], x['questions']), (12, 'model', [])); self.assertGreater(p['length'], wide + 2)
        self.data([*DATA, dict(row('A-7', M, 5, wide, high, 12, 'Rib'), area_mm2=5000)]); self.new(*SHEET, *rib); q, = self.one()['questions']; self.assertEqual(q['kind'], 'pieces')          # another area: another part
        self.data([*DATA, row('B-7', OTHER, 5, p['length'], p['width'], 1, 'Support')]); self.new(*SHEET, *rib); q, = self.one()['questions']; self.assertEqual((q['kind'], q['choices'][0]['pieces']), ('pieces', 1))   # a shape is not another model's by its size alone

    def test_the_data_has_another_thickness_than_the_heading(self):
        """its own heading may be missing: asked, whatever the headings agree on"""
        self.data([*DATA, row('A-9', M, 16, 170, 150, 4, 'Lug'), row('A-8', M, 5, 240, 100, 1, material='S.S')]); self.new(*SHEET, *plate(0, -300, 170, 150)); x = self.one(); q, = self.ask(x, 'thickness')
        self.assertEqual([(c['thickness'], len(c['heading'])) for c in q['choices']], [(5, 2), (16, 0)]); y = self.say(x, (q['items'][0], q['choices'][1]['value'])); self.assertEqual((y['questions'], self.part(y, 170)['pieces']), ([], 4))
        self.new(*SHEET, *plate(2000, 0, 240), *plate(2000, -300, 170, 150), text('S.S', 2050, 160)); a, b = sorted(self.ask(self.one(), 'material'), key=lambda q: q['choices'][0]['thickness'])
        self.assertEqual([(q['choices'][0]['thickness'], q['choices'][0]['material'], len(q['items'])) for q in (a, b)], [(5, 'SS', 1), (16, 'MS', 1)])

    def test_a_size_with_another_area_is_asked(self):
        """neither the model's own row nor another model's in its place is taken unseen; one press says that it is the own one"""
        for t, kinds in ((5, ['pieces']), (8, ['thickness', 'pieces'])):
            with self.subTest(t):
                self.data([dict(row('A-1', M, t, 200, 100, 2, 'Wall'), area_mm2=17000), *DATA[1:], row('B-5', OTHER, 5, 200, 100, 6, 'Lid')]); self.new(*SHEET); x = self.one(); i = lambda: dict(key='part:' + self.part(x, 200)['key'], seen=self.part(x, 200)['seen'])
                x = self.say(x, (i(), None)); got = []
                while x['questions']: q, = x['questions']; got.append(q['kind']); x = self.say(x, (q['items'][0], q['choices'][0]['value']))
                self.assertEqual((got, self.part(x, 200)['name'], self.part(x, 200)['pieces'], self.part(x, 200)['thickness']), (kinds, 'Wall', 2, 5))

    def test_other_models_have_another_thickness(self):
        """no row of this model has the size, and every other model cuts it of 10 mm: asked; where one of them agrees with the heading it is not"""
        self.data([*DATA, row('B-5', OTHER, 10, 340, 100, 6, 'Lid')]); self.new(*SHEET, *plate(0, -300, 340)); x = self.one(); q, = x['questions']; self.assertEqual((q['kind'], [c['thickness'] for c in q['choices']]), ('thickness', [5, 10]))
        self.data([*DATA, row('B-5', OTHER, 10, 340, 100, 6, 'Lid'), row('B-6', OTHER, 5, 340, 100, 6, 'Lid')]); self.assertEqual(self.one()['questions'], [])

    def test_a_leaning_rectangle_has_one_size(self):
        c = 100 / 2 ** 0.5; self.data([*DATA, row('A-7', M, 5, 3 * c, 3 * c, 12, 'Square')]); self.new(*SHEET, *ring((0, -400), (2 * c, -400 + 2 * c), (c, -400 + 3 * c), (-c, -400 + c))); self.assertNotIn('Square', [p['name'] for p in self.one()['parts']])

    def test_a_frame_taken_for_a_plate(self):
        """left out, what stands in it are parts"""
        self.new(*SHEET, *box(0, -3000, 2100, 2100), *(replace(plate(0, 0)[4], center=(500 + 300 * n, -2000), radius=60) for n in range(4))); x = self.one(); q, = self.ask(x, 'defect'); self.assertEqual((q['why'], len(x['parts'])), ('oversize', 3))
        self.assertEqual(len(self.say(x, (q['items'][0], dict(out=True)))['parts']), 7); x = self.one(); self.assertEqual(len(self.say(x, (dict(q['items'][0], seen=1), dict(back=True)))['parts']), 4)
        x = self.one(); p, = [p for p in x['parts'] if p['length'] > 2000]; self.assertEqual(p['machine'], 'none')          # no sheet holds it: it would stop every nesting
        self.refused('larger than every sheet', 'answer', dict(model=M, version=1, answers=[dict(key='part:' + p['key'], seen=p['seen'], value=dict(machine='laser'))]), 400)

    def test_only_a_view(self):
        self.new(*box(0, 0, 100, 100), *box(100.5, 0, 100, 100), *box(0, 100.5, 100, 100), text('5mm', 50, 260)); x = self.one(); self.assertEqual((x['parts'], [a['kind'] for a in x['left_out']] if 'left_out' in x else ['faces']), ([], ['faces']))

    def test_a_part_that_was_taken_for_another(self):
        """a person types a thickness that neither its heading nor the row of its size has: it is another part, without that name and count. The name is a person's to give"""
        self.new(); x = self.one(); i = lambda: dict(key='part:' + self.part(x, 200)['key'], seen=self.part(x, 200)['seen']); x = self.say(x, (i(), dict(thickness=16, material='MS'))); q, = x['questions']; self.assertEqual((q['kind'], self.part(x, 200)['name']), ('pieces', ''))
        x = self.say(x, (i(), dict(pieces=4, group='TN', name=' Lug '))); p = self.part(x, 200); self.assertEqual((p['name'], p['pieces'], p['thickness'], x['questions']), ('Lug', 4, 16, []))
        self.data([*DATA, row('A-3', M, 5, 200, 100, 1, 'Eye')]); self.new(); x = self.one(); x = self.say(x, (i(), None)); q, = x['questions']; x = self.say(x, (q['items'][0], q['choices'][1]['value'])); x = self.say(x, (i(), dict(thickness=16, material='SS'))); self.assertEqual((self.part(x, 200)['name'], self.part(x, 200)['open']), ('', 'pieces'))
        for bad in ('a' * 61, 'a\nb', 5): self.refused('name of a part', 'answer', dict(model=M, version=2, answers=[dict(i(), value=dict(name=bad))]), 400)

    def test_headings_differ(self):
        self.new(*plate(0, 0), text('8mm', 50, 1500), *plate(700, 0, 210), text('5mm', 260, 30)); x = self.one(); q, = self.ask(x, 'thickness'); self.assertEqual([c['thickness'] for c in q['choices']], [8, 5]); self.assertEqual(self.part(self.say(x, (q['items'][0], q['choices'][1]['value'])), 200)['name'], 'Wall')

    def test_gap_and_left_out(self):
        self.new(*SHEET, *gapped(0.3, 0, -600)); x = self.one(); q, = self.ask(x, 'gap'); self.assertEqual((q['can_close'], q['size']), (True, 0.3)); y = self.say(x, (q['items'][0], dict(close=True))); self.assertEqual(len(y['parts']), 4)
        self.assertEqual([q['kind'] for q in y['questions']], ['share'][:len(y['questions'])]); self.new(*SHEET, *gapped(0.8, 0, -600)); x = self.one(); q, = self.ask(x, 'gap'); self.refused('Repair it', 'answer', dict(model=M, version=2, answers=[dict(q['items'][0], value=dict(close=True))]))
        self.assertEqual(self.say(x, (q['items'][0], dict(out=True)))['questions'], [])

    def test_the_title_names_another_model(self):
        self.new(*SHEET, text(OTHER + ' - 7U', 0, 900)); x = self.one(); q, = x['questions']; self.assertEqual((q['kind'], q['named'], x['title']['units']), ('title', OTHER, 7)); self.assertEqual(self.say(x, (q['items'][0], dict(ok=True)))['questions'], [])
        self.new(*SHEET, text(OTHER + ' - 9U', 0, 900)); self.assertEqual(self.one()['questions'], []); self.new(*SHEET, text('99999E11M11', 0, 900)); q, = self.one()['questions']; self.assertEqual((q['kind'], q['named']), ('title', '99999E11M11'))

    def test_one_size_at_an_edge_of_rounding(self):
        """400.4 and 400.6 are one size, as they are for today's data: the count is asked about, not given twice; a typed one is taken off it"""
        self.data([*DATA, row('B-9', OTHER, 5, 400.5, 100, 4)]); self.new(*SHEET, *plate(0, -300, 400.4), *plate(0, -450, 400.6)); x = self.one(); q, = x['questions']; self.assertEqual((q['kind'], q['total'], q['each'], len(q['items'])), ('share', 4, 2, 2))
        y = self.say(x, (q['items'][0], dict(pieces=3))); q, = y['questions']; self.assertEqual((q['total'], q['whole'], q['each'], q['outlines']), (1, 4, 1, 1)); self.assertEqual(self.say(y, (q['items'][0], dict(out=True)))['questions'], [])

    def test_lines_on_a_part(self):
        """a slot whose lines do not close is asked about, and such a part is not for the saw"""
        self.data([*DATA, row('A-9', M, 5, 600, 300, 1)]); self.new(*SHEET, *box(0, -500, 600, 300), Line((100, -400), (300, -400)), Line((300, -400), (300, -300))); x = self.one(); q, = x['questions']
        self.assertEqual((q['kind'], q['items'][0]['part'], self.part(x, 600)['machine']), ('mark', self.part(x, 600)['key'], 'laser')); self.refused('Nothing in this', 'answer', dict(model=M, version=1, answers=[dict(key=q['items'][0]['key'], seen=0, value=dict(back=True))]))
        self.assertEqual(self.say(x, (q['items'][0], dict(out=True)))['questions'], [])

    def test_saw_or_laser(self):
        """a solid rectangle goes to the saw whatever its size, with nothing asked; a person gives one back to the laser, and that stays"""
        self.data([*DATA, *[row(f'S-{n}', M, t, n, w, 1) for t, n, w in ((5, 400, 100), (5, 410, 150), (3, 2400, 900))]]); new = [*SHEET, *box(0, -300, 400, 100), *box(0, -500, 410, 150), *box(0, -1700, 2400, 900)]
        self.new(*new); x = self.one(); self.assertEqual(x['questions'], []); on = lambda x: {p['length']: p['machine'] for p in x['parts']}
        self.assertEqual(on(x), {200: 'laser', 210: 'laser', 220: 'laser', 400: 'saw', 410: 'saw', 2400: 'saw'})
        x = self.say(x, (dict(key='part:' + self.part(x, 2400)['key'], seen=0), dict(machine='laser'))); self.assertEqual((on(x)[2400], on(x)[410], x['questions']), ('laser', 'saw', []))
        self.assertEqual(on(self.confirm(x)), on(x)); self.new(*new, text('note', 0, 900)); y = self.one(); self.assertEqual((y['version'], on(y)), (2, on(x)))

    def test_the_saw_of_todays_data(self):
        """what today's data cuts on the saw stays there though it has a hole"""
        self.data([*DATA[1:], row('A-1', M, 5, 200, 100, 2, 'Wall', machine='Saw')]); self.new(); self.assertEqual(self.part(self.one(), 200)['machine'], 'saw')

    def test_left_out_and_back(self):
        self.new(); x = self.one(); i = dict(key='part:' + self.part(x, 200)['key'], seen=0); y = self.say(x, (i, dict(out=True))); self.assertEqual((len(y['parts']), len(y['out']), y['questions']), (2, 1, []))
        self.assertEqual(self.say(y, (dict(i, seen=1), None))['parts'], [p | dict(seen=2) if p['length'] == 200 else p for p in x['parts']])


if __name__ == '__main__':
    unittest.main()
