"use client";

import { useEffect, useRef, useState } from "react";
import { Bot, Check, MessageSquarePlus, SendHorizontal, ThumbsUp, X } from "lucide-react";
import { Badge } from "@/components/Badge";
import { ErrorState } from "@/components/DataTable";
import { Alert, EmptyState, SectionCard } from "@/components/primitives";
import { useToast } from "@/components/Toast";
import { ApiError } from "@/lib/api";
import { nestLab, type Overview, type Proposal, type Talk, type TalkMessage } from "@/lib/nestLab";
import { useApi, usePoll } from "@/lib/useApi";
import { errorText } from "@/components/nestlab/parts";

const STOPS: Record<string, string> = {
  budget: "It stopped: the budget of this conversation is used.", unavailable: "The service did not answer.", length: "The answer was too long and was cut off.",
  refused: "The service refused this question.", broken: "Something went wrong on the way.",
};

/** the conversation, and the model it was last told about */
export interface OpenTalk { id: string; model: string }

/** The same lab in words: the copilot starts and compares trials with the engine, and proposes. It decides nothing. */
export function CopilotCard({ o, model, talk, onTalk, onChange }: { o: Overview; model: string; talk: OpenTalk | null; onTalk: (t: OpenTalk | null) => void; onChange: () => void }) {
  const [text, setText] = useState("");
  const [t, setT] = useState<Talk | null>(null);
  const [sending, setSending] = useState(false);
  const end = useRef<HTMLDivElement>(null);
  const toast = useToast();
  const busy = sending || !!t?.busy;
  const read = (id: string) => nestLab.talk(id).then((x) => { setT(x); if (!x.busy) onChange(); }, (e) => {
    if (e instanceof ApiError && e.status === 404) { setT(null); onTalk(null); }      // it is over; after any other error the next poll asks again
  });
  usePoll(() => { if (talk) void read(talk.id); }, 2000, !!talk && (t === null || t.busy));
  const n = t?.messages.length ?? 0;
  useEffect(() => { if (n) end.current?.scrollIntoView({ block: "nearest" }); }, [n, busy]);

  const ask = async () => {
    const said = text.trim();
    if (!said || busy) return;
    setSending(true);
    try {
      const { talk: id } = await nestLab.ask(talk?.model === model ? said : `Model on the screen: ${model}.\n${said}`, talk?.id ?? null);
      setText(""); onTalk({ id, model });
      setT((x) => ({ busy: true, messages: [...(x?.messages ?? []), { role: "user", text: said }], usd: x?.usd ?? 0 }));      // busy: it is asked for until the answer is here
      await read(id);
    } catch (e) { toast(errorText(e), true); }
    setSending(false);
  };

  return (
    <SectionCard icon={Bot} title="Copilot" description="Ask in Arabic or English"
      end={n > 0 && <button type="button" className="btn btn-ghost btn-sm" disabled={busy} onClick={() => { setT(null); onTalk(null); }}><MessageSquarePlus size={13} aria-hidden />New conversation</button>}>
      {!o.copilot.available ? (
        <EmptyState icon={Bot} title="The copilot is off" hint={`On the server: ${o.copilot.why ?? "it is not set up"}. Everything else on this screen works without it.`} compact />
      ) : (
        <div className="space-y-3">
          <div className="space-y-2 max-h-[55dvh] overflow-y-auto" role="log" aria-label="Conversation" tabIndex={0}>
            {n === 0 && <p className="text-sm text-muted">For example: which way of nesting takes the fewest sheets for 30 units, with not more than 10 cutting programs?</p>}
            {t?.messages.map((m, i) => <Message key={i} m={m} />)}
            {busy && <p className="text-sm text-muted" role="status">Working on it. A trial can take some minutes.</p>}
            <div ref={end} />
          </div>
          <form className="flex items-end gap-2" onSubmit={(e) => { e.preventDefault(); void ask(); }}>
            <textarea className="flex-1 min-w-0 p-2" rows={2} maxLength={3900} dir="auto" value={text} aria-label="Question" placeholder="Write a question" onChange={(e) => setText(e.target.value)}
              onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); void ask(); } }} />
            <button type="submit" className="btn btn-primary" disabled={busy || !text.trim()}><SendHorizontal size={15} aria-hidden />Ask</button>
          </form>
          <p className="text-xs text-muted tabnum">This conversation: ${(t?.usd ?? 0).toFixed(2)} of ${o.copilot.usd_talk.toFixed(2)}. Today: ${o.copilot.usd_today.toFixed(2)} of ${o.copilot.usd_day.toFixed(2)}.</p>
        </div>
      )}
    </SectionCard>
  );
}

