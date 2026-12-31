// The weekly round and the old addresses in a real browser, against a temporary copy of the planner that runs (docs/tests.md):
//   node tools/round.mjs http://127.0.0.1:8801/planning <the folder of that copy> [a test's name]
// The copy needs at least one plan (build one on New plan first). `round` keeps a small made-up drawing as a project in the
// copy, so never give it a real one (a folder under git is refused). Prints each test and ok / failed; 1 when one failed.
// Playwright is not a package of this folder: PLAYWRIGHT names where it is (default: the folder of the global packages).
import { createRequire } from "node:module";
import { existsSync } from "node:fs";
import { execFileSync } from "node:child_process";
import { dirname, resolve, join } from "node:path";
import assert from "node:assert/strict";
import { NEWS } from "../lib/news.ts";

const [, , address, copy, only] = process.argv;
if (!address || !copy) { console.error("round.mjs <address> <folder of the temporary copy> [a test's name]"); process.exit(2); }
for (let d = resolve(copy); d !== dirname(d); d = dirname(d)) if (existsSync(join(d, ".git"))) { console.error(`${copy} is under git: give a temporary copy`); process.exit(2); }
const base = address.replace(/\/$/, "");
const OLD = /\/(free-nest|nesting-lab)\b/;

async function api(what, body, headers) {
  const r = await fetch(`${base}/api/${what}`, body === undefined ? undefined : { method: "POST", body: body instanceof Buffer ? body : JSON.stringify(body), headers });
  const out = await r.json();
  assert.ok(r.ok, `${what}: ${out.error}`);
  return out;
}

/** a project that waits for a person: one plate under a heading, not confirmed */
async function waitingProject() {
  const model = "99999E99M11";
  const g = (...pairs) => pairs.map(([c, v]) => `${c}\n${v}\n`).join("");
  const line = (x1, y1, x2, y2) => g([0, "LINE"], [8, 0], [10, x1], [20, y1], [11, x2], [21, y2]);
  const text = (s, x, y) => g([0, "TEXT"], [8, 0], [10, x], [20, y], [40, 20], [1, s]);
  const dxf = g([0, "SECTION"], [2, "HEADER"], [9, "$INSUNITS"], [70, 4], [0, "ENDSEC"], [0, "SECTION"], [2, "ENTITIES"]) + text(`${model} - 2U`, 0, 900) + text("5mm", 100, 300)
    + line(0, 0, 500, 0) + line(500, 0, 500, 200) + line(500, 200, 0, 200) + line(0, 200, 0, 0) + g([0, "CIRCLE"], [8, 0], [10, 30], [20, 30], [40, 8]) + g([0, "ENDSEC"], [0, "EOF"]);
  const { id } = await api("projects/upload", Buffer.from(dxf), { "X-Filename": "round.dxf" });
  let r;
  for (let i = 0; i < 600 && (r = await api(`projects/reading?id=${id}`)).state === "reading"; i++) await new Promise((done) => setTimeout(done, 100));
  assert.equal(r.state, "read", r.why);
  await api("projects/keep", { id, model });
  return model;
}

const root = process.env.PLAYWRIGHT ?? execFileSync("npm", ["root", "-g"], { encoding: "utf8" }).trim();
const { chromium } = createRequire(`${root}/`)("playwright");

async function screen(t, path, seen = true) {
  const context = await t.browser.newContext({ viewport: { width: 1440, height: 900 } });
  t.contexts.push(context);
  if (seen) await context.addInitScript(() => localStorage.setItem("hadi.news.seen", JSON.stringify({ until: "2999-01-01", ids: {} })));
  const page = await context.newPage();
  page.setDefaultTimeout(20000);
  page.on("pageerror", (e) => t.faults.push(e.message));
  page.on("console", (m) => { if (m.type() === "error") t.faults.push(m.text()); });
  await page.goto(base + path);
  return page;
}
const button = (page, name) => page.getByRole("button", { name, exact: true });
const hrefs = (page) => page.locator("a[href]").evaluateAll((all) => all.map((a) => a.href));

const tests = {
  async round(t) {
    const plans = await api("plans");
    assert.ok(plans.length, "the copy has no plan: build one on New plan first");
    const model = await waitingProject();
    const page = await screen(t, "/");
    const reach = (re) => page.waitForURL((u) => re.test(u.pathname + u.search));
    await button(page, "Weekly round").click();
    await reach(new RegExp(`/projects/\\?model=${model}&version=1$`));
    for (const re of [/\/new\/$/, /\/plans\/view\/\?path=.*&tab=check$/, /\/plans\/view\/\?path=[^&]*$/, /&tab=nesting$/, /&tab=nesting&files=1$/, /&tab=actuals$/]) {
      // the release check is a window: closed, then on
      const window_ = page.getByRole("dialog");
      if (await window_.count()) await window_.getByRole("button", { name: "Close", exact: true }).first().click();
      await button(page, "Next").click();
      await reach(re);
      await page.waitForTimeout(500);
    }
    return "seven steps";
  },

  async "old addresses"(t) {
    const found = new Set(NEWS.map((n) => base + n.page));
    for (const old of ["/free-nest/", "/nesting-lab/"]) {
      const page = await screen(t, old);
      await page.waitForURL((u) => u.pathname.endsWith("/nest/"));
    }
    for (const path of ["/", "/projects/", "/new/", "/nest/", "/settings/"]) {
      const page = await screen(t, path);
      await page.waitForTimeout(2500);
      for (const h of await hrefs(page)) found.add(h);
      const bell = button(page, "Notifications");
      if (await bell.count()) { await bell.click(); await page.waitForTimeout(500); for (const h of await hrefs(page)) found.add(h); await page.keyboard.press("Escape"); }
      const story = button(page, "The story of this page");
      if (await story.count()) { await story.click(); await page.waitForTimeout(2000); for (const h of await hrefs(page)) found.add(h); }
    }
    const news = await screen(t, "/", false);
    await news.waitForTimeout(2500);
    for (const h of await hrefs(news)) found.add(h);
    const links = [...found].filter((h) => h.startsWith(new URL(base).origin) && !h.includes("/api/"));
    assert.deepEqual(links.filter((h) => OLD.test(new URL(h).pathname)), [], "links to an old address");
    for (const h of links) assert.notEqual((await fetch(h)).status, 404, h);
    return `${links.length} links`;
  },
};

const browser = await chromium.launch();
let failed = 0;
for (const [name, test] of Object.entries(tests)) {
  if (only && name !== only) continue;
  const t = { browser, contexts: [], faults: [] };
  try {
    const said = await test(t);
    assert.deepEqual(t.faults, [], "errors in the console");
    console.log(`ok      ${name}${said ? ` (${said})` : ""}`);
  } catch (e) {
    failed++;
    console.log(`failed  ${name}: ${e.message.split("\n").slice(0, 6).join("\n        ")}`);
  }
  for (const c of t.contexts) await c.close();
}
await browser.close();
process.exit(failed ? 1 : 0);
