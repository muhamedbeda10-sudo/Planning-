"use client";

import { useRef, useState } from "react";
import { Check, Download } from "lucide-react";
import { Button, Dialog, Fold, Notice, type Column } from "hadi-ui";
import { useToast } from "@/components/Toast";
import { projects, urls, type CountsReport } from "@/lib/api";
import { num, numbered } from "@/lib/format";
import { many } from "@/lib/projects";
import { LinkButton, Table } from "../bits";
import { UploadButton } from "../new/Demand";

type Change = CountsReport["projects"][number];
type Refused = CountsReport["errors"][number] & { at: number };
const CHANGES: Column<Change>[] = [
  { id: "model", header: "Project", pinned: true, width: 150, value: (r) => r.model, cell: (r) => <b className="pg-nowrap">{r.model}</b> },
  { id: "parts", header: "Parts it answers", kind: "number", width: 140, value: (r) => r.parts, total: "sum" },
  { id: "open_before", header: "To answer, now", kind: "number", width: 140, value: (r) => r.open_before },
  { id: "open_after", header: "To answer, after it", kind: "number", width: 160, value: (r) => r.open_after, paleZero: true },
];
const REFUSED: Column<Refused>[] = [
  { id: "row", header: "Row in the file", kind: "number", width: 120, value: (r) => r.row },
  { id: "model", header: "Project", width: 140, value: (r) => r.model },
  { id: "error", header: "Why", width: 400, value: (r) => r.error, cell: (r) => <span className="pg-wrap">{r.error}</span> },
];

/** The counts of the projects that wait, by an Excel file: download their parts, fill, upload. The upload is a trial that writes
 *  nothing; only Apply writes. An empty cell says nothing, so the file may be filled and sent piece by piece. */
export function Counts({ waiting, disabled, onApplied }: { waiting: number; disabled: boolean; onApplied: () => void }) {
  const toast = useToast();
  const [read, setRead] = useState<{ file: File; report: CountsReport } | null>(null);
  const [busy, setBusy] = useState(false);
  const once = useRef(false);      // two presses in one moment, before the button is drawn busy
  const trial = async (file: File) => { try { setRead({ file, report: await projects.countsByFile(file, true) }); } catch (e) { toast((e as Error).message, true); } };
  const apply = async () => {
    if (!read || once.current) return;
    once.current = true; setBusy(true);
    try {
      const done = await projects.countsByFile(read.file, false);
      setRead(null); toast(`${many(done.projects.reduce((n, p) => n + p.parts, 0), "part")} answered from ${read.file.name}`, "settles"); onApplied();
    } catch (e) { toast((e as Error).message, true); }
    once.current = false; setBusy(false);
  };
  const r = read?.report, close = () => { if (!busy) setRead(null); };
  return (
    <>
      <Fold title="Counts by an Excel file">
        <div className="pg-words">
          <p className="hd-muted">Download the parts of the {many(waiting, "project")} that {waiting === 1 ? "waits" : "wait"}, each with its picture, fill the yellow cells (<b>pieces</b> a unit and <b>assembly</b>; 0 pieces = not a part), and upload the file. An empty cell stays a question, so you can fill it bit by bit. Each project is still confirmed on its own page.</p>
          <div className="hd-row">
            <LinkButton download icon={<Download />} href={urls.projectCounts()}>Download the parts</LinkButton>
            <UploadButton label="Upload the filled file" accept=".xlsx" say={false} disabled={disabled} onFile={trial} />
          </div>
        </div>
      </Fold>
      <Dialog wide open={!!read} onClose={close} title={!r ? "" : r.ok ? "What the file will answer" : "The file is not taken"} actions={<>
        <Button onClick={close} disabled={busy}>{r?.ok && r.projects.length ? "Cancel" : "Close"}</Button>
        {r?.ok && r.projects.length > 0 && <Button variant="main" icon={<Check />} busy={busy} onClick={apply}>Apply</Button>}
      </>}>
        {r && (
          <div className="hd-stack">
            <p className="hd-muted">{read.file.name}. Nothing is saved yet.</p>
            {!r.ok ? (
              <>
                <Notice tone="danger">{r.errors.length === 1 ? "One row stops it, so none of the file is taken." : `${num(r.errors.length)} rows stop it, so none of the file is taken.`}</Notice>
                <Table label="What stops the file" noun={{ one: "row", other: "rows" }} rows={numbered(r.errors)} columns={REFUSED} rowKey={(x) => String(x.at)} phone="cards" pageSize={25} />
              </>
            ) : r.projects.length ? (
              <Table label="Projects the file answers" noun={{ one: "project", other: "projects" }} rows={r.projects} columns={CHANGES} keep={["parts", "open_before", "open_after"]} rowKey={(x) => x.model} phone="cards" pageSize={25} />
            ) : <Notice tone="info">Nothing new in this file: every filled cell is what the projects say already.</Notice>}
          </div>
        )}
      </Dialog>
    </>
  );
}
