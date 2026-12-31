import type { Assy, BuildDays, DemandPreview, FitSettings, PlanMethod } from "./api.ts";
import { weekOf } from "./format.ts";
import { ASSYS } from "./manual.ts";
import { DAY_UNITS_DEFAULT, FIT_DEFAULT } from "./planInputs.ts";

// What the New plan page says in plain words, apart from the screen: the names of the uploaded files, the server's warnings
// by what they are about, the step a build is on, and the settings that are not the usual ones.

// ---------------------------------------------------------------- plain names

/** An uploaded file's own name, from its id ("2026-12-30_144001__WEEK - 49 PLAN.xlsx"). */
export const fileName = (id: string) => id.split("__").pop() ?? id;
/** What a file is called in the list: its week where the name has one, else its name without the ending. */
export const fileLabel = (name: string) => weekOf(name) || name.replace(/\.(xlsx|xlsm)$/i, "");
/** "2026-12-30_144001" -> "30 Dec 14:40"; a time written another way stays as it is. */
export function cameText(received: string) {
  const m = /^(\d{4})-(\d\d)-(\d\d)[_T ](\d\d):?(\d\d)/.exec(received);
  if (!m) return received;
  const month = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"][Number(m[2]) - 1];
  return month ? `${Number(m[3])} ${month} ${m[4]}:${m[5]}` : received;
}

// ---------------------------------------------------------------- the server's warnings

/** The warnings that say an order or a model is left out of the plan (core/runner.py preview). Only a line matched here goes
 *  with "left out"; every other one, also one not known yet, stays with the rest, so none is ever dropped. */
const LEFT_OUT = [
  /^\d+ rows left out, model not in the library:/,
  /^\d+ rows left out, no oven day and no balance remark:/,
  /^Models with every cell blank \(finished\), left out of the plan:/,
];
/** The sheet holds other figures than was read of it (engine/scheduler/weekly_plan.py): said before everything else. */
const NOT_READ = [/^The rows read do not add up to .+'s Total row:/, /^row \d+ .+ units left out, the row has no BOM$/];
export function sortWarnings(warnings: string[]) {
  const notRead: string[] = [], leftOut: string[] = [], other: string[] = [];
  for (const w of warnings) (NOT_READ.some((re) => re.test(w)) ? notRead : LEFT_OUT.some((re) => re.test(w)) ? leftOut : other).push(w);
  return { notRead, leftOut, other };
}

export interface LeftOutRow { model: string; mo: string; row: number | null; why: string }
export const NO_OVEN_DAY = "No oven day", NOT_IN_LIBRARY = "Not in the library", FINISHED = "Every cell blank (finished)";
/** The orders the file has that the plan does not, each with the reason. */
export function leftOutRows(preview: Pick<DemandPreview, "weekly" | "warnings">): LeftOutRow[] {
  const blank = (preview.warnings ?? []).flatMap((w) => /^Models with every cell blank \(finished\), left out of the plan: (.+)$/.exec(w)?.[1].split(/,\s*/) ?? []);
  return [
    ...(preview.weekly?.undated ?? []).map((r) => ({ ...r, why: NO_OVEN_DAY })),
    ...(preview.weekly?.not_in_library ?? []).map((r) => ({ ...r, why: NOT_IN_LIBRARY })),
    ...blank.map((model) => ({ model, mo: "", row: null, why: FINISHED })),
  ];
}
/** Why they are left out, in one line under the count. */
export function leftOutWhy(rows: LeftOutRow[]) {
  const why = [...new Set(rows.map((r) => r.why))];
  if (why.length === 1) return why[0] === NO_OVEN_DAY ? "The file gives them no oven day" : why[0] === NOT_IN_LIBRARY ? "Their model is not in the library" : "Every cell of them is blank: finished";
  return why.map((w) => `${rows.filter((r) => r.why === w).length} ${w === FINISHED ? "finished" : w.toLowerCase()}`).join(", ");
}

// ---------------------------------------------------------------- the steps of a build

export const BUILD_STEPS = ["Read the file", "Put the units on days", "Rough nesting", "Workbook and checks"];
/** The step a build is on (0 to 3), from the lines its log has: a program's line is written when it ends (engine/runner).
 *  A line not known here changes nothing. */
export function buildStep(log: string): number {
  if (/^step: /m.test(log)) return 3;
  if (/^\s*\[[^\]]*make_demand\.py \d+ s\] exit/m.test(log) || /^(inputs fingerprint|units per assembly per day):/m.test(log)) return 2;
  if (/^\s*\[(?:[^\]\s]*\/)?(?:plan|batch_study)\.py [^\]]*\d+ s\] exit/m.test(log)) return 1;
  return 0;
}

// ---------------------------------------------------------------- settings that are not the usual ones

export interface Settings {
  method: PlanMethod; lead: number; days: BuildDays; units: Record<Assy, number>; first: string[]; usualFirst: string[];
  tracker: boolean; whatIf: boolean; fit: FitSettings;
}
const said = (n: number) => (Number.isNaN(n) ? "empty" : String(n));
const count = (n: number, one: string) => `${n} ${one}${n === 1 ? "" : "s"}`;
/** Each setting under More that differs from the usual one, in words: their count stands on the button. */
export function changedSettings(s: Settings): string[] {
  const out: string[] = [];
  if (s.lead !== 4) out.push(`Cutting lead ${said(s.lead)} days`);
  if (s.days.mode === "first") out.push(`The first ${Number.isNaN(s.days.n) ? "?" : count(s.days.n, "day")} only`);
  if (s.days.mode === "all") out.push("The whole quantity, past the week too");
  const units = ASSYS.filter((a) => s.units[a] !== DAY_UNITS_DEFAULT);
  if (units.length) out.push(`Units a day: ${units.map((a) => `${a} ${said(s.units[a])}`).join(", ")}`);
  if (s.first.join("\n") !== s.usualFirst.join("\n")) out.push(s.first.length ? `Cut first: ${s.first.join(", ")}` : "No model is cut first");
  if (s.tracker) out.push("Plan Tracker given");
  if (s.whatIf) out.push("What-if changes");
  if (s.method === "fit_nesting") {
    if (s.fit.sheets_per_day !== FIT_DEFAULT.sheets_per_day) out.push(`${said(s.fit.sheets_per_day)} sheets a day`);
    if (s.fit.change_min !== FIT_DEFAULT.change_min) out.push(`Program change ${said(s.fit.change_min)} min`);
    if (s.fit.orders_first?.length) out.push(`${count(s.fit.orders_first.length, "order")} first`);
    if (s.fit.oven_days?.length) out.push(`${count(s.fit.oven_days.length, "oven day")} typed`);
  }
  return out;
}
