"use client";

import { ClipboardList, FolderKanban, Gauge, ShieldAlert } from "lucide-react";
import { Loading, LyingBars, Notice, Sign, Tile, Tiles } from "hadi-ui";
import { api, ASSY, type PendingActuals, type PlanListItem, type RunRow } from "@/lib/api";
import { num, pct, planLabel, releaseState } from "@/lib/format";
import { nestFigures } from "@/lib/nestFigures";
import { ASSY_NAME, dayStats, planHref, planKpis, unitsText, weekOf } from "@/lib/plan";
import { useApi } from "@/lib/useApi";
import { LinkButton } from "../bits";

// What wants a decision when the planner opens, one card each, the most pressing first, and none where there is nothing to
// decide: an accepted plan whose actual cuts are not in (it holds the next plan back), then the newest plan of the app that can
// be accepted now, or is blocked by its release check, with what speaks for and against it. The cards read the plans
// themselves: a filter of the list under them does not change them.

const sheetsOf = (p: Parameters<typeof dayStats>[0]) => dayStats(p).map((s) => ({ label: s.day, value: s.issue }));

export function Decide({ plans, runs }: { plans: PlanListItem[]; runs: RunRow[] }) {
  const backlog = useApi("backlog", api.backlog);
  const newest = plans.filter((p) => p.app_run).reduce<PlanListItem | null>((a, p) => (!a || p.mtime > a.mtime ? p : a), null);
  const can = useApi(newest ? `can:${newest.path}:${newest.mtime}` : null, () => api.acceptCheck(newest!.path));
  if ((!backlog.data && !backlog.error) || (newest && !can.data && !can.error)) return <Loading rows={4} label="Reading what wants a decision" />;
  const pending = backlog.data?.pending ?? [];
  const next = newest && (can.data?.ok || releaseState(newest.check) === "blocked") ? newest : null;
  const failed = backlog.error ?? can.error;
  return (
    <>
      {failed && <Notice tone="warning">What wants a decision could not be read in full: {failed}</Notice>}
      {(pending.length > 0 || next) && (
        <Tiles label="Decide first">
          {pending.map((w, i) => <CutsDue key={w.plan_id} w={w} first={i === 0} />)}
          {next && <NextPlan key={next.path} p={next} first={pending.length === 0} preview={runs.find((r) => r.excel === next.path)?.nesting === "no"} />}
        </Tiles>
      )}
    </>
  );
}

/** An accepted plan that waits for its actual cuts: the next plan cannot be built before them. */
function CutsDue({ w, first }: { w: PendingActuals; first: boolean }) {
  const cuts = useApi(w.excel ? `act:${w.excel}` : null, () => api.planActuals(w.excel!));
  const name = weekOf(w.source_plan) || w.plan_id;
  return (
    <Tile size="wide" title={`${name} waits for its actual cuts`} note="It is the plan being cut. The next plan is built once they are in" sign={<Sign name="files" />}
      figure={{ value: num(w.units), label: `units to enter, in ${num(w.rows)} rows`, tone: "warning" }}
      foot={w.excel ? undefined : <>The folder of plan {w.plan_id} was deleted. {w.deleted_to ? <>On the server, move <b>{w.deleted_to}</b> back into <b>90_Plans</b></> : "Put it back into 90_Plans on the server"}; its actual cuts can be entered then.</>}
      action={w.excel ? <LinkButton main={first} icon={<ClipboardList />} href={planHref(w.excel, "&tab=actuals")}>Enter the actual cuts</LinkButton> : undefined}>
      {cuts.data && <LyingBars label="Units planned of each assembly" unit="units" items={ASSY.map((a) => ({ label: ASSY_NAME[a], value: cuts.data!.totals[a]?.planned ?? 0 })).filter((x) => x.value > 0)} />}
    </Tile>
  );
}

