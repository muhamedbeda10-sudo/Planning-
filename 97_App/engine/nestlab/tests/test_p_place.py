"""P1 to P8. The tests of the true-shape engine need the program: they are skipped unless NESTBOLT gives its path."""
import math
import os
import random
import stat
import sys
import tempfile
import unittest
from dataclasses import replace
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(os.path.dirname(HERE)))
sys.path.insert(0, HERE)

import numpy as np                                                     # noqa: E402
import shapely                                                         # noqa: E402
from shapely import affinity                                           # noqa: E402
from nestlab.geometry import Arc, Circle, Ellipse, Line, Polyline, Spline, read_drawing          # noqa: E402
from nestlab.geometry.curves import at                                 # noqa: E402
from nestlab.place import (EngineError, ExportError, InHoles, Job, Need, Nestbolt, Objective, Rectangles, better, metrics, rank, run, run_first,     # noqa: E402
                           settle, with_room, write_sheet)
from nestlab.place import export                                       # noqa: E402
from nestlab.place.job import Proposal                                 # noqa: E402
from nestlab.place.nestbolt import _tight, opened                              # noqa: E402
from nestlab.place.sizes import least_width                              # noqa: E402
from nestlab.place.paths import moved                                  # noqa: E402
from nestlab.rules import HoleRule, LineRule, Margins, Placement, Profile, Shape, Sheet, Turning, validate        # noqa: E402
from test_g2_topology import path                                      # noqa: E402
from test_r_rules import frame, part, poly, rect                       # noqa: E402

LOOSE = Profile('loose', lines=LineRule(sheet_edge=True))
PLAIN = Profile('plain')
L = poly((0, 0), (100, 0), (100, 20), (30, 20), (30, 60), (0, 60), name='L')


def job(*needs, sheet=(1000, 500), zones=(), profile=LOOSE, **more): return Job(Sheet(*sheet, zones=zones), [Need(*n) for n in needs], profile, **more)


class Fixed:
    """An engine that gives what it was told."""
    version = '0'

    def __init__(self, *sheets, name='fixed'): self.sheets, self.name = sheets, name
    def place(self, job, seed, budget):
        if self.sheets == (): raise EngineError('out of order')
        return Proposal(tuple(tuple((n, Placement(*a)) for n, *a in s) for s in self.sheets), True)


def placed(j, *sheets): return run(j, Fixed(*sheets))


class Runs(unittest.TestCase):                                         # P1
    def test_every_piece_is_counted_and_judged(self):
        a = rect(100, 50, 'a')
        r = placed(job((a, 2)), [('a', 0, 0), ('a', 100, 0)])
        self.assertTrue(r.ok); self.assertEqual((r.record()['sheets'], r.record()['pieces'], r.record()['missing']), (1, 2, {}))
        r = placed(job((a, 3)), [('a', 0, 0), ('a', 99, 0)])
        self.assertFalse(r.ok); self.assertEqual((r.missing, r.record()['violations']['overlap']), ({'a': 1}, 1))
        self.assertEqual(placed(job((a, 1)), [('a', 0, 0), ('a', 100, 0)]).missing, {'a': -1})
        with self.assertRaises(EngineError): placed(job((a, 2), sheets=1), [('a', 0, 0)], [('a', 0, 0)])

    def test_another_engine_only_in_the_open(self):
        j = job((rect(100, 50, 'a'), 1))
        broken, wrong, right = Fixed(name='broken'), Fixed([('a', -5, 0)], name='wrong'), Fixed([('a', 0, 0)], name='right')
        with self.assertRaises(EngineError): run(j, broken)
        self.assertIsNone(run_first(j, [right, broken]).degraded)
        r = run_first(j, [broken, wrong, right])
        self.assertEqual(r.engine, 'right'); self.assertIn('broken: out of order', r.degraded); self.assertIn('wrong: violations', r.degraded)
        with self.assertRaises(EngineError): run_first(j, [broken, wrong])

    def test_hash(self):
        a, b = rect(100, 50, 'a'), rect(70, 50, 'b')
        h = job((a, 1), (b, 2)).hash
        self.assertEqual(h, job((b, 2), (a, 1)).hash)
        for other in (job((a, 1), (b, 3)), job((a, 1), (rect(70.001, 50, 'b'), 2)), job((a, 1), (b, 2), sheet=(1000, 501)), job((a, 1), (b, 2), profile=replace(LOOSE, gap=1)),
                      job((a, 1), (b, 2), sheets=3), job((a, 1), (replace(b, turning=Turning(angles=(0,))), 2))): self.assertNotEqual(h, other.hash)

    def test_wrong_jobs(self):
        a = rect(100, 50, 'a')
        for bad in (lambda: job((a, 0)), lambda: job((a, 1.5)), lambda: job((a, 1), (a, 1)), lambda: job((a, 1), sheets=0),
                    lambda: Job(Sheet(10, 10, stock='x'), [Need(rect(1, 1, 'q', stock='y'), 1)], LOOSE)):
            with self.assertRaises(ValueError): bad()


