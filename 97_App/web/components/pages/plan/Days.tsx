"use client";

import { useMemo, useState, type ReactNode } from "react";
import { FileSpreadsheet } from "lucide-react";
import { Beside, Button, Combobox, Empty, Facts, SearchInput, Section, Segmented, SidePanel, Status, type Column, useMedia } from "hadi-ui";
import { ASSY, downloadFile, urls, type BodorRow, type FinishedRow, type FinRow, type IssueRow, type Plan, type ProfileRow } from "@/lib/api";
import { fileDay, num, planLabel, shortMo } from "@/lib/format";
import { ASSY_NAME, dayStats, type DayStat } from "@/lib/plan";
import { useToast } from "@/components/Toast";
import { exportAs, useTable, Table } from "../bits";
import { DayPicker } from "../DayPicker";
import { Assembly, BigFigure, Part as PagePart, signOf } from "../PartSign";

// One day of the plan: its figures, then one list at a time (what the lasers cut, what is finished, the sheets to issue, the
// profiles, the fins). A laser part opens beside its list with everything on its row and its other days in this plan.

type List = "parts" | "finished" | "sheets" | "profiles" | "fins";

export function Days({ plan, day, onDay }: { plan: Plan; day: string; onDay: (d: string) => void }) {
  const [model, setModel] = useState<string | null>(null);
  const [list, setList] = useState<List>("parts");
  const [query, setQuery] = useState("");      // of the laser parts and of the profiles: it stays from day to day and from list to list
  const tables = { parts: useTable(), profiles: useTable(), fins: useTable() };      // their order and filters stay the same way
  const [busy, setBusy] = useState(false);
  const toast = useToast();
  const stats = useMemo(() => dayStats(plan, model ?? ""), [plan, model]);
  const st = stats.find((s) => s.day === day);
  const parts = useMemo(() => numbered(plan.bodor), [plan.bodor]);
  const today = useMemo(() => {
    const of = <T extends { Day: string; "Model (BOM)": string }>(rows: T[]) => rows.filter((r) => r.Day === day && (!model || r["Model (BOM)"] === model));
    return { parts: of(parts), profiles: numbered(of(plan.profiles)), fins: numbered(of(plan.fins)),
      finished: plan.finished.filter((r) => r.day === day && (!model || r.model === model)), sheets: plan.issue[day] ?? [] };
  }, [plan, parts, day, model]);

  if (!day) return <Empty title="No days in this plan" />;
  const dayExcel = async () => {
    setBusy(true);
    try {
      await downloadFile(urls.dayExcel(plan.path, day), `${planLabel(plan.name)}_${fileDay(day)}.xlsx`);
      toast(`${day} sheet downloaded`);
    } catch (e) { toast((e as Error).message, true); }
    setBusy(false);
  };

  return (
    <PagePart sign="laser" title={`Cut on ${day}`}>
      <div className="hd-stack">
        {plan.days.length > 1 && <DayPicker days={plan.days} value={day} onChange={onDay} sub={(d) => { const s = stats.find((x) => x.day === d); return s ? `${s.sets} sets · ${num(s.issue)} sheets` : ""; }} />}
        {st && <DayFigures st={st} day={day} model={model} />}
        <div className="hd-row pg-lists">
          <Segmented label="What to list" value={list} onChange={(v) => setList(v as List)} options={[
            { value: "parts", label: `Laser parts (${today.parts.length})` },
            { value: "finished", label: "Finished" },
            { value: "sheets", label: "Sheets to issue" },
            { value: "profiles", label: `Hegstar / saw (${today.profiles.length})` },
            { value: "fins", label: `Fin machine (${today.fins.length})` },
          ]} />
          <Combobox look="filter" label="Model" all="All models" value={model} onChange={setModel} options={plan.models.map((m) => ({ value: m, label: m }))} />
          {plan.day_excel && <Button icon={<FileSpreadsheet />} busy={busy} onClick={dayExcel} title="Excel for this day only (takes a moment)">Excel for this day only</Button>}
        </div>
        {list === "parts" && <Parts rows={today.parts} all={parts} table={tables.parts} query={query} onQuery={setQuery} />}
        {list === "finished" && <Finished rows={today.finished} />}
        {list === "sheets" && <Sheets rows={today.sheets} model={model} />}
        {list === "profiles" && <Profiles rows={today.profiles} day={day} table={tables.profiles} query={query} onQuery={setQuery} />}
        {list === "fins" && <Fins rows={today.fins} day={day} table={tables.fins} />}
      </div>
    </PagePart>
  );
}

