"use client";

import { useState } from "react";
import { CalendarPlus, X } from "lucide-react";
import { Button, Combobox, DataTable, Dialog, Failed, Field, IconButton, Loading, Notice, Segmented, type Column } from "hadi-ui";
import { useTable } from "@/components/pages/bits";
import { api, type FreeOrder, type OrderLine } from "@/lib/api";
import { isoDay } from "@/lib/format";
import { orderKey, unitsOf, unitsTyped, weekOrder } from "@/lib/freeNest";
import { cameText, fileLabel } from "@/lib/newPlan";
import { useApi } from "@/lib/useApi";

const ROLES = [{ value: "whole", label: "Must be complete" }, { value: "fill", label: "Fills free room" }];
const SHORT = [{ value: "whole", label: "Complete" }, { value: "fill", label: "Fill" }];       // the column is narrow

/** The orders to nest: how many units of each now, and whether it must come out complete or only takes free room. */
export function Orders({ orders, onChange }: { orders: FreeOrder[]; onChange: (o: FreeOrder[]) => void }) {
  const table = useTable();
  const put = (o: FreeOrder, x: Partial<FreeOrder>) => onChange(orders.map((y) => (y === o ? { ...o, ...x } : y)));
  const units = (o: FreeOrder, box: HTMLInputElement) => {
    const n = unitsTyped(box.value);
    if (n === null) box.value = unitsOf(o); else if (unitsOf({ units: n }) !== unitsOf(o)) put(o, { units: n });
  };
  const columns: Column<FreeOrder>[] = [
    { id: "model", header: "Order", pinned: true, width: 150, value: (o) => o.model, cell: (o) => <><b>{o.model}</b><br /><span className="hd-muted" title={o.mo}>{o.mo?.split("/").pop() || o.so || "No MO"}{o.due && <><br />due {isoDay(o.due)}</>}</span></> },
    { id: "units", header: "Units to cut", width: 138, value: (o) => unitsOf(o), about: { counts: "Whole units, such as 5, or some assemblies alone, such as TN 3, CB 2" }, cell: (o) => (
      <input key={`${orderKey(o)}:${unitsOf(o)}`} type="text" dir="ltr" className="hd-input pg-units" defaultValue={unitsOf(o)} aria-label={`Units of ${o.model} ${o.mo ?? ""}`}
        onBlur={(e) => units(o, e.target)} onKeyDown={(e) => { if (e.key === "Enter") units(o, e.currentTarget); }} />) },
    { id: "role", header: "Role", width: 168, filterable: false, value: (o) => ROLES.find((r) => r.value === o.role)!.label,
      cell: (o) => <Segmented label={`Role of ${o.model} ${o.mo ?? ""}`} value={o.role} options={SHORT} onChange={(v) => put(o, { role: v as FreeOrder["role"] })} /> },
    { id: "x", header: "", width: 48, sortable: false, filterable: false, value: () => "", cell: (o) => <IconButton icon={<X />} label={`Remove ${o.model} ${o.mo ?? ""}`} onClick={() => onChange(orders.filter((y) => y !== o))} /> },
    { id: "mo", header: "MO", width: 160, hidden: true, value: (o) => o.mo ?? "" },
    { id: "due", header: "Due", width: 120, hidden: true, value: (o) => o.due ?? "", cell: (o) => (o.due ? isoDay(o.due) : "—") },
  ];
  if (!orders.length) return null;
  return (
    <div className="hd-stack">
      <DataTable name="free-orders" {...table} label="Orders" noun={{ one: "order", other: "orders" }} rows={orders} columns={columns} rowKey={orderKey} phone="cards" zoom={false} />
      {!orders.some((o) => o.role === "whole") && <Notice tone="warning">One order at least must be complete: the others can only fill the free room of its sheets.</Notice>}
    </div>
  );
}

/** The orders of a week, read from its uploaded file, to be put in the list: complete, or to fill free room. */
export function WeekOrders({ orders, onAdd }: { orders: FreeOrder[]; onAdd: (o: FreeOrder[]) => void }) {
  const [open, setOpen] = useState(false);
  return (
    <>
      <Button icon={<CalendarPlus />} onClick={() => setOpen(true)}>Orders of a week</Button>
      {open && <Pick orders={orders} onClose={() => setOpen(false)} onAdd={(o) => { onAdd(o); setOpen(false); }} />}
    </>
  );
}

