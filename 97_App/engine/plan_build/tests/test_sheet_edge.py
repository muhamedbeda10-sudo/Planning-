"""NR23 the sheet edge of a block: NR02, or NR23 (0.5 mm) when a part needs it. A part that lies along one side of the sheet
only with NR23 has its block nested with both edges and the fewer sheets taken; every other block is nested once. The
release check accepts an edge under NR02 on the same condition."""
import ast, os, sys, unittest
HERE = os.path.dirname(os.path.abspath(__file__)); PLAN = os.path.join(HERE, '..', 'plan'); sys.path.insert(0, PLAN)
import pandas as pd
import batch_study as BS, nesting as N, nest_engine as ne, nest_modes as NM, nest_preview as PV


def part(L, W, qty, rid=0):
    return dict(rid=rid, no=rid, model='M', so='S', mo='MO1', assy='TC', grp='TC', part=f'plate {rid} ({L:g}x{W:g})', units=0, qty=qty,
                sheets=float(qty), filler=False, pull_from='', L=float(L), W=float(W), area=float(L * W), outline=None, conf='High', src='test')


def edge_needed(L, W, size, edge=3.0, edge_min=0.5):
    src = open(os.path.join(PLAN, 'release_check2.py'), encoding='utf-8').read()      # a script: only that function is taken
    fn = next(n for n in ast.parse(src).body if isinstance(n, ast.FunctionDef) and n.name == 'edge_needed')
    g = {}; exec(compile(ast.Module([fn], []), 'release_check2', 'exec'), g)
    return g['edge_needed']([L], [W], *size, edge, edge_min)


def item_11(L, W, size, edge):
    """what item 11 of the release check says of a block of one part drawn with `edge`: its own loop over the blocks"""
    tree = ast.parse(open(os.path.join(PLAN, 'release_check2.py'), encoding='utf-8').read())
    fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == 'edge_needed')
    loop = next(n for n in ast.walk(tree) if isinstance(n, ast.For) and 'edge_needed(' in ast.unparse(n))
    g = dict(NBk=pd.DataFrame([dict(block='B1', sheet=size, edge_mm=edge)]), P_=pd.DataFrame([dict(block='B1', L_mm=L, W_mm=W)]),
             BE_={'B1': edge}, EDGE_=3.0, EDGE_MIN_=0.5, res={11: []})
    exec(compile(ast.Module([fn, loop], []), 'release_check2', 'exec'), g)
    return g['res'][11]


class SheetEdge(unittest.TestCase):
    def setUp(self):
        keep = {k: getattr(N, k) for k in ('_row', '_lay', 'TRUE_SHAPES', 'NM_KS')}
        self.addCleanup(lambda: [setattr(N, k, v) for k, v in keep.items()])
        N.TRUE_SHAPES, N.NM_KS = False, ()
        self.edges = []; lay = N._lay
        def spy(lib, d, R, SW, SH, edge, *a, **k): self.edges.append(edge); return lay(lib, d, R, SW, SH, edge, *a, **k)
        N._lay = spy

    def nest(self, rows, size):
        by = {r['rid']: r for r in rows}; N._row = lambda lib, r, t: dict(by[int(r.rid)])
        return N._nest(N.library(), 'D1', 'Bodor 1', 'MS HR', 8.0, size, pd.DataFrame({'rid': list(by)}))

    def test_the_rule(self):
        self.assertEqual((ne.MARGIN, N.EDGE_MIN), (3.0, 0.5))

    def test_a_side_that_needs_it_takes_the_fewer_sheets(self):
        bk = self.nest([part(1220, 770, 29)], '1221x2440')
        self.assertEqual(self.edges, [3.0, 0.5])
        self.assertEqual((bk['edge'], len(bk['bins']), bk['one_per_sheet']), (0.5, 10, 0)); self.assertFalse(bk['bad'])
        self.assertTrue(all(b.m == 0.5 for b in bk['bins']))
        self.assertTrue(any('29 with 3 mm' in x for x in bk['review']), bk['review'])

    def test_a_tie_keeps_the_usual_edge(self):
        bk = self.nest([part(1220, 770, 1)], '1221x2440')
        self.assertEqual((self.edges, bk['edge'], len(bk['bins'])), ([3.0, 0.5], 3.0, 1))

    def test_no_such_part_is_nested_once(self):
        for L, W in ((1215, 770), (1220.1, 770), (900, 400)):
            self.edges.clear(); self.assertEqual(self.nest([part(L, W, 4)], '1221x2440')['edge'], 3.0); self.assertEqual(self.edges, [3.0])

    def test_a_part_that_does_not_fit_is_nested_once_at_the_least_edge(self):
        bk = self.nest([part(2439, 1000, 2)], '1220x2440')
        self.assertEqual((self.edges, bk['edge']), ([0.5], 0.5)); self.assertIn('does not fit', ' '.join(bk['review']))

    def test_the_edges_tried(self):
        for L, W, size, edges in ((2996, 800, (1500, 3000), (0.5,)),            # along the length only with 0.5 mm: it does not fit with 3 mm
                                  (1498, 800, (1500, 3000), (3.0, 0.5)),        # both bounds count: 1494 < s <= 1499
                                  (1499, 800, (1500, 3000), (3.0, 0.5)), (1494, 800, (1500, 3000), (3.0,)),
                                  (1600, 1499.5, (1500, 3000), (3.0,))):        # fits with neither edge: as before
            self.assertEqual(N._edges(pd.DataFrame([part(L, W, 1)]), *size), edges, (L, W))

    def test_the_rough_nesting_takes_it_too(self):
        R = pd.DataFrame([part(1220, 770, 29)])
        edge, bins, _ = PV._lay_block(R, 1221, 2440)
        self.assertEqual((edge, len(bins)), (0.5, 10))
        self.assertEqual(PV._lay_block(pd.DataFrame([part(900, 400, 4)]), 1221, 2440)[0], 3.0)

    def test_the_batch_study_takes_it_too(self):
        lib = PV._Lib(N.library()); R = pd.DataFrame([dict(part(1220, 770, 12), units=12)])
        b = dict(R=R, SW=1221, SH=2440, rows=R.to_dict('records'), edges=N._edges(R, 1221, 2440))
        self.assertEqual((len(BS._nest(lib, b, 3)), len(BS._nest(lib, dict(b, edges=(3.0,)), 3))), (4, 12))

    def test_release_check_refuses_a_block_that_does_not_need_it(self):
        self.assertEqual(item_11(1220, 770, '1221x2440', 0.5), [])
        self.assertIn('below NR02', item_11(900, 400, '1221x2440', 0.5)[0][3])
        self.assertIn('< NR23', item_11(1220, 770, '1221x2440', 0.4)[0][3])
        self.assertEqual(item_11(900, 400, '1221x2440', 3.0), [])

    def test_release_check_accepts_only_a_block_that_needs_it(self):
        S = (1221, 2440)
        self.assertTrue(edge_needed(1220, 770, S)); self.assertTrue(edge_needed(770, 1220, S))
        self.assertTrue(edge_needed(1215.0, 770, S))                 # 1215.04 written to 0.1 mm
        self.assertTrue(edge_needed(2439, 1000, (1220, 2440)))       # does not fit with 3 mm
        self.assertFalse(edge_needed(1214.9, 770, S)); self.assertFalse(edge_needed(1220.2, 770, S)); self.assertFalse(edge_needed(900, 400, S))


if __name__ == '__main__':
    unittest.main()
