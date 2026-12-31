// The weekly round: its steps, and where each one leads. Pure; the frame (components/frame/Round) asks the server.
import type { PendingActuals } from "./api.ts";
import { planHref } from "./format.ts";
import { cutsDue } from "./nextPlan.ts";
import type { Project } from "./projects.ts";

export const STEPS = ["Drawing", "Demand", "Check", "Accept", "Nest", "Cutting files", "Actual cuts"];
export interface Where { projects?: Project[]; next?: string; newest?: string; pending?: PendingActuals[] }

/** The project that waits for a person: one with open answers before one that only waits for its yes. */
export const projectHref = (projects: Project[]) => {
  const p = projects.find((x) => !x.latest.confirmed && x.latest.open) ?? projects.find((x) => !x.latest.confirmed);
  return p ? `/projects/?model=${p.model}&version=${p.latest.version}` : "/projects/";
};

/** null: that step has no plan to lead to */
export function placeOf(step: string, at: Where): string | null {
  if (step === "Drawing") return projectHref(at.projects ?? []);
  if (step === "Demand") return "/new/";
  const cut = step === "Actual cuts" ? at.pending?.find((w) => w.excel) : undefined;
  if (cut) return cutsDue(cut).href;
  const plan = step === "Check" || step === "Accept" ? (at.next ?? at.newest) : at.newest;
  const tab = step === "Check" ? "&tab=check" : step === "Nest" ? "&tab=nesting" : step === "Cutting files" ? "&tab=nesting&files=1" : step === "Actual cuts" ? "&tab=actuals" : "";
  return plan ? planHref(plan, tab) : null;
}
