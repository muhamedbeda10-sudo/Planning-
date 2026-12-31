"use client";

import { useEffect, useRef, useState } from "react";
import { Save, Wand2 } from "lucide-react";
import { Button, Empty, Failed, Loading, Notice, Status, type Column } from "hadi-ui";
import { BigFigure, Part, signOf } from "@/components/pages/PartSign";
import { actualKey as key, mergeActuals, recordedCut, type Meanwhile } from "@/lib/actualsMerge";
import { api, ApiError, ASSY, type ActualRow, type Actuals as Read } from "@/lib/api";
import { ASSY_NAME } from "@/lib/plan";
import { changed as told, useApi } from "@/lib/useApi";
import { useToast } from "@/components/Toast";
import { ASSEMBLY, LINE, useTable, Table } from "../bits";
import { CutsFile } from "./CutsFile";

// Actual cuts of an accepted plan (Beda 03-12, audit: the backlog comes from what was really cut). After the week, the units
// really cut per model + SO + MO + assembly are entered here; planned - cut stays open and is the next plan's backlog. The
// next plan cannot be built until they are entered, so nothing is carried twice or lost.

/** The units a row still holds for this plan: planned less what later plans took (ADR 0032). */
const kept = (r: ActualRow) => r.planned_units - (r.carried_units ?? 0);
const recorded = (d: Read) => Object.fromEntries(d.rows.map((r) => [key(r), recordedCut(r)]));

type Props = { path: string; /** Figures are typed and not saved. */ onTyped: (typed: boolean) => void; onSaved: () => void };
export function Actuals({ path, onTyped, onSaved }: Props) {
  const a = useApi(`act:${path}`, () => api.planActuals(path));
  if (a.error) return <Failed title="The actual cuts could not be read" onRetry={a.reload}>{a.error}</Failed>;
  if (!a.data) return <Loading rows={8} label="Reading the actual cuts" />;
  if (!a.data.accepted) return <Empty title="Not accepted yet">Accept the plan (release OK) first; nesting can come after. After the week, enter here what was really cut.</Empty>;
  return <Form path={path} read={a.data} onTyped={onTyped} onSaved={onSaved} />;
}

