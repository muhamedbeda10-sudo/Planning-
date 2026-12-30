// What the Nesting lab screen works out by itself (no server, no React): the trial one click starts, what tells trials apart,
// and how a figure of a trial reads. The figures themselves always come from the server (core/nest_lab.py).
import { wayTitle } from "./nestWays.ts";

export type Goal = "complete" | "sheets" | "programs" | "utilisation" | "cut_length" | "pierces" | "pulled";
export type TrialStatus = "configured" | "queued" | "running" | "done" | "failed";

export interface TrialConfig {
  model: string; units: number; stocks?: string[] | null; assemblies?: string[] | null; sheet?: string | null;
  later?: [string, number, number][]; seconds?: number; seed?: number; engine?: string | null; profile?: string | null;
  /** only a trial made before 2026-12-30 has these two: a person picked the way then. The server refuses them now */
  strategy?: string; kit?: number | null;
}
export const USUAL_SECONDS = 2;     // of search, for one sheet (engine/nestlab/copilot/lab.py Config.seconds)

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

/** The trial of the form. What is not set is left out, so the server's own defaults hold. */
export function trialConfig(f: {
  model: string; units: number; stocks: string[]; assemblies: string[]; sheet: string; seconds: number | null; later: { model: string; units: number }[];
}): TrialConfig {
  const later = f.later.filter((l) => l.model && l.units > 0).map((l, i): [string, number, number] => [l.model, l.units, i + 1]);
  return {
    model: f.model, units: f.units,
    ...(f.stocks.length ? { stocks: f.stocks } : {}),
    ...(f.assemblies.length ? { assemblies: f.assemblies } : {}),
    ...(f.sheet ? { sheet: f.sheet } : {}),
    ...(f.seconds ? { seconds: f.seconds } : {}),
    ...(later.length ? { later } : {}),
  };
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
    c.strategy ? wayTitle(c.strategy) : "",
    c.kit ? `${c.kit} unit${c.kit === 1 ? "" : "s"} repeated` : "",
    c.stocks?.length ? [...c.stocks].sort(byStock).join(", ") : "all thicknesses",
    c.assemblies?.length ? c.assemblies.join(" + ") : "",
    c.sheet ? `sheet ${c.sheet}` : "",
    c.later?.length ? `filled with ${c.later.map(([m, u]) => `${u} × ${m}`).join(", ")}` : "",
    c.engine ? `engine ${c.engine}` : "",
    c.seconds && c.seconds !== USUAL_SECONDS ? `${c.seconds} s of search` : "",
  ].filter(Boolean).join(" · ");
}

/** what tells a trial apart in a line: its units and its settings */
export const trialName = (c: TrialConfig) => `${c.units} units · ${settingsLine(c)}`;
