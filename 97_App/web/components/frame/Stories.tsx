"use client";

import type { ReactNode } from "react";
import { Decisions, Sign, Story, StoryColumns, StoryRows, type Decision, type StoryProps } from "hadi-ui";
import { api, ASSY, projects, type Backlog } from "@/lib/api";
import { num, planHref, planLabel, releaseState, stamp, weekOf } from "@/lib/format";
import { nestLab } from "@/lib/nestLab";
import { figure, notLaid, trialName } from "@/lib/nestLabCalc";
import { cutsDue } from "@/lib/nextPlan";
import { dayStats, machinesOver, overflowUnits, planKpis, unitsText, unitsTotal } from "@/lib/plan";
import { PLAN_NOTE } from "@/lib/projects";
import { useApi } from "@/lib/useApi";
import type { STORIES } from "./menu";
import { readNext } from "./next";

// The story of a page, told on the page with the figures as they are now: what it is for, how it stands, what that means, what
// there is to decide. It is read when it is opened (the frame loads this file then) and changes nothing.

type Parts = NonNullable<StoryProps["parts"]>;
const TELL: Record<(typeof STORIES)[number], { page: string; sign: ReactNode; read: () => Promise<Parts> }> = {
  "/": { page: "Plans", sign: <Sign name="calendar" />, read: plans },
  "/projects": { page: "Projects", sign: <Sign name="plate" />, read: drawings },
  "/new": { page: "New plan", sign: <Sign name="months" />, read: newPlan },
  "/plans/view": { page: "Plan", sign: <Sign name="calendar" />, read: plan },
  "/free-nest": { page: "Free nesting", sign: <Sign name="sheet" />, read: freeNest },
  "/nesting-lab": { page: "Nesting lab", sign: <Sign name="gauge" />, read: lab },
};

export default function PageStory({ path, onClose }: { path: string; onClose: () => void }) {
  const it = TELL[path as (typeof STORIES)[number]];
  const { data, error, reload } = useApi(`story:${path}`, it.read);
  return <Story page={it.page} sign={it.sign} parts={data} failed={error ? { text: error, onRetry: reload } : undefined} onClose={onClose} />;
}

const nameOf = (p: { name: string }) => weekOf(p.name) || planLabel(p.name);
const decide = (items: Decision[], nothing: string) => (items.length ? { body: <Decisions label="What to do" items={items} /> } : { text: nothing });
const dueOf = (b: Backlog): Decision[] => (b.pending ?? []).map((w) => ({
  id: w.plan_id, figure: num(w.units), says: `Enter the actual cuts of ${cutsDue(w).name}`, why: "The next plan waits for them", tone: "warning", href: cutsDue(w).href,
}));

async function plans(): Promise<Parts> {
  const [{ all, newest, next, ok }, backlog] = await Promise.all([readNext(), api.backlog()]);
  const due = dueOf(backlog);
  const blocked = all.filter((p) => releaseState(p.check) === "blocked").length;
  return {
    question: { title: "What wants a decision now, and where is each plan?", lit: [".hd-pagebar"] },
    now: { title: newest ? `The newest plan is ${nameOf(newest)}` : "No plan was built by the app yet", text: `${newest?.check.total ? `Its release check passed ${newest.check.passed} of ${newest.check.total}. ` : ""}${all.length === 1 ? "One plan is" : `${num(all.length)} plans are`} in the list.`, lit: ['[data-table="plans-list"]', ".hd-table"] },
    meaning: {
      title: due.length ? `${due.length === 1 ? "One accepted plan waits" : `${due.length} accepted plans wait`} for actual cuts` : next ? `${nameOf(next)} ${ok ? "can be accepted" : "is blocked by its release check"}` : "No plan waits for a yes",
      text: blocked ? `${blocked === 1 ? "One plan" : `${blocked} plans`} in the list did not pass the release check and cannot be delivered.` : undefined, lit: [".hd-tiles", '[data-table="plans-list"]'],
    },
    decide: { title: "What to do", lit: [".hd-tiles", ".hd-pagebar"], ...decide([
      ...due, ...(next ? [{ id: "next", figure: `${next.check.passed} of ${next.check.total}`, ...(ok ? { says: `Look at ${nameOf(next)} and accept it`, why: "Its release check passed", href: planHref(next.path) } : { says: `See what failed in ${nameOf(next)}`, why: "It cannot be accepted", tone: "danger" as const, href: planHref(next.path, "&tab=check") }) }] : []),
      ...(!due.length && !next ? [{ id: "new", figure: "—", says: "Build the next plan", why: "From the newest demand workbook", href: "/new/" }] : []),
    ], "") },
  };
}

