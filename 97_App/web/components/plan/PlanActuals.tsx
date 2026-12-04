"use client";

import { useState } from "react";
import { ClipboardList, Inbox, Loader2, Save, Wand2 } from "lucide-react";
import { api, ASSY, type ActualRow, type Actuals } from "@/lib/api";
import { useApi } from "@/lib/useApi";
import { ASSY_NAME } from "@/lib/plan";
import { ErrorState, TableFrame, TableSkeleton } from "@/components/DataTable";
import { Alert, EmptyState, Kpi, KpiStrip, Ltr, SectionCard } from "@/components/primitives";
import { useToast } from "@/components/Toast";

// Actual cuts of an accepted plan (Beda 03-12, audit: the backlog comes from what was really cut). After the week,
// the units really cut per Bom + SO + MO + assembly are entered here; planned - cut stays open and is the next
// plan's backlog. The next plan cannot be built until they are entered, so nothing is carried twice or lost.

const key = (r: { model: string; so: string; mo: string; assy: string }) => `${r.model}|${r.so}|${r.mo}|${r.assy}`;

export function PlanActuals({ path }: { path: string }) {
  const a = useApi(`act:${path}`, () => api.planActuals(path));
  if (a.error) return <ErrorState title="Could not read the actual cuts" detail={a.error} onRetry={a.reload} />;
  if (!a.data) return <TableSkeleton rows={6} cols={8} />;
  if (!a.data.accepted) {
    return <div className="card"><EmptyState icon={Inbox} title="Not accepted yet" hint="Accept the plan (nested, release OK) first. After the week, enter here what was really cut." /></div>;
  }
  return <ActualsForm path={path} data={a.data} onSaved={a.reload} />;
}

