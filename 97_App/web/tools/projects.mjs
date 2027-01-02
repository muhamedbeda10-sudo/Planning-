// The page Projects in a real browser, against a temporary copy of the planner that runs (docs/tests.md):
//   node tools/projects.mjs http://127.0.0.1:8801/planning <the folder of that copy> [a test's name]
// It writes its own small drawings (plain DXF text, in a new temporary folder) and a made-up today's data for made-up models into
// the copy's 10_TX_Library, and puts the copy's own file back at the end. It keeps projects in that copy: never a real one (a
// folder under git is refused). Prints each test and ok / failed; 1 when one failed.
// Playwright is not a package of this folder: PLAYWRIGHT names where it is (default: the folder of the global packages).
import { createRequire } from "node:module";
import { existsSync, mkdtempSync, readFileSync, writeFileSync } from "node:fs";
import { execFileSync } from "node:child_process";
import { tmpdir } from "node:os";
import { dirname, join, resolve } from "node:path";
import assert from "node:assert/strict";

const [, , address, copy, only] = process.argv;
if (!address || !copy) { console.error("projects.mjs <address> <folder of the temporary copy> [a test's name]"); process.exit(2); }
for (let d = resolve(copy); d !== dirname(d); d = dirname(d)) if (existsSync(join(d, ".git"))) { console.error(`${copy} is under git: give a temporary copy`); process.exit(2); }
const library = join(resolve(copy), "10_TX_Library", "tx_cut_parts.csv");
const base = address.replace(/\/$/, ""), dir = mkdtempSync(join(tmpdir(), "projects-"));

// ---------------------------------------------------------------- made-up today's data: a model for each test, new at every run

const run = String(1000 + Math.floor(Math.random() * 9000));
const [UP, NONE, TWO, TWICE, RELOAD, ALL, OTHER, OTHER2, SAW, USE, TYPED, BARE, MANY1, MANY2, MANY3, LESS] = Array.from({ length: 16 }, (_, i) => `9${String(i).padStart(2, "0")}${run.slice(0, 2)}E${run.slice(2)}M11`);
const row = (id, m, thk, L, W, pieces, name, group = "TN") => [`${m}-${id}`, m, group, `${group} Tank`, name, thk, L, W, "MS", pieces, "Sheet part", "Bodor laser", "Yes"];
const pair = (m) => [row("L", m, 3, 500, 100, 2, "Bar left"), row("R", m, 3, 500, 100, 2, "Bar right")];
const walls = (m) => [row("W1", m, 5, 600, 200, 1, "Side wall"), row("W2", m, 5, 640, 200, 2, "End wall")];
const rows = [
  row("W1", UP, 5, 600, 200, 1, "Side wall"), ...pair(UP), row("N1", UP, 3, 900, 80, 2, "Strip"),
  ...walls(NONE), ...pair(TWO), ...walls(TWICE), ...walls(RELOAD), ...walls(USE), ...walls(LESS),
  row("W1", ALL, 5, 600, 200, 1, "Side wall"), row("W2", ALL, 5, 620, 200, 2, "End wall"), ...pair(ALL), row("D", ALL, 10, 400, 180, 1, "Flange", "TC"),
  row("K", ALL, 4, 250, 250, 1, "Logo plate", "TC"), row("S", ALL, 6, 300, 160, 4, "Gusset", "CF"), row("N1", ALL, 3, 900, 80, 2, "Strip"), row("N2", ALL, 3, 900, 100, 2, "Long strip"),
  row("O", OTHER, 5, 700, 250, 3, "Cover", "TC"), row("O", OTHER2, 5, 700, 250, 6, "Cover", "TC"),
  row("N1", SAW, 3, 900, 80, 2, "Strip"), row("N2", SAW, 3, 900, 100, 2, "Long strip"),
];

// ---------------------------------------------------------------- drawings: lines, circles and words

