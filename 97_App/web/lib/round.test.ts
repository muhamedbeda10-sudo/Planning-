import { test } from "node:test";
import assert from "node:assert/strict";
import { placeOf, projectHref, STEPS } from "./round.ts";
import type { Project } from "./projects.ts";

const project = (model: string, confirmed: string | null, open: number) => ({ model, latest: { version: 2, confirmed, open } }) as unknown as Project;

test("the round: the project that waits, then each step of the plan", () => {
  assert.equal(projectHref([]), "/projects/");
  assert.equal(projectHref([project("A", "d", 0)]), "/projects/");
  assert.equal(projectHref([project("A", "d", 0), project("B", null, 0), project("C", null, 3)]), "/projects/?model=C&version=2");
  const at = { newest: "n", next: "x", pending: [] };
  const lead = STEPS.map((s) => placeOf(s, at));
  assert.deepEqual(lead.slice(0, 2), ["/projects/", "/new/"]);
  assert.match(lead[2]!, /path=x&tab=check$/);
  assert.match(lead[3]!, /path=x$/);
  assert.match(lead[4]!, /path=n&tab=nesting$/);
  assert.match(lead[5]!, /path=n&tab=nesting&files=1$/);
  assert.match(lead[6]!, /path=n&tab=actuals$/);
  assert.equal(placeOf("Nest", {}), null);
});
