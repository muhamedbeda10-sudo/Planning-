"use client";

import { useRef, useState } from "react";
import { CalendarClock, CloudDownload, FileSpreadsheet, Loader2, Scale, Truck, Package, Layers, SlidersHorizontal, Upload, X, Plus, CircleAlert } from "lucide-react";
import { api, ASSY, type Assy, type DayUnits, type DemandPreview, type Preset, type Weights } from "@/lib/api";
import { useApi } from "@/lib/useApi";
import { bytes, isFriday } from "@/lib/format";
import { ASSY_NAME } from "@/lib/plan";
import { Badge } from "@/components/Badge";
import { DataGrid, ErrorState, TableSkeleton, type Col } from "@/components/DataTable";
import { Alert, Field, Kpi, KpiStrip, Ltr } from "@/components/primitives";
import { useToast } from "@/components/Toast";
import { DeleteButton } from "@/components/ConfirmDelete";
import type { DemandRow } from "@/lib/api";

// The inputs a plan build and a what-if simulation share: the demand file and
// its preview, the Plan Tracker (due dates), the planning objective, the
// models cut first and the first day.

/** A file button that uploads at once. */
function UploadButton({ label, onFile, busy }: { label: string; onFile: (f: File) => void; busy: boolean }) {
  const ref = useRef<HTMLInputElement>(null);
  return (
    <>
      <button type="button" className="btn btn-primary" onClick={() => ref.current?.click()} disabled={busy}>
        {busy ? <Loader2 size={15} className="animate-spin" aria-hidden /> : <Upload size={15} aria-hidden />}{label}
      </button>
      <input ref={ref} type="file" accept=".xlsx,.xlsm" hidden onChange={(e) => { const f = e.target.files?.[0]; if (f) onFile(f); e.target.value = ""; }} />
    </>
  );
}

export function DemandPicker({ value, onChange }: { value: string; onChange: (id: string) => void }) {
  const list = useApi("demand", api.demand);
  const [busy, setBusy] = useState(false);
  const toast = useToast();
  const ping = useApi("ping", api.ping);
  const connected = !!ping.data?.connected;
  const alone = !!ping.data && !connected;   // the upload shows once the ping says the planner works alone
  const [taking, setTaking] = useState(false);
  const up = async (f: File) => {
    setBusy(true);
    try { const r = await api.uploadDemand(f); list.reload(); onChange(r.id); toast(`File ${f.name} uploaded`); }
    catch (e) { toast((e as Error).message, true); }
    setBusy(false);
  };
  // D087 the week's plan comes from Production Control. Connected to it, that is its only source (Beda 03-12: the
  // plan is imported once, on its Orders Registry); the file upload is the planner's own when it works alone.
  const take = async () => {
    setTaking(true);
    try { const r = await api.demandFromMainApp(); list.reload(); onChange(r.id); toast(r.new ? `Weekly plan taken from Production Control (${r.rows ?? 0} rows)` : "Same weekly plan as before: using it"); }
    catch (e) { toast((e as Error).message, true); }
    setTaking(false);
  };
  return (
    <div className="flex flex-wrap items-end gap-3">
      {connected && (
        <button type="button" className="btn btn-primary" onClick={take} disabled={taking} title="The week's plan (oven loading days, quantities and balances) as entered in Production Control">
          {taking ? <Loader2 size={15} className="animate-spin" aria-hidden /> : <CloudDownload size={15} aria-hidden />}Take the weekly plan from Production Control
        </button>
      )}
      {alone && <UploadButton label="Upload Excel file" onFile={up} busy={busy} />}
      <Field label={connected ? "Or pick one taken before" : "Or pick a file uploaded before"} htmlFor="demand-sel" className="min-w-[18rem] flex-1 max-w-xl">
        <select id="demand-sel" className="ctl" value={value} onChange={(e) => onChange(e.target.value)} disabled={!list.data}>
          <option value="">{list.data ? (list.data.length ? "— Select —" : "No files yet") : "Loading…"}</option>
          {(list.data ?? []).map((d) => <option key={d.id} value={d.id}>{d.name} · {d.received.replace("_", " ")} · {bytes(d.size)}{(d.copies ?? 1) > 1 ? ` · uploaded ${d.copies}×` : ""}</option>)}
        </select>
      </Field>
      {value && <DeleteButton what={value.split("__").pop()!} detail="The uploaded demand file (and any identical copies of it)." iconOnly
        onDelete={() => api.deleteUpload("demand", value)} onDone={() => { onChange(""); list.reload(); }} />}
      {list.error && <Alert tone="bad">{list.error}</Alert>}
    </div>
  );
}

