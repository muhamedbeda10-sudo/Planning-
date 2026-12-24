# #465: a nesting's use per material, thickness and sheet size beside the operator's average (nesting.kpis): the figures of
# a plan's nest_kpis.csv and of the nesting bench come from this one rule.
import os, sys, unittest
import pandas as pd
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'plan'))
import nesting
import nest_engine as ne


def sheet(W, H, *pieces):
    """a drawn sheet with rectangles (key, w, h) placed side by side."""
    b = ne.Bin(W, H); x = 0
    for k, w, h in pieces:
        b.placed.append(ne.Placed(str(k), x, 0, w, h, False)); x += w
    return b


def block(mat, thk, size, U, *bins):
    """a nested block as _nest leaves it: _finish's figures (util, layouts, the layouts under NR42) from its rows + bins."""
    W, H = map(int, size.split('x'))
    n = [sum(p.key == str(k) for b in bins for p in b.placed) for k in (0, 1)]
    rows = pd.DataFrame([dict(rid=k, outline='', L=L, W=w, area=L * w, qty=n[k], sheets=0.5) for k, L, w in ((0, 1000.0, 500.0), (1, 300.0, 200.0))])
    return nesting._finish(dict(mat=mat, thk=thk, size=size, W=W, H=H, U=U, usrc=f'learned {thk:g} mm', U_op=U, rows=rows, bins=list(bins)))


class Kpis(unittest.TestCase):
    def test_use_weak_sheets_and_programs_per_thickness(self):
        full = lambda: sheet(1220, 2440, (0, 1000, 2440))                     # 82 % of the sheet
        weak = sheet(1220, 2440, (1, 300, 200))                               # 2 %: a weak sheet (under NR42)
        B = [block('MS HR', 3.0, '1220x2440', 0.85, full(), full(), weak),     # 2 programs (the two full sheets are one)
             block('MS HR', 3.0, '1220x2440', 0.85, full()),                   # same thickness and sheet: same row
             block('MS HR', 5.0, '1500x3000', 0.90, sheet(1500, 3000, (0, 1000, 3000)))]
        K = nesting.kpis(B)
        self.assertEqual(list(K.material), ['MS HR', 'MS HR', 'all'])
        r3, r5, a = (K.iloc[i] for i in range(3))
        self.assertEqual((r3.thk_mm, r3.sheet, r3.blocks, r3.sheets, r3.weak_sheets, r3.programs), (3.0, '1220x2440', 2, 4, 1, 3))
        self.assertAlmostEqual(r3.use_pct, round(100 * (3 * 1000 * 2440 + 300 * 200) / (4 * 1220 * 2440), 1))
        self.assertEqual((r3.operator_pct, r3.diff_pts), (85.0, round(r3.use_pct - 85.0, 1)))
        self.assertEqual((r5.use_pct, r5.operator_pct, r5.weak_sheets), (66.7, 90.0, 0))
        area3, area5 = 4 * 1220 * 2440, 1500 * 3000      # the operator's average over the same sheets, weighed by their area
        self.assertAlmostEqual(a.operator_pct, round((85 * area3 + 90 * area5) / (area3 + area5), 1))
        self.assertEqual((a.sheets, a.weak_sheets, a.programs, a.blocks), (5, 1, 4, 3))
        self.assertIn('Weak sheet', a.note)
        self.assertEqual((a.compared_sheets, a.compared_use_pct), (5, a.use_pct))

    def test_a_sheet_the_operator_never_nested_has_no_figure_of_his(self):
        new = block('MS HR', 20.0, '1220x2440', nesting.U_DEFAULT, sheet(1220, 2440, (0, 610, 2440)))
        new['U_op'] = None                     # Library.operator_use: no nest of his on this sheet (a default or another size)
        K = nesting.kpis([block('MS HR', 3.0, '1220x2440', 0.85, sheet(1220, 2440, (0, 1000, 2440))), new])
        r20, a = K.iloc[1], K.iloc[2]
        self.assertTrue(pd.isna(r20.operator_pct) and pd.isna(r20.diff_pts) and pd.isna(r20.compared_use_pct))
        self.assertEqual((r20.compared_sheets, r20.use_pct, r20.operator_source), (0, 50.0, 'no nest of his on this sheet'))
        self.assertEqual((a.sheets, a.compared_sheets, a.operator_pct), (2, 1, 85.0))
        self.assertEqual(a.use_pct, round(100 * (1000 + 610) / (2 * 1220), 1))         # every drawn sheet
        self.assertEqual(a.compared_use_pct, round(100 * 1000 / 1220, 1))               # only the sheets he has nested
        self.assertEqual(a.diff_pts, round(a.compared_use_pct - 85.0, 1))

    def test_the_operators_use_is_of_the_same_sheet_only(self):
        lib = nesting.library()
        self.assertAlmostEqual(lib.operator_use('MS HR', 5.0, '1500x3000'), 0.918)         # tx_nest_util.csv U-MS05-1500x3000-all
        self.assertIsNone(lib.operator_use('MS HR', 4.0, '1500x3000'))               # 4 mm only on 1220x2440: no stand-in
        self.assertIsNone(lib.operator_use('MS HR', 20.0, '1220x2440'))              # never nested
        self.assertAlmostEqual(lib.util('MS HR', 4.0, '1500x3000')[0], 0.68)               # the plan's own expectation keeps its fallback

    def test_no_sheets_no_rows(self):
        self.assertTrue(nesting.kpis([block('MS HR', 3.0, '1220x2440', 0.85)]).empty)
        self.assertEqual(list(nesting.kpis([]).columns)[:3], ['material', 'thk_mm', 'sheet'])


if __name__ == '__main__':
    unittest.main()
