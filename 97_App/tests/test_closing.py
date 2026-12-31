"""The order of a day's programs that makes whole assemblies soonest, and what an open assembly lacks (core/closing.py, D259)"""
import os, sys, unittest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core import closing as C

A, B, X = ('M1', 'TN', 'Side', 5.0), ('M1', 'TN', 'Rib', 3.0), ('M2', 'CF', 'Beam', 8.0)
def line(parts, units=1, mo='1', day='2026-12-16', due='2026-12-20', model='M1', assy='TN'): return dict(model=model, mo=mo, assy=assy, day=day, due=due, units=units, parts=parts)
def prog(laser='B1', minutes=10, runs=1, plate=5, **p): return dict(laser=laser, plate=plate, minutes=minutes, runs=runs, pieces={dict(a=A, b=B, x=X)[k]: v for k, v in p.items()})


class Closing(unittest.TestCase):
    def test_a_unit_needs_its_own_pieces_after_those_of_the_orders_before_it(self):
        u = C.units([line({A: (4, 0)}, units=2, mo='2', due='2026-12-25'), line({A: (2, 0), B: (1, 0)})])
        self.assertEqual([(x['mo'], x['needs']) for x in u], [('1', {A: 2, B: 1}), ('2', {A: 4}), ('2', {A: 6})])

    def test_pieces_cut_before_the_plan_count_for_the_first_units(self):
        u = C.units([line({A: (2, 2), B: (4, 0)}, units=4)])         # 4 sides for 4 units, two are there: the first two units need none
        self.assertEqual([x['needs'] for x in u], [{B: 1}, {B: 2}, {A: 1, B: 3}, {A: 2, B: 4}])

    def test_the_state(self):
        a, b = C.state([line({A: (4, 0), B: (2, 0)}, units=2), line({A: (2, 0)}, mo='2', due='2026-12-25')], {A: 5, B: 1})
        self.assertEqual((a['whole'], a['lacks']), (1, {B: 1})); self.assertEqual((b['whole'], b['lacks']), (0, {A: 1}))
        a, = C.state([line({A: (2, 2)}, units=4)], {}); self.assertEqual((a['whole'], a['lacks']), (2, {A: 2}))
        a, = C.state([line({A: (3, 0)}, units=2)], {A: 2}); self.assertEqual((a['whole'], a['lacks']), (1, {A: 1}))       # 3 pieces for 2 units: the first takes 2

    def test_the_program_that_makes_whole_goes_first(self):
        ps = [prog(a=1), prog(x=5), prog(b=1)]; day = C.Day(ps, C.units([line({A: (1, 0), B: (1, 0)})]), C.collections.Counter())
        o = day.best(); self.assertEqual(sorted(o[:2]), [0, 2]); self.assertEqual(day.times(o), [20]); self.assertEqual(list(day.closes(o)), [o[1]])

    def test_the_nearest_delivery_first_then_the_most_assemblies(self):
        early = line({X: (1, 0)}, model='M2', assy='CF', due='2026-12-01'); many = line({A: (9, 0)}, units=9)
        ps = [prog(a=9), prog(x=1, minutes=60)]; none = C.collections.Counter()
        self.assertEqual(C.Day(ps, C.units([early, many]), none).best(), [1, 0])
        self.assertEqual(C.Day(ps, C.units([dict(early, due='2026-12-20'), many]), none).best(), [0, 1])

    def test_an_assembly_of_a_later_day_does_not_go_before_one_of_this_day(self):
        ps = [prog(a=1), prog(x=1)]; later = line({X: (1, 0)}, model='M2', assy='CF', day='2026-12-17', due='2026-12-01')
        self.assertEqual(C.Day(ps, C.units([later, line({A: (1, 0)})]), C.collections.Counter()).best(), [0, 1])

    def test_two_lasers_work_side_by_side(self):
        ps = [prog(laser='B2', x=1, minutes=5), prog(laser='B1', a=1, minutes=10), prog(laser='B2', b=1, minutes=5)]
        d = C.Day(ps, C.units([line({A: (1, 0), B: (1, 0)}), line({X: (1, 0)}, model='M2', assy='CF')]), C.collections.Counter())
        self.assertEqual(sum(d.times(d.best())), 15)          # the beam after 5, the tank after 10: its rib in the meantime

    def test_a_repeated_program_makes_units_whole_run_by_run(self):
        d = C.Day([prog(a=2, runs=3)], C.units([line({A: (6, 0)}, units=3)]), C.collections.Counter()); self.assertEqual(d.times([0]), [10, 20, 30])

    def test_the_plate_is_not_changed_for_little(self):
        lines = [line({A: (2, 0)}, units=2), line({X: (1, 0)}, model='M2', assy='CF')]; ps = [prog(a=1, minutes=10), prog(x=1, minutes=9, plate=8), prog(a=1, minutes=10)]
        d = C.Day(ps, C.units(lines), C.collections.Counter()); o = d.best(); self.assertEqual(d.changes(o), 1); self.assertLess(d.cost(o), d.cost([0, 1, 2]))

    def test_every_program_stays_in_once_and_nothing_to_make_whole_keeps_the_order(self):
        ps = [prog(a=1), prog(x=1), prog(b=1), prog(a=3)]
        self.assertEqual(C.Day(ps, [], C.collections.Counter()).best(), [0, 1, 2, 3])
        self.assertEqual(C.Day(ps, C.units([line({A: (40, 0)})]), C.collections.Counter()).best(), [0, 1, 2, 3])          # more than the day cuts: not to be closed
        self.assertEqual(sorted(C.Day(ps, C.units([line({A: (3, 0), B: (1, 0)})]), C.collections.Counter()).best()), [0, 1, 2, 3])


if __name__ == '__main__': unittest.main()
