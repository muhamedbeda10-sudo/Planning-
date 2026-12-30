"use client";

import type { ReactNode } from "react";
import { Field, Status, TextInput } from "hadi-ui";
import type { Part, Trial } from "@/lib/nestLab";

// The small pieces the Nesting lab's parts share.

/** A few things to switch on and off, under one name, all in sight. `order`: the order of picking counts and is written on them. */
export function Picks({ label, items, on, onChange, order }: {
  label: string; items: { id: string; text: ReactNode; title?: string }[]; on: string[]; onChange: (ids: string[]) => void; order?: boolean;
}) {
  return (
    <div role="group" aria-label={label} className="pg-picks">
      <span className="hd-label" aria-hidden>{label}</span>
      <div>
        {items.map((x) => {
          const at = on.indexOf(x.id);
          return <button key={x.id} type="button" aria-pressed={at >= 0} title={x.title} onClick={() => onChange(toggled(on, x.id))}>{order && at >= 0 && <b>{at + 1}</b>}{x.text}</button>;
        })}
      </div>
    </div>
  );
}

export const toggled = (list: string[], id: string) => (list.includes(id) ? list.filter((x) => x !== id) : [...list, id]);

/** Who decides: kept in this browser, written with every decision. */
export const NameField = ({ name, onName, hint }: { name: string; onName: (v: string) => void; hint?: ReactNode }) => (
  <div className="pg-name"><Field label="Your name" hint={hint ?? "Kept with the decision"}><TextInput value={name} maxLength={60} autoComplete="name" dir="auto" onChange={(e) => onName(e.target.value)} /></Field></div>
);
export const NAME_FIRST = "Write your name first";

/** a stock with its material ("5mm MS"): a part without one needs a person to write it */
export const known = (stock: string | null) => !!stock && / [A-Z]+$/.test(stock);

export function PartState({ p }: { p: Part }) {
  if (p.decided === "left out") return <Status tone="neutral">Left out</Status>;
  if (p.decided) return <Status tone="success">Accepted</Status>;
  return p.open.length ? <Status tone="warning">Open</Status> : <Status tone="success">Sure</Status>;
}

export function TrialState({ t }: { t: Pick<Trial, "status" | "why" | "totals"> }) {
  if (t.status === "done") return t.totals?.ok ? <Status tone="success">Done</Status> : <span title="It breaks a rule or pieces are missing"><Status tone="danger">Not valid</Status></span>;
  if (t.status === "running") return <Status tone="info">Running</Status>;
  if (t.status === "queued") return <Status tone="neutral">Waiting its turn</Status>;
  if (t.status === "configured") return <Status tone="neutral">Not started</Status>;
  return t.why === "stopped" ? <Status tone="warning">Stopped</Status> : <span title={t.why ?? undefined}><Status tone="danger">Failed</Status></span>;
}

export const errorText = (e: unknown) => (e instanceof Error ? e.message : String(e));
