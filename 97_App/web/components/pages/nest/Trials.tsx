"use client";

import { RotateCcw, Square, Trash2 } from "lucide-react";
import { Button, Empty, Status, type Column } from "hadi-ui";
import { exportAs, RowMenu, Table, useTable } from "@/components/pages/bits";
import { useDelete } from "@/components/pages/DeletePlan";
import { progressText } from "@/lib/buildRun";
import { api, type FreeJob } from "@/lib/api";
import { durationText, num, stamp } from "@/lib/format";
import { isBest, trialGroups, type Figure } from "@/lib/freeNest";

const STATE = { running: { tone: "info", word: "Running" }, waiting: { tone: "neutral", word: "Waits its turn" }, done: { tone: "success", word: "Done" }, stopped: { tone: "neutral", word: "Stopped" }, failed: { tone: "danger", word: "Failed" } } as const;
const FIGURES: Figure[] = ["sheets", "layouts", "use_pct", "cut_m", "pierces"];
const said = (j: FreeJob) => [j.asked, j.settings].filter(Boolean).join("; ");
const partsFrom = (j: FreeJob) => !Object.keys(j.versions ?? {}).length ? "the old data" : j.models.map((m) => (j.versions?.[m] ? `${j.models.length > 1 ? `${m}: ` : ""}drawing, version ${j.versions[m]}${j.draft?.[m] ? ", not confirmed" : ""}` : j.models.length > 1 ? `${m}: old data` : "the old data")).join("; ");