function Form({ path, read, onTyped, onSaved }: Props & { read: Read }) {
  const toast = useToast();
  // the records and what is typed over them change together: a save goes with the mark (`seen`) of the records it was typed on
  const [data, setData] = useState(read);
  const [val, setVal] = useState<Record<string, string>>(() => recorded(read));
  // the server refused the last save: the records are not those this screen read any more. True until a save goes through,
  // also when no row is left to look at: what was typed is not recorded
  const [refused, setRefused] = useState<false | "unread" | "read">(false);      // read = the new records are on the screen
  const [changed, setChanged] = useState<Record<string, Meanwhile>>({});
  const marked = data.rows.filter((r) => changed[key(r)]);
  const [onlyMarked, setOnlyMarked] = useState(false);
  const table = useTable();
  const allRows = () => table.onState((s) => ({ ...s, filters: {} }));      // a filter would hide marked rows
  const look = () => { setOnlyMarked((o) => !o); allRows(); };
  const notice = useRef<HTMLDivElement>(null);
  useEffect(() => { if (refused) notice.current?.scrollIntoView({ block: "center" }); }, [refused, changed]);   // above the table, out of sight on a phone
  const [busy, setBusy] = useState(false);
  const typed = refused !== false || data.rows.some((r) => r.editable && (val[key(r)] ?? "") !== recordedCut(r));
  useEffect(() => { onTyped(typed); return () => onTyped(false); }, [typed, onTyped]);
  const parse = (r: ActualRow) => {
    const t = (val[key(r)] ?? "").trim();
    if (t === "") return null;
    const n = Number(t);
    return Number.isInteger(n) && n >= 0 && n <= kept(r) ? n : NaN;
  };
  const edit = data.rows.filter((r) => r.editable);
  const missing = edit.filter((r) => parse(r) === null).length;
  const bad = edit.filter((r) => Number.isNaN(parse(r))).length;
  const open = Object.fromEntries(ASSY.map((a) => [a, edit.filter((r) => r.assy === a).reduce((s, r) => s + (kept(r) - (parse(r) || 0)), 0)]));
  const put = (r: ActualRow, v: string) => setVal((x) => ({ ...x, [key(r)]: v }));

  const fillShop = () => setVal((v) => ({ ...v, ...Object.fromEntries(edit.filter((r) => (v[key(r)] ?? "") === "").map((r) => [key(r), String(r.in_workshop)])) }));
  /** The new records under what was typed here: where both changed a row, it is marked. Not read: the next save is refused again and asks again. */
  const beside = () => api.planActuals(path).then((now) => {
    const m = mergeActuals(data.rows, val, now.rows, changed);
    setData(now); setVal(m.val); setChanged(m.changed); setRefused("read"); allRows();
  }, () => undefined);
  /** A file was applied: its records are shown, and nothing typed here is lost to them. */
  const fromFile = async () => {
    if (typed) { setRefused("unread"); await beside(); }
    else await api.planActuals(path).then((now) => { setData(now); setVal(recorded(now)); }, () => setRefused("unread"));
    onSaved(); told("backlog");
  };
  const save = async () => {
    setBusy(true);
    try {
      const r = await api.saveActuals(path, edit.map((x) => ({ model: x.model, so: x.so, mo: x.mo, assy: x.assy, cut: parse(x) as number })), data.seen);
      toast(`Actual cuts saved (${r.updated} rows). Open units: ${ASSY.map((a) => `${a} ${r.open_units[a] ?? 0}`).join(" · ")}`, "settles");
      setData(r.now); setVal(recorded(r.now)); setChanged({}); setRefused(false); setOnlyMarked(false);
      onSaved(); told("backlog");
    } catch (e) {
      toast((e as Error).message, true);
      if (e instanceof ApiError && e.status === 409) {
        setRefused("unread");
        await beside();
      }
    }
    setBusy(false);
  };

  // Sorting and filtering go by what is recorded, so a row does not move from under the hand that types in it.
  const columns: Column<ActualRow>[] = [
    ...LINE, ASSEMBLY,
    { id: "planned", header: "Planned", kind: "number", width: 95, value: (r) => r.planned_units, about: { counts: "Units of this plan (all demand of the row)" } },
    { id: "shop", header: "In workshop file", kind: "number", width: 110, value: (r) => r.in_workshop, about: { counts: "Units on the days of the workshop file (up to the week end)" } },
    { id: "overflow", header: "Overflow", kind: "number", width: 100, value: (r) => r.overflow, paleZero: true, cell: (r) => (r.overflow ? <Status tone="warning">{r.overflow}</Status> : 0),
      about: { counts: "Units scheduled after the week end: not in the workshop file" } },
    { id: "cut", header: "Actually cut", kind: "number", width: 120, value: (r) => (r.entered || !r.editable ? r.cut_units : null),
      cell: (r) => (r.editable ? (
        <input type="text" inputMode="numeric" dir="ltr" className="hd-input hd-input-num pg-cut" aria-label={`Actually cut ${r.model} ${r.mo} ${r.assy}`} aria-invalid={Number.isNaN(parse(r)) || undefined}
          placeholder={String(r.in_workshop)} disabled={busy} value={val[key(r)] ?? ""} onChange={(e) => put(r, e.target.value)} />
      ) : r.cut_units) },
    { id: "open", header: "Open", kind: "number", width: 80, sortable: false, filterable: false, value: (r) => { const v = parse(r); return v === null || Number.isNaN(v) ? null : kept(r) - v; } },
    { id: "status", header: "Status", width: 230, value: (r) => (!r.editable ? (r.status === "carried" ? "Taken by a later plan" : "Closed by workbook") : r.entered ? "Entered" : "To enter"),
      cell: (r) => <State r={r} other={changed[key(r)]} now={val[key(r)] ?? ""} busy={busy} onUse={(v) => put(r, v)} /> },
  ];
  const rows = onlyMarked && marked.length ? marked : data.rows;
  const waits = [missing && `${missing} row${missing > 1 ? "s" : ""} without a value`, bad && `${bad} value${bad > 1 ? "s" : ""} not a whole number from 0 to what the row holds`].filter(Boolean).join(" · ");

  return (
    <Part sign="laser" title="Actual cuts" note="Units really cut of each model, SO, MO and assembly.">
      <div className="hd-stack">
        {refused ? (
          <div ref={notice}>
            <Notice tone="danger">
              <b>Not saved yet.</b> These actual cuts changed while this page was open: saved from another screen or from a file, or taken by a later plan. What you typed is still here.
              {" "}{refused === "unread" ? "The new figures could not be read: save again to see them." : !marked.length ? "Nothing in it clashes with yours: save again." : marked.length === 1 ? "1 row is marked: look at it, then save again." : `${marked.length} rows are marked: look at them, then save again.`}
              {marked.length > 0 && <p className="pg-next"><Button aria-pressed={onlyMarked} onClick={look}>{onlyMarked ? "Show all rows" : "Show only the marked rows"}</Button></p>}
            </Notice>
          </div>
        ) : data.entered
          ? <Notice tone="success">The actual cuts are entered. What is still open is the next plan&apos;s backlog; you can correct a value until a later plan takes the row.</Notice>
          : <Notice tone="warning">Enter what was <b>really cut</b> on every row. The next plan cannot be built before this, because its backlog is planned − cut.</Notice>}
        {edit.some((r) => r.status === "open") && <CutsFile planId={data.plan_id} typed={typed} disabled={busy} onApplied={fromFile} />}
        <ul className="pg-bigs" aria-label="Open units after the actual cuts">
          {ASSY.map((a) => <BigFigure key={a} sign={signOf(a)} value={open[a]} label={`${ASSY_NAME[a]} (${a}) open`} note={`of ${data.totals[a]?.planned ?? 0} planned`} />)}
        </ul>
        <Table name="plan-actuals" {...table} label="Actual cuts" noun={{ one: "row", other: "rows" }} rows={rows} all={data.rows} columns={columns} keep={["cut", "status"]} rowKey={key} rowTone={(r) => (changed[key(r)] ? "warning" : undefined)} phone="cards" />
        <div className="hd-savebar" role="region" aria-label="Save the actual cuts">
          <span className="hd-grow" role="status">{waits ? <Status tone="warning">{waits}</Status> : typed ? "Not saved yet" : !edit.length ? "No row can be corrected here any more" : "Everything is saved"}</span>
          <Button icon={<Wand2 />} onClick={fillShop} disabled={!missing || busy} title="Put the workshop-file units into the empty rows (check them before saving)">Fill empty with workshop units</Button>
          <Button variant="main" icon={<Save />} busy={busy} onClick={save} disabled={missing > 0 || bad > 0 || !edit.length}>Save actual cuts</Button>
        </div>
      </div>
    </Part>
  );
}

