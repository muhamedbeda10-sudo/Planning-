// Run: npm test (node --test). The geometry under a drag: what snaps, what would lie on what, which cut is shared. Made-up parts.
import { test } from "node:test";
import assert from "node:assert/strict";
import { Geometry, moved, simple, type Part, type Piece, type Point } from "./handGeo.ts";

const sq = (a: number, b: number, x = 0, y = 0): Point[] => [[x, y], [x + a, y], [x + a, y + b], [x, y + b]];
const part = (no: number, out: Point[], holes: Point[][] = [], area = 1): Part => ({ no, out, holes, circles: [], area, apart: 0, label: [out[0][0] + 20, out[0][1] + 20, 20] });
const geo = new Geometry([part(1, sq(600, 400), [], 240000), part(2, [[0, 0], [300, 0], [0, 300]], [], 45000), part(3, sq(500, 500), [sq(320, 320, 90, 90).reverse()], 147600)], { W: 2440, H: 1220 });
const at = (k: number, x: number, y: number, a = 0, id = 1): Piece => [k, x, y, a, { id }], one = { gap: 0, sep: 5, edge: 3 }, near = (v: Point | null, w: Point) => assert.ok(v && Math.hypot(v[0] - w[0], v[1] - w[1]) < 0.02, `${v} is not ${w}`);

test("a piece near another one snaps to it, corner on corner, and the two share the cut", () => {
  const a = at(0, 3, 3), b = at(0, 609, 8, 0, 2), v = geo.magnet([b], [a], one, 20);
  near(v, [-6, -5]);
  const l = geo.lines(moved(b, v!), a);
  assert.equal(l.length, 1); assert.ok(Math.abs(Math.abs(l[0][3] - l[0][1]) - 400) < 0.1);
});
test("with room asked for it stops that far off; at the sheet's edge it stops at the edge", () => {
  near(geo.magnet([at(0, 612, 3, 0, 2)], [at(0, 3, 3)], { ...one, gap: 5 }, 20), [-4, 0]);
  near(geo.magnet([at(0, 10, 9)], [], one, 20), [-7, -6]);
  assert.equal(geo.magnet([at(0, 900, 500)], [], one, 20), null);
});
test("two on each other are seen, two that touch are not, and one in a window is free", () => {
  assert.equal(geo.hit(at(0, 3, 3), at(0, 400, 200, 0, 2), one), true);
  assert.equal(geo.hit(at(0, 3, 3), at(0, 603, 3, 0, 2), one), false);
  assert.equal(geo.hit(at(0, 3, 3), at(0, 606, 3, 0, 2), { ...one, gap: 5 }), true);
  assert.equal(geo.hit(at(1, 100, 100), at(2, 0, 0, 0, 2), one), false);
  assert.equal(geo.hit(at(1, 60, 60), at(2, 0, 0, 0, 2), one), true);
  assert.equal(geo.off(at(0, 2, 3), one), true); assert.equal(geo.off(at(0, 3, 3), one), false);
});
test("a frame takes what lies in its window along, unless it is told not to", () => {
  const all = [at(2, 0, 0, 0, 1), at(1, 100, 100, 0, 2), at(0, 800, 3, 0, 3)], ids = (alone: boolean) => geo.along(all, new Set([1]), alone).map((p) => p[4].id);
  assert.deepEqual(ids(false), [1, 2]); assert.deepEqual(ids(true), [1]);
});
test("two cuts a hair apart are shown as such", () => {
  assert.equal(geo.lines(at(0, 604, 3, 0, 2), at(0, 3, 3), true).length, 1); assert.equal(geo.lines(at(0, 603, 3, 0, 2), at(0, 3, 3), true).length, 0);
});
test("a ring keeps its corners and loses the points that say nothing", () => {
  assert.deepEqual(simple([[0, 0], [50, 0], [100, 0], [100, 60], [0, 60], [0, 30]]), sq(100, 60));
});
