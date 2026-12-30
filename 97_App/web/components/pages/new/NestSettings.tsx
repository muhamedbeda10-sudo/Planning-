"use client";

import { RotateCcw } from "lucide-react";
import { Button, Facts, Field, Fold, Loading, Select, Switch, TextInput } from "hadi-ui";
import type { NestOption, NestSettings as Data, NestValues } from "@/lib/api";
import type { Loaded } from "@/lib/useApi";
import { NumberField, Unread } from "../bits";

const PCT = "pct:";
/** A box somebody left empty or typed no number in: the nesting is not started with it. */
export const nestValuesBad = (v: NestValues | null) => Object.values(v ?? {}).some((x) => Number.isNaN(x) || x === `${PCT}NaN`);

/** Nesting choices of a plan run (Beda 02-12 13:14 / 13:16). The schema comes from the server (97_App/core/nest_settings.py); the
 *  values start from 10_TX_Library/nesting/nest_settings.json and are written there when the nesting starts, so the build
 *  reads them and the next plan starts from the same choices. */
export function NestSettings({ settings: s, value, onChange }: { settings: Loaded<Data>; value: NestValues | null; onChange: (v: NestValues) => void }) {
  const data = s.data;
  if (s.error && !data) return <Unread what="The nesting settings" of={s} />;
  if (!data || !value) return <Loading rows={2} label="Reading the nesting settings" />;
  const own = data.schema.filter((o) => !o.readonly), rules = data.schema.filter((o) => o.readonly);
  return (
    <div className="hd-stack">
      <div className="pg-two-fields">{own.map((o) => <Option key={o.key} o={o} v={value[o.key]} onChange={(v) => onChange({ ...value, [o.key]: v })} />)}</div>
      <div className="hd-row">
        <Button variant="quiet" icon={<RotateCcw />} onClick={() => onChange(Object.fromEntries(data.schema.map((o) => [o.key, o.default ?? data.values[o.key]])))}>Defaults</Button>
        <span className="hd-note">Kept for the next plan when the nesting starts, and recorded in the plan itself.</span>
      </div>
      {rules.length > 0 && (
        <Fold title="Rules of the library: spacing, search time, seed" count={rules.length}>
          <Facts items={rules.map((o) => ({ label: o.label, value: <>{String(value[o.key] ?? "—")}{o.unit ? ` ${o.unit}` : ""} <span className="hd-muted">rule {o.readonly}{o.help ? ` · ${o.help}` : ""}</span></> }))} />
        </Fold>
      )}
    </div>
  );
}

function Option({ o, v, onChange }: { o: NestOption; v: string | number | boolean | undefined; onChange: (v: string | number | boolean) => void }) {
  if (o.type === "choice") return <Field label={o.label} hint={o.help}><Select value={String(v ?? "")} onChange={(e) => onChange(e.target.value)} options={o.choices} /></Field>;
  if (o.type === "sheet_limit") {
    const s = String(v ?? "none"), share = s.startsWith(PCT) ? Number(s.slice(PCT.length)) : null;
    return (
      <>
        <Field label={o.label} hint={o.help}><Select value={share === null ? s : "pct"} onChange={(e) => onChange(e.target.value === "pct" ? `${PCT}5` : e.target.value)} options={o.choices} /></Field>
        {share !== null && <NumberField label="Extra sheets allowed" unit="%" value={share} onChange={(n) => onChange(`${PCT}${n}`)} error={Number.isNaN(share) && "A number"} />}
      </>
    );
  }
  if (o.type === "bool") return <Switch label={o.label} hint={o.help} checked={!!v} onChange={onChange} />;
  if (o.type === "number") return <NumberField label={o.label} hint={o.help} unit={o.unit} value={typeof v === "number" ? v : NaN} onChange={onChange} error={Number.isNaN(v) && "A number"} />;
  return <Field label={o.label} hint={o.help}><TextInput value={String(v ?? "")} onChange={(e) => onChange(e.target.value)} /></Field>;
}
