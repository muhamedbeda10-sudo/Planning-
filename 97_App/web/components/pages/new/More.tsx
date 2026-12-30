"use client";

import { Combobox, Dialog, Field, Fold, Section, Select } from "hadi-ui";
import { api, type Backlog as Waiting, type BuildDays, type DemandPreview, type FitSettings, type OrderLine, type Assy } from "@/lib/api";
import { cameText, fileName } from "@/lib/newPlan";
import { buildDaysValid, FIT_CHANGE, FIT_SHEETS, fitChangeValid, fitSheetsValid, leadValid, PICK_METHODS } from "@/lib/planInputs";
import { useApi, type Loaded } from "@/lib/useApi";
import { NumberField, Unread } from "../bits";
import { DeletePlan } from "../DeletePlan";
import { Backlog } from "./Backlog";
import { useCompare } from "./Compare";
import { Demand, UploadButton } from "./Demand";
import { FitPicks } from "./FitPicks";
import { Limits } from "./Limits";
import { useWhatIf } from "./WhatIf";

const DAYS = [
  { value: "week", label: "The whole week (the usual)" },
  { value: "first", label: "The first days only" },
  { value: "all", label: "The whole quantity, past the week too" },
];

/** Everything about a plan that is not its week, its first day and its order of work, in a panel from the side. It is always
 *  on the page, shut or open, so that a comparison and a what-if keep what they hold. */
export function More({ open, onClose, fit, onFit, lines, lead, onLead, days, onDays, units, onUnits, models, first, onFirst, tracker, onTracker, demandId, preview, onDeleted, backlog, compare, whatIf }: {
  open: boolean; onClose: () => void;
  fit: FitSettings; onFit: (f: FitSettings) => void; lines: OrderLine[];
  lead: number; onLead: (n: number) => void; days: BuildDays; onDays: (d: BuildDays) => void;
  units: Record<Assy, number>; onUnits: (u: Record<Assy, number>) => void; models: string[] | null; first: string[]; onFirst: (m: string[]) => void;
  tracker: string; onTracker: (id: string) => void;
  demandId: string; preview: Loaded<DemandPreview>; onDeleted: () => void; backlog: Loaded<Waiting>;
  compare: Parameters<typeof useCompare>[0]; whatIf: Parameters<typeof useWhatIf>[0];
}) {
  const cmp = useCompare(compare), trying = useWhatIf(whatIf);
  // the days to build: the schedule is always made for the whole demand, so a shorter build has the same days and units; what it leaves out stays open demand
  const mode = days.mode === "dates" ? "week" : days.mode;
  const bySheets = compare.value === "fit_nesting";
  return (
    <>
      <Dialog kind="drawer" open={open} onClose={onClose} title="More">
        <div className="hd-stack pg-more">
          {bySheets && (
            <Section title="By sheets a day">
              <div className="pg-two-fields">
                <NumberField label="Sheets a day" value={fit.sheets_per_day} onChange={(v) => onFit({ ...fit, sheets_per_day: v })} hint="Net. About 90 are really cut on the two lasers."
                  error={!fitSheetsValid(fit) && `A whole number, ${FIT_SHEETS[0]} to ${FIT_SHEETS[1]}`} />
                <NumberField label="Program change" unit="min" value={fit.change_min} onChange={(v) => onFit({ ...fit, change_min: v })} hint="Shown as time per day. It limits nothing."
                  error={!fitChangeValid(fit) && `${FIT_CHANGE[0]} to ${FIT_CHANGE[1]} minutes`} />
              </div>
            </Section>
          )}
          {bySheets && preview.data && <FitPicks lines={lines} value={fit} onChange={onFit} />}
          <Section title="Days">
            <div className="hd-stack">
              <NumberField label="Cutting lead" unit="days" value={lead} onChange={onLead} hint="Cut this long before the plan's date" error={!leadValid(lead) && "A whole number, 0 to 30"} />
              <Field label="Days to build"><Select value={mode} onChange={(e) => onDays(e.target.value === "first" ? { mode: "first", n: 1 } : { mode: e.target.value as "week" | "all" })} options={DAYS} /></Field>
              {days.mode === "first" && <NumberField label="How many days" value={days.n} onChange={(n) => onDays({ mode: "first", n })} hint="The rest stays open demand" error={!buildDaysValid(days) && "A whole number, 1 to 31"} />}
            </div>
          </Section>
          <Limits units={units} onUnits={onUnits} models={models} first={first} onFirst={onFirst} />
          {demandId && preview.data && preview.data.kind !== "weekly_plan" && <Tracker value={tracker} onChange={onTracker} />}
          <Demand id={demandId} preview={preview} onDeleted={onDeleted} />
          <Section title="Order of work">
            <div className="hd-stack">
              <div>{cmp.button}</div>
              <Fold title="What every method keeps">
                <div className="pg-words">
                  <p>30 of each assembly a day, nothing after its due day, TN and TC of one MO on the same day, one week, backlog first. By sheets a day is the one exception: it cuts later units ahead over the 30, and its sheets a day can move a set later. The plan lists both.</p>
                  <ul className="pg-list">{PICK_METHODS.map((m) => <li key={m.id}><b>{m.title}.</b> {m.hint}</li>)}</ul>
                </div>
              </Fold>
            </div>
          </Section>
          <Backlog backlog={backlog} />
          {trying.section}
        </div>
      </Dialog>
      {cmp.drawer}
      {trying.drawer}
    </>
  );
}

/** The due dates of a file that is not a weekly plan: a Plan Tracker. */
function Tracker({ value, onChange }: { value: string; onChange: (id: string) => void }) {
  const list = useApi("trackers", api.trackers);
  return (
    <Section title="Due dates">
      <div className="hd-stack">
        {list.error && <Unread what="The Plan Trackers" of={list} />}
        <Field label="Due dates from a Plan Tracker">
          <Combobox label="Plan Tracker" all="No due dates" value={value || null} onChange={(v) => onChange(v ?? "")}
            options={(list.data ?? []).map((t) => ({ value: t.id, label: `${t.name} · came ${cameText(t.received)}${(t.copies ?? 1) > 1 ? ` · uploaded ${t.copies} times` : ""}` }))} />
        </Field>
        <div className="hd-row">
          <UploadButton label="Upload a Tracker" onFile={async (f) => { const r = await api.uploadTracker(f); list.reload(); onChange(r.id); }} />
          {value && <DeletePlan thing="file" word what={fileName(value)} detail="The uploaded Plan Tracker (and any identical copies of it)." onDelete={() => api.deleteUpload("tracker", value)} onDone={() => { onChange(""); list.reload(); }} />}
        </div>
      </div>
    </Section>
  );
}
