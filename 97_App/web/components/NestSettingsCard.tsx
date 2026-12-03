"use client";

import { useEffect, useMemo } from "react";
import { RotateCcw } from "lucide-react";
import { api, type NestOption, type NestValues } from "@/lib/api";
import { useApi } from "@/lib/useApi";
import { Alert, Field, Ltr } from "@/components/primitives";

/** Nesting choices of a plan run (Beda 02-12 13:14 / 13:16, in "2. planning objective" of New plan). The schema comes
 *  from the server (97_App/core/nest_settings.py); the values start from 10_TX_Library/nesting/nest_settings.json and
 *  are written there when the plan starts, so the build reads them and the next plan starts from the same choices. */
export function NestOptions({ value, onChange, disabled, hide = [] }: { value: NestValues | null; onChange: (v: NestValues) => void; disabled?: boolean; hide?: string[] }) {
  const s = useApi("nest_settings", api.nestSettings);
  useEffect(() => {
    if (s.data && value === null) onChange(s.data.values);
  }, [s.data, value, onChange]);

  const groups = useMemo(() => {
    const g = new Map<string, NestOption[]>();
    for (const o of s.data?.schema ?? []) if (!hide.includes(o.key)) g.set(o.group, [...(g.get(o.group) ?? []), o]);
    return [...g.entries()];
  }, [s.data, hide]);

  if (s.error) return <Alert tone="bad">{s.error}</Alert>;
  if (!s.data || !value) return <div className="text-muted text-sm">…</div>;
  const set = (k: string, v: string | number | boolean) => onChange({ ...value, [k]: v });
  const defaults = () => onChange(Object.fromEntries(s.data!.schema.map((o) => [o.key, o.default ?? s.data!.values[o.key]])) as NestValues);
  const [main, ...rest] = groups;

  return (
    <fieldset className="space-y-3" disabled={disabled}>
      <div className="flex items-center gap-2">
        <legend className="text-sm font-bold">Nesting</legend>
        <button type="button" className="btn btn-ghost btn-sm ms-auto" onClick={defaults}><RotateCcw size={13} /> Defaults</button>
      </div>
      {disabled && <p className="text-xs text-muted">These options apply to Generate nesting, once the plan preview is built.</p>}
      {main && <div className="grid gap-3 sm:grid-cols-2">{main[1].map((o) => <OptionField key={o.key} o={o} v={value[o.key]} onChange={(v) => set(o.key, v)} />)}</div>}
      {rest.length > 0 && (
        <details className="rounded-lg border border-[var(--border)] px-3 py-2">
          <summary className="cursor-pointer text-sm text-muted">Library rules (read-only): spacing, search time, seed</summary>
          <div className="grid gap-3 sm:grid-cols-2 pt-3">
            {rest.flatMap(([, opts]) => opts).map((o) => <OptionField key={o.key} o={o} v={value[o.key]} onChange={(v) => set(o.key, v)} />)}
          </div>
        </details>
      )}
      <p className="text-xs text-muted">Saved to <Ltr>{s.data.file}</Ltr> when the plan starts, and recorded in the plan itself. Defaults = same result as today.</p>
    </fieldset>
  );
}

function OptionField({ o, v, onChange }: { o: NestOption; v: string | number | boolean | undefined; onChange: (v: string | number | boolean) => void }) {
  const id = `ns-${o.key}`;
  if (o.readonly) {     // library rule (tx_nest_rules.csv): the build stops if it differs, so it is not set per plan
    return (
      <Field label={o.label} hint={<>Library rule <Ltr>{o.readonly}</Ltr>{o.help ? ` · ${o.help}` : ""}</>} htmlFor={id}>
        <span className="flex items-center"><input id={id} className="ctl w-28 tabnum" value={v === undefined ? "" : String(v)} readOnly disabled />
          {o.unit && <span className="text-muted text-xs ms-1"><Ltr>{o.unit}</Ltr></span>}</span>
      </Field>
    );
  }
  if (o.type === "choice") {
    return (
      <Field label={o.label} hint={o.help} htmlFor={id}>
        <select id={id} className="ctl w-full" value={String(v ?? "")} onChange={(e) => onChange(e.target.value)}>
          {o.choices.map((c) => <option key={c.value} value={c.value}>{c.label}</option>)}
        </select>
      </Field>
    );
  }
  if (o.type === "sheet_limit") {
    const s = String(v ?? "none");
    const mode = s.startsWith("pct:") ? "pct" : s;
    const pct = s.startsWith("pct:") ? Number(s.slice(4)) : 5;
    return (
      <Field label={o.label} hint={o.help} htmlFor={id}>
        <div className="flex gap-2 items-center">
          <select id={id} className="ctl flex-1 min-w-0" value={mode} onChange={(e) => onChange(e.target.value === "pct" ? `pct:${pct}` : e.target.value)}>
            {o.choices.map((c) => <option key={c.value} value={c.value}>{c.label}</option>)}
          </select>
          {mode === "pct" && (
            <span className="flex items-center"><input type="number" min={0.5} max={100} step={0.5} className="ctl w-20 tabnum" aria-label="Allowance percent"
              value={pct} onChange={(e) => onChange(`pct:${Number(e.target.value) || 0}`)} /><span className="text-muted ms-1">%</span></span>
          )}
        </div>
      </Field>
    );
  }
  if (o.type === "bool") {
    return (
      <Field label={o.label} hint={o.help} htmlFor={id}>
        <label className="inline-flex items-center gap-2 text-sm"><input id={id} type="checkbox" checked={!!v} onChange={(e) => onChange(e.target.checked)} /> {v ? "On" : "Off"}</label>
      </Field>
    );
  }
  if (o.type === "number") {
    return (
      <Field label={o.label} hint={o.help} htmlFor={id}>
        <span className="flex items-center"><input id={id} type="number" className="ctl w-28 tabnum" min={o.min} max={o.max} step={o.step ?? "any"}
          value={v === undefined ? "" : Number(v)} onChange={(e) => onChange(Number(e.target.value))} />
          {o.unit && <span className="text-muted text-xs ms-1"><Ltr>{o.unit}</Ltr></span>}</span>
      </Field>
    );
  }
  return (
    <Field label={o.label} hint={o.help} htmlFor={id}>
      <input id={id} className="ctl w-full code" value={String(v ?? "")} onChange={(e) => onChange(e.target.value)} />
    </Field>
  );
}
