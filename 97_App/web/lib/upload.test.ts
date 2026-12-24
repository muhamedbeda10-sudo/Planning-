import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { MAX_UPLOAD_MB, tooLarge } from "./upload.ts";

test("a file over the limit is refused before it is sent, with its size", () => {
  const most = MAX_UPLOAD_MB * 1024 * 1024;
  assert.equal(tooLarge({ name: "week.xlsx", size: 300_000 }), null);
  assert.equal(tooLarge({ name: "week.xlsx", size: most }), null);
  assert.match(tooLarge({ name: "week.xlsx", size: most + 1 }) ?? "", /week\.xlsx is 31 MB.*up to 30 MB/);
});

test("the screen's limit is the server's", () => {
  const app = readFileSync(new URL("../../app.py", import.meta.url), "utf8");
  assert.equal(Number(/MAX_BODY = (\d+) \* 1024 \* 1024/.exec(app)?.[1]), MAX_UPLOAD_MB);
});
