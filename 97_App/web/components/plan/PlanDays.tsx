"use client";

import { useMemo, useState } from "react";
import { CheckCheck, FileSpreadsheet, Flame, Layers, Loader2, Ruler, Search, Wind } from "lucide-react";
import { ASSY, downloadFile, urls, type BodorRow, type FinRow, type Plan, type ProfileRow } from "@/lib/api";
import { num, planLabel, shortMo } from "@/lib/format";
import { ASSY_NAME, dayStats, splitDay } from "@/lib/plan";
import { DataGrid, TableEmpty, TableFrame, type Col } from "@/components/DataTable";
import { Kpi, KpiStrip, Ltr, SectionCard } from "@/components/primitives";
import { Badge } from "@/components/Badge";
import { useToast } from "@/components/Toast";
import { DayChips } from "@/components/plan/DayChips";

export function PlanDays({ plan, day, onDay }: { plan: Plan; day: string; onDay: (d: string) => void }) {
  const [model, setModel] = useState("");
  const [busy, setBusy] = useState(false);
  const toast = useToast();
  const stats = useMemo(() => dayStats(plan, model), [plan, model]);
  const st = stats.find((s) => s.day === day);

  const dayXl = async () => {
    setBusy(true);
    try {
      await downloadFile(urls.dayExcel(plan.path, day), `${planLabel(plan.name)}_${day.replace(" ", "_")}.xlsx`);
      toast(`${day} sheet downloaded`);
    } catch (e) { toast((e as Error).message, true); }
    setBusy(false);
  };

  return (
    <div className="space-y-4">
      <div className="card p-3 flex flex-wrap items-center gap-3">
        <DayChips days={plan.days} value={day} onChange={onDay} sub={(d) => { const s = stats.find((x) => x.day === d); return s ? `${s.sets} set · ${num(s.issue)} sh` : ""; }} />
        <div className="ms-auto flex flex-wrap items-center gap-2">
          <label className="flex items-center gap-2">
            <span className="filter-label">Model</span>
            <select className="ctl ltr" value={model} onChange={(e) => setModel(e.target.value)}>
              <option value="">All models</option>
              {plan.models.map((m) => <option key={m} value={m}>{m}</option>)}
            </select>
          </label>
          {plan.day_excel && (
            <button type="button" className="btn btn-secondary" onClick={dayXl} disabled={busy} title="Excel for this day only (takes a moment)">
              {busy ? <Loader2 size={15} className="animate-spin" aria-hidden /> : <FileSpreadsheet size={15} className="text-ok-fg" aria-hidden />}
              {busy ? "Preparing the day sheet…" : "Excel for this day only"}
            </button>
          )}
        </div>
      </div>

      {st && (
        <KpiStrip tight label={`Figures for ${day}`}>
          <Kpi label="Day" value={<Ltr>{day}</Ltr>} />
          <Kpi label="Complete sets" value={st.sets} />
          {ASSY.map((a) => <Kpi key={a} label={<><Ltr>{a}</Ltr> {ASSY_NAME[a]}</>} value={st[a]} />)}
          <Kpi label="Sheets to issue" value={num(st.issue)} sub={`Net ${num(st.net, 1)}`} />
        </KpiStrip>
      )}

      <div className="grid gap-4 xl:grid-cols-2">
        <FinishedToday plan={plan} day={day} model={model} />
        <IssueTable plan={plan} day={day} />
      </div>

      <BodorParts rows={plan.bodor.filter((r) => r.Day === day && (!model || r["Model (BOM)"] === model))} day={day} />
      <ProfilesTable rows={plan.profiles.filter((r) => r.Day === day && (!model || r["Model (BOM)"] === model))} day={day} />
      <FinsTable rows={plan.fins.filter((r) => r.Day === day && (!model || r["Model (BOM)"] === model))} day={day} />
    </div>
  );
}

