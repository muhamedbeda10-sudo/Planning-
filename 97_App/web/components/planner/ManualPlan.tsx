"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { ArrowDown, ArrowRightLeft, ArrowUp, Hammer, Loader2, PackageX, RotateCcw, Undo2 } from "lucide-react";
import { api, ApiError, type AutoPlanMethod, type ManualCheck, type ManualSession, type ManualStartBody } from "@/lib/api";
import { useApi, usePoll } from "@/lib/useApi";
import { ASSYS, lineKey, localCheck, moveUnits, place, reorder, rowUnits, sameLayout, unplace, unplaced, zero, type Layout, type LayoutRow, type ManualDay, type ManualLine, type Units } from "@/lib/manual";
import { Alert, Ltr } from "@/components/primitives";
import { Modal, ModalActions } from "@/components/Modal";
import { useToast } from "@/components/Toast";
import { PLAN_METHODS } from "@/components/planner/Methods";
import { num, signed } from "@/lib/format";
import { Badge } from "@/components/Badge";

// D190 manual plan (Beda 04-12, grill of 14 answers on spec #54): Beda places the units of each order line on the days
// himself. The editor opens on the automatic plan (Batch by model, ADR 0073; or the saved draft, or empty), checks the
// day limits, TN + TC and the totals at once in the page, and asks the engine (core/manual_plan.check) for its rules and
// the numbers next to that plan. Units past the week go on the days after the week end (not built). Laptop: drag a card;
// phone: Move.

const MEASURES: { key: ManualCheck["compare"]["rows"][number]["measure"]; label: string; digits?: number }[] = [
  { key: "complete_sets_week", label: "Complete sets in the week" },
  { key: "late_units", label: "Late units" },
  { key: "issued", label: "Sheets to issue (estimate)" },
  { key: "waste", label: "Scrap sheets (estimate)", digits: 2 },
  { key: "overflow_units", label: "Units after the week" },
];
const SESSIONS = "planning:manual-sessions";      // inputs -> session id (this browser): the page finds its session again

function storedSession(key: string): string | null {
  try { return (JSON.parse(localStorage.getItem(SESSIONS) ?? "{}") as Record<string, string>)[key] ?? null; } catch { return null; }
}
function storeSession(key: string, sid: string) {
  try {
    const m = JSON.parse(localStorage.getItem(SESSIONS) ?? "{}") as Record<string, string>;
    localStorage.setItem(SESSIONS, JSON.stringify({ ...Object.fromEntries(Object.entries(m).slice(-20)), [key]: sid }));
  } catch { /* storage blocked: a new session next time */ }
}

type Pick = { kind: "row"; date: string; index: number } | { kind: "unplaced"; key: string };

export function ManualPlan({ base, blocked, onBuild, building }: {
  base: ManualStartBody | null; blocked: string | null; onBuild: (layout: Layout) => void; building: boolean;
}) {
  const toast = useToast();
  const key = base ? JSON.stringify(base) : null;
  const [sid, setSid] = useState<{ key: string; id: string } | null>(null);
  const [starting, setStarting] = useState(false);
  const [startErr, setStartErr] = useState<string | null>(null);
  const id = sid && sid.key === key ? sid.id : null;

  // a session for these inputs: the one this browser made before, else one made for the same inputs on another device,
  // else none yet (Start)
  useEffect(() => {
    if (!key) return;
    const s = storedSession(key);
    // eslint-disable-next-line react-hooks/set-state-in-effect -- read once per inputs from storage (no SSR access)
    setSid(s ? { key, id: s } : null); setStartErr(null);
    if (s) return;
    let live = true;
    api.manualFind(JSON.parse(key) as ManualStartBody).then((r) => { if (live && r.session_id) { storeSession(key, r.session_id); setSid({ key, id: r.session_id }); } }, () => undefined);
    return () => { live = false; };
  }, [key]);

  const start = async () => {
    if (!base || !key) return;
    setStarting(true); setStartErr(null);
    try {
      const r = await api.manualStart(base);
      storeSession(key, r.session_id); setSid({ key, id: r.session_id });
    } catch (e) { setStartErr((e as Error).message); }
    setStarting(false);
  };

  const [status, setStatus] = useState<{ id: string; running: boolean; ready: boolean; error?: string } | null>(null);
  const st = status && status.id === id ? status : null;
  usePoll(() => {
    if (id) api.manualStatus(id).then((s) => setStatus({ ...s, id }), (e: Error) => setStatus({ id, running: false, ready: false, error: e.message }));
  }, 3000, !!id && !st?.ready && !st?.error);
  const session = useApi(id && st?.ready ? `manual:${id}` : null, () => api.manualSession(id!));

  if (!base) return <p className="text-sm text-muted">{blocked ?? "Select a demand file first."}</p>;
  if (!id) return (
    <div className="space-y-2">
      <div className="flex flex-wrap items-center gap-2">
        <button type="button" className="btn btn-primary" onClick={start} disabled={starting || !!blocked}>
          {starting ? <Loader2 size={15} className="animate-spin" aria-hidden /> : <ArrowRightLeft size={15} aria-hidden />}Open the manual editor
        </button>
        <span className="text-xs text-muted">{blocked ?? "Plans the week by Batch by model first, then opens on that plan."}</span>
      </div>
      {startErr && <Alert tone="bad">{startErr}</Alert>}
    </div>
  );
  if (st?.error) return (
    <div className="space-y-2">
      <Alert tone="bad">The manual editor could not be prepared: <pre className="log max-h-40 mt-1">{st.error}</pre></Alert>
      <button type="button" className="btn btn-secondary btn-sm" onClick={start} disabled={starting}><RotateCcw size={14} aria-hidden />Try again</button>
    </div>
  );
  if (!session.data) return session.error ? <Alert tone="bad">{session.error}</Alert> : (
    <p className="text-sm text-muted inline-flex items-center gap-2"><Loader2 size={14} className="animate-spin" aria-hidden />Planning the week for the editor…</p>
  );
  return <Editor key={id} s={session.data} onBuild={onBuild} building={building} toast={toast} />;
}

