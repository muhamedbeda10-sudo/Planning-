"use client";

import { Trash2, X } from "lucide-react";
import { Button, DataTable, IconButton, Status, type Column } from "hadi-ui";
import { exportAs, useTable } from "@/components/pages/bits";
import type { FreeLine } from "@/lib/api";
import { countValue, lineKey } from "@/lib/freeNest";

/** The parts to nest, as typed: each line changed or removed, the whole list cleared or taken out as a file. */
export function Lines({ lines, onChange }: { lines: FreeLine[]; onChange: (l: FreeLine[]) => void }) {
  const table = useTable();
  // pieces typed by hand: the line becomes loose pieces (no longer whole units); a value that is not 1 to MAX_QTY goes back
  const set = (l: FreeLine, box: HTMLInputElement) => {
    const q = countValue(box.value);
    if (q === null) { box.value = String(l.qty); return; }
    if (q !== l.qty) onChange(lines.map((x) => (lineKey(x) === lineKey(l) ? { ...x, qty: q, units: 0 } : x)));
  };
  const columns: Column<FreeLine>[] = [
    { id: "model", header: "Model", pinned: true, width: 150, value: (l) => l.model, cell: (l) => <span className="hd-row"><b>{l.model}</b>{l.draft && <Status tone="warning">Not confirmed</Status>}</span> },
    { id: "assy", header: "Assembly", width: 110, value: (l) => l.assy },
    { id: "part", header: "Part", width: 320, value: (l) => l.part },
    { id: "mat", header: "Material", width: 110, value: (l) => l.mat },
    { id: "thk", header: "Thickness (mm)", kind: "number", width: 130, value: (l) => l.thk },
    { id: "size", header: "Sheet", width: 120, value: (l) => l.sheet ?? l.size, cell: (l) => (l.sheet && l.sheet !== l.size ? <b title={`The plan's: ${l.size}`}>{l.sheet}</b> : l.size) },
    { id: "units", header: "Units", kind: "number", width: 85, value: (l) => l.units, cell: (l) => l.units || <span className="hd-muted">loose</span> },
    { id: "qty", header: "Pieces", kind: "number", width: 115, filterable: false, value: (l) => l.qty,
      cell: (l) => <input key={`${lineKey(l)}:${l.qty}`} type="text" inputMode="numeric" dir="ltr" className="hd-input hd-input-num pg-cut" defaultValue={l.qty} aria-label={`Pieces of ${l.part}`}
        onBlur={(e) => set(l, e.target)} onKeyDown={(e) => { if (e.key === "Enter") set(l, e.currentTarget); }} /> },
    { id: "x", header: "Remove", width: 105, sortable: false, filterable: false, value: () => "", cell: (l) => <IconButton icon={<X />} label={`Remove ${l.part}`} onClick={() => onChange(lines.filter((y) => lineKey(y) !== lineKey(l)))} /> },
  ];
  if (!lines.length) return <p className="hd-muted">Nothing yet. Add units of a model, the orders of a week, or one part above.</p>;
  return (
    <DataTable name="free-lines" {...table} label="Parts to nest" noun={{ one: "line", other: "lines" }} rows={lines} columns={columns} rowKey={lineKey} phone="cards" pageSize={100}
      toolbar={<Button variant="quiet" icon={<Trash2 />} onClick={() => onChange([])}>Clear the list</Button>} onExport={exportAs("free_nesting_parts", columns)} />
  );
}
