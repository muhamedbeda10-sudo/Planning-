"use client";

import { useCallback, useEffect, useRef, useState, type ReactNode } from "react";
import { Check, FilePen, Focus, Maximize, Spline } from "lucide-react";
import { Button, Failed, Fold, Loading, Notice, Section, Select, Status, useConfirm } from "hadi-ui";
import { useToast } from "@/components/Toast";
import { ApiError, projects } from "@/lib/api";
import { stamp } from "@/lib/format";
import { askBeforeLeaving, mayLeave } from "@/lib/leave";
import {
  asideName, drawingRemarks, leftOut, machinesText, MACHINES, ASSEMBLIES, led, lessLines, many, noCount, offText, partName, oneOf, onMachine, partKey, partLine, questionOf, litOf, settled, waits,
  type Answer, type Draft, type Drafts, type Question, type View,
} from "@/lib/projects";
import { useApi } from "@/lib/useApi";
import { Drawing, Legend } from "./Drawing";
import { PartLines } from "./PartLines";
import { Differences, hasDifferences, LeftOut, Settled, Versions } from "./Lists";
import { Questions } from "./Questions";

// One version of a project: what stands beside the list, or as a page of its own. The drawing and what needs an answer, then
// what is settled in folds, and the Confirm that is always in sight.

export interface Shown { sub: ReactNode; body: ReactNode; actions?: ReactNode; /** something typed is not saved */ dirty: boolean }
interface Props {
  model: string; version: number | null;
  /** another version of this project is to be shown */
  onVersion: (version: number) => void;
  /** something was saved: the list is read again */
  onChanged: () => void;
  children: (shown: Shown) => ReactNode;
}

const typedIn = (d: Draft) => d.pieces != null || !!d.group || d.thickness != null;
const why = (e: unknown) => (e instanceof Error ? e.message : String(e));

export function Project({ model, version, onVersion, onChanged, children }: Props) {
  const read = useApi(`project:${model}:${version ?? ""}`, () => projects.one(model, version));
  // what the last save answered, or the fresh view after a refused one, stands in the place of what was read
  const [said, setSaid] = useState<{ read: View | null; view: View } | null>(null);
  const view = said && said.read === read.data ? said.view : read.data;
  if (!view) {
    return children({ sub: "\u00a0", dirty: false, body: read.error
      ? <Failed title="This project could not be opened" onRetry={read.reload}>{read.error}</Failed>
      : <Loading rows={8} label="Reading the project" /> });
  }
  return <Open view={view} onView={(v) => setSaid({ read: read.data, view: v })} stale={read.error} onRetry={read.reload} onVersion={onVersion} onChanged={onChanged}>{children}</Open>;
}