class Boxes(unittest.TestCase):                                        # P2
    def lay(self, j, sheets=None):
        r = run(j, Rectangles())
        self.assertTrue(r.ok, r.record())
        if sheets is not None: self.assertEqual(len(r.reports), sheets)
        return r

    def test_a_given_number_of_sheets_takes_what_fits(self):
        """A piece with no place on the sheet is missing; it does not keep the others away."""
        r = run(job((rect(1200, 50, 'w'), 1), (rect(100, 50, 'a'), 3), sheets=1), Rectangles())
        self.assertEqual((r.valid, r.missing, len(r.reports)), (True, {'w': 1}, 1))
        self.assertEqual(run(job((rect(1200, 50, 'w'), 2), sheets=2), Rectangles()).missing, {'w': 2})

    def test_a_full_sheet(self):
        self.lay(job((rect(100, 50, 'a'), 100)), 1); self.lay(job((rect(100, 50, 'a'), 101)), 2)
        m = replace(PLAIN, margins=Margins(10, 20, 30, 40), gap=5)
        self.lay(job((rect(100, 50, 'a'), 9 * 8), sheet=(10 + 20 + 9 * 105 - 5, 30 + 40 + 8 * 55 - 5), profile=m), 1)

    def test_turning(self):
        self.lay(job((rect(400, 90, 'a'), 1), sheet=(100, 500)), 1)
        fixed = replace(rect(400, 90, 'a'), turning=Turning(angles=(0,)))
        with self.assertRaises(EngineError): run(job((fixed, 1), sheet=(100, 500)), Rectangles())

    def test_zone_and_number_of_sheets(self):
        self.lay(job((rect(100, 50, 'a'), 90), zones=(shapely.box(0, 0, 100, 500),)), 1)
        r = run(job((rect(100, 50, 'a'), 150), sheets=1), Rectangles())
        self.assertEqual((r.valid, r.missing), (True, {'a': 50}))

    def test_lines_that_may_not_be_shared(self):
        no = Profile('no', lines=LineRule(allowed=False))
        self.assertEqual(metrics(self.lay(job((rect(100, 50, 'a'), 40), profile=no))).shared_length, 0)
        self.assertGreater(metrics(self.lay(job((rect(100, 50, 'a'), 40), profile=PLAIN))).shared_length, 0)

    def test_beside_a_zone(self):
        self.lay(job((rect(100, 50, 'a'), 1), sheet=(140, 60), zones=(shapely.box(105, 0, 140, 60),), profile=replace(LOOSE, gap=5)), 1)
        self.lay(job((rect(100, 50, 'a'), 1), sheet=(140, 60), zones=(shapely.box(0, 0, 35, 60),), profile=replace(LOOSE, gap=5)), 1)

    def test_rules_about_lines(self):
        for rule in (LineRule(sheet_edge=True, min_length=60), LineRule(max_parts=2)):
            r = self.lay(job((rect(100, 50, 'a'), 8), (rect(70, 33, 'b'), 6), profile=Profile('x', lines=rule)))
            self.assertEqual(r.steps, ('laid again without touching',))

    def test_no_way_to_keep_the_rule(self):
        r = run(job((rect(1000, 100, 'w'), 1), (rect(100, 50, 'a'), 8), (rect(70, 33, 'b'), 6), profile=Profile('x', lines=LineRule(sheet_edge=True, min_length=60))), Rectangles())
        self.assertFalse(r.valid); self.assertFalse(r.missing); self.assertIn('not possible', r.steps[-1])

    def test_one_rule_after_the_other(self):
        asked = []
        class Two(Fixed):
            def place(self, job, seed=1, budget=1.0):
                asked.append((job.apart, job.flat))
                a = 0.01 if job.apart else 0
                if not job.flat: return Proposal(((('frame', Placement(200, 100)), ('small', Placement(260, 160)), ('a', Placement(285, 185))),), True)
                return Proposal(((('frame', Placement(200, 100)), ('small', Placement(500 + a, 100)), ('a', Placement(20, 20))),), True)
        big, small = frame(300, 300, 50, 50, 200, 200), replace(frame(150, 150, 20, 20, 110, 110), name='small')
        r = run(job((big, 1), (small, 1), (rect(60, 60, 'a'), 1), profile=Profile('x', lines=LineRule(min_length=160))), Two([]))
        self.assertTrue(r.ok, r.record()); self.assertEqual(asked, [(False, False), (False, True), (True, True)]); self.assertTrue(r.apart)

    def test_settled_without_touching(self):
        r = run(job((rect(100, 50, 'a'), 8), (rect(70, 33, 'b'), 6), profile=Profile('x', lines=LineRule(max_parts=2))), Rectangles())
        apart = replace(r, reports=tuple(validate(replace(x.layout, pieces=tuple(replace(p, at=replace(p.at, x=p.at.x + 100)) for p in x.layout.pieces)), x.profile) for x in r.reports))
        self.assertTrue(apart.valid and apart.apart)
        s = settle(apart)
        self.assertTrue(s.ok); self.assertLess(min(p.at.x for p in s.layouts[0].pieces), 1)

    def test_smaller_margin_where_needed(self):
        three = replace(PLAIN, margins=Margins(3, 3, 3, 3))
        j = job((rect(996, 100, 'w'), 1), (rect(50, 50, 'a'), 3), profile=three)
        with self.assertRaises(EngineError): run(j, Rectangles())
        r = self.lay(with_room(j, 0.5))
        self.assertEqual(r.job.profile.margins, Margins(2, 2, 2, 2)); self.assertNotEqual(r.job.profile.hash, three.hash)
        fits = job((rect(994, 100, 'w'), 1), profile=three)
        self.assertIs(with_room(fits, 0.5), fits)
        self.assertEqual(with_room(job((rect(999, 100, 'w'), 1), profile=three), 0.5).profile.margins.left, 0.5)
        with self.assertRaisesRegex(EngineError, 'w does not fit'): with_room(job((rect(999.1, 100, 'w'), 1), profile=three), 0.5)
        uneven = replace(PLAIN, margins=Margins(10, 3, 0, 0))
        m = with_room(job((rect(992, 100, 'w'), 1), profile=uneven), 0.5).profile.margins
        self.assertEqual((m.left, m.right, m.bottom), (5, 3, 0))
        self.assertIs(with_room(k := job((replace(rect(996, 100, 'w'), turning=Turning(angles=(90,))), 1), sheet=(500, 1002), profile=three), 0.5), k)
        free = job((replace(rect(996, 10, 'w'), turning=Turning(step=0)), 1), profile=three)
        self.assertIs(with_room(free, 0.5), free)
        long = Shape.of_polygon('h', affinity.rotate(shapely.Polygon([(0, 450), (300, 0), (1700, 0), (1994, 450), (1700, 900), (300, 900)]), 17.23), turning=Turning(step=0))
        for sheet in ((2000.5, 906.5), (906.5, 2000.5)): self.assertIs(with_room(k := job((long, 1), sheet=sheet, profile=three), 0.5), k)

    def test_random_jobs(self):
        rnd = random.Random(3)
        for _ in range(15):
            needs = [(rect(rnd.uniform(20, 300), rnd.uniform(20, 300), f'r{k}'), rnd.randint(1, 8)) for k in range(6)] + [(L, 5)]
            self.lay(job(*needs, zones=(shapely.box(300, 100, 380, 200),), profile=replace(PLAIN, gap=rnd.choice((0, 3)), margins=Margins(3, 4, 5, 6))))


