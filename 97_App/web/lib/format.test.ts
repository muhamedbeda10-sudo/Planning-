import { test } from "node:test";
import assert from "node:assert/strict";
import { releaseState } from "./format.ts";

test("release filters are mutually exclusive and fail closed", () => {
  assert.equal(releaseState({}), "none");
  assert.equal(releaseState({ verdict: "RELEASE NOT OK" }), "blocked");
  assert.equal(releaseState({ verdict: "RELEASE OK (3/4)" }), "blocked");
  assert.equal(releaseState({ verdict: "RELEASE OK", passed: 1, total: 2 }), "blocked");
  assert.equal(releaseState({ verdict: "RELEASE OK (3/3)" }), "ok");
});
