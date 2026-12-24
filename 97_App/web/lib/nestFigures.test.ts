// Run: npm test (node --test). #699 the plan page's nesting figures beside the estimate.
import { test } from "node:test";
import assert from "node:assert/strict";
import { nestFigures } from "./nestFigures.ts";
import type { NestPreview, Nesting } from "./api.ts";

const nested = { available: true, total: { issue_sheets: 296, util_issued_pct: 81.2 } } as unknown as Nesting;
const preview = { available: true, days: [], totals: { sheets: 312, util_pct: 80.8 } } as unknown as NestPreview;

test("the real nesting first", () => {
  assert.deepEqual(nestFigures(nested, preview), { source: "nesting", sheets: 296, use: 81.2 });
});
test("the rough preview while the plan is not nested", () => {
  assert.deepEqual(nestFigures({ available: false, reason: "not nested" }, preview), { source: "preview", sheets: 312, use: 80.8 });
});
test("null with neither", () => {
  assert.equal(nestFigures(undefined, { available: false, days: [] }), null);
  assert.equal(nestFigures(undefined, undefined), null);
});
