"use client";

import { useEffect, useRef, useState } from "react";
import { ClipboardList, Inbox, Loader2, Save, Wand2 } from "lucide-react";
import { actualKey as key, mergeActuals, recordedCut, type Meanwhile } from "@/lib/actualsMerge";
import { api, ApiError, ASSY, type ActualRow, type Actuals } from "@/lib/api";
import { useApi } from "@/lib/useApi";
import { ASSY_NAME } from "@/lib/plan";
import { ErrorState, TableFrame, TableSkeleton } from "@/components/DataTable";
import { Alert, EmptyState, Kpi, KpiStrip, Ltr, SectionCard } from "@/components/primitives";
import { useToast } from "@/components/Toast";
import { Badge } from "@/components/Badge";

// Actual cuts of an accepted plan (Beda 03-12, audit: the backlog comes from what was really cut). After the week,
// the units really cut per Bom + SO + MO + assembly are entered here; planned - cut stays open and is the next
// plan's backlog. The next plan cannot be built until they are entered, so nothing is carried twice or lost.

/** The units a row still holds for this plan: planned less what later plans took (ADR 0032). */
const kept = (r: ActualRow) => r.planned_units - (r.carried_units ?? 0);

export function PlanActuals({ path }: { path: string }) {
  const a = useApi(`act:${path}`, () => api.planActuals(path));
  if (a.error) return <ErrorState title="Could not read the actual cuts" detail={a.error} onRetry={a.reload} />;
  if (!a.data) return <TableSkeleton rows={6} cols={8} />;
  if (!a.data.accepted) {
    return <div className="card"><EmptyState icon={Inbox} title="Not accepted yet" hint="Accept the plan (release OK) first; nesting can come after. After the week, enter here what was really cut." /></div>;
  }
  return <ActualsForm path={path} read={a.data} />;
}

const recorded = (d: Actuals) => Object.fromEntries(d.rows.map((r) => [key(r), recordedCut(r)]));

