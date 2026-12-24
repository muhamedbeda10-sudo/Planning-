"use client";

import type { ReactNode } from "react";
import { Badge } from "@/components/Badge";
import type { Part, Trial } from "@/lib/nestLab";

// The small pieces the Nesting lab's cards share.

/** a control under its small label */
export function Labeled({ label, hint, className = "", children }: { label: string; hint?: string; className?: string; children: ReactNode }) {
  return (
    <label className={`flex flex-col gap-1 min-w-0 ${className}`} title={hint}>
      <span className="filter-label">{label}</span>
      {children}
    </label>
  );
}

/** a few things to switch on and off, under one label */
export function Chips({ label, items, on, onToggle, order = false }: {
  label: string; items: { id: string; text: ReactNode; title?: string }[]; on: string[]; onToggle: (id: string) => void;
  /** the order of picking counts: it is written on the chip */
  order?: boolean;
}) {
  return (
    <div role="group" aria-label={label} className="min-w-0">
      <div className="filter-label mb-1">{label}</div>
      <div className="flex flex-wrap gap-1.5">
        {items.map((x) => {
          const i = on.indexOf(x.id);
          return (
            <button key={x.id} type="button" className={`chip ${i >= 0 ? "chip-on" : ""}`} aria-pressed={i >= 0} title={x.title} onClick={() => onToggle(x.id)}>
              {order && i >= 0 && <span className="n">{i + 1}</span>}{x.text}
            </button>
          );
        })}
      </div>
    </div>
  );
}

export const toggled = (list: string[], id: string) => (list.includes(id) ? list.filter((x) => x !== id) : [...list, id]);

/** who decides: kept in this browser, written with every decision */
export function NameField({ name, onName }: { name: string; onName: (v: string) => void }) {
  return (
    <Labeled label="Your name (kept with the decision)" className="w-full sm:w-64">
      <input type="text" className="ctl w-full" value={name} maxLength={60} autoComplete="name" dir="auto" onChange={(e) => onName(e.target.value)} />
    </Labeled>
  );
}

/** a stock with its material ("5mm MS"): a part without one needs a person to write it */
export const known = (stock: string | null) => !!stock && / [A-Z]+$/.test(stock);

export function PartBadge({ p }: { p: Part }) {
  if (p.decided === "left out") return <Badge tone="neutral">Left out</Badge>;
  if (p.decided) return <Badge tone="success">Accepted</Badge>;
  return p.open.length ? <Badge tone="warning">Open</Badge> : <Badge tone="success">Sure</Badge>;
}

export function TrialBadge({ t }: { t: Pick<Trial, "status" | "why" | "totals"> }) {
  if (t.status === "done") return t.totals?.ok ? <Badge tone="success">Done</Badge> : <Badge tone="danger" title="It breaks a rule or pieces are missing">Not valid</Badge>;
  if (t.status === "running") return <Badge tone="info">Running</Badge>;
  if (t.status === "queued") return <Badge tone="neutral">Waiting its turn</Badge>;
  if (t.status === "configured") return <Badge tone="neutral">Not started</Badge>;
  return t.why === "stopped" ? <Badge tone="warning">Stopped</Badge> : <Badge tone="danger" title={t.why ?? undefined}>Failed</Badge>;
}

export const errorText = (e: unknown) => (e instanceof Error ? e.message : String(e));
