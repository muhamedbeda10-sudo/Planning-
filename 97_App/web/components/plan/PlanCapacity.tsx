"use client";

import { Gauge, Info } from "lucide-react";
import { api, type CapCell, type CapResource, type PlanCapacity as Cap } from "@/lib/api";
import { useApi } from "@/lib/useApi";
import { num } from "@/lib/format";
import { ErrorState, TableFrame, TableSkeleton } from "@/components/DataTable";
import { Alert, Ltr, SectionCard } from "@/components/primitives";
import { Badge } from "@/components/Badge";

// Capacity of the plan (Beda 03-12, one app + the same plan): the library's machines (02_Machines) against this
// plan's own load, day by day — Bodor hours of the engine (same as the release check), fin machine day share, Hegstar frame sets, and the
// units of each assembly against the plan's day limit. Computed on the server (core/capacity.py); nothing is edited here.

const pctTxt = (u: number | null | undefined, noCap?: boolean) => (noCap ? "no capacity" : u === null || u === undefined ? "—" : `${Math.round(u * 100)}%`);
const tone = (u: number | null | undefined, noCap?: boolean) =>
  noCap || (u ?? 0) > 1 + 1e-9 ? "bad" : (u ?? 0) >= 0.85 ? "warn" : (u ?? 0) > 0 ? "ok" : "idle";
const COLOR: Record<string, string> = { bad: "var(--bad-fg)", warn: "var(--warn-fg)", ok: "var(--ok-fg)", idle: "var(--border-strong)" };
const loadTxt = (r: { unit: string }, v: number) => (r.unit === "day share" ? `${Math.round(v * 100)}%` : num(v, r.unit === "h" ? 1 : 0));

function Bar({ u, noCap, label }: { u: number | null; noCap?: boolean; label: string }) {
  const scale = 1.25; const v = noCap ? scale : Math.min(u ?? 0, scale);
  return (
    <span className="cap-bar" role="meter" aria-label={label} aria-valuemin={0} aria-valuemax={125} aria-valuenow={Math.round(v * 100)} aria-valuetext={pctTxt(u, noCap)}>
      <span className="cap-bar-fill" style={{ width: `${(v / scale) * 100}%`, background: COLOR[tone(u, noCap)] }} />
      <span className="cap-bar-mark" style={{ insetInlineStart: `calc(${(1 / scale) * 100}% - 1px)` }} />
    </span>
  );
}

/** The bottleneck line, for the plan page and the New-plan preview (same data, same words). */
export function CapacitySummary({ path }: { path: string }) {
  const c = useApi(`cap:${path}`, () => api.planCapacity(path));
  return c.data ? <BottleneckLine cap={c.data} /> : null;
}

function BottleneckLine({ cap }: { cap: Cap }) {
  const b = cap.bottleneck;
  if (!b) return <Alert tone="info">Nothing is loaded on any resource.</Alert>;
  const over = cap.resources.filter((r: CapResource) => r.over_days > 0);
  return (
    <Alert tone={over.length ? "bad" : (b.util ?? 0) >= 0.85 ? "warn" : "ok"}>
      Bottleneck: <b>{b.name}</b> on <Ltr>{b.day}</Ltr> at <b className="tabnum">{pctTxt(b.util, b.util === null)}</b> of its capacity
      {over.length > 0 && <> · over capacity: {over.map((r) => `${r.name} (${r.over_days} day${r.over_days > 1 ? "s" : ""})`).join(", ")}</>}
    </Alert>
  );
}

export function PlanCapacity({ path }: { path: string }) {
  const c = useApi(`cap:${path}`, () => api.planCapacity(path));
  if (c.error) return <ErrorState title="Could not work out the capacity" detail={c.error} onRetry={c.reload} />;
  if (!c.data) return <TableSkeleton rows={6} cols={8} />;
  return <CapacityBody cap={c.data} />;
}