export function DemandPreviewView({ id, preview, error, onRetry }: { id: string; preview: DemandPreview | null; error: string | null; onRetry: () => void }) {
  if (!id) return null;
  if (error) return <ErrorState title="Could not read the demand file" detail={error} onRetry={onRetry} />;
  if (!preview) return <TableSkeleton rows={5} cols={8} />;
  const cols: Col<DemandRow>[] = [
    { key: "model", label: "Bom", className: "code font-semibold" },
    { key: "so", label: "SO", className: "code" },
    ...(["CF", "TC", "TN", "CB"] as const).map((a): Col<DemandRow> => ({ key: a, label: a, num: true, className: `assy-${a}`, title: ASSY_NAME[a] })),
    { key: "sets", label: "Sets", num: true, render: (r) => <b className="tabnum">{r.sets}</b> },
    {
      key: "status", label: "Library status", value: (r) => (r.in_library ? r.status : "NOT IN LIBRARY"),
      render: (r) => !r.in_library ? <Badge tone="danger">Not in library</Badge>
        : r.status.startsWith("COMPLETE") ? <Badge tone="success">COMPLETE</Badge>
        : <Badge tone="warning" title={r.status}>{r.status.split(" - ")[0] || "—"}</Badge>,
    },
  ];
  return (
    <div className="space-y-3">
      {preview.errors.map((e) => <Alert key={e} tone="bad">{e}</Alert>)}
      {(preview.warnings ?? []).map((w) => <Alert key={w} tone="warn">{w}</Alert>)}
      {preview.ok && <Alert tone="ok">The file is valid and ready for planning.</Alert>}
      {preview.rows && (
        <>
          <KpiStrip tight label="Demand file summary">
            <Kpi label="Models" value={preview.rows.filter((r) => r.sets).length} />
            <Kpi label="Open sets" value={preview.total_sets ?? 0} />
            {ASSY.map((a) => <Kpi key={a} label={<><Ltr>{a}</Ltr> {ASSY_NAME[a]}</>} value={preview.totals?.[a] ?? 0} />)}
          </KpiStrip>
          <DataGrid rows={preview.rows} columns={cols} rowKey={(r) => r.model + r.so} search={false} filters={false} maxHeight="340px" dense label="Demand file"
            rowClass={(r) => (!r.in_library ? "!bg-[color-mix(in_srgb,var(--bad-bg)_50%,transparent)]" : r.sets === 0 ? "opacity-55" : "")}
            foot={() => (
              <tr>
                <td>Total</td><td />
                {(["CF", "TC", "TN", "CB"] as const).map((a) => <td key={a} className="tabnum">{preview.totals?.[a] ?? 0}</td>)}
                <td className="tabnum">{preview.total_sets}</td><td />
              </tr>
            )} />
        </>
      )}
    </div>
  );
}

export function TrackerPicker({ value, onChange }: { value: string; onChange: (id: string) => void }) {
  const list = useApi("trackers", api.trackers);
  const [busy, setBusy] = useState(false);
  const toast = useToast();
  const up = async (f: File) => {
    setBusy(true);
    try { const r = await api.uploadTracker(f); list.reload(); onChange(r.id); toast(`Plan Tracker ${f.name} uploaded`); }
    catch (e) { toast((e as Error).message, true); }
    setBusy(false);
  };
  return (
    <div className="flex flex-wrap items-end gap-3">
      <Field label="Plan Tracker (due dates)" htmlFor="tracker-sel" className="min-w-[16rem] flex-1 max-w-xl">
        <select id="tracker-sel" className="ctl" value={value} onChange={(e) => onChange(e.target.value)}>
          <option value="">No due dates</option>
          {(list.data ?? []).map((t) => <option key={t.id} value={t.id}>{t.name} · {t.received.replace("_", " ")}{(t.copies ?? 1) > 1 ? ` · uploaded ${t.copies}×` : ""}</option>)}
        </select>
      </Field>
      {value && <DeleteButton what={value.split("__").pop()!} detail="The uploaded Plan Tracker (and any identical copies of it)." iconOnly
        onDelete={() => api.deleteUpload("tracker", value)} onDone={() => { onChange(""); list.reload(); }} />}
      <UploadButtonSecondary onFile={up} busy={busy} />
    </div>
  );
}
function UploadButtonSecondary({ onFile, busy }: { onFile: (f: File) => void; busy: boolean }) {
  const ref = useRef<HTMLInputElement>(null);
  return (
    <>
      <button type="button" className="btn btn-secondary" onClick={() => ref.current?.click()} disabled={busy}>
        {busy ? <Loader2 size={15} className="animate-spin" aria-hidden /> : <FileSpreadsheet size={15} aria-hidden />}Upload Tracker
      </button>
      <input ref={ref} type="file" accept=".xlsx,.xlsm" hidden onChange={(e) => { const f = e.target.files?.[0]; if (f) onFile(f); e.target.value = ""; }} />
    </>
  );
}