function ActualsForm({ path, data, onSaved }: { path: string; data: Actuals; onSaved: () => void }) {
  const toast = useToast();
  // D086: with Production Control connected the cuts are recorded on the machines there and arrive here by themselves
  const ping = useApi("ping", api.ping);
  const fromPc = !!ping.data?.connected;
  const start = () => Object.fromEntries(data.rows.map((r) => [key(r), r.entered || !r.editable ? String(r.cut_units) : ""]));
  const [val, setVal] = useState<Record<string, string>>(start);
  const [busy, setBusy] = useState(false);
  const parse = (r: ActualRow) => {
    const t = (val[key(r)] ?? "").trim();
    if (t === "") return null;
    const n = Number(t);
    return Number.isInteger(n) && n >= 0 && n <= r.planned_units ? n : NaN;
  };
  const edit = fromPc ? [] : data.rows.filter((r) => r.editable);
  const missing = edit.filter((r) => parse(r) === null).length;
  const bad = edit.filter((r) => Number.isNaN(parse(r))).length;
  const open = fromPc
    ? Object.fromEntries(ASSY.map((a) => [a, data.rows.filter((r) => r.assy === a && r.editable && r.entered).reduce((s, r) => s + r.open_units, 0)]))
    : Object.fromEntries(ASSY.map((a) => [a, edit.filter((r) => r.assy === a).reduce((s, r) => s + (r.planned_units - (parse(r) ?? 0)), 0)]));

  const fillShop = () => setVal((v) => ({ ...v, ...Object.fromEntries(edit.filter((r) => (v[key(r)] ?? "") === "").map((r) => [key(r), String(r.in_workshop)])) }));
  const save = async () => {
    setBusy(true);
    try {
      const r = await api.saveActuals(path, edit.map((x) => ({ model: x.model, so: x.so, mo: x.mo, assy: x.assy, cut: parse(x) as number })));
      toast(`Actual cuts saved (${r.updated} rows). Open units: ${ASSY.map((a) => `${a} ${r.open_units[a] ?? 0}`).join(" · ")}`);
      onSaved();
    } catch (e) { toast((e as Error).message, true); }
    setBusy(false);
  };

  return (
    <div className="space-y-3 sm:space-y-4">
      {fromPc && data.live_error && (
        <Alert tone="warn">The machines&apos; records could not be read just now ({data.live_error}). These are the cuts read last.</Alert>
      )}
      {fromPc
        ? <Alert tone="info">Actual cuts are <b>recorded on the machines in Production Control</b> and read from there each time this opens. Read-only here; what is still open is the next plan&apos;s backlog.</Alert>
        : data.entered
        ? <Alert tone="ok">The actual cuts are entered. What is still open is the next plan&apos;s backlog; you can correct a value until a later plan takes the row.</Alert>
        : <Alert tone="warn">Enter what was <b>really cut</b> on every row. The next plan cannot be built before this, because its backlog is planned − cut.</Alert>}

      <KpiStrip tight label="Open units after the actual cuts">
        {ASSY.map((a) => <Kpi key={a} label={<><Ltr>{a}</Ltr> {ASSY_NAME[a]} open</>} value={open[a]} sub={`of ${data.totals[a]?.planned ?? 0} planned`} />)}
      </KpiStrip>

      <SectionCard icon={ClipboardList} tone={1} title="Actual cuts" description="Units really cut per Bom + SO + MO + assembly"
        end={fromPc ? undefined : <>
          <button type="button" className="btn btn-ghost btn-sm" onClick={fillShop} disabled={!missing} title="Put the workshop-file units into the empty rows (check them before saving)">
            <Wand2 size={14} aria-hidden />Fill empty with workshop units
          </button>
          <button type="button" className="btn btn-primary btn-sm" onClick={save} disabled={busy || missing > 0 || bad > 0 || !edit.length}>
            {busy ? <Loader2 size={14} className="animate-spin" aria-hidden /> : <Save size={14} aria-hidden />}Save actual cuts
          </button>
        </>}>
        {(missing > 0 || bad > 0) && <p className="text-sm text-warn-fg font-semibold mb-2">{missing ? `${missing} rows without a value` : ""}{missing && bad ? " · " : ""}{bad ? `${bad} values not a whole number from 0 to planned` : ""}</p>}
        <TableFrame dense maxHeight="560px">
          <table className="dt-cards" aria-label="Actual cuts">
            <thead>
              <tr>
                <th className="start">Bom</th><th>SO</th><th>MO</th><th>Assy</th>
                <th title="Units of this plan (all demand of the row)">Planned</th>
                <th title="Units on the days of the workshop file (up to the week end)">In workshop file</th>
                <th title="Units scheduled after the week end: not in the workshop file">Overflow</th>
                <th>Actually cut</th><th>Open</th><th className="start">Status</th>
              </tr>
            </thead>
            <tbody>
              {data.rows.map((r) => {
                const v = parse(r);
                return (
                  <tr key={key(r)}>
                    <td className="start code font-semibold">{r.model}</td>
                    <td className="code" data-label="SO">{r.so}</td>
                    <td className="code" data-label="MO">{r.mo}</td>
                    <td className="font-bold" data-label="Assy">{r.assy}</td>
                    <td className="tabnum" data-label="Planned">{r.planned_units}</td>
                    <td className="tabnum" data-label="In workshop file">{r.in_workshop}</td>
                    <td className={`tabnum ${r.overflow ? "text-warn-fg font-bold" : "text-muted"}`} data-label="Overflow">{r.overflow}</td>
                    <td data-label="Actually cut">
                      {r.editable && !fromPc ? (
                        <input type="text" inputMode="numeric" className={`ctl ctl-sm w-20 tabnum text-end ${Number.isNaN(v) ? "border-bad-fg! bg-bad-bg!" : ""}`}
                          aria-label={`Actually cut ${r.model} ${r.mo} ${r.assy}`} aria-invalid={Number.isNaN(v) || undefined} placeholder={String(r.in_workshop)}
                          value={val[key(r)] ?? ""} onChange={(e) => setVal((x) => ({ ...x, [key(r)]: e.target.value }))} />
                      ) : <span className="tabnum">{r.cut_units}</span>}
                    </td>
                    <td className="tabnum font-bold" data-label="Open">{fromPc ? (r.entered || !r.editable ? r.open_units : "—") : v === null || Number.isNaN(v) ? "—" : r.planned_units - v}</td>
                    <td className="start text-xs" data-label="Status">
                      {!r.editable ? <span className="pill pill-muted">{r.status === "carried" ? `taken by ${r.carried_to_plan}` : "closed by workbook"}</span>
                        : r.entered ? <span className="pill pill-ok">{fromPc ? "recorded" : "entered"}</span> : <span className="pill pill-warn">{fromPc ? "not recorded yet" : "to enter"}</span>}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </TableFrame>
      </SectionCard>
    </div>
  );
}
