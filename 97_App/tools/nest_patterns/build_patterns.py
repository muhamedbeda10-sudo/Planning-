"""D092 operator pattern library: every sheet layout (cutting program) the operator really cut in CypNest, read from the
.nsds project files, with the true placed outline of every piece in the sheet frame.

    python build_patterns.py <CypNest folder> <out.json.gz> [--root-label TX]

Out: {"version": 1, "programs": [{id, file, idx, models, mat, thk, W, H, plan, util, pieces: [{name, area, bw, bh,
outer [[x, y], ...], holes [[[x, y], ...]]}]}]} - W = short side, H = long side (x along the short side, as nesting.py
bins); coordinates in mm, rounded to 0.1, arcs as polylines (chord error <= 0.2 mm). Same files -> same output (sorted
paths, duplicate files by content hash skipped). Read-only on the CypNest folder."""
import gzip, hashlib, json, math, os, re, sys, zipfile
import xml.etree.ElementTree as ET
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from nsds import Nsds                                    # CypNest .nsds reader (conest learning, D032)

RXM = re.compile(r'(?<![\dA-Za-z])(\d{5})\s*[Ee]\s*(\d{1,2})\s*[Mm]\s*(\d{1,2})')
CHORD = 0.2                                              # mm, max distance of an arc polyline from the true arc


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


def ring(g):
    """('P', closed, [(x, y, bulge)]) or ('C', cx, cy, r) -> closed ring [(x, y)] or None."""
    if g[0] == 'C':
        _, cx, cy, r = g
        n = max(12, math.ceil(math.pi / math.acos(max(-1.0, 1 - CHORD / r)))) if r > CHORD else 12
        return [(cx + r * math.cos(2 * math.pi * k / n), cy + r * math.sin(2 * math.pi * k / n)) for k in range(n)]
    if g[0] == 'P' and len(g[2]) > 2:
        pts = g[2]; out = []
        for i, (x, y, b) in enumerate(pts):
            nx = pts[(i + 1) % len(pts)]; out += _arc((x, y), (nx[0], nx[1]), b)
        return out
    return None


def _area(r):
    return abs(sum(x0 * y1 - x1 * y0 for (x0, y0), (x1, y1) in zip(r, r[1:] + r[:1]))) / 2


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
            rings = []
            for c in s.find('Shapes').findall('Shape'):
                g = n.geom(c.get('Handle'))
                rg = ring(g[0]) if g else None
                if rg and len(rg) > 2: rings.append([f(x, y) for x, y in rg])
            if not rings: continue
            rings.sort(key=_area, reverse=True)
            p = part.get(s.get('PartHandle'), {})
            xs = [x for x, _ in rings[0]]; ys = [y for _, y in rings[0]]
            rd = lambda rg: [[round(x, 1), round(y, 1)] for x, y in rg]
            pcs.append(dict(name=p.get('name') or '', area=round(float(p.get('area') or (_area(rings[0]) - sum(map(_area, rings[1:])))), 1),
                            bw=round(max(xs) - min(xs), 1), bh=round(max(ys) - min(ys), 1), outer=rd(rings[0]), holes=[rd(h) for h in rings[1:]]))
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
    with gzip.open(dst, 'wt', encoding='utf-8', compresslevel=9) as fh:
        fh.write(json.dumps(dict(version=1, source=os.path.basename(os.path.normpath(root)), files=len(seen), programs=progs,
                                 errors=errs), separators=(',', ':'), sort_keys=True))
    print(f'{len(files)} nsds, {len(seen)} unique, {len(progs)} programs, {sum(p["plan"] for p in progs)} sheets, {len(errs)} errors -> {dst}')
    for e in errs[:10]: print('  ', e)


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2])