// ---------------------------------------------------------------- objective

const PRESETS: { id: Preset; title: string; hint: string; icon: typeof Scale; mix: [number, number, number] }[] = [
  { id: "balanced", title: "Balanced", hint: "Due dates + complete sets + sheet use", icon: Scale, mix: [1, 1, 1] },
  { id: "delivery", title: "Due dates first", hint: "Least lateness against due dates", icon: Truck, mix: [1, 0, 0] },
  { id: "sets", title: "Complete sets", hint: "Most sets finished early", icon: Package, mix: [0, 1, 0] },
  { id: "sheets", title: "Sheet use", hint: "Least scrap on the sheets", icon: Layers, mix: [0, 0, 1] },
];
const AXES = ["Due dates", "Complete sets", "Sheet use"] as const;

export function ObjectivePicker({ value, onChange }: { value: Weights; onChange: (w: Weights) => void }) {
  const custom = Array.isArray(value);
  const mix: [number, number, number] = custom ? value : PRESETS.find((p) => p.id === value)!.mix;
  const sum = mix[0] + mix[1] + mix[2] || 1;
  const on = PRESETS.find((p) => p.id === value);
  // radio group keys (WAI-ARIA): the arrows move the choice and the focus, Tab leaves the group
  const onKey = (e: React.KeyboardEvent<HTMLDivElement>) => {
    const step = e.key === "ArrowRight" || e.key === "ArrowDown" ? 1 : e.key === "ArrowLeft" || e.key === "ArrowUp" ? -1 : 0;
    if (!step) return;
    e.preventDefault();
    const ids: (Preset | "custom")[] = [...PRESETS.map((p) => p.id), "custom"];
    const i = ids.indexOf(custom ? "custom" : (value as Preset));
    const next = ids[(i + step + ids.length) % ids.length];
    onChange(next === "custom" ? [...mix] as [number, number, number] : next);
    const btns = e.currentTarget.querySelectorAll<HTMLButtonElement>("[role=radio]");
    btns[(i + step + ids.length) % ids.length]?.focus();
  };
  // One segmented switch (Production-Control .seg): on a phone only the chosen
  // option keeps its name, the others show their icon (name in the tooltip).
  return (
    <div className="space-y-2">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1.5">
        <div className="seg seg-adapt" role="radiogroup" aria-label="Planning objective" onKeyDown={onKey}>
          {PRESETS.map((p) => (
            <button key={p.id} type="button" role="radio" aria-checked={value === p.id} tabIndex={value === p.id ? 0 : -1} title={`${p.title}: ${p.hint}`} onClick={() => onChange(p.id)}>
              <p.icon size={14} aria-hidden /><span className="seg-label">{p.title}</span>
            </button>
          ))}
          <button type="button" role="radio" aria-checked={custom} tabIndex={custom ? 0 : -1} title="Custom mix: a weight for each objective"
            onClick={() => onChange(custom ? value : [...mix] as [number, number, number])}>
            <SlidersHorizontal size={14} aria-hidden /><span className="seg-label">Custom</span>
          </button>
        </div>
        <span className="text-xs text-muted min-w-0">
          {on ? <>{on.hint}{on.id === "balanced" && <> · <span className="font-semibold text-brand-ink">default</span></>}</> : "A weight for each objective"}
        </span>
      </div>
      {custom && (
        <div className="grid gap-x-4 gap-y-2 sm:grid-cols-3 rounded-md border bg-surface-2 px-3 py-2">
          {AXES.map((a, i) => (
            <div key={a} className="min-w-0">
              <div className="flex items-center justify-between text-xs mb-0.5">
                <label htmlFor={`w${i}`} className="font-semibold">{a}</label>
                <span className="tabnum text-muted ltr">{mix[i].toFixed(1)} · {Math.round((100 * mix[i]) / sum)}%</span>
              </div>
              <input id={`w${i}`} type="range" min={0} max={3} step={0.1} value={mix[i]} className="w-full"
                onChange={(e) => { const n = [...mix] as [number, number, number]; n[i] = Number(e.target.value); onChange(n); }} />
            </div>
          ))}
          {mix[0] + mix[1] + mix[2] <= 0 && <Alert tone="bad" className="sm:col-span-3">At least one weight must be above zero.</Alert>}
        </div>
      )}
    </div>
  );
}
export const weightsValid = (w: Weights) => !Array.isArray(w) || (w.every((x) => x >= 0) && w[0] + w[1] + w[2] > 0);

