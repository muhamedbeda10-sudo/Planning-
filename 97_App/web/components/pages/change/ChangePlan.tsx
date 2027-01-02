"use client";

import { useState } from "react";
import { useSearchParams } from "next/navigation";
import { Calculator } from "lucide-react";
import { Button, Combobox, Failed, Field, Loading, Notice, PageBar, PageHead, RepeatSection, Select, TextInput } from "hadi-ui";
import { Page } from "hadi-ui/templates";
import { useToast } from "@/components/Toast";
import { api, ASSY, BASE, change, type LaserDown, type UrgentOrder } from "@/lib/api";
import { askedSize, changeProblems, LASER, lineKey, nothing, type Asked, type ChangeView, type First } from "@/lib/change";
import { isoDay, planHref, planTitle, shortMo } from "@/lib/format";
import { useApi, usePoll } from "@/lib/useApi";
import { DateField, LinkButton, NumberField } from "../bits";
import { useCutAsk } from "../CutAsk";
import { Result } from "./Result";

/** What changed is typed, worked out on the side in about half a minute, and shown in two ways; the one picked becomes a new plan. The
 *  plan itself stays as it is until that one is accepted. The answer is in the address (&id=), so a reload keeps it. */
export function ChangePlan({ path }: { path: string }) {
  const id = useSearchParams().get("id"), toast = useToast();
  const read = useApi(`change:${path}`, () => change.view(path));
  const st = useApi(id ? `change-is:${id}` : null, () => change.status(id!));
  const going = !!st.data?.running;
  usePoll(async () => { st.reload(); }, 2000, going);
  const [typed, setTyped] = useState<Asked | null>(null), [sent, setSent] = useState<Asked | null>(null);      // sent: what stands until its answer is read
  const [busy, setBusy] = useState(false);
  const [cutAsk, question] = useCutAsk("Were those sheets cut?", "They were not cut: plan them again");
  const v = read.data, asked = typed ?? st.data?.asked ?? sent ?? nothing();
  const bad = v ? changeProblems(asked, v.first_day) : [];
  const old = !!st.data && typed !== null;
  const go = async () => {
    setBusy(true);
    try {
      const r = await cutAsk((ok) => change.start(path, asked, ok));
      if (r) { setSent(asked); setTyped(null); }
      if (r) window.history.replaceState(null, "", `${BASE}/change/?path=${encodeURIComponent(path)}&id=${r.id}`);
    } catch (e) { toast((e as Error).message, true); read.reload(); }
    setBusy(false);
  };
  return (
    <>
      <Page>
      <PageHead title="Change the plan" />
      <PageBar label="Change the plan" views={<LinkButton quiet href={planHref(path)}>{v ? `Back to ${planTitle(v.name)}` : "Back to the plan"}</LinkButton>}
        actions={v && !v.reason && <Button variant={st.data?.result && !old ? undefined : "main"} icon={<Calculator />} busy={busy || going} disabled={!askedSize(asked) || bad.length > 0} title={!askedSize(asked) ? "Say what changed first" : bad[0]} onClick={() => void go()}>Work it out</Button>} />
        {v && !v.reason && <p className="hd-muted">{`Days from ${isoDay(v.first_day)} on can change. ${v.accepted ? "What was cut stays cut, and the plan stays as it is until you accept the new one." : "This plan is not accepted: you get a second one beside it."}`}</p>}
        {!v ? (read.error ? <Failed title="The plan could not be read" onRetry={read.reload}>{read.error}</Failed> : <Loading rows={6} label="Reading the plan" />)
          : v.reason ? <Notice tone="warning">{v.reason}.</Notice> : (
            <>
              {Object.keys(v.not_told).length > 0 && <Notice tone="warning" action={<LinkButton href={`/today/?plan=${encodeURIComponent(v.plan)}`}>Open Today</LinkButton>}>Nobody recorded whether these sheets were cut: {Object.entries(v.not_told).map(([d, n]) => `${isoDay(d)}: ${n}`).join(", ")}. What is not recorded is planned again.</Notice>}
              <What v={v} value={asked} onChange={setTyped} />
              {bad.length > 0 && <Notice tone="info">{bad.join(". ")}.</Notice>}
              {st.error && !st.data && <Notice tone="danger" action={<Button onClick={st.reload}>Try again</Button>}>{st.error}</Notice>}
              {going && <><p className="hd-muted">Working out both ways: about half a minute.</p><Loading rows={6} label="Working out both ways" /></>}
              {st.data?.error && <Notice tone="danger">It could not be worked out: {st.data.error}</Notice>}
              {st.data?.result && !going && (old ? <Notice tone="info">What you typed has changed: press Work it out.</Notice> : <Result key={st.data.id} is={st.data} r={st.data.result} />)}
            </>
          )}
      </Page>
      {question}
    </>
  );
}