function Pick({ orders, onClose, onAdd }: { orders: FreeOrder[]; onClose: () => void; onAdd: (o: FreeOrder[]) => void }) {
  const files = useApi("demand", api.demand), table = useTable();
  const list = [...(files.data ?? [])].sort((a, b) => b.received.localeCompare(a.received));
  const [id, setId] = useState<string | null>(null), now = id ?? list[0]?.id ?? null;
  const [picked, setPicked] = useState<string[]>([]), [role, setRole] = useState(orders.some((o) => o.role === "whole") ? "fill" : "whole");
  const read = useApi(now ? `prev:${now}:` : null, () => api.demandPreview(now!));
  const has = new Set(orders.map(orderKey)), key = (l: OrderLine) => `${orderKey(l)}|${l.so}`;
  const lines = (read.data?.lines ?? []).filter((l) => weekOrder(l, "fill")).sort((a, b) => (a.oven_days[0] ?? "9").localeCompare(b.oven_days[0] ?? "9"));      // the nearest oven day first, balances last
  const rows = lines.filter((l) => !has.has(orderKey(l)));
  const chosen = rows.filter((l) => picked.includes(key(l)));
  const columns: Column<OrderLine>[] = [
    { id: "pick", header: "Take", width: 80, sortable: false, filterable: false, value: (l) => (picked.includes(key(l)) ? "Yes" : "No"), cell: (l) => <input type="checkbox" checked={picked.includes(key(l))} aria-label={`Take ${l.model} ${l.mo}`}
      onChange={() => setPicked(picked.includes(key(l)) ? picked.filter((x) => x !== key(l)) : [...picked, key(l)])} /> },
    { id: "model", header: "Model", width: 160, value: (l) => l.model, cell: (l) => <b>{l.model}</b> },
    { id: "mo", header: "MO", width: 160, value: (l) => l.mo || l.so, cell: (l) => l.mo || l.so || "—" },
    { id: "units", header: "Units open", width: 170, value: (l) => unitsOf(weekOrder(l, "fill")!) },
    { id: "due", header: "Oven day", width: 120, value: (l) => l.oven_days[0] ?? "", cell: (l) => (l.oven_days[0] ? isoDay(l.oven_days[0]) : l.balance ? "Balance" : "—") },
  ];
  return (
    <Dialog open wide onClose={onClose} title="Which orders of the week?" actions={<>
      <Button onClick={onClose}>Cancel</Button>
      <Button variant="main" disabled={!chosen.length} onClick={() => onAdd(chosen.map((l) => weekOrder(l, role as FreeOrder["role"])!))}>Add {chosen.length} order{chosen.length === 1 ? "" : "s"}</Button>
    </>}>
      <div className="hd-stack">
        <div className="pg-form">
          <div className="pg-model"><Field label="Week"><Combobox label="Week" placeholder={files.data ? "No file yet: upload it on New plan" : "Reading the files"} disabled={!list.length} value={now} onChange={(v) => { setId(v); setPicked([]); }} options={list.map((f) => ({ value: f.id, label: `${fileLabel(f.name)} · ${cameText(f.received)}` }))} /></Field></div>
          <Segmented label="They go in as" value={role} options={ROLES} onChange={setRole} />
          {rows.length > 0 && <Button variant="quiet" onClick={() => setPicked(chosen.length === rows.length ? [] : rows.map(key))}>{chosen.length === rows.length ? "Take none" : "Take all"}</Button>}
        </div>
        {(files.error || read.error) && <Failed title="The week could not be read" onRetry={files.error ? files.reload : read.reload}>{files.error || read.error}</Failed>}
        {read.data && !read.data.ok && <Notice tone="danger">{read.data.errors.join("; ")}</Notice>}
        {now && !read.data && !read.error && <Loading rows={5} label="Reading the week" />}
        {read.data?.ok && (rows.length ? <DataTable name="week-orders" {...table} label="Orders of the week" noun={{ one: "order", other: "orders" }} rows={rows} columns={columns} rowKey={key} phone="cards" zoom={false} />
          : <p className="hd-muted">{lines.length ? "Every open order of this week stands in the list already." : "This file has no open order."}</p>)}
      </div>
    </Dialog>
  );
}