/** The newest plan while it waits for a yes, and what to know before it: the machine that is over most, the rough nesting, what does not fit. */
function NextPlan({ p, first, preview }: { p: PlanListItem; first: boolean; preview: boolean }) {
  const key = `${p.path}:${p.mtime}`, href = planHref(p.path);
  const plan = useApi(`plan:${key}`, () => api.plan(p.path));
  const cap = useApi(`cap:${key}`, () => api.planCapacity(p.path));
  const nest = useApi(`nest:${key}`, () => api.nesting(p.path));
  const pv = useApi(nest.data && !nest.data.available ? `nprev:${key}` : null, () => api.planNestPreview(p.path));
  const name = weekOf(p.name) || planLabel(p.name), blocked = releaseState(p.check) === "blocked";
  const k = plan.data ? planKpis(plan.data) : null, days = plan.data?.days ?? [];
  const over = [...(cap.data?.resources ?? [])].filter((r) => r.over_days > 0).sort((a, b) => b.over_days - a.over_days || (b.peak_util ?? 0) - (a.peak_util ?? 0));
  const worst = over[0], rough = nestFigures(null, pv.data), left = cap.data?.overflow ?? [];
  const units = left.reduce((a, r) => a + Number(r.units || 0), 0);
  return (
    <>
      <Tile size="tall" sign={<Sign name={blocked ? "gap" : "calendar"} />}
        title={blocked ? `${name} is blocked by its release check` : `${name} can be accepted`}
        note={[days.length > 0 && `${days[0]} to ${days.at(-1)}, ${days.length} working days`, preview && "A preview, not nested yet"].filter(Boolean).join(". ") || planLabel(p.name)}
        figure={blocked ? { value: `${p.check.passed} of ${p.check.total}`, label: "checks passed", tone: "danger" } : { value: k ? num(k.issue) : "—", label: "sheets to issue, by the estimate" }}
        action={blocked ? <LinkButton main={first} icon={<ShieldAlert />} href={planHref(p.path, "&tab=check")}>See what failed</LinkButton> : <LinkButton main={first} icon={<FolderKanban />} href={href}>Open the plan</LinkButton>}>
        {plan.data && <LyingBars label="Sheets to issue each day" unit="sheets" items={sheetsOf(plan.data)} />}
      </Tile>
      {worst && (
        <Tile sign={<Sign name="machine" />} title={`${worst.name} is over its capacity on ${worst.over_days} of ${cap.data!.days.length} days`}
          note="An estimate, never a limit" figure={{ value: pct((worst.peak_util ?? 0) * 100, 0), label: `of its capacity on ${worst.peak_day}`, tone: "warning" }}
          foot={over.length > 1 ? `Also over: ${over.slice(1).map((r) => `${r.name} (${r.over_days})`).join(", ")}` : undefined}
          action={<LinkButton icon={<Gauge />} href={`${href}#capacity`}>See the capacity</LinkButton>} />
      )}
      {rough && k && (
        <Tile sign={<Sign name="sheet" />} title={rough.sheets < k.issue ? `The rough nesting needs ${num(k.issue - rough.sheets)} sheets fewer` : `The rough nesting needs ${num(rough.sheets)} sheets`}
          note={`The estimate says ${num(k.issue)}. Nothing is cut yet`} figure={{ value: num(rough.sheets), label: `sheets, ${pct(rough.use)} of them used` }}
          action={<LinkButton href={planHref(p.path, "&tab=nesting")}>See the nesting</LinkButton>} />
      )}
      {units > 0 && (
        <Tile size={worst && rough ? "wide" : "usual"} sign={<Sign name="gap" />} title={`${num(units)} units do not fit in the week`} note={`Not in the workshop file, they stay open on this plan: ${unitsText(Object.fromEntries(ASSY.map((a) => [a, left.filter((r) => r.assy === a).reduce((n, r) => n + Number(r.units || 0), 0)])))}`}
          figure={{ value: num(units), label: "units left over", tone: "warning" }} action={<LinkButton href={`${href}#outside`}>See the orders</LinkButton>} />
      )}
    </>
  );
}
