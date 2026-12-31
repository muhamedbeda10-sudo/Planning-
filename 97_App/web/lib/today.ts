import type { Borrowed, Missing } from "./api";
import { isoDay, num } from "./format.ts";

// The page Today: the plate there is against what a plan's day needs, and the programs each laser cuts next (core/today.py).

export interface TodayPlan { id: string; kind: "plan" | "free"; name: string; made: string; accepted: boolean; live: boolean; path: string | null; nested: boolean }
export interface TodayDay { day: string; nested: boolean; sheets: number; left: number }
export interface Cut { id: number; sheets: number; minutes: number | null; at: string; actor: string }
export interface ProgramPart { label: string; model: string; mo: string; assy: string; part: string; L: number; W: number; qty: number }
export interface Program {
  /** Its name with its mark: what the server finds it by. */ id: string; name: string; mark: string; day: string; machine: string;
  material: string; thk: number; sheet: string; runs: number; pieces: number; orders: { letter: string; model: string; mo: string }[]; parts: ProgramPart[];
  /** One sheet, by the plan's own rule: an estimate. */ minutes: number | null;
  file: string; check: number; missing: Missing[]; borrowed: Borrowed[]; /** its file is of before 31-12 and is not offered */ old: boolean; near?: number; near_text?: string; dxf: string | null; cut: number; left: number; cuts: Cut[];
  /** It fills the laser's next shift. */ next: boolean;
  /** Its turn on its laser, 1 first; it does not change while the day is cut. */ turn: number;
  /** The assemblies that are whole once it is cut, the ones before it and beside it cut too. */ closes: { model: string; mo: string; assy: string; units: number }[];
}
export interface Laser { machine: string; title: string; shift_h: number; programs: Program[] }
export interface Plate {
  material: string; thk: number; sheet: string;
  /** This day's sheets still to cut; `estimate`: the day is not nested, so the plan's own figure. */ need: number; estimate: boolean;
  plan_need: number; /** Kept for the accepted plans. */ reserved: number; /** Null: nobody counted it. */ have: number | null;
  counted_at: string | null; counted_by: string | null; /** The mark of the figure shown: another one after each count, cut and take-back. */ seen: string | null; short: number | null; first_short: { day: string; short: number } | null;
}
/** whole = the order that makes assemblies whole soonest, the nearest delivery first; plate = plate by plate, as nested */
export type CutOrder = "whole" | "plate";
export interface Lack { part: string; thk: number; pieces: number; /** Still to cut, with this part on it. */ programs: string[] }
export interface OpenSet { model: string; mo: string; assy: string; /** Two orders of a free nesting can be of one model. */ order: number; day: string; due: string; units: number; open: number; lacks: Lack[] }
export interface TodayView {
  order: CutOrder; /** The day's assemblies and those of the days before it, by what is recorded as cut. */ assemblies: { units: number; whole: number; open: OpenSet[] } | null;
  plans: TodayPlan[]; plan: string | null; day: string | null; days: TodayDay[]; lasers: Laser[]; stock: Plate[]; reserved_by: string[]; unread: string[];
  /** Cut of a layout this plan has no more: the day was nested again, or a new plan took it over. */ other_cuts: { id: number; program: string; day: string; sheets: number; at: string }[];
}
export interface PlateMove { at: string; actor: string; material: string; thk: number; sheet: string; what: "count" | "received" | "cut" | "taken back"; qty: number | null; program: string }

export const plateKey = (r: { material: string; thk: number; sheet: string }) => `${r.material}|${r.thk}|${r.sheet}`;
export const plateName = (r: { material: string; thk: number }) => `${r.material} ${num(r.thk)} mm`;
export const sizeText = (s: string) => s.replace("x", " × ");
export const sheets = (n: number) => `${num(n)} sheet${n === 1 ? "" : "s"}`;

/** What stands beside a sheet: whether there is enough of it, in the order it needs a look. */
export function plateAnswer(r: Plate): { tone: "danger" | "warning" | "success" | "unknown"; text: string; rank: number } {
  if (r.have === null) return { tone: "unknown", text: "Not typed: not checked", rank: r.need ? 2 : 3 };
  if (r.have < 0) return { tone: "danger", text: `${sheets(-r.have)} more cut than were counted: count again`, rank: 0 };
  if (r.short) return { tone: "danger", text: `Short ${num(r.short)}${r.have >= r.need ? ": work before it takes them" : ""}`, rank: 0 };
  if (r.first_short) return { tone: "warning", text: `Short ${num(r.first_short.short)} on ${isoDay(r.first_short.day)}`, rank: 1 };
  return { tone: "success", text: r.need || r.plan_need ? "Enough" : "Not needed in this plan", rank: r.need ? 2 : 4 };
}
/** What needs a look first, then the most needed. */
export const plateOrder = (rows: Plate[]) => [...rows].sort((a, b) => plateAnswer(a).rank - plateAnswer(b).rank || b.need - a.need || b.plan_need - a.plan_need || plateKey(a).localeCompare(plateKey(b)));

/** What is typed in a box for a whole number: empty is null, anything else that is not one from `lo` to `hi` is NaN. */
export function wholeTyped(text: string, lo: number, hi: number): number | null {
  const t = text.trim();
  if (!t) return null;
  const n = Number(t);
  return Number.isInteger(n) && n >= lo && n <= hi ? n : NaN;
}

/** "Side wall (500×400) 12, Rib 4 and 3 more parts" */
export function lacksText(lacks: Lack[]) {
  const few = lacks.slice(0, 2).map((x) => `${x.part} ${num(x.pieces)}`).join(", "), more = lacks.length - 2;
  return more > 0 ? `${few} and ${more} more part${more === 1 ? "" : "s"}` : few;
}
/** The programs the lacking parts come in, each once. */
export const programsOf = (lacks: Lack[]) => [...new Set(lacks.flatMap((x) => x.programs))];

/** Programs, sheets and hours of what is picked; the hours are an estimate, and none where a program has none. */
export function pickedText(ps: Program[]) {
  const n = ps.reduce((s, p) => s + p.left, 0), min = ps.reduce((s, p) => s + p.left * (p.minutes ?? 0), 0), unknown = ps.some((p) => p.minutes === null);
  return `${num(ps.length)} program${ps.length === 1 ? "" : "s"}, ${sheets(n)}, ${unknown ? "hours not known" : `about ${num(min / 60, 1)} h (estimate)`}`;
}
/** A day's button: "2026-12-16" -> "16-Dec Wed", as DayPicker reads it. */
export const dayLabel = (iso: string) => isoDay(iso).split(" ").reverse().join(" ");
