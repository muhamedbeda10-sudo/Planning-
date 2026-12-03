"""core/capacity.py: plan capacity from the library machine data (hand-worked numbers)."""
import os, sys, unittest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core import capacity as C

LIB = dict(
    machines={'BOD1': dict(machine_name='Bodor laser 1', hours_per_day='22', confidence='Medium-Low'),
              'BOD2': dict(machine_name='Bodor laser 2', hours_per_day='22', confidence='Medium-Low'),
              'FIN': dict(machine_name='Fin machine', confidence='High'),
              'HEG': dict(machine_name='Hegstar', rate_value='45-50', rate_unit='frame sets/day', confidence='Medium')},
    cut=[(3.0, 12.0, ''), (5.0, 31.0, ''), (8.0, 45.0, '')],
    fin=[(1000.0, None, 25.0), (500.0, 1000.0, 30.0), (0.0, 500.0, 37.0)],
    kva={'M1': 1500.0, 'M2': 630.0, 'M3': None})


def plan(**kw):
    p = dict(days=['03-Dec Thu', '05-Dec Sat'], issue={}, fins=[], profiles=[], finished=[])
    p.update(kw)
    return p


class Capacity(unittest.TestCase):
    def test_minutes_per_sheet(self):
        self.assertEqual(C.min_per_sheet(LIB['cut'], 5), 31)
        self.assertEqual(C.min_per_sheet(LIB['cut'], 4), 21.5)                 # half way between 3 mm and 5 mm
        self.assertEqual(C.min_per_sheet(LIB['cut'], 1), 12)                   # below the table: the nearest row
        self.assertEqual(C.min_per_sheet(LIB['cut'], 20), 45)

    def test_bodor_hours_and_bottleneck(self):
        issue = {'03-Dec Thu': [dict(machine='Bodor 1', thk=5, size='1220x2440', issue=40), dict(machine='Bodor 1', thk=3, size='1500x3000', issue=10),
                                dict(machine='Bodor 2', thk=8, size='1220x2440', issue=10), dict(machine='Total', issue=60)]}
        r = C.compute(plan(issue=issue), LIB, {})
        cell = {(c['day'], c['resource']): c for c in r['cells']}
        # 40 x 31 min + 10 x 12 min x (1500x3000 / 1220x2440) = 1240 + 181.3 = 1421.3 min = 23.69 h > 22 h
        self.assertAlmostEqual(cell[('03-Dec Thu', 'BOD1')]['load'], round((1240 + 120 * 4500000 / 2976800) / 60, 2), places=2)
        self.assertGreater(cell[('03-Dec Thu', 'BOD1')]['util'], 1)
        self.assertEqual(cell[('03-Dec Thu', 'BOD2')]['load'], 7.5)
        self.assertEqual(cell[('05-Dec Sat', 'BOD1')]['load'], 0)
        self.assertEqual(r['bottleneck']['resource'], 'BOD1')
        self.assertEqual(r['resources'][0]['id'], 'BOD1')
        self.assertEqual(r['resources'][0]['over_days'], 1)

    def test_bodor_hours_from_the_engine(self):
        # audit 03-12: one number - the engine's own Bodor hours (other.json 'load', = release check) win over the estimate
        issue = {'03-Dec Thu': [dict(machine='Bodor 1', thk=5, size='1220x2440', issue=400)]}
        r = C.compute(plan(issue=issue), LIB, {}, {'03-Dec Thu': {'Bodor 1': 37.4, 'Bodor 2': 11}, '05-Dec Sat': {'Bodor 1': 0, 'Bodor 2': 0}})
        cell = {(c['day'], c['resource']): c for c in r['cells']}
        self.assertEqual(cell[('03-Dec Thu', 'BOD1')]['load'], 37.4)
        self.assertEqual(cell[('03-Dec Thu', 'BOD2')]['load'], 11)
        self.assertAlmostEqual(cell[('03-Dec Thu', 'BOD1')]['util'], round(37.4 / 22, 4))
        self.assertFalse(any('estimated' in n for n in r['notes']))
        self.assertTrue(any('estimated' in n for n in C.compute(plan(issue=issue), LIB, {})['notes']))

    def test_fin_share_and_unknown_kva(self):
        fins = [{'Day': '03-Dec Thu', 'Model (BOM)': 'M1', 'MO': 'A', 'Units': 10}, {'Day': '03-Dec Thu', 'Model (BOM)': 'M1', 'MO': 'A', 'Units': 10},
                {'Day': '03-Dec Thu', 'Model (BOM)': 'M2', 'MO': 'B', 'Units': 15}, {'Day': '03-Dec Thu', 'Model (BOM)': 'M3', 'MO': 'C', 'Units': 5}]
        r = C.compute(plan(fins=fins), LIB, {})
        fin = [c for c in r['cells'] if c['resource'] == 'FIN' and c['day'] == '03-Dec Thu'][0]
        self.assertAlmostEqual(fin['load'], round(10 / 25 + 15 / 30, 3))     # one row per unit line, M3 has no kVA
        self.assertTrue(any('M3' in n for n in r['notes']))

    def test_assembly_limits_and_hegstar(self):
        fin = [dict(day='03-Dec Thu', model='M1', sets=0, CF=30, TC=31, TN=31, CB=0)]
        heg = [{'Day': '03-Dec Thu', 'Machine': 'Hegstar', 'Model (BOM)': 'M1', 'MO': 'A', 'Assy': 'TN', 'Units': 31},
               {'Day': '03-Dec Thu', 'Machine': 'Hegstar', 'Model (BOM)': 'M1', 'MO': 'A', 'Assy': 'TN', 'Units': 31}]
        lim = {'03-Dec Thu': dict(CF=30, TC=30, TN=30, CB=30), '05-Dec Sat': dict(CF=0, TC=0, TN=0, CB=0)}
        r = C.compute(plan(finished=fin, profiles=heg), LIB, lim)
        cell = {(c['day'], c['resource']): c for c in r['cells']}
        self.assertEqual(cell[('03-Dec Thu', 'TN')]['util'], round(31 / 30, 4))
        self.assertEqual(cell[('03-Dec Thu', 'CF')]['util'], 1.0)
        self.assertEqual(cell[('03-Dec Thu', 'HEG')]['load'], 31)            # frame sets counted once per line
        self.assertEqual(cell[('03-Dec Thu', 'HEG')]['capacity'], 45)
        self.assertIsNone(cell[('05-Dec Sat', 'TN')]['util'])                # 0 load on a holiday: no utilisation
        self.assertIn(r['bottleneck']['resource'], ('TN', 'TC'))

    def test_no_capacity_flagged(self):
        fin = [dict(day='05-Dec Sat', model='M1', sets=0, CF=2, TC=0, TN=0, CB=0)]
        r = C.compute(plan(finished=fin), LIB, {'05-Dec Sat': dict(CF=0, TC=0, TN=0, CB=0)})
        c = [c for c in r['cells'] if c['resource'] == 'CF' and c['day'] == '05-Dec Sat'][0]
        self.assertTrue(c.get('no_capacity')); self.assertIsNone(c['util'])
        import json; json.dumps(r, allow_nan=False)                           # valid JSON for the screen

    def test_day_limits(self):
        import tempfile, json
        d = tempfile.mkdtemp(); os.makedirs(os.path.join(d, '_run', 'plan'))
        json.dump(dict(per_day_units=dict(CF=30, TC=30, TN=30, CB=20), capacity_overrides=[dict(date='2026-12-05', units=dict(CF=0))]),
                  open(os.path.join(d, '_run', 'plan', 'capacity.json'), 'w'))
        L = C.day_limits(d, {'03-Dec Thu': '2026-12-03', '05-Dec Sat': '2026-12-05'})
        self.assertEqual(L['03-Dec Thu'], dict(CF=30, TC=30, TN=30, CB=20))
        self.assertEqual(L['05-Dec Sat'], dict(CF=0, TC=30, TN=30, CB=20))


if __name__ == '__main__':
    unittest.main()
