// Run: npm test (node --test). ADR 0069 the plan's own inputs on New plan: the lines offered and what is sent.
import { test } from "node:test";
import assert from "node:assert/strict";
import { fitBody, fitPicksProblem, keepPicks, orderLines } from "./fitPicks.ts";
import type { BacklogRow, FitSettings, OrderLine } from "./api.ts";

const line = (model: string, mo: string, n = 10, extra: Partial<OrderLine> = {}): OrderLine =>
  ({ model, so: `S${model}`, mo, units: { CF: n, TC: n, TN: n, CB: 0 }, oven_days: ["2026-12-14"], balance: false, ...extra });
const back = (model: string, mo: string, assy: string, open_units: number): BacklogRow => ({ plan_id: "P1", model, so: `S${model}`, mo, assy, open_units, due: null });
const NUM: FitSettings = { sheets_per_day: 90, change_min: 15 };
const ref = (l: OrderLine) => ({ model: l.model, so: l.so, mo: l.mo });

test("the lines offered: the demand's, then the backlog's the demand does not list, each once", () => {
  const A = line("A", "MO1"), got = orderLines([A], [back("A", "MO1", "TN", 4), back("B", "MO9", "TN", 3), back("B", "MO9", "TC", 3), back("B", "MO9", "CF", 2), back("C", "MO7", "TN", 0)]);
  assert.equal(got.length, 2);
  assert.equal(got[0], A);                                   // the demand's own line, untouched
  assert.deepEqual(got[1], { model: "B", so: "SB", mo: "MO9", units: { CF: 2, TC: 3, TN: 3, CB: 0 }, oven_days: [], balance: true });
});

test("a pick of a line the demand no longer has is dropped; nothing dropped = the same object", () => {
  const A = line("A", "MO1"), B = line("B", "MO2");
  const v: FitSettings = { ...NUM, orders_first: [ref(B), ref(A)], oven_days: [{ ...ref(B), day: "2026-12-16" }] };
  assert.equal(keepPicks(v, [A, B]), v);
  assert.deepEqual(keepPicks(v, [A]), { ...NUM, orders_first: [ref(A)], oven_days: [] });
  assert.equal(keepPicks(NUM, []), NUM);
});

test("an oven day with no day blocks the plan; an empty list is not sent", () => {
  const A = line("A", "MO1");
  assert.equal(fitPicksProblem({ ...NUM, oven_days: [{ ...ref(A), day: "" }] }), "Oven days for this plan: pick the day of every line");
  assert.equal(fitPicksProblem({ ...NUM, oven_days: [{ ...ref(A), day: "2026-12-16" }] }), null);
  assert.deepEqual(fitBody({ ...NUM, orders_first: [], oven_days: [] }), NUM);
  const v: FitSettings = { ...NUM, orders_first: [ref(A)], oven_days: [{ ...ref(A), day: "2026-12-16" }] };
  assert.deepEqual(fitBody(v), v);
  assert.deepEqual(fitBody(v, false), NUM);                  // the methods compared while another method is picked
});
