// The geometry of the sheet a person works on (D253): only what the hand needs while a piece is moving. It says where a piece would snap and
// whether it would lie on another one; the server judges every change with the engine's own check (hand_ops.py), and its answer is what stands.
// X runs along the sheet to the right, Y downward, mm; an angle is SVG's rotate(a); rings run so that the material is on the left of each side.

export type Point = [number, number];
export type Ring = Point[];
export interface Part { no: number; out: Ring; holes: Ring[]; circles: [number, number, number][]; area: number; apart: number; label: [number, number, number] }
export interface Flags { id: number; lock?: 1; group?: number; set?: number; apart?: 1 }
/** A piece on a sheet: its shape, its place, its angle, and what a person said of it. */
export type Piece = [part: number, x: number, y: number, angle: number, flags: Flags];
export interface Rules { gap: number; sep: number; edge: number }
export interface Plate { W: number; H: number }
type Box = [number, number, number, number];
interface Side { x1: number; y1: number; x2: number; y2: number; l: number; tx: number; ty: number; nx: number; ny: number }
interface Shape { inner: Ring[]; segs: number[][]; long: Side[]; box: Box; ibox: Box; at: Point; holes: boolean }

const LEAST_HOST = 12;           // mm: nothing is laid in a smaller hole
const SHRINK = 0.025;            // mm that two pieces may seem to lie in each other
const LONG = 8;                  // mm: a shorter side draws no other piece to it

export function turn(a: number): Point {
  const q = ((a % 360) + 360) % 360;
  return q === 0 ? [1, 0] : q === 90 ? [0, 1] : q === 180 ? [-1, 0] : q === 270 ? [0, -1] : [Math.cos((q * Math.PI) / 180), Math.sin((q * Math.PI) / 180)];
}
const boxOf = (r: Ring): Box => r.reduce<Box>((b, [x, y]) => [Math.min(b[0], x), Math.min(b[1], y), Math.max(b[2], x), Math.max(b[3], y)], [Infinity, Infinity, -Infinity, -Infinity]);

/** A ring without the points that say nothing (a circle's hundred points become some twenty). */
export function simple(r: Ring, tol = 0.02): Ring {
  if (r.length < 5) return r;
  const keep = new Uint8Array(r.length + 1), q = [...r, r[0]], far = q.reduce((b, p, i) => (Math.hypot(p[0] - q[0][0], p[1] - q[0][1]) > Math.hypot(q[b][0] - q[0][0], q[b][1] - q[0][1]) ? i : b), 0);
  keep[0] = keep[far] = keep[r.length] = 1;
  const todo = [[0, far], [far, r.length]];
  while (todo.length) {
    const [i, j] = todo.pop()!, [ax, ay] = q[i], bx = q[j][0] - ax, by = q[j][1] - ay, l = Math.hypot(bx, by) || 1;
    let m = -1, w = tol;
    for (let k = i + 1; k < j; k++) { const d = Math.abs((q[k][0] - ax) * by - (q[k][1] - ay) * bx) / l; if (d > w) { w = d; m = k; } }
    if (m > 0) { keep[m] = 1; todo.push([i, m], [m, j]); }
  }
  const out = r.filter((_, i) => keep[i]);
  return out.length > 2 ? out : r;
}

/** Every side moved outward by d (inward when it is negative). */
function grow(rings: Ring[], d: number): Ring[] {
  return rings.map((r) => r.map((p, i) => {
    const a = r[(i + r.length - 1) % r.length], b = r[(i + 1) % r.length], l = Math.hypot(p[0] - a[0], p[1] - a[1]) || 1, m = Math.hypot(b[0] - p[0], b[1] - p[1]) || 1;
    const x = (p[1] - a[1]) / l, y = -(p[0] - a[0]) / l, u = (b[1] - p[1]) / m, v = -(b[0] - p[0]) / m, c = Math.max(0.3, 1 + x * u + y * v);
    return [p[0] + ((x + u) / c) * d, p[1] + ((y + v) / c) * d] as Point;
  }));
}

function within(rings: Ring[], x: number, y: number): boolean {
  let n = false;
  for (const r of rings) for (let i = 0, j = r.length - 1; i < r.length; j = i++) {
    const a = r[i], b = r[j];
    if (a[1] > y !== b[1] > y && x < ((b[0] - a[0]) * (y - a[1])) / (b[1] - a[1]) + a[0]) n = !n;
  }
  return n;
}
const cross = (ax: number, ay: number, bx: number, by: number, cx: number, cy: number) => (bx - ax) * (cy - ay) - (by - ay) * (cx - ax);

