// Projects (core/projects.py is the contract): what the server answers, and what the page works out of it by itself: the drawn
// shapes, the thicknesses of a drawing, the words of the questions and what an answer sends. No screen in here.

export type Curve = ["L", number, number, number, number] | ["A", number, number, number, number, number, number] | ["C", number, number, number];
export type Box = [number, number, number, number];
export type Group = "TN" | "TC" | "CF" | "CB";
export type Machine = "laser" | "saw" | "none";
export type Kind = "title" | "gap" | "defect" | "mark" | "thickness" | "no_heading" | "material" | "row" | "pieces" | "share" | "opened";
export type Value = Record<string, unknown>;

export interface Part {
  key: string; box: Box; length: number; width: number; holes: number; solid: boolean; outline: Curve[]; inside: Curve[][]; /** the insides of letters */ letters?: Curve[][];
  thickness: number | null; material: string | null; pieces: number | null; group: Group | null; assembly: string; machine: Machine;
  name: string; row: string | null; basis: "" | "model" | "others" | "typed"; models?: number; /** thickness and material of the row of today's data it is */ data?: [number | null, string]; /** its thickness comes from the parts beside it: another heading stands nearer */ led?: boolean; answered: string[]; open?: Kind; seen: number;
  /** lines that a person deleted (gone), or has marked and not cut */ erased?: { id: string; how: "gone" | "mark"; where: Where; curves: Curve[] }[];
  /** given when the list is confirmed: thickness, number and name */
  label?: string;
}
export type Where = "outline" | "inside" | "letters";
/** one line of a part as the drawing has it: a hole, the inside of a letter, or one stretch of the outline */
export interface PartLine { id: string; where: Where; curves: Curve[] }
/** what is taken off a part: {line: how}; join: the opening it left in the outline is joined straight */
export type Off = Record<string, "gone" | "mark"> & { join?: true };
/** what the drawing left out: a gap, a picture, a frame… `lines` are only to be looked at, [x1, y1, x2, y2, …] each */
export interface Aside {
  id: string; key: string; kind: string; box: Box; lines: number[][]; seen: number; can: boolean; taken: boolean;
  at?: [number, number]; size?: number; why?: string; count?: number;
}
export interface Choice { thickness?: number; material?: string; name?: string; pieces?: number; group?: Group; assembly?: string; models?: number; of?: "together"; heading?: ("above" | "nearest")[]; value: Value }
export interface Item { key: string; seen: number; part?: string; box?: Box; at?: [number, number] }
export interface Question {
  id: string; kind: Kind; items: Item[]; choices?: Choice[];
  named?: string; material?: string; size?: number; hole?: boolean; can_close?: boolean; lines?: Off; why?: string; total?: number; whole?: number; /** pieces that outlines of the size have already */ given?: number; outlines?: number; each?: number | null;
}
export interface Version { version: number; file: string; at: string; confirmed: string | null; parts: number; open: number }
export interface Project { model: string; use: number | null; latest: Version; file: string; versions: number }
export interface Reading { id: string; state: "reading" | "read" | "refused" | "kept"; file: string; why: string; model?: string | null; units?: number | null; parts?: number | null; known?: boolean | null }
/** a model of a plan: the version of its drawing the plan was made from and the one in use now, null = today's data */
export interface Drawing { model: string; version: number | null; use: number | null; /** its assemblies whose sheet parts the drawing does not show */ undrawn?: Group[]; /** pieces cut ahead that no row of the plan takes */ loose?: number }
export interface List { projects: Project[]; /** models of today's data that have no drawing yet */ without: string[]; reading: Reading | null }
export interface View {
  model: string; version: number; use: number | null; versions: Version[]; confirmed: string | null; known: boolean;
  title: { model: string | null; units: number | null }; warnings: string[]; not_read: [string, number][];
  headings: { text: string; at: [number, number]; stock: [number | null, string] | null }[];
  aside: Aside[]; parts: Part[]; out: Part[]; /** assemblies that nothing in the drawing belongs to */ missing: Group[]; questions: Question[]; sign: string;
}
export interface Answer { key: string; seen: number; value: Value | null }

export const MODEL = /^\d{5}E\d{2}M\d{2}$/;
export const MATERIALS = ["MS", "SS", "GI", "AL", "ALUZINC"];
export const ASSEMBLIES: { value: Group; label: string }[] = [
  { value: "TN", label: "TN Tank" }, { value: "TC", label: "TC Top cover" }, { value: "CF", label: "CF Core frame" }, { value: "CB", label: "CB Cable box" },
];
export const MACHINES: { value: Machine; label: string }[] = [{ value: "laser", label: "Laser" }, { value: "saw", label: "Saw" }, { value: "none", label: "Not cut" }];

