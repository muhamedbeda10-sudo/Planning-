"use client";

import { useState, type ReactNode } from "react";
import { Button, Fold, Notice, type Column } from "hadi-ui";
import type { DemandPreview, PlanCapacity } from "@/lib/api";
import { num, numbered, pct } from "@/lib/format";
import { leftOutRows, leftOutWhy, sortWarnings, type LeftOutRow } from "@/lib/newPlan";
import { machinesOver } from "@/lib/plan";
import type { Loaded } from "@/lib/useApi";
import { Drawer, useTable, Table } from "../bits";
import { Capacity } from "../plan/Capacity";
import { OutsideWeek } from "../plan/LeftOver";

// What needs a look before and after a build: up to three short alerts, the worst first, each opening its rows in a window;
// and the file's other warnings, as quiet lines one press away. Zero of something is not shown.

interface Alert { key: string; tone: "danger" | "warning"; title: string; sub: string; see?: () => void; act?: ReactNode }

const LEFT_OUT: Column<LeftOutRow & { at: number }>[] = [
  { id: "model", header: "Model", pinned: true, width: 150, value: (r) => r.model, cell: (r) => <b>{r.model}</b> },
  { id: "mo", header: "MO", width: 150, value: (r) => r.mo || null },
  { id: "row", header: "Row of the file", kind: "number", width: 130, value: (r) => r.row },
  { id: "why", header: "Why", width: 230, value: (r) => r.why },
];

function LeftOutList({ rows, lines }: { rows: LeftOutRow[]; lines: string[] }) {
  const table = useTable(), all = numbered(rows);
  return (
    <>
      {all.length > 0 && <Table {...table} label="Orders left out of the plan" noun={{ one: "order", other: "orders" }} rows={all} columns={LEFT_OUT} rowKey={(r) => String(r.at)} phone="cards" />}
      {lines.length > 0 && <ul className="pg-list">{lines.map((l) => <li key={l}>{l}</li>)}</ul>}
    </>
  );
}

export function Look({ preview, cap, onDay }: {
  preview: DemandPreview | null; /** The capacity of the plan shown; null while there is none. */ cap: Loaded<PlanCapacity> | null; onDay: (day: string) => void;
}) {
  const [open, setOpen] = useState<"over" | "outside" | "left" | null>(null);
  const c = cap?.data ?? null;
  const alerts: Alert[] = [];
  const said = sortWarnings(preview?.warnings ?? []), out = preview ? leftOutRows(preview) : [];
  if (said.notRead.length) alerts.push({ key: "read", tone: "danger", title: "The file was not read whole", sub: said.notRead.join(". ") });
  const over = machinesOver(c);
  if (over.length) {
    const m = over[0], hours = m.unit === "h";
    alerts.push({ key: "over", tone: "danger", see: () => setOpen("over"),
      title: m.no_capacity ? `${m.name} has work and no capacity` : `${m.name} is over its ${hours ? "hours" : "capacity"} on ${m.over_days} of ${c!.days.length} ${c!.days.length === 1 ? "day" : "days"}`,
      sub: [m.peak_day && !m.no_capacity && `Worst: ${m.peak_day}, ${pct(m.peak_util === null ? null : 100 * m.peak_util, (m.peak_util ?? 0) < 1.005 ? 1 : 0)}`,
        over.length > 1 && `Also over: ${over.slice(1).map((r) => r.name).join(", ")}`].filter(Boolean).join(". ") || "See its days" });
  }
  if (cap?.error && !c) alerts.push({ key: "cap", tone: "warning", title: "The capacity could not be worked out", sub: cap.error, act: <Button busy={cap.loading} onClick={cap.reload}>Try again</Button> });
  const orders = new Set((c?.overflow ?? []).map((r) => `${r.model}|${r.so}|${r.mo}`)).size;
  if (orders) alerts.push({ key: "outside", tone: "warning", see: () => setOpen("outside"), sub: "What is left stays open demand",
    title: orders === 1 ? "One order does not fit whole in the week" : `${num(orders)} orders do not fit whole in the week` });
  if (out.length || said.leftOut.length) alerts.push({ key: "left", tone: "warning", see: () => setOpen("left"),
    title: !out.length ? "The file leaves orders out" : out.length === 1 ? "One order is left out" : `${num(out.length)} orders are left out`,
    sub: out.length ? leftOutWhy(out) : said.leftOut[0] });

  const w = preview?.kind === "weekly_plan" ? preview.weekly : undefined;
  const about = [...said.other, ...(w ? [`Due dates: the oven loading days of ${w.sheet}, ${w.oven_days[0]} to ${w.oven_days.at(-1)}. ${w.balances} balances of earlier weeks are cut first.`] : [])];

  return (
    <>
      {alerts.length > 0 && (
        <ul className="pg-alerts" aria-label="What needs a look">
          {alerts.slice(0, 3).map((a) => (
            <li key={a.key}>
              <Notice tone={a.tone} action={a.act ?? (a.see && <Button variant="quiet" onClick={a.see} aria-label={`${a.title}. See them`}>See</Button>)}>
                <b>{a.title}</b><span className="pg-line hd-muted">{a.sub}</span>
              </Notice>
            </li>
          ))}
        </ul>
      )}
      {about.length > 0 && <Fold title="About the file" count={about.length}><ul className="pg-list">{about.map((l) => <li key={l}>{l}</li>)}</ul></Fold>}
      <Drawer open={open === "over"} onClose={() => setOpen(null)} title="Over capacity">{cap && <Capacity cap={cap} onDay={(d) => { setOpen(null); onDay(d); }} />}</Drawer>
      <Drawer open={open === "outside"} onClose={() => setOpen(null)} title="Orders that do not fit in the week">
        <p className="hd-muted">They stay open demand. After the plan is accepted and its actual cuts are entered they are the next plan&apos;s backlog.</p>
        {c && <OutsideWeek rows={c.overflow} />}
      </Drawer>
      <Drawer open={open === "left"} onClose={() => setOpen(null)} title="Left out of the plan"><LeftOutList rows={out} lines={said.leftOut} /></Drawer>
    </>
  );
}