/** What a drag snaps to: a move, and the cutting lines the pieces would then share. */
export class Geometry {
  private shapes = new Map<string, Shape>();
  private rings: Ring[][];
  /** Where a piece's number stands on it, and how large it may be: the middle of its box where there is room, else its widest place. */
  readonly labels: [number, number, number][];
  readonly parts: Part[];
  readonly plate: Plate;
  constructor(parts: Part[], plate: Plate) {
    this.parts = parts; this.plate = plate;
    this.rings = parts.map((p) => [simple(p.out), ...p.holes.map((h) => simple(h)).filter((h) => { const b = boxOf(h); return Math.min(b[2] - b[0], b[3] - b[1]) > LEAST_HOST; })]);
    this.labels = parts.map((p) => {
      const b = boxOf(p.out), x = (b[0] + b[2]) / 2, y = (b[1] + b[3]) / 2, rings = [p.out, ...p.holes];
      if (!within(rings, x, y)) return p.label;
      let r = Infinity;
      for (const [a, c, q] of p.circles) r = Math.min(r, Math.hypot(a - x, c - y) - q);
      for (const g of rings) g.forEach((s, i) => { const e = g[(i + 1) % g.length], l = Math.hypot(e[0] - s[0], e[1] - s[1]) || 1, t = Math.max(0, Math.min(1, ((x - s[0]) * (e[0] - s[0]) + (y - s[1]) * (e[1] - s[1])) / (l * l))); r = Math.min(r, Math.hypot(s[0] + t * (e[0] - s[0]) - x, s[1] + t * (e[1] - s[1]) - y)); });
      return r > p.label[2] * 0.8 ? [x, y, r] : p.label;
    });
  }

  /** Shape k at angle a, every side g/2 farther out. */
  shape(k: number, a: number, g = 0): Shape {
    a = +(((a % 360) + 360) % 360).toFixed(3);
    const id = `${k}|${a}|${g}`, have = this.shapes.get(id);
    if (have) return have;
    const [c, s] = turn(a), T = ([x, y]: Point): Point => [c * x - s * y, s * x + c * y], base = this.rings[k].map((r) => r.map(T));
    const outer = g ? grow(base, g / 2) : base, inner = grow(base, g / 2 - SHRINK), segs: number[][] = [], long: Side[] = [];
    for (const r of inner) r.forEach((p, i) => { const q = r[(i + 1) % r.length]; segs.push([p[0], p[1], q[0], q[1]]); });
    for (const r of outer) r.forEach(([x1, y1], i) => {
      const [x2, y2] = r[(i + 1) % r.length], l = Math.hypot(x2 - x1, y2 - y1) || 1e-9;
      if (l > LONG) long.push({ x1, y1, x2, y2, l, tx: (x2 - x1) / l, ty: (y2 - y1) / l, nx: (y2 - y1) / l, ny: -(x2 - x1) / l });
    });
    const made: Shape = { inner, segs, long, box: boxOf(outer[0]), ibox: boxOf(inner[0]), at: T([this.parts[k].label[0], this.parts[k].label[1]]), holes: base.length > 1 };
    if (this.shapes.size > 4000) this.shapes.clear();
    this.shapes.set(id, made);
    return made;
  }

  /** The box of a piece on its sheet. */
  box(p: Piece): Box { const b = this.shape(p[0], p[3]).box; return [b[0] + p[1], b[1] + p[2], b[2] + p[1], b[3] + p[2]]; }

  /** Does piece p lie inside the outline of h (in a window of it, or in a bay)? */
  inside(p: Piece, h: Piece): boolean {
    if (p === h || this.parts[p[0]].area >= this.parts[h[0]].area) return false;
    const a = this.box(p), b = this.box(h), s = this.shape(p[0], p[3]).at;
    return a[0] > b[0] - 0.1 && a[1] > b[1] - 0.1 && a[2] < b[2] + 0.1 && a[3] < b[3] + 0.1 && within([this.shape(h[0], h[3]).inner[0]], s[0] + p[1] - h[1], s[1] + p[2] - h[2]);
  }

  /** What moves with these: their group, and the pieces that lie inside them (`alone`: not those). */
  along(all: Piece[], ids: ReadonlySet<number>, alone = false): Piece[] {
    const groups = new Set(all.filter((p) => ids.has(p[4].id) && p[4].group).map((p) => p[4].group)), out = all.filter((p) => ids.has(p[4].id) || (p[4].group && groups.has(p[4].group)));
    return alone ? out : [...out, ...all.filter((p) => !out.includes(p) && out.some((h) => this.inside(p, h)))];
  }