// ---------------------------------------------------------------- words

export const n1 = (v: number) => String(Math.round(v * 10) / 10);
export const many = (n: number, one: string, more = `${one}s`) => `${n} ${n === 1 ? one : more}`;
export const stockText = (thickness: number | null, material: string | null) => (thickness ? `${n1(thickness)} mm ${material ?? ""}`.trim() : "no thickness");
export const sizeText = (length: number | null, width: number | null) => (length && width ? `${Math.round(length)} × ${Math.round(width)} mm` : "no size");
export const partName = (p: Part) => p.label ?? (p.name || `Part ${sizeText(p.length, p.width)}`);
/** "Tank wall · 1200 × 380 mm · 5 mm MS" */
export const partLine = (p: Part) => [p.label ?? p.name, sizeText(p.length, p.width), p.thickness ? stockText(p.thickness, p.material) : ""].filter(Boolean).join(" · ");
export const countFrom = (p: Part) => (p.basis === "model" ? "from this model" : p.basis === "others" ? `from ${many(p.models ?? 1, "other model")}` : p.basis === "typed" ? "typed" : "—");
const assemblyName = (g: Group) => ASSEMBLIES.find((a) => a.value === g)?.label.slice(3) ?? g;

const DEFECTS: Record<string, string> = {
  not_closed: "its ends do not meet", crosses_itself: "it crosses itself", contact: "two of its lines touch or cross",
  hole_outside: "a hole lies outside it", hole_in_hole: "a hole lies inside another hole", overlap: "it lies over something else that is drawn",
  oversize: "it is larger than every sheet",
};
const LEFT: Record<string, string> = {
  picture: "A picture", faces: "Outlines that touch, the faces of a view", frame: "A frame around the sheet", open: "Lines that close no outline", small: "An outline smaller than any part",
  mark: "Lines on a part that close no outline", island: "An outline inside a hole", pitch: "The circle that holes stand on",
};
/** what a thing that was left out is */
export const asideName = (a: Aside) =>
  a.kind === "gap" ? `An outline that did not close, ${a.size} mm open`
  : a.kind === "defect" ? `An outline that cannot be cut: ${DEFECTS[a.why ?? ""] ?? "as it is drawn"}`
  : `${LEFT[a.kind] ?? "Lines"}, ${many(a.count ?? a.lines.length, "line")}`;

/** the material the headings of a drawing give with no thickness, where there is just one */
export const bareMaterial = (v: View) => {
  const bare = [...new Set(v.headings.flatMap((h) => (h.stock && !h.stock[0] ? [h.stock[1]] : [])))];
  return bare.length === 1 ? bare[0] : "MS";
};

export function questionTitle(q: Question, v: View): string {
  switch (q.kind) {
    case "title": return `The title of the drawing names ${q.named}`;
    case "gap": return "An outline does not close";
    case "defect": return `An outline cannot be cut: ${DEFECTS[q.why ?? ""] ?? "as it is drawn"}`;
    case "mark": return "Lines on a part close no outline";
    case "thickness": return q.choices?.some((c) => c.heading?.length === 2) ? "Which thickness? Today's data has another than the heading" : "Which thickness? The headings do not settle it";
    case "no_heading": return "Which thickness? No heading stands near it";
    case "material": return `${q.material ?? bareMaterial(v)}: which thickness?`;
    case "row": return "Which part of today's data is it?";
    case "opened": return "A deleted line leaves the outline open";
    case "pieces": return q.choices?.length ? "How many pieces for one unit?" : `Type the pieces for one unit and the assembly of ${many(q.items.length, "part")}`;
    case "share": return q.given ? `${many(q.outlines ?? q.items.length, "outline")} of a size with ${many(q.whole ?? 0, "piece")}, ${q.total} not given yet: how many is ${q.items.length > 1 ? "each" : "it"}?`
      : `${many(q.outlines ?? q.items.length, "outline")} of one size share ${many(q.total ?? 0, "piece")}: how many is each?`;
  }
}

