"use client";

import { useMemo, useRef, useState } from "react";
import { RotateCcw, Scale, Shapes, Square } from "lucide-react";
import { Button, Dialog, Fold, Notice, PageBar, PageHead } from "hadi-ui";
import { Page as Room } from "hadi-ui/templates";
import { useToast } from "@/components/Toast";
import { Stale } from "@/components/pages/bits";
import { Part } from "@/components/pages/PartSign";
import { AddParts } from "@/components/pages/nest/Add";
import { Ask, Wishes } from "@/components/pages/nest/Ask";
import { Compare } from "@/components/pages/nest/Compare";
import { Lines } from "@/components/pages/nest/Lines";
import { Orders, WeekOrders } from "@/components/pages/nest/Orders";
import { Result } from "@/components/pages/nest/Result";
import { Sheets } from "@/components/pages/nest/Sheets";
import { StockAsk } from "@/components/pages/nest/Stock";
import { Trials } from "@/components/pages/nest/Trials";
import { api, type FreeJob, type FreeLine, type FreeOrder } from "@/lib/api";
import { progressText } from "@/lib/buildRun";
import { num, stamp } from "@/lib/format";
import { addLines, addOrder, bestOfLast, EDGES, FIRSTS, NOTHING_ASKED, oneSheet, orderLines, otherList, settingsText, stockKey, unitsOf, wishesLeft, withDraft, type Asked } from "@/lib/freeNest";
import { useApi, usePoll, useStored } from "@/lib/useApi";

