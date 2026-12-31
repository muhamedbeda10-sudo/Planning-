"use client";

import { useState } from "react";
import { Hammer } from "lucide-react";
import { Button, Notice, Status, type Column } from "hadi-ui";
import { useToast } from "@/components/Toast";
import { change } from "@/lib/api";
import type { RunWords } from "@/lib/buildRun";
import { changedLaserRows, handText, LASER, laserRows, lineKey, WAY, type ChangeResult, type ChangeStatus, type LaserRow, type MovedOrder, type WayId } from "@/lib/change";
import { isoDay, num } from "@/lib/format";
import { useStored } from "@/lib/useApi";
import { BigFigure, Part } from "../PartSign";
import { Best, Code, exportAs, LINE, Table, useTable } from "../bits";
import { RunJob } from "../RunJob";

const RUN: RunWords = {
  name: "The new plan", ended: "This build has ended; its row stands under Earlier builds on New plan.", made: "The new plan is built. Look at it, then accept it",
  madeBadly: "The new plan was built", stopped: "The build stopped", open: "Open the new plan",
};
const hrs = (h: number) => num(Math.round(h));
const past = (d: string | null) => (d === null ? "New" : d ? isoDay(d) : "After the week");
const moved = (r: MovedOrder) => (r.new ? "New" : r.days === null ? "In the week now" : r.days > 0 ? `${r.days} later` : r.days < 0 ? `${-r.days} sooner` : "Same day");

/** `over`: a day past the week, which a plan of the week does not build */
const columnsOf = (over: (d: string) => boolean): Column<MovedOrder>[] => [
  ...LINE,
  { id: "units", header: "Units", kind: "number", width: 80, value: (r) => r.units },
  { id: "before", header: "Ended", width: 130, value: (r) => r.before ?? "", cell: (r) => past(r.before) },
  { id: "after", header: "Ends now", width: 130, value: (r) => r.after, cell: (r) => <b>{over(r.after) ? "After the week" : isoDay(r.after)}</b> },
  { id: "days", header: "Working days", kind: "number", width: 170, value: (r) => r.days ?? 0, cell: (r) => <span className="hd-row pg-end">{r.urgent && <Status tone="info">Urgent</Status>}<Status tone={!r.urgent && (r.days ?? 0) > 0 ? "warning" : (r.days ?? 0) < 0 ? "success" : "neutral"}>{moved(r)}</Status></span> },
  { id: "late", header: "Late after it", kind: "number", width: 130, value: (r) => r.late, about: { counts: "Working days after the order's cutting due, by its new last day" } },
];

