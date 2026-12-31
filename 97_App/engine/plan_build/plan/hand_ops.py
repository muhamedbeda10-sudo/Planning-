# What a hand does to a nest, as calls (A044, D255): move, turn, lay against, push, turn to fit, lock, group, set apart, take off, put on, another
# program, in rows, fill, complete the rest, press together, gap / edge / common line, split, measure. The screen does the same with the mouse; here a program
# (/api/v1/hand_nest/do) says it by the names of the pieces. Every op leaves the sheets right or changes nothing and says why.
# The screen's frame: x along the sheet from its left end, y across it downward, mm; an angle turns as the screen draws it. A piece = [shape, x, y,
# angle, {id, lock, group, set, apart}] (hand_nest.clean); a program = {runs, gap, sep, edge, least, most, pieces}.
import collections, copy, math, time

import numpy as np
import shapely
from shapely import affinity
from shapely.geometry import Polygon, box

import hand_nest as HN

WAYS = dict(right=(1, 0), left=(-1, 0), down=(0, 1), up=(0, -1))
ALIGN = {'left', 'right', 'top', 'bottom', 'middle'}
HELD = 0.02                      # mm: pieces that lie against each other are this near
CLOSE = 2.0                      # mm: what was laid this near to a neighbour is brought against it
MAX_OPS = 200


class No(ValueError):
    """an op that cannot be done: the draft stays as it was"""