@unittest.skipUnless(os.path.isfile(os.environ.get('NESTBOLT', '')), 'NESTBOLT is not set: no engine to run')
class TrueShapes(unittest.TestCase):                                   # P3, P4
    def lay(self, j, engine=None, budget=3.0):
        r = run(j, engine or Nestbolt(), budget=budget)
        self.assertTrue(r.ok, (r.record(), [v for x in r.reports for v in x.violations][:5]))
        return r

    def test_zone_with_a_hole(self):
        """The program takes a hole of a zone for a part of the zone: it is given pieces without one."""
        ring = shapely.box(0, 0, 200, 200) - shapely.box(20, 20, 90, 90) - shapely.box(110, 60, 180, 130)
        r = self.lay(job((rect(60, 60, 'a'), 2), sheet=(200, 200), zones=(ring,)))
        self.assertEqual(len(r.reports[0].layout.pieces), 2)

    def test_turned_mirrored_and_free(self):
        shapes = [replace(L, turning=Turning(step=0, mirror=True)), replace(L, name='M', turning=Turning(angles=(30, 210), mirror=True)), part(Circle((40, 7), 25), name='disc')]
        r = self.lay(job(*((s, 9) for s in shapes), sheet=(420, 400), zones=(shapely.box(0, 0, 40, 40),), profile=replace(PLAIN, gap=2, margins=Margins(3, 5, 7, 9))))
        self.assertTrue(any(p.at.angle % 90 for x in r.layouts for p in x.pieces))
        r = self.lay(job((replace(L, turning=Turning(angles=(0, 90), mirror=True)), 12), sheet=(330, 250)))
        self.assertTrue(any(p.at.mirrored for x in r.layouts for p in x.pieces))

    def test_lines_that_may_not_be_shared(self):
        r = self.lay(job((frame(300, 300, 50, 50, 200, 200), 1), (rect(100, 50, 'a'), 12), profile=Profile('no', lines=LineRule(allowed=False))))
        self.assertEqual((metrics(r).shared_length, metrics(settle(r)).shared_length), (0, 0)); self.assertTrue(settle(r).ok)

    def test_better_than_boxes(self):
        half = poly((0, 0), (200, 0), (0, 200), name='half')
        j = job((half, 20), sheet=(1010, 410))
        self.assertLess(len(self.lay(j).reports), len(run(j, Rectangles()).reports))

    def test_the_same_again(self):
        j = job((L, 25), (rect(80, 30, 'a'), 20), sheet=(500, 400))
        a, b = self.lay(j), self.lay(j)
        self.assertEqual([[p.at for p in x.pieces] for x in a.layouts], [[p.at for p in x.pieces] for x in b.layouts])
        self.assertTrue(a.repeatable)

    def test_a_part_as_wide_as_the_sheet(self):
        m = replace(PLAIN, margins=Margins.all(0.5))
        for p in (LOOSE, m):
            w = 500 - p.margins.top - p.margins.bottom
            self.assertEqual(len(self.lay(job((rect(300, w, 'a'), 3), profile=p)).reports), 1)

    def test_holes(self):
        host, child = frame(300, 300, 50, 50, 200, 200), rect(90, 90, 'c')
        j = lambda **h: job((host, 1), (child, 4), sheet=(310, 310), profile=replace(LOOSE, gap=2, holes=HoleRule(**h)))
        for engine in (Nestbolt(), InHoles(Nestbolt())):
            with self.subTest(engine=engine.name):
                self.assertEqual(metrics(self.lay(j(), engine)).in_holes, 4)
                self.assertGreaterEqual(metrics(self.lay(j(clearance=8), engine)).in_holes, 3 if engine.name == 'nestbolt' else 4)       # 2 mm to spare: the engine alone misses one
                self.assertLess(metrics(self.lay(j(clearance=12), engine)).in_holes, 4)
                for closed in (dict(allowed=False), dict(min_size=201)): self.assertEqual(metrics(self.lay(j(**closed), engine)).in_holes, 0)

    def test_holes_first(self):
        engine = InHoles(Nestbolt())
        host = replace(frame(300, 300, 50, 50, 200, 200), turning=Turning(step=90, mirror=True))
        shaped = replace(L, turning=Turning(step=90, mirror=True))
        r = self.lay(job((host, 3), (shaped, 30), (rect(400, 400, 'big'), 1), sheet=(1000, 500), profile=replace(LOOSE, gap=1)), engine)
        self.assertGreater(metrics(r).in_holes, 14)
        # a part that may lie one way only cannot go into a host that may be turned
        only = replace(L, turning=Turning(angles=(0,)))
        self.assertEqual(metrics(self.lay(job((host, 1), (only, 3)), engine)).in_holes, 0)
        self.assertGreater(metrics(self.lay(job((replace(host, turning=Turning(angles=(0,))), 1), (only, 3)), engine)).in_holes, 0)

    def test_as_wide_as_the_sheet(self):
        for w, h, sheet in ((300, 300, (300, 1200)), (1500, 700, (1500, 3000)), (1980, 1480, (6000, 1500)), (3000, 1500, (3000, 1500))):
            margin = Margins(10, 10, 10, 10) if h == 1480 else Margins()
            for more in ({}, {'turning': Turning(angles=(0,))}, {'turning': Turning(step=0, mirror=True)}):
                small = replace(rect(90, 70, 'c'), turning=Turning(angles=(0, 90)))
                r = self.lay(job((replace(rect(w, h, 'wide'), **more), 2), (small, 5), sheet=sheet, profile=replace(PLAIN if h == 1480 else LOOSE, gap=2, margins=margin)), budget=1)
                self.assertEqual(len(r.layouts), 3 if h == 1500 else 1, (w, h, more))
        with self.assertRaises(EngineError): run(job((rect(300.1, 300.1, 'a'), 1), sheet=(300, 1200)), Nestbolt())

    def test_free_turning_with_room(self):
        usable = 0, 0, 1500, 1500
        three = shapely.Polygon([(0, 0), (1500, 0), (750, 1182)])
        self.assertIsNone(_tight(three, Turning(step=0), usable, 0.2))
        self.assertIsNotNone(_tight(three, Turning(angles=(0, 180)), usable, 0.2))
        self.assertIsNotNone(_tight(shapely.box(0, 0, 1500, 1500), Turning(step=0), usable, 0.2))

    def test_least_width(self):
        self.assertAlmostEqual(least_width(shapely.box(0, 0, 90, 40)), 40, 9)
        self.assertLess(least_width(shapely.Polygon([(7.6, 54.4), (97, 7.2), (85.5, 194.7)])), 100)

    def test_second_try_that_fails(self):
        host = frame(300, 300, 50, 50, 200, 200)
        j = job((host, 3), (rect(90, 90, 'c'), 12), sheet=(610, 420), sheets=1)
        e, asked = InHoles(Nestbolt()), []
        plain = e.engine.place_shapes
        def once(*a):
            asked.append(a[-1])
            if len(asked) > 1: raise EngineError('the clock')
            return plain(*a)
        with mock.patch.object(e.engine, 'place_shapes', once): r = run(j, e, budget=4)
        self.assertTrue(r.valid); self.assertEqual(r.missing.get('frame'), 1); self.assertLessEqual(asked[1], asked[0] / 2 + 1e-9)

    def test_depth(self):
        big, small = frame(300, 300, 50, 50, 200, 200), replace(frame(150, 150, 20, 20, 110, 110), name='small')
        j = job((big, 1), (small, 1), (rect(100, 100, 'a'), 1), sheet=(300, 420))
        r = self.lay(j)
        self.assertLess(metrics(r).in_holes, 3)
        self.assertTrue(self.lay(replace(j, profile=replace(LOOSE, holes=HoleRule(max_depth=2)))).ok)

    def test_hosts_without_a_sheet(self):
        host = frame(300, 300, 50, 50, 200, 200)
        j = job((host, 3), (rect(90, 90, 'c'), 12), sheet=(610, 420), sheets=1)
        r = run(j, InHoles(Nestbolt()), budget=4)
        self.assertTrue(r.valid); self.assertEqual(r.missing.get('frame'), 1); self.assertNotIn('c', r.missing)

    def test_number_of_sheets(self):
        r = run(job((rect(100, 50, 'a'), 150), sheets=1), Nestbolt(), budget=3)
        self.assertTrue(r.valid); self.assertEqual(len(r.reports), 1); self.assertGreaterEqual(r.missing['a'], 50)

    def test_what_does_not_fit(self):
        with self.assertRaises(EngineError): run(job((rect(2000, 50, 'a'), 1)), Nestbolt(), budget=2)


