"use client";

import { useState } from "react";
import { Boxes, Loader2, RefreshCw } from "lucide-react";
import { api, type BatchModel } from "@/lib/api";
import { useApi } from "@/lib/useApi";
import { pct } from "@/lib/format";
import { Alert, Ltr, SectionCard } from "@/components/primitives";
import { useToast } from "@/components/Toast";
import { Badge } from "@/components/Badge";

// D211 batch per model (Beda 09-12): the units of a model are cut in batches of K whole units on every thickness, so a
// batch closes K complete units. The engine tries every K, marks the best (least sheet area = best use, then fewest
// programs) and the plan is built with it; Beda may pick another K per model (or type any), and the plan is built again
// with his picks (a new plan, same inputs). Nothing is picked on a nested plan: pick first, then Generate nesting.

const choice = (m: BatchModel) => m.picked ?? m.best_k ?? 0;

export function PlanBatch({ path }: { path: string }) {
  const b = useApi(`batch:${path}`, () => api.planBatch(path));
  const toast = useToast();
  const [picks, setPicks] = useState<Record<string, number>>({});
  const [busy, setBusy] = useState(false);
  const [started, setStarted] = useState<string | null>(null);
  if (b.error || !b.data || !b.data.available || b.data.models.length === 0) return null;
  const d = b.data;
  const cur = (m: BatchModel) => picks[m.model] ?? choice(m);
  const changed = d.models.filter((m) => cur(m) !== choice(m));
  const go = async () => {
    setBusy(true);
    try {
      const all = Object.fromEntries(d.models.map((m) => [m.model, cur(m) === m.best_k ? 0 : cur(m)]));
      const r = await api.rebatch(path, all);
      setStarted(r.run_id);
      toast(`Plan building again with your batch sizes (${r.run_id}). Follow it in the build log on New plan.`);
    } catch (e) { toast((e as Error).message, true); }
    setBusy(false);
  };
  return (
    <SectionCard
      title={<><Boxes size={13} className="inline -mt-0.5 me-1" aria-hidden />Batch per model · {d.models.length}</>}
      description="Units of one model cut together on every thickness (whole units each batch). ★ = best (least sheet area = best use, then fewest programs). The plan is built with your pick, else the best."
      end={d.nested ? undefined : started
        ? <span role="status"><Badge tone="info" icon={<Loader2 size={12} className="animate-spin" />}>Building {started}</Badge></span>
        : <button type="button" className="btn btn-primary btn-sm" onClick={go} disabled={busy || changed.length === 0}
            title="Build this plan again from the same inputs with these batch sizes">
            {busy ? <Loader2 size={14} className="animate-spin" aria-hidden /> : <RefreshCw size={14} aria-hidden />}Build with these batches{changed.length ? ` (${changed.length})` : ""}
          </button>}>
      <div className="space-y-2">
        {d.split.length > 0 && (
          <Alert tone="warn">
            Not on one day (no room in the day limit before the due date): {d.split.map((s) => `${s.model} ${s.assy} ${s.units} units`).join(", ")}
          </Alert>
        )}
        <div className="dt" dir="ltr" data-dense style={{ maxHeight: "460px" }}>
          <table aria-label="Batch size per model">
            <thead>
              <tr><th className="start">Bom</th><th>Units</th><th>Batch (units)</th><th>Sheets</th><th>Used</th><th>Scrap</th><th>Programs</th><th>Each thickness alone</th></tr>
            </thead>
            <tbody>
              {d.models.map((m) => {
                const k = cur(m); const o = m.options.find((x) => x.k === k);
                return (
                  <tr key={m.model}>
                    <td className="start code font-semibold">{m.model}</td>
                    <td className="tabnum">{m.units}</td>
                    <td>
                      {d.nested
                        ? <span className="tabnum font-bold">{m.used_k ?? "—"}</span>
                        : (
                          <select className="ctl" aria-label={`Batch size of ${m.model}`} value={k}
                            onChange={(e) => setPicks((p) => ({ ...p, [m.model]: Number(e.target.value) }))}>
                            {m.options.map((x) => (
                              <option key={x.k} value={x.k}>{x.k}{x.k === m.best_k ? " ★" : ""} · {x.sheets} sh · {pct(x.util_pct)}</option>
                            ))}
                          </select>
                        )}
                      {m.used_k !== null && m.used_k !== k && !d.nested && <span className="ms-1 text-xs text-muted">(built {m.used_k})</span>}
                    </td>
                    <td className="tabnum font-bold">{o?.sheets ?? "—"}</td>
                    <td className="tabnum">{pct(o?.util_pct)}</td>
                    <td className="tabnum">{pct(o?.scrap_pct)}</td>
                    <td className="tabnum">{o?.programs ?? "—"}</td>
                    <td className="tabnum text-muted"><Ltr>{m.today.sheets} sh · {pct(m.today.util_pct)} · {m.today.programs} prog</Ltr></td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
        <p className="text-xs text-muted">Sheets here are the rough nest (rectangles + the operator&apos;s programs); the final nest is usually a little lower.</p>
      </div>
    </SectionCard>
  );
}
