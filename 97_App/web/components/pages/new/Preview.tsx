"use client";

import { useMemo } from "react";
import { DataTable, Failed, Figure, Figures, Loading, Section, type Column } from "hadi-ui";
import { api, type Plan, type RunRow } from "@/lib/api";
import { num, releaseState } from "@/lib/format";
import { planKpis } from "@/lib/plan";
import { useApi } from "@/lib/useApi";
import { RELEASE, useTable } from "../bits";
import { CapacityFirst, useCapacity } from "../plan/Capacity";

interface Row { key: string; material: string; thk: number; days: Record<string, number>; all: number }

/** The sheets to issue of each day and thickness (material + mm; sheet sizes added together). */
function pivot(p: Plan) {
  const rows = new Map<string, Row>(), some = new Set<string>();
  for (const d of p.days) {
    for (const r of p.issue[d] ?? []) {
      if (r.machine === "Total" || !r.issue) continue;
      const material = r.material ?? "", thk = r.thk ?? 0, key = `${thk}|${material}`;
      const row = rows.get(key) ?? { key, material, thk, days: {}, all: 0 };
      row.days[d] = (row.days[d] ?? 0) + r.issue; row.all += r.issue;
      rows.set(key, row); some.add(d);
    }
  }
  return { rows: [...rows.values()].sort((a, b) => a.thk - b.thk || a.material.localeCompare(b.material)), days: p.days.filter((d) => some.has(d)) };
}

/** What the inputs give (Beda 03-12, two steps): the plan built by the scheduler on Build, without nesting. The sheets are the
 *  plan's own count before nesting. */
export function Preview({ run, path }: { run: RunRow; path: string }) {
  const plan = useApi(`plan:${path}`, () => api.plan(path));
  const cap = useCapacity(path);
  const table = useTable();
  const p = plan.data;
  const { rows, days } = useMemo(() => (p ? pivot(p) : { rows: [], days: [] }), [p]);
  if (plan.error && !p) return <Section title="Preview"><Failed title="The preview's plan could not be read" onRetry={plan.reload}>{plan.error}</Failed></Section>;
  if (!p) return <Section title="Preview"><Loading rows={8} label="Reading the plan" /></Section>;
  const k = planKpis(p), check = { ...p.check, verdict: p.check.verdict ?? run.release }, state = releaseState(check);
  const columns: Column<Row>[] = [
    { id: "thk", header: "Thickness", pinned: true, width: 138, value: (r) => r.thk, total: () => "Total", cell: (r) => <><b>{num(r.thk, 1)} mm</b> <span className="hd-muted">{r.material}</span></> },
    ...days.map((d): Column<Row> => ({ id: d, header: d, kind: "number", width: 73, value: (r) => r.days[d] ?? 0, cell: (r) => (r.days[d] ? num(r.days[d]) : <span className="hd-muted" aria-hidden>·</span>), total: "sum" })),
    { id: "all", header: "Total", kind: "number", width: 74, value: (r) => r.all, cell: (r) => <b>{num(r.all)}</b>, total: "sum" },
  ];
  return (
    <Section title="Preview" note="Built from these inputs, before nesting">
      <div className="hd-stack">
        <Figures label="Preview figures">
          <Figure value={num(k.issue)} label="Sheets to issue" note={`Net ${num(k.net, 1)}`} />
          <Figure value={num(k.sets)} label="Complete sets" />
          <Figure value={num(k.days)} label="Days" />
          <Figure value={check.total ? `${check.passed} of ${check.total}` : "—"} label="Release check" tone={state === "ok" ? "success" : state === "blocked" ? "danger" : undefined} note={RELEASE[state]} />
        </Figures>
        <CapacityFirst cap={cap} />
        <DataTable {...table} label="Sheets to issue of each day and thickness" noun={{ one: "thickness", other: "thicknesses" }} rows={rows} columns={columns} rowKey={(r) => r.key} zoom={false}
          empty={<p className="hd-muted">No sheet is issued in this plan.</p>} />
      </div>
    </Section>
  );
}