class Adapter(unittest.TestCase):
    def test_no_program(self):
        j = job((L, 1))
        for engine in (Nestbolt('/nowhere/nestbolt'), InHoles(Nestbolt('/nowhere/nestbolt'))):
            with self.assertRaises(EngineError): run(j, engine)
            r = run_first(j, [engine, Rectangles()])
            self.assertEqual(r.engine, 'rectangles'); self.assertIn('not there', r.degraded)

    @unittest.skipIf(os.name == 'nt', 'needs a shell script')
    def test_a_run_stopped_by_the_clock_is_no_result(self):
        with tempfile.TemporaryDirectory() as d:
            program = os.path.join(d, 'nestbolt')
            with open(program, 'w') as f:
                f.write('#!/bin/sh\n[ "$1" = --version ] && { echo nestbolt 9.9; exit 0; }\nmkdir out\necho \'{"repeatable": false}\' > out/report.json\n'
                        'echo \'{"sheets": [], "placements": []}\' > out/layout.json\n')
            os.chmod(program, os.stat(program).st_mode | stat.S_IXUSR)
            engine = Nestbolt(program)
            self.assertEqual(engine.version, '9.9')
            with self.assertRaisesRegex(EngineError, 'clock'): run(job((L, 1)), engine)
            with open(program, 'w') as f: f.write('#!/bin/sh\necho no >&2\nexit 3\n')
            with self.assertRaisesRegex(EngineError, 'no'): engine.place(job((L, 1)), 1, 1)

    def test_holes_the_engine_may_use(self):
        two = poly((0, 0), (300, 0), (300, 200), (0, 200), holes=[[(20, 20), (120, 20), (120, 120), (20, 120)], [(200, 20), (230, 20), (230, 50), (200, 50)]], name='two')
        j = lambda **h: job((two, 1), profile=replace(LOOSE, holes=HoleRule(**h)))
        self.assertEqual(len(opened(j(), two).interiors), 2)
        self.assertEqual(len(opened(j(min_size=50), two).interiors), 1)
        self.assertEqual(len(opened(j(allowed=False), two).interiors), 0)
        self.assertEqual(len(opened(j(), replace(two, closed_holes=frozenset({0}))).interiors), 1)
        self.assertAlmostEqual(shapely.Polygon(opened(j(min_size=50, clearance=4), two).interiors[0]).area, 92 * 92, 3)