const DayFigures = ({ st, day, model }: { st: DayStat; day: string; model: string | null }) => (
  <ul className="pg-bigs" aria-label={`Figures for ${day}`}>
    <BigFigure value={st.sets} label="Complete sets" note={model ? "of this model" : undefined} />
    {ASSY.map((a) => <BigFigure key={a} hue={1} sign={signOf(a)} value={st[a]} label={`${ASSY_NAME[a]} (${a})`} />)}
    <BigFigure hue={3} sign="sheet" value={num(st.issue)} label="Sheets to issue" note={`Net ${num(st.net, 1)}${model ? ", all models" : ""}`} />
  </ul>
);

// ---------------------------------------------------------------- laser parts

/** Rows with nothing of their own to be told apart by get their place in the list. */
const numbered = <T,>(rows: T[]) => rows.map((r, n) => ({ ...r, n }));
const byNumber = (r: { n: number }) => String(r.n);
type Kept = { table: ReturnType<typeof useTable> };
type Asked = Kept & { query: string; onQuery: (v: string) => void };
type Part = BodorRow & { n: number };
const sheetOf = (r: BodorRow) => `${r.Machine} · ${r.Material} ${r["Thk (mm)"]} mm · ${r["Sheet size"]}`;
/** A row's note, led by its pieces cut already (ADR 0071: the row's quantity is what is left to cut). */
const noteOf = (r: { Note: string | null; "Cut already (pcs)"?: number }) =>
  [r["Cut already (pcs)"] ? `${r["Cut already (pcs)"]} pcs cut already` : "", r.Note ?? ""].filter(Boolean).join(" · ");
const PARTS: Column<Part>[] = [
  { id: "model", header: "Model (BOM)", pinned: true, width: 150, value: (r) => r["Model (BOM)"], cell: (r) => <b>{r["Model (BOM)"]}</b> },
  { id: "mo", header: "MO", width: 130, value: (r) => shortMo(r.MO) },
  { id: "assy", header: "Assembly", width: 115, value: (r) => r.Assy, cell: (r) => <Assembly of={r.Assy} /> },
  { id: "part", header: "Part", width: 290, value: (r) => r.Part },
  { id: "size", header: "Size (mm)", width: 130, value: (r) => r["Part size (mm)"] },
  { id: "units", header: "Units", kind: "number", width: 85, value: (r) => r.Units },
  { id: "qty", header: "Pieces", kind: "number", width: 90, value: (r) => r["Qty (pcs)"] },
  { id: "sheets", header: "Sheets", kind: "number", width: 95, value: (r) => r.Sheets, cell: (r) => num(r.Sheets), total: "sum" },
  { id: "note", header: "Note", width: 210, value: (r) => noteOf(r) || null },
];

function Parts({ rows, all, table, query, onQuery }: { rows: Part[]; all: Part[] } & Asked) {
  const [open, setOpen] = useState<string | null>(null);
  const [shown, setShown] = useState<string[]>([]);
  const found = useMemo(() => {
    const term = query.trim().toLowerCase();
    return term ? rows.filter((r) => Object.entries(r).some(([k, v]) => k !== "n" && String(v ?? "").toLowerCase().includes(term))) : rows;
  }, [rows, query]);
  const row = found.find((r) => String(r.n) === open);
  // a day has hundreds of lines: on a desk they scroll in a box of their own, on a phone the sheets start closed
  const desk = useMedia("(min-width: 1024px)");
  return (
    <Beside name="day-parts" width={420} panel={row && (
      <SidePanel panelKey={String(row.n)} title={row.Part} sub={row["Model (BOM)"]} onClose={() => setOpen(null)} steps={{ keys: shown, now: String(row.n), onGo: setOpen }}>
        <OnePart row={row} all={all} />
      </SidePanel>
    )}>
      <div className="pg-box"><Table name="day-parts" {...table} label="Laser parts" noun={{ one: "line", other: "lines" }} rows={found} all={rows} columns={PARTS} rowKey={byNumber} phone="cards" full fill={desk}
        toolbar={<SearchInput label="Search the laser parts" placeholder="Model, part, MO" value={query} onChange={onQuery} />}
        groupBy={{ key: sheetOf, narrowed: query.trim(), closed: () => !desk }} openKey={open} onOpen={(r) => setOpen(String(r.n))} onShown={setShown}
        none={rows.length ? undefined : "No laser parts on this day."} note="Under each machine, material, thickness and sheet size, with its sheets." /></div>
    </Beside>
  );
}

