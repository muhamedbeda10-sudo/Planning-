"""Lines taken off a part of a project (core/project_lines.py)."""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_projects import *  # noqa: E402,F403
from test_projects import Case  # noqa: E402
from core import project_library, project_lines  # noqa: E402

del Store, Proposed  # noqa: F821        # their tests run in their own file


def shape(outline, inside=(), letters=()):
    pts = [q for c in outline for q in ((c[1], c[2]), (c[3], c[4]))]; b = [min(x for x, _ in pts), min(y for _, y in pts), max(x for x, _ in pts), max(y for _, y in pts)]
    from shapely.geometry import Polygon
    area = Polygon(project_library._points(outline)).area - sum(project_lines._area(c) for c in inside)
    return dict(key='k', box=b, length=max(b[2] - b[0], b[3] - b[1]), width=min(b[2] - b[0], b[3] - b[1]), outline=outline, inside=list(inside), letters=list(letters), notes=[], solid=False, holes=len(inside), area=area,
                cut=sum(project_lines._length(c) for c in (outline, *inside, *letters)))


def run(*p): return [['L', *map(float, (*a, *b))] for a, b in zip(p, p[1:] + p[:1])]


class Lines(Case):
    def test_hole_and_letter(self):
        o = run((10, 20), (110, 20), (110, 70), (10, 70)); hole = [['C', 40., 40., 5.]]; big = run((60, 30), (80, 30), (80, 50), (60, 50)); inner = run((65, 35), (75, 35), (75, 45), (65, 45)); p = shape(o, [hole, big], [inner])
        name = {w: [k for k, (x, _) in project_lines.of(p).items() if x == w] for w in ('outline', 'inside', 'letters')}; self.assertEqual((len(name['outline']), len(name['inside']), len(name['letters'])), (4, 2, 1))
        q, opened = project_lines.edit(p, {name['inside'][0]: 'gone'}); self.assertIsNone(opened); self.assertEqual((q['inside'], q['letters'], q['holes'], q['marks'], q['solid']), ([big], [inner], 1, [], False)); self.assertAlmostEqual(q['area'], p['area'] + 78.54, 1)
        q, _ = project_lines.edit(p, {name['inside'][1]: 'mark'}); self.assertEqual((q['inside'], q['letters'], q['marks']), ([hole], [], [big, inner])); self.assertAlmostEqual(q['cut'], 300 + 31.4, 1)          # the inside of a letter goes with it
        q, _ = project_lines.edit(p, dict.fromkeys(name['inside'], 'gone')); self.assertEqual((q['solid'], q['area']), (True, 5000.0)); self.assertEqual(p['holes'], 2)
        moved = json.loads(json.dumps(p)); d = lambda c: [c[0], *(v + 1000 for v in c[1:])] if c[0] == 'L' else [c[0], c[1] + 1000, c[2] + 1000, c[3]]
        for k in ('outline',): moved[k] = [d(c) for c in moved[k]]
        moved['inside'] = [[d(c) for c in x] for x in moved['inside']]; moved['letters'] = [[d(c) for c in x] for x in moved['letters']]; moved['box'] = [v + 1000 for v in moved['box']]
        self.assertEqual(list(project_lines.of(moved)), list(project_lines.of(p)))                                         # the names hold where the part is drawn at another place

    def test_a_line_of_the_outline(self):
        o = run((0, 0), (100, 0), (100, 50), (60, 50), (60, 58), (40, 58), (40, 50), (0, 50)); p = shape(o); ids = [k for k in project_lines.of(p)]; tab = dict.fromkeys(ids[3:6], 'gone')
        q, opened = project_lines.edit(p, tab); self.assertEqual(opened, dict(size=20.0, can=True)); self.assertEqual(q['outline'], p['outline'])
        q, opened = project_lines.edit(p, tab | dict(join=True)); self.assertIsNone(opened); self.assertEqual((q['length'], q['width'], q['area'], q['solid'], len(q['outline'])), (100, 50, 5000, True, 6)); self.assertAlmostEqual(q['cut'], 300, 1)
        q, opened = project_lines.edit(p, {ids[0]: 'gone', ids[4]: 'gone', 'join': True}); self.assertEqual(opened['can'], False)
        q, opened = project_lines.edit(shape(o, [[['C', 50., 54., 2.]]]), tab | dict(join=True)); self.assertEqual(opened['can'], False)             # a hole would lie outside

    def test_from_the_page_to_the_library(self):
        """taken off, asked about where the outline stands open, confirmed, in the plan's library, in the audit, and back again in the next version"""
        self.new(); x = self.one(); p = self.part(x, 200); at = f"model={M}&version=1&part={p['key']}"; y = self.ok('lines?' + at); self.assertEqual((y['off'], len(y['lines'])), ({}, len(p['outline']) + len(p['inside'])))
        line = next(l['id'] for l in y['lines'] if l['where'] == 'outline'); say = lambda lines, seen: self.ok('answer', dict(model=M, version=1, answers=[dict(key='part:' + p['key'], seen=seen, value=dict(lines=lines))]))
        self.refused('no line', 'answer', dict(model=M, version=1, answers=[dict(key='part:' + p['key'], seen=0, value=dict(lines=dict(nothing='gone')))])); self.refused('only be gone', 'answer', dict(model=M, version=1, answers=[dict(key='part:' + p['key'], seen=0, value=dict(lines={line: 'mark'}))]))
        v = say({line: 'gone'}, 0); q = next(q for q in v['questions'] if q['kind'] == 'opened'); self.assertTrue(q['can_close']); self.refused('question', 'confirm', dict(model=M, version=1, sign=v['sign']), 409)
        v = say({line: 'gone', 'join': True}, 1); self.assertFalse([q for q in v['questions'] if q['kind'] == 'opened']); self.assertEqual(len(self.part(v, 200)['erased']), 1); v = say({}, 2); self.assertEqual((self.part(v, 200)['erased'], self.part(v, 200)['outline']), ([], p['outline']))

    def test_kept_in_the_next_version_and_the_audit(self):
        self.new(); x = self.settle(self.one()); p = self.part(x, 200); at = f"model={M}&version=1&part={p['key']}"; hole = next(l['id'] for l in self.ok('lines?' + at)['lines'] if l['where'] == 'inside')
        self.say(x, (dict(key='part:' + p['key'], seen=p['seen']), dict(lines={hole: 'mark'}))); v = self.confirm(self.one()); self.assertEqual([(e['id'], e['how']) for e in self.part(v, 200)['erased']], [(hole, 'mark')])
        kept = self.part(projects._load(projects._at(M, 1, 'confirmed.json')), 200); s = project_library.shape(kept); self.assertEqual((s['circles'], s['holes'], len(s['marks'])), ([], [], 1))
        c = db.connect(); self.addCleanup(c.close); said = [x['after_json'] for x in c.execute("SELECT * FROM audit_log WHERE table_name='projects' AND note='confirm'")]; self.assertIn(hole, said[0])
        self.assertEqual(self.ok('change', dict(model=M, version=1, newest=1))['version'], 2); y = self.one(); self.assertEqual(self.part(y, 200)['erased'], self.part(v, 200)['erased'])
        self.say(y, (dict(key='part:' + p['key'], seen=self.part(y, 200)['seen']), dict(lines={}))); self.assertEqual(self.part(self.one(), 200)['holes'], p['holes']); self.assertEqual(len(self.part(self.one(1), 200)['erased']), 1)

    def test_a_mark_in_the_cutting_file(self):
        """on a layer of its own; the cuts hold nothing of it"""
        import io, ezdxf; from shapely.geometry import Polygon
        sys.path.insert(0, os.path.join(APP, 'engine', 'plan_build', 'plan'))
        import nest_dxf
        ring = [(10, 10), (110, 10), (110, 60), (10, 60)]; x = dict(exact=True, reason='', poly=Polygon(ring), circles=[], nested=(Polygon(ring), []), letters=[], marks=[[(40, 30), (60, 30), (60, 40), (40, 40)]])
        out = nest_dxf.to_dxf(dict(W=200, H=100), [(None, x)]); doc = ezdxf.read(io.StringIO(out.decode() if isinstance(out, bytes) else out))
        self.assertEqual([e.dxf.layer for e in doc.modelspace()], ['SHEET', 'MARK', 'CUT'])

    def test_a_later_drawing_moved_or_flipped(self):
        """found again by where they lie, whatever a rounded name says; nothing is taken off a part that does not stand as it stood"""
        o = run((0, 0), (200, 0), (200, 100), (120.5, 100), (120.5, 108), (80, 108), (80, 100), (0, 100)); holes = [[['C', 30.5, 50.5, 5.]], [['C', 60., 50., 8.]], [['C', 170., 50., 5.]]]
        def put(f, back=False):
            c = lambda q: ['L', *(round(v, 6) for v in (*f(*q[1:3]), *f(*q[3:5])))] if q[0] == 'L' else ['C', *(round(v, 6) for v in f(*q[1:3])), q[3]]; p = shape([c(q) for q in o], [[c(q) for q in h] for h in holes]); p['box'] = [round(v, 3) for v in p['box']]; return p
        p = put(lambda x, y: (x, y)); ids = list(project_lines.of(p)); off = dict.fromkeys((*ids[3:6], ids[8]), 'gone') | dict(join=True)
        for dx, dy in ((1234.56743, 55.12347), (0.4996, 0.5004), (-7.00049, 3.3333)):
            q = put(lambda x, y: (x + dx, y + dy)); now = project_lines.carry(p, q, off); r, opened = project_lines.edit(q, now); self.assertIsNone(opened); self.assertEqual((len(r['outline']), r['holes'], r['width'], r['inside'][0][0][3]), (6, 2, 100, 8.0))
        self.assertIsNone(project_lines.carry(p, put(lambda x, y: (200 - x, y)), off)); self.assertIsNone(project_lines.carry(p, put(lambda x, y: (-y, x)), off))

    def test_a_cut_down_rectangle_is_no_saw_part(self):
        o = run((0, 0), (200, 0), (200, 100), (0, 100)); p = dict(shape(o), solid=True); ids = list(project_lines.of(p)); q, opened = project_lines.edit(p, {ids[0]: 'gone', ids[1]: 'gone', 'join': True})
        self.assertIsNone(opened); self.assertEqual((q['area'], q['solid']), (10000, False)); self.assertFalse(project_lines.edit(p, {ids[0]: 'gone'})[0]['solid'])
        q, _ = project_lines.edit(p, {ids[0]: 'gone', 'join': True}); self.assertTrue(q['solid'])

    def test_the_same_drawing_moved(self):
        """over the server: the lines go along where the part stands as it stood, and the version says so where it does not"""
        self.new(); x = self.settle(self.one()); p = self.part(x, 200); hole = next(l['id'] for l in self.ok(f"lines?model={M}&version=1&part={p['key']}")['lines'] if l['where'] == 'inside'); self.say(x, (dict(key='part:' + p['key'], seen=p['seen']), dict(lines={hole: 'gone'})))
        there = lambda d: [*plate(d, d), *plate(d, d - 150, 210), text('5mm', 50, 160), *plate(1000 + d, d, 220), text('3mm', 1050, 160)]
        self.new(*there(0.4996)); y = self.one(); self.assertEqual((y['version'], len(self.part(y, 200)['erased']), 'lines taken off' in str(y)), (2, 1, False))
        with mock.patch.object(project_lines, 'carry', return_value=None): self.new(*there(0.7))                                       # as a flipped part answers
        y = self.one(); self.assertEqual((y['version'], self.part(y, 200)['erased'], 'lines taken off' in str(y)), (3, [], True))

    def test_a_notch_or_a_cut_corner_stays_on_the_laser(self):
        """with its hole gone it is still no rectangle; a corner rounded by less than 1 mm is one"""
        hole = [['C', 40., 20., 5.]]
        for o, solid in ((run((0, 0), (200, 0), (200, 100), (130, 100), (130, 85), (70, 85), (70, 100), (0, 100)), False), (run((0, 0), (200, 0), (200, 50), (170, 100), (0, 100)), False), (run((0, 0), (200, 0), (200, 99.5), (199.5, 100), (0, 100)), True)):
            p = shape(o, [hole]); q, _ = project_lines.edit(p, {next(k for k, (w, _) in project_lines.of(p).items() if w == 'inside'): 'gone'}); self.assertEqual((q['holes'], q['solid']), (0, solid))