export function choiceLabel(q: Question, c: Choice): string {
  if (q.kind === "row") {
    if (c.of === "together") return `Drawn once for both: ${many(c.pieces ?? 0, "piece")}`;
    return [c.name, c.thickness && new Set(q.choices!.map((x) => x.thickness)).size > 1 ? `${n1(c.thickness)} mm there` : "", c.pieces ? many(c.pieces, "piece") : "", c.group ? assemblyName(c.group) : ""].filter(Boolean).join(" · ");
  }
  if (q.kind === "pieces" && c.name) return `${c.name}, ${many(c.pieces ?? 0, "piece")} · ${c.group ? assemblyName(c.group) : ""}: this size, another area in today's data`;
  if (q.kind === "pieces") return `${many(c.pieces ?? 0, "piece")} · ${c.group ? assemblyName(c.group) : ""}, from ${many(c.models ?? 1, "model")}`;
  const from = c.heading?.length === 1 ? (c.heading[0] === "above" ? ", the heading above it" : ", the nearest heading") : c.heading?.length === 2 ? (q.kind === "thickness" ? ", the heading" : ", the nearest heading") : q.kind === "thickness" ? ", today's data" : "";
  return stockText(c.thickness ?? null, c.material ?? null) + from;
}

// ---------------------------------------------------------------- what an answer sends

/** what a person has typed for one item and not saved yet */
export interface Draft { pieces?: number | null; group?: string; thickness?: number | null; material?: string }
export type Drafts = Record<string, Draft>;

export const allOf = (q: Question, value: Value): Answer[] => q.items.map((i) => ({ key: i.key, seen: i.seen, value }));
/** questions that ask the same of many places, three or more, and may be answered in one press: lines that are only marks, and outlines that
 *  cannot be cut for the same reason. Each place stays in the list of what was left out and can be taken back there */
export function alike(v: View): { id: string; text: string; press: string; questions: Question[] }[] {
  const by = new Map<string, Question[]>();
  for (const q of v.questions) if (q.kind === "mark" || q.kind === "defect") { const id = `${q.kind}:${q.why ?? ""}`; by.set(id, [...(by.get(id) ?? []), q]); }
  return [...by].filter(([, all]) => all.length > 2).map(([id, questions]) => {
    const n = questions.length, marks = questions[0].kind === "mark";
    return {
      id, questions, press: marks ? `All ${n} are only marks` : `Leave all ${n} out`,
      text: marks ? `Lines that close no outline, on ${n} parts` : `${n} outlines cannot be cut: ${DEFECTS[questions[0].why ?? ""] ?? "as they are drawn"}`,
    };
  });
}
export const oneOf = (i: { key: string; seen: number }, value: Value | null): Answer[] => [{ key: i.key, seen: i.seen, value }];
export const partKey = (p: Part) => ({ key: `part:${p.key}`, seen: p.seen });

const whole = (n: number | null | undefined): n is number => !!n && Number.isInteger(n) && n >= 1 && n <= 1000;
/** the rows of the table of pieces that are filled: pieces typed, and an assembly typed or known already */
export function piecesAnswers(items: Item[], drafts: Drafts, part: (key: string) => Part | undefined): Answer[] {
  return items.flatMap((i) => {
    const d = drafts[i.key], group = d?.group || part(i.part ?? "")?.group;
    return whole(d?.pieces) && group ? oneOf(i, { pieces: d.pieces, group }) : [];
  });
}
/** how a shared count is divided: each outline its typed number, or the even share; 0 = this outline is no part. Empty until every
 * one has a whole number and one of the size is cut */
export function shareAnswers(q: Question, drafts: Drafts): Answer[] {
  const out = q.items.map((i) => ({ i, pieces: drafts[i.key]?.pieces === undefined ? q.each : drafts[i.key].pieces }));
  return out.every((x) => x.pieces === 0 || whole(x.pieces)) && (out.some((x) => x.pieces) || q.given) ? out.flatMap((x) => oneOf(x.i, x.pieces ? { pieces: x.pieces } : { out: true })) : [];
}

// ---------------------------------------------------------------- the list and the project

export const planReads = (use: number | null) => (use ? `Version ${use}` : "Today's data");
/** what a plan's drawings say: the models made from their drawing, those that need one, and those whose drawing changed since */
export function drawingLines(all: Drawing[]) {
  const from = (v: number | null) => (v ? `version ${v}` : "the old data");
  return {
    made: all.filter((d) => d.version).map((d) => `${d.model} (version ${d.version})`),
    undrawn: all.filter((d) => d.undrawn?.length).map((d) => `${d.model}: ${d.undrawn!.map(assemblyName).join(", ")}`),
    loose: all.filter((d) => d.loose).map((d) => `${d.model}: ${many(d.loose!, "piece")}`),
    need: all.filter((d) => !d.version && !d.use).map((d) => d.model),
    changed: all.filter((d) => d.version !== d.use).map((d) => `${d.model}: the plan was made from ${from(d.version)}, ${d.use ? `version ${d.use} is in use now` : "now it is planned from the old data"}.`),
  };
}
// ---------------------------------------------------------------- several drawings at once