  /** mm that two pieces keep between them: 0 = one cut for both (hand_nest.room). */
  room(p: Piece, q: Piece, r: Rules): number {
    const f = p[4], g = q[4], own = f.set && f.set === g.set ? 0 : Math.max(r.gap, f.apart || g.apart ? r.sep : 0), round = this.parts[p[0]].apart + this.parts[q[0]].apart;
    return round > own && !this.inside(p, q) && !this.inside(q, p) ? round : own;
  }

  /** Would two pieces lie on each other, or nearer than their room? */
  hit(p: Piece, q: Piece, rules: Rules): boolean {
    const g = this.room(p, q, rules), A = this.shape(p[0], p[3], g), B = this.shape(q[0], q[3], g), dx = p[1] - q[1], dy = p[2] - q[2], a = A.ibox, b = B.ibox;
    const x0 = Math.max(a[0] + dx, b[0]), x1 = Math.min(a[2] + dx, b[2]), y0 = Math.max(a[1] + dy, b[1]), y1 = Math.min(a[3] + dy, b[3]);
    if (x0 >= x1 || y0 >= y1) return false;
    if (within(B.inner, A.at[0] + dx, A.at[1] + dy) || within(A.inner, B.at[0] - dx, B.at[1] - dy)) return true;
    const near = (S: number[][], ox: number, oy: number) => S.map((s) => [s[0] + ox, s[1] + oy, s[2] + ox, s[3] + oy]).filter((s) => Math.max(s[0], s[2]) >= x0 && Math.min(s[0], s[2]) <= x1 && Math.max(s[1], s[3]) >= y0 && Math.min(s[1], s[3]) <= y1);
    const M = near(A.segs, dx, dy), N = near(B.segs, 0, 0);
    for (const m of M) for (const n of N) {
      if (cross(m[0], m[1], m[2], m[3], n[0], n[1]) * cross(m[0], m[1], m[2], m[3], n[2], n[3]) >= 0) continue;
      if (cross(n[0], n[1], n[2], n[3], m[0], m[1]) * cross(n[0], n[1], n[2], n[3], m[2], m[3]) < 0) return true;
    }
    const u = A.inner[0][0], v = B.inner[0][0];
    return within(B.inner, u[0] + dx, u[1] + dy) || within(A.inner, v[0] - dx, v[1] - dy);
  }

  off(p: Piece, rules: Rules): boolean { const b = this.box(p), m = rules.edge - 0.02; return b[0] < m || b[1] < m || b[2] > this.plate.W - m || b[3] > this.plate.H - m; }
  bad(p: Piece, others: Piece[], rules: Rules): boolean { return this.off(p, rules) || others.some((q) => this.hit(p, q, rules)); }

  /** The cutting lines two pieces share, [x1, y1, x2, y2]; `hair`: the places where two cuts run side by side less than 2 mm apart instead. */
  lines(p: Piece, q: Piece, hair = false): number[][] {
    const A = this.shape(p[0], p[3]), B = this.shape(q[0], q[3]), dx = p[1] - q[1], dy = p[2] - q[2], out: number[][] = [];
    if (A.box[0] + dx > B.box[2] + 3 || A.box[2] + dx < B.box[0] - 3 || A.box[1] + dy > B.box[3] + 3 || A.box[3] + dy < B.box[1] - 3) return out;
    for (const e of A.long) for (const f of B.long) {
      if (e.tx * f.tx + e.ty * f.ty > -0.99998) continue;
      const g = (f.x1 - e.x1 - dx) * e.nx + (f.y1 - e.y1 - dy) * e.ny;
      if (hair ? g < 0.1 || g >= 2 : Math.abs(g) > 0.1) continue;
      const u = (f.x2 - e.x1 - dx) * e.tx + (f.y2 - e.y1 - dy) * e.ty, v = (f.x1 - e.x1 - dx) * e.tx + (f.y1 - e.y1 - dy) * e.ty, lo = Math.max(0, Math.min(u, v)), hi = Math.min(e.l, Math.max(u, v));
      if (hi - lo < (hair ? 12 : 5)) continue;
      const x = e.x1 + p[1], y = e.y1 + p[2];
      out.push([x + e.tx * lo, y + e.ty * lo, x + e.tx * hi, y + e.ty * hi]);
    }
    return out;
  }

