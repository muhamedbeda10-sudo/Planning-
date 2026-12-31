// Run: npm test (node --test). What the page for changing a nest by hand reads out of the server's answer.
import { test } from "node:test";
import assert from "node:assert/strict";
import { against, handHref, placed, unready, wayOf } from "./handNest.ts";
import type { HandNow, HandSheet } from "./api.ts";

test("what stands in the way of saving", () => {
  const now = (fault: string | null, pieces: number) => ({ programs: [{ program: 1, fault: null }, { program: 2, fault }], off: [{ no: 1, part: "x", pieces }, { no: 2, part: "y", pieces: -3 }] }) as unknown as HandNow;
  assert.equal(unready(now(null, 0)), null); assert.equal(unready(now(null, 1)), "1 piece off the sheets"); assert.equal(unready(now("they touch", 4)), "Program 2: they touch");
});
test("the moves on their way to the server stand on the screen, one after another", () => {
  const s = { pieces: [[0, 10, 10, 0, { id: 1 }], [0, 50, 50, 0, { id: 2 }]] } as unknown as HandSheet, p = placed(s, [new Map([[1, [5, 0]]]), new Map([[1, [5, 2]]])]);
  assert.deepEqual(p.map((q) => [q[1], q[2]]), [[20, 12], [50, 50]]); assert.deepEqual(placed(undefined, []), []);
});
test("a figure's colour, an arrow on a sheet that stands on its end, an address", () => {
  assert.deepEqual([against(12, 12), against(13, 12), against(11, 12), against(90, 80, 1, "good"), against(undefined, 3)], [undefined, "warning", "success", "success", undefined]);
  assert.deepEqual(["left", "right", "up", "down"].map((w) => wayOf(w as "left", true)), ["down", "up", "left", "right"]); assert.equal(wayOf("left", false), "left");
  assert.equal(handHref("a/b c.xlsx", "N1 x"), "/nest-sheet/?nest=a%2Fb%20c.xlsx&block=N1%20x");
});
