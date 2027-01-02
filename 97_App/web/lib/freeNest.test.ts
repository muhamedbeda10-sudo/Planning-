// Run: npm test (node --test). #378 the free nesting list: units of a model, loose parts, the same part twice.
import { test } from "node:test";
import assert from "node:assert/strict";
import { EDGES, addLines, addOrder, bestOf, bestOfLast, countedOf, countedText, countValue, leftOrders, FIRSTS, isBest, MAX_UNITS, NOTHING_ASKED, oneSheet, onSheet, orderLines, otherList, partLine, pickedParts, plateOf, programsOf, putFirst, settingsText, sheetGroups, sheetValue, startBody, stocksOf, trialGroups, unitLines, unitsOf, unitsTyped, weekOrder, wishesLeft, wishText, withDraft } from "./freeNest.ts";
import type { FreeJob, FreePart } from "./api.ts";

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

test("trials of the same parts stand together, and only whole ones are compared", () => {
  const job = (id: string, same: string, sheets: number, more: Partial<FreeJob> = {}) => ({ id, same, what: "M · 2 units", state: "done", totals: { sheets, layouts: 3, pieces: 10, placed: 10, use_pct: sheets }, ...more }) as FreeJob;
  const all = [job("a", "x", 9), job("b", "x", 8), job("c", "x", 5, { missing: 1 }), job("d", "y", 2)];
  assert.deepEqual(trialGroups(all), { a: "M · 2 units", b: "M · 2 units", c: "M · 2 units", d: "M · 2 units (other parts, 2)" });
  assert.deepEqual(all.map((j) => isBest(j, all, "sheets")), [false, true, false, false]);
  assert.deepEqual(all.map((j) => isBest(j, all, "use_pct")), [true, false, false, false]);
  assert.ok(!all.some((j) => isBest(j, all, "layouts") || isBest(j, all, "cut_m")));      // equal, or not measured: nothing is marked
});

test("more settings: the parts left out", () => {
  const part = (assy: string, thk: number) => ({ model: "M1", assy, part: `p${assy}${thk}`, thk, mat: "MS", size: "1220x2440", per_unit: 2, L: null, W: null });
  const parts = [part("TN", 3), part("TC", 3), part("TN", 10)];
  assert.deepEqual(stocksOf(parts), ["3|MS", "10|MS"]);
  assert.deepEqual(pickedParts(parts, ["10|MS"], ["TC"]).map((p) => p.part), ["pTN3"]);
});

test("one sheet for a material and thickness: typed either way round, what is added later goes on it, and back to the plan's", () => {
  assert.deepEqual(["1500x3000", "3000 × 1500", "1250*2500", "A4", "200x900", "1220x9000"].map(sheetValue), ["1500x3000", "1500x3000", "1250x2500", null, null, null]);
  const a = onSheet(addLines(unitLines(P, 1), [partLine(part("Rib", 1, 5), 2)]), "3|MS HR", "1220x2440");
  assert.deepEqual(sheetGroups(a).map((g) => [g.key, g.plan, g.sheet]), [["3|MS HR", ["1500x3000"], "1220x2440"], ["5|MS HR", ["1500x3000"], null]]);
  const b = addLines(a, [partLine(part("New", 1), 1), partLine(P[0], 1)]);
  assert.deepEqual(b.map((l) => [l.part, l.qty, l.sheet]), [["Front cover", 2, "1220x2440"], ["Gland plate", 2, "1220x2440"], ["Rib", 2, undefined], ["New", 1, "1220x2440"]]);
  assert.deepEqual(sheetGroups(onSheet(b, "3|MS HR", null)).map((g) => g.sheet), [null, null]);
});

test("the best of rows that compete: every tie, or none when all are the same", () => {
  assert.deepEqual(bestOf([3, 2, null, 2], "less"), [false, true, false, true]);
  assert.deepEqual(bestOf([3, 3], "more"), [false, false]);
});

test("a drawing that is not confirmed: its sign goes beside the lines, and one model comes from one list", () => {
  const l = { model: "M1", assy: "TN", part: "p", thk: 3, mat: "MS", size: "1220x2440", qty: 2, units: 1 }, other = { ...l, model: "M2" };
  const lines = withDraft([l, other], { M1: "s1" });
  assert.deepEqual([lines[0].draft, lines[1].draft], ["s1", undefined]);
  assert.deepEqual(JSON.parse(JSON.stringify(startBody(lines))), { lines: [l, other], draft: { M1: "s1" } });
  assert.equal("draft" in startBody([l]), false);
  assert.deepEqual(otherList([l, other], lines).map((x) => x.model), ["M1"]);
  assert.deepEqual(otherList(lines, lines), []);
});

