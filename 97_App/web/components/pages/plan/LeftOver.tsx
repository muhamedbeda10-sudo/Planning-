"use client";

import { useEffect, useState } from "react";
import { List } from "lucide-react";
import { Beside, Button, Notice, SidePanel, Sign, Tile, Tiles, type Column } from "hadi-ui";
import { api, type Plan, type PlanCapacity } from "@/lib/api";
import { isoDay, num, numbered } from "@/lib/format";
import { unitsOf, type LateRow } from "@/lib/late";
import { overflowUnits, unitsText } from "@/lib/plan";
import { useApi, type Loaded } from "@/lib/useApi";
import { ASSEMBLY, exportAs, LINE, useTable, Table } from "../bits";

type Late = LateRow & { at: number };
type Outside = PlanCapacity["overflow"][number] & { at: number };
const UNITS = { id: "units", header: "Units", kind: "number" as const, width: 85, value: (r: { units: number | string }) => Number(r.units), total: "sum" as const };
// the panel is narrow: what a line is about first, its order numbers after it
const [MODEL, ...ORDER] = LINE, WHICH = { ...ASSEMBLY, width: 105 };
const LATE: Column<Late>[] = [
  MODEL, WHICH, UNITS,
  { id: "days_late", header: "Days late", kind: "number", width: 110, value: (r) => r.days_late, bar: {}, about: { counts: "Working days between the cutting due and the day the plan cuts it" } },
  ...ORDER,
  { id: "due", header: "Cutting due", kind: "date", width: 115, value: (r) => r.due, cell: (r) => isoDay(r.due) },
  { id: "planned", header: "Planned", kind: "date", width: 115, value: (r) => r.planned, cell: (r) => isoDay(r.planned) },
];
const OUTSIDE: Column<Outside>[] = [MODEL, WHICH, UNITS, ...ORDER, { id: "demand", header: "Demand", width: 130, value: (r) => r.demand }];

/** The units that do not fit in the week, row by row: beside the plan's card of them, and on New plan. */
export function OutsideWeek({ rows }: { rows: PlanCapacity["overflow"] }) {
  const table = useTable(), all = numbered(rows);
  return (
    <Table name="plan-outside" {...table} label="Units outside the week" noun={{ one: "row", other: "rows" }} rows={all} columns={OUTSIDE} rowKey={(r) => String(r.at)} phone="cards" pageSize={25} full onExport={exportAs("outside_the_week", OUTSIDE)} />
  );
}

/** What the plan cannot give as it was asked for: the units cut after their due, and those that do not fit in the week. One card
 *  each, and its list beside it; a figure and its list are the same rows. Nothing late and nothing outside says so in a line. */
export function LeftOver({ plan, cap }: { plan: Plan; cap: Loaded<PlanCapacity> }) {
  const file = plan.files?.find((f) => f.id === "late");
  const late = useApi(file ? `late:${file.path}:${file.size}` : null, () => api.lateUnits(file!.path));
  const [open, setOpen] = useState<"late" | "outside" | null>(null);
  const lateTable = useTable();
  // a card of Plans leads straight to the orders outside the week
  useEffect(() => {
    if (window.location.hash !== "#outside") return;
    // eslint-disable-next-line react-hooks/set-state-in-effect -- read once from the address after mount (static page)
    setOpen("outside");
    window.history.replaceState(window.history.state, "", window.location.pathname + window.location.search);
  }, []);
  const lates = late.data ? numbered(late.data) : null, outs = cap.data ? numbered(cap.data.overflow) : null;
  if ((file && !late.data && !late.error) || (!cap.data && !cap.error)) return null;      // on its way: neither a card nor "none"
  const nLate = lates && unitsOf(lates), nOut = outs && unitsOf(outs), shut = () => setOpen(null);
  if (nLate === 0 && nOut === 0) return <Notice tone="success">Every unit of this plan is cut by its cutting due, and all of them fit in the week.</Notice>;
  const see = (what: "late" | "outside") => <Button icon={<List />} aria-pressed={open === what} onClick={() => setOpen(open === what ? null : what)}>See the orders</Button>;
  return (
    <Beside name="plan-left-over" width={620} panel={open === "late" && lates?.length ? (
      <SidePanel panelKey="late" title={nLate === 1 ? "One unit is cut late" : `${num(nLate)} units are cut late`} sub="By line, the latest first" onClose={shut}>
        <Table name="plan-late" {...lateTable} label="Units cut late" noun={{ one: "line", other: "lines" }} rows={lates} columns={LATE} rowKey={(r) => String(r.at)} phone="cards" pageSize={25} full onExport={exportAs("late_units", LATE)} />
      </SidePanel>
    ) : open === "outside" && outs?.length ? (
      <SidePanel panelKey="outside" title={nOut === 1 ? "One unit outside the week" : `${num(nOut)} units outside the week`} sub="Not in the workshop file" onClose={shut}>
        <p className="hd-muted">They stay open on this plan. After its actual cuts are entered they are the next plan&apos;s backlog.</p>
        <OutsideWeek rows={cap.data!.overflow} />
      </SidePanel>
    ) : null}>
      <Tiles label="What the plan cannot give as asked">
        {nLate !== 0 && (nLate === null ? (
          <Tile sign={<Sign name="gap" />} title="The late units are not known" figure={{ value: "—", label: "units cut late" }}
            note={late.error ? `Their list could not be read: ${late.error}` : "This plan was built before its late units were listed; a new build lists them"} action={late.error ? <Button onClick={late.reload}>Try again</Button> : undefined} />
        ) : (
          <Tile sign={<Sign name="calendar" />} title={nLate === 1 ? "One unit is cut after its due" : `${num(nLate)} units are cut after their due`} note={`The latest by ${num(lates![0].days_late)} working ${lates![0].days_late === 1 ? "day" : "days"}, in ${num(lates!.length)} ${lates!.length === 1 ? "row" : "rows"}`}
            figure={{ value: num(nLate), label: "units cut late", tone: "danger" }} action={see("late")} />
        ))}
        {nOut !== 0 && (nOut === null ? (
          <Tile sign={<Sign name="gap" />} title="The units outside the week are not known" figure={{ value: "—", label: "units left over" }} note={`They could not be read: ${cap.error}`} action={<Button onClick={cap.reload}>Try again</Button>} />
        ) : (
          <Tile sign={<Sign name="gap" />} title={nOut === 1 ? "One unit does not fit in the week" : `${num(nOut)} units do not fit in the week`} note={`Not in the workshop file: ${unitsText(overflowUnits(cap.data!)).replaceAll(" · ", ", ")}`}
            figure={{ value: num(nOut), label: "units left over", tone: "warning" }} action={see("outside")} />
        ))}
      </Tiles>
    </Beside>
  );
}
