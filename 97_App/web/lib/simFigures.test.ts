// Run: npm test (node --test). What-if: "Complete sets" counts complete units, not the pieces of work the scheduler places.
import { test } from "node:test";
import assert from "node:assert/strict";
import { completeSets } from "./simFigures.ts";

// the week seen on 24-12: 48 units and an urgent order of 4 more, the first day held to 15 units. The screen said 102
const whatIf = [{ sets: 30, complete_sets: 15 }, { sets: 60, complete_sets: 30 }, { sets: 12, complete_sets: 7 }];

test("complete sets are the units with every assembly cut", () => {
  assert.equal(completeSets(whatIf), 52);
  assert.equal(completeSets(whatIf.slice(1, 2)), 30);   // the day's limit is 30 units: never above it
  assert.equal(completeSets([]), 0);
});

test("a result that does not say how many is not known, never the other figure", () => {
  assert.equal(completeSets([{ sets: 30, complete_sets: 15 }, { sets: 60 } as { sets: number; complete_sets?: number }]), null);
});