test("the plate a trial takes, for trials on sheets of other sizes", () => {
  const b = (thk: number, size: string, sheets: number) => ({ material: "MS", thk, size, sheets });
  const a = plateOf({ blocks: [b(4, "1220x2440", 1), b(3, "1500x3000", 5)] });
  assert.equal(a.area.toFixed(2), "25.48");
  assert.notEqual(a.sizes, plateOf({ blocks: [b(3, "1220x2440", 7), b(4, "1220x2440", 1)] }).sizes);
});

test("orders: units add up, a week's line becomes one, and they stand for their parts", () => {
  const o = { model: "M1", mo: "A", units: 5, role: "whole" as const };
  assert.deepEqual(addOrder([o], { ...o, units: 2 }).map((x) => x.units), [7]);
  assert.deepEqual(addOrder([o], { ...o, units: { TN: 2 } }).map(unitsOf), ["CB 5, CF 5, TC 5, TN 7"]);
  assert.equal(addOrder([o], { ...o, mo: "B" }).length, 2);
  assert.equal(addOrder([{ ...o, mo: "", so: "S1" }], { ...o, mo: "", so: "S2" }).length, 2);      // no MO: another SO is another order
  assert.deepEqual(["5", "tn 3, CB2", "TN 3, TN 4", "XX 3", "TN 0", ""].map(unitsTyped), [5, { TN: 3, CB: 2 }, null, null, null, null]);
  const line = (CB: number, CF: number, TC: number, TN: number) => ({ model: "M1", so: "S", mo: "A", units: { CB, CF, TC, TN }, oven_days: ["2026-12-05"], balance: false });
  assert.deepEqual([weekOrder(line(3, 3, 3, 3), "fill")?.units, weekOrder(line(0, 3, 0, 3), "fill")?.units, weekOrder(line(0, 0, 0, 0), "fill")], [3, { CF: 3, TN: 3 }, null]);
  const part = (assy: string, thk: number) => ({ model: "M1", assy, part: "P", thk, mat: "MS HR", size: "1220x2440", per_unit: 2, L: 1, W: 1 });
  assert.deepEqual(orderLines([{ ...o, units: { TN: 4 } }], { M1: [part("TN", 3), part("CF", 5)] }, { "3|MS HR": "1500x3000" }).map((l) => [l.assy, l.qty, l.sheet]), [["TN", 8, "1500x3000"]]);
});
test("what is asked goes along with the lines, and only what is not usual", () => {
  const o = { model: "M1", units: 5, role: "whole" as const }, a = { ...NOTHING_ASKED, orders: [o, { ...o, mo: "B" }], sheets: { "3|MS HR": "1500x3000" } };
  const b = startBody([], a) as Record<string, unknown>;
  assert.equal(b.first, undefined); assert.equal(b.variants, undefined); assert.deepEqual(b.sheets, [{ mat: "MS HR", thk: 3, sheet: "1500x3000" }]);
  const c = startBody([], { ...a, mix: "never", ways: true, first: putFirst(FIRSTS, "programs") }) as { first: string[]; variants: { mix: string }[] };
  assert.deepEqual(c.first, ["programs", "sheets", "clean", "due"]); assert.deepEqual(c.variants.map((v) => v.mix), ["never", "saves", "always"]);
});
test("another sheet edge goes along only when it is asked, alone or beside the usual one", () => {
  type B = { edge?: number; variants?: { name: string; edge?: number; mix?: string }[] };
  const body = (more: object) => startBody([], { ...NOTHING_ASKED, ...more }, { usual: 3, least: 0.5 }) as B;
  assert.deepEqual([body({}).edge, body({}).variants], [undefined, undefined]);
  assert.deepEqual([body({ edge: "least" }).edge, body({ edge: "least" }).variants], [0.5, undefined]);
  assert.deepEqual(body({ edge: "both" }).variants, [{ edge: 3, name: "3 mm at the edge" }, { edge: 0.5, name: "0.5 mm at the edge" }]); assert.equal(body({ edge: "both" }).edge, undefined);
  const all = body({ edge: "both", ways: true }).variants!; assert.equal(all.length, 6); assert.equal(new Set(all.map((v) => v.name)).size, 6); assert.equal(all[1].name, "Mixed when it saves a sheet, 0.5 mm at the edge");
});
test("a wish goes when its part or its thickness is nested no more", () => {
  const l = { model: "M1", assy: "TN", part: "Lid", thk: 3, mat: "MS HR", size: "1220x2440", qty: 1, units: 1 };
  const alone = { want: "alone" as const, parts: [{ model: "M1", assy: "TN", part: "Lid", thk: 3, mat: "MS HR" }] }, end = { want: "clean_end" as const, mat: "MS HR", thk: 5, n: 1000 };
  assert.deepEqual(wishesLeft([alone, end], [l]), [alone]); assert.equal(wishText(alone), "M1 Lid: alone on its sheets"); assert.equal(wishText(end), "5 mm MS HR: 1000 mm of the last sheet left whole");
});
test("the operator's programs: every one of a file, and a model of two trials once", () => {
  const p = (runs: number) => ({ model: "M1", file: "f", thickness: 3, material: "MS", sheet: "1220x2440", runs, pieces: 5, utilisation: 0.8 });
  assert.equal(programsOf([[p(1), p(2), p(2)]]).length, 3);
  assert.equal(programsOf([[p(1), p(2), p(2)], [p(1), p(2), p(2)], [p(4)]]).length, 4);
});

