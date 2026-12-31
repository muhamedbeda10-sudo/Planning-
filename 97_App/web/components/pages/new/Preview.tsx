"use client";

import { useMemo, useState } from "react";
import { Failed, Loading, type Column } from "hadi-ui";
import { api, type Plan, type PlanCapacity, type RunRow } from "@/lib/api";
import { num, pct, planHref, releaseState } from "@/lib/format";
import { dayStats, machinesOver, planKpis, splitDay } from "@/lib/plan";
import { useApi, type Loaded } from "@/lib/useApi";
import { Drawer, LinkButton, RELEASE, useTable, Table } from "../bits";
import { BigFigure, Part } from "../PartSign";
import { Finished } from "../plan/Days";
import { Drawings } from "../plan/Drawings";

interface Row { key: string; material: string; thk: number; days: Record<string, number>; all: number }

/** The sheets to issue of each day and plate (material + mm; sheet sizes added together), the most sheets first. */
function pivot(p: Plan) {
  const rows = new Map<string, Row>(), some = new Set<string>();
  for (const d of p.days) {
    for (const r of p.issue[d] ?? []) {
      if (r.machine === "Total" || !r.issue) continue;
      const material = r.material ?? "", thk = r.thk ?? 0, key = `${thk}|${material}`;
      const row = rows.get(key) ?? { key, material, thk, days: {}, all: 0 };
      row.days[d] = (row.days[d] ?? 0) + r.issue; row.all += r.issue;
      rows.set(key, row); some.add(d);
    }
  }
  return { rows: [...rows.values()].sort((a, b) => b.all - a.all || a.thk - b.thk || a.material.localeCompare(b.material)), days: p.days.filter((d) => some.has(d)) };
}

/** The laser a day loads most, as a share of its hours: null = not known, "none" = work and no capacity at all. */
function laserOf(cap: PlanCapacity | null) {
  const lasers = new Set(cap?.resources.filter((r) => r.unit === "h").map((r) => r.id));
  const by = new Map<string, number | "none">();
  for (const c of cap?.cells ?? []) {
    if (!lasers.has(c.resource)) continue;
    const was = by.get(c.day);
    if (c.no_capacity) by.set(c.day, "none");
    else if (c.util !== null && was !== "none") by.set(c.day, Math.max(c.util, was ?? 0));
  }
  return (d: string) => by.get(d) ?? null;
}

/** What the inputs give (Beda 03-12, two steps): the plan built by the scheduler on Build, without nesting. The sheets are the
 *  plan's own count before nesting. Its four figures, a card for each day, and the sheets of each plate. */
export function Preview({ run, path, cap }: { run: RunRow; path: string; cap: Loaded<PlanCapacity> }) {
  const plan = useApi(`plan:${path}`, () => api.plan(path));
  const table = useTable();
  const [day, setDay] = useState<string | null>(null);
  const p = plan.data;
  const { rows, days } = useMemo(() => (p ? pivot(p) : { rows: [], days: [] }), [p]);
  const laser = useMemo(() => laserOf(cap.data), [cap.data]);
  if (plan.error && !p) return <Failed title="The preview's plan could not be read" onRetry={plan.reload}>{plan.error}</Failed>;
  if (!p) return <Loading rows={8} label="Reading the plan" />;
  const k = planKpis(p), check = { ...p.check, verdict: p.check.verdict ?? run.release }, state = releaseState(check), stats = dayStats(p);
  const most = Math.max(1, ...stats.map((s) => s.issue)), top = Math.max(1, ...rows.map((r) => r.all));
  const near = cap.data && !machinesOver(cap.data).length ? cap.data.bottleneck : null;
  const columns: Column<Row>[] = [
    { id: "thk", header: "Plate", pinned: true, width: 150, value: (r) => r.thk, total: () => "Total", cell: (r) => <><b>{num(r.thk, 1)} mm</b> <span className="hd-muted">{r.material}</span></> },
    { id: "all", header: "Sheets", kind: "number", width: 190, value: (r) => r.all, bar: { to: top }, total: "sum" },
    ...days.map((d): Column<Row> => ({ id: d, header: d, kind: "number", width: 100, value: (r) => r.days[d] ?? 0, cell: (r) => (r.days[d] ? num(r.days[d]) : <span className="hd-muted" aria-hidden>·</span>), total: "sum" })),
  ];
  return (
    <>
      <ul className="pg-bigs" aria-label="Preview figures">
        <BigFigure label="Complete sets" value={num(k.sets)} />
        <BigFigure hue={1} label="Sheets" value={num(k.issue)} note={`Net ${num(k.net, 1)}`} />
        <BigFigure hue={4} label="Cutting days" value={num(k.days)} />
        <BigFigure hue={3} label="Checks passed" value={check.total ? `${check.passed} of ${check.total}` : "—"} share={check.total ? (check.passed ?? 0) / check.total : null} tone={state === "ok" ? "success" : state === "blocked" ? "danger" : undefined} note={RELEASE[state]} />
      </ul>
      <Drawings all={p.drawings} />
      <div className="pg-day-plate" data-few={stats.length <= 4 || undefined}>
      <Part sign="laser" title="Sheets a day" note={<>Press a day to see its models. Before nesting.{near && <> Nearest its limit: {near.name} on {near.day}, {near.util === null ? "—" : `${Math.round(near.util * 100)}%`}.</>}</>}>
        <ol className="pg-cards" dir="ltr" aria-label="The days of the plan">
          {stats.map((s) => {
            const { wd, date } = splitDay(s.day), u = laser(s.day), over = u === "none" || (u ?? 0) > 1 + 1e-9;
            const share = u === null ? "—" : u === "none" ? "no capacity" : pct(100 * u, over && u < 1.005 ? 1 : 0);
            return (
              <li key={s.day}>
                <button type="button" className="pg-day" data-over={over || undefined} onClick={() => setDay(s.day)}
                  aria-label={`${s.day}: ${num(s.issue)} sheets, ${s.sets} sets of ${s.models} ${s.models === 1 ? "model" : "models"}, laser ${share}${over ? ", over its hours" : ""}. Show its models`}>
                  <span><b>{wd || date}</b> {wd && <small>{date}</small>}</span>
                  <span className="pg-day-bar"><i style={{ blockSize: `${(100 * s.issue) / most}%` }} /></span>
                  <span><strong>{num(s.issue)}</strong> <small>sheets</small></span>
                  <small>{num(s.sets)} sets · {s.models} {s.models === 1 ? "model" : "models"}</small>
                  <small className="pg-day-laser">Laser {share}{over && " over"}</small>
                </button>
              </li>
            );
          })}
        </ol>
      </Part>
      <Part sign="sheet" hue={1} title="Sheets by plate" note="The most sheets first">
        <Table {...table} label="Sheets to issue of each day and plate" noun={{ one: "plate", other: "plates" }} rows={rows} columns={columns} keep={days} rowKey={(r) => r.key} zoom={false}
          empty={<p className="hd-muted">No sheet is issued in this plan.</p>} />
      </Part>
      </div>
      <Drawer open={!!day} onClose={() => setDay(null)} title={day ?? ""}>
        {day && <>
          <Finished rows={p.finished.filter((r) => r.day === day)} />
          <div><LinkButton href={planHref(path, `&tab=days&day=${encodeURIComponent(day)}`)}>Open this day on the plan</LinkButton></div>
        </>}
      </Drawer>
    </>
  );
}
