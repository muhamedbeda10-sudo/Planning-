"use client";

import { useRef, useState } from "react";
import { Check, Download, FileSpreadsheet } from "lucide-react";
import { Button, Dialog, Figure, Figures, Fold, Notice, type Column } from "hadi-ui";
import { useToast } from "@/components/Toast";
import { api, urls, type CutsReport } from "@/lib/api";
import { num, numbered } from "@/lib/format";
import { ASSEMBLY, LINE, LinkButton, Table } from "../bits";

type Change = CutsReport["rows"][number] & { at: number };
type Refused = CutsReport["errors"][number] & { at: number };
// the window is narrower than a page: what changes first, the order numbers after it
const [MODEL, ...ORDER] = LINE;
const CHANGES: Column<Change>[] = [
  MODEL, ASSEMBLY,
  { id: "cut_before", header: "Cut, now", kind: "number", width: 100, value: (r) => r.cut_before, about: { counts: "What is recorded now. A dash: not entered yet" } },
  { id: "cut", header: "Cut, by the file", kind: "number", width: 130, value: (r) => r.cut, total: "sum" },
  { id: "open_after", header: "Still open", kind: "number", width: 110, value: (r) => r.open_after, paleZero: true, total: "sum" },
  { id: "planned_units", header: "Planned", kind: "number", width: 95, value: (r) => r.planned_units },
  ...ORDER,
];
const REFUSED: Column<Refused>[] = [
  { id: "row", header: "Row in the file", kind: "number", width: 120, value: (r) => r.row },
  { id: "error", header: "Why", width: 380, value: (r) => r.error, cell: (r) => <span className="pg-wrap">{r.error}</span> },
  ...LINE, ASSEMBLY,
];

/** The actual cuts by a file (C4, E5): download the plan's open rows, fill them, upload. The upload is a trial that writes
 *  nothing and says what the file would change, or which rows stop it and why; only Apply writes. The mark of the records stands
 *  in the file itself, so an older file, or the same one a second time, is refused by the planner. */
export function CutsFile({ planId, typed, disabled, onApplied }: { planId: string; typed: boolean; disabled: boolean; onApplied: () => Promise<void> }) {
  const toast = useToast(), input = useRef<HTMLInputElement>(null);
  const [read, setRead] = useState<{ file: File; report: CutsReport } | null>(null);
  const [busy, setBusy] = useState<"trial" | "apply" | null>(null);
  const once = useRef(false);      // two presses in one moment, before the button is drawn busy
  const trial = async (file: File) => {
    setBusy("trial");
    try { setRead({ file, report: await api.cutsByFile(planId, file, true) }); } catch (e) { toast((e as Error).message, true); }
    setBusy(null);
  };
  const apply = async () => {
    if (!read || once.current) return;
    once.current = true; setBusy("apply");
    try {
      const done = await api.cutsByFile(planId, read.file, false);
      setRead(null);
      toast(`Actual cuts recorded from ${read.file.name}: ${num(done.updated)} rows, ${num(done.units?.open_after)} units still open`, "settles");
      await onApplied();
    } catch (e) { toast((e as Error).message, true); }
    once.current = false; setBusy(null);
  };
  const r = read?.report, close = () => { if (busy !== "apply") setRead(null); };
  const changes = r ? numbered(r.rows.filter((x) => x.cut_before !== x.cut)) : [], same = r ? r.rows.length - changes.length : 0;
  return (
    <>
      <Fold title="By an Excel file, in place of typing">
        <div className="pg-words">
          <p className="hd-muted">Download the open rows of this plan, fill the column <b>cut</b> on every row (0 when none was cut), and upload the file. You see what it changes before anything is recorded. A row that is cut in full is not in the file; it is corrected in the table.</p>
          <div className="hd-row">
            <LinkButton download icon={<Download />} href={urls.cutsTemplate(planId)} title="The open rows of this plan, to fill in">Download the rows</LinkButton>
            <Button icon={<FileSpreadsheet />} busy={busy === "trial"} disabled={disabled || busy !== null} onClick={() => input.current?.click()}>Upload the filled file</Button>
            <input ref={input} type="file" accept=".xlsx" hidden aria-label="The filled file of actual cuts" onChange={(e) => { const f = e.target.files?.[0]; if (f) void trial(f); e.target.value = ""; }} />
          </div>
        </div>
      </Fold>
      <Dialog wide open={!!read} onClose={close} title={!r ? "" : r.ok ? "What the file will record" : "The file is not taken"} actions={<>
        <Button onClick={close} disabled={busy === "apply"}>{r?.ok ? "Cancel" : "Close"}</Button>
        {r?.ok && <Button variant="main" icon={<Check />} busy={busy === "apply"} onClick={apply}>Apply</Button>}
      </>}>
        {r && (
          <div className="hd-stack">
            <p className="hd-muted">{read.file.name}. Nothing is recorded yet.</p>
            {r.ok && r.units ? (
              <>
                {typed && <Notice tone="warning">There are figures typed on the page and not saved. The file does not hold them: after Apply they are still there, and saved only when you save them.</Notice>}
                <Figures label="Units, now and by the file">
                  <Figure value={num(changes.length)} label="Rows it changes" note={same ? `${num(same)} stay as they are` : undefined} />
                  <Figure value={num(r.units.cut)} label="Units cut, by the file" note={`${num(r.units.cut_before)} recorded now in these rows`} />
                  <Figure value={num(r.units.open_after)} label="Units still open" note={`${num(r.units.open_before)} open now`} />
                </Figures>
                {changes.length ? <Table label="Rows the file changes" noun={{ one: "row", other: "rows" }} rows={changes} columns={CHANGES} rowKey={(x) => String(x.at)} phone="cards" pageSize={25} zoom={false} />
                  : <Notice tone="info">Every figure in the file is the one recorded already.</Notice>}
              </>
            ) : (
              <>
                <Notice tone="danger">{r.stale ? r.errors[0]?.error : r.errors.length === 1 ? "One thing stops it, so none of the file is recorded." : `${num(r.errors.length)} rows stop it, so none of the file is recorded.`} {!r.stale && "Repair the file and upload it again."}</Notice>
                {!r.stale && <Table label="What stops the file" noun={{ one: "row", other: "rows" }} rows={numbered(r.errors)} columns={REFUSED} rowKey={(x) => String(x.at)} phone="cards" pageSize={25} zoom={false} />}
              </>
            )}
          </div>
        )}
      </Dialog>
    </>
  );
}