function Open({ view, onView, stale, onRetry, onVersion, onChanged, children }: Omit<Props, "model" | "version"> & {
  view: View; onView: (v: View) => void; stale: string | null; onRetry: () => void;
}) {
  const { model, version } = view;
  const toast = useToast();
  const [busy, setBusy] = useState(false);
  const lock = useRef(false);                      // a press repeated before the screen shows that it waits
  const [drafts, setDrafts] = useState<Drafts>({});
  const [sel, setSel] = useState<{ ids: string[]; q?: string }>({ ids: [] });
  const [closer, setCloser] = useState(false);
  const [lines, setLines] = useState<string | null>(null);      // the part whose lines are open
  const draw = useRef<HTMLDivElement>(null);

  const dirty = view.questions.some((q) => [q.id, ...q.items.map((i) => i.key)].some((k) => drafts[k] && typedIn(drafts[k])));
  const [confirm, asks] = useConfirm();
  const sure = useRef(() => Promise.resolve(true));
  useEffect(() => { sure.current = () => confirm({ title: "Leave without saving?", body: "What is typed here is not saved. It is gone when you leave.", confirm: "Leave without saving", cancel: "Stay", danger: true }); });
  useEffect(() => (dirty ? askBeforeLeaving(() => sure.current()) : undefined), [dirty]);

  /** One save at a time. A refusal is told in the server's words and the view is read again. */
  const save = useCallback(async (call: () => Promise<View | void>, show = true) => {
    if (lock.current) return;
    lock.current = true; setBusy(true);
    try {
      const v = await call();
      if (v) onView(v);
      onChanged();
    } catch (e) {
      if (show) toast(why(e), true);
      if (e instanceof ApiError && e.status) await projects.one(model, version).then(onView, () => undefined);
      throw e;
    } finally { lock.current = false; setBusy(false); }
  }, [model, version, onView, onChanged, toast]);
  const answer = (answers: Answer[], typed: string[] = [], show = true) => save(async () => {
    const v = await projects.answer(model, version, answers);
    setDrafts((d) => Object.fromEntries(Object.entries(d).filter(([k]) => !typed.includes(k))));
    return v;
  }, show);
  const say = (answers: Answer[], typed?: string[]) => { answer(answers, typed).catch(() => undefined); };      // told already
  const send = (answers: Answer[]) => answer(answers, [], false);      // the cell shows the refusal
  const quietly = (call: () => Promise<View | void>) => { save(call).catch(() => undefined); };

  const onDraft = (key: string, patch: Draft) => setDrafts((d) => ({ ...d, [key]: { ...d[key], ...patch } }));
  const show = (ids: string[], q?: string) => { setSel({ ids, q }); if (!ids.length) setCloser(false); };
  const showQuestion = (q: Question) => show(litOf(q), q.id);
  const pick = (id: string | null) => {
    const q = id ? questionOf(view, id) : undefined;
    if (q) {
      setSel({ ids: [id!], q: q.id });
      const card = document.getElementById(`q-${q.id}`);
      if (card) { card.style.scrollMarginBlockStart = `${(draw.current?.offsetHeight ?? 0) + 12}px`; card.scrollIntoView({ block: "nearest", behavior: "smooth" }); }
    } else show(id ? [id] : []);
  };
  const lookAt = (id: string) => { show([id]); draw.current?.scrollIntoView({ block: "nearest", behavior: "smooth" }); };

  // ------------------------------------------------------------ what stands under the drawing: the thing pressed in it
  const lit = sel.q && !view.questions.some((q) => q.id === sel.q) ? [] : sel.ids;      // an answered question rings nothing any more
  const one = lit.length === 1 ? lit[0] : null;
  const part = view.parts.find((p) => p.key === one), gone = view.out.find((p) => p.key === one), aside = view.aside.find((a) => a.id === one);
  const picked = (
    <div className="pg-picked-part">
      <span className="hd-grow" role="status">
        {part ? partLine(part) + (part.pieces ? ` · ${part.pieces} a unit` : "") + (view.confirmed ? ` · ${MACHINES.find((m) => m.value === part.machine)!.label}` : "") : gone ? `Not a part: ${partLine(gone)}` : aside ? asideName(aside)
          : lit.length > 1 ? `${lit.length} places are ringed` : <span className="hd-muted">Press a part to see what it is</span>}
      </span>
      {lit.length > 0 && <Button variant="quiet" icon={closer ? <Maximize /> : <Focus />} onClick={() => setCloser((c) => !c)}>{closer ? "Whole drawing" : "Closer"}</Button>}
      {part && !view.confirmed && <span className="pg-machine"><Select aria-label="Machine of this part" value={part.machine} disabled={busy} onChange={(e) => say(oneOf(partKey(part), { machine: e.target.value }))} options={MACHINES} /></span>}
      {part && !view.confirmed && <Button variant="quiet" icon={<Spline />} disabled={busy} onClick={() => setLines(part.key)}>Lines</Button>}
      {part && !view.confirmed && <Button variant="quiet" disabled={busy} onClick={() => say(oneOf(partKey(part), { out: true }))}>Not a part</Button>}
    </div>
  );

  // ------------------------------------------------------------ the whole
  const open = view.questions.length, done = settled(view).length, newest = view.versions[0].version, now = view.versions.find((v) => v.version === version)!;
  const saw = onMachine(view, "saw"), byNeighbours = led(view), blank = noCount(view);
  const less = lessLines(view), edited = view.parts.find((p) => p.key === lines);
  const out = leftOut(view).length + view.out.length, remarks = drawingRemarks(view);
  const body = (
    <div className="pg-project">
      {stale && <Notice tone="warning" action={<Button onClick={onRetry}>Try again</Button>}>This project could not be read again, so it may be out of date: {stale}</Notice>}
      {version !== newest && <Notice tone="info" action={<Button onClick={() => void mayLeave().then((yes) => yes && onVersion(newest))}>Open version {newest}</Button>}>An earlier version. Version {newest} is the newest.</Notice>}
      {!view.known && <Notice tone="info">New model: only this drawing knows it.</Notice>}
      {remarks && <p className="pg-remarks"><Status tone="warning">{remarks}</Status></p>}
      {blank.length + byNeighbours.length + saw.length > 0 && (
        <div>
          {blank.length > 0 && (
            <div className="pg-picked-part">
              <span className="hd-grow"><Status tone="warning">{many(blank.length, "part")} without a count</Status></span>
              <Button variant="quiet" icon={<Focus />} aria-label="Show the parts without a count" onClick={() => show(blank.map((p) => p.key))}>Show them</Button>
            </div>
          )}
          {byNeighbours.length > 0 && (
            <div className="pg-picked-part">
              <span className="hd-grow">{many(byNeighbours.length, "part")} took the thickness of the parts beside {byNeighbours.length > 1 ? "them" : "it"}: another heading stands nearer.</span>
              <Button variant="quiet" icon={<Focus />} aria-label="Show the parts whose thickness comes from their neighbours" onClick={() => show(byNeighbours.map((p) => p.key))}>Show them</Button>
            </div>
          )}
          {saw.length > 0 && (
            <div className="pg-picked-part">
              <span className="hd-grow">{many(saw.length, "part")} on the saw: solid rectangles go there by themselves.{!view.confirmed && " Press one to give it to the laser."}</span>
              <Button variant="quiet" icon={<Focus />} aria-label="Show the parts on the saw" onClick={() => show(saw.map((p) => p.key))}>Show them</Button>
            </div>
          )}
        </div>
      )}
      {view.missing.length > 0 && <Notice tone="info">Nothing in this drawing belongs to {view.missing.map((g) => ASSEMBLIES.find((a) => a.value === g)!.label.slice(3)).join(", ")}. The plan takes a project from its drawing alone.</Notice>}
      <div className="pg-project-top" data-open={open > 0 || undefined}>
        <div className="pg-project-draw" ref={draw}>
          <Drawing view={view} lit={lit} closer={closer} onPick={pick} />
          <Legend view={view} />
          {picked}
        </div>
        <div className="pg-project-ask">
          {open > 0
            ? <Section title={`Needs an answer (${open})`}><Questions view={view} drafts={drafts} onDraft={onDraft} busy={busy} onAnswer={say} onLook={lookAt} on={sel.q} onShow={showQuestion} /></Section>
            : !view.confirmed && <p><Status tone="success">Nothing needs an answer.</Status></p>}
        </div>
      </div>
      {done > 0 && (
        <Fold title={`${many(done, "part")} settled`}>
          <Settled view={view} busy={busy} send={send} say={say} lit={lit} onShow={lookAt} />
        </Fold>
      )}
      {less.length > 0 && (
        <Section title="Taken off the drawing" level={3} note="The drawing as it was uploaded is kept">
          <ul className="pg-rows">
            {less.map((p) => (
              <li key={p.key}>
                <span>{partName(p)}: {offText(p.erased!)}</span>
                <span className="pg-q-answers">
                  <Button variant="quiet" onClick={() => lookAt(p.key)} aria-label={`Show in the drawing: ${partName(p)}`}>Show</Button>
                  {!view.confirmed && <Button disabled={busy} onClick={() => setLines(p.key)} aria-label={`Lines of ${partName(p)}`}>Lines</Button>}
                </span>
              </li>
            ))}
          </ul>
        </Section>
      )}
      {hasDifferences(view) && <Section title="Different from today's data" level={3}><Differences view={view} /></Section>}
      {out > 0 && <Fold title="Left out of the drawing" count={out}><LeftOut view={view} busy={busy} send={send} say={say} onShow={lookAt} /></Fold>}
      <Fold title={view.versions.length > 1 ? "Earlier versions" : "The drawing file"} count={view.versions.length > 1 ? view.versions.length - 1 : undefined}>
        <Versions view={view} busy={busy} onOpen={(v) => void mayLeave().then((yes) => yes && onVersion(v))}
          onUse={(v) => quietly(async () => { await projects.use(model, v, view.use); toast(v ? `Version ${v} is picked` : "Today's data again"); return projects.one(model, version); })} />
      </Fold>
      {edited && !view.confirmed && <PartLines view={view} part={edited} busy={busy} onClose={() => setLines(null)} onSave={(seen, off) => answer([{ key: `part:${edited.key}`, seen, value: { lines: off } }], [], false)} />}
      {asks}
    </div>
  );

  const reason = open ? `Confirm once the ${open === 1 ? "question is" : `${open} questions are`} answered.`
    : version !== newest ? `Version ${newest} is newer: confirm that one, or use this drawing again.` : !view.parts.length ? "No part is left in this list." : "";
  // the drawing of an earlier version, right after all: a new version with that one's answers
  const again = version !== newest && (
    <Button icon={<FilePen />} busy={busy} onClick={() => quietly(async () => { const next = await projects.change(model, version, newest); onVersion(next.version); })}>Use this drawing again</Button>
  );
  const actions = view.confirmed ? (
    <>
      <span className="hd-grow pg-foot"><Status tone="success">Confirmed {stamp(view.confirmed)}</Status></span>
      {version === newest && (
        <Button icon={<FilePen />} busy={busy} onClick={() => quietly(async () => { const next = await projects.change(model, version, newest); onVersion(next.version); })}>Change the list</Button>
      )}
      {again}
    </>
  ) : (
    <>
      <span className="hd-grow pg-foot"><span>{reason || machinesText(view)}</span></span>
      {again}
      <Button variant="main" icon={<Check />} busy={busy} disabled={!!reason}
        onClick={() => quietly(async () => { const next = await projects.confirm(model, version, view.sign); toast("Confirmed"); return next; })}>Confirm</Button>
    </>
  );
  const state = waits(now);
  return children({ sub: <>{now.file} · version {version} · {state.text}</>, body, actions, dirty });
}
