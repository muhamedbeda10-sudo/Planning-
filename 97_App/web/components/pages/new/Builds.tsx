"use client";

import { useEffect, useRef } from "react";
import { Button, DataTable, Empty, Failed, Fold, Loading, Notice, Section, Status, type Column } from "hadi-ui";
import { api, type RunRow, type RunStatus } from "@/lib/api";
import { progressText } from "@/lib/buildRun";
import { modeText, num, planHref, stamp } from "@/lib/format";
import { exportAs, LinkButton, Release, useFind, useTable } from "../bits";
import { DeletePlan } from "../DeletePlan";
import { StopBuild } from "../StopBuild";

const STATE: Record<string, { tone: "info" | "success" | "warning" | "danger" | "neutral"; word: string }> = {
  running: { tone: "info", word: "Running" }, done: { tone: "success", word: "Done" },
  release_failed: { tone: "danger", word: "Release check failed" }, failed: { tone: "danger", word: "Failed" }, cancelled: { tone: "neutral", word: "Stopped" },
};
const NONE: RunRow[] = [];

/** Every plan the app built, and the log of the last build. `seeLog` counts the asks for the log: a preview that failed leads to it. */
export function Builds({ status, error, onRetry, seeLog }: { status: RunStatus | null; error: string | null; onRetry: () => void; seeLog: number }) {
  const table = useTable(), log = useRef<HTMLDivElement>(null);
  const read = !!status;      // asked for from another page, before the builds are read: the page goes there once they are
  useEffect(() => { if (seeLog && read) log.current?.scrollIntoView({ block: "center" }); }, [seeLog, read]);
  const columns: Column<RunRow>[] = [
    { id: "created_at", header: "Time", pinned: true, width: 125, value: (r) => r.created_at, cell: (r) => stamp(r.created_at) },
    { id: "run_id", header: "Build", width: 160, value: (r) => r.run_id },
    { id: "demand_file", header: "Demand file", width: 200, value: (r) => r.demand_file },
    { id: "mode", header: "Method", width: 150, value: (r) => modeText(r) },
    { id: "start_date", header: "First day", width: 110, value: (r) => r.start_date },
    { id: "nesting", header: "Nesting", width: 95, value: (r) => (r.nesting === "yes" ? "Yes" : "No") },
    { id: "seconds", header: "Seconds", kind: "number", width: 95, value: (r) => (r.seconds ? Number(r.seconds) : null) },
    { id: "status", header: "Status", width: 220, value: (r) => r.status, cell: (r) => <span className="hd-row"><Status tone={STATE[r.status]?.tone ?? "unknown"}>{STATE[r.status]?.word ?? r.status}</Status>{r.error && r.status !== "cancelled" && <small className="pg-two" title={r.error}>{r.error}</small>}</span> },
    { id: "release", header: "Release check", width: 150, value: (r) => r.release, cell: (r) => (r.release ? <Release check={{ verdict: r.release }} /> : <span className="hd-muted">—</span>) },
    { id: "excel", header: "Plan", width: 140, sortable: false, filterable: false, value: (r) => r.excel, cell: (r) => (
      <span className="hd-row">
        {r.excel && <LinkButton href={planHref(r.excel)}>Open</LinkButton>}
        {r.status === "running" ? r.run_id === status?.run_id && <StopBuild runId={r.run_id} nesting={r.nesting === "yes"} onStopped={onRetry} /> : <DeletePlan thing="build" what={`Build ${r.run_id}`} detail={r.excel ? "The build's row and its plan file." : "The build's row (no plan file was made)."}
          check={() => api.deleteRunCheck(r.run_id)} onDelete={() => api.deleteRun(r.run_id)} onDone={onRetry} />}
      </span>
    ) },
  ];
  // the file keeps its columns' order; on the page the way to the plan stands first, in sight on every screen
  const [time, ...rest] = columns, shown = [time, rest[rest.length - 1], ...rest.slice(0, -1)];
  const find = useFind(status?.runs ?? NONE, columns, "Search the builds");
  if (error && !status) return <Section title="Builds"><Failed title="The builds could not be read" onRetry={onRetry}>{error}</Failed></Section>;
  if (!status) return <Section title="Builds"><Loading rows={5} label="Reading the builds" /></Section>;
  return (
    <Section title="Builds" note={`${num(status.runs.length)} plans built by the app, the newest first`}>
      <div className="hd-stack">
        {error && <Notice tone="warning" action={<Button onClick={onRetry}>Try again</Button>}>The builds could not be read again, so this may be out of date: {error}</Notice>}
        <DataTable name="builds" {...table} label="Builds" noun={{ one: "build", other: "builds" }} rows={find.rows} columns={shown} rowKey={(r) => r.run_id} pageSize={15} phone="cards" toolbar={find.box}
          onExport={exportAs("runs", columns)} empty={<Empty title="No builds yet">Pick a demand file and press Build.</Empty>} />
        <div ref={log} id="build-log" className="pg-at">
          <Fold key={seeLog} title={status.running ? `Build log of ${status.run_id}, ${["running since " + stamp(status.started), progressText(status)].filter(Boolean).join(" · ")}` : "Log of the last build"} open={seeLog > 0}>
            {status.log ? <pre className="pg-log" dir="ltr" tabIndex={0} aria-live="polite">{status.log}</pre> : <p className="hd-muted">No log yet.</p>}
          </Fold>
        </div>
      </div>
    </Section>
  );
}
