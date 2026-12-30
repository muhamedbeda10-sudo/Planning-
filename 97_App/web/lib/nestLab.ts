// Typed client of the Nesting lab (97_App/core/nest_lab.py, /api/nest_lab/...). Its own file, so that lib/api.ts stays as it is.
import { ApiError, BASE } from "@/lib/api";
import type { Goal, TrialConfig, TrialStatus } from "@/lib/nestLabCalc";
import type { WayFigures } from "@/lib/nestWays";

export interface Overview {
  ready: true; models: string[]; engines: string[]; goals: Goal[];
  /** stock ('4mm MS') -> sheet sizes, the usual one first */
  sheets: Record<string, string[]>;
  /** sizes a person added here, by stock */
  added: Record<string, string[]>;
  /** why a part is open: code -> words */
  reasons: Record<string, string>;
  most_units: number; most_seconds: number; least_margin: number | null;
  profile: { margins: Record<"left" | "right" | "bottom" | "top", number>; gap: number; holes: { allowed: boolean }; lines: { allowed: boolean } };
  true_shapes: boolean; waiting: number;
  copilot: { available: boolean; why: string | null; usd_talk: number; usd_day: number; usd_today: number };
}
export type OverviewAnswer = Overview | { ready: false; why: string };

export interface Part {
  part: string; assembly: string | null; stock: string | null; per_unit: number | null; size: [number, number] | null; open: string[]; decided: string | null;
}
export interface Parts { model: string; parts: Part[]; waiting_for_a_person: string[] }

export interface Totals extends Record<Goal, number> { ok: boolean; kept_back_by: string[] }
export interface NotLaid { stocks: string[]; parts: string[]; assemblies: string[] }
export interface Trial {
  id: string; status: TrialStatus; why: string | null; by: string; created: string; model: string; units: number;
  /** the ways taken over its thicknesses */
  ways: string[]; config: TrialConfig;
  not_laid: NotLaid; totals: Totals | null;
}
export interface Trials { experiments: Trial[]; older: number; running: boolean }

export interface StockResult {
  /** the way taken and every way that was tried; none on a trial made before 2026-12-30 */
  way?: string; tried?: WayFigures[];
  sheet: string; sheets: number; programs: number; kit: number | null; rest: number; complete: number; utilisation: number;
  waste_m2: number; offcut_m2: number; cut_length: number; pierces: number; pulled: number; ok: boolean; missing: Record<string, number>;
  kept_back_by: string[]; engines: string[]; margins: number[][]; notes: string[];
}
export interface Program { runs: number; part: string; pieces: number; utilisation: number; picture: string | null }
export interface TrialResult extends Trial {
  progress: string; by_stock: Record<string, StockResult>; programs: Record<string, Program[]>;
  violations: Record<string, Record<string, unknown>>;
}

export interface Comparison {
  experiments: ({ id: string; config: TrialConfig; ways: string[]; not_laid: NotLaid } & Totals)[];
  against_the_first: ({ id: string } & Record<Goal, number>)[];
  best_of_each: Partial<Record<Goal, string[]>>;
  operator?: { programs: { file: string; thickness: number; material: string; sheet: string; runs: number; pieces: number; utilisation: number }[]; note: string };
  recommendation: {
    goals: Goal[]; recommended: string | null; equal: string[];
    ranking: ({ id: string; no_better_in_anything_than: string | null } & Partial<Record<Goal, number>>)[];
    left_out: { id: string; why: string }[]; note: string;
  };
}

export interface Proposal { number: number; kind: string; text: string; by: string; status: string; decided_by: string | null }
export interface TalkMessage { role: "user" | "copilot"; text: string; stop?: string; why?: string | null; unsourced?: string[]; used?: string[] }
export interface Talk { busy: boolean; messages: TalkMessage[]; usd: number }

async function call<T>(what: string, body?: unknown): Promise<T> {
  let r: Response;
  try {
    r = await fetch(`${BASE}/api/nest_lab/${what}`, body === undefined ? { cache: "no-store" }
      : { cache: "no-store", method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  } catch {
    throw new ApiError("The planner does not answer. Try again in a moment", 0);
  }
  const j: unknown = await r.json().catch(() => null);
  if (!r.ok) throw new ApiError(j && typeof j === "object" && "error" in j ? String(j.error) : r.statusText || `HTTP ${r.status}`, r.status);
  return j as T;
}
const q = encodeURIComponent;

export const nestLab = {
  overview: () => call<OverviewAnswer>("overview"),
  parts: (model: string) => call<Parts>(`parts?model=${q(model)}`),
  trials: (model: string) => call<Trials>(`experiments?model=${q(model)}`),
  trial: (id: string) => call<TrialResult>(`experiment?id=${q(id)}`),
  start: (configs: TrialConfig[]) => call<{ ids: string[] }>("start", { configs }),
  again: (id: string) => call<{ ids: string[]; started: boolean }>("again", { id }),
  delete: (id: string) => call<{ moved_to: string[] }>("delete", { id }),
  stop: (id: string) => call<{ ok: boolean }>("stop", { id }),
  compare: (ids: string[], goals: Goal[]) => call<Comparison>("compare", { ids, goals }),
  decidePart: (b: { model: string; part: string; decision: "use" | "leave" | "open"; by: string; count?: number; stock?: string }) => call<Parts>("decide_part", b),
  decideSheet: (b: { stock: string; size: string; on: boolean; by: string }) => call<OverviewAnswer>("decide_sheet", b),
  proposals: () => call<Proposal[]>("proposals"),
  decideProposal: (b: { number: number; yes: boolean; by: string }) => call<Proposal>("decide_proposal", b),
  ask: (text: string, talk: string | null) => call<{ talk: string }>("ask", { text, talk }),
  talk: (id: string) => call<Talk>(`talk?id=${q(id)}`),
  picture: (id: string, name: string) => `${BASE}/api/nest_lab/picture?id=${q(id)}&name=${q(name)}`,
};