function Editor({ s, onBuild, building, toast }: { s: ManualSession; onBuild: (l: Layout) => void; building: boolean; toast: (m: string, bad?: boolean) => void }) {
  const first = s.draft?.layout ?? s.methods[s.best].layout;
  const [layout, setLayout] = useState<Layout>(first);
  const [history, setHistory] = useState<Layout[]>([]);
  const [edited, setEdited] = useState(false);   // saved from the first change on (an undo back to the start is saved too)
  const [from, setFrom] = useState<string>(s.draft ? "draft" : s.best);
  const [pick, setPick] = useState<Pick | null>(null);
  const [confirm, setConfirm] = useState(false);
  const days = s.days; const lines = s.lines;
  const line = useMemo(() => new Map(lines.map((l) => [lineKey(l), l])), [lines]);
  const local = useMemo(() => localCheck(layout, days, lines), [layout, days, lines]);
  const left = useMemo(() => unplaced(lines, local), [lines, local]);
  const set = (l: Layout) => { setHistory((h) => [...h.slice(-49), layout]); setLayout(l); setEdited(true); };

  // the engine's check (debounced) and the draft kept on the server
  const [check, setCheck] = useState<{ layout: Layout; r: ManualCheck } | null>(null);
  const [checkErr, setCheckErr] = useState<string | null>(null);
  // the saves go one after the other, each with the stamp of the one before: the server refuses it when another screen
  // saved in between, and then nothing more is saved from here until Beda chooses
  // lost = the layout of a save that got no answer: it may be on the server, then its stamp is ours and no other screen's
  const draft = useRef<{ stamp: string | null; last: Promise<void>; lost: Layout | null }>({ stamp: s.draft?.saved ?? null, last: Promise.resolve(), lost: null });
  const [kept, setKept] = useState<Layout | null>(s.draft?.layout ?? null);      // "Saved draft" of Start from and Reset
  const [taken, setTaken] = useState(false);
  const seq = useRef(0);
  useEffect(() => {
    const n = ++seq.current;
    const t = window.setTimeout(() => {
      api.manualCheck(s.session_id, layout).then((r) => { if (n === seq.current) { setCheck({ layout, r }); setCheckErr(null); } },
        (e: Error) => { if (n === seq.current) setCheckErr(e.message); });
      const d = draft.current;
      if (edited && !taken) d.last = d.last.then(async () => {
        try {
          if (d.lost) {
            const now = (await api.manualSession(s.session_id)).draft;
            if (now && sameLayout(now.layout, d.lost)) d.stamp = now.saved;
            d.lost = null;
          }
          d.stamp = (await api.manualSave(s.session_id, layout, d.stamp)).stamp;
        } catch (e) {
          if (e instanceof ApiError && e.status === 409) setTaken(true);
          else d.lost ??= layout;
        }
      });
    }, 700);
    return () => window.clearTimeout(t);
  }, [layout, s.session_id, edited, taken]);
  const settle = async (theirs: boolean) => {
    try {
      const now = (await api.manualSession(s.session_id)).draft;
      draft.current.stamp = now?.saved ?? null; setKept(now?.layout ?? null);
      if (theirs && now) { set(now.layout); setFrom("draft"); setEdited(false); }      // it is what the server has: saved again only after a change
      setTaken(false);
    } catch (e) { toast((e as Error).message, true); }
  };
  const fresh = check?.layout === layout ? check.r : null;

  const startFrom = (v: string) => {
    setFrom(v);
    set(v === "empty" ? {} : v === "draft" && kept ? kept : s.methods[v as AutoPlanMethod].layout);
  };
  const late = useMemo(() => {
    const m = new Set<string>();
    for (const i of check?.r.issues ?? []) if (i.rule === "late" && i.date && i.model) m.add(`${i.date}|${i.model}|${i.so}|${i.mo}`);
    return m;
  }, [check]);

  // drag and drop (laptop): a card onto another day = all its units; onto a card of the same day = its place there
  const drag = useRef<{ date: string; index: number } | null>(null);
  const dropOn = (date: string, index?: number) => {
    const d = drag.current; drag.current = null;
    if (!d) return;
    if (d.date === date) { if (index !== undefined) set(reorder(layout, date, d.index, index)); return; }
    const r = layout[d.date]?.[d.index];
    if (r) set(moveUnits(layout, d.date, d.index, date, r, index));
  };

  const localErrs = local.over.length + local.tnTc.size + (local.missing ? 1 : 0) + (local.extra ? 1 : 0);
  const errors = localErrs + (fresh && !fresh.ok ? fresh.errors : 0);
  const warnings = (fresh?.issues ?? []).filter((i) => i.level === "warning");
  const canBuild = !building && !!fresh && fresh.ok && !localErrs;

  return (
    <div className="space-y-3">
      {taken && (
        <Alert tone="bad">
          <b>Your changes here are no longer saved.</b> This plan was changed on another screen while it was open here.
          <span className="flex flex-wrap gap-2 mt-2">
            <button type="button" className="btn btn-secondary btn-sm" onClick={() => settle(true)}>Open the other one</button>
            <button type="button" className="btn btn-secondary btn-sm" onClick={() => settle(false)}>Keep mine</button>
          </span>
        </Alert>
      )}
      <div className="flex flex-wrap items-end gap-3">
        <label className="text-xs font-semibold text-muted flex flex-col gap-1">Start from
          <select className="ctl" value={from} onChange={(e) => startFrom(e.target.value)}>
            {PLAN_METHODS.map((m) => <option key={m.id} value={m.id}>{m.title}</option>)}
            {kept && <option value="draft">Saved draft</option>}
            <option value="empty">Empty (place every unit yourself)</option>
          </select>
        </label>
        <button type="button" className="btn btn-secondary btn-sm" disabled={!history.length} onClick={() => { setEdited(true); setLayout(history[history.length - 1]); setHistory((h) => h.slice(0, -1)); }}>
          <Undo2 size={14} aria-hidden />Undo
        </button>
        <button type="button" className="btn btn-secondary btn-sm" onClick={() => startFrom(from)} title="Back to the layout you started from (Undo still works)">
          <RotateCcw size={14} aria-hidden />Reset
        </button>
        <span className="text-xs text-muted min-w-0 flex-1">Drag a card to another day (laptop) or tap it to move part of it. TN and TC move together. Saved as you go.</span>
      </div>

      <div className="overflow-x-auto pb-2 -mx-1 px-1" style={{ scrollSnapType: "x proximity" }}>
        <div className="flex gap-2 items-start min-w-max">
          {days.map((d) => (
            <DayColumn key={d.date} day={d} rows={layout[d.date] ?? []} load={local.load[d.date] ?? zero()} late={late} tnTc={local.tnTc} line={line}
              sets={fresh?.summary.complete_sets_per_day[d.date] ?? null}
              onDragStart={(index) => { drag.current = { date: d.date, index }; }} onDrop={(index) => dropOn(d.date, index)}
              onPick={(index) => setPick({ kind: "row", date: d.date, index })} />
          ))}
        </div>
      </div>

      {left.length > 0 && (
        <div className="rounded-lg border border-dashed p-2 space-y-1.5">
          <div className="text-xs font-semibold text-bad-fg inline-flex items-center gap-1.5"><PackageX size={14} aria-hidden />Not placed ({local.missing} units): tap one to put it on a day</div>
          <div className="flex flex-wrap gap-1.5">
            {left.map((l) => (
              <button key={lineKey(l)} type="button" className="pill-btn" onClick={() => setPick({ kind: "unplaced", key: lineKey(l) })}>
                <Badge tone="danger"><Ltr>{l.model} · {l.mo}</Ltr>&nbsp;<UnitsText u={l.left} /></Badge>
              </button>
            ))}
          </div>
        </div>
      )}

      <Issues local={local} line={line} fresh={fresh} checking={!fresh && !checkErr} checkErr={checkErr} />
      {fresh && <Compare r={fresh} />}

      <div className="run-bar pt-3 border-t flex flex-wrap items-center gap-3">
        <button type="button" className="btn btn-primary btn-lg" disabled={!canBuild} onClick={() => (warnings.length ? setConfirm(true) : onBuild(layout))}>
          {building ? <Loader2 size={17} className="animate-spin" aria-hidden /> : <Hammer size={17} aria-hidden />}Build the preview from this plan
        </button>
        <span className="text-sm">{errors ? <span className="text-bad-fg font-semibold">Fix the red items first ({errors})</span>
          : !fresh ? <span className="text-muted">Checking…</span>
          : <span className="text-muted">Same build as every method: Excel, release check, then Generate nesting.</span>}</span>
      </div>

      {pick && <MoveDialog pick={pick} layout={layout} days={days} left={left} onClose={() => setPick(null)}
        onApply={(l) => { set(l); setPick(null); }} />}
      {confirm && (
        <Modal title="Build with warnings?" onClose={() => setConfirm(false)} width="max-w-lg">
          <p className="text-sm mb-2">The plan keeps every hard rule. These are warnings only:{" "}
            <b>{warnings.filter((w) => w.rule === "late").reduce((n, w) => n + (w.units ?? 0), 0)}</b> units after their cutting due day,{" "}
            <b>{warnings.filter((w) => w.rule === "backlog_not_first").reduce((n, w) => n + (w.units ?? 0), 0)}</b> backlog units cut after newer units.</p>
          <ul className="text-sm list-disc ps-5 space-y-0.5 max-h-64 overflow-y-auto">
            {warnings.map((w, i) => <li key={i}>{w.text}</li>)}
          </ul>
          <ModalActions>
            <button type="button" className="btn btn-secondary" onClick={() => setConfirm(false)}>Back to the editor</button>
            <button type="button" className="btn btn-primary" onClick={() => { setConfirm(false); onBuild(layout); toast("Building the preview of the manual plan"); }}>Build anyway</button>
          </ModalActions>
        </Modal>
      )}
    </div>
  );
}

