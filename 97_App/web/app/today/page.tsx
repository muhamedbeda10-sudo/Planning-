"use client";

import { Suspense, useEffect, useRef, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { Combobox, Empty, Failed, Loading, Notice, PageBar, PageHead, useConfirm, Button } from "hadi-ui";
import { Page } from "hadi-ui/templates";
import { useToast } from "@/components/Toast";
import { LinkButton, Stale } from "@/components/pages/bits";
import { DayPicker } from "@/components/pages/DayPicker";
import { LaserWork } from "@/components/pages/today/LaserWork";
import { OpenSets } from "@/components/pages/today/OpenSets";
import { Plates, type TypedCounts } from "@/components/pages/today/Plates";
import { today } from "@/lib/api";
import { isoDay, planHref, planTitle, stamp } from "@/lib/format";
import { askBeforeLeaving } from "@/lib/leave";
import { dayLabel, sheets, type CutOrder, type TodayPlan } from "@/lib/today";
import { useApi } from "@/lib/useApi";
import { CalendarClock } from "lucide-react";

// Today: of one plan's day, whether the plate is there, and what each laser cuts next: its papers to print, and what was cut of
// it. The plan and the day are in the address (?plan=&day=); none = the plan that is being cut and its first day still to cut.

const planName = (p: TodayPlan) => `${p.kind === "free" ? "Free nesting: " : ""}${planTitle(p.name)} · ${stamp(p.made)}${p.live ? " · accepted" : ""}`;

function Today() {
  const router = useRouter(), toast = useToast(), sp = useSearchParams();
  const plan = sp.get("plan"), day = sp.get("day"), order: CutOrder = sp.get("order") === "plate" ? "plate" : "whole";
  const read = useApi(`today:${plan ?? ""}:${day ?? ""}:${order}`, () => today.view(plan, day, order));
  const [typed, setTyped] = useState<TypedCounts>({});      // counts typed and not saved: they stay over another day or plan
  const [confirm, question] = useConfirm();
  const sure = useRef(() => Promise.resolve(true)), dirty = Object.keys(typed).length > 0;
  useEffect(() => { sure.current = () => confirm({ title: "Leave without saving?", body: "The sheets you typed are not saved. They are gone when you leave.", confirm: "Leave without saving", cancel: "Stay", danger: true }); });
  useEffect(() => (dirty ? askBeforeLeaving(() => sure.current()) : undefined), [dirty]);
  const go = (p: string | null, d?: string | null, o: CutOrder = order) => {
    const x = new URLSearchParams();
    if (p) x.set("plan", p);
    if (p && d) x.set("day", d);
    if (o === "plate") x.set("order", o);
    router.replace(`/today/${x.size ? `?${x}` : ""}`, { scroll: false });
  };

  const v = read.data, now = v?.plans.find((p) => p.id === v.plan), at = v?.days.find((d) => d.day === v.day);
  const back = async (id: number) => { try { const r = await today.undo(id); toast(`${sheets(r.sheets)} of ${r.program} taken back`, "settles"); read.reload(); } catch (e) { toast((e as Error).message, true); } };
  return (
    <Page>
      <PageHead title="Today" />
      {v && v.plans.length > 0 && (
        <PageBar label="Today: the plan and its day" filters={<>
            <Combobox look="filter" label="Plan" value={v.plan} onChange={(p) => go(p)} options={v.plans.map((p) => ({ value: p.id, label: planName(p) }))} />
            <Combobox look="filter" label="Cut first" value={order} onChange={(o) => go(v.plan, v.day, o as CutOrder)} options={[{ value: "whole", label: "What makes assemblies whole" }, { value: "plate", label: "Plate by plate" }]} /></>}
          actions={now?.kind === "plan" && now.path && <LinkButton icon={<CalendarClock />} href={`/change/?path=${encodeURIComponent(now.path)}`} title="A laser is down, or an order is urgent">Change the plan</LinkButton>} />
      )}
      {!v ? (read.error ? <Failed title="The day could not be read" onRetry={read.reload}>{read.error}{(plan || day) && <> <Button variant="quiet" onClick={() => go(null)}>Open the newest plan</Button></>}</Failed> : <Loading rows={10} label="Reading the day" />) : (
        <>
          {read.error && <Stale what="This day" of={read} />}
          {v.unread.length > 0 && <Notice tone="danger">The sheets kept for {v.unread.length === 1 ? "an accepted plan" : "accepted plans"} could not be counted, so there may be less than it says: {v.unread.join("; ")}</Notice>}
          {!now ? <Empty title="No plan to cut yet" action={<LinkButton main href="/new/">New plan</LinkButton>}>Build a plan and nest it, or nest parts on their own. Their programs are listed here.</Empty> : (
            <>
              {v.days.length > 1 && <DayPicker days={v.days.map((d) => dayLabel(d.day))} value={v.day ? dayLabel(v.day) : undefined} onChange={(l) => go(v.plan, v.days.find((d) => dayLabel(d.day) === l)?.day)}
                sub={(l) => { const d = v.days.find((x) => dayLabel(x.day) === l)!; return !d.nested ? "not nested" : d.left ? `${sheets(d.left)} to cut` : "all cut"; }} />}
              {!now.live && now.kind === "plan" && <Notice tone="info">This plan is {now.accepted ? "closed: its actual cuts are entered" : "not accepted. Its sheets are counted after those of the accepted plans"}.</Notice>}
              <Plates rows={v.stock} day={v.day} others={v.reserved_by} typed={typed} onTyped={setTyped} onChanged={read.reload} />
              {v.other_cuts.map((c) => (
                <Notice key={c.id} tone="warning" action={<Button onClick={() => void back(c.id)}>Take back</Button>}>{sheets(c.sheets)} of {c.program} ({isoDay(c.day)}) were cut ({stamp(c.at)}) and this plan has that layout no more: the day was nested or planned again. They are off the stock; their pieces can be laid once more in the new programs.</Notice>
              ))}
              {at && !at.nested
                ? <Notice tone="info" action={now.path ? <LinkButton href={planHref(now.path, "&tab=nesting")}>Open its Nesting</LinkButton> : undefined}>{isoDay(at.day)} is not nested yet, so it has no programs. Its sheets above are the plan&apos;s own estimate.</Notice>
                : v.lasers.map((l) => <LaserWork key={`${v.plan}:${v.day}:${l.machine}`} plan={now.id} order={order} laser={l} onChanged={read.reload} />)}
              {v.assemblies && v.assemblies.units > 0 && v.day && <OpenSets sets={v.assemblies} day={v.day} nested={!!at?.nested} />}
            </>
          )}
        </>
      )}
      {question}
    </Page>
  );
}

export default function TodayPage() {
  return <Suspense fallback={<Page><Loading rows={10} label="Reading the day" /></Page>}><Today /></Suspense>;
}
