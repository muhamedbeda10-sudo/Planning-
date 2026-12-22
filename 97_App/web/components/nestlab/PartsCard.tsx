"use client";

import { useState } from "react";
import { Check, Puzzle, Undo2, X } from "lucide-react";
import { Badge } from "@/components/Badge";
import { DataGrid, type Col } from "@/components/DataTable";
import { Alert, EmptyState, Ltr, SectionCard } from "@/components/primitives";
import { useToast } from "@/components/Toast";
import { nestLab, type Part, type Parts } from "@/lib/nestLab";
import { whole } from "@/lib/nestLabCalc";
import { errorText, Labeled } from "@/components/nestlab/parts";

const size = (p: Part) => (p.size ? `${p.size[0]} × ${p.size[1]}` : "no drawing");
const known = (stock: string | null) => !!stock && / [A-Z]+$/.test(stock);

/** The parts the library is not sure of: a person says whether they are right. The library itself is not changed. */
export function PartsCard({ parts, reasons, name, onChange }: { parts: Parts; reasons: Record<string, string>; name: string; onChange: () => void }) {
  const open = parts.parts.filter((p) => p.open.length || p.decided);
  const why = (p: Part) => p.open.map((r) => reasons[r] ?? r).join("; ");
  const columns: Col<Part>[] = [
    { key: "part", label: "Part", start: true, pin: true, render: (p) => <Ltr className="font-semibold">{p.part}</Ltr> },
    { key: "assembly", label: "Assembly" },
    { key: "stock", label: "Thickness", render: (p) => <Ltr>{p.stock ?? "?"}</Ltr> },
    { key: "size", label: "Size (mm)", value: size, render: (p) => <Ltr>{size(p)}</Ltr> },
    { key: "per_unit", label: "For a unit", num: true, value: (p) => p.per_unit, render: (p) => p.per_unit ?? "?" },
    { key: "state", label: "State", value: (p) => p.decided ?? (p.open.length ? "open" : "sure"), render: (p) => (p.decided === "left out" ? <Badge tone="neutral">Left out</Badge> : p.decided ? <Badge tone="success">Accepted</Badge> : p.open.length ? <Badge tone="warning">Open</Badge> : <Badge tone="success">Sure</Badge>) },
  ];
  return (
    <SectionCard icon={Puzzle} title="Parts the library is not sure of" description="Your answer is used in the trials here only">
      {open.length === 0 ? (
        <EmptyState icon={Check} title="Every part of this model is sure" hint="Nothing to decide" compact />
      ) : (
        <ul className="divide-y">{open.map((p) => <OpenPart key={`${parts.model}:${p.part}`} model={parts.model} p={p} why={why(p)} name={name} onChange={onChange} />)}</ul>
      )}
      <details className="mt-3">
        <summary className="cursor-pointer text-sm text-muted font-semibold">All parts of the model ({parts.parts.length})</summary>
        <div className="mt-2"><DataGrid rows={parts.parts} columns={columns} rowKey={(p) => p.part} maxHeight="420px" filters={false} label="All parts" exportName={`parts_${parts.model}`} /></div>
      </details>
    </SectionCard>
  );
}

function OpenPart({ model, p, why, name, onChange }: { model: string; p: Part; why: string; name: string; onChange: () => void }) {
  const [count, setCount] = useState("");
  const [stock, setStock] = useState("");
  const [busy, setBusy] = useState(false);
  const toast = useToast();
  const needCount = p.per_unit === null, needStock = !known(p.stock);
  const n = count.trim() ? whole(count, 1, 1000) : null;
  const lacks = !name.trim() ? "Write your name above first" : needCount && n === null ? "Write how many pieces one unit takes" : needStock && !stock.trim() ? "Write its thickness and material" : count.trim() && n === null ? "Pieces: a whole number from 1 to 1000" : null;
  const send = async (decision: "use" | "leave" | "open") => {
    setBusy(true);
    try {
      await nestLab.decidePart({ model, part: p.part, decision, by: name, ...(decision === "use" && n !== null ? { count: n } : {}), ...(decision === "use" && stock.trim() ? { stock: stock.trim() } : {}) });
      onChange();
    } catch (e) { toast(errorText(e), true); }
    setBusy(false);
  };
  return (
    <li className="py-3 flex flex-wrap items-end gap-x-6 gap-y-2">
      <div className="min-w-0 flex-[1_1_18rem]">
        <div className="font-semibold flex flex-wrap items-center gap-2"><Ltr>{p.part}</Ltr>
          {p.decided === "left out" ? <Badge tone="neutral">Left out</Badge> : p.decided ? <Badge tone="success">Accepted</Badge> : <Badge tone="warning">Open</Badge>}
        </div>
        <div className="text-sm text-muted"><Ltr>{[p.assembly, p.stock ?? "thickness unknown", size(p), p.per_unit === null ? "count unknown" : `${p.per_unit} for a unit`].filter(Boolean).join(" · ")}</Ltr></div>
        {why && <div className="text-sm mt-0.5">Why: {why}</div>}
      </div>
      {p.decided ? (
        <button type="button" className="btn btn-ghost btn-sm" disabled={busy || !name.trim()} title={name.trim() ? undefined : "Write your name above first"} onClick={() => void send("open")}><Undo2 size={13} aria-hidden />Take it back</button>
      ) : (
        <div className="flex flex-wrap items-end gap-2">
          {needCount && p.size && <Labeled label="Pieces for a unit"><input type="number" className="ctl w-24" min={1} max={1000} value={count} onChange={(e) => setCount(e.target.value)} /></Labeled>}
          {needStock && p.size && <Labeled label="Thickness, material"><input type="text" className="ctl w-28" placeholder="5mm MS" value={stock} onChange={(e) => setStock(e.target.value)} /></Labeled>}
          {p.size && <button type="button" className="btn btn-secondary btn-sm" disabled={busy || !!lacks} title={lacks ?? "It is right as it is written here"} onClick={() => void send("use")}><Check size={13} aria-hidden />Use it</button>}
          <button type="button" className="btn btn-ghost btn-sm" disabled={busy || !name.trim()} title={name.trim() ? "Lay the units without it" : "Write your name above first"} onClick={() => void send("leave")}><X size={13} aria-hidden />Leave it out</button>
        </div>
      )}
    </li>
  );
}

/** The note over the decisions while the name is empty. */
export const NameNote = () => <Alert tone="info">Write your name to decide: every decision keeps who made it and when.</Alert>;
