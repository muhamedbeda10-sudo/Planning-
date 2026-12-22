// Run: npm test (node --test; the page comes from happy-dom, a dev-only library). The page's bar read as data, and a
// press played back on the real control (D178).
import { test } from "node:test";
import assert from "node:assert/strict";
import * as dom from "happy-dom";
import { pressBar, readBar } from "./pageBar.ts";

// pageBar asks what a control is by the browser's own classes
const CLASSES = ["Event", "HTMLAnchorElement", "HTMLButtonElement", "HTMLElement", "HTMLInputElement", "HTMLSelectElement", "HTMLTextAreaElement"] as const;
Object.assign(globalThis, Object.fromEntries(CLASSES.map((name) => [name, dom[name]])));
const win = new dom.Window();

/** A bar holding this markup, in the page (a press needs a control that is in it). */
function bar(html: string): Element {
  const el = win.document.createElement("div");
  el.innerHTML = html;
  win.document.body.append(el);
  return el as unknown as Element;
}
const ICON = (name: string, more = "") => `<svg class="lucide lucide-${name} ${more}"></svg>`;
/** The bar's items without their ids: an id is the item's place and label (pinned once, below). */
const read = (root: Element) => readBar(root).items.map((i) => { const item: Partial<typeof i> = { ...i }; delete item.id; return item; });

test("a button: its tone, icon, title and state", () => {
  const items = read(bar(`
    <button class="btn btn-primary" title="Start a new plan">${ICON("circle-plus")}<span>New plan</span></button>
    <button class="btn btn-ghost" disabled>${ICON("refresh-cw", "animate-spin")}Refresh</button>
    <button class="btn">Plain</button>`));
  assert.deepEqual(items, [
    { kind: "button", label: "New plan", tone: "primary", icon: "circle-plus", title: "Start a new plan" },
    { kind: "button", label: "Refresh", tone: "ghost", icon: "refresh-cw", busy: true, disabled: true },
    { kind: "button", label: "Plain", tone: "secondary" },
  ]);
});

test("an icon alone is compact and named by its aria-label; an old icon name gives way to today's", () => {
  const items = read(bar(`<button class="icon-btn" aria-label="Delete plan">${ICON("trash2", "lucide-trash-2")}</button>`));
  assert.deepEqual(items, [{ kind: "button", label: "Delete plan", tone: "ghost", icon: "trash-2", compact: true }]);
});

test("a link is a button; one without an address, and a control without a name, are left out", () => {
  const { items } = readBar(bar(`<a class="btn btn-primary" href="/x.xlsx">Excel</a><a>No address</a><button></button>`));
  assert.deepEqual(items.map((i) => i.label), ["Excel"]);
});

test("what sits under .actions goes to the bar's end", () => {
  const { items } = readBar(bar(`<button class="btn">A</button><div class="actions"><span><button class="btn">B</button></span></div>`));
  assert.deepEqual(items.map((i) => [i.label, "end" in i]), [["A", false], ["B", true]]);
});

test("a pill is text; a pill inside a button is a pressed status", () => {
  const items = read(bar(`<span class="pill pill-warn" title="2 items fail">BLOCKED 12/13</span><button><span class="pill pill-bad">BLOCKED</span></button><span class="pill">Plain</span>`));
  assert.deepEqual(items, [
    { kind: "text", label: "BLOCKED 12/13", tone: "warn", title: "2 items fail" },
    { kind: "button", label: "BLOCKED", tone: "secondary", status: "bad" },
    { kind: "text", label: "Plain", tone: "muted" },
  ]);
});

test("a select travels with its options; a pick sets it past React's own value and fires change", () => {
  const root = bar(`<select aria-label="Plans by source"><option value="all">All sources (3)</option><option value="app" selected>From the app (2)</option></select>`);
  const { items, targets } = readBar(root);
  assert.deepEqual(read(root), [{ kind: "choice", look: "select", label: "Plans by source", value: "app",
    options: [{ value: "all", label: "All sources (3)" }, { value: "app", label: "From the app (2)" }] }]);
  const select = root.querySelector("select")!;
  // React keeps the value it last saw behind a `value` of its own on the control, and drops a change it has seen
  const browser = Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, "value")!;
  const seen: string[] = [];
  Object.defineProperty(select, "value", { configurable: true, get() { return browser.get!.call(this); },
    set(v: string) { seen.push(v); browser.set!.call(this, v); } });
  let changes = 0;
  select.addEventListener("change", () => { changes += 1; });
  pressBar(targets, items[0].id, "all");
  assert.equal(select.value, "all");
  assert.deepEqual(seen, []);
  assert.equal(changes, 1);
  pressBar(targets, items[0].id, "no-such-option");
  pressBar(targets, items[0].id);
  assert.equal(select.value, "all");
  assert.equal(changes, 1);
});