  /** The small move that lays a set of pieces against what is near, or null when nothing free is near. */
  magnet(set: Piece[], others: Piece[], rules: Rules, reach: number): Point | null {
    type Try = { v: Point; w: number };
    const X: Try[] = [], Y: Try[] = [], S: Try[] = [], { W, H } = this.plate, m = rules.edge;
    const put = (l: Try[], v: Point, w: number) => { if (!l.some((t) => Math.abs(t.v[0] - v[0]) < 0.01 && Math.abs(t.v[1] - v[1]) < 0.01 && t.w <= w)) l.push({ v, w }); };
    for (const p of set) {
      const b = this.box(p);
      for (const g of [m - b[0], W - m - b[2]]) if (Math.abs(g) < reach) put(X, [g, 0], Math.abs(g));
      for (const g of [m - b[1], H - m - b[3]]) if (Math.abs(g) < reach) put(Y, [0, g], Math.abs(g));
      for (const q of others) {
        const h = this.room(p, q, rules), A = this.shape(p[0], p[3], h), B = this.shape(q[0], q[3], h), dx = p[1] - q[1], dy = p[2] - q[2];
        if (A.box[0] + dx > B.box[2] + reach || A.box[2] + dx < B.box[0] - reach || A.box[1] + dy > B.box[3] + reach || A.box[3] + dy < B.box[1] - reach) continue;
        for (const e of A.long) for (const f of B.long) {
          const c = e.tx * f.tx + e.ty * f.ty;
          if (Math.abs(c) < 0.99998) continue;
          const g = (f.x1 - e.x1 - dx) * e.nx + (f.y1 - e.y1 - dy) * e.ny;
          if (Math.abs(g) > reach) continue;
          const u = (f.x2 - e.x1 - dx) * e.tx + (f.y2 - e.y1 - dy) * e.ty, v = (f.x1 - e.x1 - dx) * e.tx + (f.y1 - e.y1 - dy) * e.ty, lo = Math.min(u, v), hi = Math.max(u, v);
          if (c < 0 ? Math.min(e.l, hi) - Math.max(0, lo) < 4 : Math.min(e.l, hi) - Math.max(0, lo) < -60) continue;
          const by: Point = [e.nx * g, e.ny * g], w = Math.abs(g) + (c < 0 ? 0 : reach * 0.6);      // against it, or in one line with it
          if (Math.abs(e.ny) < 1e-4) put(X, by, w);
          else if (Math.abs(e.nx) < 1e-4) put(Y, by, w);
          else if (c < 0) for (const t of [lo, hi - e.l, 0]) if (Math.abs(t) < reach) put(S, [by[0] + e.tx * t, by[1] + e.ty * t], Math.hypot(g, t) * 0.7 + (t ? 0 : 3));
        }
      }
    }
    const top = (l: Try[]) => l.sort((a, b) => a.w - b.w).slice(0, 6), x = top(X), y = top(Y), T = [...top(S)];
    for (const i of x) for (const j of y) T.push({ v: [i.v[0], j.v[1]], w: (i.w + j.w) * 0.6 });
    for (const i of [...x, ...y]) T.push({ v: i.v, w: i.w + 4 });
    T.sort((a, b) => a.w - b.w);
    return T.find((t) => !set.some((p) => this.bad(moved(p, t.v), others, rules)))?.v ?? null;
  }

  /** The corner, side or edge of the sheet nearest a point, within r mm; the point itself when none is. */
  corner([x, y]: Point, pieces: Piece[], r: number): Point {
    let best: Point | null = null, w = r;
    for (const p of pieces) { const [c, s] = turn(p[3]); for (const ring of this.rings[p[0]]) for (const [a, b] of ring) { const u = c * a - s * b + p[1], v = s * a + c * b + p[2], d = Math.hypot(u - x, v - y); if (d < w) { w = d; best = [u, v]; } } }
    if (best) return best;
    for (const p of pieces) for (const e of this.shape(p[0], p[3]).long) {
      const t = Math.max(0, Math.min(e.l, (x - p[1] - e.x1) * e.tx + (y - p[2] - e.y1) * e.ty)), u = e.x1 + e.tx * t + p[1], v = e.y1 + e.ty * t + p[2], d = Math.hypot(u - x, v - y);
      if (d < w) { w = d; best = [u, v]; }
    }
    return best ?? [Math.abs(x) < r ? 0 : Math.abs(x - this.plate.W) < r ? this.plate.W : x, Math.abs(y) < r ? 0 : Math.abs(y - this.plate.H) < r ? this.plate.H : y];
  }
}

export const moved = (p: Piece, v: Point): Piece => [p[0], p[1] + v[0], p[2] + v[1], p[3], p[4]];
