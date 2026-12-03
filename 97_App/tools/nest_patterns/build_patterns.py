"""D098 / D103 operator pattern library: every sheet layout (cutting program) the operator really cut in CypNest, read from the
.nsds project files, with the true placed outline of every piece in the sheet frame.

    python build_patterns.py <CypNest folder> <out.json.gz> [--root-label TX]

Out: {"version": 2, "programs": [{id, file, idx, models, mat, thk, W, H, plan, util, pieces: [{name, area, bw, bh,
outer [[x, y], ...], holes [[[x, y], ...]], exact, open}]}]} - W = short side, H = long side (x along the short side, as nesting.py
bins); coordinates in mm, rounded to 0.1, arcs as polylines (chord error <= 0.2 mm). Same files -> same output (sorted
paths, duplicate files by content hash skipped). Read-only on the CypNest folder."""
import gzip, hashlib, json, math, os, re, sys, zipfile
import xml.etree.ElementTree as ET
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from nsds import Nsds                                    # CypNest .nsds reader (conest learning, D032)
from shapely.geometry import Polygon

RXM = re.compile(r'(?<![\dA-Za-z])(\d{5})\s*[Ee]\s*(\d{1,2})\s*[Mm]\s*(\d{1,2})')
CHORD = 0.2                                              # mm, max distance of an arc polyline from the true arc
JOIN = 0.05                                              # mm, end points of open contours that are the same point
JOIN_MAX = 5.0                                           # mm, largest gap closed between the contours of one outline
VERSION = 2                                              # file format: 2 = pieces carry `exact` (nest_patterns needs it)
EXACT = 0.02                                             # tolerance of the polygon area vs CypNest's stored part area


def models_in(rel):
    return list(dict.fromkeys('%sE%02dM%02d' % (a, int(b), int(c)) for a, b, c in RXM.findall(rel)))


def _arc(p0, p1, bulge):
    """points of the bulge arc from p0 to p1 (p1 excluded); bulge = tan(angle / 4) (DXF LwPolyline)."""
    if abs(bulge) < 1e-9: return [p0]
    (x0, y0), (x1, y1) = p0, p1
    th = 4 * math.atan(bulge); c = math.hypot(x1 - x0, y1 - y0)
    if c < 1e-9: return [p0]
    r = c / (2 * math.sin(th / 2)); mx, my = (x0 + x1) / 2, (y0 + y1) / 2; d = r * math.cos(th / 2)
    ux, uy = (x1 - x0) / c, (y1 - y0) / c; cx, cy = mx - uy * d, my + ux * d
    a0 = math.atan2(y0 - cy, x0 - cx); R = abs(r)
    n = max(2, math.ceil(abs(th) / (2 * math.acos(max(-1.0, 1 - CHORD / R))))) if R > CHORD else 2
    return [(cx + R * math.cos(a0 + th * k / n), cy + R * math.sin(a0 + th * k / n)) for k in range(n)]


def _bezier(cp):
    """points of one cubic Bezier (end point excluded), chord error about CHORD."""
    (x0, y0), (x1, y1), (x2, y2), (x3, y3) = cp
    c = math.hypot(x3 - x0, y3 - y0)                      # a loop (start = end): distance from the start point instead
    d = max((abs((x3 - x0) * (y0 - y) - (x0 - x) * (y3 - y0)) / c) if c > 1e-6 else math.hypot(x - x0, y - y0)
            for x, y in ((x1, y1), (x2, y2)))
    n = 1 if d < CHORD else min(64, math.ceil(2 * math.sqrt(d / CHORD)))
    return [((1 - t) ** 3 * x0 + 3 * (1 - t) ** 2 * t * x1 + 3 * (1 - t) * t * t * x2 + t ** 3 * x3,
             (1 - t) ** 3 * y0 + 3 * (1 - t) ** 2 * t * y1 + 3 * (1 - t) * t * t * y2 + t ** 3 * y3) for t in (k / n for k in range(n))]