// ---------------------------------------------------------------- priority

export function PriorityPicker({ all, value, onChange }: { all: string[]; value: string[]; onChange: (v: string[]) => void }) {
  const rest = all.filter((m) => !value.includes(m));
  return (
    <div className="space-y-2">
      <div className="flex flex-wrap items-center gap-1.5 min-h-8" aria-label="Cut first, in this order">
        {value.length === 0 && <span className="text-sm text-muted">None: file order</span>}
        {value.map((m, i) => (
          <button key={m} type="button" className="chip chip-on" onClick={() => onChange(value.filter((x) => x !== m))} title="Remove from priority" aria-label={`Remove ${m} from priority`}>
            <span className="n">{i + 1}</span><Ltr className="code">{m}</Ltr><X size={12} aria-hidden />
          </button>
        ))}
        {value.length > 0 && <button type="button" className="btn btn-ghost btn-sm" onClick={() => onChange([])}>Clear all</button>}
      </div>
      {rest.length > 0 && (
        <div className="flex flex-wrap items-center gap-1.5">
          <span className="filter-label me-1">Add:</span>
          {rest.map((m) => (
            <button key={m} type="button" className="chip" onClick={() => onChange([...value, m])} aria-label={`Add ${m} to priority`}>
              <Plus size={12} aria-hidden /><Ltr className="code">{m}</Ltr>
            </button>
          ))}
        </div>
      )}
    </div>
  );
}

// ---------------------------------------------------------------- cutting lead (D067) + weekly plan note (D068)

export function LeadDays({ value, onChange, id = "lead" }: { value: number; onChange: (v: number) => void; id?: string }) {
  const bad = !(value >= 0 && value <= 30 && Number.isInteger(value));
  return (
    <Field label="Cutting lead (days)" htmlFor={id}
      hint={bad ? <span className="text-bad-fg font-semibold">Whole number 0–30</span> : "Cutting due = weekly plan date minus these days (Friday → Thursday)"}>
      <input id={id} type="number" min={0} max={30} step={1} className="ctl ltr tabnum w-24" value={value} aria-invalid={bad}
        onChange={(e) => onChange(Number(e.target.value))} />
    </Field>
  );
}

export function leadValid(v: number) { return v >= 0 && v <= 30 && Number.isInteger(v); }

export function WeeklyPlanNote({ preview }: { preview: DemandPreview | null }) {
  const w = preview?.kind === "weekly_plan" ? preview.weekly : undefined;
  if (!w) return null;
  return (
    <Alert tone="info">
      Weekly plan <Ltr>{w.sheet}</Ltr>: due dates come from its oven loading days <Ltr>{w.oven_days[0]}</Ltr> to <Ltr>{w.oven_days[w.oven_days.length - 1]}</Ltr>,
      {" "}{w.balances} balances from earlier weeks are cut first. A Plan Tracker is not needed.
    </Alert>
  );
}

/** D068: which WEEK-nn sheet of a weekly plan workbook to plan from. "" = the
 *  newest sheet (the server's default). The sheet list stays on screen while
 *  the preview of a newly picked sheet loads. */
