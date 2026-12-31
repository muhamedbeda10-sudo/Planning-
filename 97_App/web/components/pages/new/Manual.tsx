"use client";

import { useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { ArrowDown, ArrowUp, Hammer, RotateCcw, Undo2 } from "lucide-react";
import { Badge, Button, Dialog, Failed, Field, Fold, Loading, Notice, NumberInput, Section, Select } from "hadi-ui";
import { api, ApiError, type AutoPlanMethod, type ManualCheck, type ManualSession, type ManualStartBody } from "@/lib/api";
import { num } from "@/lib/format";
import { ASSYS, lineKey, localCheck, moveUnits, place, reorder, rowUnits, sameLayout, unplace, unplaced, zero, type Layout, type LayoutRow, type ManualDay, type ManualLine, type Units } from "@/lib/manual";
import { PLAN_METHODS } from "@/lib/planInputs";
import { useApi, usePoll } from "@/lib/useApi";
import { useToast } from "@/components/Toast";
import { Code, Delta } from "../bits";

// D190 manual plan (Beda 04-12, grill of 14 answers on spec #54): Beda places the units of each order line on the days
// himself. The editor opens on the automatic plan (one model at a time, ADR 0073; or the saved draft, or empty), checks the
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
const TITLE = "Placed by hand";
const Frame = ({ children }: { children: ReactNode }) =>
  <Section title={TITLE} note="You place the units on the days. Hard rules stop the build; late units and backlog that is not first are warnings.">{children}</Section>;

export function Manual({ base, blocked, stopped, onLayout, onBuild, building, built }: {
  base: ManualStartBody | null; blocked: string | null; /** Something the page says in red stops a build of any layout. */ stopped: boolean; /** The days as they stand on the board, told at each change. */ onLayout: (layout: Layout) => void; onBuild: (layout: Layout) => void; building: boolean;
  /** Its preview stands: the plan is then the one main answer of the page. */ built: boolean;
}) {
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

  if (!base) return <Frame><p className="hd-muted">{blocked ?? "Pick the week first."}</p></Frame>;
  if (!id) return (
    <Frame>
      <div className="hd-stack">
        {startErr && <Notice tone="danger">{startErr}</Notice>}
        <div className="hd-row">
          <Button variant="main" busy={starting} disabled={!!blocked} onClick={start}>Open the editor</Button>
          <span className="hd-muted">{blocked ?? "It plans the week one model at a time first, then opens on that plan."}</span>
        </div>
      </div>
    </Frame>
  );
  if (st?.error) return <Frame><Failed title="The editor could not be prepared" onRetry={start}><span className="pg-log" dir="ltr">{st.error}</span></Failed></Frame>;
  if (!session.data) return <Frame>{session.error ? <Failed title="The days could not be read" onRetry={session.reload}>{session.error}</Failed> : <Loading rows={6} label="Planning the week for the editor" />}</Frame>;
  return <Frame><Editor key={id} s={session.data} onLayout={onLayout} onBuild={onBuild} building={building} stopped={stopped} built={built} /></Frame>;
}

function Editor({ s, onLayout, onBuild, building, stopped, built }: { s: ManualSession; onLayout: (l: Layout) => void; onBuild: (l: Layout) => void; building: boolean; stopped: boolean; built: boolean }) {
  const toast = useToast();
  const [layout, setLayout] = useState<Layout>(s.draft?.layout ?? s.methods[s.best].layout);
  useEffect(() => { onLayout(layout); }, [layout, onLayout]);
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
  const canBuild = !building && !stopped && !!fresh && fresh.ok && !localErrs;
  const warned = (rule: string) => num(warnings.filter((w) => w.rule === rule).reduce((n, w) => n + (w.units ?? 0), 0));

  return (
    <div className="hd-stack">
      {taken && (
        <Notice tone="danger" action={<span className="hd-row"><Button onClick={() => settle(true)}>Open the other one</Button><Button onClick={() => settle(false)}>Keep mine</Button></span>}>
          <b>Your changes here are no longer saved.</b> This plan was changed on another screen while it was open here.
        </Notice>
      )}
      <div className="pg-form">
        <div className="pg-model"><Field label="Start from">
          <Select value={from} onChange={(e) => startFrom(e.target.value)} options={[...PLAN_METHODS.map((m) => ({ value: m.id as string, label: m.title })), ...(kept ? [{ value: "draft", label: "Saved draft" }] : []), { value: "empty", label: "Empty: place every unit yourself" }]} />
        </Field></div>
        <Button icon={<Undo2 />} disabled={!history.length} onClick={() => { setEdited(true); setLayout(history[history.length - 1]); setHistory((h) => h.slice(0, -1)); }}>Undo</Button>
        <Button icon={<RotateCcw />} onClick={() => startFrom(from)} title="Back to the layout you started from (Undo still works)">Reset</Button>
        <span className="hd-muted pg-wide">Drag a card to another day, or press it to move part of it. TN and TC move together. Saved as you go.</span>
      </div>

      <div className="pg-board" role="group" aria-label="Days of the plan" tabIndex={0}>
        {days.map((d) => (
          <Day key={d.date} day={d} rows={layout[d.date] ?? []} load={local.load[d.date] ?? zero()} late={late} tnTc={local.tnTc} line={line}
            sets={fresh?.summary.complete_sets_per_day[d.date] ?? null}
            onDragStart={(index) => { drag.current = { date: d.date, index }; }} onDrop={(index) => dropOn(d.date, index)}
            onPick={(index) => setPick({ kind: "row", date: d.date, index })} />
        ))}
      </div>

      {left.length > 0 && (
        <Notice tone="danger">
          <b>{num(local.missing)} units are not on a day.</b> Press one to place it.
          <span className="hd-row pg-next">{left.map((l) => <Button key={lineKey(l)} onClick={() => setPick({ kind: "unplaced", key: lineKey(l) })}>{l.model} · {l.mo} · <UnitsText u={l.left} /></Button>)}</span>
        </Notice>
      )}

      <Issues local={local} line={line} fresh={fresh} checking={!fresh && !checkErr} checkErr={checkErr} />
      {fresh && <Compare r={fresh} />}

      <div className="hd-row">
        <Button variant={built ? undefined : "main"} icon={<Hammer />} busy={building} disabled={!canBuild} onClick={() => (warnings.length ? setConfirm(true) : onBuild(layout))}>Build the preview from this plan</Button>
        {errors ? <b data-tone="danger">Fix what stops the build first ({errors})</b> : <span className="hd-muted">{fresh ? "The same build as every method: Excel, release check, then Generate nesting." : "Checking…"}</span>}
      </div>

      {pick && <Move key={JSON.stringify(pick)} pick={pick} layout={layout} days={days} left={left} onClose={() => setPick(null)} onApply={(l) => { set(l); setPick(null); }} />}
      <Dialog open={confirm} onClose={() => setConfirm(false)} title="Build with warnings?" actions={<>
        <Button onClick={() => setConfirm(false)}>Back to the editor</Button>
        <Button variant="main" onClick={() => { setConfirm(false); onBuild(layout); toast("Building the preview of the manual plan"); }}>Build anyway</Button>
      </>}>
        <div className="pg-words">
          <p>The plan keeps every hard rule. These are warnings only: <b>{warned("late")}</b> units after their cutting due day, <b>{warned("backlog_not_first")}</b> backlog units cut after newer units.</p>
          <ul className="pg-list pg-long" tabIndex={0} aria-label="Warnings">{warnings.map((w, i) => <li key={i}>{w.text}</li>)}</ul>
        </div>
      </Dialog>
    </div>
  );
}

const UnitsText = ({ u }: { u: Units }) => <Code>{ASSYS.filter((a) => u[a]).map((a) => `${a} ${u[a]}`).join(" · ")}</Code>;

function Day({ day, rows, load, late, tnTc, line, sets, onDragStart, onDrop, onPick }: {
  day: ManualDay; rows: LayoutRow[]; load: Units; late: Set<string>; tnTc: Set<string>; line: Map<string, ManualLine>; sets: number | null;
  onDragStart: (index: number) => void; onDrop: (index?: number) => void; onPick: (index: number) => void;
}) {
  const [over, setOver] = useState(false);
  return (
    <section data-over={over || undefined} aria-label={`${day.label}${day.in_week ? "" : " (after the week)"}`}
      onDragOver={(e) => { e.preventDefault(); setOver(true); }} onDragLeave={() => setOver(false)} onDrop={(e) => { e.preventDefault(); setOver(false); onDrop(); }}>
      <header>
        <div className="hd-row"><b className="hd-grow">{day.label}</b>{!day.in_week && <Badge>After the week</Badge>}{sets !== null && <small title="Complete sets on this day (the engine's check)">{sets} sets</small>}</div>
        <div className="pg-load">{ASSYS.map((a) => <span key={a} data-tone={load[a] > day.limit[a] ? "danger" : undefined} title={`${a}: ${load[a]} of ${day.limit[a]}`}>{a} {load[a]}/{day.limit[a]}</span>)}</div>
      </header>
      <ol>
        {rows.map((r, i) => {
          const k = lineKey(r), split = tnTc.has(k);
          return (
            <li key={k} draggable onDragStart={(e) => { e.dataTransfer.effectAllowed = "move"; onDragStart(i); }}
              onDragOver={(e) => e.preventDefault()} onDrop={(e) => { e.preventDefault(); e.stopPropagation(); setOver(false); onDrop(i); }}>
              <button type="button" data-bad={split || undefined} onClick={() => onPick(i)} title="Press to move part of it, or drag it to another day">
                <b>{r.model}</b>
                <small>{r.mo} · {r.so}</small>
                <UnitsText u={r} />
                {(line.get(k)?.backlog || split || late.has(`${day.date}|${k}`)) && (
                  <span className="hd-row">{line.get(k)?.backlog && <Badge tone="info">Backlog</Badge>}{late.has(`${day.date}|${k}`) && <Badge tone="warning">Late</Badge>}{split && <Badge tone="danger">TN and TC apart</Badge>}</span>
                )}
              </button>
            </li>
          );
        })}
      </ol>
    </section>
  );
}

/** Part of a line to another day, its place in the day, or off the day. */
function Move({ pick, layout, days, left, onClose, onApply }: {
  pick: Pick; layout: Layout; days: ManualDay[]; left: (ManualLine & { left: Units })[]; onClose: () => void; onApply: (l: Layout) => void;
}) {
  const src = pick.kind === "row" ? layout[pick.date]?.[pick.index] : undefined;
  const lp = pick.kind === "unplaced" ? left.find((l) => lineKey(l) === pick.key) : undefined;
  const max: Units = src ? { CF: src.CF, TC: src.TC, TN: src.TN, CB: src.CB } : lp ? lp.left : zero();
  const [units, setUnits] = useState<Units>(max);
  const other = days.filter((d) => pick.kind !== "row" || d.date !== pick.date);
  const [to, setTo] = useState(other[0]?.date ?? days[0].date);
  const who = src ?? lp;
  if (!who) return null;
  const change = (a: (typeof ASSYS)[number], v: number | null) => {
    const x = Math.max(0, Math.min(max[a], Math.floor(v ?? 0)));
    setUnits((u) => (max.TN && max.TC && (a === "TN" || a === "TC") ? { ...u, TN: Math.min(x, max.TN), TC: Math.min(x, max.TC) } : { ...u, [a]: x }));
  };
  const rows = pick.kind === "row" ? layout[pick.date] ?? [] : [];
  return (
    <Dialog open onClose={onClose} title={`${who.model} · ${who.mo}`} actions={<>
      {pick.kind === "row" && <span className="hd-grow"><Button onClick={() => onApply(unplace(layout, pick.date, pick.index))}>Take off the day</Button></span>}
      <Button onClick={onClose}>Cancel</Button>
      <Button variant="main" disabled={!rowUnits(units)} onClick={() => onApply(pick.kind === "row" ? moveUnits(layout, pick.date, pick.index, to, units) : place(layout, who, to, units))}>{pick.kind === "row" ? "Move" : "Place"}</Button>
    </>}>
      <div className="hd-stack">
        <p className="hd-muted">{pick.kind === "row" ? `On ${days.find((d) => d.date === pick.date)?.label ?? pick.date} now` : "Not on a day yet"}</p>
        <Field label="To the day"><Select value={to} onChange={(e) => setTo(e.target.value)} options={other.map((d) => ({ value: d.date, label: `${d.label}${d.in_week ? "" : " (after the week)"}` }))} /></Field>
        <div className="pg-four">{ASSYS.map((a) => <Field key={a} label={a} hint={`of ${max[a]}`}><NumberInput inputMode="numeric" value={units[a]} disabled={!max[a]} onChange={(v) => change(a, v)} /></Field>)}</div>
        {pick.kind === "row" && rows.length > 1 && (
          <div className="hd-row"><span className="hd-muted">Its place in the day</span>
            <Button icon={<ArrowUp />} disabled={pick.index === 0} onClick={() => onApply(reorder(layout, pick.date, pick.index, pick.index - 1))}>Up</Button>
            <Button icon={<ArrowDown />} disabled={pick.index === rows.length - 1} onClick={() => onApply(reorder(layout, pick.date, pick.index, pick.index + 1))}>Down</Button>
          </div>
        )}
      </div>
    </Dialog>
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
    <>
      {checkErr && <Notice tone="danger">The engine&apos;s check failed: {checkErr}</Notice>}
      {errs.length > 0 && <Notice tone="danger"><b>This stops the build:</b><ul className="pg-list">{errs.slice(0, 12).map((t, i) => <li key={i}>{t}</li>)}</ul>{errs.length > 12 && `and ${errs.length - 12} more`}</Notice>}
      {warns.length > 0 && <Fold title="Warnings, the plan can still be built" count={warns.length}><ul className="pg-list">{warns.slice(0, 40).map((w, i) => <li key={i}>{w.text}</li>)}</ul>{warns.length > 40 && <p className="hd-muted">and {warns.length - 40} more</p>}</Fold>}
      {!errs.length && !warns.length && !checking && !checkErr && !local.missing && <Notice tone="success">Every rule holds.</Notice>}
    </>
  );
}

/** The days placed by hand next to the automatic plan they are set against (ADR 0073: one model at a time). */
function Compare({ r }: { r: ManualCheck }) {
  const auto = PLAN_METHODS.find((m) => m.id === r.compare.best)?.title ?? r.compare.best;
  return (
    <table className="pg-cmp" /* hadi-ok: measures down and plans across, six rows at most: no records to sort */>
      <caption>Your plan next to {auto}. Green is better for your plan. Sheets are the estimate before nesting.</caption>
      <thead><tr><td /><th scope="col">Yours</th><th scope="col">Difference</th><th scope="col">{auto}</th></tr></thead>
      <tbody>
        {MEASURES.map(({ key, label, digits = 0 }) => {
          const row = r.compare.rows.find((x) => x.measure === key);
          return row && (
            <tr key={key}><th scope="row">{label}</th><td><b>{num(row.manual, digits)}</b></td>
              <td>{row.delta === 0 ? "0" : <Delta value={row.delta} better={row.better === "higher" ? "more" : "less"} digits={digits} />}</td>
              <td className="hd-muted">{num(row.best, digits)}</td></tr>
          );
        })}
      </tbody>
    </table>
  );
}