function Message({ m }: { m: TalkMessage }) {
  const mine = m.role === "user";
  return (
    <div className={`rounded-lg border p-2.5 ${mine ? "ms-auto bg-surface-2" : "bg-surface"} w-fit max-w-[min(60rem,92%)]`}>
      <span className="sr-only">{mine ? "You" : "Copilot"}</span>
      {m.text && <div dir="auto" className="text-sm whitespace-pre-wrap break-words leading-relaxed">{mine ? m.text.replace(/^Model on the screen: \S+\.\n/, "") : m.text}</div>}
      {!mine && m.stop && m.stop !== "end" && <Alert tone="warn" className="mt-2">{STOPS[m.stop] ?? "It stopped."} {m.why}</Alert>}
      {!!m.unsourced?.length && <Alert tone="bad" className="mt-2">These numbers did not come from the engine, do not use them: {m.unsourced.join(", ")}</Alert>}
    </div>
  );
}

/** What waits for a person: preferences, and requests that a person carries out. */
export function ProposalsCard({ name, mark, onChange }: { name: string; mark: string; onChange: () => void }) {
  const { data, error, reload } = useApi(`proposals:${mark}`, nestLab.proposals);
  const [busy, setBusy] = useState(false);
  const toast = useToast();
  const send = async (p: Proposal, yes: boolean) => {
    setBusy(true);
    try { await nestLab.decideProposal({ number: p.number, yes, by: name }); } catch (e) { toast(errorText(e), true); }
    setBusy(false); reload(); onChange();
  };
  const list = [...(data ?? [])].reverse();
  return (
    <SectionCard icon={ThumbsUp} title="Proposals" description="The copilot proposes, a person decides">
      {error ? <ErrorState detail={error} onRetry={reload} /> : list.length === 0 ? <EmptyState icon={ThumbsUp} title="No proposals" compact /> : (
        <ul className="divide-y">
          {list.map((p) => (
            <li key={p.number} className="py-2.5 flex flex-wrap items-center gap-x-4 gap-y-2">
              <div className="min-w-0 flex-[1_1_18rem]">
                <div dir="auto" className="text-sm whitespace-pre-wrap break-words w-fit max-w-full">{p.text}</div>
                <div className="text-xs text-muted mt-0.5">{p.kind === "preference" ? "Preference: used by the copilot from now on when approved" : "Approving changes nothing by itself: a person carries it out"}</div>
              </div>
              {p.decided_by ? <Badge tone={p.status === "approved" ? "success" : "neutral"}>{p.status === "approved" ? "Approved" : "Refused"} by {p.decided_by}</Badge> : (
                <span className="flex gap-2">
                  <button type="button" className="btn btn-secondary btn-sm" disabled={busy || !name.trim()} title={name.trim() ? undefined : "Write your name first"} onClick={() => void send(p, true)}><Check size={13} aria-hidden />Approve</button>
                  <button type="button" className="btn btn-ghost btn-sm" disabled={busy || !name.trim()} title={name.trim() ? undefined : "Write your name first"} onClick={() => void send(p, false)}><X size={13} aria-hidden />Refuse</button>
                </span>
              )}
            </li>
          ))}
        </ul>
      )}
    </SectionCard>
  );
}
