import { test } from "node:test";
import assert from "node:assert/strict";
import {
  alike, allOf, asideName, batchModel, batchSaid, choiceLabel, countFrom, differed, drawingLines, leftOut, litOf, loopPath, machinesText, partLine, partPath, piecesAnswers, planReads, questionOf, questionTitle,
  shapeLabel, shareAnswers, stocksOf, viewOf, waits, type Part, type Question, type Version, type View,
} from "./projects.ts";

const part = (o: Partial<Part> = {}): Part => ({
  key: "a", box: [0, 0, 100, 50], length: 100, width: 50, holes: 0, solid: true, outline: [], inside: [], thickness: 5, material: "MS", pieces: null,
  group: null, assembly: "", machine: "laser", name: "", row: null, basis: "", answered: [], seen: 1, ...o,
});
const view = (o: Partial<View> = {}) => ({ headings: [], parts: [], questions: [], aside: [], ...o }) as unknown as View;
const version = (o: Partial<Version>): Version => ({ version: 1, file: "a.dxf", at: "", confirmed: null, parts: 1, open: 0, ...o });

test("curves become one path, y turned over", () => {
  assert.equal(loopPath([["L", 0, 0, 10, 0], ["L", 10, 0, 10, 5], ["L", 10, 5, 0, 0]]), "M0 0L10 0L10 -5L0 0Z");
  assert.equal(loopPath([["C", 5, 5, 2]]), "M7 -5A2 2 0 0 0 3 -5A2 2 0 0 0 7 -5Z");
  // a quarter counter-clockwise from 0 to 90 degrees, and the same walked the other way
  assert.equal(loopPath([["A", 0, 0, 10, 0, 90, 0]]), "M10 0A10 10 0 0 0 0 -10Z");
  assert.equal(loopPath([["A", 0, 0, 10, 0, 90, 1]]), "M0 -10A10 10 0 0 1 10 0Z");
  assert.match(loopPath([["A", 0, 0, 10, 0, 270, 0]]), /^M10 0A10 10 0 1 0 /);
  assert.equal(partPath({ outline: [["L", 0, 0, 1, 0]], inside: [[["L", 0, 0, 0, 1]]] }), "M0 0L1 0ZM0 0L0 -1Z");
});

test("the view box holds every box, and never gets narrower than asked", () => {
  assert.deepEqual(viewOf([[0, 0, 100, 50]], 0.1), [-10, -60, 120, 70]);
  assert.deepEqual(viewOf([[0, 0, 10, 10]], 0.5, 1000), [-495, -255, 1000, 500]);
  assert.deepEqual(viewOf([]), [0, 0, 100, 100]);
});

test("thicknesses: thinnest first, a colour that stays, none last", () => {
  const stocks = stocksOf([part({ thickness: 8 }), part({ thickness: null }), part({ thickness: 3, material: "SS" })]);
  assert.deepEqual(stocks.map((s) => s.text), ["3 mm SS", "8 mm MS", "No thickness yet"]);
  assert.equal(stocks[2].color, null);
  assert.equal(stocksOf([part({ thickness: 8 })])[0].color, stocks[1].color);
  assert.deepEqual([shapeLabel(part()), shapeLabel(part({ material: "SS" })), shapeLabel(part({ thickness: null }))], ["5", "5 SS", "?"]);
});