function CapacityBody({ cap }: { cap: Cap }) {
  const cell = new Map<string, CapCell>(cap.cells.map((x) => [`${x.resource}|${x.day}`, x]));
  const machines = cap.resources.filter((r) => r.kind === "machine");
  const assys = cap.resources.filter((r) => r.kind === "assembly");
  const rows = [...machines, ...assys];
  const ovUnits = cap.overflow.reduce((a, r) => a + Number(r.units || 0), 0);
  return (
    <div className="space-y-3 sm:space-y-4">
      <BottleneckLine cap={cap} />
      {cap.overflow.length > 0 && (
        <Alert tone="warn">
          <b className="tabnum">{ovUnits}</b> units did not fit in the week and are <b>not in the workshop file</b>. They stay open on this plan;
          after the actual cuts are entered they are the next plan&apos;s backlog.
        </Alert>
      )}

      <SectionCard icon={Gauge} title="Load against capacity" description="Highest day of each resource; the bar is the load, the tick is 100 %">
        <TableFrame dense label="Capacity per resource">
          <table className="dt-cards" aria-label="Capacity per resource">
            <thead>
              <tr><th className="start">Resource</th><th>Week load</th><th>Week capacity</th><th className="start">Peak day</th><th className="start">Peak use</th><th>Days over</th><th className="start">Source</th></tr>
            </thead>
            <tbody>
              {rows.map((r) => (
                <tr key={r.id} className={r.id === cap.bottleneck?.resource ? (r.over_days ? "cap-bn cap-hot" : "cap-bn") : ""}>
                  <td className="start"><b>{r.name}</b>{r.id === cap.bottleneck?.resource && <Badge tone={r.over_days ? "danger" : "warning"} className="ms-2">Bottleneck</Badge>}</td>
                  <td data-label="Week load" className="tabnum">{loadTxt(r, r.load)} <span className="text-muted text-xs">{r.unit === "day share" ? "of a day" : r.unit}</span></td>
                  <td data-label="Week capacity" className="tabnum">{r.unit === "day share" ? `${num(r.capacity, 0)} days` : `${num(r.capacity, 0)} ${r.unit}`}</td>
                  <td className="start" data-label="Peak day"><Ltr>{r.peak_day ?? "—"}</Ltr></td>
                  <td className="start" data-label="Peak use">
                    <span className="flex items-center gap-2 min-w-40"><Bar u={r.peak_util} noCap={r.no_capacity} label={`${r.name} peak use`} /><b className="tabnum w-14 text-end">{pctTxt(r.peak_util, r.no_capacity)}</b></span>
                  </td>
                  <td data-label="Days over" className={`tabnum ${r.over_days ? "text-bad-fg font-bold" : "text-muted"}`}>{r.over_days}</td>
                  <td className="start text-xs text-muted max-w-80" data-label="Source">{r.source}{r.confidence ? ` · confidence ${r.confidence}` : ""}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </TableFrame>
      </SectionCard>

      <SectionCard title="Capacity use per day" description="Use of each resource per working day (load ÷ capacity)">
        <TableFrame dense maxHeight="460px" label="Capacity use per day">
          <table aria-label="Capacity use per day">
            <thead>
              <tr><th className="start pin">Resource</th>{cap.days.map((d) => <th key={d} className="tabnum"><span className="ltr">{d}</span></th>)}</tr>
            </thead>
            <tbody>
              {rows.map((r) => (
                <tr key={r.id}>
                  <td className="start pin"><b>{r.name}</b></td>
                  {cap.days.map((d) => {
                    const x = cell.get(`${r.id}|${d}`);
                    const t = tone(x?.util, x?.no_capacity);
                    return (
                      <td key={d} className="tabnum" title={x ? `${r.name} · ${d}: ${loadTxt(r, x.load)} of ${x.capacity === null ? "?" : r.unit === "day share" ? "1 day" : `${num(x.capacity, 1)} ${r.unit}`}` : undefined}
                        style={x && t !== "idle" ? { background: `color-mix(in srgb, ${COLOR[t]} ${t === "ok" ? 10 : 18}%, transparent)`, color: t === "ok" ? undefined : COLOR[t], fontWeight: t === "ok" ? 500 : 700 } : undefined}>
                        {!x || (x.load === 0 && !x.no_capacity) ? <span className="cell-dim">·</span> : pctTxt(x.util, x.no_capacity)}
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </TableFrame>
      </SectionCard>

      {cap.overflow.length > 0 && (
        <SectionCard title="Outside the workshop file" description="Scheduled after the week end (overflow)">
          <TableFrame dense maxHeight="300px" label="Overflow">
            <table className="dt-cards" aria-label="Overflow">
              <thead><tr><th className="start">Bom</th><th>SO</th><th>MO</th><th>Assy</th><th>Units</th><th>Demand</th></tr></thead>
              <tbody>
                {cap.overflow.map((r, i) => (
                  <tr key={i}>
                    <td className="start code font-semibold">{r.model}</td><td className="code" data-label="SO">{r.so}</td><td className="code" data-label="MO">{r.mo}</td>
                    <td className="font-bold" data-label="Assy">{r.assy}</td><td className="tabnum font-bold" data-label="Units">{r.units}</td><td data-label="Demand">{r.demand}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </TableFrame>
        </SectionCard>
      )}

      {cap.notes.length > 0 && cap.notes.map((n) => <Alert key={n} tone="warn">{n}</Alert>)}
      <p className="text-xs text-muted flex items-start gap-1.5"><Info size={12} className="mt-0.5 shrink-0" aria-hidden />
        Machine hours and rates come from the library (02_Machines). Change them there; the figures here follow at the next look. Nothing in the plan changes here.</p>
    </div>
  );
}