// Nest (#378, ADR 0039): Bodor parts and quantities laid without a weekly plan, with the plan's own rows of each part and the
// plan's own nest; a trial, its drawings and DXF files, and trials side by side. Transformers only: the library holds the TX
// models' parts (LV and MB have no cutting library in the planner).
export default function Nest() {
  const [typed, setLines] = useStored<FreeLine[]>("free-nest-lines", []);
  const jobs = useApi("free-jobs", api.freeJobs);
  const waiting = !!jobs.data?.jobs.some((j) => j.state === "waiting"), running = !!jobs.data?.running || waiting;
  usePoll(jobs.reload, 3000, running);
  const [kept, setAsked] = useStored<Asked>("free-nest-asked", NOTHING_ASKED), orders = kept.orders;
  const rules = useApi("nest_settings", api.nestSettings).data?.values, edges = { usual: Number(rules?.edge ?? EDGES.usual), least: Number(rules?.edge_min ?? EDGES.least) };
  const setOrders = (o: FreeOrder[]) => setAsked({ ...kept, orders: o });
  const models = [...new Set(orders.map((o) => o.model))].sort();
  const parts = useApi(models.length ? `free-order-parts:${models.join()}` : null, async () => Object.fromEntries(await Promise.all(models.map(async (m) => [m, (await api.freeParts(m)).parts] as const))));
  // what the orders stand for, to pick sheets and wishes from; the server counts the pieces itself
  const { loose: lines, ofOrders, sheets } = useMemo(() => {
    const bare = orderLines(orders, parts.data ?? {}, {}), s = oneSheet(typed, bare, kept.sheets, !!parts.data || !orders.length);
    return { loose: s.lines, sheets: s.sheets, ofOrders: orderLines(orders, parts.data ?? {}, s.sheets) };
  }, [typed, orders, parts.data, kept.sheets]);
  const all = [...lines, ...ofOrders], wishes = parts.data || !orders.length ? wishesLeft(kept.wishes, all) : kept.wishes;
  const several = orders.length + (lines.length ? 1 : 0) > 1;      // the loose parts are one group, as an order is
  const asked: Asked = { ...kept, wishes, sheets, ...(several ? {} : { mix: "saves", ways: false }) };
  const what = [orders.length ? `${orders.length} order${orders.length === 1 ? "" : "s"}` : "", lines.length || !orders.length ? `${lines.length} line${lines.length === 1 ? "" : "s"} · ${num(lines.reduce((a, l) => a + l.qty, 0))} pcs` : ""].filter(Boolean).join(" + ");
  const onSheets = (l: FreeLine[]) => {
    setLines(l.slice(0, lines.length));
    if (orders.length) setAsked({ ...kept, sheets: Object.fromEntries(l.slice(lines.length).filter((x) => x.sheet).map((x) => [stockKey(x), x.sheet!])) });
  };
  const [open, setOpen] = useState<string | null>(null);
  const [picked, setPicked] = useState<string[]>([]);
  const [comparing, setComparing] = useState(false);
  const shown = open ?? bestOfLast(jobs.data?.jobs ?? []);
  const job = jobs.data?.jobs.find((j) => j.id === shown);      // a trial just started shows its result once it is done
  const side = (jobs.data?.jobs ?? []).filter((j) => picked.includes(j.id) && j.state === "done");
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [read, setRead] = useState(0);      // a start that is refused may mean that a drawing was answered meanwhile: the parts are read again
  const out = useRef<HTMLDivElement>(null);   // where the choices stand over the result, a start and a trial that is shown go to it
  const toOut = () => out.current?.scrollIntoView({ block: "start", behavior: "smooth" });
  const now = jobs.data?.jobs.find((j) => j.state === "running");
  const nothing = !lines.length && !orders.some((o) => o.role === "whole");
  const fresh = jobs.data?.jobs.length === 0;      // no trial was ever made: the page is what to nest, and nothing beside it
  const start = async () => {
    setBusy(true); setErr(null); setAsked({ ...kept, edge: undefined });      // another edge is for this nest alone
    try { const r = await api.freeStart(lines, asked, edges); setOpen(r.id); setComparing(false); jobs.reload(); toOut(); }
    catch (e) { setErr((e as Error).message); setAsked(kept); setRead((n) => n + 1); } finally { setBusy(false); }
  };

  // what an earlier trial nested goes into the list, over what stands there: that is asked first
  const [again, setAgain] = useState<FreeJob | null>(null);
  const toast = useToast(), top = useRef<HTMLDivElement>(null);
  const take = async (j: FreeJob) => {
    setAgain(null);
    try {
      const was = await api.freeLines(j.id);
      setLines(withDraft(was.lines, was.draft));
      setAsked({ orders: was.orders ?? [], mix: was.mix ?? "saves", first: was.first?.length ? was.first : FIRSTS, wishes: was.wishes ?? [], stock: was.stock, edge: was.edge === edges.least ? "least" : undefined, sheets: Object.fromEntries((was.sheets ?? []).map((s) => [stockKey(s), s.sheet])) });
      top.current?.scrollIntoView({ block: "start", behavior: "smooth" });
      toast(`The parts of ${stamp(j.created)} stand in the list: change them, or nest them`);
    } catch (e) { toast((e as Error).message, true); }
  };
  const stop = (j: FreeJob) => void api.freeStop(j.id).then(() => toast("Stopped"), (e: Error) => toast(e.message, true)).finally(jobs.reload);
  const see = (id: string) => { setOpen(id); setComparing(false); toOut(); };

  // one list of parts for a model: what was counted from another one gives way
  const add = (more: FreeLine[]) => {
    const gone = otherList(lines, more);
    if (gone.length) toast(`${[...new Set(gone.map((l) => l.model))].join(", ")}: its ${num(gone.length)} earlier line${gone.length === 1 ? "" : "s"} came from another parts list and went`);
    setLines(addLines(lines.filter((l) => !gone.includes(l)), more));
  };

  return (
    <Room>
      <PageHead title="Nest" />
      <PageBar label="Nest: what to nest, and the trials" actions={side.length > 1 ? <Button icon={<Scale />} onClick={() => { setComparing(true); toOut(); }}>Compare {side.length} trials</Button> : undefined} />
      <div className="pg-nest" data-alone={fresh || undefined}>
        <div ref={top} className="pg-nest-in pg-at">
          <Part sign="tank" title="Parts to nest" note="Nothing goes to a plan or to the machines">
            <div className="hd-stack">
              {err && <Notice tone="danger">{err}</Notice>}
              <AddParts onAdd={add} again={read} onOrder={(o) => { setOrders(addOrder(orders, o)); toast(`${o.model}: ${unitsOf(o)} unit${o.units === 1 ? "" : "s"} in the orders`); }} />
              <div className="hd-row"><span className="hd-muted">or take</span><WeekOrders orders={orders} onAdd={(more) => setOrders(more.reduce(addOrder, orders))} /></div>
              {parts.error && <Notice tone="warning" action={<Button onClick={parts.reload}>Try again</Button>}>The parts of the orders could not be read, so no sheet or wish can be picked for them: {parts.error}</Notice>}
              <Orders orders={orders} onChange={setOrders} />
            </div>
            {lines.length > 0 && <div className="pg-nest-list"><Lines lines={lines} onChange={setLines} /></div>}
            {(all.length > 0 || orders.length > 0) && (
              <div onClick={(e) => { const d = (e.target as Element).closest("summary")?.parentElement as HTMLDetailsElement | null | undefined; if (d?.parentElement === e.currentTarget) setTimeout(() => { if (d?.open) d.scrollIntoView({ block: "start", behavior: "smooth" }); }, 60); }}><Fold title={`Settings: ${settingsText(all, asked, edges)}`}>
                <div className="hd-stack">
                  {all.length > 0 && <Sheets lines={all} onChange={onSheets} />}
                  {all.length > 0 && <StockAsk lines={all} stop={kept.stock !== false} onStop={(v) => setAsked({ ...kept, stock: v })} />}
                  <Ask asked={asked} edges={edges} several={several} onChange={setAsked} />
                  {all.length > 0 && <Wishes lines={all} wishes={wishes} onChange={(w) => setAsked({ ...kept, wishes: w })} />}
                </div>
              </Fold></div>
            )}
            <div className="pg-nest-go">
              <Button variant="main" icon={<Shapes />} busy={busy} disabled={nothing || running} onClick={start}>Nest{nothing ? "" : ` ${what}`}</Button>
              {running && <span className="hd-muted">A trial is running: wait until it finishes, or stop it.</span>}
            </div>
          </Part>
        </div>
        <div ref={out} className="pg-nest-out pg-at">
          {now && <Notice tone="info" action={<Button icon={<Square />} onClick={() => stop(now)}>Stop</Button>}><b>Nesting {now.what}</b> {progressText(now)}</Notice>}
          {comparing && side.length > 1 ? <Compare jobs={side} onClose={() => setComparing(false)} /> : job?.state === "done" && <Result key={job.id} id={job.id} />}
          {!fresh && <Part sign="sheet" title="Trials" note="Tick two or more to compare them. One runs at a time, and not while a plan is built." hue={1}>
            {jobs.error && jobs.data && <Stale what="The trials" of={jobs} />}
            <Trials jobs={jobs.data?.jobs ?? []} loading={!jobs.data && !jobs.error} error={jobs.error} onRetry={jobs.reload} shown={comparing ? null : shown} picked={picked} onPicked={setPicked} onOpen={see}
              onStop={stop} onAgain={(j) => (lines.length || orders.length ? setAgain(j) : void take(j))} onDeleted={(id) => { if (open === id) setOpen(null); setPicked(picked.filter((x) => x !== id)); jobs.reload(); }} />
          </Part>}
        </div>
      </div>
      <Dialog open={!!again} onClose={() => setAgain(null)} title="Put its parts in the list?" actions={<>
        <Button onClick={() => setAgain(null)}>Cancel</Button>
        <Button variant="main" icon={<RotateCcw />} onClick={() => again && void take(again)}>Put them in</Button>
      </>}><p>What stands in the lists now goes ({num(orders.length)} order{orders.length === 1 ? "" : "s"}, {num(lines.length)} line{lines.length === 1 ? "" : "s"}), and that of the trial of {stamp(again?.created)} stands there instead. No trial is deleted.</p></Dialog>
    </Room>
  );
}
