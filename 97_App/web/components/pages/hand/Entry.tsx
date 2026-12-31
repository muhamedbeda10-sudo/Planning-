"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { Move } from "lucide-react";
import { Button, Notice, Status } from "hadi-ui";
import { useToast } from "@/components/Toast";
import { api } from "@/lib/api";
import { stamp } from "@/lib/format";
import { handText } from "@/lib/change";
import { handHref, type Drawn } from "@/lib/handNest";
import { useApi } from "@/lib/useApi";
import { LinkButton } from "../bits";
import { useCutAsk } from "../CutAsk";

// The ways into changing a nest by hand (D255), from a block of a free nesting and of a plan's nesting.

const useHandState = (nest?: string) => useApi(nest ? `hand-state:${nest}` : null, () => api.handState(nest ?? ""));

/** Whether the sheets of a nesting can be changed by hand (no nesting: they cannot). */
export const useByHand = (nest?: string) => !!useHandState(nest).data;
/** The way from one drawing to its own sheet. */
export const HandLink = ({ nest, block, drawn }: { nest: string; block: string; drawn: Drawn }) =>
  <LinkButton icon={<Move />} href={handHref(nest, block, drawn)} title="Move, turn and snap the pieces of this sheet yourself">Change by hand</LinkButton>;

/** A block's button, and what a hand did to it. A nesting that cannot be changed by hand has none. */
export function ByHand({ nest, block }: { nest: string; block: string }) {
  const s = useHandState(nest);
  if (!s.data) return null;
  const saved = s.data.saved[block], draft = s.data.drafts[block];
  return (
    <div className="hd-row">
      <LinkButton icon={<Move />} href={handHref(nest, block)} title="Move, turn and snap the pieces of these sheets yourself">Change by hand</LinkButton>
      {draft ? <Status tone="info">A change is not saved yet</Status> : saved?.changed ? <Status tone="success">Changed by hand, {saved.by}, {stamp(saved.at)}</Status> : null}
    </div>
  );
}

/** On a plan that changes another one: what became of the nests a hand changed there. */
export function HandCarried({ nest }: { nest: string }) {
  const all = useHandState(nest).data?.carried ?? [], lost = all.filter((c) => c.kept < c.sheets || c.why);
  if (!all.length) return null;
  return (
    <Notice tone={lost.length ? "warning" : "info"}>
      <b>{all.length} {all.length === 1 ? "nest" : "nests"} changed by hand on the plan before.</b> {lost.length ? "Not kept as they were:" : "All of them are in this nesting, as they were."}
      {lost.length > 0 && <ul>{lost.map((c) => <li key={handText(c)}><b>{handText(c)}</b>: {c.kept === c.sheets ? "all its sheets kept" : c.kept ? `${c.kept} of ${c.sheets} sheets kept, the rest nested again` : "not kept, nested again"}{c.why && ` (${c.why})`}</li>)}</ul>}
    </Notice>
  );
}

/** A plan whose nesting is older than what a hand saved on it. */
export function HandWaiting({ nest }: { nest: string }) {
  const s = useHandState(nest), toast = useToast(), router = useRouter(), [busy, setBusy] = useState(false), n = s.data?.wait?.length ?? 0;
  const [cutAsk, question] = useCutAsk("Nest days that are being cut?", "Nest again anyway");
  if (!n) return null;
  const go = async () => {
    setBusy(true);
    try { if (!await cutAsk((ok) => api.handNest(nest, ok))) { setBusy(false); return; } toast("The nesting is being made again with your changes"); router.push("/new/"); } catch (e) { toast((e as Error).message, true); setBusy(false); }
  };
  return <>{question}<Notice tone="warning" action={<Button variant="main" busy={busy} onClick={() => void go()}>Nest the plan again</Button>}><b>{n} block{n > 1 ? "s were" : " was"} changed by hand after this nesting was made.</b> Its drawings and DXF files are still the old ones.</Notice></>;
}