/** The two ways side by side, who moves in the one that is picked, by name, and its lasers' hours. */
export function Result({ is, r }: { is: ChangeStatus; r: ChangeResult }) {
  const pastWeek = (d: string) => !r.all_days && !!r.week_end && d > r.week_end, ORDERS = columnsOf(pastWeek);
  const toast = useToast(), orders = useTable(), hours = useTable();
  const [way, setWay] = useState<WayId>(r.best ?? "keep");
  const [nest, setNest] = useStored("new-nest-too", true);
  const [busy, setBusy] = useState(false);
  const [run, setRun] = useState<string | null>(null);
  const w = r.ways[way], rows = laserRows(r), closed = Object.entries(r.laser_down?.closed ?? {}).filter(([d]) => d >= r.first_day), lasers = changedLaserRows(rows, way);
  const over = lasers.filter((x) => x.over.includes(way)), byHand = w.hand ?? [], hand = byHand.filter((h) => !h.same);
  const build = async () => {
    setBusy(true);
    try { setRun((await change.build(is.id, way, nest)).run_id); } catch (e) { toast((e as Error).message, true); }
    setBusy(false);
  };
  const hoursOf = (id: "now" | WayId) => (x: LaserRow) => x[id];
  const LASERS: Column<LaserRow>[] = [
    { id: "date", header: "Day", pinned: true, width: 130, value: (x) => x.date, cell: (x) => isoDay(x.date) },
    { id: "laser", header: "Laser", width: 170, value: (x) => x.laser, cell: (x) => <span className="hd-row"><b>{LASER[x.laser] ?? x.laser}</b>{x.down && <Status tone="danger">Down</Status>}</span> },
    { id: "now", header: "Hours now", kind: "number", width: 110, value: hoursOf("now"), cell: (x) => (x.now === null ? "—" : hrs(x.now)) },
    { id: "then", header: "Hours then", kind: "number", width: 150, value: hoursOf(way), cell: (x) => <span className="hd-row pg-end">{x.over.includes(way) && <Status tone="warning">Over {num(r.laser_hours[x.laser] ?? 0)}</Status>}<b>{x[way] === null ? "0" : hrs(x[way]!)}</b></span> },
  ];
  if (run) return <RunJob runId={run} words={RUN} onAgain={() => setRun(null)} />;
  return (
    <>
      {r.stale && <Notice tone="warning">Sheets were recorded as cut since this was worked out: work it out again.</Notice>}
      <Part sign="laser" title="Two ways" note={closed.length ? `Plate no laser can cut then: ${closed.map(([d, t]) => `${isoDay(d)}: ${t.map((x) => num(x)).join(", ")} mm`).join("; ")}` : r.laser_down?.windows.length ? "The other laser cuts every plate of those days." : undefined}>
        <div className="pg-pair" role="radiogroup" aria-label="The way to take">
          {(["keep", "again"] as const).map((k) => { const x = r.ways[k]; return (
            <label key={k} className="pg-way" data-on={k === way || undefined}>
              <span className="hd-row"><input type="radio" name="way" checked={k === way} onChange={() => setWay(k)} /><b>{WAY[k].name}</b>{k === r.best && <Best>Fewest late</Best>}</span>
              <span className="hd-muted">{WAY[k].says}</span>
              {x.ok ? (
                <ul className="pg-bigs" aria-label={WAY[k].name}>
                  <BigFigure value={x.later} label="Orders end later" note={`of ${num(r.orders)} orders`} share={r.orders ? x.later / r.orders : null} tone={x.later ? "warning" : "success"} />
                  <BigFigure hue={1} value={x.sooner} label="End sooner" note="orders" />
                  <BigFigure hue={2} value={Math.max(0, ...x.orders.map((o) => o.days ?? 0))} label="Most days later" note="working days" />
                  <BigFigure hue={3} value={isoDay(x.last_day).slice(4)} label="Last cutting day" note={isoDay(x.last_day).slice(0, 3)} />
                </ul>
              ) : <Notice tone="danger">It breaks a rule of the plan: {x.errors.slice(0, 2).join(". ")}</Notice>}
            </label>
          ); })}
        </div>
      </Part>
      <Part sign="transformer" hue={2} title="Who moves" note={WAY[way].name}>
        {w.orders.length ? <Table name="change-orders" {...orders} label="Orders that move" noun={{ one: "order", other: "orders" }} rows={w.orders} columns={ORDERS} keep={["days"]} rowKey={lineKey} phone="cards" pageSize={15} onExport={exportAs(`${is.id}_orders`, ORDERS)} />
          : <p className="hd-muted">Every order ends on the day it had.</p>}
      </Part>
      {byHand.length > 0 && <Notice tone={hand.length ? "warning" : "info"}><b>{byHand.length} {byHand.length === 1 ? "nest" : "nests"} changed by hand.</b> {hand.length
        ? <>On these days the orders change, so only the sheets whose pieces are still there are kept: {hand.map(handText).join("; ")}.{hand.length < byHand.length && " The others are on days that stay as they are."}</>
        : "Their days stay as they are, so they should go into the new plan as they are."} The new planThe new plan&apos;s nesting says what was kept of eachapos;s page says what was kept of each, once it is nested.</Notice>}
      <div className="hd-row pg-build">
        <Button variant="main" icon={<Hammer />} busy={busy} disabled={!w.ok || r.stale} onClick={() => void build()}>Build this plan</Button>
        <label className="hd-row"><input type="checkbox" className="pg-check" checked={nest} onChange={(e) => setNest(e.target.checked)} />Nest it too</label>
        <span className="hd-muted">{is.accepted ? <>Plan <Code>{is.plan}</Code> goes on until you accept the new one, by {isoDay(r.first_day)}. A unit whose laser parts are all cut is not planned again, its saw parts neither.</> : "Nothing is accepted by it."}</span>
      </div>
      {"error" in r.lasers ? <Notice tone="warning">The lasers&apos; hours could not be worked out: {r.lasers.error}</Notice> : lasers.length > 0 && (
        <Part sign="sheet" hue={3} title="Laser hours that change" note="An estimate, not measured. It limits nothing.">
          {over.length > 0 && <Notice tone="warning">{over.length === 1 ? "One laser day" : `${over.length} laser days`} would hold more than the laser&apos;s hours, and more than now.</Notice>}
          <Table name="change-lasers" {...hours} label="Laser hours that change" noun={{ one: "row", other: "rows" }} rows={lasers} columns={LASERS} keep={["laser", "now", "then"]} rowKey={(x) => `${x.date}|${x.laser}`} phone="cards" pageSize={10} onExport={exportAs(`${is.id}_lasers`, LASERS)} />
        </Part>
      )}
    </>
  );
}
