"use client";

import { Fold } from "hadi-ui";
import { Code } from "@/components/pages/bits";
import { api } from "@/lib/api";
import { pct } from "@/lib/format";
import { useApi } from "@/lib/useApi";

/** The operator's own programs of the models of these trials, in their thicknesses. */
export function Operators({ ids }: { ids: string[] }) {
  const all = useApi(`operator:${ids.join()}`, () => Promise.all(ids.map((id) => api.freeOperator(id))).then((r) =>
    [...new Map(r.flatMap((x) => x.programs).map((p) => [`${p.model}|${p.file}|${p.thickness}|${p.sheet}`, p])).values()]));
  const op = all.data ?? [];
  if (all.error) return <p className="hd-muted">The operator&apos;s own programs could not be read: {all.error}</p>;
  if (!op.length) return null;
  return (
    <Fold title="The operator's own programs of these models" count={op.length}>
      <ul className="pg-list">{op.map((p) => <li key={`${p.model}|${p.file}|${p.thickness}|${p.sheet}`}><Code>{p.model} · {p.thickness}mm {p.material} · {p.sheet} · ×{p.runs} · {p.pieces} pieces · {pct(p.utilisation * 100, 1)}</Code></li>)}</ul>
      <p className="hd-muted">For how many units each was made is not known, so only the sheet use can be compared.</p>
    </Fold>
  );
}
