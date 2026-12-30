// Run: npm test (node --test). The Nesting lab screen: the trials one click starts, and how figures read.
import { test } from "node:test";
import assert from "node:assert/strict";
import { better, byStock, distance, figure, notLaid, notLaidShort, settingsLine, sharedSizes, trials, whole } from "./nestLabCalc.ts";

const form = { model: "M1", units: 30, strategies: ["operator", "hybrid"], stocks: [], assemblies: [], sheet: "", kit: null, seconds: null, later: [],
  kinds: [{ name: "operator", kit: true, pull: false }, { name: "hybrid", kit: false, pull: true }, { name: "auto", kit: true, pull: true }] };

test("one trial for each way of nesting; what is not set is left to the server", () => {
  assert.deepEqual(trials(form), [{ model: "M1", units: 30, strategy: "operator" }, { model: "M1", units: 30, strategy: "hybrid" }]);
  assert.deepEqual(trials({ ...form, strategies: ["auto"], stocks: ["4mm MS"], assemblies: ["TN"], sheet: "3000x1500", kit: 4, seconds: 5, later: [{ model: "M2", units: 6 }, { model: "", units: 3 }, { model: "M3", units: 2 }] }),
    [{ model: "M1", units: 30, strategy: "auto", stocks: ["4mm MS"], assemblies: ["TN"], sheet: "3000x1500", kit: 4, seconds: 5, later: [["M2", 6, 1], ["M3", 2, 2]] }]);
  // the server refuses a kit for a free layout and later units for the operator's way
  assert.deepEqual(trials({ ...form, kit: 4, later: [{ model: "M2", units: 6 }] }), [{ model: "M1", units: 30, strategy: "operator", kit: 4 }, { model: "M1", units: 30, strategy: "hybrid", later: [["M2", 6, 1]] }]);
});

test("a sheet size is offered only where every chosen stock has it", () => {
  const sheets = { "3mm MS": ["a", "b"], "4mm MS": ["a"], "5mm MS": ["b", "a"] };
  assert.deepEqual(sharedSizes(["3mm MS", "5mm MS"], sheets), ["a", "b"]);
  assert.deepEqual(sharedSizes(["3mm MS", "4mm MS"], sheets), ["a"]);
  assert.deepEqual(sharedSizes(["3mm MS", "2mm MS"], sheets), []); assert.deepEqual(sharedSizes([], sheets), []);
});

test("a typed number is a whole one in its range or nothing", () => {
  assert.equal(whole("30", 1, 1000), 30);
  for (const s of ["", " ", "0", "1001", "2.5", "abc", "-3"]) assert.equal(whole(s, 1, 1000), null, s);
});

test("figures and distances", () => {
  assert.equal(figure("utilisation", 0.7169), "71.7\u00a0%");
  assert.equal(figure("pierces", 2749), "2,749");
  assert.equal(figure("sheets", null), "–");
  assert.equal(distance("sheets", -6), "−6");
  assert.equal(distance("utilisation", 0.1344), "+13.4 pts");
  assert.equal(distance("cut_length", 0.01), "same");
  assert.equal(better("sheets", -6), 1); assert.equal(better("programs", 23), -1); assert.equal(better("utilisation", 0.1), 1); assert.equal(better("complete", 0), 0);
});

test("what was not laid is always said, thinner stocks first", () => {
  assert.deepEqual(["10mm MS", "2mm MS", "5mm SS", "5mm MS"].sort(byStock), ["2mm MS", "5mm MS", "5mm SS", "10mm MS"]);
  assert.equal(notLaid({ stocks: [], parts: [], assemblies: [] }), null);
  assert.equal(notLaid({ stocks: ["10mm MS", "2mm MS"], parts: ["P1"], assemblies: ["CB"] }), "assemblies CB; 2mm MS, 10mm MS; 1 part left out (P1)");
  assert.equal(notLaidShort({ stocks: [], parts: [], assemblies: [] }), null);
  assert.equal(notLaidShort({ stocks: [], parts: ["P1", "P2"], assemblies: [] }), "2 parts");
  assert.equal(notLaidShort({ stocks: ["2mm MS"], parts: ["P1", "P2"], assemblies: [] }), "2mm MS; 2 parts");
});

test("the settings of a trial in a line", () => {
  assert.equal(settingsLine({ model: "M1", units: 30, strategy: "auto" }), "all thicknesses");
  assert.equal(settingsLine({ model: "M1", units: 30, strategy: "auto", stocks: ["4mm MS"], kit: 4, later: [["M2", 6, 1]], seconds: 10 }), "4mm MS · kit of 4 · filled with 6 × M2 · 10 s of search");
});