class Settled(unittest.TestCase):                                      # P5
    A = rect(100, 50, 'a')

    def test_pushed_into_a_corner(self):
        j = job((self.A, 3), profile=replace(PLAIN, margins=Margins(1, 2, 3, 4)))
        r = placed(j, [('a', 20, 30), ('a', 130, 90), ('a', 25, 100)])
        for towards, spots in ((('bottom', 'left'), {(1, 3), (1, 53), (101, 53)}), (('top', 'right'), {(898, 446), (898, 396), (798, 446)})):
            s = settle(r, towards)
            self.assertTrue(s.ok); self.assertEqual(len(s.steps), 1)
            got = {(round(p.at.x, 6), round(p.at.y, 6)) for p in s.layouts[0].pieces}
            if towards[0] == 'bottom': self.assertEqual(got, {(1, 3), (101, 3), (1, 53)})
            else: self.assertEqual(len(got & {(898, 446)}), 1)
            self.assertGreater(metrics(s).shared_length, metrics(r).shared_length)

    def test_gap_zone_and_curve(self):
        disc = part(Circle((0, 0), 40), name='disc')
        j = job((self.A, 1), (disc, 2), zones=(shapely.box(0, 0, 60, 30),), profile=replace(LOOSE, gap=3))
        s = settle(placed(j, [('a', 200, 200), ('disc', 230, 350), ('disc', 600, 100)]))
        self.assertTrue(s.ok, s.reports[0].violations)
        a, *_ = s.layouts[0].pieces
        self.assertLess(a.at.x + a.at.y, 100)

    def test_round_parts_that_touch_already(self):
        for radius in (25, 30, 77):
            disc = part(Circle((0, 0), radius), name='disc')
            j = job((rect(400, 50, 'bar'), 1), (disc, 1), (rect(60, 30, 'b'), 1))
            s = settle(placed(j, [('bar', 0, 0), ('disc', radius, 50 + radius), ('b', 700, 300)]))
            self.assertLess(s.layouts[0].pieces[2].at.x, 500, radius)

    def test_a_piece_takes_along_what_lies_in_it(self):
        host = frame(300, 300, 50, 50, 200, 200)
        j = job((host, 1), (self.A, 2), profile=replace(LOOSE, holes=HoleRule(clearance=4)))
        s = settle(placed(j, [('a', 480, 160), ('frame', 400, 100), ('a', 460, 220)]))
        self.assertTrue(s.ok)
        self.assertEqual({(round(p.at.x, 3), round(p.at.y, 3)) for p in s.layouts[0].pieces}, {(0, 0), (54, 54), (54, 104)})

    def test_random_layouts_stay_right(self):
        rnd = random.Random(11)
        shapes = [L, rect(60, 30, 'a'), part(Circle((0, 0), 25), name='disc'), frame(150, 150, 20, 20, 110, 110)]
        for gap in (0, 4):
            for _ in range(8):
                j = job(*((s, 3) for s in shapes), profile=replace(LOOSE, gap=gap, turning=Turning(step=0)))
                rows = []
                for s in shapes * 3:
                    for _ in range(200):
                        new = (s.name, rnd.uniform(50, 950), rnd.uniform(50, 450), rnd.uniform(0, 360))
                        if placed(j, [*rows, new]).valid: rows.append(new); break
                r = placed(j, rows)
                for towards in (('bottom', 'left'), ('right',), ('top', 'left')):
                    s = settle(r, towards)
                    self.assertTrue(s.valid)
                    if rows: self.assertNotEqual([p.at for p in s.layouts[0].pieces], [p.at for p in r.layouts[0].pieces])

    def test_sides(self):
        r = placed(job((self.A, 1)), [('a', 5, 5)])
        for bad in ((), ('up',), ('top', 'bottom'), ('left', 'left')):
            with self.assertRaises(ValueError): settle(r, bad)


