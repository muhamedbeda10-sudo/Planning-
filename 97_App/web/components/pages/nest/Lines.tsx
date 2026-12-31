"use client";

import { Trash2, X } from "lucide-react";
import { Button, DataTable, Empty, IconButton, Status, type Column } from "hadi-ui";
import { Assembly, PartSign } from "@/components/pages/PartSign";
import { exportAs, useTable } from "@/components/pages/bits";
import type { FreeLine } from "@/lib/api";
import { num } from "@/lib/format";
import { useWide } from "@/lib/useWide";
import { countValue, lineKey } from "@/lib/freeNest";

/** A part's name with its size at the end: a narrow column shortens the words, never the size, which tells two parts apart. */
function PartName({ name, assy }: { name: string; assy: string }) {
  const at = name.search(/\([\d.]+×[\d.]+\)$/);
  return <span className="pg-part-name" title={`${name} · ${assy}`}><span>{at > 0 ? name.slice(0, at) : name}</span>{at > 0 && <span>{name.slice(at)}</span>}</span>;
}

/** The parts to nest, as typed: each line changed or removed, the whole list cleared or taken out as a file. */
export function Lines({ lines, onChange }: { lines: FreeLine[]; onChange: (l: FreeLine[]) => void }) {
  const table = useTable(), beside = useWide(1280), roomy = useWide(1680);      // beside the result the list scrolls in its own frame
  // pieces typed by hand: the line becomes loose pieces (no longer whole units); a value that is not 1 to MAX_QTY goes back
  const set = (l: FreeLine, box: HTMLInputElement) => {
    const q = countValue(box.value);
    if (q === null) { box.value = String(l.qty); return; }
    if (q !== l.qty) onChange(lines.map((x) => (lineKey(x) === lineKey(l) ? { ...x, qty: q, units: 0 } : x)));
  };
  const columns: Column<FreeLine>[] = [
    { id: "part", header: "Part", pinned: true, width: roomy ? 330 : 196, value: (l) => l.part, cell: (l) => <Assembly of={l.assy}><PartName name={l.part} assy={l.assy} /></Assembly> },
    { id: "thk", header: "Thickness", width: 104, value: (l) => l.thk, cell: (l) => <>{l.thk} mm <span className="hd-muted">{l.mat}</span></> },
    { id: "size", header: "Sheet", width: 100, hidden: true, value: (l) => l.sheet ?? l.size, cell: (l) => (l.sheet && l.sheet !== l.size ? <b title={`The plan's: ${l.size}`}>{l.sheet}</b> : l.size) },
    { id: "qty", header: "Pieces", kind: "number", width: 92, filterable: false, value: (l) => l.qty,
      cell: (l) => <input key={`${lineKey(l)}:${l.qty}`} type="text" inputMode="numeric" dir="ltr" className="hd-input hd-input-num pg-cut" defaultValue={l.qty} aria-label={`Pieces of ${l.part}`}
        onBlur={(e) => set(l, e.target)} onKeyDown={(e) => { if (e.key === "Enter") set(l, e.currentTarget); }} /> },
    { id: "x", header: "", width: 66, sortable: false, filterable: false, value: () => "", cell: (l) => <IconButton icon={<X />} label={`Remove ${l.part}`} onClick={() => onChange(lines.filter((y) => lineKey(y) !== lineKey(l)))} /> },
    { id: "mat", header: "Material", width: 100, hidden: true, value: (l) => l.mat },
    { id: "assy", header: "Assembly", width: 100, hidden: true, value: (l) => l.assy },
    { id: "units", header: "Units", kind: "number", width: 76, hidden: true, value: (l) => l.units, cell: (l) => l.units || <span className="hd-muted">loose</span> },
    { id: "model", header: "Model", width: 150, hidden: true, value: (l) => l.model },
  ];
  if (!lines.length) return <Empty title="No parts yet">Pick a model and its units above: every sheet part of it comes into this list.</Empty>;
  return (
    <DataTable name="nest-lines" fill={beside} {...table} label="Parts to nest" noun={{ one: "line", other: "lines" }} rows={lines} columns={columns} rowKey={lineKey} phone="cards"
      groupBy={{ key: (l) => l.model, mark: () => <PartSign of="transformer" />, head: (m, of) => <span className="hd-row"><b>{m}</b><span className="hd-muted">{num(of.length)} line{of.length === 1 ? "" : "s"} · {num(of.reduce((a, l) => a + l.qty, 0))} pcs</span>{of.some((l) => l.draft) && <Status tone="warning">Not confirmed</Status>}</span> }}
      toolbar={<Button variant="quiet" icon={<Trash2 />} onClick={() => onChange([])}>Clear the list</Button>} onExport={exportAs("free_nesting_parts", columns, {}, ["model", "assy", "part", "mat", "thk", "size", "units", "qty", "x"])} />
  );
}