function FinishedToday({ plan, day, model }: { plan: Plan; day: string; model: string }) {
  const fin = plan.finished.filter((r) => r.day === day && (!model || r.model === model));
  const tot = { sets: 0, TN: 0, CB: 0, TC: 0, CF: 0 };
  for (const r of fin) { tot.sets += r.sets; for (const a of ASSY) tot[a] += r[a]; }
  return (
    <SectionCard icon={CheckCheck} title="Finished today" description="Complete sets + units of each assembly" padded={false}>
      <TableFrame maxHeight="420px" className="!rounded-none !border-x-0 !border-b-0 !shadow-none">
        <table aria-label="Finished today">
          <thead>
            <tr>
              <th className="start">Model (BOM)</th>
              <th>Sets</th>
              {ASSY.map((a) => <th key={a} className={`assy-${a}`} title={ASSY_NAME[a]}>{a}</th>)}
            </tr>
          </thead>
          <tbody>
            {fin.map((r) => (
              <tr key={r.model}>
                <td className="start code font-semibold">{r.model}</td>
                <td className="tabnum font-bold">{r.sets || <span className="cell-dim">—</span>}</td>
                {ASSY.map((a) => <td key={a} className="tabnum">{r[a] || <span className="cell-dim">—</span>}</td>)}
              </tr>
            ))}
            {fin.length === 0 && <tr><td colSpan={6} className="p-0"><TableEmpty title="Nothing finishes on this day" /></td></tr>}
          </tbody>
          {fin.length > 0 && (
            <tfoot><tr><td className="start">Total</td><td className="tabnum">{tot.sets}</td>{ASSY.map((a) => <td key={a} className="tabnum">{tot[a]}</td>)}</tr></tfoot>
          )}
        </table>
      </TableFrame>
    </SectionCard>
  );
}

function IssueTable({ plan, day }: { plan: Plan; day: string }) {
  const rows = plan.issue[day] ?? [];
  const body = rows.filter((r) => r.machine !== "Total");
  const tot = rows.find((r) => r.machine === "Total");
  return (
    <SectionCard icon={Layers} title="Sheets to issue" description="Bodor, from the All view of the day sheet" padded={false}>
      <TableFrame maxHeight="420px" className="!rounded-none !border-x-0 !border-b-0 !shadow-none">
        <table aria-label="Sheets to issue">
          <thead><tr><th className="start">Machine</th><th>Material</th><th>Thk mm</th><th>Sheet size</th><th>Issue</th><th>Net</th></tr></thead>
          <tbody>
            {body.map((r, i) => (
              <tr key={i}>
                <td className="start font-semibold">{r.machine}</td>
                <td>{r.material}</td>
                <td className="tabnum">{r.thk}</td>
                <td className="code">{r.size}</td>
                <td className="tabnum font-bold">{num(r.issue)}</td>
                <td className="tabnum text-muted">{num(r.net)}</td>
              </tr>
            ))}
            {body.length === 0 && <tr><td colSpan={6} className="p-0"><TableEmpty title="No sheets on this day" /></td></tr>}
          </tbody>
          {tot && <tfoot><tr><td className="start" colSpan={4}>Total</td><td className="tabnum">{num(tot.issue)}</td><td className="tabnum">{num(tot.net)}</td></tr></tfoot>}
        </table>
      </TableFrame>
    </SectionCard>
  );
}