class Numbers(unittest.TestCase):                                      # P6
    A = rect(100, 50, 'a')

    def test_lines_and_starts(self):
        for spots, cut, starts in (([(10, 10), (300, 10)], 600, 2), ([(10, 10), (110, 10)], 550, 1), ([(10, 10), (110, 60)], 600, 2),
                                   ([(10, 10), (110, 10), (10, 60), (110, 60)], 900, 2), ([(10, 10), (110, 30)], 570, 1)):
            with self.subTest(spots=spots):
                m = metrics(placed(job((self.A, len(spots))), [('a', *s) for s in spots]))
                self.assertAlmostEqual(m.cut_length, cut, 4); self.assertEqual(m.pierces, starts); self.assertAlmostEqual(m.drawn_length, 300 * len(spots), 6)

    def test_areas_and_holes(self):
        ring = part(Circle((0, 0), 100), Circle((0, 0), 60), name='ring')
        m = metrics(placed(job((ring, 1), (self.A, 1)), [('ring', 200, 200), ('a', 150, 175)]))
        self.assertAlmostEqual(m.part_area, math.pi * (100 ** 2 - 60 ** 2) + 5000, 6)
        self.assertAlmostEqual(m.utilisation, m.part_area / 500000); self.assertEqual((m.in_holes, m.pierces), (1, 3))
        self.assertAlmostEqual(m.cut_length, math.tau * 160 + 300, 6)
        self.assertAlmostEqual(m.offcut, 700 * 500, delta=1)
        self.assertAlmostEqual(m.material, 500000 - 350000, delta=1)

    def test_edge_of_the_sheet(self):
        j = job((self.A, 1), profile=replace(LOOSE, lines=LineRule(sheet_edge=True)))
        m = metrics(placed(j, [('a', 0, 0)]))
        self.assertAlmostEqual(m.cut_length, 150); self.assertEqual(m.pierces, 1)

    def test_a_hole_drawn_as_one_arc(self):
        for angle in (0, 30.1, 33.3, 217.7):
            for mirrored in (False, True):
                a = moved(Arc((50, 25), 10, 0, 360), Placement(3, 4, angle, mirrored))
                self.assertAlmostEqual(a.sweep, 360, 9)

    def test_curves_where_they_are_laid(self):
        curves = (Line((1, 2), (30, 5)), Circle((5, 6), 7), Arc((5, 6), 7, 30, 250), Arc((5, 6), 7, 300, 20), Ellipse((3, 4), (10, 2), 0.4, 0.3, 4.0),
                  Spline(3, ((0, 0), (10, 20), (30, -5), (40, 10)), (0, 0, 0, 0, 1, 1, 1, 1)))
        for c in curves:
            for mirrored in (False, True):
                p = Placement(11, -7, 130, mirrored)
                want = shapely.linestrings(p.motion(np.array([at(c, k / 400) for k in range(401)])))
                got = shapely.linestrings(np.array([at(moved(c, p), k / 400) for k in range(401)]))
                self.assertLess(shapely.hausdorff_distance(want, got), 1e-2, (c, mirrored))