const g = (...pairs) => pairs.map(([c, v]) => `${c}\n${v}\n`).join("");
const line = (x1, y1, x2, y2) => g([0, "LINE"], [8, 0], [10, x1], [20, y1], [11, x2], [21, y2]);
const rect = (x, y, w, h) => line(x, y, x + w, y) + line(x + w, y, x + w, y + h) + line(x + w, y + h, x, y + h) + line(x, y + h, x, y);
const circle = (x, y, r) => g([0, "CIRCLE"], [8, 0], [10, x], [20, y], [40, r]);
const plate = (x, y, w, h) => rect(x, y, w, h) + circle(x + 30, y + 30, 8);      // a hole: not for the saw
const text = (s, x, y) => g([0, "TEXT"], [8, 0], [10, x], [20, y], [40, 20], [1, s]);
const gapped = (gap, x, y) => line(x, y, x + 200, y) + line(x + 200, y, x + 200, y + 100) + line(x + 200, y + 100, x, y + 100) + line(x, y + 100, x, y + gap);
function drawing(name, ...what) {
  const file = join(dir, `${name}.dxf`);
  writeFileSync(file, g([0, "SECTION"], [2, "HEADER"], [9, "$INSUNITS"], [70, 4], [0, "ENDSEC"], [0, "SECTION"], [2, "ENTITIES"]) + what.join("") + g([0, "ENDSEC"], [0, "EOF"]));
  return file;
}
const title = (m) => text(`${m} - 2U`, 0, 900);
const twoWalls = (m) => drawing(`walls-${m}`, title(m), text("5mm", 100, 300), plate(0, 0, 600, 200), plate(0, -300, 640, 200));
const twoBars = (m) => drawing(`bars-${m}`, title(m), text("3mm", 100, 300), plate(0, 0, 500, 100));
/** every kind of question but "no heading", which a drawing with any heading does not have */
const everything = () => drawing("everything", text(`${OTHER} - 5U`, 0, 900),
  text("5mm", 100, 300), plate(0, 0, 600, 200), line(200, 60, 500, 60), plate(0, -300, 620, 200), plate(0, -600, 700, 250), plate(0, -900, 800, 260),
  text("8mm", 100, -1000), plate(0, -1300, 440, 200),
  text("3mm", 1600, 300), plate(1500, 0, 500, 100), rect(1500, -300, 900, 80), rect(1500, -500, 900, 100),
  text("8mm", 2600, 300), plate(2500, 0, 400, 180),
  text("6mm", 3600, 300), plate(3500, 0, 300, 160), plate(3500, -300, 300, 160), rect(3500, -500, 700, 80), rect(3500, -700, 750, 90),
  text("S.S", 4600, 300), plate(4500, 0, 310, 150),
  gapped(0.3, 5600, 0), gapped(0.8, 5600, -300), rect(7000, 0, 300, 200), circle(7005, 100, 20),
  text("8mm", 8050, 1500), plate(8000, 0, 360, 220), plate(8700, 0, 370, 220), text("3mm", 8260, 30),
  plate(9000, -3000, 350, 210));

// ---------------------------------------------------------------- the server, asked without a screen

async function api(what, body, headers) {
  const r = await fetch(`${base}/api/projects/${what}`, body === undefined ? undefined : { method: "POST", body: body instanceof Buffer ? body : JSON.stringify(body), headers });
  const out = await r.json();
  assert.ok(r.ok, `${what}: ${out.error}`);
  return out;
}
const pause = (ms) => new Promise((done) => setTimeout(done, ms));
async function upload(file) {
  const { id } = await api("upload", readFileSync(file), { "X-Filename": file.split("/").pop() });
  let r;
  for (let i = 0; i < 600 && (r = await api(`reading?id=${id}`)).state === "reading"; i++) await pause(100);
  assert.equal(r.state, "read", r.why);
  return id;
}
const kept = async (file, m) => api("keep", { id: await upload(file), model: m });
const one = (m, version = "") => api(`one?model=${m}&version=${version}`);

// ---------------------------------------------------------------- on the screen

const root = process.env.PLAYWRIGHT ?? execFileSync("npm", ["root", "-g"], { encoding: "utf8" }).trim();
const { chromium } = createRequire(`${root}/`)("playwright");