def contour(g):
    """decoded geometry -> (closed, [(x, y)]): a closed ring (no repeated end point) or an open chain (both ends), or None.
    Circle, LwPolyline (closed or open, arcs by bulge), Line, PolyBezier (cubic)."""
    if g[0] == 'C':
        _, cx, cy, r = g
        n = max(12, math.ceil(math.pi / math.acos(max(-1.0, 1 - CHORD / r)))) if r > CHORD else 12
        return True, [(cx + r * math.cos(2 * math.pi * k / n), cy + r * math.sin(2 * math.pi * k / n)) for k in range(n)]
    if g[0] == 'P' and g[2]:
        pts, out = g[2], []
        seg = len(pts) if g[1] else len(pts) - 1           # g[1] = closed (flags bit 0, nsds.decode)
        for i in range(seg):
            nx = pts[(i + 1) % len(pts)]; out += _arc(pts[i][:2], nx[:2], pts[i][2])
        if not g[1]: out.append(pts[-1][:2])
        return (bool(g[1]), out) if len(out) >= (3 if g[1] else 2) else None
    if g[0] == 'L': return False, list(g[1])
    if g[0] == 'B' and g[1]:
        out = [p for cp in g[1] for p in _bezier(cp)] + [tuple(g[1][-1][3])]
        return False, out                                  # closed or not: decided by stitch() from its end points
    return None


def stitch(closed, chains):
    """join open chains end to end into rings, in a fixed order: the end of the running chain goes to the nearest free end
    (its own start included) within JOIN mm; when nothing is that near, to the nearest within JOIN_MAX mm (operator
    drawings leave gaps of a few mm between the contours of one outline). -> (rings, chains left open).
    Review 03-12: outlines drawn as several open LwPolylines / Lines lost their real outer ring."""
    rings, left, open_ = list(closed), [list(c) for c in chains if len(c) > 1], []
    while left:
        cur = left.pop(0)
        while True:
            ends = sorted((math.dist(cur[-1], c[e]), i, e) for i, c in enumerate(left) for e in (0, -1))
            d0 = math.dist(cur[-1], cur[0]) if len(cur) > 2 else float('inf')
            if d0 <= JOIN or (d0 <= JOIN_MAX and (not ends or ends[0][0] > d0)): rings.append(cur); break
            if not ends or ends[0][0] > JOIN_MAX: open_.append(cur); break
            _, i, e = ends[0]; c = left.pop(i); cur += c if e == 0 else c[::-1]
    return rings, open_


def piece_shape(rings, area):
    """rings of one CypNest part -> (outer, holes, exact) or None. outer = the biggest ring; holes = the rings directly
    inside it; a ring inside a hole (double contour of a slot) and duplicate contours are dropped. exact = CypNest's stored
    part area lies between the polygon's net area and its outer area (CypNest does not take every small hole off its
    part area: top plates), within EXACT: a wrong outer ring fails it. A program with a piece that is not exact is never
    reused (nest_patterns)."""
    P, seen = [], set()
    for r in rings:
        g = Polygon(r).buffer(0)
        if g.is_empty or g.area < 1e-6: continue
        if g.geom_type != 'Polygon': g = max(g.geoms, key=lambda x: x.area)
        sig = tuple(round(v, 1) for v in g.bounds) + (round(g.area, 0),)
        if sig not in seen: seen.add(sig); P.append(Polygon(g.exterior.coords))
    if not P: return None
    P.sort(key=lambda g: (-g.area, g.bounds))
    twin = lambda g: g.area >= 0.98 * P[0].area and all(abs(a - b) <= 1.0 for a, b in zip(g.bounds, P[0].bounds))
    P = P[:1] + [g for g in P[1:] if not twin(g)]          # the outer contour drawn twice is not a hole
    inside = [[j for j in range(i) if P[j].contains(g.representative_point())] for i, g in enumerate(P)]
    holes = [h for k, h in enumerate(P) if inside[k] == [0]]
    net = Polygon(P[0].exterior.coords, [h.exterior.coords for h in holes]).buffer(0).area
    exact = bool(area > 0 and net - EXACT * area <= area <= P[0].area + EXACT * area)
    ring = lambda g: [tuple(c) for c in g.exterior.coords[:-1]]
    return ring(P[0]), [ring(h) for h in holes], exact