class Ranking(unittest.TestCase):                                      # P7
    A = rect(100, 50, 'a')

    def setUp(self):
        j = job((self.A, 2))
        self.near, self.far = placed(j, [('a', 10, 10), ('a', 110, 10)]), placed(j, [('a', 10, 10), ('a', 700, 300)])
        self.two, self.bad = placed(j, [('a', 10, 10)], [('a', 10, 10)]), placed(j, [('a', 10, 10), ('a', 20, 10)])

    def test_order(self):
        self.assertIs(better([self.bad, self.two, self.far, self.near]), self.near)
        rows = rank([self.bad, self.two, self.far, self.near], Objective(('sheets', 'cut_length')))
        self.assertEqual([r for r, *_ in rows], [self.near, self.far, self.two, self.bad]); self.assertEqual(rows[-1][2], 'violations')
        self.assertIs(better([self.far, self.near], Objective(('offcut',))), self.near)

    def test_what_may_be_given_up(self):
        # by the longest cut alone two sheets would do; one sheet more is allowed or not
        o = Objective(('utilisation', 'cut_length'), allow={'sheets': 0})
        self.assertIn('sheets', next(w for r, _, w in rank([self.two, self.near], o) if r is self.two))
        self.assertTrue(all(w is None for *_, w in rank([self.two, self.near], Objective(('cut_length',), allow={'sheets': 1}))))

    def test_limits_one_after_the_other(self):
        o = Objective(('sheets',), allow={'sheets': 0, 'material': 10})
        rows = rank([self.two, self.near], o)
        self.assertIs(rows[0][0], self.near); self.assertIsNone(rows[0][2]); self.assertIsNotNone(rows[1][2])
        self.assertIs(better([self.two, self.near], Objective(('sheets',), allow={'cut_length': 0, 'sheets': 0})), self.near)

    def test_nothing_to_take(self):
        for runs in ([], [self.bad]):
            with self.assertRaises(ValueError): better(runs, Objective(allow={'sheets': 1}))
        for bad in (dict(order=()), dict(order=('price',)), dict(allow={'sheets': -1})):
            with self.assertRaises(ValueError): Objective(**bad)