/** a screen of its own: nothing remembered, no "What is new" over the page, its console's errors collected */
async function screen(t, query = "") {
  const context = await t.browser.newContext({ viewport: { width: 1440, height: 900 } });
  t.contexts.push(context);
  await context.addInitScript(() => localStorage.setItem("hadi.news.seen", JSON.stringify({ until: "2999-01-01", ids: {} })));
  const page = await context.newPage();
  page.setDefaultTimeout(15000);
  page.on("pageerror", (e) => t.faults.push(e.message));
  page.on("console", (m) => { if (m.type() === "error") t.faults.push(m.text()); });
  await page.goto(`${base}/projects/${query}`);
  return page;
}
const button = (page, name) => page.getByRole("button", { name, exact: true });
const panel = (page) => page.locator(".pg-project");
const confirmed = (page) => page.getByText(/^Confirmed \S/).last().waitFor();
async function choose(page, press, file) {
  const [chooser] = await Promise.all([page.waitForEvent("filechooser"), press()]);
  await chooser.setFiles(file);
}
/** press, and wait for the server's answer to be on the screen */
async function answered(page, press) {
  await Promise.all([page.waitForResponse((r) => r.url().includes("/projects/answer")), press()]);
  await page.waitForTimeout(300);
}

/** the first open question, answered on its card the way a person would */
const ANSWER = {
  title: (card) => card.getByRole("button", { name: /^Yes, it is / }),
  gap: async (card) => ((await card.getByRole("button", { name: "Close it" }).count()) ? card.getByRole("button", { name: "Close it" }) : card.getByRole("button", { name: "Leave it out" })),
  defect: (card) => card.getByRole("button", { name: "Leave it out" }),
  thickness: (card) => card.getByRole("button", { name: /^8 mm MS/ }),
  mark: (card) => card.getByRole("button", { name: "They are only marks" }),
  material: (card) => typeThickness(card),
  no_heading: (card) => typeThickness(card),
  row: (card) => card.getByRole("button", { name: /^Drawn once for both: 4 pieces/ }),
  pieces: async (card) => {
    const choice = card.getByRole("button", { name: /^3 pieces · Top cover, from 1 model/ });
    if (await choice.count()) return choice;
    for (const field of await card.getByRole("textbox", { name: /^Pieces a unit, / }).all()) { await field.fill("2"); await field.press("Tab"); }
    const all = card.getByLabel("Assembly for every row that has none");
    if (await all.count()) await all.selectOption("TC");
    else await card.getByRole("combobox", { name: /^Assembly, / }).selectOption("TC");
    return card.getByRole("button", { name: /^Save \d+ parts?$/ });
  },
  share: async (card) => {
    const [first, second] = await card.getByRole("textbox").all();
    await first.fill("3"); await first.press("Tab"); await second.fill("1"); await second.press("Tab");
    return card.getByRole("button", { name: "Save", exact: true });
  },
};
async function typeThickness(card) {
  const field = card.getByRole("textbox", { name: /thickness/i });
  await field.fill("4"); await field.press("Tab");
  return card.getByRole("button", { name: "Use it" });
}
async function answerAll(page) {
  const seen = new Set();
  for (let i = 0; i < 40 && (await page.locator(".pg-q").count()); i++) {
    const card = page.locator(".pg-q").first(), kind = await card.getAttribute("data-kind");
    seen.add(kind);
    const press = await ANSWER[kind](card);
    await answered(page, () => press.click());
  }
  await page.getByText("Nothing needs an answer.").waitFor();
  return seen;
}

// ---------------------------------------------------------------- the tests