function UnitsText({ u }: { u: Units }) {
  return <span className="tabnum ltr">{ASSYS.filter((a) => u[a]).map((a) => `${a} ${u[a]}`).join(" · ")}</span>;
}

function DayColumn({ day, rows, load, late, tnTc, line, sets, onDragStart, onDrop, onPick }: {
  day: ManualDay; rows: LayoutRow[]; load: Units; late: Set<string>; tnTc: Set<string>; line: Map<string, ManualLine>; sets: number | null;
  onDragStart: (index: number) => void; onDrop: (index?: number) => void; onPick: (index: number) => void;
}) {
  const [over, setOver] = useState(false);
  return (
    <section className={`w-64 shrink-0 rounded-lg border bg-surface-2 ${over ? "ring-2 ring-brand" : ""}`} style={{ scrollSnapAlign: "start" }}
      aria-label={`${day.label}${day.in_week ? "" : " (after the week)"}`}
      onDragOver={(e) => { e.preventDefault(); setOver(true); }} onDragLeave={() => setOver(false)}
      onDrop={(e) => { e.preventDefault(); setOver(false); onDrop(); }}>
      <header className="px-2 pt-2 pb-1.5 border-b space-y-1">
        <div className="flex items-center gap-1.5 text-sm font-semibold"><Ltr>{day.label}</Ltr>
          {!day.in_week && <Badge title="Not built in this week's file; stays open demand">after the week</Badge>}
          {sets !== null && <span className="ms-auto text-xs font-normal text-muted tabnum" title="Complete sets on this day (engine check)">{sets} sets</span>}
        </div>
        <div className="grid grid-cols-4 gap-1">
          {ASSYS.map((a) => {
            const bad = load[a] > day.limit[a];
            return (
              <div key={a} className={`text-[11px] tabnum ltr rounded px-1 text-center ${bad ? "bg-bad-bg text-bad-fg font-bold" : "text-muted"}`}
                title={`${a}: ${load[a]} of ${day.limit[a]}`}>{a} {load[a]}/{day.limit[a]}</div>
            );
          })}
        </div>
      </header>
      <ol className="p-1.5 space-y-1.5 min-h-16">
        {rows.map((r, i) => {
          const k = lineKey(r); const l = line.get(k);
          const isLate = late.has(`${day.date}|${r.model}|${r.so}|${r.mo}`);
          const split = tnTc.has(k);
          return (
            <li key={k} draggable onDragStart={(e) => { e.dataTransfer.effectAllowed = "move"; onDragStart(i); }}
              onDragOver={(e) => e.preventDefault()} onDrop={(e) => { e.preventDefault(); e.stopPropagation(); onDrop(i); }}>
              <button type="button" onClick={() => onPick(i)} className={`w-full text-start rounded-md border bg-surface px-2 py-1.5 hover:border-border-strong cursor-grab ${split ? "border-bad-fg" : ""}`}
                title="Tap to move part of it, or drag it to another day">
                <div className="flex items-center gap-1 text-sm font-semibold min-w-0"><Ltr className="truncate">{r.model}</Ltr>
                  {l?.backlog && <Badge tone="info">backlog</Badge>}
                  {isLate && <Badge tone="warning">late</Badge>}
                  {split && <Badge tone="danger">TN/TC split</Badge>}
                </div>
                <div className="text-xs text-muted truncate"><Ltr>{r.mo}</Ltr> · <Ltr>{r.so}</Ltr></div>
                <div className="text-xs mt-0.5"><UnitsText u={r} /></div>
              </button>
            </li>
          );
        })}
      </ol>
    </section>
  );
}

