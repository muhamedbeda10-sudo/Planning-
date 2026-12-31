// What stands on every screen: each button, link, field, tab, head of a table and heading, read in a real browser from
// a planner that runs. Read the version before a change and the version after it, and hold the two side by side: a
// function that got lost on the way is a line that is only on one side (docs/tests.md).
//   node tools/screens.mjs read http://127.0.0.1:8765/planning before.json
//   node tools/screens.mjs diff before.json after.json
// Playwright is not a package of this folder: PLAYWRIGHT names where it is (default: the folder of the global packages).
import { createRequire } from "node:module";
import { readFileSync, writeFileSync } from "node:fs";
import { execFileSync } from "node:child_process";

const [, , what, a, b] = process.argv;

/** Runs in the page: what a person can press, fill in or read as a head, one line each. Figures become #, so two plans give the same line. */
function seen() {
  const vis = (e) => { const r = e.getBoundingClientRect(); const c = getComputedStyle(e); return r.width > 0 && r.height > 0 && c.visibility !== "hidden"; };
  const clean = (s) => (s ?? "").replace(/\s+/g, " ").trim().replace(/\d[\d.,]*/g, "#").slice(0, 90);
  const name = (e) => {
    const by = e.getAttribute("aria-labelledby")?.split(" ").map((i) => document.getElementById(i)?.textContent).join(" ");
    return clean(e.getAttribute("aria-label") || by || (e.labels && [...e.labels].map((l) => l.textContent).join(" ")) || (e.matches("input,select,textarea") ? "" : e.textContent) || e.getAttribute("placeholder") || e.title);
  };
  const out = new Set();
  for (const e of document.querySelectorAll("button,a[href],input:not([type=hidden]),select,textarea,summary,[role=tab],[role=button],[role=radio],[role=switch],[role=checkbox]")) {
    if (!vis(e) && e.type !== "file") continue;
    const kind = e.getAttribute("role") || (e.tagName === "A" ? (e.hasAttribute("download") ? "file" : "link") : e.tagName === "INPUT" ? `input ${e.type}` : e.tagName.toLowerCase());
    out.add(`${kind}: ${name(e)}${e.tagName === "SELECT" ? ` [${[...e.options].slice(0, 12).map((o) => clean(o.textContent)).filter((x, i, l) => l.indexOf(x) === i).join(" | ")}]` : ""}`);
  }
  for (const e of document.querySelectorAll("h1,h2,h3,h4,[role=heading],th,[role=columnheader],.kpi,.hd-fig")) if (vis(e)) out.add(`${e.matches("th,[role=columnheader]") ? "head" : e.matches(".kpi,.hd-fig") ? "figure" : "title"}: ${clean(e.textContent)}`);
  return [...out].filter((x) => !x.endsWith(": ")).sort();
}

async function read(base, file) {
  const root = process.env.PLAYWRIGHT ?? execFileSync("npm", ["root", "-g"], { encoding: "utf8" }).trim();
  const { chromium } = createRequire(`${root}/`)("playwright");
  const browser = await chromium.launch();
  const faults = [];
  const plans = (await (await fetch(`${base}/api/plans`)).json()).sort((x, y) => y.mtime - x.mtime);
  const at = plans[0] ? `/plans/view/?path=${encodeURIComponent(plans[0].path)}` : null;
  const routes = [["Plans", "/"], ["Today", "/today/"], ["Projects", "/projects/"], ["New plan", "/new/"], ["Manual", "/new/?method=manual"], ["Free nesting", "/free-nest/"], ["Nesting lab", "/nesting-lab/"], ["Settings", "/settings/"],
    ...(at ? ["overview", "days", "nesting", "actuals", "check"].map((t) => [`Plan ${t}`, `${at}&tab=${t}`]) : [])];
  const pages = {};
  const queue = [...routes];
  const one = async () => {
    const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
    page.on("pageerror", (e) => faults.push(`${page.url()}: ${e.message}`));
    page.on("console", (m) => { if (m.type() === "error") faults.push(`${page.url()}: ${m.text()}`); });
    for (let next = queue.shift(); next; next = queue.shift()) {
      const [name, url] = next;
      await page.goto(base + url, { waitUntil: "load" });
      await page.waitForTimeout(3500);
      pages[name] = await page.evaluate(seen);
      if (await page.evaluate(() => document.documentElement.scrollWidth > innerWidth)) pages[name].push("FAULT: the page is wider than the window");
    }
  };
  await Promise.all([one(), one(), one(), one()]);
  await browser.close();
  writeFileSync(file, JSON.stringify({ pages: Object.fromEntries(routes.map(([n]) => [n, pages[n]])), faults: [...new Set(faults)] }, null, 1));
  for (const [n] of routes) console.log(`${n}: ${pages[n].length}`);
  console.log(faults.length ? `FAULTS\n${[...new Set(faults)].join("\n")}` : "no faults");
}

function diff(one, two) {
  const [x, y] = [one, two].map((f) => JSON.parse(readFileSync(f, "utf8")).pages);
  for (const n of new Set([...Object.keys(x), ...Object.keys(y)])) {
    const p = x[n] ?? [], q = y[n] ?? [];
    const gone = p.filter((l) => !q.includes(l)), come = q.filter((l) => !p.includes(l));
    if (gone.length || come.length) console.log(`\n== ${n}\n${gone.map((l) => `- ${l}`).join("\n")}\n${come.map((l) => `+ ${l}`).join("\n")}`);
  }
}

if (what === "read" && a && b) await read(a.replace(/\/$/, ""), b);
else if (what === "diff" && a && b) diff(a, b);
else { console.error("read <address> <file> | diff <file> <file>"); process.exit(2); }