const tests = {
  async "upload to confirmed"(t) {
    const page = await screen(t);
    let presses = 0;
    const press = (l) => { presses++; return l.click(); };
    await choose(page, () => press(button(page, "Upload drawings")), drawing("up", title(UP), text("5mm", 100, 300), plate(0, 0, 600, 200), text("3mm", 1600, 300), plate(1500, 0, 500, 100), rect(1500, -300, 900, 80)));
    await page.getByRole("dialog", { name: "Keep this drawing" }).waitFor();
    assert.equal(await page.getByRole("textbox", { name: "Model" }).inputValue(), UP);
    await press(button(page, "Save"));
    await page.getByText("Needs an answer (1)").waitFor();
    await answered(page, () => press(button(page, "Drawn once for both: 4 pieces")));
    await press(button(page, "Confirm"));
    await confirmed(page);
    assert.ok((await one(UP)).confirmed);
    assert.equal(presses, 4);
    return `${presses} presses and the file picked`;
  },

  async "several drawings and their counts by a file"(t) {
    const page = await screen(t), lone = (name, m) => drawing(name, ...(m ? [title(m)] : []), text("5mm", 100, 300), plate(0, 0, 431, 217));
    const files = [lone(`many-${MANY1}`, MANY1), lone("many-2", MANY2), lone("many-none"), join(dir, "many-broken.dxf"), lone("many-again", MANY1)];
    writeFileSync(files[3], "nonsense");
    await choose(page, () => button(page, "Upload drawings").click(), files);
    await page.getByText("2 drawings of 5 kept").waitFor({ timeout: 60000 });
    await page.getByText("could not be read as a drawing").waitFor();
    await page.getByText(`${MANY1} was kept from`, { exact: false }).waitFor();
    const field = page.getByRole("textbox", { name: "Model of many-none.dxf" });
    await field.fill(MANY3); await field.press("Enter");
    await page.getByText("3 drawings of 5 kept").waitFor();
    assert.equal((await one(MANY1)).versions.length, 1);
    await button(page, "Close, leave the unnamed out").click();
    // the counts: the file as it is downloaded, two cells filled
    await page.getByText("Counts by an Excel file").click();
    const [down] = await Promise.all([page.waitForEvent("download"), page.getByRole("link", { name: "Download the parts" }).click()]);
    const xlsx = join(dir, "counts.xlsx"), fill = (pieces) => execFileSync(process.env.PYTHON ?? "python3", ["-c", `
import openpyxl, sys
b = openpyxl.load_workbook(sys.argv[1]); s = b.active; h = [c.value for c in s[1]]
for r in s.iter_rows(min_row=2):
    if r[h.index('model')].value in sys.argv[3].split(): r[h.index('pieces')].value = sys.argv[2] if not sys.argv[2].isdigit() else int(sys.argv[2]); r[h.index('assembly')].value = 'CF'
b.save(sys.argv[1])`, xlsx, pieces, `${MANY1} ${MANY2}`]);
    await down.saveAs(xlsx); fill("two");
    await choose(page, () => button(page, "Upload the filled file").click(), xlsx);
    await page.getByText("2 rows stop it").waitFor();
    await page.getByRole("dialog").getByRole("button", { name: "Close", exact: true }).first().click();
    fill("3");
    await choose(page, () => button(page, "Upload the filled file").click(), xlsx);
    await button(page, "Apply").click();
    await page.getByText("2 parts answered from counts.xlsx").waitFor();
    for (const m of [MANY1, MANY2]) { const v = await one(m); assert.deepEqual([v.parts[0].pieces, v.parts[0].group, v.questions.length, v.confirmed], [3, "CF", 0, null]); }
  },

  async "nothing open"(t) {
    await kept(twoWalls(NONE), NONE);
    const page = await screen(t, `?model=${NONE}`);
    await page.getByText("Nothing needs an answer.").waitFor();
    assert.equal(await page.getByText(/^Needs an answer/).count(), 0);
    await button(page, "Confirm").click();
    await confirmed(page);
    assert.ok(page.url().includes("version=1"), page.url());
  },

  async "lines off a part"(t) {
    await kept(twoWalls(LESS), LESS);
    const page = await screen(t, `?model=${LESS}`), part = async () => (await one(LESS)).parts.find((p) => p.length === 600), whole = await part();
    const open = async () => { await page.locator(`[data-part="${whole.key}"]`).click(); await panel(page).getByRole("button", { name: "Lines", exact: true }).first().click(); };
    const window = page.getByRole("dialog", { name: /^Lines of / }), line = (where) => window.locator(`[data-line^="${where}"]`).first(), key = async (l) => { await l.focus(); await page.keyboard.press("Enter"); };
    await open(); await key(line("i"));
    await button(window, "Mark, do not cut").click(); await key(line("o"));
    assert.ok(await button(window, "Mark, do not cut").isDisabled());      // an outline is cut or gone
    await button(window, "Delete").click(); await window.getByText("1 line deleted, 1 line marked and not cut").waitFor();
    await button(window, "Undo").click(); await window.getByText("1 line marked and not cut", { exact: true }).waitFor(); await key(line("o")); await button(window, "Delete").click();
    await answered(page, () => button(window, "Save").click());
    await page.getByText("A deleted line leaves the outline open").waitFor(); assert.ok(await button(page, "Confirm").isDisabled());
    await answered(page, () => button(page, "Bring the outline back").click()); await page.getByText(/: 1 line marked and not cut/).waitFor();      // the hole stays as it was said
    await page.getByRole("button", { name: /^Lines of / }).click(); await line("o").waitFor({ state: "attached" });
    const other = await part(); await api("answer", { model: LESS, version: 1, answers: [{ key: `part:${other.key}`, seen: other.seen, value: { machine: "laser" } }] });
    await key(line("o")); await button(window, "Delete").click(); await button(window, "Save").click(); await window.getByRole("alert").waitFor();      // another screen was first: said, and read again
    t.faults = t.faults.filter((f) => !f.includes("status of 409"));
    await key(line("o")); await button(window, "Delete").click(); await answered(page, () => button(window, "Save").click());
    await answered(page, () => button(page, "Join it with a straight line").click());
    await page.getByText("Taken off the drawing").waitFor(); await page.getByText(/: 1 line deleted, 1 line marked and not cut/).waitFor();
    const now = await part(); assert.deepEqual([now.holes, now.marks.length, now.length, now.width], [0, 1, 600, 200]);
    await page.getByRole("button", { name: /^Lines of / }).click(); await button(window, "Bring all back").click(); await answered(page, () => button(window, "Save").click());
    assert.deepEqual([(await part()).holes, (await part()).erased], [whole.holes, []]);
  },

  async "refused file"(t) {
    const page = await screen(t), before = (await api("list")).projects.length;
    const file = join(dir, "broken.dxf");
    writeFileSync(file, "nonsense");
    await choose(page, () => button(page, "Upload drawings").click(), file);
    const window = page.getByRole("dialog", { name: "The drawing was not taken" });
    await window.getByText("could not be read as a drawing").waitFor();
    await window.getByText("Nothing was kept.").waitFor();
    await choose(page, () => window.getByRole("button", { name: "Upload another file" }).click(), file);
    await window.getByText("could not be read as a drawing").waitFor();
    await window.getByRole("button", { name: "Close", exact: true }).first().click();
    await window.waitFor({ state: "detached" });
    assert.equal((await api("list")).projects.length, before);
  },

  async "two screens answer one question"(t) {
    await kept(twoBars(TWO), TWO);
    const first = await screen(t, `?model=${TWO}`), second = await screen(t, `?model=${TWO}`);
    for (const p of [first, second]) await p.getByText("Needs an answer (1)").waitFor();
    await answered(first, () => button(first, "Drawn once for both: 4 pieces").click());
    await second.getByRole("button", { name: /^Bar left · 2 pieces/ }).click();
    await second.getByText(/Another screen answered this first/).first().waitFor();
    await second.getByText("Nothing needs an answer.").waitFor();      // the page shows what is saved now
    assert.equal((await one(TWO)).parts[0].pieces, 4);
    t.faults = t.faults.filter((f) => !f.includes("status of 409"));      // the refusal itself
  },

  async "Confirm pressed twice"(t) {
    await kept(twoWalls(TWICE), TWICE);
    const page = await screen(t, `?model=${TWICE}`);
    let sent = 0;
    page.on("request", (r) => { if (r.url().includes("/projects/confirm")) sent++; });
    await button(page, "Confirm").dblclick();
    await confirmed(page);
    await page.waitForTimeout(500);
    assert.equal(sent, 1);
    assert.equal((await one(TWICE)).versions.length, 1);
  },

  async "reload while a drawing is read"(t) {
    const page = await screen(t);
    // the server has read a drawing this small in a blink: the screen is told "reading" until it was reloaded
    const busy = (route) => route.fulfill({ json: { id: new URL(route.request().url()).searchParams.get("id"), state: "reading", file: "walls.dxf", why: "" } });
    await page.route("**/api/projects/reading?*", busy);
    await choose(page, () => button(page, "Upload drawings").click(), twoWalls(RELOAD));
    await button(page, "Stop").waitFor();
    await page.reload();
    await page.getByText("Reading the drawing…").waitFor();
    await page.unroute("**/api/projects/reading?*", busy);
    await page.getByRole("dialog", { name: "Keep this drawing" }).waitFor();
    // a screen that did not send it is told, and is asked nothing
    const id = await page.evaluate(() => sessionStorage.getItem("projects-upload"));
    const other = await screen(t, "");
    await other.route("**/api/projects/list", async (route) => { const r = await route.fetch(); await route.fulfill({ json: { ...(await r.json()), reading: { id, state: "reading", file: "walls.dxf", why: "" } } }); });
    await other.reload();
    await other.getByText("Another screen's drawing is being read").waitFor();
    assert.equal(await other.getByRole("dialog").count() + (await button(other, "Stop").count()), 0);
    await button(page, "Save").click();
    await page.getByText("Nothing needs an answer.").waitFor();
  },

  async "every question kind answered"(t) {
    await kept(everything(), ALL);
    const page = await screen(t, `?model=${ALL}`);
    await page.locator(".pg-q").first().waitFor();
    const seen = await answerAll(page);
    await button(page, "Confirm").click();
    await confirmed(page);
    // no heading at all: only such a drawing asks this
    await kept(drawing("bare", plate(0, 0, 250, 130)), BARE);
    await page.goto(`${base}/projects/?model=${BARE}`);
    await page.locator(".pg-q").first().waitFor();
    for (const k of await answerAll(page)) seen.add(k);
    assert.deepEqual(Object.keys(ANSWER).filter((k) => !seen.has(k)), [], "kinds never asked");
    return `${seen.size} kinds`;
  },

  async "saw and laser"(t) {
    await kept(drawing("saw", title(SAW), text("3mm", 100, 300), rect(0, 0, 900, 80), rect(0, -200, 900, 100)), SAW);
    const page = await screen(t, `?model=${SAW}`);
    await page.getByRole("button", { name: "2 on the saw" }).waitFor();      // solid rectangles, whatever their size, with nothing asked; the settled parts are open by themselves
    const picks = panel(page).getByRole("combobox", { name: /^Machine, / });
    assert.deepEqual(await Promise.all((await picks.all()).map((p) => p.inputValue())), ["saw", "saw"]);
    await answered(page, () => picks.first().selectOption("laser"));
    await button(page, "Confirm").click();
    await confirmed(page);
    assert.deepEqual((await one(SAW)).parts.map((p) => p.machine).sort(), ["laser", "saw"]);
  },

  async "change the list and pick a version"(t) {
    await kept(twoWalls(USE), USE);
    await api("confirm", { model: USE, version: 1, sign: (await one(USE)).sign });
    const page = await screen(t, `?model=${USE}`);
    await button(page, "Change the list").click();
    await page.getByText("Nothing needs an answer.").waitFor();
    assert.ok(page.url().includes("version=2"), page.url());
    const ask = (name) => page.getByRole("alertdialog").or(page.getByRole("dialog")).getByRole("button", { name, exact: true });
    await page.getByText("Earlier versions").click();
    await button(page, "Use today's data again").click();
    await ask("Use today's data").click();
    await button(page, "Use this version").click();
    await ask("Use version 1").click();
    await page.getByText("New plans read it").waitFor();
    assert.equal((await one(USE)).use, 1);
  },

  async "typed and not saved is asked about"(t) {
    await kept(drawing("typed", plate(0, 0, 260, 130)), TYPED);
    const page = await screen(t, `?model=${TYPED}`);
    const field = page.getByRole("textbox", { name: "Thickness" });
    await field.fill("4"); await field.press("Tab");
    await page.getByRole("link", { name: "Plans", exact: true }).first().click();
    await page.getByText("Leave without saving?").waitFor();
    await button(page, "Stay").click();
    assert.ok(page.url().includes("/projects/"), page.url());
    assert.equal(await field.inputValue(), "4");
  },
};

const before = existsSync(library) ? readFileSync(library) : null;
const browser = await chromium.launch();
let failed = 0;
try {
  writeFileSync(library, ["part_id,model_id,plan_group,assembly,part_name,thk_mm,L_mm,W_mm,material,qty_per_unit,kind,machine,in_cut_set", ...rows.map((r) => r.join(","))].join("\n") + "\n");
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
      const page = t.contexts.at(-1)?.pages()[0];
      if (page) await page.screenshot({ path: join(dir, `${name.replace(/\W+/g, "-")}.png`) }).then(() => console.log(`        ${join(dir, `${name.replace(/\W+/g, "-")}.png`)}`), () => undefined);
    }
    for (const c of t.contexts) await c.close();
  }
} finally {
  await browser.close();
  if (before) writeFileSync(library, before);
}
process.exit(failed ? 1 : 0);