function ActualsForm({ path, read }: { path: string; read: Actuals }) {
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
  const notice = useRef<HTMLDivElement>(null);
  useEffect(() => { if (refused) notice.current?.scrollIntoView({ block: "center" }); }, [refused, changed]);   // above the table, out of sight on a phone
  const [busy, setBusy] = useState(false);
  const parse = (r: ActualRow) => {
    const t = (val[key(r)] ?? "").trim();
    if (t === "") return null;
    const n = Number(t);
    return Number.isInteger(n) && n >= 0 && n <= kept(r) ? n : NaN;
  };
  const edit = data.rows.filter((r) => r.editable);
  const missing = edit.filter((r) => parse(r) === null).length;
  const bad = edit.filter((r) => Number.isNaN(parse(r))).length;
  const open = Object.fromEntries(ASSY.map((a) => [a, edit.filter((r) => r.assy === a).reduce((s, r) => s + (kept(r) - (parse(r) ?? 0)), 0)]));

  const fillShop = () => setVal((v) => ({ ...v, ...Object.fromEntries(edit.filter((r) => (v[key(r)] ?? "") === "").map((r) => [key(r), String(r.in_workshop)])) }));
  const save = async () => {
    setBusy(true);
    try {
      const r = await api.saveActuals(path, edit.map((x) => ({ model: x.model, so: x.so, mo: x.mo, assy: x.assy, cut: parse(x) as number })), data.seen);
      toast(`Actual cuts saved (${r.updated} rows). Open units: ${ASSY.map((a) => `${a} ${r.open_units[a] ?? 0}`).join(" · ")}`);
      setData(r.now); setVal(recorded(r.now)); setChanged({}); setRefused(false); setOnlyMarked(false);
    } catch (e) {
      toast((e as Error).message, true);
      if (e instanceof ApiError && e.status === 409) {
        setRefused("unread");
        await api.planActuals(path).then((now) => {
          const m = mergeActuals(data.rows, val, now.rows, changed);
          setData(now); setVal(m.val); setChanged(m.changed); setRefused("read");
        }, () => undefined);      // not read: the next save is refused again and asks again
      }
    }
    setBusy(false);
  };

  return (
    <div className="space-y-3 sm:space-y-4">
      {refused ? null : data.entered
        ? <Alert tone="ok">The actual cuts are entered. What is still open is the next plan&apos;s backlog; you can correct a value until a later plan takes the row.</Alert>
        : <Alert tone="warn">Enter what was <b>really cut</b> on every row. The next plan cannot be built before this, because its backlog is planned − cut.</Alert>}

      {refused && (
        <div ref={notice}><Alert tone="bad">
          <b>Not saved yet.</b> These actual cuts changed while this page was open: saved from another screen, or taken by a later plan. What you typed is still here.
          {" "}{refused === "unread" ? "The new figures could not be read: save again to see them." : !marked.length ? "Nothing in it clashes with yours: save again." : marked.length === 1 ? "1 row is marked: look at it, then save again." : `${marked.length} rows are marked: look at them, then save again.`}
          {" "}{marked.length > 0 && <button type="button" className="btn btn-ghost btn-sm" aria-pressed={onlyMarked} onClick={() => setOnlyMarked((o) => !o)}>{onlyMarked ? "Show all rows" : "Show only the marked rows"}</button>}
        </Alert></div>
      )}

      <KpiStrip tight label="Open units after the actual cuts">
        {ASSY.map((a) => <Kpi key={a} label={<><Ltr>{a}</Ltr> {ASSY_NAME[a]} open</>} value={open[a]} sub={`of ${data.totals[a]?.planned ?? 0} planned`} />)}
      </KpiStrip>

      <SectionCard icon={ClipboardList} title="Actual cuts" description="Units really cut per Bom + SO + MO + assembly"
        end={<>
          <button type="button" className="btn btn-ghost btn-sm" onClick={fillShop} disabled={!missing} title="Put the workshop-file units into the empty rows (check them before saving)">
            <Wand2 size={14} aria-hidden />Fill empty with workshop units
          </button>
          <button type="button" className="btn btn-primary btn-sm" onClick={save} disabled={busy || missing > 0 || bad > 0 || !edit.length}>
            {busy ? <Loader2 size={14} className="animate-spin" aria-hidden /> : <Save size={14} aria-hidden />}Save actual cuts
          </button>
        </>}>
        {(missing > 0 || bad > 0) && <p className="text-sm text-warn-fg font-semibold mb-2">{missing ? `${missing} rows without a value` : ""}{missing && bad ? " · " : ""}{bad ? `${bad} values not a whole number from 0 to what the row holds` : ""}</p>}
        <TableFrame dense maxHeight="560px">
          <table className="dt-cards" aria-label="Actual cuts">
            <thead>
              <tr>
                <th className="start">Bom</th><th>SO</th><th>MO</th><th>Assy</th>
                <th title="Units of this plan (all demand of the row)">Planned</th>
                <th title="Units on the days of the workshop file (up to the week end)">In workshop file</th>
                <th title="Units scheduled after the week end: not in the workshop file">Overflow</th>
                <th>Actually cut</th><th>Open</th><th className="start">Status</th>
              </tr>
            </thead>
            <tbody>
              {(onlyMarked && marked.length ? marked : data.rows).map((r) => {
                const v = parse(r);
                const other = changed[key(r)];
                return (
                  <tr key={key(r)} className={other ? "bg-warn-bg! [&>td]:bg-warn-bg!" : undefined}>
                    <td className="start code font-semibold">{r.model}</td>
                    <td className="code" data-label="SO">{r.so}</td>
                    <td className="code" data-label="MO">{r.mo}</td>
                    <td className="font-bold" data-label="Assy">{r.assy}</td>
                    <td className="tabnum" data-label="Planned">{r.planned_units}</td>
                    <td className="tabnum" data-label="In workshop file">{r.in_workshop}</td>
                    <td className={`tabnum ${r.overflow ? "text-warn-fg font-bold" : "text-muted"}`} data-label="Overflow">{r.overflow}</td>
                    <td data-label="Actually cut">
                      {r.editable ? (
                        <input type="text" inputMode="numeric" className={`ctl ctl-sm w-20 tabnum text-end ${Number.isNaN(v) ? "border-bad-fg! bg-bad-bg!" : ""}`}
                          aria-label={`Actually cut ${r.model} ${r.mo} ${r.assy}`} aria-invalid={Number.isNaN(v) || undefined} placeholder={String(r.in_workshop)}
                          disabled={busy} value={val[key(r)] ?? ""} onChange={(e) => setVal((x) => ({ ...x, [key(r)]: e.target.value }))} />
                      ) : <span className="tabnum">{r.cut_units}</span>}
                    </td>
                    <td className="tabnum font-bold" data-label="Open">{v === null || Number.isNaN(v) ? "—" : kept(r) - v}</td>
                    <td className="start text-xs" data-label="Status">
                      {!r.editable ? <Badge>{r.status === "carried" ? `taken by ${r.carried_to_plan}` : "closed by workbook"}</Badge>
                        : r.entered ? <Badge tone="success">entered</Badge> : <Badge tone="warning">to enter</Badge>}
                      {r.editable && !!r.carried_units && <span className="block text-muted mt-1">{r.carried_units} taken by {r.carried_to_plan}</span>}
                      {other && (
                        <span className="block mt-1 font-semibold">
                          {other.was === other.now ? null : <>Other screen: {other.was || "empty"} → <span className="tabnum">{other.now || "empty"}</span></>}
                          {other.taken && <span className="block">A later plan took units of it{r.editable ? "" : ": it cannot be corrected here any more"}</span>}
                          {other.typed !== null && <span className="block">You typed: {other.typed || "empty"}</span>}
                          {other.typed !== null && r.editable && val[key(r)] !== other.now && (
                            <button type="button" className="btn btn-secondary btn-sm mt-1" disabled={busy} onClick={() => setVal((x) => ({ ...x, [key(r)]: other.now }))}>Use {other.now || "empty"}</button>
                          )}
                        </span>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </TableFrame>
      </SectionCard>
    </div>
  );
}
