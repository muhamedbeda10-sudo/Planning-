// Run: npm test (node --test). The words of a way, and a plan's ways as its nest_blocks.csv writes them.
import { test } from "node:test";
import assert from "node:assert/strict";
import { parseWays, reasonWords, shownWays, wayTitle } from "./nestWays.ts";

test("every name of a way in words; the number of a repeated sheet is not shown", () => {
  assert.deepEqual(["free", "hybrid", "repeated +0.03", "repeated -0.04", "kit 1", "kit 2", "unit_repeat_2"].map(wayTitle),
    ["Laid freely", "Laid freely", "One full sheet repeated", "One full sheet repeated", "1 unit repeated", "2 units repeated", "2 units repeated"]);
  assert.deepEqual(["operator", "repeat_fill", "hybrid", "auto", "something else"].map(wayTitle), ["Operator", "Repeat + fill", "Laid freely", "Auto", "something else"]);
});

test("the ways of a block are read from its text", () => {
  assert.deepEqual(parseWays("hybrid 15/9; repeated +0.00 15/6; kit 2 15/3"), [
    { way: "hybrid", sheets: 15, programs: 9 }, { way: "repeated +0.00", sheets: 15, programs: 6 }, { way: "kit 2", sheets: 15, programs: 3 }]);
  assert.deepEqual(parseWays("unit_repeat_4 8/2"), [{ way: "unit_repeat_4", sheets: 8, programs: 2 }]);
  assert.deepEqual(parseWays(""), []); assert.deepEqual(parseWays("broken; hybrid 3/1"), [{ way: "hybrid", sheets: 3, programs: 1 }]);
});

test("same words and same figures show once, and the taken one is marked", () => {
  const tried = parseWays("hybrid 15/9; free 15/9; repeated +0.03 15/6; repeated -0.04 15/6; repeated -0.08 16/2; kit 2 15/3");
  assert.deepEqual(shownWays(tried, "repeated -0.04").map((w) => [w.title, w.sheets, w.programs, w.taken]), [
    ["Laid freely", 15, 9, false], ["One full sheet repeated", 15, 6, true], ["One full sheet repeated", 16, 2, false], ["2 units repeated", 15, 3, false]]);
  // the same name twice (two sheet edges): the programs say which one was taken
  assert.deepEqual(shownWays(parseWays("hybrid 15/9; hybrid 14/11"), "hybrid", 11).map((w) => w.taken), [false, true]);
  assert.deepEqual(shownWays(tried, "").map((w) => w.taken), [false, false, false, false]);
});

test("the reason of a choice names its ways in words", () => {
  assert.equal(reasonWords("repeated -0.04: 15 sheets, 6 programs, the fewest sheets"), "one full sheet repeated: 15 sheets, 6 programs, the fewest sheets");
  assert.equal(reasonWords("kit 2: 16 sheets, 3 programs; one sheet more than free for 6 programs fewer"), "2 units repeated: 16 sheets, 3 programs; one sheet more than laid freely for 6 programs fewer");
  assert.equal(reasonWords("batch per model: unit_repeat_4 8 sheets / 2 programs (hybrid 8 sheets / 5 programs)"), "batch per model: 4 units repeated 8 sheets / 2 programs (laid freely 8 sheets / 5 programs)");
  assert.equal(reasonWords("the free room of a kit search"), "the free room of a kit search");
});
