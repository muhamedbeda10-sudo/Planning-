"use client";

import { useEffect, useRef } from "react";
import { Trash2 } from "lucide-react";
import { Button, Empty, Failed, Fold, Loading, Notice, Popover, Status, type Column } from "hadi-ui";
import { api, type RunRow, type RunStatus } from "@/lib/api";
import { progressText } from "@/lib/buildRun";
import { durationText, planHref, stamp } from "@/lib/format";
import { exportAs, LinkButton, Release, RowMenu, useFind, useTable, Table } from "../bits";
import { useDelete } from "../DeletePlan";
import { StopBuild } from "../StopBuild";

const STATE: Record<string, { tone: "info" | "success" | "warning" | "danger" | "neutral"; word: string }> = {
  running: { tone: "info", word: "Running" }, done: { tone: "success", word: "Done" },
  release_failed: { tone: "danger", word: "Release check failed" }, failed: { tone: "danger", word: "Failed" }, cancelled: { tone: "neutral", word: "Stopped" },
};
const NONE: RunRow[] = [];

/** A row's one main answer (the plan, or Stop while it runs); its delete waits behind "…". */
function Actions({ r, live, onRetry }: { r: RunRow; live: boolean; onRetry: () => void }) {
  const del = useDelete({ thing: "build", what: `Build ${r.run_id}`, detail: r.excel ? "The build's row and its plan file." : "The build's row (no plan file was made).",
    check: () => api.deleteRunCheck(r.run_id), onDelete: () => api.deleteRun(r.run_id), onDone: onRetry });
  return (
    <span className="hd-row pg-acts">
      {r.excel && <LinkButton href={planHref(r.excel)}>Open</LinkButton>}
      {r.status === "running" ? live && <StopBuild runId={r.run_id} nesting={r.nesting === "yes"} onStopped={onRetry} />
        : <RowMenu of={`build ${r.run_id}`} items={[{ label: "Delete", icon: <Trash2 />, danger: true, onSelect: del.start }]} />}
      {del.dialog}
    </span>
  );
}

/** Every plan the app built, and the log of the last build, folded. `seeLog` counts the asks for the log: a preview that
 *  failed and the frame's "Open the build" lead to it. */
export function Builds({ status, error, onRetry, seeLog, unfolded }: { status: RunStatus | null; error: string | null; onRetry: () => void; seeLog: number; /** stands open: there is nothing else on the page yet */ unfolded?: boolean }) {
  const table = useTable(), log = useRef<HTMLDivElement>(null);
  const read = !!status;      // asked for from another page, before the builds are read: the page goes there once they are
  useEffect(() => { if (seeLog && read) log.current?.scrollIntoView({ block: "center" }); }, [seeLog, read]);
  const columns: Column<RunRow>[] = [
    { id: "created_at", header: "Time", pinned: true, width: 125, value: (r) => r.created_at, cell: (r) => stamp(r.created_at) },
    { id: "run_id", header: "Build", width: 190, value: (r) => r.run_id },
    { id: "demand_file", header: "Demand file", width: 200, value: (r) => r.demand_file },
    { id: "start_date", header: "First day", width: 110, value: (r) => r.start_date },
    { id: "nesting", header: "Nesting", width: 95, value: (r) => (r.nesting === "yes" ? "Yes" : "No") },
    { id: "seconds", header: "Took", kind: "number", width: 95, value: (r) => (r.seconds ? Number(r.seconds) : null), cell: (r) => (r.seconds ? durationText(Number(r.seconds) * 1000) : "—") },
    { id: "status", header: "Status", width: 240, value: (r) => r.status, cell: (r) => (
      <span className="pg-one">
        <Status tone={STATE[r.status]?.tone ?? "unknown"}>{STATE[r.status]?.word ?? r.status}</Status>
        {r.error && r.status !== "cancelled" && <Popover label={`Why build ${r.run_id} is not done`} trigger={<button type="button" className="pg-why">{r.error}</button>}><p className="pg-why-all" dir="ltr">{r.error}</p></Popover>}
      </span>
    ) },
    { id: "release", header: "Release check", width: 150, value: (r) => r.release, cell: (r) => (r.release ? <Release check={{ verdict: r.release }} /> : <span className="hd-muted">—</span>) },
    { id: "excel", header: "Plan", width: 130, sortable: false, filterable: false, value: (r) => r.excel, cell: (r) => <Actions r={r} live={r.run_id === status?.run_id} onRetry={onRetry} /> },
  ];
  const find = useFind(status?.runs ?? NONE, columns, "Search the builds");
  if (error && !status) return <Failed title="The builds could not be read" onRetry={onRetry}>{error}</Failed>;
  if (!status) return <Loading rows={1} label="Reading the builds" />;
  return (
    <Fold key={`${seeLog} ${!!unfolded}`} title="Earlier builds" count={status.runs.length} open={seeLog > 0 || !!unfolded}>
      <div className="hd-stack">
        {error && <Notice tone="warning" action={<Button onClick={onRetry}>Try again</Button>}>The builds could not be read again, so this may be out of date: {error}</Notice>}
        <Table name="builds" {...table} label="Builds" noun={{ one: "build", other: "builds" }} rows={find.rows} all={status.runs} keep={["status", "release"]} columns={columns} rowKey={(r) => r.run_id} pageSize={15} phone="cards" toolbar={find.box}
          onExport={exportAs("runs", columns)} empty={<Empty title="No builds yet">Pick a week and press Build.</Empty>} />
        <div ref={log} id="build-log" className="pg-at">
          <Fold title={status.running ? `Build log of ${status.run_id}, ${["running since " + stamp(status.started), progressText(status)].filter(Boolean).join(" · ")}` : "Log of the last build"} open={seeLog > 0}>
            {status.log ? <pre className="pg-log" dir="ltr" tabIndex={0} aria-live="polite">{status.log}</pre> : <p className="hd-muted">No log yet.</p>}
          </Fold>
        </div>
      </div>
    </Fold>
  );
}