function MoveDialog({ pick, layout, days, left, onClose, onApply }: {
  pick: Pick; layout: Layout; days: ManualDay[]; left: (ManualLine & { left: Units })[]; onClose: () => void; onApply: (l: Layout) => void;
}) {
  const src = pick.kind === "row" ? layout[pick.date]?.[pick.index] : undefined;
  const lp = pick.kind === "unplaced" ? left.find((l) => lineKey(l) === pick.key) : undefined;
  const max: Units = src ? { CF: src.CF, TC: src.TC, TN: src.TN, CB: src.CB } : lp ? lp.left : zero();
  const [units, setUnits] = useState<Units>(max);
  const [to, setTo] = useState(() => days.find((d) => pick.kind !== "row" || d.date !== pick.date)?.date ?? days[0].date);
  const who = src ?? lp;
  if (!who) return null;
  const n = (a: (typeof ASSYS)[number], v: number) => {
    const x = Math.max(0, Math.min(max[a], Math.floor(v || 0)));
    setUnits((u) => (max.TN && max.TC && (a === "TN" || a === "TC") ? { ...u, TN: Math.min(x, max.TN), TC: Math.min(x, max.TC) } : { ...u, [a]: x }));
  };
  const rows = pick.kind === "row" ? layout[pick.date] ?? [] : [];
  const apply = () => onApply(pick.kind === "row" ? moveUnits(layout, pick.date, pick.index, to, units) : place(layout, who, to, units));
  return (
    <Modal title={<><Ltr>{who.model}</Ltr> · <Ltr>{who.mo}</Ltr></>} sub={pick.kind === "row" ? `On ${days.find((d) => d.date === pick.date)?.label ?? pick.date}` : "Not placed yet"}
      icon={ArrowRightLeft} onClose={onClose} width="max-w-md">
      <div className="space-y-3">
        <label className="text-xs font-semibold text-muted flex flex-col gap-1">To day
          <select className="ctl" value={to} onChange={(e) => setTo(e.target.value)}>
            {days.filter((d) => pick.kind !== "row" || d.date !== pick.date).map((d) => <option key={d.date} value={d.date}>{d.label}{d.in_week ? "" : " (after the week)"}</option>)}
          </select>
        </label>
        <div className="grid grid-cols-4 gap-2">
          {ASSYS.map((a) => (
            <label key={a} className="text-xs font-semibold text-muted flex flex-col gap-1">{a} <span className="font-normal">of {max[a]}</span>
              <input type="number" min={0} max={max[a]} step={1} inputMode="numeric" className="ctl ltr tabnum" value={units[a]} disabled={!max[a]}
                onChange={(e) => n(a, Number(e.target.value))} />
            </label>
          ))}
        </div>
        {pick.kind === "row" && rows.length > 1 && (
          <div className="flex items-center gap-2 text-xs text-muted">Order in the day
            <button type="button" className="btn btn-secondary btn-sm" disabled={pick.index === 0} onClick={() => onApply(reorder(layout, pick.date, pick.index, pick.index - 1))}><ArrowUp size={13} aria-hidden />Up</button>
            <button type="button" className="btn btn-secondary btn-sm" disabled={pick.index === rows.length - 1} onClick={() => onApply(reorder(layout, pick.date, pick.index, pick.index + 1))}><ArrowDown size={13} aria-hidden />Down</button>
          </div>
        )}
      </div>
      <ModalActions>
        {pick.kind === "row" && <button type="button" className="btn btn-ghost btn-danger me-auto" onClick={() => onApply(unplace(layout, pick.date, pick.index))}>Take off the day</button>}
        <button type="button" className="btn btn-secondary" onClick={onClose}>Cancel</button>
        <button type="button" className="btn btn-primary" disabled={!rowUnits(units)} onClick={apply}>{pick.kind === "row" ? "Move" : "Place"}</button>
      </ModalActions>
    </Modal>
  );
}

