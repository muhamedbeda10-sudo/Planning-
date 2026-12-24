// Run: npm test (node --test). #378 the free nesting list: units of a model, loose parts, the same part twice.
import { test } from "node:test";
import assert from "node:assert/strict";
import { addLines, countValue, MAX_UNITS, partLine, unitLines } from "./freeNest.ts";
import type { FreePart } from "./api.ts";

const part = (part: string, per_unit: number, thk = 3): FreePart => ({ model: "M1", assy: "CB", part, thk, mat: "MS HR", size: "1500x3000", per_unit, L: 100, W: 50 });
const P = [part("Front cover", 1), part("Gland plate", 2)];

test("n units of a model: every part times n, with its units", () => {
  assert.deepEqual(unitLines(P, 3).map((l) => [l.part, l.qty, l.units]), [["Front cover", 3, 3], ["Gland plate", 6, 3]]);
});

test("the same part twice is one line: pieces and whole units added, loose pieces make it loose", () => {
  const a = addLines(unitLines(P, 3), unitLines(P, 3));
  assert.deepEqual(a.map((l) => [l.qty, l.units]), [[6, 6], [12, 6]]);
  const b = addLines(a, [partLine(P[0], 1)]);
  assert.deepEqual([b.length, b[0].qty, b[0].units, b[1].units], [2, 7, 0, 6]);
  assert.equal(addLines([partLine(P[0], 9000)], [partLine(P[0], 3000)])[0].qty, 12000);      // kept: the server names the part it refuses
  assert.equal(addLines([], [partLine(part("Front cover", 1, 5), 2)]).length, 1);
  assert.equal(addLines(unitLines(P, 1), [partLine(part("Front cover", 1, 5), 2)]).length, 3);    // another thickness = another part
});

test("pieces and units typed by hand: whole numbers 1 to the limit", () => {
  assert.deepEqual(["4", "0", "2.5", "", " ", "abc", "10001", "10000"].map((v) => countValue(v)), [4, null, null, null, null, null, null, 10000]);
  assert.deepEqual(["1000", "1001"].map((v) => countValue(v, MAX_UNITS)), [1000, null]);
});