class Board:
    """the sheets of one block being worked on. D = its doc block, sheets = clean sheets (hand_nest.clean)"""
    def __init__(self, D, sheets):
        self.D, self.S = D, copy.deepcopy(sheets); self.P = [Polygon(p['out'], p['holes']) for p in D['parts']]
        self.L, self.H = float(D['W']), float(D['H']); self.said = []; self._laid = {}; self.named()

    def named(self):
        """every piece has its own name (id)"""
        seen, top = set(), max((HN.flags(p).get('id', 0) for s in self.S for p in s['pieces']), default=0)
        for s in self.S:
            for p in s['pieces']:
                f = dict(HN.flags(p))
                if not f.get('id') or f['id'] in seen: top += 1; f['id'] = top
                seen.add(f['id']); p[4:] = [f]
        self.top = top

    # ---- where things are
    def poly(self, p):
        k = (*p[:4],); g = self._laid.get(k)
        if g is None:
            if len(self._laid) > 5000: self._laid.clear()
            g = self._laid[k] = HN.put(self.P[p[0]], p)
        return g

    def find(self, ids):
        """the pieces of these names, all on one program -> (its place, their places on it)"""
        ids = ids if isinstance(ids, list) else [ids]; at = {}
        if not ids: raise No('name a piece')
        for n, s in enumerate(self.S):
            for i, p in enumerate(s['pieces']): at[p[4]['id']] = (n, i)
        for x in ids:
            if isinstance(x, bool) or x not in at: raise No(f'there is no piece {x!r}: the answer of the last call lists them')
        n = {at[x][0] for x in ids}
        if len(n) > 1: raise No('these pieces are on more than one program: say one program at a time')
        return n.pop(), [at[x][1] for x in dict.fromkeys(ids)]

    def program(self, n):
        if isinstance(n, bool) or not isinstance(n, int) or not 1 <= n <= len(self.S): raise No(f'there is no program {n!r}: they are 1 to {len(self.S)}')
        return n - 1

    def along(self, n, I, alone=False):
        """what moves with these: their group, and the pieces lying inside them"""
        s = self.S[n]['pieces']; I = set(I); G = {s[i][4].get('group') for i in I} - {None}
        I |= {i for i, p in enumerate(s) if p[4].get('group') in G and G}
        if not alone:
            big = [Polygon(self.poly(s[i]).exterior) for i in sorted(I)]
            I |= {i for i, p in enumerate(s) if i not in I and any(b.covers(self.poly(p).buffer(-0.1)) for b in big)}
        return sorted(I)

    def movable(self, n, I):
        held = [self.S[n]['pieces'][i][4]['id'] for i in I if self.S[n]['pieces'][i][4].get('lock')]
        if held: raise No(f'piece {held[0]} is locked: unlock it first')
        return I

    # ---- is it right
    def fault(self, n, I=None):
        """why the pieces I of program n (None: any) cannot stay where they are, None when they can"""
        s = self.S[n]; G = [self.poly(p) for p in s['pieces']]; I = range(len(G)) if I is None else I; e = (HN._edge_of(self.D, s) if s['edge'] <= self.D['edge'] else s['edge']) - HN.EDGE_TOL / 2; inner = box(e, e, self.L - e, self.H - e); name = lambda i: s['pieces'][i][4]['id']
        for i in I:
            if not inner.covers(G[i]): return f"piece {name(i)} would be nearer than {s['edge']:g} mm to the edge of the sheet"
        far = max(s['gap'], s['sep'], 2 * max((p['apart'] for p in self.D['parts']), default=0), 0.01); tree = shapely.STRtree(G)
        for i in I:
            for j in sorted(map(int, tree.query(G[i], predicate='dwithin', distance=far))):
                if j == i: continue
                if G[i].intersects(G[j]) and _deep(G[i].intersection(G[j])) > HN.SINK and not self._own(s, i, j): return f'piece {name(i)} would lie on piece {name(j)}'
                r = HN.room(s, s['pieces'][i], s['pieces'][j], self.D, HN._hosted(G[i], G[j]))
                if r and (d := G[i].distance(G[j])) < r - 0.05: return f'piece {name(i)} would be {d:.1f} mm from piece {name(j)}, {r:g} are asked for'
        return None

    def _own(self, s, i, j):
        """two pieces of an operator's program that nobody moved may enter each other by its hairline (NR40)"""
        o = next((o for o in self.D['sheets'] if s.get('program') and o.get('program') == s['program']), None)
        was = lambda p: o and any(q[0] == p[0] and max(abs(a - b) for a, b in zip(q[1:4], p[1:4])) < 1e-4 for q in o['pieces'])
        return bool(o) and was(s['pieces'][i]) and was(s['pieces'][j])

    def tray(self):
        """{row no: pieces that are on no sheet}"""
        got = collections.Counter()
        for s in self.S:
            for p in s['pieces']: got[self.D['parts'][p[0]]['no']] += s['runs']
        return {r['no']: r['qty'] - got[r['no']] for r in self.D['rows'] if r['qty'] != got[r['no']]}

    # ---- how far
    def reach(self, n, I, u):
        """how far the pieces I go together along (ux, uy) before they meet a piece or the edge"""
        from nest_ways import _fall, _segments                        # the door to the lab
        s = self.S[n]; th = math.atan2(-1, 0) - math.atan2(u[1], u[0]); c, k = math.cos(th), math.sin(th)       # the way becomes straight down
        if abs(c) < 1e-9 or abs(k) < 1e-9: c, k = round(c), round(k)
        turn = lambda g: shapely.transform(g, lambda q: np.column_stack([c * q[:, 0] - k * q[:, 1], k * q[:, 0] + c * q[:, 1]])); best = math.inf; e = s['edge']
        walls = box(e, e, self.L - e, self.H - e); G = [self.poly(p) for p in s['pieces']]; ins = set(I); inner = _segments(turn(walls), False)
        B = shapely.bounds(np.array(G, object)); X, Y = B[:, [0, 2, 2, 0]], B[:, [1, 1, 3, 3]]; on = X * u[0] + Y * u[1]; off = X * u[1] - Y * u[0]          # each box along the way and across it
        far = max(s['gap'], s['sep'], 2 * max((p['apart'] for p in self.D['parts']), default=0)) + 1; A = on.min(1), on.max(1), off.min(1), off.max(1)
        for i in I:
            a = turn(G[i]); sa = _segments(a); best = min(best, _fall(sa, inner))
            for j in map(int, np.argsort(A[0], kind='stable')):                    # the nearest first: only what stands in its way, and no farther than it goes
                if A[0][j] - A[1][i] - far > best: break
                if j in ins or A[1][j] < A[0][i] - far or A[2][j] > A[3][i] + far or A[3][j] < A[2][i] - far: continue
                g = G[j]
                hole = next((h for h in map(Polygon, g.interiors) if h.buffer(HELD).contains(Polygon(G[i].exterior))), None); r = HN.room(s, s['pieces'][i], s['pieces'][j], self.D, hole is not None)
                if hole is not None: b = _segments(turn(max(shapely.get_parts(hole.buffer(-r, join_style='mitre')), key=lambda x: x.area) if r else hole), False)
                else: b = _segments(turn(g.buffer(r, quad_segs=16) if r else g))
                best = min(best, _fall(sa, b))
                for h in a.interiors:                                      # a piece standing in a hole of what moves
                    if Polygon(h).buffer(HELD).contains(turn(Polygon(g.exterior))): best = min(best, _fall(_segments(Polygon(h), False), _segments(turn(g.buffer(r) if r else g))))
        return max(0.0, best) if best < math.inf else 0.0

    def shift(self, n, I, dx, dy):
        for i in I: p = self.S[n]['pieces'][i]; p[1] = round(p[1] + dx, 6); p[2] = round(p[2] + dy, 6)

    def bounds(self, n, I): return shapely.total_bounds(np.array([self.poly(self.S[n]['pieces'][i]) for i in I], object))

    # ---- the ops
    def do(self, op):
        """one op {op: name, ...} -> what was done, in words. No: nothing was done"""
        name = op.get('op') if isinstance(op, dict) else None; f = getattr(self, 'op_' + str(name), None)
        if f is None: raise No(f'there is no op {name!r}: ' + ', '.join(sorted(x[3:] for x in dir(self) if x.startswith('op_'))))
        kept = copy.deepcopy(self.S), self.top
        try:
            said = f(op); self.S = [s for s in self.S if s['pieces'] or s.get('new')]
            return said
        except (No, HN.Fault) as e: self.S, self.top = kept; raise No(f'{name}: {e}')
        except (KeyError, TypeError, ValueError, AttributeError) as e: self.S, self.top = kept; raise No(f'{name}: {e} is missing or not as it should be')

    def _picked(self, op, alone=None):
        n, I = self.find(op['ids'] if 'ids' in op else op['id'])
        return n, self.movable(n, self.along(n, I, op.get('alone') if alone is None else alone))

    def _stand(self, n, I, why=''):
        f = self.fault(n, I)
        if f: raise No(f + why)

    def op_move(self, op):
        """{id | ids, by: [dx, dy] | to: [x, y] (the left upper corner of their box), near: true = the nearest free place when that one is taken, alone}"""
        n, I = self._picked(op)
        if 'to' in op: b = self.bounds(n, I); dx, dy = _pair(op['to'], 'to'); dx, dy = dx - b[0], dy - b[1]
        else: dx, dy = _pair(op['by'], 'by')
        self.shift(n, I, dx, dy); f = self.fault(n, I)
        if f and not op.get('near'): raise No(f + ' (near: true lays it at the nearest free place)')
        if f: v = self.home(n, I); self.shift(n, I, *v); dx += v[0]; dy += v[1]
        return f'moved {len(I)} piece{_s(I)} by {dx:.1f}, {dy:.1f}' + (' (the nearest free place)' if f else '')

    def _ground(self, n, I):
        """a quick `can the pieces I stand there, moved by (dx, dy)?`: what does not move is read once"""
        s = self.S[n]; P = s['pieces']; ins = set(I); rest = [j for j in range(len(P)) if j not in ins]; R = [self.poly(P[j]) for j in rest]; mine = [(P[i], self.poly(P[i])) for i in I]; e = s['edge'] - HN.EDGE_TOL / 2
        b = self.bounds(n, I); far = max(s['gap'], s['sep'], 2 * max((p['apart'] for p in self.D['parts']), default=0), 0.01); tree = shapely.STRtree(R)

        def ok(dx, dy):
            if b[0] + dx < e or b[1] + dy < e or b[2] + dx > self.L - e or b[3] + dy > self.H - e: return False
            for p, g in mine:
                g = affinity.translate(g, dx, dy)
                for k in tree.query(g, predicate='dwithin', distance=far):
                    if g.intersects(R[k]) and _deep(g.intersection(R[k])) > HN.SINK: return False
                    r = HN.room(s, p, P[rest[k]], self.D, HN._hosted(g, R[k]))
                    if r and g.distance(R[k]) < r - 0.05: return False
            return True
        return ok

    def home(self, n, I):
        """the smallest way from where the pieces I are to a place where they can stand: against what is near"""
        ok = self._ground(n, I); keep = copy.deepcopy(self.S[n]['pieces'])
        for r in [4 + 6 * k for k in range(10)] + [64 + 22 * k for k in range(40)]:
            best = None
            for a in range(24):
                u = math.cos(a * math.pi / 12), math.sin(a * math.pi / 12)
                if not ok(r * u[0], r * u[1]): continue
                lo, hi = 0.0, float(r)                                     # back towards where it was, as near as it can stand
                while hi - lo > 0.05:
                    m = (lo + hi) / 2
                    if ok(m * u[0], m * u[1]): hi = m
                    else: lo = m
                if best is None or hi < best[0] - 1e-6: best = (hi, u)
            if best:
                w, u = best; self.shift(n, I, w * u[0], w * u[1]); d = min(self.reach(n, I, (-u[0], -u[1])), 0.1); go = ((w - d) * u[0], (w - d) * u[1]); self.S[n]['pieces'][:] = copy.deepcopy(keep)
                for v in (go, (w * u[0], w * u[1])):
                    self.shift(n, I, *v); f = self.fault(n, I); self.S[n]['pieces'][:] = copy.deepcopy(keep)
                    if not f: return v
        raise No('there is no free place near it on this sheet')

    def op_turn(self, op):
        """{id | ids, by: degrees | to: angle, near}: round the middle of what is picked, as the screen turns"""
        n, I = self._picked(op); s = self.S[n]['pieces']; k = self.find(op['ids'] if 'ids' in op else op['id'])[1][0]
        d = HN._num(op['by'], -3600, 3600, 'by') if 'by' in op else HN._num(op['to'], -3600, 3600, 'to') - s[k][3]; b = self.bounds(n, I); c = (b[0] + b[2]) / 2, (b[1] + b[3]) / 2
        for i in I: s[i][1:4] = _turned(s[i], d, c)
        if (f := self.fault(n, I)):
            if not op.get('near'): raise No(f + ' (near: true lays it at the nearest free place)')
            self.shift(n, I, *self.home(n, I))
        return f'turned {len(I)} piece{_s(I)} by {d:g} degrees' + (' and laid at the nearest free place' if f else '')

    def op_push(self, op):
        """{id | ids, way: left | right | up | down | an angle in degrees (0 = right, 90 = down), mm: no farther}: until it touches"""
        n, I = self._picked(op); u = self._way(op['way']); d = self.reach(n, I, u); d = min(d, HN._num(op['mm'], 0, 1e4, 'mm')) if 'mm' in op else d
        if d < 0.005: return 'it touches already: nothing moved'
        self.shift(n, I, d * u[0], d * u[1]); self._stand(n, I)
        return f'pushed {len(I)} piece{_s(I)} {d:.1f} mm'

    def _way(self, w):
        if w in WAYS: return WAYS[w]
        if isinstance(w, str): raise No(f'the way is one of {", ".join(WAYS)} or an angle')
        a = math.radians(HN._num(w, -360, 360, 'way')); return math.cos(a), math.sin(a)

    def op_against(self, op):
        """{id | ids, to: piece, side: left | right | above | below of it, align: top | middle | bottom | left | right (default: top / left), off: mm along}: laid
        against another piece, touching it (or at the room they keep). It may come from another program"""
        n, I = self._picked(op); m, J = self.find(op['to']); side = op['side']; al = op.get('align') or ('top' if side in ('left', 'right') else 'left')
        if side not in ('left', 'right', 'above', 'below') or al not in ALIGN: raise No('side is left, right, above or below; align is top, middle, bottom, left or right')
        if m != n: raise No('they are on two programs: use program first')
        if J[0] in I: raise No('a piece cannot lie against itself')
        b, t = self.bounds(n, I), self.bounds(n, J); off = HN._num(op.get('off', 0), -1e4, 1e4, 'off')
        lie = lambda lo, hi: (t[lo] + t[hi]) / 2 - (b[lo] + b[hi]) / 2 if al == 'middle' else t[hi] - b[hi] if al in ('bottom', 'right') else t[lo] - b[lo]
        if side in ('left', 'right'): dy = lie(1, 3) + off; dx = t[2] - b[0] if side == 'right' else t[0] - b[2]; u = (-1, 0) if side == 'right' else (1, 0)
        else: dx = lie(0, 2) + off; dy = t[3] - b[1] if side == 'below' else t[1] - b[3]; u = (0, -1) if side == 'below' else (0, 1)
        far = 30.0; self.shift(n, I, dx - far * u[0], dy - far * u[1]); d = self._meet(n, I, J[0], u); self.shift(n, I, d * u[0], d * u[1]); self._stand(n, I)
        return f"laid {side} of piece {op['to']}"

    def _meet(self, n, I, j, u):
        """how far the pieces I go along u until they meet piece j (whatever else is in the way)"""
        s = self.S[n]; keep = s['pieces']; two = [keep[i] for i in I] + [keep[j]]; e = s['edge']; s['pieces'] = two; s['edge'] = -5000.0
        try: return self.reach(n, range(len(I)), u)
        finally: s['pieces'], s['edge'] = keep, e

    def op_fit(self, op):
        """{id, to: piece (none: the best one near)}: turned and laid so that a long side of it lies on a long side of the other"""
        n, I = self.find(op['id']); I = self.movable(n, self.along(n, I)); s = self.S[n]['pieces']; k = self.find(op['id'])[1][0]; J = self.find(op['to'])[1] if 'to' in op else [j for j in range(len(s)) if j not in I]
        if 'to' in op and (self.find(op['to'])[0] != n or J[0] in I): raise No('they are not two pieces of one program')
        A = _sides(self.poly(s[k])); b = self.bounds(n, [k]); c = np.array([(b[0] + b[2]) / 2, (b[1] + b[3]) / 2]); tries = []; keep = copy.deepcopy(s)
        for j in J:
            r = HN.room(self.S[n], s[k], s[j], self.D)
            for (q, w, lq) in _sides(self.poly(s[j])):
                for (p, v, lp) in A:
                    th = math.degrees(math.atan2(-w[1], -w[0]) - math.atan2(v[1], v[0])) % 360; a = (s[k][3] + th) % 360; near = round(a / 90) * 90
                    if abs(a - near) < 0.02: th += near - a
                    out = np.array([w[1], -w[0]]) * (r + 0.0)
                    for mine, theirs in ((p, q + w * lq), (p + v * lp, q)):
                        g = [_turned(s[i], th, c) for i in I]; at = _spin(mine, th, c); d = theirs + out - at; dist = float(np.hypot(*(_spin(c, th, c) + d - c)))
                        slant = abs(w[0]) > 1e-3 and abs(w[1]) > 1e-3; tries.append((-(min(lp, lq) * (1.6 if slant else 1) + (60 if abs(lp - lq) < 1 else 0) - dist * 0.25), [[x + d[0], y + d[1], t] for x, y, t in g]))
        for _, g in sorted(tries, key=lambda t: t[0])[:400]:
            for i, v in zip(I, g): s[i][1:4] = [round(v[0], 6), round(v[1], 6), v[2] % 360]
            if not self.fault(n, I): return f'turned to {s[k][3]:.1f} degrees, side on side'
            s[:] = copy.deepcopy(keep)
        raise No('no side of it fits on a side there')

    def op_swap(self, op):
        """{a: piece, b: piece}: they change places (programs too)"""
        (n, I), (m, J) = self.find(op['a']), self.find(op['b'])
        if self.S[n]['runs'] != self.S[m]['runs'] and self.D['parts'][self.S[n]['pieces'][I[0]][0]]['no'] != self.D['parts'][self.S[m]['pieces'][J[0]][0]]['no']: raise No('their programs are cut a different number of times: the count would change')
        self.movable(n, I); self.movable(m, J); a, b = self.S[n]['pieces'][I[0]], self.S[m]['pieces'][J[0]]
        A, B = self.poly(a).bounds, self.poly(b).bounds; d = [(B[k] + B[k + 2] - A[k] - A[k + 2]) / 2 for k in (0, 1)]
        a[1] += d[0]; a[2] += d[1]; b[1] -= d[0]; b[2] -= d[1]
        self.S[n]['pieces'][I[0]], self.S[m]['pieces'][J[0]] = b, a
        for x, y in ((m, J[0]), (n, I[0])):
            if self.fault(x, [y]): self.shift(x, [y], *self.home(x, [y]))
        return 'they changed places'

    def _flag(self, op, name, on):
        n, I = self.find(op['ids'] if 'ids' in op else op['id'])
        for i in I:
            f = self.S[n]['pieces'][i][4]
            if on: f[name] = on
            else: f.pop(name, None)
        return n, I

    def op_lock(self, op):
        """{id | ids}: no help and no push moves it"""
        self._flag(op, 'lock', 1); return 'locked'

    def op_unlock(self, op):
        """{id | ids}"""
        self._flag(op, 'lock', 0); return 'unlocked'

    def op_group(self, op):
        """{ids}: they move together from now on"""
        n, I = self.find(op['ids'])
        if len(I) < 2: raise No('a group is two pieces or more')
        self.top += 1; self._flag(op, 'group', self.top); return f'{len(I)} pieces move together'

    def op_ungroup(self, op):
        """{id | ids}"""
        n, I = self.find(op['ids'] if 'ids' in op else op['id']); I = self.along(n, I, True)
        for i in I: self.S[n]['pieces'][i][4].pop('group', None)
        return 'the group is open'

    def op_apart(self, op):
        """{id | ids}: a cut of its own all round, `sep` mm from the others"""
        n, I = self.find(op['ids'] if 'ids' in op else op['id']); self.movable(n, I)
        for i in I: f = self.S[n]['pieces'][i][4]; f['apart'] = 1; f.pop('set', None)
        for i in I:
            if self.fault(n, [i]): self.shift(n, [i], *self.home(n, [i]))
        return f"set {self.S[n]['sep']:g} mm apart"

    def op_share(self, op):
        """{ids}: one cut for these pieces, whatever the gap of the program (lay them against each other after it)"""
        n, I = self.find(op['ids']); self.top += 1
        for i in I: f = self.S[n]['pieces'][i][4]; f.pop('apart', None); f.update(dict(set=self.top) if len(I) > 1 else {})
        return 'they may share a cut'

    def op_off(self, op):
        """{id | ids}: taken off the sheet; every run of the program loses it"""
        n, I = self.find(op['ids'] if 'ids' in op else op['id']); self.movable(n, I); I = set(I); s = self.S[n]; s['pieces'] = [p for i, p in enumerate(s['pieces']) if i not in I]
        if not s['pieces']: s['new'] = 1
        return f"{len(I) * s['runs']} piece{'s' if len(I) * s['runs'] > 1 else ''} taken off ({s['runs']} runs)"

    def _shape(self, no):
        k = next((k for k, p in enumerate(self.D['parts']) if p['no'] == no), None)
        if k is None: raise No(f'there is no part #{no} in this block')
        return k

    def op_put(self, op):
        """{part: its #, program, at: [x, y] (box corner; none: where it fits best), angle, near}: one piece that is on no sheet"""
        n = self.program(op['program']); s = self.S[n]; no = op['part']; k = self._shape(no); have = self.tray().get(no, 0)
        if have < s['runs']: raise No(f"program {n + 1} is cut {s['runs']} times and only {max(have, 0)} of #{no} are off the sheets")
        if 'at' not in op:
            if not self._lay(n, {k: 1}, None): raise No(f'#{no} finds no place on program {n + 1}')
            return f'#{no} laid on program {n + 1}'
        self.top += 1; p = [k, 0.0, 0.0, HN._num(op.get('angle', 0), -3600, 3600, 'angle') % 360, dict(id=self.top)]; x, y = _pair(op['at'], 'at'); b = self.poly(p).bounds; p[1:3] = [x - b[0], y - b[1]]
        s['pieces'].append(p); I = [len(s['pieces']) - 1]
        if (f := self.fault(n, I)):
            if not op.get('near'): raise No(f + ' (near: true lays it at the nearest free place)')
            self.shift(n, I, *self.home(n, I))
        s.pop('new', None); return f'#{no} laid on program {n + 1} as piece {self.top}'

    def op_program(self, op):
        """{id | ids, program}: to another program, laid where they fit; what the other runs leave over stays off the sheets"""
        n, I = self._picked(op); m = self.program(op['program'])
        if m == n: raise No('they are on that program')
        s, t = self.S[n], self.S[m]; G = [s['pieces'][i] for i in I]; s['pieces'] = [p for i, p in enumerate(s['pieces']) if i not in set(I)]
        if not s['pieces']: s['new'] = 1
        have, want = self.tray(), collections.Counter(p[0] for p in G); can = {k: min(c, max(have.get(self.D['parts'][k]['no'], 0), 0) // t['runs']) for k, c in want.items()}; can = {k: c for k, c in can.items() if c}
        got = self._lay(m, can, None) if can else 0
        if not got: raise No(f'none of them finds a place on program {m + 1}' if can else f"program {m + 1} is cut {t['runs']} times: there are not enough pieces for every run")
        s.pop('new', None) if s['pieces'] else None
        return f'{got} of {len(G)} laid on program {m + 1}'

    def _lay(self, n, want, area, new=0):
        """pieces {shape: n} laid on program n round what stands, by the engine; new: how many empty sheets more may be used -> how many"""
        s = self.S[n]; J = dict(doc=None, D=self.D, sheet=dict(s, pieces=s['pieces']), want={str(k): c for k, c in want.items()}, area=area, sheets=new); r = HN.lay(J); got = 0
        for i, pcs in enumerate(r['sheets']):
            t = s if i == 0 else dict(runs=1, gap=s['gap'], sep=s['sep'], edge=s['edge'], least=s['least'], most=s['most'], pieces=[])
            for p in pcs: self.top += 1; t['pieces'].append([*p, dict(id=self.top)]); got += 1
            if i: self.S.append(t)
            t.pop('new', None) if t['pieces'] else None
            self._close(n if i == 0 else len(self.S) - 1, len(pcs))
        return got

    def _close(self, n, last):
        """the last pieces of program n that stand a hair from a neighbour go against it, so the two share one cut"""
        s = self.S[n]['pieces']
        for k in range(len(s) - last, len(s)):
            for u in ((-1, 0), (0, -1), (1, 0), (0, 1)):
                d = self.reach(n, [k], u)
                if 0.005 < d <= CLOSE:
                    was = s[k][1:3]; self.shift(n, [k], d * u[0], d * u[1])
                    if self.fault(n, [k]): s[k][1:3] = was

    def op_fill(self, op):
        """{program, area: [x0, y0, x1, y1] | at: [x, y] = the free place round that point (none: the whole sheet), parts: {#: n} (none: all that is off the sheets)}: pieces off the sheets into a free place"""
        n = self.program(op['program']); s = self.S[n]; have = {no: c // s['runs'] for no, c in self.tray().items() if c >= s['runs']}
        if op.get('parts'): have = {int(k): min(int(HN._num(c, 1, HN.MAX_PIECES, 'parts')), have.get(int(k), 0)) for k, c in op['parts'].items()}; have = {k: c for k, c in have.items() if c}
        if not have: raise No('no piece is off the sheets for every run of this program')
        a = [HN._num(v, -1e4, 1e4, 'area') for v in op['area']] if op.get('area') else self._pocket(n, _pair(op['at'], 'at')) if op.get('at') else None
        got = self._lay(n, {self._shape(no): c for no, c in have.items()}, a)
        if not got: raise No('nothing fits there')
        return f'{got} piece{"s" if got > 1 else ""} laid on program {n + 1}'

    def _pocket(self, n, at):
        """the free place round a point: as far as the first line to the left, up, right and down of it"""
        G = [self.poly(p) for p in self.S[n]['pieces']]; c = shapely.Point(at); z = [0.0, 0.0, self.L, self.H]
        if any(g.contains(c) for g in G): raise No('there is a piece at that point')
        rings = shapely.union_all([g.boundary for g in G]) if G else shapely.LineString(); x, y = at
        for i, (dx, dy) in enumerate(((-1, 0), (0, -1), (1, 0), (0, 1))):
            hit = shapely.LineString([at, (x + dx * 1e5, y + dy * 1e5)]).intersection(rings)
            if not hit.is_empty: q = shapely.get_coordinates(hit)[:, i % 2]; z[i] = max(z[i], q.max()) if i < 2 else min(z[i], q.min())
        return z

    def op_row(self, op):
        """{id, across: n, down: m (1), facing: true = every second one turned round}: pieces like it laid beside it in rows, touching. The nearest of its program
        that are not locked, then those off the sheets"""
        n, I = self.find(op['id']); self.movable(n, I); s = self.S[n]; q = s['pieces'][I[0]]; a, d = (int(HN._num(op.get(k, 1), 1, 200, k)) for k in ('across', 'down')); no = self.D['parts'][q[0]]['no']
        if a * d < 2: raise No('a row is two pieces or more: across or down')
        c = lambda p: np.array(shapely.get_coordinates(self.poly(p).centroid)[0]); m = c(q); free = lambda p: p is not q and self.D['parts'][p[0]]['no'] == no and not (set(p[4]) & {'lock', 'group'})
        like = sorted((p for p in s['pieces'] if free(p)), key=lambda p: (round(float(np.hypot(*(c(p) - m))), 3), p[4]['id'])); more = max(self.tray().get(no, 0), 0) // s['runs']; N = min(a * d, 1 + len(like) + more)
        if N < 2: raise No('there is no other piece like it here or off the sheets')
        use = [q] + like[:N - 1]; made = []; far = 4000.0; first = prev = None
        for k in range(N):
            j, i = divmod(k, a); th = (q[3] + (180 if op.get('facing') and (i + j) % 2 else 0)) % 360; p = [q[0], 0.0, 0.0, th, dict(q[4]) if not k else dict(id=0)]; b = self.poly(p).bounds
            if not k: p[1:3] = q[1:3]
            else:
                f = self.poly(first if not i else prev).bounds; p[1:3] = [f[0] - b[0], f[1] + far - b[1]] if not i else [f[0] + far - b[0], f[1] - b[1]]
                t = self._alone(n, [*(made if not i else made[j * a:]), p]); go = t.reach(0, [len(t.S[0]['pieces']) - 1], (0, -1) if not i else (-1, 0)); p[1 if i else 2] = round(p[1 if i else 2] - go, 6)
            made.append(p); prev = p; first = p if not i else first
        used = {id(p) for p in use}; stay = [p for p in s['pieces'] if id(p) not in used]; ok = []
        for p in made:                                                  # as far as there is room, one after another
            s['pieces'] = stay + ok + [p]
            if not self.fault(n, [len(s['pieces']) - 1]): ok.append(p)
        if len(ok) < 2: raise No('there is no room for a row here: move the piece to a wider place')
        for i, p in enumerate(ok):
            if i < len(use): p[4] = dict(use[i][4])
            else: self.top += 1; p[4] = dict(id=self.top)
        s['pieces'] = stay + ok
        for p in use[len(ok):]:
            s['pieces'].append(p); k = [len(s['pieces']) - 1]
            if self.fault(n, k): self.shift(n, k, *self.home(n, k))
        return f'{len(ok)} pieces side by side' + (f', there is no room for {a * d - len(ok)} more' if len(ok) < N else f', there are no more of them' if N < a * d else '')

    def _alone(self, n, pieces):
        """a board with these pieces only and no edge, by the rules of program n"""
        b = copy.copy(self); b.S = [dict(self.S[n], pieces=pieces, edge=-2e4)]
        return b

    def op_finish(self, op):
        """{new: how many sheets more may be used (0)}: every piece that is off the sheets into the free places of all programs, then on new sheets"""
        T = {no: c for no, c in self.tray().items() if c > 0}; all_ = sum(T.values())
        if not all_: return 'every piece is on a sheet'
        for n in sorted(range(len(self.S)), key=lambda n: -self.S[n]['runs']):
            have = {self._shape(no): c // self.S[n]['runs'] for no, c in self.tray().items() if c >= self.S[n]['runs']}
            if have: self._lay(n, have, None)
        new = int(HN._num(op.get('new', 0), 0, 50, 'new')); T = {no: c for no, c in self.tray().items() if c > 0}
        if T and new:
            self.S.append(dict(runs=1, gap=min(s['gap'] for s in self.S), sep=self.S[0]['sep'], edge=max(s['edge'] for s in self.S), least=0.0, most=0, pieces=[], new=1)); self._lay(len(self.S) - 1, {self._shape(no): c for no, c in T.items()}, None, new - 1); self.S = _same_together([s for s in self.S if s['pieces']])
        left = sum(c for c in self.tray().values() if c > 0)
        if left == all_: raise No(f'none of the {all_} pieces off the sheets finds a place' + ('' if new else ' (new: 1 allows one sheet more)'))
        return f'{all_ - left} of {all_} pieces laid' + (f', {left} still off the sheets' if left else '')

    def op_press(self, op):
        """{program, way: left (default) | right | up | down}: all its pieces pushed together to that end; locked ones stay"""
        if not self.S[self.program(op['program'])]['pieces']: raise No('nothing lies on this program yet')
        n = self.program(op['program']); s = self.S[n]['pieces']; w = op.get('way') or 'left'; u = self._way(w); v = (0, -1) if u[0] else (-1, 0); before = self.bounds(n, range(len(s))); units, seen = [], set()
        for i in range(len(s)):
            if i in seen: continue
            G = self.along(n, [i]); G = G if not any(s[j][4].get('group') or j < i for j in G) else self.along(n, G); seen |= set(G); units.append(G)
        units = [G for G in _merged(units) if not any(s[i][4].get('lock') for i in G)]; keep = copy.deepcopy(s); far = 0.0
        for _ in range(12):
            went = 0.0
            for way in (u, v):
                for G in sorted(units, key=lambda G: -max(np.dot(way, c) for i in G for c in _corners(self.poly(s[i])))):
                    d = self.reach(n, G, way)
                    if d > 0.01: self.shift(n, G, d * way[0], d * way[1]); went += d
            far += went
            if went < 0.05: break
        if self.fault(n): s[:] = keep; raise No('they could not be pressed without a fault: nothing moved')
        after = self.bounds(n, range(len(s))); k = 0 if u[0] else 1; b, a = ((before[k], after[k]) if u[k] > 0 else (before[k + 2], after[k + 2]))
        return f'pressed together: the pieces end at {a:.0f} mm, {b:.0f} before'

    def op_rules(self, op):
        """{program (none: all), gap: mm between pieces, common: true = one cut for both (gap 0), sep: room round a piece set apart, edge: mm, least: the shortest cut
        two pieces may share, most: pieces on one cut}"""
        S = [self.S[self.program(op['program'])]] if op.get('program') else self.S; new = {}
        if op.get('common') is True: new['gap'] = 0.0
        if op.get('common') is False: new['gap'] = 5.0
        for k in ('gap', 'sep', 'edge', 'least', 'most'):
            if k in op: new[k] = op[k]
        if not new: raise No('nothing to set: gap, common, sep, edge, least or most')
        for s in S:
            x = HN.clean(self.D, [dict(s, **new)])[0]; s.update({k: x[k] for k in ('gap', 'sep', 'edge', 'least', 'most')})
        bad = [n + 1 for n, s in enumerate(self.S) if any(s is t for t in S) and self.fault(n)]
        return 'set: ' + ', '.join(f'{k} {v:g}' for k, v in new.items()) + (f". The pieces of program {', '.join(map(str, bad))} are nearer than that: spread lays them out" if bad else '')

    def op_spread(self, op):
        """{program}: its pieces moved apart until each has the room the program asks for, in the order they lie. When some find none
        nothing is moved, unless off: true, which takes those off the sheet"""
        n = self.program(op['program']); s = self.S[n]; was = copy.deepcopy(s['pieces']); best = None
        if not self.fault(n): return 'every piece has its room already'
        began = time.monotonic()
        for pressed in (False, True):                                    # as they lie, then from the upper left corner: what is free on the other side is used too
            s['pieces'] = copy.deepcopy(was)
            if pressed:
                gap = {k: s[k] for k in ('gap', 'sep')}; s.update(gap=0.0, sep=0.0)
                try: self.op_press(dict(program=n + 1))
                except No: continue
                finally: s.update(gap)
            start = s['pieces']
            for first in (0, 1):                                         # along the sheet, across it
                s['pieces'] = copy.deepcopy(start); off = self._spread(n, first)
                if best is None or off < best[0]: best = off, s['pieces']
                if not off or time.monotonic() - began > 8: break
            if not best[0] or time.monotonic() - began > 8: break
        off, s['pieces'] = best
        if off and not op.get('off'): raise No(f"{off} of {len(was)} pieces find no place on program {n + 1} with that room (off: true takes them off the sheet)")
        return f"{len(s['pieces'])} pieces have their room" + (f', {off} found no place and are off the sheet' if off else '')

    def _spread(self, n, first):
        """one piece after another, those with the least x (first: y) before the others, each at the nearest place with room -> how many found none"""
        s = self.S[n]; P = s['pieces']; units = _merged([self.along(n, [i]) for i in range(len(P))]); lock = [G for G in units if any(P[i][4].get('lock') for i in G)]; off = 0; stay = [P[i] for G in lock for i in G]
        for G in sorted((G for G in units if G not in lock), key=lambda G: (lambda b: (b[first], b[1 - first]))(self.bounds(n, G))):
            big = max(G, key=lambda i: self.D['parts'][P[i][0]]['area']); s['pieces'] = P; outer = [i for i in self.along(n, [big], True) if i in G]; went = (0.0, 0.0)
            for I in (outer, *([i] for i in G if i not in outer)):          # what lies in a window goes with its frame, then finds its own room there
                mine = [P[i] for i in I]; s['pieces'] = stay + mine; J = list(range(len(stay), len(s['pieces'])))
                if I is not outer: self.shift(n, J, *went)
                if self.fault(n, J):
                    try: v = self.home(n, J)
                    except No: s['pieces'] = stay; off += len(mine); continue
                    self.shift(n, J, *v)
                    if I is outer: went = v
                stay = s['pieces']
        s['pieces'] = stay
        return off

    def op_split(self, op):
        """{program, runs}: that many of its runs become a program of their own, the last one, to be changed alone: the others keep their numbers (page Today knows a cut by them)"""
        n = self.program(op['program']); s = self.S[n]; r = int(HN._num(op['runs'], 1, 1e6, 'runs'))
        if r >= s['runs']: raise No(f"program {n + 1} is cut {s['runs']} times: split off fewer than that")
        t = copy.deepcopy(s); s['runs'] -= r; t['runs'] = r
        for p in t['pieces']: self.top += 1; p[4]['id'] = self.top
        self.S.append(t); return f"program {n + 1} is cut {s['runs']} times, the new program {len(self.S)} {r}"

    def op_runs(self, op):
        """{program, runs}: how often it is cut; the pieces of the runs taken away go off the sheets"""
        n = self.program(op['program']); r = int(HN._num(op['runs'], 1, HN.MAX_RUNS, 'runs')); self.S[n]['runs'] = r
        over = [no for no, c in self.tray().items() if c < 0]
        if over: raise No(f'#{over[0]} would be cut more often than it is asked for')
        return f'program {n + 1} is cut {r} times'

    def op_new(self, op):
        """{runs}: an empty sheet"""
        self.S.append(dict(runs=int(HN._num(op.get('runs', 1), 1, HN.MAX_RUNS, 'runs')), gap=min((s['gap'] for s in self.S), default=0.0), sep=5.0, edge=self.D['edge'], least=0.0, most=0, pieces=[], new=1)); return f'program {len(self.S)} is a new empty sheet'

    def op_drop(self, op):
        """{program}: the whole program away, its pieces off the sheets"""
        n = self.program(op['program']); self.movable(n, range(len(self.S[n]['pieces']))); c = len(self.S[n]['pieces']) * self.S[n]['runs']
        if len(self.S) > 1: del self.S[n]
        else: self.S[n].update(pieces=[], new=1)
        return f'{c} pieces are off the sheets'

    def op_measure(self, op):
        """{a: piece | [x, y], b: piece | [x, y] | 'edge'}: mm between them"""
        g = lambda v: shapely.Point(_pair(v, 'a point')) if isinstance(v, list) else self.poly(self.S[self.find(v)[0]]['pieces'][self.find(v)[1][0]])
        if op['b'] == 'edge': b = g(op['a']).bounds; return f'to the edges: left {b[0]:.1f}, top {b[1]:.1f}, right {self.L - b[2]:.1f}, bottom {self.H - b[3]:.1f} mm'
        if not isinstance(op['a'], list) and not isinstance(op['b'], list) and self.find(op['a'])[0] != self.find(op['b'])[0]: raise No('they are on two programs')
        return f"{g(op['a']).distance(g(op['b'])):.2f} mm"

    # ---- what a caller sees
    def view(self, only=None):
        """the programs as a caller reads them: every piece with its name, its part and its box"""
        row = {r['no']: r for r in self.D['rows']}; out = []
        for n, s in enumerate(self.S, 1):
            x = dict(program=n, runs=s['runs'], gap=s['gap'], sep=s['sep'], edge=s['edge'], least=s['least'], most=s['most'], count=len(s['pieces']))
            if s['pieces']: b = self.bounds(n - 1, range(len(s['pieces']))); x.update(clean_end_mm=round(self.L - b[2]), use_pct=round(100 * sum(self.D['parts'][p[0]]['area'] for p in s['pieces']) / (self.L * self.H), 1), fault=self.fault(n - 1)); x['wrong'] = [p[4]['id'] for i, p in enumerate(s['pieces']) if self.fault(n - 1, [i])] if x['fault'] else []
            if only is None or n in only:
                x['pieces'] = []
                for p in s['pieces']:
                    b = self.poly(p).bounds; no = self.D['parts'][p[0]]['no']
                    x['pieces'].append(dict(id=p[4]['id'], no=no, part=row[no]['part'], x=round(b[0], 1), y=round(b[1], 1), w=round(b[2] - b[0], 1), h=round(b[3] - b[1], 1), angle=round(p[3], 2), **{k: p[4][k] for k in ('lock', 'group', 'set', 'apart') if p[4].get(k)}))
            out.append(x)
        return out


def _s(I): return 's' if len(I) > 1 else ''


def _pair(v, name):
    if not isinstance(v, (list, tuple)) or len(v) != 2: raise No(f'{name} is [x, y] in mm')
    return HN._num(v[0], -1e4, 1e4, name), HN._num(v[1], -1e4, 1e4, name)


def _deep(x):
    """how deep a common area is: the short side of the box round it"""
    if x.area < 1e-9: return 0.0
    q = shapely.get_coordinates(shapely.minimum_rotated_rectangle(shapely.convex_hull(x)))
    return float(min(np.hypot(*(q[1] - q[0])), np.hypot(*(q[2] - q[1])))) if len(q) > 3 else 0.0


def _spin(p, d, c):
    a = math.radians(d % 360); k, s = {0: (1, 0), 90: (0, 1), 180: (-1, 0), 270: (0, -1)}.get(d % 360) or (math.cos(a), math.sin(a)); x, y = p[0] - c[0], p[1] - c[1]
    return np.array([k * x - s * y + c[0], s * x + k * y + c[1]])


def _turned(p, d, c): x, y = _spin((p[1], p[2]), d, c); return [round(float(x), 6), round(float(y), 6), round((p[3] + d) % 360, 6)]


def _corners(g): return shapely.get_coordinates(g.envelope)


def _sides(g, least=20.0):
    """the long straight sides of a shape: (start, direction, length), the material on the left"""
    q = shapely.get_coordinates(shapely.orient_polygons(Polygon(g.exterior))); v = q[1:] - q[:-1]; l = np.hypot(*v.T)
    return [(q[i], v[i] / l[i], float(l[i])) for i in np.flatnonzero(l > least)]


def _merged(units):
    """sets that share a piece become one"""
    out = []
    for G in map(set, units):
        for o in [o for o in out if o & G]: G |= o; out.remove(o)
        out.append(G)
    return [sorted(G) for G in out]


def _same_together(S):
    """two programs with the very same places become one that is cut more often"""
    out, at = [], {}
    for s in S:
        k = repr((sorted((p[0], round(p[1], 3), round(p[2], 3), round(p[3], 3)) for p in s['pieces']), s['gap'], s['sep'], s['edge'])) if not any(set(p[4]) - {'id'} for p in s['pieces']) else object()
        if k in at: out[at[k]]['runs'] += s['runs']
        else: at[k] = len(out); out.append(s)
    return out


def run(D, sheets, ops, whole=False):
    """the ops one after another -> (Board, [{op, ok, said}]); at the first that cannot be done the rest is left (whole: and those before it are taken back)"""
    if not isinstance(ops, list) or not 1 <= len(ops) <= MAX_OPS: raise HN.Fault(f'ops: a list of 1 to {MAX_OPS}')
    B = Board(D, sheets); out = []
    for op in ops:
        try: out.append(dict(op=op.get('op') if isinstance(op, dict) else None, ok=True, said=B.do(op)))
        except No as e:
            out.append(dict(op=op.get('op') if isinstance(op, dict) else None, ok=False, said=str(e)))
            if whole: B = Board(D, sheets); [x.update(ok=False) for x in out]
            break
    return B, out
