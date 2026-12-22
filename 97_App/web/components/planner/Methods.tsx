"use client";

import { CalendarDays, CalendarRange, Hand, Infinity as InfinityIcon, LayoutPanelTop, type LucideIcon, Boxes } from "lucide-react";
import type { AutoPlanMethod, BuildDays, ComparePlanMethod, FitSettings, PlanMethod } from "@/lib/api";
import { Field, FieldLabel, Segmented } from "@/components/primitives";

// The plan methods (ADR 0073: one way to plan, and one way to nest: Repeat + fill, no choice), D082 build days. One fixed
// choice each; the engine holds the logic (scheduler.PLAN_METHODS, nest_modes.MODE). Hard rules for every plan method: 30 of each
// assembly per day, TN + TC of one MO on the same day, one week; the automatic methods also keep due dates and backlog
// first, the manual method (D190) only warns about late units and backlog cut after newer units.

/** the automatic plan (ADR 0073: Batch by model is the one way to plan; the manual editor starts from it) */
export const PLAN_METHODS: { id: AutoPlanMethod; title: string; hint: string; icon: LucideIcon }[] = [
  { id: "by_model", title: "Batch by model", hint: "One model's sets together, packed full days (default)", icon: Boxes },
];

/** ADR 0067 (Beda 12-12): Batch by model and Fit the nesting, the methods a comparison plans side by side. Fit the nesting
 *  is Batch by model's plan made for the operator's nesting: its days are the only ones that may pass the 30 units. */
export const COMPARE_METHODS: { id: ComparePlanMethod; title: string; hint: string; icon: LucideIcon }[] = [
  ...PLAN_METHODS,
  { id: "fit_nesting", title: "Fit the nesting", hint: "Batch by model, then each day is held to the sheets a day and a light day cuts whole later BoMs ahead (those units go over the 30 a day); a heavy BoM is split between the lasers by units", icon: LayoutPanelTop },
];

/** D190: Beda places the units on the days himself; the engine checks it and builds it like any plan */
const PICK_METHODS: { id: PlanMethod; title: string; hint: string; icon: LucideIcon }[] = [
  ...COMPARE_METHODS,
  { id: "manual", title: "Manual", hint: "You place the units on the days; the engine checks the rules and compares with Batch by model", icon: Hand },
];

/** ADR 0073: the one way to nest (the engine's nest_modes.METHOD). A plan or a free nesting made before in a way that is
 *  gone keeps that way's name where it is shown. */
export const NEST_METHOD = { id: "repeat_fill", title: "Repeat + fill" };
const NEST_NAMES_BEFORE: Record<string, string> = { operator: "Operator", hybrid: "Full hybrid", auto: "Auto" };
export const nestTitle = (id?: string | null) => (!id || id === NEST_METHOD.id ? NEST_METHOD.title : NEST_NAMES_BEFORE[id] ?? id);

/** One of a few methods: the app's switch, the picked one's line beside it. */
function MethodSwitch<T extends string>({ label, items, value, onChange }: { label: string; items: { id: T; title: string; hint: string; icon: LucideIcon }[]; value: T; onChange: (v: T) => void }) {
  const on = items.find((x) => x.id === value);
  return (
    <div className="space-y-1">
      <FieldLabel>{label}</FieldLabel>
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1.5">
        <Segmented label={label} value={value} onChange={onChange} wordsOnPhone={false}
          options={items.map((p) => ({ value: p.id, label: p.title, title: `${p.title}: ${p.hint}`, icon: <p.icon size={14} aria-hidden />, word: p.title }))} />
        {/* a phone shows the icons alone: the picked one is named here */}
        {on && <span className="text-xs text-muted min-w-0"><b className="sm:hidden font-semibold text-foreground">{on.title} · </b>{on.hint}</span>}
      </div>
    </div>
  );
}

export function PlanMethodPicker({ value, onChange }: { value: PlanMethod; onChange: (v: PlanMethod) => void }) {
  return <MethodSwitch label="Plan method" items={PICK_METHODS} value={value} onChange={onChange} />;
}

/** ADR 0067 the settings of Fit the nesting: the engine's defaults and ranges (scheduler/fit_nesting.py), held equal
 *  to it by the app's lib/domain/plannerAdvice.test.ts */