export interface BatchFile { at: number; name: string; state: "waits" | "reading" | "name" | "kept" | "refused" | "stopped"; why: string; id?: string; parts?: number; model?: string; version?: number; same?: boolean }
/** the model a drawing of an upload is kept under by itself, or why a person is asked. The title of the drawing decides; its file's name
 *  is only offered. Two drawings of one model in one upload: a project is one drawing, the second would take the first one's place */
export function batchModel(title: string | null, file: string, all: BatchFile[]): { model: string; ask: string } {
  const model = title ?? file.toUpperCase().match(/(?<!\d)\d{5}E\d{2}M\d{2}(?!\d)/)?.[0] ?? "";
  if (!title) return { model, ask: model ? "Its title gives no model, its file name does: is that right?" : "Its title gives no model: type it" };
  const other = all.find((f) => f.state === "kept" && f.model === title);
  return { model, ask: other ? `${title} was kept from ${other.name} in this upload. Save to put this one in its place` : "" };
}
export const batchSaid = (f: BatchFile) => (f.state === "waits" ? "Waits its turn" : f.state === "reading" ? "Reading…" : f.state === "stopped" ? "Not read: stopped"
  : f.state === "kept" ? (f.same ? `Kept already, version ${f.version}` : `Kept, version ${f.version}`) : f.why);
export const waits = (v: Version): { tone: "success" | "warning" | "info"; text: string } =>
  v.confirmed ? { tone: "success", text: "Confirmed" } : v.open ? { tone: "warning", text: `${v.open} to answer` } : { tone: "info", text: "To confirm" };

export const settled = (v: View) => v.parts.filter((p) => !p.open);
export const openIds = (v: View) => new Set(v.questions.flatMap((q) => q.items.map((i) => i.key)));
/** what was left out and is not asked about now: taken back ones too */
export const leftOut = (v: View) => { const open = openIds(v); return v.aside.filter((a) => !open.has(a.id)); };
/** answered where the drawing and today's data differ */
export const differed = (v: View) => v.parts.filter((p) => !p.open && p.data?.[0] && (p.data[0] !== p.thickness || p.data[1] !== p.material));
/** parts that wait for their pieces: nothing proposes them */
export const noCount = (v: View) => v.parts.filter((p) => !p.pieces);
export const led = (v: View) => v.parts.filter((p) => p.led);
export const onMachine = (v: View, machine: Machine) => v.parts.filter((p) => p.machine === machine);
/** "31 parts: 19 laser, 12 saw" */
export const machinesText = (v: View) => `${many(v.parts.length, "part")}: ${MACHINES.flatMap((m) => { const n = onMachine(v, m.value).length; return n ? [`${n} ${m.label.toLowerCase()}`] : []; }).join(", ")}`;
export const drawingRemarks = (v: View) =>
  [...v.warnings, v.not_read.length ? `Not read: ${v.not_read.map(([what, n]) => `${n} × ${what}`).join(", ")}` : ""].filter(Boolean).join(" · ");

/** what a question points at in the drawing: keys of parts, ids of what was left out */
export const litOf = (q: Question) => q.items.flatMap((i) => (i.part ? [i.part, ...(i.key.startsWith("left:") ? [i.key] : [])] : i.key === "title" ? [] : [i.key]));
/** its parts stand in a table, a row each, without another press */
export const hasRow = (q: Question) => q.kind === "pieces" && !q.choices?.length;
/** the question a part that is pressed leads to: the one with a row for it before any other */
export const questionOf = (v: View, id: string) => { const its = v.questions.filter((q) => litOf(q).includes(id)); return its.find(hasRow) ?? its[0]; };

/** "3 deleted, 1 marked and not cut" */
export const offText = (off: Off | { how: string }[]) => {
  const all = Array.isArray(off) ? off.map((e) => e.how) : Object.entries(off).flatMap(([k, how]) => (k === "join" ? [] : [String(how)])), n = (how: string) => all.filter((x) => x === how).length;
  return [n("gone") ? `${many(n("gone"), "line")} deleted` : "", n("mark") ? `${many(n("mark"), "line")} marked and not cut` : ""].filter(Boolean).join(", ");
};
/** the parts that a person took lines off */
export const lessLines = (v: View) => v.parts.filter((p) => p.erased?.length);

