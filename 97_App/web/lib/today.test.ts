import { test } from "node:test";
import assert from "node:assert/strict";
import { dayLabel, pickedText, plateAnswer, plateOrder, wholeTyped, type Plate, type Program, lacksText, programsOf } from "./today.ts";

const plate = (x: Partial<Plate>): Plate => ({ material: "MS HR", thk: 3, sheet: "1220x2440", need: 10, estimate: false, plan_need: 10, reserved: 0, have: null, counted_at: null, counted_by: null, seen: null, short: null, first_short: null, ...x });

test("a sheet nobody typed is not checked; 0 is a count", () => {
  assert.equal(plateAnswer(plate({})).text, "Not typed: not checked");
  assert.deepEqual(plateAnswer(plate({ have: 0, short: 10 })), { tone: "danger", text: "Short 10", rank: 0 });
  assert.equal(plateAnswer(plate({ have: 12, short: 0 })).text, "Enough");
  assert.equal(plateAnswer(plate({ have: 12, short: 0, first_short: { day: "2026-12-17", short: 4 } })).text, "Short 4 on Thu 17-Dec");
  assert.equal(plateAnswer(plate({ have: 12, short: 8 })).text, "Short 8: work before it takes them");
  assert.match(plateAnswer(plate({ have: -1, short: 10 })).text, /^1 sheet more cut/);
});

test("the short ones stand first, then the most needed", () => {
  const rows = [plate({ thk: 1, have: 50, short: 0 }), plate({ thk: 2, need: 20 }), plate({ thk: 3, have: 1, short: 9 }), plate({ thk: 4, have: 20, short: 0, first_short: { day: "2026-12-17", short: 1 } }), plate({ thk: 5, need: 0 })];
  assert.deepEqual(plateOrder(rows).map((r) => r.thk), [3, 4, 2, 1, 5]);
});

test("a box holds a whole number, or nothing", () => {
  assert.equal(wholeTyped(" ", 0, 9), null);
  assert.equal(wholeTyped("0", 0, 9), 0);
  for (const t of ["1.5", "-1", "10", "x"]) assert.ok(Number.isNaN(wholeTyped(t, 0, 9)), t);
});

test("the hours of what is picked are an estimate, and never made up", () => {
  const p = (left: number, minutes: number | null) => ({ left, minutes }) as Program;
  assert.equal(pickedText([p(2, 58), p(1, 61)]), "2 programs, 3 sheets, about 3 h (estimate)");
  assert.equal(pickedText([p(1, null)]), "1 program, 1 sheet, hours not known");
  assert.equal(dayLabel("2026-12-16"), "16-Dec Wed");
});

test("what an open assembly lacks, in one line", () => {
  const l = (part: string, pieces: number, ...programs: string[]) => ({ part, thk: 5, pieces, programs });
  assert.equal(lacksText([l("Side", 12, "N01")]), "Side 12");
  assert.equal(lacksText([l("Side", 12), l("Rib", 4), l("Lug", 2)]), "Side 12, Rib 4 and 1 more part");
  assert.equal(lacksText([l("Side", 12), l("Rib", 4), l("Lug", 2), l("Hook", 1)]), "Side 12, Rib 4 and 2 more parts");
  assert.deepEqual(programsOf([l("Side", 1, "N01", "N02"), l("Rib", 1, "N02"), l("Lug", 1)]), ["N01", "N02"]);
});
