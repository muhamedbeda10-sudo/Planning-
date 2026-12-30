"use client";

import { useState } from "react";
import { Plus, X } from "lucide-react";
import { Button, Field, Section, Select, TextInput } from "hadi-ui";
import { useToast } from "@/components/Toast";
import { nestLab, type Overview } from "@/lib/nestLab";
import { byStock } from "@/lib/nestLabCalc";
import { Code } from "../bits";
import { errorText, NAME_FIRST } from "./parts";

/** The sheet sizes a trial may use. Those of the operator's own programs are there already; a person adds others. */
export function SheetSizes({ o, stocks, name, onChange }: { o: Overview; stocks: string[]; name: string; onChange: () => void }) {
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
  const m = o.profile.margins, same = new Set(Object.values(m)).size === 1, named = !!name.trim();
  return (
    <Section title="Sheet sizes" note="From the operator's programs, and what you add">
      <div className="hd-stack">
        <ul className="pg-decide">
          {all.map((s) => {
            const sizes = o.sheets[s] ?? [];
            return (
              <li key={s}>
                <b className="pg-stock"><Code>{s}</Code></b>
                <span className="hd-row hd-grow">
                  {sizes.map((z, i) => (o.added[s]?.includes(z)
                    ? <Button key={z} icon={<X />} disabled={busy || !named} title={named ? "Added here: take it away" : NAME_FIRST} aria-label={`Take ${z} away from ${s}`} onClick={() => void send(s, z, false)}>{z}</Button>
                    : <span key={z}><Code>{z}</Code>{i === 0 && sizes.length > 1 && <span className="hd-muted"> (usual)</span>}</span>))}
                  {!sizes.length && <span data-tone="warning">No size yet: this thickness cannot be laid</span>}
                </span>
              </li>
            );
          })}
        </ul>
        <form className="pg-form" onSubmit={(e) => { e.preventDefault(); void send(stock, size, true); }}>
          <Field label="Thickness"><Select placeholder="Pick" value={stock} onChange={(e) => setStock(e.target.value)} options={all.map((s) => ({ value: s, label: s }))} /></Field>
          <div className="pg-model"><Field label="Size (mm)"><TextInput placeholder="Length x width" value={size} onChange={(e) => setSize(e.target.value)} /></Field></div>
          <Button type="submit" icon={<Plus />} disabled={busy || !stock || !size.trim() || !named} title={named ? undefined : NAME_FIRST}>Add the size</Button>
        </form>
        <p className="hd-muted">
          Rules used: margin {same ? `${m.left} mm` : `${m.left} / ${m.right} / ${m.bottom} / ${m.top} mm (left, right, bottom, top)`}
          {o.least_margin !== null && <>, down to {o.least_margin} mm where a part needs it</>}; gap {o.profile.gap} mm; parts in holes {o.profile.holes.allowed ? "allowed" : "not allowed"}; common cut lines {o.profile.lines.allowed ? "allowed" : "not allowed"}.
          They come from the library and cannot be changed here.
        </p>
      </div>
    </Section>
  );
}
