"use client";

import { useState } from "react";
import { RotateCcw, Save } from "lucide-react";
import { Button, Facts, Field, Fold, Loading, Select, Switch, TextInput } from "hadi-ui";
import type { NestOption, NestSettings as Data, NestValues } from "@/lib/api";
import type { Loaded } from "@/lib/useApi";
import { useToast } from "@/components/Toast";
import { api } from "@/lib/api";
import { badNumber, badShare, nestValuesBad, PCT, shareOf, WITHIN } from "@/lib/nestValues";
import { NumberField, Unread } from "../bits";

/** Nesting choices of a plan run (Beda 02-12 13:14 / 13:16). The schema comes from the server (97_App/core/nest_settings.py); the
 *  values start from 10_TX_Library/nesting/nest_settings.json and are written there when the nesting starts, so the build
 *  reads them and the next plan starts from the same choices. */
export function NestSettings({ settings: s, value, onChange, running }: { settings: Loaded<Data>; value: NestValues | null; onChange: (v: NestValues) => void; /** A build runs: it reads them, so they are not changed under it. */ running: boolean }) {
  const data = s.data, toast = useToast(), [busy, setBusy] = useState(false);
  const keep = async () => {
    setBusy(true);
    try { await api.saveNestSettings(value!); s.reload(); toast("Kept: the next build and every nesting after it use them"); } catch (e) { toast((e as Error).message, true); }
    setBusy(false);
  };
  if (s.error && !data) return <Unread what="The nesting settings" of={s} />;
  if (!data || !value) return <Loading rows={2} label="Reading the nesting settings" />;
  const own = data.schema.filter((o) => !o.readonly), rules = data.schema.filter((o) => o.readonly);
  const changed = own.some((o) => value[o.key] !== data.values[o.key]);
  return (
    <div className="hd-stack">
      <div className="pg-settings">{own.map((o) => <Option key={o.key} o={o} v={value[o.key]} onChange={(v) => onChange({ ...value, [o.key]: v })} />)}</div>
      <div className="hd-row">
        <Button variant="quiet" icon={<RotateCcw />} onClick={() => onChange(Object.fromEntries(data.schema.map((o) => [o.key, o.default ?? data.values[o.key]])))}>Defaults</Button>
        {changed && <Button icon={<Save />} busy={busy} disabled={running || nestValuesBad(value, data.schema)} onClick={keep} title="Keep them without nesting now, for the next build">Keep for the next build</Button>}
        <span className="hd-note">Kept when the nesting starts too, and recorded in the plan itself.{"units_per_program" in value && " How many units of a model one program holds was picked when this plan was built and stays in its nesting: keep a new number, then build a new plan on New plan."}</span>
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
