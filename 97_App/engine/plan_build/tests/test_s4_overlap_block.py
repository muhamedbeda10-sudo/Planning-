# Regression test, release item 11 (D068): hybrid overlap in block '06- N11 B2 MS8 1220x2440' layout 1 of the app run
# TX_APP_2026-12-02_151012_pLAN1 (#122 Lifting Stiffener / #126 at (1012,768) / (977,823), 0.51 mm2 after output rounding).
# Cause: part-in-hole (nest_sparrow._fill_hole) accepted a hole part overlapping an already placed hole part by up to
# OVERLAP_TOL = 0.5 mm2 at gap 0, and every check (S4 nest_hybrid.check, adapter check, release item 11) used the same 0.5.
# Fixture = that block's layout exactly as the app cached it (nest_cache/089a4aa3488bf389068551be.pkl, hybrid frame
# 2440 x 1220, block rids 242 / 245 = plan rows #122 / #126).
#   1 S4 (nest_hybrid.check) and the adapter path (nest_rows on that cached layout) now reject it -> rectangles + Review.
#   2 part-in-hole on this block's parts places no hole part into another (> PLACE_TOL).
#   3 SLOW (about 1-3 min, Nestbolt): the whole hybrid on this block's parts returns a layout with no overlap > 0.01 mm2.
# Usage: python tests/test_s4_overlap_block.py [--fast]   (exit code 0 = pass)
import os, sys, pickle
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, '..', 'plan'))
import shapely
from shapely import affinity
import nest_sparrow as NS, nest_hybrid as HY, nest_sparrow_adapter as nsa

FIX = os.path.join(HERE, 'fixtures', 'blk_06_N11_B2_MS8_layout.pkl')
W, H, SW, SH, GAP, EDGE = 2440, 1220, 1220, 2440, 0.0, 3.0           # D061: gap 0, edge 3 (block edge_mm 3.0 in nest_blocks.csv)


def layout():
    sheets, T = pickle.load(open(FIX, 'rb')); assert T is None
    return sheets


def overlaps(sheets, tol=NS.OVERLAP_TOL):
    """Independent pairwise check: [(sheet, key i, key j, area)] with intersection area > tol (true outlines incl. holes)."""
    out = []
    for n, s in enumerate(sheets):
        G = [g for _, g in s]; tr = shapely.STRtree(G)
        for i, g in enumerate(G):
            for j in tr.query(g):
                if j > i and g.intersection(G[j]).area > tol: out.append((n, s[i][0], s[int(j)][0], round(g.intersection(G[j]).area, 4)))
    return out


def block_parts():
    """qty + part types of the block (outline of each rid as placed, holes included)."""
    qty, types = {}, {}
    for s in layout():
        for k, g in s:
            k = str(k); qty[k] = qty.get(k, 0) + 1
            if k not in types: types[k] = NS.make_part(k, list(g.exterior.coords)[:-1], [list(r.coords)[:-1] for r in g.interiors])
    return qty, types


def test_check_rejects_cached_overlap():
    S = layout()
    ov = overlaps(S)
    assert ('242', '245') in {(a, b) for _, a, b, _ in ov} or ('245', '242') in {(a, b) for _, a, b, _ in ov}, ov
    assert all(a <= 0.5 for *_, a in ov), 'fixture: the old 0.5 mm2 tolerance let these through'
    need = {}
    for s in S:
        for k, _ in s: need[k] = need.get(k, 0) + 1
    bad = HY.check(S, W, H, need, GAP, EDGE)                          # S4, hybrid frame
    assert any('242 overlaps 245' in b or '245 overlaps 242' in b for b in bad), bad
    # adapter path: nest_rows reads this cached layout, turns it to the plan frame and must refuse it (never ships it)
    qty, types = block_parts(); key0 = nsa._key
    nsa._key = lambda *a, **k: (types, qty, FIX, {int(k): int(k) for k in qty})      # the fixture names its parts by their rid
    try:
        cfg = HY.Cfg(gap=GAP, edge=EDGE); cfg.engine = 'hybrid'
        try:
            nsa.nest_rows(None, SW, SH, {}, cfg, engine_ver='test'); raised = None
        except RuntimeError as e:
            raised = str(e)
    finally:
        nsa._key = key0
    assert raised and raised.startswith('S4 geometry check') and 'overlaps' in raised, raised


def test_part_in_hole_no_overlap():
    qty, types = block_parts()
    rem, comp = NS.part_in_hole(dict(qty), dict(types), NS.Cfg(gap=GAP, edge=EDGE))
    assert comp, 'this block has a part-in-hole host (the top plate with the rectangular hole)'
    allT = {**types, **comp}
    for ck, pt in comp.items():
        host = HY.solid(pt)
        kids = [affinity.translate(affinity.rotate(allT[k].poly, r, origin=(0, 0)), dx, dy) for (k, dx, dy, r) in pt.hole_parts]
        for i, a in enumerate(kids):
            assert host.intersection(a).area <= NS.PLACE_TOL, (ck, 'hole part cuts the host', host.intersection(a).area)
            for b in kids[i + 1:]:
                assert a.intersection(b).area <= NS.PLACE_TOL, (ck, 'hole parts overlap', a.intersection(b).area)


def test_hybrid_block_clean():
    import tempfile, shutil
    if not os.path.isfile(HY.EXE):                                    # the binary is not in the repo (laptop / work PC only)
        import pytest
        pytest.skip(f'Nestbolt is not installed here ({HY.EXE}): run this test on the laptop')
    qty, types = block_parts()
    cfg = HY.Cfg(gap=GAP, edge=EDGE, seed=1, seconds=30, rect_fill=0.85, s1_min_fill=0.85, work=tempfile.mkdtemp(prefix='t_hyb_'))
    try:
        res = HY.hybrid(qty, types, W, H, cfg, log=lambda s: None)
    finally:
        shutil.rmtree(cfg.work, ignore_errors=True)
    assert not res['bad'], res['bad'][:3]
    S = [[(k.split('##')[0], g) for k, g in s] for s in res['sheets']]
    assert not overlaps(S), overlaps(S)[:5]
    got = {}
    for s in S:
        for k, _ in s: got[k] = got.get(k, 0) + 1
    assert got == qty
    assert len(S) <= len(layout()), (len(S), len(layout()))           # no sheet more than the app's (overlapping) layout


if __name__ == '__main__':
    test_check_rejects_cached_overlap(); print('PASS test_check_rejects_cached_overlap')
    test_part_in_hole_no_overlap(); print('PASS test_part_in_hole_no_overlap')
    if '--fast' not in sys.argv and os.path.isfile(HY.EXE): test_hybrid_block_clean(); print('PASS test_hybrid_block_clean')
    elif '--fast' not in sys.argv: print(f'SKIP test_hybrid_block_clean: Nestbolt is not installed here ({HY.EXE})')
