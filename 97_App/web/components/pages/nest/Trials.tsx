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
  const figure = (id: Figure, header: string, digits = 0): Column<FreeJob> => ({ id, header, kind: "number", width: 86, value: (j) => j.totals?.[id] ?? null,
    cell: (j) => { const v = j.totals?.[id]; return v == null ? "—" : isBest(j, jobs, id) ? <span className="pg-best" title="The best of its group">{num(v, digits)}</span> : num(v, digits); } });
  const columns: Column<FreeJob>[] = [
    { id: "created", header: "Made", pinned: true, width: 152, value: (j) => j.created, cell: (j) => <b className="pg-nowrap">{stamp(j.created)}</b> },
    { id: "pick", header: "Compare", width: 98, sortable: false, filterable: false, value: (j) => (picked.includes(j.id) ? "Yes" : "No"),
      cell: (j) => <input type="checkbox" checked={picked.includes(j.id)} disabled={j.state !== "done"} aria-label={`Compare the trial of ${stamp(j.created)}`} title={j.state === "done" ? "Compare" : "Only a finished trial can be compared"}
        onChange={() => onPicked(picked.includes(j.id) ? picked.filter((x) => x !== j.id) : [...picked, j.id])} /> },
    { id: "state", header: "State", width: 128, value: (j) => j.state, cell: (j) => (
      <span className="hd-row">
        <Status tone={STATE[j.state].tone}>{STATE[j.state].word}</Status>
        {j.state === "running" && <span className="hd-muted">{progressText(j)}</span>}
        {j.error && <span className="pg-wrap" title={j.error}>{j.error.split(" | ").pop()}</span>}
        {!!j.missing && <Status tone="warning">{j.missing} line{j.missing > 1 ? "s" : ""} not nested</Status>}
        {j.totals && j.totals.placed < j.totals.pieces && <Status tone="warning">{num(j.totals.pieces - j.totals.placed)} pieces not placed</Status>}
      </span>
    ) },
    figure("sheets", "Sheets"), figure("layouts", "Programs"), figure("use_pct", "Plate used %", 1), figure("cut_m", "Cut (m)", 1), figure("pierces", "Pierces"),
    { id: "settings", header: "Settings", width: 156, value: said, cell: (j) => (said(j) ? <span className="pg-wrap">{said(j)}</span> : "—") },
    { id: "pieces", header: "Pieces", kind: "number", width: 82, hidden: true, value: (j) => j.pieces },
    { id: "from", header: "Parts from", width: 156, value: (j) => partsFrom(j), cell: (j) => <span className="pg-wrap" data-tone={Object.keys(j.draft ?? {}).length ? "warning" : undefined}>{partsFrom(j)}</span> },
    { id: "seconds", header: "Took", kind: "number", width: 82, hidden: true, value: (j) => j.seconds ?? null, cell: (j) => (j.seconds != null ? durationText(j.seconds * 1000) : "—") },
    { id: "open", header: "", width: 146, sortable: false, filterable: false, value: () => "", cell: (j) => <Actions j={j} shown={j.id === shown} {...{ onOpen, onStop, onAgain, onDeleted }} /> },
  ];
  return (
    <div className="hd-stack">
      {marked && <p className="hd-muted"><span className="pg-best">Green</span> is the best of the trials of the same parts.</p>}
      <Table label="Trials" noun={{ one: "trial", other: "trials" }} {...table} rows={jobs} columns={columns} keep={["created", "pick", "state", "settings", ...FIGURES, "open"]} rowKey={(j) => j.id} phone="cards" loading={loading} onExport={exportAs("trials", columns)}
        groupBy={{ key: (j) => groups[j.id] }}
        error={error && !jobs.length ? { title: "The trials could not be read", body: error, onRetry } : undefined}
        empty={<Empty title="No trial yet">Add parts above and nest them.</Empty>} />
    </div>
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