test("what an answer sends", () => {
  const items = [{ key: "part:a", seen: 2, part: "a" }, { key: "part:b", seen: 3, part: "b" }];
  const q = { id: "q", kind: "share", items, total: 4, whole: 4, outlines: 2, each: 2 } as Question;
  assert.deepEqual(allOf(q, { keep: true }), [{ key: "part:a", seen: 2, value: { keep: true } }, { key: "part:b", seen: 3, value: { keep: true } }]);
  assert.deepEqual(shareAnswers(q, {}).map((a) => a.value), [{ pieces: 2 }, { pieces: 2 }]);
  assert.deepEqual(shareAnswers(q, { "part:a": { pieces: 3 }, "part:b": { pieces: 1 } }).map((a) => a.value), [{ pieces: 3 }, { pieces: 1 }]);
  assert.deepEqual(shareAnswers(q, { "part:a": { pieces: 4 }, "part:b": { pieces: 0 } }).map((a) => a.value), [{ pieces: 4 }, { out: true }]);
  assert.deepEqual(shareAnswers(q, { "part:a": { pieces: 0 }, "part:b": { pieces: 0 } }), []);
  assert.deepEqual(shareAnswers({ ...q, items: [items[0]], total: 1, whole: 4, given: 3 }, { "part:a": { pieces: 0 } }).map((a) => a.value), [{ out: true }]);      // the others have their count
  assert.deepEqual(shareAnswers(q, { "part:a": { pieces: null } }), []);
  assert.deepEqual(shareAnswers(q, { "part:a": { pieces: 1.5 } }), []);
  // a row of the table of pieces goes out once it has pieces and an assembly, typed or known
  const known = (key: string) => (key === "b" ? part({ group: "TC" }) : part());
  assert.deepEqual(piecesAnswers(items, {}, known), []);
  assert.deepEqual(piecesAnswers(items, { "part:a": { pieces: 2 }, "part:b": { pieces: 6 } }, known), [{ key: "part:b", seen: 3, value: { pieces: 6, group: "TC" } }]);
  assert.equal(piecesAnswers(items, { "part:a": { pieces: 2, group: "CF" }, "part:b": { pieces: 0 } }, known).length, 1);
});

test("the words of the questions", () => {
  const q = (o: Partial<Question>) => ({ id: "q", items: [], ...o }) as Question;
  const v = view({ headings: [{ text: "S.S", at: [0, 0], stock: [null, "SS"] }] });
  assert.equal(questionTitle(q({ kind: "material" }), v), "SS: which thickness?");
  assert.equal(questionTitle(q({ kind: "share", total: 4, whole: 4, outlines: 2 }), v), "2 outlines of one size share 4 pieces: how many is each?");
  assert.equal(questionTitle(q({ kind: "share", total: 1, whole: 4, given: 3, outlines: 1, items: [{ key: "part:a", seen: 0, part: "a" }] }), v), "1 outline of a size with 4 pieces, 1 not given yet: how many is it?");
  assert.equal(choiceLabel(q({ kind: "row" }), { of: "together", pieces: 4, value: {} }), "Drawn once for both: 4 pieces");
  assert.equal(choiceLabel(q({ kind: "row" }), { name: "Skid bar", pieces: 1, group: "TN", value: {} }), "Skid bar · 1 piece · Tank");
  assert.equal(choiceLabel(q({ kind: "pieces" }), { pieces: 6, group: "TC", models: 3, value: {} }), "6 pieces · Top cover, from 3 models");
  const two = [{ name: "Lug", thickness: 10, pieces: 1, value: {} }, { name: "Eye", thickness: 6, pieces: 2, value: {} }];
  assert.equal(choiceLabel(q({ kind: "row", choices: two }), two[1]), "Eye · 6 mm there · 2 pieces");
});

test("the words of a part, of what was left out and of a project in the list", () => {
  assert.equal(partLine(part({ name: "Tank wall", length: 1200, width: 380 })), "Tank wall · 1200 × 380 mm · 5 mm MS");
  assert.equal(countFrom(part({ basis: "others", models: 3 })), "from 3 other models");
  assert.equal(asideName({ kind: "gap", size: 0.8 } as never), "An outline that did not close, 0.8 mm open");
  assert.equal(asideName({ kind: "frame", count: 4, lines: [] } as never), "A frame around the sheet, 4 lines");
  assert.deepEqual([waits(version({ open: 2 })).text, waits(version({})).text, waits(version({ confirmed: "x" })).text], ["2 to answer", "To confirm", "Confirmed"]);
  assert.deepEqual([planReads(2), planReads(0), planReads(null)], ["Version 2", "Today's data", "Today's data"]);
});

test("where the parts are cut, and what differs from today's data", () => {
  const v = view({ parts: [part({ machine: "saw" }), part({ data: [6, "MS"] }), part({ data: [5, "MS"] })] });
  assert.equal(machinesText(v), "3 parts: 2 laser, 1 saw");
  assert.deepEqual(differed(v).map((p) => p.data![0]), [6]);
  assert.equal(choiceLabel({ id: "q", kind: "thickness", items: [] }, { thickness: 6, material: "MS", heading: ["above"], value: {} }), "6 mm MS, the heading above it");
  assert.equal(choiceLabel({ id: "q", kind: "thickness", items: [] }, { thickness: 6, material: "MS", heading: ["above", "nearest"], value: {} }), "6 mm MS, the heading");
  assert.equal(choiceLabel({ id: "q", kind: "thickness", items: [] }, { thickness: 16, material: "MS", heading: [], value: {} }), "16 mm MS, today's data");
});

