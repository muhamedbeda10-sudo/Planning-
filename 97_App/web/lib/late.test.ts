import assert from "node:assert/strict";
import { test } from "node:test";
import { parseCsv, parseLate, unitsOf } from "./late.ts";

const HEAD = "model,so,mo,assy,units,due,planned,days_late\n";

test("the late lines, the latest first, without the file's own total", () => {
  const rows = parseLate(`${HEAD}M1,S1,A,TN,2,2026-10-08,2026-12-01,3\nM2,S2,B,CF,5,2026-10-08,2026-12-01,46\nTOTAL,,,,7,,,\n`);
  assert.deepEqual(rows.map((r) => [r.model, r.units, r.days_late]), [["M2", 5, 46], ["M1", 2, 3]]);
  assert.equal(unitsOf(rows), 7);
});

test("nothing late is an empty list, and a file cut off is refused and not read as none", () => {
  assert.deepEqual(parseLate(`${HEAD}TOTAL,,,,0,,,\n`), []);
  assert.throws(() => parseLate(`${HEAD}M1,S1,A,TN,2,2026-10-08,2026-12-01,3\n`));
  assert.throws(() => parseLate(`${HEAD}M1,S1,A,TN,2,2026-10-08,2026-12-01,3\nTOTAL,,,,3,,,\n`));
  assert.throws(() => parseLate(""));
});

test("a field in quotes keeps its comma, its quote and its line break", () => {
  assert.deepEqual(parseCsv('\uFEFFa,b\r\n"x, ""y""","1\n2"\r\n'), [{ a: 'x, "y"', b: "1\n2" }]);
});