const LASERS = Object.entries(LASER).map(([value, label]) => ({ value, label }));

function What({ v, value, onChange }: { v: ChangeView; value: Asked; onChange: (a: Asked) => void }) {
  const models = useApi("models", api.freeModels), day = v.first_day;
  const set = (p: Partial<Asked>) => onChange({ ...value, ...p });
  const orders = v.orders.map((o) => ({ value: lineKey(o), label: `${o.model} · ${shortMo(o.mo) || o.so} · ends ${o.last_day ? isoDay(o.last_day) : "after the week"}` }));
  return (
    <div className="pg-kinds pg-asks">
      <datalist id="change-models">{(models.data ?? []).map((m) => <option key={m} value={m} />)}</datalist>
      <div className="pg-kind">
        <p><b>A laser is down.</b> <span className="hd-muted">Whole days. Thin plate goes to the other laser; thick plate waits.</span></p>
        <RepeatSection<LaserDown> title="A laser is down" addLabel="A laser is down" items={value.laser_down} onChange={(laser_down) => set({ laser_down })} make={() => ({ machine: "BOD1", from: day, to: day })}>
          {(l, put) => (
            <>
              <Field label="Laser"><Select value={l.machine} options={LASERS} onChange={(e) => put({ ...l, machine: e.target.value })} /></Field>
              <DateField label="From" value={l.from} min={day} onChange={(from) => put({ ...l, from, to: l.to < from ? from : l.to })} />
              <DateField label="To, included" value={l.to} min={l.from} onChange={(to) => put({ ...l, to })} />
            </>
          )}
        </RepeatSection>
      </div>
      <div className="pg-kind">
        <p><b>An order of the plan is urgent.</b> <span className="hd-muted">It is cut by its day, before every other order, the late ones too.</span></p>
        <RepeatSection<First> title="An order of the plan is urgent" addLabel="Pick an order" items={value.first} onChange={(first) => set({ first })} make={() => ({ model: "", so: "", mo: "", due: day })}>
          {(f, put) => (
            <>
              <div className="pg-order"><Combobox label="Order" value={f.model ? lineKey(f) : null} options={orders} onChange={(k) => { const o = v.orders.find((x) => lineKey(x) === k); if (o) put({ model: o.model, so: o.so, mo: o.mo, due: f.due }); }} /></div>
              <DateField label="Cut by" value={f.due} min={day} onChange={(due) => put({ ...f, due })} />
            </>
          )}
        </RepeatSection>
      </div>
      <div className="pg-kind">
        <p><b>A new urgent order.</b> <span className="hd-muted">Units that are not in the plan. Without an SO they are called URGENT.</span></p>
        <RepeatSection<UrgentOrder> title="A new urgent order" addLabel="Add units" items={value.urgent} onChange={(urgent) => set({ urgent })} make={() => ({ model: "", so: "", TN: 0, CB: 0, TC: 0, CF: 0, due: day })}>
          {(u, put) => (
            <>
              <Field label="Model"><TextInput className="pg-wider" list="change-models" value={u.model} onChange={(e) => put({ ...u, model: e.target.value.trim().toUpperCase() })} /></Field>
              <Field label="SO"><TextInput value={u.so} placeholder="URGENT" onChange={(e) => put({ ...u, so: e.target.value })} /></Field>
              {ASSY.map((a) => <NumberField key={a} label={a} value={u[a] ?? 0} onChange={(n) => put({ ...u, [a]: n })} />)}
              <DateField label="Cut by" value={u.due} min={day} onChange={(due) => put({ ...u, due })} />
            </>
          )}
        </RepeatSection>
      </div>
    </div>
  );
}