/** Two parts of a model may bear one name: its size and its plate say which it is. */
const SAME = ["Part", "Model (BOM)", "Assy", "Part size (mm)", "Thk (mm)", "Material"] as const;
/** All of a row, and the same part of the same model on the plan's days. */
function OnePart({ row, all }: { row: Part; all: Part[] }) {
  const days = all.filter((r) => SAME.every((k) => r[k] === row[k]));
  const facts: [string, ReactNode][] = [
    ["MO", shortMo(row.MO) || "—"], ["Assembly", `${ASSY_NAME[row.Assy] ?? row.Assy} (${row.Assy})`], ["Size", row["Part size (mm)"].length > 1 ? `${row["Part size (mm)"]} mm` : "—"],
    ["Sheet", `${row.Material} ${row["Thk (mm)"]} mm, ${row["Sheet size"]}`], ["Machine", row.Machine], ["Units", num(row.Units)], ["Pieces to cut", num(row["Qty (pcs)"])], ["Sheets", num(row.Sheets)],
    ...(row["Cut already (pcs)"] ? [["Cut already", <Status key="c" tone="info">{num(row["Cut already (pcs)"])} pieces</Status>] as [string, ReactNode]] : []),
    ...(row.Note ? [["Note", row.Note] as [string, ReactNode]] : []),
  ];
  return (
    <div className="hd-stack">
      <Facts items={facts.map(([label, value]) => ({ label, value }))} />
      <Section level={3} title="Its days in this plan">
        <Table label="Days of this part" noun={{ one: "line", other: "lines" }} rows={days} columns={PART_DAYS} rowKey={byNumber} zoom={false} />
      </Section>
    </div>
  );
}
const PART_DAYS: Column<Part>[] = [
  { id: "day", header: "Day", pinned: true, width: 110, value: (r) => r.Day },
  { id: "mo", header: "MO", width: 110, value: (r) => shortMo(r.MO) },
  { id: "qty", header: "Pieces", kind: "number", width: 85, value: (r) => r["Qty (pcs)"], total: "sum" },
];

// ---------------------------------------------------------------- the other lists

const FINISHED: Column<FinishedRow>[] = [
  { id: "model", header: "Model (BOM)", pinned: true, width: 190, value: (r) => r.model, cell: (r) => <b>{r.model}</b> },
  { id: "sets", header: "Complete sets", kind: "number", width: 140, value: (r) => r.sets, paleZero: true, total: "sum" },
  ...ASSY.map((a): Column<FinishedRow> => ({ id: a, header: `${ASSY_NAME[a]} (${a})`, kind: "number", width: 140, value: (r) => r[a], paleZero: true, total: "sum" })),
];
export const Finished = ({ rows }: { rows: FinishedRow[] }) => (
  <Table label="Finished" noun={{ one: "model", other: "models" }} rows={rows} columns={FINISHED} rowKey={(r) => r.model} phone="cards" none="Nothing finishes on this day." note="Complete sets, and the units of each assembly." />
);