test("one sheet for a thickness, whether an order or a loose part asked for it", () => {
  const order = unitLines(P, 1), loose = [partLine(part("New", 1), 1), partLine(part("Rib", 1, 5), 2)];
  const a = oneSheet(loose, order, { "3|MS HR": "1220x2440" }, true);
  assert.deepEqual([a.lines.map((l) => l.sheet), a.sheets], [["1220x2440", undefined], { "3|MS HR": "1220x2440" }]);
  const b = oneSheet(onSheet(loose, "3|MS HR", "1220x2440"), order, {}, true);      // a loose part's sheet, then an order
  assert.deepEqual(b.sheets, { "3|MS HR": "1220x2440" });
  assert.deepEqual(oneSheet(loose, [], { "3|MS HR": "1220x2440" }, true), { lines: loose, sheets: {} });      // the order went, its sheet too
});

test("the trial shown first: the best of the ways tried in one press", () => {
  const job = (id: string, created: string, sheets: number, layouts = 1, same = "a") => ({ id, created, same, state: "done", missing: 0, totals: { sheets, layouts, pieces: 5, placed: 5 } }) as unknown as FreeJob;
  const jobs = [job("never", "2026-12-31T08:23:11", 35), job("always", "2026-12-31T08:23:04", 31), job("saves", "2026-12-31T08:22:57", 31), job("old", "2026-12-31T07:00:00", 20)];
  assert.equal(bestOfLast(jobs), "saves"); assert.equal(bestOfLast([]), null);
  assert.equal(bestOfLast([job("new", "2026-12-31T09:00:00", 40, 1, "b"), ...jobs]), "new");
});

test("the counted sheets of a list, and whose pieces were left out (D261)", () => {
  const sheet = (thk: number, free: number, kept = 0) => ({ mat: "MS HR", thk, sheet: "1500x3000", have: free + kept, kept, free });
  const [g, none] = countedOf([partLine(P[0], 1), partLine(part("Front cover", 1, 5), 1)], [sheet(3, 7, 4), sheet(10, 2)]);
  assert.deepEqual([g.key, g.sheets.map(countedText), none.sheets], ["3|MS HR", ["1500x3000: 7 there (11 counted, 4 kept for accepted plans)"], []]);
  const p = { assy: "CB", part: "x", mo: "", model: "M1", order: null };
  assert.deepEqual(leftOrders({ parts: [{ ...p, qty: 2 }, { ...p, qty: 3 }, { ...p, mo: "MO/7", order: 1, qty: 4 }] }), ["M1 (5 pcs)", "2: M1 MO/7 (4 pcs)"]);
  assert.deepEqual([startBody([], NOTHING_ASKED), startBody([], { ...NOTHING_ASKED, stock: false })].map((b) => (b as { stock?: boolean }).stock), [undefined, false]);
});

test("the folded settings say in their head what is not as usual", () => {
  const l = partLine(P[0], 1), key = sheetGroups([l])[0].key;
  assert.equal(settingsText([l], NOTHING_ASKED, EDGES), "as usual");
  const said = settingsText(onSheet([l], key, "1500x6000"), { ...NOTHING_ASKED, stock: false, edge: "both", first: putFirst(FIRSTS, "due"), wishes: [{ want: "clean_end", mat: l.mat, thk: l.thk, n: 500 }] }, EDGES);
  for (const t of ["on 1500x6000", "more sheets than are there", "first: the earliest order", "3 and 0.5 mm at the edge", "1 wish"]) assert.ok(said.includes(t), `${t}: ${said}`);
});
