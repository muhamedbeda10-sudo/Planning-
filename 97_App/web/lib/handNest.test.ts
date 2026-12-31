// Run: npm test (node --test). What the page for changing a nest by hand reads out of the server's answer.
import { test } from "node:test";
import assert from "node:assert/strict";
import { against, handHref, placed, programOf, unready, wayOf } from "./handNest.ts";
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
  assert.equal(handHref("a/b c.xlsx", "N1 x"), "/nest-sheet/?nest=a%2Fb%20c.xlsx&block=N1%20x"); assert.equal(handHref("F1", "N1", { layout: 3, program: 2 }), "/nest-sheet/?nest=F1&block=N1&layout=3&program=2");
});
test("the drawing pressed opens its own program", () => {
  const A = [[0, 0, 0, 0]], B = [[1, 0, 0, 0], [1, 9, 0, 0]], C = [[2, 5, 5, 90]], moved = [[1, 0, 0, 0], [1, 50, 0, 0]];
  const now = (...s: number[][][]) => s.map((pieces) => ({ pieces: pieces.map((p, id) => [...p, { id }]) })) as unknown as HandSheet[];
  const made = [{ lay: [0, 2], pieces: A }, { lay: [1], pieces: B }], open = (sheets: { pieces: number[][] }[], saved: boolean, plan: string | null = null) => ({ plan, block: { sheets: made }, sheets, versions: saved ? [{ original: false }] : [] }) as unknown as Parameters<typeof programOf>[0];
  const asMade = open(made, false), of = (o: typeof asMade, s: HandSheet[], ...l: number[]) => l.map((layout) => programOf(o, s, { layout }));
  assert.deepEqual(of(asMade, now(A, B), 1, 2, 3, 9), [0, 1, 0, 0]); assert.equal(programOf(asMade, now(A, B)), 0);
  assert.deepEqual(of(asMade, now(B, A), 1, 2, 3), [1, 0, 1]);               // the draft changed their places
  assert.deepEqual(of(asMade, now(A, moved), 2), [1]); assert.deepEqual(of(asMade, now(A), 2), [0]);
  const saved = open([{ pieces: B }, { pieces: A }, { pieces: C }], true), p = (s: HandSheet[], ...n: number[]) => n.map((program) => programOf(saved, s, { layout: 9, program }));
  assert.deepEqual(p(now(B, A, C), 1, 2, 3, 7), [0, 1, 2, 0]); assert.deepEqual(p(now(A, C), 2, 3), [0, 1]);
  assert.deepEqual(of(saved, now(B, A, C), 2, 3), [0, 0]);                    // saved before a drawing named its program
  const back = { ...open(made, true), versions: [{ original: true }, { original: false }] } as unknown as typeof asMade;       // put back as it was made: numbered anew, program by program
  assert.deepEqual([1, 1, 2].map((program, k) => programOf(back, now(A, B), { layout: k + 1, program })), [0, 0, 1]); assert.deepEqual(of(back, now(A, B), 1, 2, 3), [0, 1, 0]);
  assert.deepEqual(of(open([{ pieces: B }, { pieces: A }], true, "a plan"), now(B, A), 1, 2), [1, 0]);   // a plan's drawings are the ones as made until it is nested again
});