async function drawings(): Promise<Parts> {
  const list = await projects.list(), all = list.projects;
  const open = all.filter((p) => !p.latest.confirmed), asks = open.filter((p) => p.latest.open);
  return {
    question: { title: "Which models keep their drawing, and what does each still need?", lit: [".hd-pagebar"] },
    now: { title: all.length ? `${all.length === 1 ? "One project is" : `${all.length} projects are`} kept` : "No drawing was uploaded yet", text: all.length ? `${all.length - open.length} of them confirmed.` : undefined, lit: ['[data-table="projects-list"]'] },
    meaning: { title: asks.length ? `${asks.length === 1 ? "One waits" : `${asks.length} wait`} for answers` : open.length ? `${open.length === 1 ? "One is" : `${open.length} are`} ready to confirm` : "Nothing waits", text: list.plan_reads ? "The plan reads confirmed projects." : PLAN_NOTE, lit: ['[data-table="projects-list"]'] },
    decide: { title: "What to do", lit: ['[data-table="projects-list"]', ".hd-pagebar"], ...decide(open.map((p) => ({
      id: p.model, figure: num(p.latest.open), says: p.latest.open ? `Answer what ${p.model} asks` : `Look at ${p.model} and confirm it`, why: p.file, tone: p.latest.open ? "warning" as const : undefined,
      href: `/projects/?model=${p.model}&version=${p.latest.version}`,
    })), all.length ? "Upload a drawing when a model gets a new one." : "Upload the combined drawing of a project.") },
  };
}

async function newPlan(): Promise<Parts> {
  const [files, backlog, runs] = await Promise.all([api.demand(), api.backlog(), api.runStatus()]);
  const file = files.reduce<(typeof files)[number] | null>((a, f) => (!a || f.received > a.received ? f : a), null);
  const due = dueOf(backlog), left = unitsTotal(backlog.total), last = runs.runs[0];
  return {
    question: { title: "Which plan do these inputs give?", text: "Build works the plan out from them. Nothing is accepted here.", lit: [".pg-ask"] },
    now: { title: file ? `The newest demand is ${file.name}` : "No demand workbook has come in", text: file ? `It came in on ${stamp(file.received)}.` : "Upload the week's workbook first.", lit: [".pg-ask"] },
    meaning: {
      title: due.length ? "The next plan waits for actual cuts" : left ? `${num(left)} open units of earlier plans go into it` : "No open units of earlier plans go into it",
      text: runs.running ? "A plan is being built now." : last ? `The last build, ${stamp(last.created_at)}, ${last.status === "done" ? "passed its release check" : last.status === "cancelled" ? "was stopped on request" : last.excel ? "did not pass its release check" : "stopped before it was done"}.` : undefined, lit: [".pg-result"],
    },
    decide: { title: "What to do", lit: [".pg-ask", ".pg-result"], ...decide(due, "Pick the week and the first day, press Build, look at its days, then open the plan and generate its nesting there.") },
  };
}

