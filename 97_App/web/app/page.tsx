"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { CirclePlus, FilterX, RefreshCw, Route, Shapes } from "lucide-react";
import { Beside, Button, Combobox, DataTable, Empty, Facts, Failed, IconButton, Loading, Notice, PageBar, PageHead, SearchInput, SidePanel, Status, emptyState, type Column, type TableState } from "hadi-ui";
import { Page } from "hadi-ui/templates";
import { useFrame } from "@/components/frame/actions";
import { DeletePlan } from "@/components/pages/DeletePlan";
import { SheetsPerDay, SetsPerDay } from "@/components/pages/PerDay";
import { exportAs, LinkButton, Release, RELEASE } from "@/components/pages/bits";
import { Decide } from "@/components/pages/plans/Decide";
import { api, urls, type PlanListItem } from "@/lib/api";
import { bytes, fromEpoch, isoMinute, num, pct, planHref, planLabel, releaseState } from "@/lib/format";
import { dayStats, planKpis } from "@/lib/plan";
import { useApi, usePoll } from "@/lib/useApi";

// Plans: first what wants a decision (Decide), then every plan. A plan's name opens its figures beside the list, Open opens
// the plan itself.

const SOURCE = [{ value: "app", label: "From the app" }, { value: "other", label: "Library" }];
type Rel = keyof typeof RELEASE;

export default function Plans() {
  const { round } = useFrame();
  const plans = useApi("plans", api.plans);
  const runs = useApi("runs", api.runStatus);
  const [src, setSrc] = useState<string | null>(null);
  const [rel, setRel] = useState<string | null>(null);
  const [query, setQuery] = useState("");
  const [open, setOpen] = useState<string | null>(null);
  const [shown, setShown] = useState<string[]>([]);
  const [table, setTable] = useState<TableState>({ ...emptyState, sort: [{ id: "mtime", desc: true }] });
  const [look, setLook] = useState(0);                       // Refresh reads what the cards and the panel show again too
  const clear = () => { setSrc(null); setRel(null); setQuery(""); };
  // A build that ends brings its plan into the list by itself: the builds are asked often while one runs, else now and then,
  // so one started in another tab shows up too.
  const busy = !!runs.data && (runs.data.running || runs.data.runs.some((r) => r.status === "running"));
  usePoll(runs.reload, busy ? 4000 : 20000, !!runs.data);
  const was = useRef(busy), reload = plans.reload;
  useEffect(() => { if (was.current && !busy) reload(); was.current = busy; }, [busy, reload]);

  const matches = useMemo(() => {
    const term = query.trim().toLowerCase();
    return (plans.data ?? []).filter((p) => (!src || (src === "app") === p.app_run) && [p.name, planLabel(p.name), p.folder].some((v) => v.toLowerCase().includes(term)));
  }, [plans.data, src, query]);
  const count = (r: Rel) => matches.filter((p) => releaseState(p.check) === r).length;
  const rows = rel ? matches.filter((p) => releaseState(p.check) === rel) : matches;
  const row = rows.find((p) => p.path === open);
  const on = [src, rel, query.trim()].filter(Boolean).length;
  const refresh = () => { plans.reload(); runs.reload(); setLook((n) => n + 1); };

  const columns: Column<PlanListItem>[] = [
    { id: "name", header: "Plan", pinned: true, width: 300, value: (r) => planLabel(r.name), cell: (r) => <b>{planLabel(r.name)}</b> },
    { id: "folder", header: "Folder", width: 300, value: (r) => r.folder },
    { id: "src", header: "Source", width: 110, value: (r) => (r.app_run ? "App" : "Library") },
    { id: "release", header: "Release check", width: 180, value: (r) => RELEASE[releaseState(r.check)], cell: (r) => <Release check={r.check} /> },
    { id: "mtime", header: "Last modified", kind: "date", width: 160, value: (r) => isoMinute(r.mtime), cell: (r) => fromEpoch(r.mtime) },
    { id: "size", header: "Size", kind: "number", width: 90, value: (r) => r.size, cell: (r) => bytes(r.size) },
    { id: "del", header: "Open or delete", width: 150, sortable: false, filterable: false, value: () => "", cell: (r) => <span className="hd-row"><LinkButton quiet href={planHref(r.path)} title={`Open ${planLabel(r.name)}`}>Open</LinkButton><Delete p={r} onDone={plans.reload} /></span> },
  ];
  // the file people know: its columns as they were, the folder is not among them
  const save = exportAs("plans", columns.filter((c) => c.id !== "folder"), {
    src: (r) => (r.app_run ? "app" : "library"), release: (r) => r.check.verdict ?? "", mtime: (r) => r.mtime,
  });

  return (
    <Page>
      <PageHead title="Plans" />
      <PageBar label="Plans: search and filters" on={on}
        filters={<>
          <SearchInput label="Find a plan or folder" placeholder="Plan or folder" value={query} onChange={setQuery} />
          <Combobox look="filter" steady label="Source" all="All sources" value={src} onChange={setSrc} options={SOURCE} />
          <Combobox look="filter" steady label="Release check" all="All checks" value={rel} onChange={setRel} options={(Object.keys(RELEASE) as Rel[]).map((r) => ({ value: r, label: RELEASE[r], count: count(r) }))} />
          {on > 0 && <Button variant="quiet" icon={<FilterX />} onClick={clear}>Clear all</Button>}
        </>}
        actions={<>
          <IconButton label="Refresh" icon={<RefreshCw />} busy={plans.loading} onClick={refresh} />
          <IconButton label="Weekly round: demand, check, accept, nest, actual cuts" icon={<Route />} onClick={round} />
          <LinkButton href="/free-nest/" icon={<Shapes />} title="Nest any parts and quantities, get the DXF files, no plan">Free nesting</LinkButton>
          <LinkButton main href="/new/" icon={<CirclePlus />}>New plan</LinkButton>
        </>} />
      {plans.data && plans.data.length > 0 && <Decide key={look} plans={plans.data} runs={runs} />}
      {plans.error && !!plans.data?.length && <Notice tone="warning" action={<Button onClick={plans.reload}>Try again</Button>}>The plans could not be read again, so this list may be out of date: {plans.error}</Notice>}
      {plans.data?.length === 0 && !plans.error ? (
        <Empty title="No plans yet" action={<LinkButton main href="/new/" icon={<CirclePlus />}>New plan</LinkButton>}>Build the first plan from the week&apos;s plan.</Empty>
      ) : (
        <Beside name="plans" width={460} panel={row && (
          <SidePanel panelKey={row.path} title={planLabel(row.name)} sub={row.folder} full={planHref(row.path)} onClose={() => setOpen(null)}
            steps={{ keys: shown, now: row.path, onGo: setOpen }}
            actions={<><LinkButton main href={planHref(row.path)}>Open the plan</LinkButton><LinkButton download href={urls.download(row.path)}>Excel</LinkButton><Delete key={row.path} p={row} word onDone={() => { setOpen(null); plans.reload(); }} /></>}>
            <Summary key={`${row.path}:${row.mtime}:${look}`} p={row} />
          </SidePanel>
        )}>
          <DataTable name="plans-list" label="Plans" noun={{ one: "plan", other: "plans" }} rows={rows} columns={columns} rowKey={(r) => r.path} phone="cards" pageSize={50}
            state={table} onState={setTable} onShown={setShown} openKey={open} onOpen={(r) => setOpen(r.path)} onExport={save}
            loading={!plans.data && plans.loading} busy={!!plans.data && plans.loading}
            error={plans.error && !plans.data?.length ? { title: "The plans could not be read", body: plans.error, onRetry: plans.reload } : undefined}
            empty={<Empty title="No matching plans" action={<Button icon={<FilterX />} onClick={clear}>Clear all</Button>} />} />
        </Beside>
      )}
    </Page>
  );
}