test("what a question points at, and what is left out but not asked about", () => {
  assert.deepEqual(litOf({ id: "q", kind: "gap", items: [{ key: "gap:1", seen: 1 }, { key: "part:a", seen: 1, part: "a" }, { key: "title", seen: 1 }] }), ["gap:1", "a"]);
  const v = view({ aside: [{ id: "gap:1" }, { id: "frame:1" }] as View["aside"], questions: [{ id: "q", kind: "gap", items: [{ key: "gap:1", seen: 1 }] }] });
  assert.deepEqual(leftOut(v).map((a) => a.id), ["frame:1"]);
});

test("a plan says which models came from their drawing, which need one, and which changed since", () => {
  const d = drawingLines([{ model: "A", version: 1, use: 1, undrawn: ["CF", "CB"], loose: 4 }, { model: "B", version: null, use: null }, { model: "C", version: 1, use: 2 }, { model: "D", version: null, use: 1 }, { model: "E", version: 2, use: null }]);
  assert.deepEqual(d.made, ["A (version 1)", "C (version 1)", "E (version 2)"]);
  assert.deepEqual(d.need, ["B"]);
  assert.deepEqual(d.loose, ["A: 4 pieces"]);
  assert.deepEqual(d.undrawn, ["A: Core frame, Cable box"]);
  assert.deepEqual(d.changed, ["C: the plan was made from version 1, version 2 is in use now.", "D: the plan was made from the old data, version 1 is in use now.", "E: the plan was made from version 2, now it is planned from the old data."]);
});

test("several drawings at once: the title names the model, anything else is asked", () => {
  const kept = { at: 0, name: "a.dwg", state: "kept" as const, why: "", model: "12345E11M11", version: 2 };
  assert.deepEqual(batchModel("12345E11M12", "a.dwg", [kept]), { model: "12345E11M12", ask: "" });
  assert.match(batchModel("12345E11M11", "b.dwg", [kept]).ask, /kept from a\.dwg/);
  assert.deepEqual([batchModel(null, "12345e11m13 - 4U.dwg", []).model, batchModel(null, "Drawing3.dwg", []).model, batchModel(null, "9912345E11M13.dwg", []).model], ["12345E11M13", "", ""]);
  assert.ok(batchModel(null, "12345E11M13.dwg", []).ask);
  assert.deepEqual([batchSaid(kept), batchSaid({ ...kept, same: true }), batchSaid({ ...kept, state: "refused", why: "No" })], ["Kept, version 2", "Kept already, version 2", "No"]);
});

test("three questions alike have one answer, two or other reasons have none", () => {
  const q = (id: string, kind: Question["kind"], why?: string) => ({ id, kind, why, items: [{ key: id, seen: 0 }] }) as Question;
  const v = view({ questions: [q("a", "defect", "overlap"), q("b", "defect", "overlap"), q("c", "defect", "overlap"), q("d", "defect", "oversize"), q("e", "mark"), q("f", "mark"), q("g", "thickness"), q("h", "thickness"), q("i", "thickness")] });
  const all = alike(v);
  assert.deepEqual(all.map((a) => [a.press, a.questions.map((x) => x.id)]), [["Leave all 3 out", ["a", "b", "c"]]]);
  assert.match(all[0].text, /^3 outlines cannot be cut: it lies over/);
});

test("a part that is pressed leads to the question with a row for it, not to the first that names it", () => {
  const q = (o: object) => ({ id: "q", kind: "thickness", items: [{ key: "a", part: "a" }], choices: [{ value: "5" }], ...o }) as unknown as Question;
  const first = q({ id: "first" }), rows = q({ id: "rows", kind: "pieces", choices: [] });
  assert.equal(questionOf(view({ questions: [first, rows] }), "a")?.id, "rows");
  assert.equal(questionOf(view({ questions: [first] }), "a")?.id, "first");
  assert.equal(questionOf(view({ questions: [first] }), "b"), undefined);
});