async function plan(): Promise<Parts> {
  const path = new URLSearchParams(window.location.search).get("path") ?? "";
  const [p, cap, can, cuts] = await Promise.all([api.plan(path), api.planCapacity(path), api.acceptCheck(path), api.planActuals(path).catch(() => null)]);      // a plan of the library has no actual cuts
  const k = planKpis(p), name = nameOf(p), left = overflowUnits(cap), units = unitsTotal(left);
  const over = machinesOver(cap);
  const failed = p.check.total - p.check.passed, waits = !!cuts?.accepted && !cuts.entered;
  const against = [failed > 0 && `${failed} of its checks failed`, units > 0 && `${num(units)} units do not fit in the week (${unitsText(left)})`, over.length > 0 && (over[0].no_capacity ? `${over[0].name} has work and no capacity on ${over[0].over_days} days` : `${over[0].name} is over its capacity on ${over[0].over_days} days, by the estimate`)].filter((x) => !!x);
  return {
    question: { title: "Is this week good enough to cut?", lit: [".hd-pagebar"] },
    now: { title: `${name}: ${num(k.sets)} complete sets in ${k.days} days, on ${num(k.issue)} sheets`, text: "Sheets by the estimate, each day:", body: <StoryColumns label="Sheets to issue each day" columns={dayStats(p).map((d) => ({ id: d.day, label: d.day, value: d.issue }))} />, lit: [".hd-figures"] },
    meaning: { title: against.length ? `${against[0]}.` : "Nothing speaks against it", text: against.length > 1 ? `${against.slice(1).join(". ")}.` : undefined, body: over.length ? <StoryRows rows={over.map((r) => ({ id: r.id, label: r.name, value: r.over_days, figure: r.no_capacity ? `${r.over_days} days, no capacity` : `${r.over_days} days over`, tone: "warning" as const }))} /> : undefined, lit: ["#capacity", ".hd-figures"] },
    decide: { title: "What to do", lit: [".hd-pagebar"], ...(waits
      ? decide([{ id: "cuts", figure: num(ASSY.reduce((n, a) => n + (cuts.totals[a]?.planned ?? 0), 0)), says: "Enter its actual cuts", why: "It is accepted, and the next plan waits for them", tone: "warning", href: planHref(path, "&tab=actuals") }], "")
      : { text: cuts?.accepted ? "It is accepted and its actual cuts are in." : can.ok ? "It can be accepted: the button stands at the end of the first line." : `It cannot be accepted: ${can.reason}` }) },
  };
}

async function freeNest(): Promise<Parts> {
  const { jobs } = await api.freeJobs();
  const done = jobs.find((j) => j.state === "done"), t = done?.totals, open = t ? t.pieces - t.placed : 0;
  return {
    question: { title: "Which sheets do these parts need?", text: "Any parts and quantities, without a plan. Nothing goes to the machines.", lit: [".hd-section"] },
    now: { title: done ? `The last one laid ${num(t?.pieces ?? done.pieces)} pieces on ${num(t?.sheets ?? 0)} sheets` : "Nothing was nested here yet", text: done ? `${stamp(done.created)}, ${done.models.join(", ")}.` : undefined, lit: [".hd-table", ".hd-section"] },
    meaning: { title: !done ? "Add units of a model, or single parts" : open > 0 ? `${num(open)} of its pieces found no place` : done.missing ? `${done.missing} of its lines could not be nested` : "Every piece has its place", lit: [".hd-table", ".hd-section"] },
    decide: { title: "What to do", text: done ? "Take the DXF files of the result under the list, or put the next parts together." : "Put the parts together, then nest them.", lit: [".hd-section"] },
  };
}

async function lab(): Promise<Parts> {
  const o = await nestLab.overview();
  if (!o.ready) throw new Error(o.why);
  let kept = "";
  try { kept = JSON.parse(localStorage.getItem("nestlab-model") ?? '""') as string; } catch { /* storage blocked */ }
  const model = o.models.includes(kept) ? kept : o.models[0];
  const [parts, list] = await Promise.all([nestLab.parts(model), nestLab.trials(model)]);
  const done = list.experiments.filter((t) => t.status === "done"), last = done[0], x = last?.totals, open = parts.waiting_for_a_person.length;
  const missed = last && notLaid(last.not_laid);
  return {
    question: { title: "How many sheets and cutting programs does a model take?", text: "Trials only: no plan is changed.", lit: [".hd-pagebar"] },
    now: { title: x ? `${trialName(last.config)}: ${num(x.sheets)} sheets at ${figure("utilisation", x.utilisation)}` : `${model} has no finished trial yet`, text: `${num(done.length)} finished trials of ${model}.`, lit: ['[data-table="lab-trials"]', ".hd-section"] },
    meaning: { title: open ? `${open} of its parts wait for an answer` : missed ? `Not in its figures: ${missed}` : "Every part of the model is sure", text: open ? "A trial starts only after somebody decides them." : undefined, lit: [".hd-pagebar"] },
    decide: { title: "What to do", text: open ? "Open Parts and sheets and say for each part whether it is right." : done.length > 1 ? "Tick two trials of the same units and compare them." : "Set a trial up and start it: every way that fits is laid and the best one taken.", lit: ['[data-table="lab-trials"]', ".hd-section"] },
  };
}
