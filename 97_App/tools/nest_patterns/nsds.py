import zipfile, struct, re, math, io, sys, json
import xml.etree.ElementTree as ET

def _f(s, d=0.0):
    try: return float(s)
    except: return d

def parse_geo(g, addr):
    """decode one geometry record from Geometry2D/data.bin"""
    # header: d1d1d1d1, 4 pad, size(8), 'S\0' len(2) name...
    if g[addr:addr+4] != b'\xd1\xd1\xd1\xd1': return None
    size = struct.unpack_from('<q', g, addr+8)[0]
    blk = g[addr:addr+size+16]
    # find inner c1c1c1c1 marker
    i = blk.find(b'\xc1\xc1\xc1\xc1')
    if i < 0: return None
    # after marker: int ver(4), size(8), 'S\0' len(2) name(len, padded?)
    p = i+8
    isz = struct.unpack_from('<q', blk, p)[0]; p += 8
    tag, ln = struct.unpack_from('<HH', blk, p); p += 4
    name = blk[p:p+ln].split(b'\0')[0].decode('latin1')
    # name padded so that p aligned to 4
    p += ln
    p = (p+3)//4*4
    body = blk[p:]
    return name, body

MARK = b'\x10\x00\x02\x00'      # precedes every point of a Line / PolyBezier record


def decode(name, body):
    if name == 'Circle':
        # int,int? then cx,cy,r
        # find: 4 bytes flags(0x00020010), 4 bytes int, then doubles
        k = body.find(b'\x10\x00\x02\x00', 0, 24)
        off = k+4 if k >= 0 else 4
        cx, cy, r = struct.unpack_from('<ddd', body, off)
        return ('C', cx, cy, r)
    if name == 'LwPolyline':
        # 8 bytes zero?, flags int (bit 0 = closed; 4 / 6 are open contours, review 03-12), count int, then verts:
        # idx int, int, x, y, bulge
        flags, n = struct.unpack_from('<ii', body, 8); closed = flags & 1
        pts = []
        p = 16
        for k in range(n):
            idx, x, y, b, t = struct.unpack_from('<idddi', body, p); p += 32
            pts.append((x, y, b))
        return ('P', closed, pts)
    if name == 'Line':
        # marker 0x00020010, x0, y0, marker, x1, y1 (review 03-12: 182 Line contours were not read)
        if body[0:4] != MARK or body[20:24] != MARK: return ('?', name, body[:64].hex())
        x0, y0 = struct.unpack_from('<dd', body, 4); x1, y1 = struct.unpack_from('<dd', body, 24)
        return ('L', [(x0, y0), (x1, y1)])
    if name == 'PolyBezier':
        # 8 zero bytes, int, int, int n segments; each: int index, 4 control points (marker + x, y), int 0 (cubic)
        n = struct.unpack_from('<i', body, 16)[0]; p = 20; segs = []
        if n < 1 or 20 + 88 * n > len(body): return ('?', name, body[:64].hex())       # another record layout
        for k in range(n):
            p += 4; cp = []
            for j in range(4):
                if body[p:p + 4] != MARK: return ('?', name, body[:64].hex())
                cp.append(struct.unpack_from('<dd', body, p + 4)); p += 20
            p += 4; segs.append(cp)
        return ('B', segs)
    return ('?', name, body[:64].hex())

class Nsds:
    def __init__(self, path):
        self.path = path
        z = zipfile.ZipFile(path)
        self.names = z.namelist()
        self.g = z.read('Geometry2D/data.bin') if 'Geometry2D/data.bin' in self.names else b''
        sx = ET.fromstring(z.read('Shapes2D/content.xml'))
        self.shape = {}
        for s in sx:
            self.shape[s.get('Handle')] = (s.tag, s.get('LayerName'), int(s.get('GeoAddr') or -1))
        self.parts = []
        px = ET.fromstring(z.read('Nest2D/Parts/content.xml'))
        for p in px:
            d = dict(handle=p.get('Handle'), name=p.get('Name'), amount=int(p.get('Amount') or 0), outline=p.get('OutlineID'),
                     path=p.get('FullPath'), area=_f(p.get('Area')), cls=p.get('Class'))
            r = p.find('PartRect')
            d['w'] = _f(r.get('Width')) if r is not None else 0; d['h'] = _f(r.get('Height')) if r is not None else 0
            sh = p.find('Shapes')
            d['shapes'] = [s.get('Handle') for s in sh.findall('Shape')] if sh is not None else []
            self.parts.append(d)
        self.results = []
        try:
            rx = ET.fromstring(z.read('Nest2D/Results/content.xml'))
            for i, r in enumerate(rx):
                idx = r.get('Index')
                cnt = {}
                try:
                    rr = ET.fromstring(z.read('Nest2D/Results/%s/content.xml' % idx))
                    for s in rr.find('Shapes').findall('Shape'):
                        if s.get('Class') == 'NestedPart':
                            cnt[s.get('PartHandle')] = cnt.get(s.get('PartHandle'), 0)+1
                    thk = rr.get('Thickness')
                except Exception as e:
                    thk = None
                self.results.append(dict(index=idx, plan=int(r.get('PlanCount') or 1), sx=_f(r.get('SizeX')), sy=_f(r.get('SizeY')),
                                         util=_f(r.get('Utilization')), partcount=int(r.get('PartCount') or 0), counts=cnt, thk=thk))
        except KeyError:
            pass
        z.close()

    def geom(self, handle):
        t = self.shape.get(handle)
        if not t or t[2] < 0: return None
        r = parse_geo(self.g, t[2])
        if not r: return None
        try: return decode(*r), t[1]
        except struct.error: return ('?', r[0], 'short record'), t[1]      # one bad record never loses the file

    def part_geom(self, part):
        out = []
        for h in part['shapes']:
            g = self.geom(h)
            if g: out.append((h, g[0], g[1]))
        return out

if __name__ == '__main__':
    n = Nsds(sys.argv[1])
    print(len(n.parts), 'parts', n.results and [(r['index'], r['plan'], r['sx'], r['sy'], r['partcount'], r['thk']) for r in n.results])
    nested = {}
    for r in n.results:
        for h, c in r['counts'].items(): nested[h] = nested.get(h, 0)+c*r['plan']
    for p in n.parts:
        gs = n.part_geom(p)
        kinds = {}
        for h, g, lay in gs: kinds[g[0]] = kinds.get(g[0], 0)+1
        unk = [g[1] for h, g, lay in gs if g[0] == '?']
        print(p['name'], 'amt', p['amount'], 'nested', nested.get(p['handle']), '%.1fx%.1f' % (p['w'], p['h']), 'area %.0f' % p['area'], kinds, set(unk), (p['path'] or '')[-50:])
