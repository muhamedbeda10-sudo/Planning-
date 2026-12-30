"use client";

import { useState } from "react";
import { Check, Undo2, X } from "lucide-react";
import { Button, DataTable, Empty, Field, Fold, Section, TextInput, type Column } from "hadi-ui";
import { useToast } from "@/components/Toast";
import { nestLab, type Part, type Parts } from "@/lib/nestLab";
import { whole } from "@/lib/nestLabCalc";
import { Code, exportAs, NumberField, useFind, useTable } from "../bits";
import { errorText, known, NAME_FIRST, PartState } from "./parts";

const size = (p: Part) => (p.size ? `${p.size[0]} × ${p.size[1]}` : "no drawing");
const COLUMNS: Column<Part>[] = [
  { id: "part", header: "Part", pinned: true, width: 190, value: (p) => p.part, cell: (p) => <b><Code>{p.part}</Code></b> },
  { id: "assembly", header: "Assembly", width: 100, value: (p) => p.assembly },
  { id: "stock", header: "Thickness", width: 110, value: (p) => p.stock, cell: (p) => <Code>{p.stock ?? "?"}</Code> },
  { id: "size", header: "Size (mm)", width: 130, value: size, cell: (p) => <Code>{size(p)}</Code> },
  { id: "per_unit", header: "For a unit", kind: "number", width: 90, value: (p) => p.per_unit, cell: (p) => p.per_unit ?? "?" },
  { id: "state", header: "State", width: 120, value: (p) => p.decided ?? (p.open.length ? "open" : "sure"), cell: (p) => <PartState p={p} /> },
];

/** The parts the library is not sure of: a person says whether they are right. The library itself is not changed. */
export function PartsDecide({ parts, reasons, name, onChange }: { parts: Parts; reasons: Record<string, string>; name: string; onChange: () => void }) {
  const table = useTable(), find = useFind(parts.parts, COLUMNS, "Search the parts");
  const open = parts.parts.filter((p) => p.open.length || p.decided);
  return (
    <Section title="Parts the library is not sure of" note="Your answer is used in the trials here only">
      <div className="hd-stack">
        {open.length === 0 ? <Empty title="Every part of this model is sure">Nothing to decide.</Empty>
          : <ul className="pg-decide">{open.map((p) => <OpenPart key={`${parts.model}:${p.part}`} model={parts.model} p={p} why={p.open.map((r) => reasons[r] ?? r).join("; ")} name={name} onChange={onChange} />)}</ul>}
        <Fold title="All parts of the model" count={parts.parts.length}>
          <DataTable {...table} label="All parts" noun={{ one: "part", other: "parts" }} rows={find.rows} columns={COLUMNS} rowKey={(p) => p.part} toolbar={find.box} onExport={exportAs(`parts_${parts.model}`, COLUMNS)} />
        </Fold>
      </div>
    </Section>
  );
}

function OpenPart({ model, p, why, name, onChange }: { model: string; p: Part; why: string; name: string; onChange: () => void }) {
  const [count, setCount] = useState(NaN);
  const [stock, setStock] = useState("");
  const [busy, setBusy] = useState(false);
  const toast = useToast();
  const needCount = p.per_unit === null, needStock = !known(p.stock);
  const typed = !Number.isNaN(count), n = typed ? whole(String(count), 1, 1000) : null;
  const lacks = !name.trim() ? NAME_FIRST : typed && n === null ? "Pieces: a whole number from 1 to 1000" : needCount && n === null ? "Write how many pieces one unit takes" : needStock && !stock.trim() ? "Write its thickness and material" : null;
  const send = async (decision: "use" | "leave" | "open") => {
    setBusy(true);
    try {
      await nestLab.decidePart({ model, part: p.part, decision, by: name, ...(decision === "use" && n !== null ? { count: n } : {}), ...(decision === "use" && stock.trim() ? { stock: stock.trim() } : {}) });
      onChange();
    } catch (e) { toast(errorText(e), true); }
    setBusy(false);
  };
  return (
    <li>
      <div className="hd-grow">
        <span className="hd-row"><b><Code>{p.part}</Code></b><PartState p={p} /></span>
        <p className="hd-muted"><Code>{[p.assembly, p.stock ?? "thickness unknown", size(p), p.per_unit === null ? "count unknown" : `${p.per_unit} for a unit`].filter(Boolean).join(" · ")}</Code></p>
        {why && <p>Why: {why}</p>}
      </div>
      {p.decided ? <Button icon={<Undo2 />} disabled={busy || !name.trim()} title={name.trim() ? undefined : NAME_FIRST} onClick={() => void send("open")}>Take it back</Button> : (
        <div className="pg-form">
          {needCount && p.size && <NumberField label="Pieces for a unit" value={count} onChange={setCount} />}
          {needStock && p.size && <Field label="Thickness, material"><TextInput placeholder="5mm MS" value={stock} onChange={(e) => setStock(e.target.value)} /></Field>}
          {p.size && <Button icon={<Check />} disabled={busy || !!lacks} title={lacks ?? "It is right as it is written here"} onClick={() => void send("use")}>Use it</Button>}
          <Button icon={<X />} disabled={busy || !name.trim()} title={name.trim() ? "Lay the units without it" : NAME_FIRST} onClick={() => void send("leave")}>Leave it out</Button>
        </div>
      )}
    </li>
  );
}
