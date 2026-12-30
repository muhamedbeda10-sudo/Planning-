import { test } from "node:test";
import assert from "node:assert/strict";
import { releaseState, stamp } from "./format.ts";

test("release filters are mutually exclusive and fail closed", () => {
  assert.equal(releaseState({}), "none");
  assert.equal(releaseState({ verdict: "RELEASE NOT OK" }), "blocked");
  assert.equal(releaseState({ verdict: "RELEASE OK (3/4)" }), "blocked");
  assert.equal(releaseState({ verdict: "RELEASE OK", passed: 1, total: 2 }), "blocked");
  assert.equal(releaseState({ verdict: "RELEASE OK (3/3)" }), "ok");
});

test("a workbook's time of coming in reads as a time", () => {
  assert.equal(stamp("2026-12-29_163833"), "29-Dec 16:38");
  assert.equal(stamp("2026-12-29T16:41:01"), "29-Dec 16:41");
});
