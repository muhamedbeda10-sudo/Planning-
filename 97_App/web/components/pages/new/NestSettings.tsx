"use client";

import { RotateCcw } from "lucide-react";
import { Button, Facts, Field, Fold, Loading, Select, Switch, TextInput } from "hadi-ui";
import type { NestOption, NestSettings as Data, NestValues } from "@/lib/api";
import type { Loaded } from "@/lib/useApi";
import { NumberField, Unread } from "../bits";

const PCT = "pct:";
/** "At most 1 extra sheet, or n %": the share a person may change (A2 of the efficiency plan; the server takes over 0 to 100). */
const WITHIN = "within:";
const shareOf = (v: unknown, mark: string) => (typeof v === "string" && v.startsWith(mark) ? Number(v.slice(mark.length)) : null);
const badShare = (n: number) => Number.isNaN(n) || n <= 0 || n > 100;
/** Why the number typed for a setting is not taken: the server's own limits (97_App/core/nest_settings.py). */
const badNumber = (o: NestOption, v: unknown) => {
  if (typeof v !== "number" || Number.isNaN(v)) return "A number";
  const lo = o.min ?? -Infinity, hi = o.max ?? Infinity;
  return v < lo || v > hi || (o.step === 1 && !Number.isInteger(v)) ? `${o.step === 1 ? "A whole number" : "A number"}, ${o.min} to ${o.max}` : null;
};
/** A box somebody left empty, or a number the server refuses: the nesting is not started with it. */
export const nestValuesBad = (v: NestValues | null, schema: NestOption[]) => !!v && schema.some((o) => {
  if (o.readonly || !(o.key in v)) return false;
  const share = o.type === "sheet_limit" ? shareOf(v[o.key], PCT) ?? shareOf(v[o.key], WITHIN) : null;
  return share !== null ? badShare(share) : o.type === "number" && !!badNumber(o, v[o.key]);
});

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
    // "within:n" is one choice whatever its n, and its n stands in a box of its own, as that of "pct:n" does
    const s = String(v ?? "none"), pct = shareOf(s, PCT), within = shareOf(s, WITHIN), share = within ?? pct, mark = within !== null ? WITHIN : PCT;
    const listed = o.choices.find((c) => c.value.startsWith(WITHIN))?.value ?? `${WITHIN}3`;
    const choices = o.choices.filter((c) => !c.value.startsWith(WITHIN)), known = within !== null || choices.length < o.choices.length;
    return (
      <>
        <Field label={o.label} hint={o.help}><Select value={within !== null ? "within" : pct !== null ? "pct" : s} onChange={(e) => onChange(e.target.value === "pct" ? `${PCT}5` : e.target.value === "within" ? listed : e.target.value)}
          options={[...(known ? [{ value: "within", label: "At most 1 extra sheet, or a share" }] : []), ...choices]} /></Field>
        {share !== null && <NumberField label={within !== null ? "Or this share of the sheets, the larger of the two" : "Extra sheets allowed"} unit="%" value={share} onChange={(n) => onChange(`${mark}${n}`)} error={badShare(share) && "Above 0, up to 100"} />}
      </>
    );
  }
  if (o.type === "bool") return <Switch label={o.label} hint={o.help} checked={!!v} onChange={onChange} />;
  if (o.type === "number") return <NumberField label={o.label} hint={o.help} unit={o.unit} value={typeof v === "number" ? v : NaN} onChange={onChange} error={badNumber(o, v)} />;
  return <Field label={o.label} hint={o.help}><TextInput value={String(v ?? "")} onChange={(e) => onChange(e.target.value)} /></Field>;
}