// ---------------------------------------------------------------- the drawing (DXF: y goes up; SVG: down)

const at = (cx: number, cy: number, r: number, deg: number): [number, number] => [cx + r * Math.cos((deg * Math.PI) / 180), cy + r * Math.sin((deg * Math.PI) / 180)];
const p = (x: number, y: number) => `${+x.toFixed(2)} ${+(0 - y).toFixed(2)}`;

/** one contour as an SVG path */
export function loopPath(curves: Curve[], shut = true): string {
  let out = "", end: [number, number] | null = null;
  const go = (x: number, y: number) => { if (!end || Math.hypot(end[0] - x, end[1] - y) > 0.05) out += `M${p(x, y)}`; };
  const arc = (r: number, large: boolean, cw: boolean, to: [number, number]) => { out += `A${+r.toFixed(3)} ${+r.toFixed(3)} 0 ${large ? 1 : 0} ${cw ? 1 : 0} ${p(...to)}`; end = to; };
  for (const c of curves) {
    if (c[0] === "L") {
      go(c[1], c[2]); out += `L${p(c[3], c[4])}`; end = [c[3], c[4]];
    } else if (c[0] === "C") {
      const [, cx, cy, r] = c, start: [number, number] = [cx + r, cy];
      go(...start); arc(r, false, false, [cx - r, cy]); arc(r, false, false, start);
    } else {
      const [, cx, cy, r, from, to, back] = c, sweep = (((to - from) % 360) + 360) % 360 || 360;
      const a = back ? to : from, b = back ? from : to;
      go(...at(cx, cy, r, a));
      if (sweep > 359.9) arc(r, false, !!back, at(cx, cy, r, a + (back ? -180 : 180)));
      arc(r, sweep > 180 && sweep <= 359.9, !!back, at(cx, cy, r, b));
    }
  }
  return out && (shut ? `${out}Z` : out);
}
export const curvePath = (l: PartLine) => loopPath(l.curves, l.where !== "outline");
export const partPath = (x: Pick<Part, "outline" | "inside" | "letters">) => [x.outline, ...x.inside, ...(x.letters ?? [])].map((c) => loopPath(c)).join("");
export const linePath = (l: number[]) => l.reduce((out, _, i) => (i % 2 ? out : `${out}${i ? "L" : "M"}${p(l[i], l[i + 1])}`), "");

/** the box round all of them, with room, as an SVG viewBox [x, y, width, height]; `least`: no narrower than this */
export function viewOf(boxes: Box[], room = 0.02, least = 0): Box {
  if (!boxes.length) return [0, 0, 100, 100];
  const x0 = Math.min(...boxes.map((b) => b[0])), y0 = Math.min(...boxes.map((b) => b[1])), x1 = Math.max(...boxes.map((b) => b[2])), y1 = Math.max(...boxes.map((b) => b[3]));
  const pad = Math.max(x1 - x0, y1 - y0) * room || 1, w = Math.max(x1 - x0 + 2 * pad, least), h = Math.max(y1 - y0 + 2 * pad, least / 2);
  return [(x0 + x1 - w) / 2, -(y0 + y1 + h) / 2, w, h];
}

export interface Stock { id: string; text: string; color: number | null; count: number }
export const stockId = (x: { thickness: number | null; material: string | null }) => (x.thickness ? stockText(x.thickness, x.material) : "");
/** the usual thicknesses, each with a colour of the eight: it stays that colour while answers come in and in other drawings */
const PLATES = [1, 1.5, 2, 3, 4, 5, 6, 8, 10, 12, 16, 20, 25, 30];
const colorOf = (t: number) => (PLATES.filter((x) => x < t).length % 8) + 1;
/** the thicknesses of a drawing, the thinnest first; parts with none come last */
export function stocksOf(parts: Part[]): Stock[] {
  const by = new Map<string, Part[]>();
  for (const x of parts) by.set(stockId(x), [...(by.get(stockId(x)) ?? []), x]);
  const all = [...by].sort(([a, x], [b, y]) => (a ? (b ? x[0].thickness! - y[0].thickness! || a.localeCompare(b) : -1) : 1));
  return all.map(([id, list]) => ({ id, text: id || "No thickness yet", color: id ? colorOf(list[0].thickness!) : null, count: list.length }));
}
/** what stands inside a part, short: its thickness, and the material where it is not MS */
export const shapeLabel = (x: Part) => (x.thickness ? `${n1(x.thickness)}${x.material === "MS" ? "" : ` ${x.material}`}` : "?");
