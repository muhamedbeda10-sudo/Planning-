"use client";

import { api, type CapResource, type PlanCapacity as Cap } from "@/lib/api";
import { useApi } from "@/lib/useApi";
import { Alert, Ltr } from "@/components/primitives";

const pctTxt = (u: number | null | undefined, noCap?: boolean) => (noCap ? "no capacity" : u === null || u === undefined ? "—" : `${Math.round(u * 100)}%`);

/** The bottleneck line of the New-plan preview: the same data and words as a plan's own (components/pages/plan/Capacity). */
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
