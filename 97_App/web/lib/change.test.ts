import assert from "node:assert/strict";
import { test } from "node:test";
import { askedText, changedLaserRows, changeProblems, laserRows, nothing, type ChangeResult } from "./change.ts";

const FIRST = "2027-01-02";                     // a Saturday
test("what was typed is said before it is sent", () => {
  assert.deepEqual(changeProblems(nothing(), FIRST), []);
  const down = (from: string, to = from) => changeProblems({ ...nothing(), laser_down: [{ machine: "BOD1", from, to }] }, FIRST);
  assert.deepEqual([down("2027-01-03"), down("2027-01-01").length, down("2026-12-31"), down("2027-01-05", "2027-01-04"), down("")].map((x) => (Array.isArray(x) ? x.length : x)), [0, 1, 1, 1, 1]);
  const u = { model: "M1", so: "", TN: 1, CB: 0, TC: 0, CF: 0, due: "2027-01-03" };
  assert.deepEqual([u, { ...u, model: "" }, { ...u, TN: 0 }, { ...u, TN: 1.5 }].map((x) => changeProblems({ ...nothing(), urgent: [x] }, FIRST).length), [0, 1, 1, 1]);
  const f = { model: "M1", so: "S", mo: "1", due: "2027-01-03" };
  assert.deepEqual(changeProblems({ ...nothing(), first: [f, f, { ...f, model: "" }] }, FIRST), ["Order of the plan 2: it is picked twice", "Order of the plan 3: pick the order"]);
});
test("what changed in one line", () => {
  assert.equal(askedText({ laser_down: [{ machine: "BOD1", from: "2027-01-03", to: "2027-01-04" }], first: [{ model: "M1", so: "S", mo: "", due: "2027-01-05" }], urgent: [] }), "Bodor 1 is down Sun 03-Jan to Mon 04-Jan; M1 S is urgent, by Tue 05-Jan");
});
test("a laser's hours stand beside what they are now, and only what got worse is marked", () => {
  const d = (laser: string, minutes: number, down = false) => ({ date: "2027-01-03", day: "03-Jan Sun", laser, name: laser, sheets: 1, pieces: 1, minutes, down });
  const r = { laser_hours: { BOD1: 22, BOD2: 22 }, lasers: { now: { days: [d("BOD1", 1500), d("BOD2", 1500)], not_cut: [] }, keep: { days: [d("BOD1", 0, true), d("BOD2", 2400)], not_cut: [] }, again: { days: [d("BOD1", 0, true), d("BOD2", 1500)], not_cut: [] } } } as unknown as ChangeResult;
  const rows = laserRows(r);
  assert.deepEqual(rows.map((x) => [x.laser, x.now, x.keep, x.again, x.down, x.over]), [["BOD1", 25, 0, 0, true, []], ["BOD2", 25, 40, 25, false, ["keep"]]]);
  assert.equal(changedLaserRows(rows, "again").length, 1);
  assert.deepEqual(laserRows({ ...r, lasers: { error: "x" } }), []);
});
