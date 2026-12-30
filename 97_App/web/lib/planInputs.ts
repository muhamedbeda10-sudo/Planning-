import type { Assy, AutoPlanMethod, BuildDays, ComparePlanMethod, DayUnits, FitSettings, PlanMethod } from "./api.ts";
import { isoDay } from "./format.ts";
import { ASSYS } from "./manual.ts";

// What a plan is built from, apart from its screen: the plan methods, their settings, the day limit, and what is valid.
// The engine holds the logic (scheduler.PLAN_METHODS, nest_modes.MODE) and checks all of it again. An empty number is NaN: it is
// not valid, so nothing is built with it, and it is never taken for 0.

export interface MethodWords<T extends string> { id: T; title: string; hint: string }

/** the automatic plan (ADR 0073: Batch by model, on the screens "One model at a time", is the one way to plan; the manual
 *  editor starts from it). The titles are the screens' words; what is sent and what the files hold keep the ids. */
export const PLAN_METHODS: MethodWords<AutoPlanMethod>[] = [
  { id: "by_model", title: "One model at a time", hint: "One model's sets together, packed full days (the usual)" },
];

/** ADR 0067 (Beda 12-12): the two methods a comparison plans side by side. "By sheets a day" (Fit the nesting) is the other's
 *  plan made for the operator's nesting: its days are the only ones that may pass the 30 units. */
export const COMPARE_METHODS: MethodWords<ComparePlanMethod>[] = [
  ...PLAN_METHODS,
  { id: "fit_nesting", title: "By sheets a day", hint: "One model at a time, then each day is held to the sheets a day and a light day cuts whole later BoMs ahead (those units go over the 30 a day); a heavy BoM is split between the lasers by units" },
];

/** D190: Beda places the units on the days himself; the engine checks it and builds it like any plan */
export const PICK_METHODS: MethodWords<PlanMethod>[] = [
  ...COMPARE_METHODS,
  { id: "manual", title: "I place them by hand", hint: "You place the units on the days; the engine checks the rules and compares with One model at a time" },
];

/** ADR 0073: the one way to nest (the engine's nest_modes.METHOD). A plan or a free nesting made before in a way that is
 *  gone keeps that way's name where it is shown. */
export const NEST_METHOD = { id: "repeat_fill", title: "Repeat + fill" };
const NEST_NAMES_BEFORE: Record<string, string> = { operator: "Operator", hybrid: "Full hybrid", auto: "Auto" };
export const nestTitle = (id?: string | null) => (!id || id === NEST_METHOD.id ? NEST_METHOD.title : NEST_NAMES_BEFORE[id] ?? id);

const within = (v: number, [lo, hi]: readonly [number, number]) => Number.isFinite(v) && v >= lo && v <= hi;
const whole = (v: number, range: readonly [number, number]) => Number.isInteger(v) && within(v, range);

/** ADR 0067 the settings of Fit the nesting: the engine's defaults and ranges (scheduler/fit_nesting.py) */
export const FIT_DEFAULT: FitSettings = { sheets_per_day: 90, change_min: 15 };
export const FIT_SHEETS = [1, 500] as const, FIT_CHANGE = [0, 120] as const;
export const fitSheetsValid = (v: FitSettings) => whole(v.sheets_per_day, FIT_SHEETS);
export const fitChangeValid = (v: FitSettings) => within(v.change_min, FIT_CHANGE);
export const fitValid = (v: FitSettings) => fitSheetsValid(v) && fitChangeValid(v);

export const leadValid = (days: number) => whole(days, [0, 30]);
/** The days a plan makes end with the file's last oven day: a first cutting day after it leaves none, and the build would say so only
 *  after minutes. Why, or null; the server refuses the same (runner.week_over). */
export function weekOver(weekly: { sheet: string; oven_days: string[] } | undefined, start: string, days: BuildDays): string | null {
  const last = weekly?.oven_days.at(-1);
  if (!weekly || !last || !start || start <= last || (days.mode !== "week" && days.mode !== "first")) return null;
  return `${weekly.sheet} ended on ${isoDay(last)}, before the first cutting day: take the new week's file, an earlier first day, or “The whole quantity” under More, Days to build`;
}
export const buildDaysValid = (v: BuildDays) => v.mode !== "first" || whole(v.n, [1, 31]);

// ---------------------------------------------------------------- day limit (Beda 03-12: 30 complete units of each assembly)

export const DAY_UNITS_DEFAULT = 30;
export const defaultDayUnits = (): Record<Assy, number> => ({ TN: DAY_UNITS_DEFAULT, CB: DAY_UNITS_DEFAULT, TC: DAY_UNITS_DEFAULT, CF: DAY_UNITS_DEFAULT });
export const dayUnitValid = (n: number) => whole(n, [0, 1000]);
export const dayUnitsValid = (u: Record<Assy, number>) => ASSYS.every((a) => dayUnitValid(u[a])) && ASSYS.some((a) => u[a] > 0);
/** what the server takes: only what differs from 30 (null = the engine default, 30 of each) */
export const dayUnitsBody = (u: Record<Assy, number>): DayUnits | null => {
  const diff = ASSYS.filter((a) => u[a] !== DAY_UNITS_DEFAULT);
  return diff.length ? { default: DAY_UNITS_DEFAULT, ...Object.fromEntries(diff.map((a) => [a, u[a]])) } : null;
};