type Sheet = IssueRow & { n: number };
function Sheets({ rows, model }: { rows: IssueRow[]; model: string | null }) {
  const body = numbered(rows.filter((r) => r.machine !== "Total")), total = rows.find((r) => r.machine === "Total");
  // the day sheet's own total, while every row is counted
  const foot = (of: "issue" | "net") => (left: Sheet[]) => num(total && left.length === body.length ? total[of] : left.reduce((a, r) => a + (r[of] ?? 0), 0));
  const columns: Column<Sheet>[] = [
    { id: "machine", header: "Machine", pinned: true, width: 190, value: (r) => r.machine, cell: (r) => <b>{r.machine}</b> },
    { id: "material", header: "Material", width: 160, value: (r) => r.material },
    { id: "thk", header: "Thickness (mm)", kind: "number", width: 140, value: (r) => r.thk },
    { id: "size", header: "Sheet size", width: 160, value: (r) => r.size },
    { id: "issue", header: "To issue", kind: "number", width: 120, value: (r) => r.issue, cell: (r) => <b>{num(r.issue)}</b>, total: foot("issue") },
    { id: "net", header: "Net", kind: "number", width: 120, value: (r) => r.net, cell: (r) => num(r.net), total: foot("net") },
  ];
  return <Table label="Sheets to issue" noun={{ one: "sheet", other: "sheets" }} rows={body} columns={columns} rowKey={byNumber} phone="cards" none="No sheets on this day."
    note={`From the day sheet, All view.${model ? " The sheets are of all models: a sheet is shared." : ""}`} />;
}

// the ids of these two are the headings of their files, as people know them
const PROFILES: Column<ProfileRow & { n: number }>[] = [
  { id: "Machine", header: "Machine", pinned: true, width: 130, value: (r) => r.Machine },
  { id: "Model (BOM)", header: "Model (BOM)", width: 150, value: (r) => r["Model (BOM)"], cell: (r) => <b>{r["Model (BOM)"]}</b> },
  { id: "MO", header: "MO", width: 130, value: (r) => shortMo(r.MO) },
  { id: "Assy", header: "Assembly", width: 115, value: (r) => r.Assy, cell: (r) => <Assembly of={r.Assy} /> },
  { id: "Part", header: "Part", width: 260, value: (r) => r.Part },
  { id: "Size", header: "Size", width: 150, value: (r) => r.Size },
  { id: "Units", header: "Units", kind: "number", width: 85, value: (r) => r.Units },
  { id: "Qty (pcs)", header: "Pieces", kind: "number", width: 90, value: (r) => r["Qty (pcs)"] },
  { id: "Note", header: "Note", width: 190, value: noteOf },
];
const FINS: Column<FinRow & { n: number }>[] = [
  { id: "Model (BOM)", header: "Model (BOM)", pinned: true, width: 160, value: (r) => r["Model (BOM)"], cell: (r) => <b>{r["Model (BOM)"]}</b> },
  { id: "MO", header: "MO", width: 140, value: (r) => shortMo(r.MO) },
  { id: "Assy", header: "Assembly", width: 115, value: (r) => r.Assy, cell: (r) => <Assembly of={r.Assy} /> },
  { id: "Part", header: "Part", width: 300, value: (r) => r.Part },
  { id: "Size", header: "Size", width: 170, value: (r) => r.Size },
  { id: "Units", header: "Units", kind: "number", width: 100, value: (r) => r.Units },
  { id: "Panels", header: "Panels", kind: "number", width: 100, value: (r) => r.Panels },
];

function Profiles({ rows, day, table, query, onQuery }: { rows: (ProfileRow & { n: number })[]; day: string } & Asked) {
  const found = useMemo(() => {
    const term = query.trim().toLowerCase();
    return rows.filter((r) => !term || PROFILES.some((c) => String(c.value(r) ?? "").toLowerCase().includes(term)));
  }, [rows, query]);
  return <Table name="day-profiles" {...table} label="Hegstar and saw" noun={{ one: "line", other: "lines" }} rows={found} all={rows} columns={PROFILES} rowKey={byNumber} phone="cards"
    toolbar={rows.length > 0 && <SearchInput label="Search the profiles" placeholder="Model, part, MO" value={query} onChange={onQuery} />}
    none={rows.length ? undefined : "No profiles (angles, flat bars) on this day."} onExport={exportAs(`hegstar_${fileDay(day)}`, PROFILES)} />;
}
function Fins({ rows, day, table }: { rows: (FinRow & { n: number })[]; day: string } & Kept) {
  return <Table name="day-fins" {...table} label="Fin machine" noun={{ one: "line", other: "lines" }} rows={rows} columns={FINS} rowKey={byNumber} phone="cards"
    none="No fins on this day." onExport={exportAs(`fins_${fileDay(day)}`, FINS)} />;
}
