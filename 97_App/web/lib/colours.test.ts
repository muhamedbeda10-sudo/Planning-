import assert from "node:assert/strict";
import { readdirSync, readFileSync } from "node:fs";
import test from "node:test";

// The planner takes the library's colours as they are, as Production Control does (Beda, 31-12): none of its own over them.
const files = ["app", "components", "lib"].flatMap((d) => readdirSync(d, { recursive: true, encoding: "utf8" }).map((f) => `${d}/${f}`)).filter((f) => /\.(css|tsx?)$/.test(f) && !f.endsWith("colours.test.ts"));
const read = files.map((f) => ({ f, text: readFileSync(f, "utf8") }));
const found = (re: RegExp) => read.flatMap(({ f, text }) => (text.match(re) ?? []).map((m) => `${f}: ${m}`));

test("no colour or size of the library is written over", () => assert.deepEqual(found(/--hd-[\w-]+"?\s*\]?\s*:/g), []));
test("the provider gets no look of the planner's own", () => assert.deepEqual(found(/<HadiProvider[^>]*\blook=/g), []));
test("a colour written by hand carries a meaning, and stands in this list", () => {
  const MAY: [string, RegExp, string][] = [
    ["app/pages.css", /^\s*(?::root|html\.dark) \{ --viz-1/, "the series of a chart, a colour for each model"],
    ["app/pages.css", /^\.pg-drawings|^\.pg-large/, "a drawing's paper is white"],
    ["app/globals.css", /html\.dark \{ background: #141414/, "the library's own dark ground, before its styles are read"],
    ["app/layout.tsx", /color: "#(?:141414|f7f9f8)"/, "the library's own grounds, for the browser's bar"],
    ["components/pages/nest/SheetSketch.tsx", /hsl\(/, "a colour for each model past the eighth"],
    ["components/frame/Brand.tsx", /#1a8150/, "ATC's logo"],
  ];
  const own = read.flatMap(({ f, text }) => text.split("\n").filter((l) => /#(?!\d{3}\b)(?:[0-9a-f]{8}|[0-9a-f]{6}|[0-9a-f]{3})(?=["'`; ),}]|$)|\b(?:rgb|hsl|oklch)a?\(/i.test(l.replace(/\/\*.*?\*\/|\/\/.*$/g, "").replace(/\(#\d+[^)]*\)/g, ""))).filter((l) => !MAY.some(([file, re]) => file === f && re.test(l))).map((l) => `${f}: ${l.trim().slice(0, 90)}`));
  assert.deepEqual(own, []);
});
test("a table's wrapper keeps its display: no other rule lays out its class", () => {
  // .pg-lines was the name of two things once: a table's head, the menu and the top bar left the screen with the first scroll
  const css = readFileSync("app/pages.css", "utf8");
  const rules = css.match(/^\.pg-lines(?![\w-])[^{\n]*\{[^}]*display:[^}]*\}/gm) ?? [];
  assert.ok(rules.every((r) => /display: contents/.test(r)), rules.join("\n"));
});