test("tabs travel by data-tab with their count, and a pick clicks the tab", () => {
  const root = bar(`<div role="tablist" aria-label="Plan">
    <button role="tab" data-tab="overview" aria-selected="true">${ICON("layout-grid")}<span>Overview</span></button>
    <button role="tab" data-tab="days" aria-selected="false"><span>Days</span><span class="tab-count">5</span></button></div>`);
  const { items, targets } = readBar(root);
  assert.deepEqual(read(root), [{ kind: "choice", look: "tabs", label: "Plan", value: "overview",
    options: [{ value: "overview", label: "Overview", icon: "layout-grid" }, { value: "days", label: "Days", count: "5" }] }]);
  const clicked: string[] = [];
  for (const t of root.querySelectorAll<HTMLElement>('[role="tab"]')) t.addEventListener("click", () => clicked.push(t.dataset.tab ?? ""));
  pressBar(targets, items[0].id, "days");
  assert.deepEqual(clicked, ["days"]);
});

test("a switch travels by data-value, else by place, and a pick clicks its option", () => {
  const root = bar(`<div class="seg" aria-label="Section"><button data-value="tx" aria-pressed="true">TX</button><button data-value="machines" aria-pressed="false">Machines</button></div>
    <div class="seg" aria-label="Range"><button aria-checked="false">Day</button><button aria-checked="true">Week</button></div>`);
  const { items, targets } = readBar(root);
  assert.deepEqual(read(root), [
    { kind: "choice", look: "seg", label: "Section", value: "tx", options: [{ value: "tx", label: "TX" }, { value: "machines", label: "Machines" }] },
    { kind: "choice", look: "seg", label: "Range", value: "1", options: [{ value: "0", label: "Day" }, { value: "1", label: "Week" }] },
  ]);
  const clicked: string[] = [];
  for (const b of root.querySelectorAll("button")) b.addEventListener("click", () => clicked.push(b.textContent ?? ""));
  pressBar(targets, items[0].id, "machines");
  pressBar(targets, items[1].id, "0");
  assert.deepEqual(clicked, ["Machines", "Day"]);
});

test("a bar with something to type in is not whole; what is hidden is not read", () => {
  assert.equal(readBar(bar(`<button class="btn">A</button>`)).whole, true);
  assert.equal(readBar(bar(`<input class="ctl"><button class="btn">A</button>`)).whole, false);
  assert.equal(readBar(bar(`<textarea></textarea>`)).whole, false);
  const { items, whole } = readBar(bar(`<div hidden><input><button class="btn">Hidden</button></div><span aria-hidden="true"><button class="btn">Decor</button></span><button class="btn">Shown</button>`));
  assert.deepEqual(items.map((i) => i.label), ["Shown"]);
  assert.equal(whole, true);
});

test("an id is the item's place and its label; a long label is cut, and so is its id", () => {
  const { items } = readBar(bar(`<button class="btn">A</button><button class="btn">${"x".repeat(150)}</button>`));
  assert.equal(items[0].id, "0:A");
  assert.equal(items[1].label.length, 100);
  assert.ok(items[1].label.endsWith("…"));
  assert.equal(items[1].id, `1:${items[1].label}`);
});

test("a press clicks the real button; an id the bar no longer has, or a control that left the page, does nothing", () => {
  const root = bar(`<button class="btn">Refresh</button>`);
  const { targets } = readBar(root);
  let clicks = 0;
  root.querySelector("button")!.addEventListener("click", () => { clicks += 1; });
  pressBar(targets, "0:Refresh");
  pressBar(targets, "1:Refresh");
  assert.equal(clicks, 1);
  root.remove();
  pressBar(targets, "0:Refresh");
  assert.equal(clicks, 1);
});

test("only opted-in search inputs travel and accept typing and clearing from the host", () => {
  const root = bar('<input type="search" data-bar-search placeholder="Plan or folder…" value="a">');
  const { items, targets, whole } = readBar(root);
  assert.equal(whole, true);
  assert.equal(items[0].kind, "search");
  const input = root.querySelector("input")!;
  const received: string[] = [];
  root.addEventListener("input", () => received.push(input.value));
  for (const v of ["Week 50", "x".repeat(257), ""]) pressBar(targets, items[0].id, v);
  assert.deepEqual(received, ["Week 50", ""]);
  assert.equal(readBar(bar('<input type="search">')).whole, false);
  assert.equal(readBar(bar('<input type="password" data-bar-search>')).whole, false);
});