export function Trials({ jobs, loading, error, onRetry, shown, picked, onPicked, onOpen, onStop, onAgain, onDeleted }: {
  jobs: FreeJob[]; loading: boolean; error: string | null; onRetry: () => void; shown: string | null; picked: string[]; onPicked: (ids: string[]) => void;
  onOpen: (id: string) => void; onStop: (j: FreeJob) => void; onAgain: (j: FreeJob) => void; onDeleted: (id: string) => void;
}) {
  const table = useTable();
  const groups = trialGroups(jobs), marked = jobs.some((j) => FIGURES.some((k) => isBest(j, jobs, k)));
  const figure = (id: Figure, header: string, width: number, digits = 0): Column<FreeJob> => ({ id, header, kind: "number", width, value: (j) => j.totals?.[id] ?? null,
    cell: (j) => { const v = j.totals?.[id]; return v == null ? "—" : isBest(j, jobs, id) ? <span className="pg-best" title="The best of its group">{num(v, digits)}</span> : num(v, digits); } });
  // what a trial left out, or why it failed, is read in full: the column is wide while one of them has something to say
  const told = jobs.some((j) => j.state === "running" || j.error || j.missing || Object.keys(j.draft ?? {}).length || (j.totals && j.totals.placed < j.totals.pieces));
  // its buttons stand before the figures that may lie past the edge
  const OPEN: Column<FreeJob> = { id: "open", header: "", width: 128, sortable: false, filterable: false, value: () => "", cell: (j) => <Actions j={j} shown={j.id === shown} {...{ onOpen, onStop, onAgain, onDeleted }} /> };
  const columns: Column<FreeJob>[] = [
    { id: "created", header: "Made", pinned: true, width: 160, value: (j) => j.created, cell: (j) => <><b className="pg-nowrap">{stamp(j.created)}</b>{j.asked && <><br /><span className="hd-muted pg-wrap">{j.asked}</span></>}</> },
    { id: "pick", header: "Compare", width: 104, sortable: false, filterable: false, value: (j) => (picked.includes(j.id) ? "Yes" : "No"),
      cell: (j) => <input type="checkbox" checked={picked.includes(j.id)} disabled={j.state !== "done"} aria-label={`Compare the trial of ${stamp(j.created)}`} title={j.state === "done" ? "Compare" : "Only a finished trial can be compared"}
        onChange={() => onPicked(picked.includes(j.id) ? picked.filter((x) => x !== j.id) : [...picked, j.id])} /> },
    { id: "state", header: "State", width: told ? 196 : 102, value: (j) => j.state, cell: (j) => (
      <span className="pg-told">
        <Status tone={STATE[j.state].tone}>{STATE[j.state].word}</Status>
        {Object.keys(j.draft ?? {}).length > 0 && <Status tone="warning">Not confirmed</Status>}
        {j.state === "running" && <span className="hd-muted">{progressText(j)}</span>}
        {j.error && <span title={j.error}>{j.error.split(" | ").pop()}</span>}
        {!!j.missing && <Status tone="warning">{j.missing} line{j.missing > 1 ? "s" : ""} not nested</Status>}
        {j.totals && j.totals.placed < j.totals.pieces && <Status tone="warning">{num(j.totals.pieces - j.totals.placed)} pieces not placed</Status>}
      </span>
    ) },
    OPEN, figure("sheets", "Sheets", 76), figure("layouts", "Programs", 90), figure("use_pct", "Use %", 76, 1), figure("cut_m", "Cut (m)", 80, 1), figure("pierces", "Pierces", 80),
    { id: "settings", header: "Settings", width: 186, value: said, cell: (j) => (said(j) ? <span title={said(j)}>{said(j)}</span> : "—") },
    { id: "pieces", header: "Pieces", kind: "number", width: 82, hidden: true, value: (j) => j.pieces },
    { id: "from", header: "Parts from", width: 156, hidden: true, value: (j) => partsFrom(j), cell: (j) => <span className="pg-wrap" data-tone={Object.keys(j.draft ?? {}).length ? "warning" : undefined}>{partsFrom(j)}</span> },
    { id: "seconds", header: "Took", kind: "number", width: 82, hidden: true, value: (j) => j.seconds ?? null, cell: (j) => (j.seconds != null ? durationText(j.seconds * 1000) : "—") },
  ];
  return (
      <Table label="Trials" toolbar={<span className="hd-muted">The last 20.{marked && <> <span className="pg-best">Green</span> is the best of the trials of the same parts.</>}</span>}
        onOpen={(j) => { if (j.state === "done") onOpen(j.id); }} noun={{ one: "trial", other: "trials" }} {...table} rows={jobs} columns={columns} keep={["created", "pick", "state", "settings", ...FIGURES, "open"]} rowKey={(j) => j.id} phone="cards" loading={loading} onExport={exportAs("trials", columns, {}, ["created", "pick", "state", ...FIGURES, "settings", "pieces", "from", "seconds", "open"])}
        groupBy={{ key: (j) => groups[j.id] }}
        error={error && !jobs.length ? { title: "The trials could not be read", body: error, onRetry } : undefined}
        empty={<Empty title="No trial yet">Add parts and nest them.</Empty>} />
  );
}

function Actions({ j, shown, onOpen, onStop, onAgain, onDeleted }: { j: FreeJob; shown: boolean; onOpen: (id: string) => void; onStop: (j: FreeJob) => void; onAgain: (j: FreeJob) => void; onDeleted: (id: string) => void }) {
  const del = useDelete({ thing: "trial", what: `${stamp(j.created)} · ${j.what}`, detail: "Its result, its drawings and its DXF files. No plan stands on it.", onDelete: () => api.freeDelete(j.id), onDone: () => onDeleted(j.id) });
  return (
    <span className="hd-row pg-acts">
      {j.state === "done" && <Button aria-pressed={shown} onClick={() => onOpen(j.id)}>{shown ? "Shown" : "Show"}</Button>}
      {j.state === "running" || j.state === "waiting" ? <Button icon={<Square />} onClick={() => onStop(j)}>Stop</Button> : <RowMenu of={`the trial of ${stamp(j.created)}`} items={[
        { label: "Again: put its parts in the list", icon: <RotateCcw />, onSelect: () => onAgain(j) }, { label: "Delete", icon: <Trash2 />, danger: true, onSelect: del.start }]} />}
      {del.dialog}
    </span>
  );
}