/** Where a row stands, and what changed on it on another screen since this one read it. */
function State({ r, other, now, busy, onUse }: { r: ActualRow; other?: Meanwhile; now: string; busy: boolean; onUse: (v: string) => void }) {
  return (
    <div className={other || r.carried_units ? "pg-words" : "pg-one"}>
      {!r.editable ? <Status tone="neutral">{r.status === "carried" ? `Taken by ${r.carried_to_plan}` : "Closed by workbook"}</Status>
        : r.entered ? <Status tone="success">Entered</Status> : <Status tone="warning">To enter</Status>}
      {r.editable && !!r.carried_units && <span className="hd-muted">{r.carried_units} taken by {r.carried_to_plan}</span>}
      {other && (
        <div>
          {other.was !== other.now && <p><b>Recorded meanwhile: {other.was || "empty"} → {other.now || "empty"}</b></p>}
          {other.taken && <p>A later plan took units of it{r.editable ? "" : ": it cannot be corrected here any more"}</p>}
          {other.typed !== null && <p>You typed: {other.typed || "empty"}</p>}
          {other.typed !== null && r.editable && now !== other.now && <Button disabled={busy} onClick={() => onUse(other.now)}>Use {other.now || "empty"}</Button>}
        </div>
      )}
    </div>
  );
}
