import assert from "node:assert/strict";
import test from "node:test";
import type { NestOption } from "./api";
import { nestValuesBad } from "./nestValues.ts";

const option = (key: string, more: Partial<NestOption>): NestOption => ({ key, label: key, type: "number", group: "", default: null, choices: [], in_file: false, ...more });
const SCHEMA = [option("limit", { type: "sheet_limit" }), option("units", { min: 1, max: 30, step: 1 }), option("edge", { min: 0, max: 30, step: 0.5, readonly: "NR02" })];
const bad = (limit: string, units: number) => nestValuesBad({ limit, units, edge: 99 }, SCHEMA);

test("a share of the sheets is over 0 and up to 100, for both ways of saying it", () => {
  for (const ok of ["none", "zero_extra", "within:3", "within:0.5", "pct:100"]) assert.equal(bad(ok, 3), false, ok);
  for (const no of ["within:0", "within:NaN", "within:101", "pct:-1", "pct:NaN"]) assert.equal(bad(no, 3), true, no);
});

test("a number keeps to its limits and is whole where it counts; a rule of the library is not judged here", () => {
  for (const ok of [1, 30]) assert.equal(bad("none", ok), false);
  for (const no of [0, 31, 2.5, NaN]) assert.equal(bad("none", no), true);
  assert.equal(nestValuesBad(null, SCHEMA), false);
});