export function WeekSheetPicker({ demandId, preview, value, onChange, id = "week-sheet" }: {
  demandId: string; preview: DemandPreview | null; value: string; onChange: (sheet: string) => void; id?: string;
}) {
  const w = preview?.kind === "weekly_plan" ? preview.weekly : undefined;
  const [kept, setKept] = useState<{ demandId: string; sheets: string[]; sheet: string } | null>(null);
  const sheets = w ? (w.sheets?.length ? w.sheets : [w.sheet]) : null;
  if (w && sheets && (kept?.demandId !== demandId || kept.sheet !== w.sheet || kept.sheets !== sheets)) setKept({ demandId, sheets, sheet: w.sheet });
  const shown = w && sheets ? { sheets, sheet: w.sheet } : !preview && kept?.demandId === demandId ? kept : null;
  if (!demandId || !shown) return null;
  return (
    <Field label="Week sheet" htmlFor={id} className="w-44" hint={w ? `Week ${w.week} · newest first` : "Loading…"}>
      <select id={id} className="ctl ltr" value={value || shown.sheet} onChange={(e) => onChange(e.target.value)}>
        {shown.sheets.map((s) => <option key={s} value={s}>{s}</option>)}
      </select>
    </Field>
  );
}

// ---------------------------------------------------------------- start date

export function StartDate({ value, onChange, id = "start" }: { value: string; onChange: (v: string) => void; id?: string }) {
  const fri = !!value && isFriday(value);
  return (
    <Field label={<span className="inline-flex items-center gap-1"><CalendarClock size={12} aria-hidden />First cutting day</span>} htmlFor={id}
      hint={fri ? <span className="text-bad-fg font-semibold inline-flex items-center gap-1"><CircleAlert size={12} aria-hidden />Friday is a day off — pick another day</span> : "Friday is a day off"}>
      <input id={id} type="date" className="ctl ltr w-44" value={value} onChange={(e) => onChange(e.target.value)} aria-invalid={fri} />
    </Field>
  );
}

// ---------------------------------------------------------------- day limit (Beda 03-12: 30 complete units of each assembly)

export const DAY_UNITS_DEFAULT = 30;
export const defaultDayUnits = (): Record<Assy, number> => ({ TN: DAY_UNITS_DEFAULT, CB: DAY_UNITS_DEFAULT, TC: DAY_UNITS_DEFAULT, CF: DAY_UNITS_DEFAULT });
export const dayUnitsValid = (u: Record<Assy, number>) => ASSY.every((a) => Number.isInteger(u[a]) && u[a] >= 0 && u[a] <= 1000) && ASSY.some((a) => u[a] > 0);
/** what the server takes: only what differs from 30 (null = the engine default, 30 of each) */
export const dayUnitsBody = (u: Record<Assy, number>): DayUnits | null => {
  const diff = ASSY.filter((a) => u[a] !== DAY_UNITS_DEFAULT);
  return diff.length ? { default: DAY_UNITS_DEFAULT, ...Object.fromEntries(diff.map((a) => [a, u[a]])) } : null;
};

/** Complete units of each assembly cut per day, from any models. TN and TC are cut as a same-day pair. */
export function DayLimit({ value, onChange }: { value: Record<Assy, number>; onChange: (v: Record<Assy, number>) => void }) {
  const same = ASSY.every((a) => value[a] === DAY_UNITS_DEFAULT);
  return (
    <fieldset className="min-w-0">
      <div className="flex items-center gap-2 mb-1">
        <legend className="filter-label">Day limit: complete units per assembly</legend>
        {!same && <button type="button" className="btn btn-ghost btn-sm ms-auto" onClick={() => onChange(defaultDayUnits())}>Reset to {DAY_UNITS_DEFAULT}</button>}
      </div>
      <div className="grid grid-cols-4 gap-2 max-w-md">
        {ASSY.map((a) => (
          <label key={a} className="flex flex-col gap-0.5 min-w-0">
            <span className={`text-xs font-bold assy-${a}`} title={ASSY_NAME[a]}>{a}</span>
            <input type="number" min={0} max={1000} step={1} className="ctl tabnum w-full" value={value[a]} aria-label={`${ASSY_NAME[a]} units per day`}
              onChange={(e) => onChange({ ...value, [a]: Math.max(0, Math.round(Number(e.target.value) || 0)) })} />
          </label>
        ))}
      </div>
      <span className="text-xs text-muted leading-snug block mt-1">From any models. TN and TC are cut on the same day as a pair. No sheet or hour limit.</span>
    </fieldset>
  );
}