const Delete = ({ p, word, onDone }: { p: PlanListItem; word?: boolean; onDone: () => void }) => (
  <DeletePlan word={word} what={planLabel(p.name)} detail={<>Plan file in <b>{p.folder}</b>, with its release check and flags (the whole folder when it holds no other plan).</>}
    check={() => api.deletePlanCheck(p.path)} onDelete={() => api.deletePlan(p.path)} onDone={onDone} />
);

/** A plan's figures and its days, beside the list. */
function Summary({ p }: { p: PlanListItem }) {
  const plan = useApi(`plan:${p.path}`, () => api.plan(p.path));
  const nest = useApi(`nest:${p.path}`, () => api.nesting(p.path));
  if (plan.error) return <Failed title="The plan could not be read" onRetry={plan.reload}>{plan.error}</Failed>;
  if (!plan.data) return <Loading rows={8} label="Reading the plan" />;
  const k = planKpis(plan.data), days = plan.data.days, stats = dayStats(plan.data);
  const total = nest.data?.available ? nest.data.total : null;
  const use = total?.util_issued_pct;
  return (
    <div className="hd-stack">
      <Facts items={[
        { label: "Release check", value: <Release check={p.check} /> },
        { label: "Working days", value: days.length ? `${k.days}, ${days[0]} to ${days.at(-1)}` : k.days },
        { label: "Complete sets", value: num(k.sets) },
        { label: "Sheets to issue", value: `${num(k.issue)}, net ${num(k.net, 1)}` },
        { label: "Sheet use", value: use != null ? `${pct(use)} from the nesting, drawn ${pct(total!.util_drawn_pct)}` : `${pct(k.use)}, net of issued` },
        { label: "Models", value: `${k.models}, in ${num(k.lines)} cutting lines` },
        ...(nest.error ? [{ label: "Nesting", value: <Status tone="unknown">Could not be read</Status> }] : []),
      ]} />
      <SheetsPerDay stats={stats} height={170} />
      <SetsPerDay stats={stats} height={150} />
    </div>
  );
}