function Issues({ local, line, fresh, checking, checkErr }: {
  local: ReturnType<typeof localCheck>; line: Map<string, ManualLine>; fresh: ManualCheck | null; checking: boolean; checkErr: string | null;
}) {
  const name = (k: string) => { const l = line.get(k); return l ? `${l.model} ${l.mo}` : k.split("|").join(" "); };
  const errs = [
    ...local.over.map((o) => `${o.date}: ${o.units} ${o.assy}, the day limit is ${o.limit}`),
    ...[...local.tnTc].map((k) => `${name(k)}: TN and TC not on the same day`),
    ...(local.extra ? [`${local.extra} units placed more than once`] : []),
    ...(fresh?.issues ?? []).filter((i) => i.level === "error" && !["day_limit", "tn_tc", "missing", "extra"].includes(i.rule)).map((i) => i.text),
  ];
  const warns = (fresh?.issues ?? []).filter((i) => i.level === "warning");
  return (
    <div className="space-y-2">
      {checkErr && <Alert tone="bad">The engine check failed: {checkErr}</Alert>}
      {errs.length > 0 && <Alert tone="bad"><b>Blocks the build:</b><ul className="list-disc ps-5">{errs.slice(0, 12).map((t, i) => <li key={i}>{t}</li>)}</ul>{errs.length > 12 && <span>and {errs.length - 12} more</span>}</Alert>}
      {warns.length > 0 && (
        <details className="alert alert-warn">
          <summary className="cursor-pointer font-semibold">Warnings only (you can still build): {warns.length}</summary>
          <ul className="list-disc ps-5 text-sm">{warns.slice(0, 40).map((w, i) => <li key={i}>{w.text}</li>)}</ul>
        </details>
      )}
      {!errs.length && !warns.length && !checking && !checkErr && <Alert tone="ok">Every rule holds.</Alert>}
    </div>
  );
}

