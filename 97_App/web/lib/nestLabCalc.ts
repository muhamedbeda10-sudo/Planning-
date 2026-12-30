// What the Nesting lab screen works out by itself (no server, no React): names, the trials one click starts, and how a
// figure of a trial reads. The figures themselves always come from the server (core/nest_lab.py).

export type Goal = "complete" | "sheets" | "programs" | "utilisation" | "cut_length" | "pierces" | "pulled";
export type TrialStatus = "configured" | "queued" | "running" | "done" | "failed";

export interface TrialConfig {
  model: string; units: number; strategy: string; stocks?: string[] | null; assemblies?: string[] | null; sheet?: string | null;
  kit?: number | null; later?: [string, number, number][]; seconds?: number; seed?: number; engine?: string | null; profile?: string | null;
}

export const STRATEGIES: Record<string, { title: string; hint: string }> = {
  operator: { title: "Operator", hint: "A kit repeated as in CypNest: few cutting programs" },
  repeat_fill: { title: "Repeat + fill", hint: "The repeated kit; free room is filled with the parts of later units" },
  hybrid: { title: "Full hybrid", hint: "Everything laid freely: fewest sheets, many cutting programs" },
  auto: { title: "Auto", hint: "The kit while it costs at most one sheet or 3 % more, otherwise free" },
};
export const strategyTitle = (name: string) => STRATEGIES[name]?.title ?? name;

export const GOALS: Record<Goal, { title: string; short: string; more: boolean }> = {
  complete: { title: "Complete units", short: "Complete", more: true },
  sheets: { title: "Sheets", short: "Sheets", more: false },
  programs: { title: "Cutting programs", short: "Programs", more: false },
  utilisation: { title: "Sheet use", short: "Use", more: true },
  cut_length: { title: "Cut length", short: "Cut (m)", more: false },
  pierces: { title: "Pierces", short: "Pierces", more: false },
  pulled: { title: "Later parts laid", short: "Later", more: true },
};

const SHOW: Record<Goal, number> = { complete: 0, sheets: 0, programs: 0, utilisation: 1, cut_length: 1, pierces: 0, pulled: 0 };

/** a figure of a goal as people read it: utilisation is a share on the server */
export function figure(goal: Goal, v: number | null | undefined): string {
  if (v === null || v === undefined || !Number.isFinite(v)) return "–";
  return goal === "utilisation" ? `${(v * 100).toFixed(1)}\u00a0%` : v.toLocaleString("en-US", { maximumFractionDigits: SHOW[goal] });
}

/** the distance from another trial: "+23", "−6", "+13.4 pts"; "same" for none */
export function distance(goal: Goal, v: number): string {
  const x = goal === "utilisation" ? v * 100 : v;
  const s = Math.abs(x).toLocaleString("en-US", { maximumFractionDigits: SHOW[goal] });
  if (s === "0") return "same";
  return `${x > 0 ? "+" : "−"}${s}${goal === "utilisation" ? " pts" : ""}`;
}
/** 1 = better, -1 = worse, 0 = the same */
export const better = (goal: Goal, v: number): 1 | 0 | -1 => (v === 0 ? 0 : v > 0 === GOALS[goal].more ? 1 : -1);

/** One trial for each chosen strategy. What is not set is left out, so the server's own defaults hold; a kit and later units go only to
 *  the strategies that take them (`kinds`), because the server refuses them for the others. */
export function trials(f: {
  model: string; units: number; strategies: string[]; stocks: string[]; assemblies: string[]; sheet: string; kit: number | null; seconds: number | null;
  later: { model: string; units: number }[]; kinds: { name: string; kit: boolean; pull: boolean }[];
}): TrialConfig[] {
  const later = f.later.filter((l) => l.model && l.units > 0).map((l, i): [string, number, number] => [l.model, l.units, i + 1]);
  const takes = (strategy: string) => f.kinds.find((k) => k.name === strategy);
  return f.strategies.map((strategy) => ({
    model: f.model, units: f.units, strategy,
    ...(f.stocks.length ? { stocks: f.stocks } : {}),
    ...(f.assemblies.length ? { assemblies: f.assemblies } : {}),
    ...(f.sheet ? { sheet: f.sheet } : {}),
    ...(f.kit && takes(strategy)?.kit ? { kit: f.kit } : {}),
    ...(f.seconds ? { seconds: f.seconds } : {}),
    ...(later.length && takes(strategy)?.pull ? { later } : {}),
  }));
}

/** the sheet sizes that every one of these stocks has: one size is used for all of them */
export function sharedSizes(stocks: string[], sheets: Record<string, string[]>): string[] {
  const [first, ...rest] = stocks.map((s) => sheets[s] ?? []);
  return (first ?? []).filter((z) => rest.every((r) => r.includes(z)));
}

/** a whole number in a range from what was typed; null = it is not one */
export function whole(s: string, min: number, max: number): number | null {
  const n = Number(s);
  return s.trim() !== "" && Number.isInteger(n) && n >= min && n <= max ? n : null;
}

/** '4mm MS' before '10mm MS' */
export const byStock = (a: string, b: string) => parseFloat(a) - parseFloat(b) || a.localeCompare(b);

/** what a trial did not lay, in words; null = all of the model's cut parts were laid */
export function notLaid(n: { stocks: string[]; parts: string[]; assemblies: string[] }): string | null {
  const said = [
    n.assemblies.length ? `assemblies ${n.assemblies.join(", ")}` : "",
    n.stocks.length ? `${[...n.stocks].sort(byStock).join(", ")}` : "",
    n.parts.length ? `${n.parts.length} part${n.parts.length > 1 ? "s" : ""} left out (${n.parts.join(", ")})` : "",
  ].filter(Boolean);
  return said.length ? said.join("; ") : null;
}

/** the same in a few words, for a row of the list: which parts stands in full under the hand and in the trial */
export const notLaidShort = (n: Parameters<typeof notLaid>[0]) => notLaid({ ...n, parts: [] })?.concat(n.parts.length ? `; ${n.parts.length} part${n.parts.length > 1 ? "s" : ""}` : "") ?? (n.parts.length ? `${n.parts.length} part${n.parts.length > 1 ? "s" : ""}` : null);

/** the settings of a trial in a line, without what is the default */
export function settingsLine(c: TrialConfig): string {
  return [
    c.stocks?.length ? [...c.stocks].sort(byStock).join(", ") : "all thicknesses",
    c.assemblies?.length ? c.assemblies.join(" + ") : "",
    c.sheet ? `sheet ${c.sheet}` : "",
    c.kit ? `kit of ${c.kit}` : "",
    c.later?.length ? `filled with ${c.later.map(([m, u]) => `${u} × ${m}`).join(", ")}` : "",
    c.engine ? `engine ${c.engine}` : "",
    c.seconds ? `${c.seconds} s of search` : "",
  ].filter(Boolean).join(" · ");
}