def programs_of(path, rel):
    n = Nsds(path); z = zipfile.ZipFile(path)
    tech = ET.fromstring(z.read('Technical/content.xml')) if 'Technical/content.xml' in n.names else None
    thk = float(tech.get('Thickness') or 0) if tech is not None else 0.0; mat = (tech.get('MaterialName') or '') if tech is not None else ''
    part = {p['handle']: p for p in n.parts}; out = []
    for r in n.results:
        rr = ET.fromstring(z.read('Nest2D/Results/%s/content.xml' % r['index']))
        sx, sy = r['sx'], r['sy']; rot = sx > sy             # long side -> y
        W, H = (sy, sx) if rot else (sx, sy)
        f = (lambda x, y: (sy - y, x)) if rot else (lambda x, y: (x, y))
        pcs = []
        for s in rr.find('Shapes').findall('Shape'):
            if s.get('Class') != 'NestedPart': continue
            closed, chains = [], []
            for c in s.find('Shapes').findall('Shape'):
                g = n.geom(c.get('Handle'))
                ct = contour(g[0]) if g else None
                if ct: (closed if ct[0] else chains).append([f(x, y) for x, y in ct[1]])
            rings, open_ = stitch(closed, chains)            # chains left open: marking lines, or an outline not closed
            p = part.get(s.get('PartHandle'), {})
            outer, holes, exact = piece_shape(rings, float(p.get('area') or 0)) or ([], [], False)
            xs = [x for x, _ in outer] or [0]; ys = [y for _, y in outer] or [0]    # no ring read: kept, not exact
            rd = lambda rg: [[round(x, 1), round(y, 1)] for x, y in rg]
            pcs.append(dict(name=p.get('name') or '', area=round(Polygon(outer, holes).buffer(0).area, 1) if outer else 0.0,
                            bw=round(max(xs) - min(xs), 1), bh=round(max(ys) - min(ys), 1), outer=rd(outer),
                            holes=[rd(h) for h in holes], exact=exact, open=len(open_)))
        if pcs:
            out.append(dict(id=f"{rel}#{r['index']}", file=rel, idx=r['index'], models=models_in(rel), mat=mat, thk=thk,
                            W=round(W, 1), H=round(H, 1), plan=int(r['plan']), util=round(float(r['util'] or 0), 2), pieces=pcs))
    z.close()
    return out


def main(root, dst):
    seen, progs, errs = set(), [], []
    files = sorted(os.path.relpath(os.path.join(d, f), root).replace('\\', '/')
                   for d, _, fs in os.walk(root) for f in fs if f.lower().endswith('.nsds'))
    for rel in files:
        path = os.path.join(root, rel)
        h = hashlib.md5(open(path, 'rb').read()).hexdigest()
        if h in seen: continue
        seen.add(h)
        try: progs += programs_of(path, rel)
        except Exception as e: errs.append(f'{rel}: {type(e).__name__}: {e}')
    os.makedirs(os.path.dirname(os.path.abspath(dst)), exist_ok=True)
    doc = json.dumps(dict(version=VERSION, source=os.path.basename(os.path.normpath(root)), files=len(seen), programs=progs,
                          errors=errs), separators=(',', ':'), sort_keys=True).encode('utf-8')
    with open(dst, 'wb') as raw, gzip.GzipFile(filename='', mode='wb', compresslevel=9, fileobj=raw, mtime=0) as fh:
        fh.write(doc)                                        # no file name / time in the gzip header: same files -> same bytes
    pcs = [q for p in progs for q in p['pieces']]; bad = [p['id'] for p in progs if not all(q['exact'] for q in p['pieces'])]
    print(f'{len(files)} nsds, {len(seen)} unique, {len(progs)} programs, {sum(p["plan"] for p in progs)} sheets, {len(errs)} errors -> {dst}')
    print(f'{len(pcs)} pieces, {sum(not q["exact"] for q in pcs)} not exact (CypNest\'s part area not between the polygon\'s net and outer area) '
          f'in {len(bad)} programs: never reused')
    for b in bad[:10]: print('  not exact:', b)
    print(f'{sum(not q["outer"] for q in pcs)} pieces with no outline read, {sum(q["open"] > 0 for q in pcs)} pieces with contours left open '
          f'(marking lines or gaps > {JOIN_MAX:g} mm)')
    for e in errs[:10]: print('  ', e)


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2])