class Files(unittest.TestCase):                                        # P8
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory(); self.addCleanup(self.dir.cleanup)
        self.path = os.path.join(self.dir.name, 'sheet.dxf')
        way = Turning(step=90, mirror=True)
        d = part(Polyline(((0, 0, 0), (100, 0, 0), (100, 50, 0), (60, 50, -1), (40, 50, 0), (0, 50, 0)), True), Circle((20, 20), 6), name='d', turning=way)
        egg = part(Ellipse((0, 0), (30, 0), 0.5), name='egg', turning=way)
        wave = part(*path((0, 0), (0, 40), (60, 40), (60, 0), close=False), Spline(3, ((60, 0), (40, 25), (20, -25), (0, 0)), (0, 0, 0, 0, 1, 1, 1, 1)), name='wave', turning=way)
        self.run = placed(job((d, 3), (egg, 2), (wave, 2), profile=replace(LOOSE, lines=LineRule(sheet_edge=True))),
                          [('d', 0, 0), ('d', 200, 0, 0, True), ('d', 300, 200, 90), ('egg', 400, 100, 90), ('egg', 500, 100, 0, True), ('wave', 600, 100, 180, True), ('wave', 700, 100)])
        self.assertTrue(self.run.ok, self.run.reports[0].violations)

    def test_both_ways(self):
        write_sheet(self.run.reports[0], self.path)
        d = read_drawing(self.path)
        self.assertEqual(d.counts(), {'CIRCLE': 3, 'ELLIPSE': 2, 'LINE': 6, 'POLYLINE': 3, 'SPLINE': 2}); self.assertEqual(d.unsupported, ())
        write_sheet(self.run.reports[0], self.path, once=True, outline=True)
        self.assertEqual(len([e for e in read_drawing(self.path).entities if e.meta.layer == 'SHEET']), 1)
        self.assertEqual(os.listdir(self.dir.name), ['sheet.dxf'])

    def test_every_line_once(self):
        a = rect(100, 50, 'a')
        r = placed(job((a, 4)), [('a', 10, 10), ('a', 110, 10), ('a', 10, 60), ('a', 110, 60)])
        write_sheet(r.reports[0], self.path, once=True)
        lines = [s for e in read_drawing(self.path).entities for s in e.segments()]
        self.assertAlmostEqual(sum(math.dist(s.start, s.end) for s in lines), 900, 6)
        middles = [((s.start[0] + s.end[0]) / 2, (s.start[1] + s.end[1]) / 2) for s in lines]
        self.assertEqual(len(set(middles)), len(middles))

    def test_a_file_that_lost_something_is_not_kept(self):
        whole = export.write_dxf
        for once in (False, True):
            for change in (lambda es: es[1:], lambda es: (replace(es[0], vertices=((0.5, 0, 0), *es[0].vertices[1:])), *es[1:]), lambda es: (*es[1:], es[1])):
                with mock.patch.object(export, 'write_dxf', lambda d, p: whole(replace(d, entities=change(d.entities)), p)), self.assertRaises(ExportError):
                    write_sheet(self.run.reports[0], self.path, once)
                self.assertEqual(os.listdir(self.dir.name), [])

    def test_a_wrong_sheet_is_not_written(self):
        a = rect(100, 50, 'a')
        with self.assertRaises(ExportError): write_sheet(placed(job((a, 2)), [('a', 0, 100), ('a', 50, 100)]).reports[0], self.path)


if __name__ == '__main__':
    unittest.main()