function BodorParts({ rows, day }: { rows: BodorRow[]; day: string }) {
  const [q, setQ] = useState("");
  const groups = useMemo(() => {
    const needle = q.trim().toLowerCase();
    const m = new Map<string, BodorRow[]>();
    for (const r of rows) {
      if (needle && !Object.values(r).some((v) => String(v ?? "").toLowerCase().includes(needle))) continue;
      const k = `${r.Machine} · ${r.Material} ${r["Thk (mm)"]} mm · ${r["Sheet size"]}`;
      if (!m.has(k)) m.set(k, []);
      m.get(k)!.push(r);
    }
    return [...m.entries()];
  }, [rows, q]);
  const shownCount = groups.reduce((a, [, g]) => a + g.length, 0);
  return (
    <SectionCard
      icon={Flame} title={<>Bodor parts <span className="text-muted font-medium">· <Ltr>{day}</Ltr></span></>}
      description="Grouped by machine, material, thickness and sheet size"
      end={<>
        <Badge tone="neutral"><span className="ltr tabnum">{shownCount}{shownCount !== rows.length ? ` / ${rows.length}` : ""}</span>&nbsp;lines</Badge>
        <label className="search-box"><Search size={14} aria-hidden /><input type="search" className="ctl w-60" placeholder="Search: model, part, MO…" value={q} onChange={(e) => setQ(e.target.value)} aria-label="Search Bodor parts" /></label>
      </>}
      padded={false}
    >
      <TableFrame maxHeight="560px" className="!rounded-none !border-x-0 !border-b-0 !shadow-none" dense>
        <table aria-label="Bodor parts">
          <thead>
            <tr><th className="start">Model (BOM)</th><th>MO</th><th>Assy</th><th className="start">Part</th><th>Size mm</th><th>Units</th><th>Qty</th><th>Sheets</th><th className="start">Note</th></tr>
          </thead>
          {groups.map(([k, g]) => {
            const sub = g.reduce((a, r) => a + (r.Sheets ?? 0), 0);
            return (
              <tbody key={k}>
                <tr className="band"><td colSpan={9}><span className="inline-flex items-center gap-2"><Layers size={13} aria-hidden />{k}<Badge tone="info">{g.length}</Badge></span></td></tr>
                {g.map((r, i) => (
                  <tr key={i}>
                    <td className="start code">{r["Model (BOM)"]}</td>
                    <td className="code text-xs">{shortMo(r.MO)}</td>
                    <td><Badge className={`assy-${r.Assy} !text-foreground`}>{r.Assy}</Badge></td>
                    <td className="start max-w-[28rem]">{r.Part}</td>
                    <td className="code">{r["Part size (mm)"]}</td>
                    <td className="tabnum">{r.Units ?? ""}</td>
                    <td className="tabnum font-semibold">{r["Qty (pcs)"] ?? ""}</td>
                    <td className="tabnum">{num(r.Sheets)}</td>
                    <td className="start text-xs text-muted max-w-[22rem]">{rowNote(r)}</td>
                  </tr>
                ))}
                <tr className="subtotal"><td colSpan={7} className="start">Subtotal sheets</td><td className="tabnum">{num(sub)}</td><td /></tr>
              </tbody>
            );
          })}
          {groups.length === 0 && <tbody><tr><td colSpan={9} className="p-0"><TableEmpty filtered={!!q} title={q ? "No parts match this search" : "No Bodor parts on this day"} /></td></tr></tbody>}
        </table>
      </TableFrame>
    </SectionCard>
  );
}

/** A row's note, led by its pieces cut already (ADR 0071: the row's Qty is what is left to cut). */
const rowNote = (r: { Note: string | null; "Cut already (pcs)"?: number }): string =>
  [r["Cut already (pcs)"] ? `${r["Cut already (pcs)"]} pcs cut already` : "", r.Note ?? ""].filter(Boolean).join(" · ");

function ProfilesTable({ rows, day }: { rows: ProfileRow[]; day: string }) {
  const cols: Col<ProfileRow>[] = [
    { key: "Machine", label: "Machine" },
    { key: "Model (BOM)", label: "Model (BOM)", className: "code" },
    { key: "MO", label: "MO", value: (r) => shortMo(r.MO), className: "code text-xs" },
    { key: "Assy", label: "Assy" },
    { key: "Part", label: "Part", start: true },
    { key: "Size", label: "Size", className: "code" },
    { key: "Units", label: "Units", num: true },
    { key: "Qty (pcs)", label: "Qty", num: true },
    { key: "Note", label: "Note", value: rowNote, start: true, className: "text-xs text-muted max-w-[26rem]" },
  ];
  if (!rows.length) return null;
  return (
    <SectionCard icon={Ruler} title={<>Hegstar / saw <span className="text-muted font-medium">· {rows.length}</span></>} description="Profiles (angles, flat bars)">
      <DataGrid rows={rows} columns={cols} rowKey={(_, i) => String(i)} exportName={`hegstar_${day.replace(" ", "_")}`} maxHeight="420px" dense label="Hegstar" />
    </SectionCard>
  );
}

function FinsTable({ rows, day }: { rows: FinRow[]; day: string }) {
  const cols: Col<FinRow>[] = [
    { key: "Model (BOM)", label: "Model (BOM)", className: "code" },
    { key: "MO", label: "MO", value: (r) => shortMo(r.MO), className: "code text-xs" },
    { key: "Assy", label: "Assy" },
    { key: "Part", label: "Part", start: true },
    { key: "Size", label: "Size", className: "code" },
    { key: "Units", label: "Units", num: true },
    { key: "Panels", label: "Panels", num: true },
  ];
  if (!rows.length) return null;
  const s = splitDay(day);
  return (
    <SectionCard icon={Wind} title={<>Fin machine <span className="text-muted font-medium">· {rows.length}</span></>} description={`Fin machine — ${s.wd} ${s.date}`}>
      <DataGrid rows={rows} columns={cols} rowKey={(_, i) => String(i)} exportName={`fins_${day.replace(" ", "_")}`} maxHeight="360px" dense search={false} filters={false} label="Fins" />
    </SectionCard>
  );
}
