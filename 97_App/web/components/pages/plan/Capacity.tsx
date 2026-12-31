"use client";

import { useEffect } from "react";
import { Failed, Fold, Loading, Notice, type Column } from "hadi-ui";
import { api, type CapCell, type CapResource, type PlanCapacity as Cap } from "@/lib/api";
import { num } from "@/lib/format";
import { FEW } from "@/lib/plan";
import { useTable, Table } from "../bits";
import { useApi, type Loaded } from "@/lib/useApi";
import { Part } from "../PartSign";
import { Heat } from "./Overview";

// Capacity of the plan (Beda 03-12, one app + the same plan): the library's machines (02_Machines) against this plan's own load,
// day by day: laser hours of the engine (same as the release check), fin machine day share, Hegstar frame sets, and the units
// of each assembly against the plan's day limit. Worked out on the server (core/capacity.py); nothing is edited here.

const NEAR = 0.85, over = (u: number | null | undefined, none?: boolean) => !!none || (u ?? 0) > 1 + 1e-9;
const share = (u: number | null | undefined, none?: boolean) => (none ? "no capacity" : u == null ? "—" : `${Math.round(u * 100)}%`);
const load = (r: { unit: string }, v: number) => (r.unit === "day share" ? `${Math.round(v * 100)}%` : num(v, r.unit === "h" ? 1 : 0));

/** The two notes every plan has (core/capacity.py cut_time_notes); any other one is a warning and stays in sight. */
const ROUTINE = /^(Bodor hours: |No laser parameters of their own, read from another row: )/;

export const useCapacity = (path: string) => useApi(`cap:${path}`, () => api.planCapacity(path));

/** What the capacity says first: the machine nearest its limit, and which are over it. */
export function CapacityFirst({ cap }: { cap: Loaded<Cap> }) {
  const c = cap.data;
  if (!c) return null;
  const b = c.bottleneck, more = c.resources.filter((r) => r.over_days > 0);
  if (!b) return <Notice tone="info">Nothing is loaded on any resource.</Notice>;
  return (
    <Notice tone={more.length ? "danger" : (b.util ?? 0) >= NEAR ? "warning" : "success"}>
      Bottleneck: <b>{b.name}</b> on {b.day} at <b>{share(b.util, b.util === null)}</b> of its capacity
      {more.length > 0 && <>. Over capacity: {more.map((r) => `${r.name} (${r.over_days} day${r.over_days > 1 ? "s" : ""})`).join(", ")}</>}
    </Notice>
  );
}

/** Each machine and assembly against its limit, day by day. */
export function Capacity({ cap, onDay }: { cap: Loaded<Cap>; onDay: (day: string) => void }) {
  const c = cap.data, table = useTable();
  // a card of Plans leads here, and it stands here only once it is read
  useEffect(() => {
    if (!c || window.location.hash !== "#capacity") return;
    document.getElementById("capacity")?.scrollIntoView();
    window.history.replaceState(window.history.state, "", window.location.pathname + window.location.search);      // once: not at each return to Overview
  }, [c]);
  if (cap.error) return <Part sign="laser" hue={1} title="Capacity"><Failed title="The capacity could not be worked out" onRetry={cap.reload}>{cap.error}</Failed></Part>;
  if (!c) return <Part sign="laser" hue={1} title="Capacity"><Loading rows={8} label="Working out the capacity" /></Part>;
  const rest = c.notes.filter((n) => ROUTINE.test(n)), warns = c.notes.filter((n) => !ROUTINE.test(n));
  const cell = new Map<string, CapCell>(c.cells.map((x) => [`${x.resource}|${x.day}`, x]));
  const at = (r: CapResource, d: string) => cell.get(`${r.id}|${d}`);
  const rows = [...c.resources].sort((a, b) => Number(a.kind !== "machine") - Number(b.kind !== "machine"));
  const limit = (r: CapResource, x: CapCell) => (x.capacity === null ? "?" : r.unit === "day share" ? "1 day" : `${num(x.capacity, 1)} ${r.unit}`);
  const columns: Column<CapResource>[] = [
    { id: "name", header: "Machine or assembly", pinned: true, width: 240, value: (r) => r.name, cell: (r) => <><b>{r.name}</b>{r.id === c.bottleneck?.resource && <span className="hd-muted"> · bottleneck</span>}</> },
    { id: "over_days", header: "Days over", kind: "number", width: 100, value: (r) => r.over_days, paleZero: true },
    ...c.days.map((d): Column<CapResource> => ({ id: d, header: d, kind: "number", width: 104, value: (r) => { const u = at(r, d)?.util; return u == null ? null : Math.round(u * 100); },
      cell: (r) => {
        const x = at(r, d);
        if (!x || (x.load === 0 && !x.no_capacity)) return <span className="hd-muted" aria-hidden>·</span>;
        const words = `${r.name}, ${d}: ${load(r, x.load)} of ${limit(r, x)}`;
        return <Heat share={Math.min(1, x.util ?? 1)} tone={over(x.util, x.no_capacity) ? "over" : (x.util ?? 0) >= NEAR ? "near" : undefined} label={`${words}. Open the day`} onOpen={() => onDay(d)}>{share(x.util, x.no_capacity)}</Heat>;
      } })),
    { id: "peak", header: "Peak", width: 160, hidden: c.days.length <= FEW, value: (r) => (r.peak_day ? `${share(r.peak_util, r.no_capacity)} on ${r.peak_day}` : null) },
    { id: "load", header: "Week load", width: 130, value: (r) => `${load(r, r.load)} ${r.unit === "day share" ? "of a day" : r.unit}` },
    { id: "capacity", header: "Week capacity", width: 140, value: (r) => (r.unit === "day share" ? `${num(r.capacity, 0)} days` : `${num(r.capacity, 0)} ${r.unit}`) },
    { id: "source", header: "Where it comes from", width: 640, hidden: c.days.length <= FEW, value: (r) => `${r.source}${r.confidence ? `. Confidence ${r.confidence}` : ""}` },
  ];
  return (
    <Part sign="laser" hue={1} title="Capacity" note="How full each one is, day by day. An estimate, never a limit.">
      <div id="capacity" className="hd-stack pg-at">
        <Table name="plan-capacity" {...table} label="Capacity use per day" noun={{ one: "resource", other: "resources" }} rows={rows} columns={columns} keep={c.days} rowKey={(r) => r.id} rowTone={(r) => (r.over_days ? "danger" : undefined)} full
          note="Over 100 % in red, from 85 % in amber. Machine hours and rates come from the library (02_Machines). Change them there; the figures here follow at the next look. Nothing in the plan changes here." />
        {warns.length > 0 && <Notice tone="warning"><ul className="pg-list">{warns.map((n) => <li key={n}>{n}</li>)}</ul></Notice>}
        {rest.length > 0 && <Fold title="What the hours rest on" count={rest.length}><ul className="pg-list">{rest.map((n) => <li key={n}>{n}</li>)}</ul></Fold>}
      </div>
    </Part>
  );
}