export const FIT_DEFAULT: FitSettings = { sheets_per_day: 90, change_min: 15 };
const FIT_LIMITS = { sheets_per_day: [1, 500], change_min: [0, 120] } as const;
const [SHEETS_LO, SHEETS_HI] = FIT_LIMITS.sheets_per_day, [CHANGE_LO, CHANGE_HI] = FIT_LIMITS.change_min;
const fitSheetsValid = (v: FitSettings) => Number.isInteger(v.sheets_per_day) && v.sheets_per_day >= SHEETS_LO && v.sheets_per_day <= SHEETS_HI;
const fitChangeValid = (v: FitSettings) => Number.isFinite(v.change_min) && v.change_min >= CHANGE_LO && v.change_min <= CHANGE_HI;
export function fitValid(v: FitSettings) { return fitSheetsValid(v) && fitChangeValid(v); }
/** what New plan says while the settings are not valid */
export const FIT_INVALID = `Fit the nesting: sheets a day ${SHEETS_LO}–${SHEETS_HI} (whole), program change ${CHANGE_LO}–${CHANGE_HI} minutes`;

/** The two numbers of Fit the nesting, shown while it is the plan method. */
export function FitSettingsPicker({ value, onChange }: { value: FitSettings; onChange: (v: FitSettings) => void }) {
  const badSheets = !fitSheetsValid(value), badChange = !fitChangeValid(value);
  return (
    <div className="flex flex-wrap items-start gap-x-6 gap-y-3">
      <Field label="Sheets a day" className="max-w-64"
        note={badSheets ? <span className="text-bad-fg font-semibold">Whole number {SHEETS_LO}–{SHEETS_HI}</span> : "The net sheets a day holds. About 90 are really cut on the two lasers."}>
        <input type="number" min={SHEETS_LO} max={SHEETS_HI} step={1} className="ctl ltr tabnum w-24" value={value.sheets_per_day} aria-invalid={badSheets}
          onChange={(e) => onChange({ ...value, sheets_per_day: Number(e.target.value) })} />
      </Field>
      <Field label="Program change (minutes)" className="max-w-64"
        note={badChange ? <span className="text-bad-fg font-semibold">{CHANGE_LO}–{CHANGE_HI} minutes</span> : "Shown as change time per day (programs × minutes). It limits nothing."}>
        <input type="number" min={CHANGE_LO} max={CHANGE_HI} step={1} className="ctl ltr tabnum w-24" value={value.change_min} aria-invalid={badChange}
          onChange={(e) => onChange({ ...value, change_min: Number(e.target.value) })} />
      </Field>
    </div>
  );
}

type DayMode = "week" | "first" | "all";
const DAY_MODES: { id: DayMode; title: string; hint: string; icon: LucideIcon }[] = [
  { id: "week", title: "Whole week", hint: "Every day of the plan week (default)", icon: CalendarRange },
  { id: "first", title: "First days", hint: "Only the first N working days; the rest stays open demand", icon: CalendarDays },
  { id: "all", title: "Whole quantity", hint: "Every unit, also the days after the week end", icon: InfinityIcon },
];

export function buildDaysValid(v: BuildDays) {
  return v.mode !== "first" || (Number.isInteger(v.n) && v.n >= 1 && v.n <= 31);
}

/** D082 the days the plan build makes. The schedule is always made for the whole demand, so a shorter build has the
 *  same days and units; what it leaves out stays open demand. */
export function BuildDaysPicker({ value, onChange }: { value: BuildDays; onChange: (v: BuildDays) => void }) {
  const mode: DayMode = value.mode === "dates" ? "week" : value.mode;
  const n = value.mode === "first" ? value.n : 1;
  const bad = !buildDaysValid(value);
  return (
    <div className="flex flex-wrap items-end gap-3">
      <MethodSwitch label="Days to build" items={DAY_MODES} value={mode}
        onChange={(m) => onChange(m === "first" ? { mode: "first", n } : { mode: m })} />
      {mode === "first" && (
        <label className="text-xs font-semibold text-muted flex items-center gap-1.5">
          Days
          <input type="number" min={1} max={31} step={1} className="ctl ltr tabnum w-20" value={n} aria-invalid={bad}
            onChange={(e) => onChange({ mode: "first", n: Number(e.target.value) })} />
          {bad && <span className="text-bad-fg">1–31</span>}
        </label>
      )}
    </div>
  );
}
