"use client";

import { useState } from "react";
import { Plus, RectangleHorizontal, X } from "lucide-react";
import { Ltr, SectionCard } from "@/components/primitives";
import { useToast } from "@/components/Toast";
import { nestLab, type Overview } from "@/lib/nestLab";
import { byStock } from "@/lib/nestLabCalc";
import { errorText, Labeled } from "@/components/nestlab/parts";

/** The sheet sizes a trial may use. Those of the operator's own programs are there already; a person adds others. */
export function SheetsCard({ o, stocks, name, onChange }: { o: Overview; stocks: string[]; name: string; onChange: () => void }) {
  const all = [...new Set([...Object.keys(o.sheets), ...stocks])].sort(byStock);
  const [stock, setStock] = useState("");
  const [size, setSize] = useState("");
  const [busy, setBusy] = useState(false);
  const toast = useToast();
  const send = async (s: string, z: string, on: boolean) => {
    setBusy(true);
    try { await nestLab.decideSheet({ stock: s, size: z, on, by: name }); if (on) setSize(""); onChange(); } catch (e) { toast(errorText(e), true); }
    setBusy(false);
  };
  const m = o.profile.margins, same = new Set(Object.values(m)).size === 1;
  return (
    <SectionCard icon={RectangleHorizontal} title="Sheet sizes" description="From the operator's programs, and what you add">
      <ul className="divide-y">
        {all.map((s) => (
          <li key={s} className="py-2 flex flex-wrap items-center gap-x-4 gap-y-1.5">
            <Ltr className="font-semibold w-20">{s}</Ltr>
            <span className="flex flex-wrap gap-1.5">
              {(o.sheets[s] ?? []).map((z, i) => (o.added[s]?.includes(z)
                ? <button key={z} type="button" className="chip chip-on" disabled={busy || !name.trim()} title={name.trim() ? "Added here: take it away" : "Write your name above first"} aria-label={`Take ${z} away from ${s}`} onClick={() => void send(s, z, false)}><Ltr>{z}</Ltr><X size={12} aria-hidden /></button>
                : <span key={z} className="text-sm"><Ltr>{z}</Ltr>{i === 0 && (o.sheets[s] ?? []).length > 1 ? <span className="text-muted"> (usual)</span> : ""}</span>))}
              {!o.sheets[s]?.length && <span className="text-sm text-warn-fg">No size yet: this thickness cannot be laid</span>}
            </span>
          </li>
        ))}
      </ul>
      <form className="flex flex-wrap items-end gap-2 mt-3" onSubmit={(e) => { e.preventDefault(); void send(stock, size, true); }}>
        <Labeled label="Thickness"><select className="ctl" value={stock} onChange={(e) => setStock(e.target.value)}><option value="">Pick</option>{all.map((s) => <option key={s} value={s}>{s}</option>)}</select></Labeled>
        <Labeled label="Size (mm)"><input type="text" className="ctl w-32" placeholder="Length x width" value={size} onChange={(e) => setSize(e.target.value)} /></Labeled>
        <button type="submit" className="btn btn-secondary btn-sm" disabled={busy || !stock || !size.trim() || !name.trim()} title={name.trim() ? undefined : "Write your name above first"}><Plus size={13} aria-hidden />Add the size</button>
      </form>
      <p className="text-sm text-muted mt-3">
        Rules used: margin {same ? `${m.left} mm` : `${m.left} / ${m.right} / ${m.bottom} / ${m.top} mm (left, right, bottom, top)`}
        {o.least_margin !== null && <>, down to {o.least_margin} mm where a part needs it</>}; gap {o.profile.gap} mm; parts in holes {o.profile.holes.allowed ? "allowed" : "not allowed"}; common cut lines {o.profile.lines.allowed ? "allowed" : "not allowed"}.
        They come from the library and cannot be changed here.
      </p>
    </SectionCard>
  );
}