function Compare({ r }: { r: ManualCheck }) {
  const auto = PLAN_METHODS.find((m) => m.id === r.compare.best)?.title ?? r.compare.best;      // the automatic plan the layout is set against (ADR 0073: Batch by model)
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm tabnum">
        <caption className="text-start text-xs text-muted pb-1">Your plan next to the automatic plan, {auto} (sheets: estimate before nesting). Green = your plan is better, red = worse.</caption>
        <thead><tr className="text-xs text-muted">
          <th className="text-start font-semibold p-1">Measure</th><th className="text-end p-1">Manual</th><th className="text-end p-1">Difference</th>
          <th className="text-end p-1">{auto}</th>
        </tr></thead>
        <tbody>
          {MEASURES.map(({ key, label, digits }) => {
            const row = r.compare.rows.find((x) => x.measure === key);
            if (!row) return null;
            const good = row.delta === 0 ? "" : (row.better === "higher") === row.delta > 0 ? "text-ok-fg" : "text-bad-fg";
            const f = (v: number) => num(v, digits ?? 0);
            return (
              <tr key={key} className="border-t">
                <td className="p-1">{label}</td><td className="p-1 text-end font-semibold">{f(row.manual)}</td>
                <td className={`p-1 text-end font-semibold ${good}`}>{signed(row.delta, digits ?? 0)}</td>
                <td className="p-1 text-end text-muted">{f(row.best)}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
