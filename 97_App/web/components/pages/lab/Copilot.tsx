"use client";

import { useState } from "react";
import { Check, X } from "lucide-react";
import { Assistant, Button, Empty, Failed, Notice, Section, Status, type Turn } from "hadi-ui";
import { useToast } from "@/components/Toast";
import { ApiError } from "@/lib/api";
import { nestLab, type Overview, type Proposal, type Talk, type TalkMessage } from "@/lib/nestLab";
import { useApi, usePoll } from "@/lib/useApi";
import { errorText, NAME_FIRST } from "./parts";

const STOPS: Record<string, string> = {
  budget: "It stopped: the budget of this conversation is used.", unavailable: "The service did not answer.", length: "The answer was too long and was cut off.",
  refused: "The service refused this question.", broken: "Something went wrong on the way.",
};
const LONGEST = 3900;      // letters of a question
const EXAMPLE = "How many sheets and cutting programs do 30 units take, and what does the free room of later units add?";

/** the conversation, and the model it was last told about */
export interface OpenTalk { id: string; model: string }

/** A message as the library's conversation shows it: why it stopped, and the numbers that did not come from the engine, stand under it. */
const turn = (m: TalkMessage, i: number): Turn => {
  const mine = m.role === "user", stop = !mine && !!m.stop && m.stop !== "end";
  return {
    id: String(i), from: mine ? "person" : "assistant", text: mine ? m.text.replace(/^Model on the screen: \S+\.\n/, "") : m.text,
    body: stop || m.unsourced?.length ? (
      <div className="pg-words">
        {stop && <Notice tone="warning">{STOPS[m.stop!] ?? "It stopped."} {m.why}</Notice>}
        {!!m.unsourced?.length && <Notice tone="danger">These numbers did not come from the engine, do not use them: {m.unsourced.join(", ")}</Notice>}
      </div>
    ) : undefined,
  };
};

/** The same lab in words: the copilot starts and compares trials with the engine, and proposes. It decides nothing. */
export function Copilot({ o, model, talk, onTalk, onChange }: { o: Overview; model: string; talk: OpenTalk | null; onTalk: (t: OpenTalk | null) => void; onChange: () => void }) {
  const [t, setT] = useState<Talk | null>(null);
  const [sending, setSending] = useState(false);
  const [lost, setLost] = useState<{ text: string; why: string } | null>(null);      // a question that did not go: it stays in sight
  const busy = sending || !!t?.busy;
  const read = (id: string) => nestLab.talk(id).then((x) => { setT(x); if (!x.busy) onChange(); }, (e) => {
    if (e instanceof ApiError && e.status === 404) { setT(null); onTalk(null); }      // it is over; after any other error the next poll asks again
  });
  usePoll(() => { if (talk) void read(talk.id); }, 2000, !!talk && (t === null || t.busy));
  const ask = async (text: string) => {
    const said = text.trim();
    if (!said || busy) return;
    if (said.length > LONGEST) { setLost({ text: said, why: `A question has at most ${LONGEST.toLocaleString("en-US")} letters, this one has ${said.length.toLocaleString("en-US")}. Shorten it and ask again.` }); return; }
    setSending(true); setLost(null);
    try {
      const { talk: id } = await nestLab.ask(talk?.model === model ? said : `Model on the screen: ${model}.\n${said}`, talk?.id ?? null);
      onTalk({ id, model });
      setT((x) => ({ busy: true, messages: [...(x?.messages ?? []), { role: "user", text: said }], usd: x?.usd ?? 0 }));      // busy: it is asked for until the answer is here
      await read(id);
    } catch (e) { setLost({ text: said, why: errorText(e) }); }
    setSending(false);
  };
  if (!o.copilot.available) return <Section title="Copilot"><Empty title="The copilot is off">On the server: {o.copilot.why ?? "it is not set up"}. Everything else on this page works without it.</Empty></Section>;
  const turns: Turn[] = (t?.messages ?? []).map(turn);
  if (busy) turns.push({ id: "now", from: "assistant", text: "Working on it. A trial can take some minutes.", state: "writing" });
  if (lost) turns.push({ id: "lost", from: "person", text: lost.text }, { id: "why", from: "assistant", state: "failed", error: lost.why });
  return (
    <div className="pg-talk">
      <Assistant name="Copilot" turns={turns} onSend={(text) => void ask(text)} busy={busy} suggestions={turns.length ? undefined : [EXAMPLE]}
        onNew={busy || !turns.length ? undefined : () => { setT(null); setLost(null); onTalk(null); }} onRetry={lost && lost.text.length <= LONGEST ? () => void ask(lost.text) : undefined}
        note={`Ask in Arabic or English. This conversation: $${(t?.usd ?? 0).toFixed(2)} of $${o.copilot.usd_talk.toFixed(2)}. Today: $${o.copilot.usd_today.toFixed(2)} of $${o.copilot.usd_day.toFixed(2)}.`} />
    </div>
  );
}

/** What waits for a person: preferences, and requests that a person carries out. */
export function Proposals({ name, onChange }: { name: string; onChange: () => void }) {
  const { data, error, reload } = useApi("proposals", nestLab.proposals);
  const [busy, setBusy] = useState(false);
  const toast = useToast();
  const send = async (p: Proposal, yes: boolean) => {
    setBusy(true);
    try { await nestLab.decideProposal({ number: p.number, yes, by: name }); } catch (e) { toast(errorText(e), true); }
    setBusy(false); reload(); onChange();
  };
  const list = [...(data ?? [])].reverse(), named = !!name.trim();
  return (
    <Section title="Proposals" note="The copilot proposes, a person decides">
      {error ? <Failed title="The proposals could not be read" onRetry={reload}>{error}</Failed> : list.length === 0 ? <p className="hd-muted">No proposals.</p> : (
        <ul className="pg-decide">
          {list.map((p) => (
            <li key={p.number}>
              <div className="hd-grow"><p dir="auto" className="pg-said">{p.text}</p><p className="hd-muted">{p.kind === "preference" ? "Preference: used by the copilot from now on when approved" : "Approving changes nothing by itself: a person carries it out"}</p></div>
              {p.decided_by ? <Status tone={p.status === "approved" ? "success" : "neutral"}>{p.status === "approved" ? "Approved" : "Refused"} by {p.decided_by}</Status> : (
                <span className="hd-row">
                  <Button icon={<Check />} disabled={busy || !named} title={named ? undefined : NAME_FIRST} onClick={() => void send(p, true)}>Approve</Button>
                  <Button icon={<X />} disabled={busy || !named} title={named ? undefined : NAME_FIRST} onClick={() => void send(p, false)}>Refuse</Button>
                </span>
              )}
            </li>
          ))}
        </ul>
      )}
    </Section>
  );
}
