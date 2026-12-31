import { startBody, type Asked as NestAsked, type Edges } from "./freeNest.ts";
import type { Layout, ManualDay, ManualLine } from "./manual";
import type { Answer, Drawing, List, Off, Part, PartLine, Reading, View } from "./projects";
import type { CutOrder, PlateMove, TodayView } from "./today";
import type { Part as HandPart, Piece } from "./handGeo";
import type { Asked, ChangeStatus, ChangeView, WayId } from "./change";
import { parseLate } from "./late";
import { tooLarge } from "./upload";
// Typed client for the local Python server (97_App/app.py). Every call is a
// relative /api/... URL: in development next dev proxies it to 127.0.0.1:8765,
// in production app.py serves these pages itself.

export type Assy = "TN" | "CB" | "TC" | "CF";
export const ASSY: Assy[] = ["TN", "CB", "TC", "CF"];

// ---------------------------------------------------------------- plans
export interface CheckSummary { passed: number; total: number; verdict: string | null }
export interface PlanListItem {
  name: string;
  folder: string;
  /** relative to the library root, Windows separators */
  path: string;
  size: number;
  /** seconds since epoch */
  mtime: number;
  app_run: boolean;
  check: CheckSummary;
}
export interface CheckItem { n: number; status: "PASS" | "FAIL"; text: string; detail: string[] }
export interface PlanCheck extends CheckSummary { items: CheckItem[] }
export interface FinishedRow { day: string; model: string; sets: number; TN: number; CB: number; TC: number; CF: number }
export interface IssueRow { machine: string; material?: string; thk?: number; size?: string; issue: number | null; net: number | null }
export interface BodorRow {
  Day: string; Machine: string; Material: string; "Thk (mm)": number; "Sheet size": string; "Model (BOM)": string;
  MO: string | null; Assy: string; Part: string; "Part size (mm)": string; Units: number | null; "Qty (pcs)": number | null;
  Sheets: number | null; Note: string | null;
  /** ADR 0071: pieces of this row cut already (the papers, an older plan's nesting): Qty is what is left to cut. */
  "Cut already (pcs)"?: number;
}
export interface ProfileRow {
  Day: string; Machine: string; "Model (BOM)": string; MO: string | null; Assy: string; Part: string; Size: string;
  Units: number | null; "Qty (pcs)": number | null; Note: string | null;
  "Cut already (pcs)"?: number;
}
/** ADR 0071 one row of a build's cut_already.csv: pieces a day's row does not cut because they are cut already
 *  (kind sheet = a Bodor row, profile = a Hegstar / saw line; a row cut already in full is only here). */
export interface CutAlreadyRow { day: string; model: string; so: string; mo: string; assy: string; part_id: string; qty: string; kind: string; source_plan: string }
export interface FinRow {
  Day: string; Machine: string; "Model (BOM)": string; MO: string | null; Assy: string; Part: string; Size: string;
  Units: number | null; Panels: number | null;
}
/** id: pdf, stage_times, late or backlog_same (core/plans.py PLAN_FILES) */
export interface PlanFile { id: string; name: string; path: string; size: number }
export interface Plan {
  app_run: boolean;
  path: string;
  name: string;
  title: string | null;
  days: string[];
  models: string[];
  finished: FinishedRow[];
  issue: Record<string, IssueRow[]>;
  bodor: BodorRow[];
  profiles: ProfileRow[];
  fins: FinRow[];
  /** none on a plan read by an older server */
  cut_already?: CutAlreadyRow[];
  check: PlanCheck;
  check_path: string | null;
  flags_path: string | null;
  day_excel: boolean;
  /** the plan's other files that are there, each by /api/download; none on a plan read by an older server */
  files?: PlanFile[];
  /** empty where no drawing plays a part */
  drawings?: Drawing[];
}

// ---------------------------------------------------------------- nesting
/** dxf = cut-ready DXF of the layout (one cutting program, cut `sheets` times); dxf_check = its pieces without a sure drawing: over 0 the file is a draft and stands in no ZIP; dxf_missing = their parts; dxf_near = its places where two cuts run less than 2 mm apart. */
export interface Missing { no: number; model: string; part: string; thk: number; pieces: number; why: string }
/** A part whose own model has no drawing of it, cut by the shape that the models `of` draw it with. */
export interface Borrowed { no: number; model: string; part: string; of: string[] }
export interface NestLayout { layout: number; /** which program of the nest a hand saved it is; a nest as made has none */ program?: number; sheets: number | null; pieces: number | null; image: string | null; dxf?: string | null; dxf_check?: number; dxf_missing?: Missing[]; dxf_borrowed?: Borrowed[]; dxf_near?: number; dxf_near_text?: string }
export interface NestBlock {
  tab: string; machine: string; material: string; thk_mm: number; sheet: string;
  net_sheets: number; issue_sheets: number; raised_from_net: string | null; expected_sheets: number; drawn_sheets: number;
  layouts: number; util_used_pct: number; util_source: string; drawing_util_pct: number; pieces: number;
  real_outline_pct: number; edge_mm: number; review: boolean; review_text: string; pulled_in_pieces: number;
  remnant_sheets: number; offcuts: number; offcut_m2: number; images: string[]; layout_list: NestLayout[];
  /** how the block was laid, as nest_blocks.csv says it: the way taken and its programs, every way tried (lib/nestWays.ts
   *  parseWays), the reason, and the programs of the sheets as cut. None on a plan built before */
  way?: string; way_programs?: number; ways?: string; choice?: string; programs_cut?: number;
}
export interface NestSummary {
  blocks: number; net_sheets: number; issue_sheets: number; expected_sheets: number; drawn_sheets: number; layouts: number;
  pieces: number; review: number; remnant_sheets: number; offcuts: number; util_drawn_pct: number | null;
  util_issued_pct: number | null; parts_m2: number; issued_m2: number;
}
export interface NestPull {
  from_day: string; machine: string; material: string; thk_mm: number; sheet: string; model: string; mo: string;
  assy: string; part: string; pieces: number; sheets: number;
}
/** #465 the nesting's use per material, thickness and sheet size beside the operator's average for the same sheet (the last
 *  row: material "all", thk_mm null). operator_pct / diff_pts null = he never nested it; on the "all" row they cover the
 *  compared_sheets he has a figure for. weak_sheets = drawn sheets under the low-use limit (NR42). */
export interface NestKpi {
  material: string; thk_mm: number | null; sheet: string; blocks: number; sheets: number; use_pct: number;
  operator_pct: number | null; diff_pts: number | null; compared_sheets: number;
  /** the use over the compared sheets only (the operator nested that sheet): the figure set against his */
  compared_use_pct: number | null; weak_sheets: number; programs: number; operator_source: string;
  /** the 'all' row: what a weak sheet is */
  note: string;
}
export interface NestDay { day: string; nest_day: string; summary: NestSummary; pulls_in: NestPull[]; images_overwritten: boolean; blocks: NestBlock[]; dxf_zip?: string | null }
export type Nesting =
  | { available: false; reason: string; plan?: string; engine?: string | null }
  | {
      available: true; plan: string; source: string; files: Record<string, string>; engine: string | null; mode: string | null;
      true_shapes: boolean; /** its files are of before 31-12 and are not offered: they hold the frame of the sheet */ dxf_old?: boolean; days: NestDay[]; total: NestSummary & { pull_pieces: number; pull_sheets: number }; warnings: string[];
      /** #465: empty for a nesting made before the use figures */
      kpis: NestKpi[];
      /** #376 Make DXF files is making this nesting's DXF now (a failure is nest_dxf/ERROR.txt, in warnings) */
      dxf_running?: boolean;
    };

// ---------------------------------------------------------------- a nest changed by hand (D255, core/hand_nest.py)
/** One cutting program of the block being changed: what is on it, and the rules a person set for it. */
export interface HandSheet { runs: number; gap: number; sep: number; edge: number; least: number; most: number; pieces: Piece[]; program?: string }
/** What the server found of a program: `wrong` = the pieces that cannot stay where they are, `fault` = why. */
export interface HandProgram { program: number; runs: number; count: number; clean_end_mm?: number; use_pct?: number; cut_m: number; fault?: string | null; wrong?: number[] }
export interface HandFigures { sheets: number; programs: number; use_pct: number; cut_m: number; pierces: number; before?: HandFigures }
/** A sheet as the nesting made it: part, x, y, turn; `lay` = the numbers (from 0) of the drawings it stands for. */
export type MadePiece = [number, number, number, number];
export interface MadeSheet { runs: number; pieces: MadePiece[]; lay?: number[] }
export interface HandBlock {
  tab: string; day: string; machine: string; material: string; thk: number; size: string; W: number; H: number; edge: number; low?: number;
  rows: { no: number; part: string; L: number; W: number; qty: number; of: { no: number; model: string; assy: string; part: string; qty: number }[] }[]; parts: HandPart[]; sheets: MadeSheet[];
}
export interface HandVersion { version: number; by: string; at: string; note: string; figures: HandFigures | null; keep: boolean; original: boolean }
export interface HandOpen {
  /** of a drawing that nobody confirmed: no cutting files, and not offered to other nestings */
  trial: boolean; nest: string; plan: string | null; block: HandBlock; version: number; versions: HandVersion[]; locked: string | null; given: boolean; /** the saved nest, or the one as made */ sheets: MadeSheet[]; draft: { rev: number; by: string; at: string } | null }
export interface HandNow {
  ok: boolean; said: { op: string; ok: boolean; said: string }[]; sheets: HandSheet[]; programs: HandProgram[]; off: { no: number; part: string; pieces: number }[];
  figures: Partial<HandFigures>; rev: number; version: number; draft: boolean; undo: number; redo: number;
}
export type HandOp = { op: string } & Record<string, unknown>;
export interface HandDo { ops?: HandOp[]; whole?: boolean; go?: "undo" | "redo" | "drop" | "version"; to?: number }
export type HandSaved = { saved: true; version: number } | { saved: false; faults: { text: string; sheet: number | null }[]; asks?: undefined } | { saved: false; asks: { code: string; text: string }[]; faults?: undefined };
/** What became of a nest changed by hand on the plan that this one changes. */
export interface HandCarried { day: string; machine: string; material: string; thk: number; size: string; /** The plan it was made on. */ of: string; sheets: number; kept: number; why: string }
export interface HandState { plan: string | null; carried: HandCarried[]; saved: Record<string, { version: number; changed: boolean; by: string; at: string }>; drafts: Record<string, { rev: number; by: string; at: string }>; wait?: string[] }
export interface HandListed { block: string; day: string; machine: string; material: string; thk: number; size: string; programs: number; sheets: number; version: number; changed: boolean; draft: string | null }

// ---------------------------------------------------------------- demand / trackers / runs
export interface DemandFile { id: string; name: string; received: string; size: number; copies?: number }
export interface TrackerFile { id: string; name: string; received: string; copies?: number }
export interface DemandRow {
  model: string; so: string; CF: number | null; TC: number | null; TN: number | null; CB: number | null;
  sets: number; in_library: boolean; status: string;
}
export interface DemandPreview {
  ok: boolean; errors: string[]; warnings?: string[]; columns?: string[];
  rows?: DemandRow[]; total_sets?: number; totals?: Record<Assy, number>; default_first?: string[];
  /** ADR 0069 the order lines of the demand (a demand file: one per row, no MO) */
  lines?: OrderLine[];
  /** 'weekly_plan' = Beda's weekly plan workbook (D068): demand + due dates in one file */
  kind?: "weekly_plan" | string;
  /** sheets = every WEEK-nn sheet of the workbook, newest first */
  weekly?: { sheet: string; sheets: string[]; week: number; oven_days: string[]; orders: number; balances: number;
    undated: { model: string; mo: string; row: number }[]; not_in_library: { model: string; mo: string; row: number }[] };
}
export interface RunRow {
  /** mode / per_day: every build is "auto" (ADR 0073); "sets" / "sheets" are rows of the fixed split per day, removed */
  run_id: string; created_at: string; demand_file: string; mode: "auto" | "sets" | "sheets" | string; per_day: string;
  start_date: string; priority_first: string; nesting: "yes" | "no" | string; folder: string;
  status: "running" | "done" | "release_failed" | "failed" | "cancelled" | string; exit_code: string; seconds: string; excel: string; release: string;
  /** why the build is not done (stopped, or the release check failed / gave no verdict) */
  error?: string;
  /** the run whose plan this build nests; "" (or none, on old rows) otherwise */
  nest_of?: string;
}
export interface RunStatus {
  running: boolean; run_id: string | null; started: string | null; log: string; runs: RunRow[];
  /** #377 while running: the build's last step or nesting line ("day 1 of 2, Thu 03-Dec: 17 blocks") and its seconds so far */
  progress?: string; elapsed_s?: number | null;
}

export interface UrgentOrder { model: string; so: string; TN?: number; CB?: number; TC?: number; CF?: number; due: string }
/** complete units of each assembly cut per day (engine contract 03-12; a missing assembly uses default) */
export type DayUnits = Partial<Record<"default" | Assy, number>>;
/** one day's own limit (holiday = 0, short day = 15) */
export interface CapacityChange { date: string; units: Partial<Record<Assy, number>> }
export interface Shortage { material: string; thk: number; size: string; until: string }
/** ADR 0056: a laser (plan code BOD1 / BOD2) down from a day to a day, both included */
export interface LaserDown { machine: string; from: string; to: string }
export interface Scenario { urgent?: UrgentOrder[]; capacity?: CapacityChange[]; shortage?: Shortage[]; laser_down?: LaserDown[] }

// ---------------------------------------------------------------- plan / nesting methods (ADR 0073, D080), build days (D082)
/** ADR 0073: Batch by model, the one automatic way to plan */
export type AutoPlanMethod = "by_model";
/** ADR 0067: by_model's plan, each day held to the sheets a day and filled with whole later BoMs (its settings: FitSettings) */
export type FitPlanMethod = "fit_nesting";
/** the plan methods a comparison plans side by side */
export type ComparePlanMethod = AutoPlanMethod | FitPlanMethod;
/** D190: manual = Beda's own layout (manual_days), checked by the engine like a method's plan */
export type PlanMethod = ComparePlanMethod | "manual";
/** ADR 0069 an order line: one model + SO + MO of the demand ("" = none) */
export interface LineRef { model: string; so: string; mo: string }
/** ADR 0069 an oven loading day typed for an order line, for one plan (ISO date) */
export interface OvenDay extends LineRef { day: string }
/** ADR 0069 an order line of the demand as New plan offers it: its open units, the oven days the weekly sheet gives it,
 *  and whether it carries a balance of an earlier week */
export interface OrderLine extends LineRef { units: Record<Assy, number>; oven_days: string[]; balance: boolean }
/** ADR 0067 the settings of Fit the nesting: net sheets a day (whole, 1-500) and minutes to change a program (0-120);
 *  ADR 0069 the plan's own inputs on its order lines: the orders cut first (in this order) and oven days typed for this plan */
export interface FitSettings { sheets_per_day: number; change_min: number; orders_first?: LineRef[]; oven_days?: OvenDay[] }

// #378 Free nesting: a free list of Bodor parts nested with the plan's own engine, no plan (ADR 0039)
/** A model's Bodor part of one unit, as a plan makes it (material, thickness and sheet size per ERP). */
export interface FreePart { model: string; assy: string; part: string; thk: number; mat: string; size: string; per_unit: number; L: number | null; W: number | null }
/** A line to nest: a part (its key) and its pieces; units = the whole units it is part of (a quick add), 0 = loose pieces. */
export interface FreeLine { model: string; assy: string; part: string; thk: number; mat: string; size: string; qty: number; units: number; /** the sheet chosen in place of the plan's `size` */ sheet?: string; /** counted from a drawing that is not confirmed: the sign of its list, kept by the page, sent beside the lines */ draft?: string }
/** A project laid as it stands, not confirmed (R23): what was taken for it and what cannot be laid. */
export interface FreeDraft { version: number; sign: string; /** parts whose count is open, taken for 1 */ guessed: string[]; /** parts that stand under the tank until their assembly is known */ no_assembly: string[]; left: { key: string; kind: string; length: number; width: number }[]; missing: string[]; questions: number }
/** #392 a TR plan order still to cut (one plan row of an MO, `key` the row's; a pick is by MO): its components at Cutting, whole units planned / cut / left. */
/** #392 what one MO + component + part # gave: needed / cut / left (pieces, or whole units with no parts map), the pieces it
 *  adds, its state (added; cut in full; none added) and, when none, why. */
/** An order to nest (D256): `units` for every assembly alike, or for each; `of` = the units of the month it is a part of. "whole" must
 *  come out complete, "fill" only takes free room on the sheets of the others. */
export interface FreeOrder { model: string; units: number | Partial<Record<Assy, number>>; so?: string; mo?: string; due?: string; role: "whole" | "fill"; of?: number }
export type FreePartRef = Pick<FreeLine, "model" | "assy" | "part" | "thk" | "mat">;
/** A wish on parts: each alone on its sheets, some together, n whole units of a model on every sheet, or n mm of the last sheet left whole. */
export type FreeWish = { want: "alone" | "together"; parts: FreePartRef[] } | { want: "per_sheet"; model: string; mat: string; thk: number; n: number } | { want: "clean_end"; mat: string; thk: number; n: number };
export type FreeFirst = "sheets" | "programs" | "due" | "clean";
export type FreeMix = "saves" | "always" | "never";
export interface FreeJob {
  id: string; created: string; method: string; lines: number; pieces: number; models: string[]; state: "running" | "waiting" | "done" | "stopped" | "failed";
  progress?: string; elapsed_s?: number; totals?: FreeTotals; seconds?: number; missing?: number; error?: string;
  /** what it nests, in words; the project versions its parts come from; the same parts and numbers have one key */
  what: string; versions: Record<string, number>; same: string;
  /** what it has beside its parts, in words: "3 mm MS HR on 1250x2500" ("" = nothing) */
  settings?: string;
  /** its name and what was asked beside the sheets, in words; how many orders it has */
  asked?: string; orders?: number;
  /** its models laid from a drawing that is not confirmed: such a trial has no cutting files */
  draft?: Record<string, FreeDraft>;
}
/** A way of a block that was not taken, drawn: its layouts have no DXF. */
export interface FreeOther { name: string; sheets: number; programs: number; layouts: NestLayout[] }
/** A cutting program the operator made for a model: how many units it was made for is not known. */
export interface OperatorProgram { model: string; file: string; thickness: number; material: string; sheet: string; runs: number; pieces: number; utilisation: number }
export interface FreeTotals { sheets: number; pieces: number; placed: number; layouts: number; filler?: number; /** plate used, metres to cut, pierces: from 12-30 on */ use_pct?: number; cut_m?: number; pierces?: number }
/** #398 where the free space of the job's sheets is filled from: this week's plan (nearest due date first) or nowhere */
export type FreeFill = "week" | "none";
export interface FreeBlock {
  block: string; i: number; material: string; thk: number; size: string; sheets: number; util_pct: number;
  pieces: number; placed: number; note: string;
  /** as a plan's nest_blocks.csv has them: the way taken and every way tried; "others" are the ways not taken, drawn */
  ways?: string; way?: string; way_programs?: number; choice?: string; others?: FreeOther[];
  /** as a plan's Nesting tab has them: sheets = times the layout is cut, image and dxf paths from the library root */
  layouts: NestLayout[];
  /** mo + due (#398): a filler part of that MO of this week's plan, due that oven day; both empty = the job's own part */
  parts: { no: number; model: string; assy: string; part: string; L: number | null; W: number | null; qty: number; placed: number; shape: string; mo?: string; due?: string; /** its place in the orders of the trial, null = loose */ order?: number | null }[];
}
/** a sheet somebody counted on Today: have = counted less cut, kept = what the accepted plans still cut of it, free = what is left for a new nest */
export interface CountedSheet { mat: string; thk: number; sheet: string; have: number; kept: number; free: number }
export interface FreeResult {
  draft?: Record<string, FreeDraft>;
  id: string; method: string; seconds: number; base: string; all_dxf: string; dxf_old?: boolean; dxf_error: string; totals: FreeTotals;
  /** D261: each counted sheet of its materials: needed, there and used, and the pieces that went to another sheet; what the plate was too little for */
  stock?: (CountedSheet & { need: number; used: number; moved: Record<string, number> })[]; there_unread?: string[];
  left?: { mat: string; thk: number; sheet: string; sheets: number; qty: number; parts: { model: string; mo: string; order: number | null; assy: string; part: string; qty: number }[] }[];
  blocks: FreeBlock[]; lines: FreeLine[]; missing: (FreeLine & { reason: string })[];
  /** #398 the filler: its horizon, the plan week, the lines offered and what came of it (a job before #398 has none) */
  fill?: { horizon: FreeFill; week: number | null; note: string; offered: number };
  /** each order with its pieces, those that are laid and what of it is still to cut; each wish with what it costs in sheets */
  orders?: (FreeOrder & { pieces: number; placed: number; left: (FreePartRef & { qty: number })[] })[];
  wishes?: (FreeWish & { sheets: number; without: number; cost: number; said: string })[];
}
/** the days a build makes: the plan week (default), the first N days, chosen dates, or the whole quantity */
export type BuildDays = { mode: "week" } | { mode: "all" } | { mode: "first"; n: number } | { mode: "dates"; dates: string[] };
export interface NestTotals {
  sheets: number; lower_bound: number; scrap_pct: number; programs: number; pulled_pcs: number; util_pct: number;
  expected_gap: { sheets_over_bound: number; pct_over_bound: number; typical_pct: number; note: string };
}
export interface PreviewPart { model: string; assy: string; part: string; qty: number; pulled_from: string }
export interface PreviewSheet {
  day: string; machine: string; mat: string; thk: number; size: string; n: number; of: number; layout: string; util: number; parts: PreviewPart[];
  /** the pieces as rectangles [x, y, w, h, index in parts] (mm, origin bottom-left) for the sheet picture; missing on older previews */
  rects?: [number, number, number, number, number][];
}
export interface PreviewBlock { day: string; machine: string; mat: string; thk: number; size: string; edge: number; layout: string; sheets: number; lower_bound: number; programs: number; pulled_pcs: number }
/** D081 rough nesting preview of a plan (rectangles, no drawing) + D082 the days the plan built */
export interface NestPreview {
  available: boolean; days: { day: string; date: string }[];
  method?: string; totals?: NestTotals; sheets?: PreviewSheet[]; blocks?: PreviewBlock[]; seconds?: number;
  /** the sheets carry their piece rectangles (pictures); can_draw = an older preview whose pictures can still be drawn */
  pictures?: boolean; can_draw?: boolean;
}

/** ADR 0067 one day of a Fit-the-nesting plan as the operator will meet it. sheets = the rule's net sheets; expected =
 *  the rough nesting's own figures for a day the build made (null = a day it did not make, or no rough nesting yet). */
export interface PlanFitDay {
  day: string; date: string; sheets: number;
  /** units cut on this day earlier than Batch by model had them, and units over the day limit (on purpose) */
  ahead: Partial<Record<Assy, number>>; over: Partial<Record<Assy, number>>;
  expected: { sheets: number; use_pct: number | null; programs: number; change_h: number } | null;
  flags: ("low_use" | "over_limit")[];
}
/** a set the sheets limit moved later than Batch by model had it */
export interface PlanFitLater { model: string; so: string; mo: string; assy: string; units: number; was: string; now: string }
/** ADR 0067 /api/plan/fit: available false = a plan of another method */
export interface PlanFit {
  available: boolean; sheets_per_day?: number; change_min?: number;
  ahead_units?: Partial<Record<Assy, number>>; later_sets?: number; later?: PlanFitLater[]; days_before?: number; days_after?: number;
  days?: PlanFitDay[]; warnings?: string[];
  /** ADR 0069 the plan's own inputs and their price; null = the plan has none */
  picks?: PlanPicks | null;
}
export interface ReplanCut { date: string; day: string; units: number }
/** a line whose days or units the re-plan changed: more = units the accepted plan had not cut, fewer = units cut ahead,
 *  sooner / later = the day the line ends, days = other days with the same end; ends = the day the line ends against
 *  the accepted plan, whatever its units (the totals' sooner / later count it) */
export interface ReplanLine extends LineRef {
  assy: Assy; units_before: number; units_after: number; change: "more" | "fewer" | "sooner" | "later" | "days";
  ends: "sooner" | "later" | "same";
  before: ReplanCut[]; after: ReplanCut[];
}
/** units per assembly of the accepted plan's day (before) and the re-plan's (after); date "" = past the week */
export interface ReplanDay { date: string; day: string; before: Record<Assy, number>; after: Record<Assy, number> }
export interface ReplanMoved {
  days: ReplanDay[]; lines: ReplanLine[];
  totals: { lines: number; sooner: number; later: number; more_units: number; fewer_units: number };
}
/** the plan a re-plan plans again: it keeps frozen_day and the days before it, the re-plan starts on first_day.
 *  moved = null while that plan's folder is gone. */
export interface ReplanOf { plan: string; path: string | null; frozen_day: string; first_day: string; moved: ReplanMoved | null }
/** ADR 0072 /api/plan/replan, a plan's re-plan side: `offer` = it is an accepted plan of the method Fit the nesting,
 *  `ok` = it can be planned again now (else `reason`), with the day it keeps (frozen_day), the re-plan's first day and
 *  the units the re-plan would take; replaced_by = the accepted re-plan that took its later days over; of = the plan
 *  this one plans again (it is a re-plan), else null. */
export interface PlanReplan {
  offer: boolean; ok: boolean; reason: string | null; plan?: string;
  frozen_day?: string | null; first_day?: string | null; units?: Partial<Record<Assy, number>> | null;
  replaced_by?: string; replaced_by_path?: string | null; kept_until?: string;
  of: ReplanOf | null;
  /** D253: what changed in the plan it was made from */
  change?: { plan: string; path: string; way: WayId; change: Asked; /** Not accepted yet: the last day it can be */ accept_by?: string | null } | null;
}
/** a line of the plan's own inputs as the plan cut it: its units per assembly, its first and last cutting day, and its
 *  units cut after their cutting due (a typed oven day: after that day's cutting due) */
export interface PickedLine extends LineRef { units: Partial<Record<Assy, number>>; first_day: string; last_day: string; late: number }
export interface PlanPicks {
  orders_first: PickedLine[];
  /** day = the oven day typed, cut_due = its cutting due, sheet_due = the cutting dues the sheet gave the line */
  oven_days: (PickedLine & { day: string; cut_due: string; sheet_due: string[] })[];
  /** picked lines the plan has nothing to cut for (cut already, left out by the build): the plan is made without them */
  left_out: LineRef[];
  /** units cut after their cutting due: in this plan (a line with a typed oven day: after that day's cutting due), and in
   *  the same plan without these inputs */
  late_units: number; late_units_without: number;
  /** the order lines with more late units than without these inputs */
  later: (LineRef & { late: number; late_without: number })[];
}

export interface RunStartBody {
  demand_id: string; start_date: string; first: string[];
  per_day_units?: DayUnits | null;
  nesting: boolean; tracker_id?: string | null; scenario?: Scenario | null;
  /** after a good release check the server starts the nesting of this plan by itself */
  then_nest?: boolean;
  /** nesting choices of this run, written to nest_settings.json before the build starts */
  nest_settings?: NestValues | null;
  /** D067: cutting due = weekly plan date minus this many days */
  lead_days?: number;
  /** D068: the WEEK-nn sheet of a weekly plan workbook (null = the newest) */
  sheet?: string | null;
  plan_method?: PlanMethod; build_days?: BuildDays;
  /** D190 plan_method manual: Beda's layout */
  manual_days?: Layout | null;
  /** ADR 0067 plan_method fit_nesting only (the server refuses it with another method) */
  fit?: FitSettings | null;
}

// ---------------------------------------------------------------- D190 manual plan
/** the numbers a plan is compared on (estimate before nesting) */
export interface ManualSummary {
  complete_sets_week: number; complete_sets_total: number; complete_sets_per_day: Record<string, number>; late_units: number;
  late_unit_days: number; issued: number; waste: number; overflow_units: number; days: number;
}
export interface ManualIssue {
  level: "error" | "warning"; rule: string; text: string; date: string | null; model: string | null; so: string | null; mo: string | null;
  assy: string | null; units: number | null;
}
export interface ManualCompareRow { measure: keyof ManualSummary; manual: number; best: number; delta: number; better: "higher" | "lower" }
export interface ManualCheck {
  ok: boolean; errors: number; warnings: number; issues: ManualIssue[]; summary: ManualSummary; per_day: SimDay[];
  compare: { best: AutoPlanMethod; rows: ManualCompareRow[] };
}
export interface ManualSession {
  session_id: string; days: ManualDay[]; lines: ManualLine[]; best: AutoPlanMethod; seconds: number;
  methods: Record<AutoPlanMethod, { layout: Layout; summary: ManualSummary; per_day: SimDay[] }>;
  draft: { layout: Layout; saved: string; note: string } | null;
  params: { start_date: string; week_end: string | null; per_day_units: Record<Assy, number> };
  weekly_plan?: { blocked?: { model: string; so: string; mo: string; assy: string; units: number; reason: string }[]; warnings?: string[] };
}
export interface ManualStatus { session_id: string; running: boolean; ready: boolean; error?: string }
export interface ManualStartBody { demand_id: string; start_date: string; first: string[]; tracker_id?: string | null; lead_days?: number; sheet?: string | null; per_day_units?: DayUnits | null; scenario?: Scenario | null }

// ---------------------------------------------------------------- simulation
export interface SimKpis {
  /** sets: the pieces of work the scheduler places (TN + TC + CF of a unit is one, its CB another), NOT complete units:
   *  a screen shows completeSets() of lib/simFigures */
  days: number; sets: number; issued: number; net: number; waste: number; blocks: number; late_units: number;
  late_unit_days: number; max_late_days: number; units_with_due: number; units_without_due: number; avg_set_day: number;
  obj_delivery: number; obj_sets: number; obj_sheets: number;
  /** ADR 0056: the What-if's lasers down and the plate thicknesses no laser up cuts per date */
  laser_down?: { windows: { machine: string; start: string; end: string }[]; closed: Record<string, number[]> } | null;
}
export interface SimDay {
  /** complete_sets: the units whose last assembly is cut this day; sets: as in SimKpis */
  day: string; date: string; sets: number; complete_sets?: number; issued: number; net: number; blocks: number; waste: number; late_units: number; capacity: number;
  /** ADR 0067 (Fit the nesting): the units of later days this day cuts over its day limit, per assembly */
  ahead?: Partial<Record<Assy, number>>;
}
export interface SimLate { day: string; model: string; so: string; assy: string; set_k: number; due: string; late_days: number }
export interface SimPlan { kpis: SimKpis; per_day: SimDay[]; sets_plan: { model: string; day: string; sets: number }[]; late: SimLate[]; seed: string; score: number; weights?: number[] }
export interface SimMoved { model: string; so: string; assy: string; day: string; base: number; scenario: number }
/** ADR 0056: one laser's work on one day (minutes by the laser parameters, provisional) */
export interface SimLaserDay { day: string; laser: string; name: string; sheets: number; pieces: number; minutes: number; down?: boolean }
export interface SimNotCut { day: string; model: string; thk: number; sheets: number; pieces: number; why: string }
export interface SimLaserPlan {
  lasers: SimLaserDay[]; not_cut: SimNotCut[];
  /** only when the What-if was asked to nest (Repeat + fill, rectangles) */
  nest?: { totals: { sheets: number; util_pct: number; scrap_pct: number } | null; by_day: { day: string; laser: string; sheets: number }[] };
}
/** what the hours rest on (engine cut_time.Timer.notes); params false = no laser parameters, no hours */
/** handling_min: each laser's minutes a 1220 x 2440 sheet, from machines.csv (#526, ADR 0068; 0 = none; absent on a build made before it) */
export interface SimLaserNotes { source: string; speed_pct: Record<string, number>; handling_min?: Record<string, number>; estimated: string[]; params: boolean }
export type SimLasers = { base: SimLaserPlan; scenario?: SimLaserPlan; notes?: SimLaserNotes | null; error?: undefined } | { error: string };
export interface SimResult { base: SimPlan; scenario: SimPlan; moved: SimMoved[]; seconds: number; need_rows?: number; lasers?: SimLasers }
export interface SimParams {
  demand_file: string; tracker_file: string | null; start_date: string; priority_first: string[];
  scenario: Scenario; demand_id?: string; tracker_id?: string | null;
}
export interface SimStatus { sim_id: string | null; running: boolean; result?: SimResult; params?: SimParams; error?: string }
export interface SimStartBody { demand_id: string; start_date: string; first: string[]; tracker_id?: string | null; scenario?: Scenario | null; lead_days?: number; sheet?: string | null; per_day_units?: DayUnits | null; nest?: boolean; fit?: FitSettings | null }

export interface CompareKpis extends SimKpis { complete_sets_total?: number; complete_sets_per_day?: number; due_infeasible_sets?: number }
export interface CompareRow {
  objective: ComparePlanMethod; plan_method: ComparePlanMethod; running: boolean; kpis?: CompareKpis; per_day?: SimDay[]; score?: number; seed?: string; error?: string;
  /** D081 the totals of this plan's rough nesting (Repeat + fill, ADR 0073) */
  nest?: NestTotals | null; seconds?: number; nest_seconds?: number;
}
export interface CompareStatus { compare_id: string | null; running: boolean; rows: CompareRow[]; params?: SimParams | null }
export interface CompareStartBody { demand_id: string; start_date: string; first: string[]; tracker_id?: string | null; lead_days?: number; sheet?: string | null; per_day_units?: DayUnits | null; fit?: FitSettings | null }

// ---------------------------------------------------------------- backlog (Beda 03-12: rolling carry-over)
/** open units of released plans that the next plan takes first */
export interface BacklogPlan { plan_id: string; source_plan: string; units: Record<Assy, number>; oldest_due: string | null }
/** cut_pcs (ADR 0071): the pieces of the row's open units cut already (the papers, an older nesting): the next plan leaves them out */
export interface BacklogRow { plan_id: string; model: string; so: string; mo: string; assy: Assy | string; open_units: number; due: string | null; cut_pcs?: number; [k: string]: unknown }
/** an accepted plan whose actual cut units are not entered yet (the next plan waits for them) */
export interface PendingActuals { plan_id: string; source_plan: string; rows: number; units: number; excel?: string | null;
  /** its folder was deleted (before D223 refused it): where it went, null when not known */
  deleted_to?: string | null }
/** live_error: why the plans still running could not be read (their days to come show as open) */
export interface Backlog { plans: BacklogPlan[]; rows: BacklogRow[]; total: Record<Assy, number>; cut_pcs?: number; pending?: PendingActuals[]; live_error?: string | null }

// ---------------------------------------------------------------- actual cuts of an accepted plan (Beda 03-12)
export interface ActualRow {
  plan_id: string; model: string; so: string; mo: string; assy: Assy; planned_units: number; cut_units: number; open_units: number;
  in_workshop: number; overflow: number; status: "open" | "carried" | "closed"; cut_source: string; entered: boolean; editable: boolean;
  carried_to_plan: string | null; actual_at: string | null;
  /** Units later plans took from the row while it stays open (ADR 0032): a cut is 0..planned − carried. */
  carried_units?: number;
}
export interface Actuals { plan_id: string; accepted: boolean; entered: boolean; rows: ActualRow[]; totals: Record<Assy, { planned: number; in_workshop: number }>;
  /** a mark of these records: sent back with the save, which is refused (409) when they changed since */
  seen: string }
/** what a filled file of actual cuts does, or why it is not taken (core/cut_import.py apply). ok false = nothing is written;
 *  row null = an open row of the plan that is not in the file; cut_before null = not entered yet */
export interface CutsReport {
  plan_id: string; ok: boolean; stale: boolean; dry_run: boolean; applied: boolean; updated: number;
  errors: { row: number | null; model: string; so: string; mo: string; assy: string; error: string }[];
  rows: { model: string; so: string; mo: string; assy: string; planned_units: number; cut_before: number | null; cut: number; open_before: number; open_after: number }[];
  units: { cut_before: number; cut: number; open_before: number; open_after: number } | null;
}
/** what a file of counts does to the projects, or which rows stop it (core/project_counts.py) */
export interface CountsReport {
  ok: boolean; dry_run: boolean; applied: boolean; same: number;
  errors: { row: number | null; model: string; error: string }[];
  projects: { model: string; version: number; parts: number; open_before: number; open_after: number }[];
}
export interface ActualCut { model: string; so: string; mo: string; assy: string; cut: number }

// ---------------------------------------------------------------- capacity of a plan (library machines vs the plan's load)
export interface CapResource {
  id: string; name: string; kind: "machine" | "assembly"; unit: string; confidence: string; source: string;
  load: number; capacity: number; util: number | null; peak_day: string | null; peak_util: number | null; over_days: number; no_capacity?: boolean;
}
export interface CapCell { day: string; resource: string; load: number; capacity: number | null; util: number | null; no_capacity?: boolean }
/** D211 batch per model: one model's options of K (units cut together on every thickness) */
export interface BatchOption { k: number; sheets: number; sheet_area_m2: number; util_pct: number; scrap_pct: number; programs: number }
export interface BatchModel {
  model: string; units: number; best_k: number | null; picked: number | null; used_k: number | null; options: BatchOption[];
  /** each thickness its own kit size (the rule before D211), for comparison */
  today: { sheets: number; util_pct: number; scrap_pct: number; programs: number };
}
export interface BatchSplit { model: string; assy: string; units: number; days: string[] }
export type PlanBatch = { available: false } | { available: true; models: BatchModel[]; split: BatchSplit[]; nested: boolean };

export interface PlanCapacity {
  days: string[]; dates: Record<string, string | null>; resources: CapResource[]; cells: CapCell[]; notes: string[];
  bottleneck: { resource: string; name: string; day: string; util: number | null } | null;
  overflow: { model: string; so: string; mo: string; assy: string; demand: string; units: string }[];
}
/** one row of the engine's backlog_conflicts.csv: the workbook and the backlog give different units for one
 *  SO / MO / assembly (the build used the workbook value). CSV values arrive as text. */
export interface BacklogConflict { plan_id: string; model: string; so: string; mo: string; assy: string; backlog_units: string; workbook_units: string; note: string }
/** D186 one row of the engine's balance_trimmed.csv: the workbook's balance was larger than the app's open units (cut after
 *  the workbook was issued); the build used the smaller. Information only. */
export interface BalanceTrimmed { plan_id: string; model: string; so: string; mo: string; assy: string; file_balance: string; app_open: string; used: string; note: string }
export interface BacklogResolveBody { plan_id: string; model: string; so: string; mo: string; assy: string; keep: "workbook" | "backlog" }

/** would a delete go through; actuals = the accepted plan's Excel, whose Actual cuts tab is the way on */
export interface DeleteCheck { ok: boolean; reason: string | null; actuals: string | null }

// ---------------------------------------------------------------- the calls
export class ApiError extends Error {
  /** `body`: the whole answer, where it says more than its words */
  constructor(message: string, public status: number, public body: unknown = null) { super(message); }
}

/** D084: the pages and the API live under this prefix (/planning); "" = served at the root */
export const BASE = process.env.NEXT_PUBLIC_BASE_PATH ?? "";
const at = (url: string) => (url.startsWith("/") ? BASE + url : url);

async function call<T>(url: string, init?: RequestInit): Promise<T> {
  let r: Response;
  try {
    r = await fetch(at(url), { cache: "no-store", ...init });
  } catch {
    throw new ApiError("The planner does not answer. Try again in a moment", 0);
  }
  const text = await r.text();
  let j: unknown = null;
  try { j = text ? JSON.parse(text) : null; } catch { /* not JSON */ }
  if (!r.ok) {
    const msg = j && typeof j === "object" && "error" in j ? String((j as { error: unknown }).error) : r.statusText || `HTTP ${r.status}`;
    throw new ApiError(msg, r.status, j);
  }
  if (j === null && text) throw new ApiError("Unreadable response from the app server", r.status);
  return j as T;
}
const q = (v: string) => encodeURIComponent(v);
const post = <T>(url: string, body: unknown) =>
  call<T>(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
const upload = async <T>(url: string, file: File) => {
  const no = tooLarge(file);
  if (no) throw new ApiError(no, 413);
  return call<T>(url, { method: "POST", headers: { "X-Filename": encodeURIComponent(file.name) }, body: await file.arrayBuffer() });
};

// ---------------------------------------------------------------- nesting settings
export interface NestChoice { value: string; label: string }
export interface NestOption {
  key: string; label: string; type: "choice" | "sheet_limit" | "number" | "bool" | "text"; group: string;
  default: string | number | boolean | null; choices: NestChoice[]; unit?: string; min?: number; max?: number; step?: number;
  help?: string; in_file: boolean;
  /** library rule id (tx_nest_rules.csv): shown, never changed from the app */
  readonly?: string;
}
export type NestValues = Record<string, string | number | boolean>;
export interface NestSettings { file: string; exists: boolean; modified: string | null; values: NestValues; schema: NestOption[]; changed?: boolean }

export const api = {
  ping: () => call<{ app: string; version: string; open_folder?: boolean }>("/api/ping"),
  plans: () => call<PlanListItem[]>("/api/plans"),
  plan: (path: string) => call<Plan>(`/api/plan?path=${q(path)}`),
  nesting: (path: string) => call<Nesting>(`/api/nesting?path=${q(path)}`),
  freeModels: () => call<string[]>("/api/free_nest/models"),
  freeParts: (model: string, draft = false) => call<{ model: string; parts: FreePart[]; draft?: FreeDraft }>(`/api/free_nest/parts?model=${q(model)}${draft ? "&draft=1" : ""}`),
  freeStock: () => call<{ sheets: CountedSheet[]; unread: string[] }>("/api/free_nest/stock"),
  freeJobs: () => call<{ running: boolean; jobs: FreeJob[] }>("/api/free_nest/jobs"),
  freeResult: (id: string) => call<FreeResult>(`/api/free_nest/result?id=${q(id)}`),
  freeStart: (lines: FreeLine[], asked?: NestAsked, edges?: Edges) => post<{ id: string; ids: string[] }>("/api/free_nest/start", startBody(lines, asked, edges)),
  /** What a free nesting nested, as it was given. */
  freeLines: (id: string) => call<{ lines: FreeLine[]; draft?: Record<string, string>; orders?: FreeOrder[]; mix?: FreeMix; first?: FreeFirst[]; sheets?: { mat: string; thk: number; sheet: string }[]; wishes?: FreeWish[]; stock?: boolean; edge?: number | null }>(`/api/free_nest/lines?id=${q(id)}`),
  freeOperator: (id: string) => call<{ programs: OperatorProgram[] }>(`/api/free_nest/operator?id=${q(id)}`),
  freeStop: (id: string) => post<{ ok: boolean }>("/api/free_nest/stop", { id }),
  freeDelete: (id: string) => post<{ moved_to: string[] }>("/api/free_nest/delete", { id }),
  /** a nest changed by hand; `nest` = a free nesting's id or a nested plan's path */
  handList: (nest: string) => call<{ blocks: HandListed[] }>(`/api/hand_nest/list?nest=${q(nest)}`),
  handState: (nest: string) => call<HandState>(`/api/hand_nest/state?nest=${q(nest)}`),
  handOpen: (nest: string, block: string) => call<HandOpen>(`/api/hand_nest/open?nest=${q(nest)}&block=${q(block)}`),
  handDo: (b: HandDo & { nest: string; block: string; rev?: number; version?: number; only?: number[]; before?: boolean }) => post<HandNow>("/api/hand_nest/do", b),
  handSave: (b: { nest: string; block: string; rev?: number; yes?: string[]; keep?: boolean; note?: string; again?: boolean }) => post<HandSaved>("/api/hand_nest/save", b),
  handNest: (nest: string, cutOk = false) => post<{ run_id: string; folder: string }>("/api/hand_nest/nest", { nest, ...(cutOk ? { cut_ok: true } : {}) }),
  openFolder: (path: string) => post<{ ok: boolean }>("/api/open_folder", { path }),
  demand: () => call<DemandFile[]>("/api/demand"),
  demandPreview: (id: string, sheet?: string) => call<DemandPreview>(`/api/demand/preview?id=${q(id)}${sheet ? `&sheet=${q(sheet)}` : ""}`),
  uploadDemand: (f: File) => upload<{ id: string }>("/api/demand/upload", f),
  trackers: () => call<TrackerFile[]>("/api/trackers"),
  uploadTracker: (f: File) => upload<{ id: string }>("/api/tracker/upload", f),
  runStart: (b: RunStartBody) => post<{ run_id: string; folder: string }>("/api/run/start", b),
  /** stops this build and all it started; 409 when it does not run any more */
  runCancel: (run_id: string) => post<{ run_id: string; status: string }>("/api/run/cancel", { run_id }),
  runStatus: () => call<RunStatus>("/api/run/status"),
  simStart: (b: SimStartBody) => post<{ sim_id: string }>("/api/sim/start", b),
  simStatus: (id?: string) => call<SimStatus>(`/api/sim/status${id ? `?id=${q(id)}` : ""}`),
  sims: () => call<string[]>("/api/sims"),
  /** Beda 03-12: nothing is erased, the file / folder is moved to 98_Backup/<date>_deleted (audit row) */
  deletePlan: (path: string) => post<{ moved_to: string[]; whole_folder: boolean; runs: string[] }>("/api/plan/delete", { path }),
  /** D223: an accepted plan is not deleted; asked when the dialog opens, and the delete itself refuses too */
  deletePlanCheck: (path: string) => call<DeleteCheck>(`/api/plan/delete_check?path=${q(path)}`),
  deleteRunCheck: (run_id: string) => call<DeleteCheck>(`/api/run/delete_check?run_id=${q(run_id)}`),
  deleteRun: (run_id: string) => post<{ runs: string[] }>("/api/run/delete", { run_id }),
  deleteUpload: (kind: "demand" | "tracker", id: string) => post<{ moved_to: string[] }>("/api/upload/delete", { kind, id }),
  /** Beda 03-12 two-step flow: the plan first (scheduler only), then nesting on it. 400 + message when not possible. */
  /** `cutOk`: also where sheets of those days are recorded as cut (refused otherwise, `cutAlready`) */
  nestPlan: (path: string, nest_settings?: NestValues | null, days?: string[] | null, cutOk = false) =>
    post<{ run_id: string; folder: string }>("/api/plan/nest", { path, nest_settings: nest_settings ?? null, days: days ?? null, ...(cutOk ? { cut_ok: true } : {}) }),
  /** #376 the DXF files of a plan nested before the DXF export (or whose export failed), from its own nesting files */
  makeDxf: (path: string) => post<{ started: boolean }>("/api/plan/dxf", { path }),
  planNestPreview: (path: string) => call<NestPreview>(`/api/plan/nest_preview?path=${q(path)}`),
  planFit: (path: string) => call<PlanFit>(`/api/plan/fit?path=${q(path)}`),
  planReplan: (path: string) => call<PlanReplan>(`/api/plan/replan?path=${q(path)}`),
  /** ADR 0072 "Re-plan from recorded production": a new plan of the accepted plan's own inputs. 400 + message when not possible. */
  replanPlan: (path: string, cutOk = false) => post<{ run_id: string; folder: string }>("/api/plan/replan", { path, ...(cutOk ? { cut_ok: true } : {}) }),
  drawNestPreview: (path: string) => post<{ redrawn: boolean; sheets?: number }>("/api/plan/nest_preview/draw", { path }),
  planBatch: (path: string) => call<PlanBatch>(`/api/plan/batch?path=${q(path)}`),
  /** D211 Beda's batch sizes {model: K} (0 = back to the best): the same plan is built again with them */
  rebatch: (path: string, picks: Record<string, number>) => post<{ run_id: string; folder: string }>("/api/plan/batch", { path, picks }),
  /** the filled file of actual cuts: a trial says what it would do, only `dryRun` false writes (E5) */
  cutsByFile: (planId: string, f: File, dryRun: boolean) => upload<CutsReport>(`/api/plan/cuts?plan=${q(planId)}&dry_run=${dryRun}`, f),
  /** the lines cut after their due, out of the plan's own late.csv (Plan.files) */
  lateUnits: async (path: string) => {
    const r = await fetch(urls.download(path), { cache: "no-store" });
    if (!r.ok) throw new ApiError(((await r.json().catch(() => null)) as { error?: string } | null)?.error ?? r.statusText, r.status);
    return parseLate(await r.text());
  },
  planCapacity: (path: string) => call<PlanCapacity>(`/api/plan/capacity?path=${q(path)}`),
  planActuals: (path: string) => call<Actuals>(`/api/plan/actuals?path=${q(path)}`),
  saveActuals: (path: string, cuts: ActualCut[], seen: string) => post<{ updated: number; open_units: Record<Assy, number>; now: Actuals }>("/api/plan/actuals", { path, cuts, seen }),
  /** would an accept of this plan go through now (the accept's own checks, read only)? */
  acceptCheck: (path: string) => call<{ ok: boolean; reason: string | null }>(`/api/plan/accept_check?path=${q(path)}`),
  /** Beda accepts a nested RELEASE OK plan: its open units become backlog for the next plan. 400 = not acceptable
   *  (preview, not built by the app, release not OK), 409 = already accepted; both carry a message. */
  acceptPlan: (path: string) => post<{ recorded: number; carried: number; workbook: number; conflicts: number; pieces: number }>("/api/plan/accept", { path }),
  backlog: () => call<Backlog>("/api/backlog"),
  backlogConflicts: (path: string) => call<BacklogConflict[]>(`/api/plan/backlog_conflicts?path=${q(path)}`),
  balanceTrimmed: (path: string) => call<BalanceTrimmed[]>(`/api/plan/balance_trimmed?path=${q(path)}`),
  /** Beda's choice on a conflict (audit-logged on the server) */
  resolveBacklog: (b: BacklogResolveBody) => post<Record<string, string>>("/api/backlog/resolve", b),
  manualStart: (b: ManualStartBody) => post<{ session_id: string }>("/api/manual/start", b),
  manualFind: (b: ManualStartBody) => post<{ session_id: string | null }>("/api/manual/find", b),
  manualStatus: (id: string) => call<ManualStatus>(`/api/manual/status?id=${q(id)}`),
  manualSession: (id: string) => call<ManualSession>(`/api/manual/session?id=${q(id)}`),
  manualCheck: (id: string, layout: Layout) => post<ManualCheck>("/api/manual/check", { session_id: id, layout }),
  /** saved = the `saved` stamp of the draft this layout was made from (null = there was none): 409 when another screen saved since */
  manualSave: (id: string, layout: Layout, saved: string | null) => post<{ stamp: string }>("/api/manual/save", { session_id: id, layout, if_saved: saved }),
  compareStart: (b: CompareStartBody) => post<{ compare_id: string }>("/api/compare/start", b),
  compareStatus: (id?: string) => call<CompareStatus>(`/api/compare/status${id ? `?id=${q(id)}` : ""}`),
  nestSettings: () => call<NestSettings>("/api/nest_settings"),
  saveNestSettings: (values: NestValues) => post<NestSettings>("/api/nest_settings", { values }),
};

// Projects (core/projects.py): a model's combined drawing. An answer gives the whole new view back.
export const projects = {
  list: () => call<List>("/api/projects/list"),
  one: (model: string, version: number | null) => call<View>(`/api/projects/one?model=${q(model)}${version ? `&version=${version}` : ""}`),
  lines: (model: string, version: number, part: string) => call<{ seen: number; off: Off; box: Part["box"]; lines: PartLine[] }>(`/api/projects/lines?model=${q(model)}&version=${version}&part=${q(part)}`),
  reading: (id: string) => call<Reading>(`/api/projects/reading?id=${q(id)}`),
  upload: (f: File) => upload<{ id: string }>("/api/projects/upload", f),
  keep: (id: string, model: string) => post<{ model: string; version: number; same: boolean }>("/api/projects/keep", { id, model }),
  drop: (id: string) => post<{ ok: boolean }>("/api/projects/drop", { id }),
  answer: (model: string, version: number, answers: Answer[]) => post<View>("/api/projects/answer", { model, version, answers }),
  confirm: (model: string, version: number, sign: string) => post<View>("/api/projects/confirm", { model, version, sign }),
  /** the filled file of counts: a trial says what it would do, only `dryRun` false writes */
  countsByFile: (f: File, dryRun: boolean) => upload<CountsReport>(`/api/projects/counts?dry_run=${dryRun}`, f),
  /** version 0 = today's data again; seen: the one the page showed as in use */
  use: (model: string, version: number, seen: number | null) => post<View>("/api/projects/use", { model, version, seen }),
  /** a confirmed or an earlier version as a new one; `newest`: the newest version the page knows */
  change: (model: string, version: number, newest: number) => post<{ model: string; version: number }>("/api/projects/change", { model, version, newest }),
  file: (model: string, version: number) => `${BASE}/api/projects/file?model=${q(model)}&version=${version}`,
};

type PlateId = { material: string; thk: number; sheet: string };
/** Today: the plate, and the programs of a plan's day (core/today.py) */
export const today = {
  view: (plan: string | null, day: string | null, order: CutOrder) => call<TodayView>(`/api/today?order=${order}${plan ? `&plan=${q(plan)}` : ""}${day ? `&day=${q(day)}` : ""}`),
  moves: () => call<{ moves: PlateMove[] }>("/api/today/stock"),
  /** count null = not followed any more; `seen` = the mark of the figure it was typed over */
  count: (r: PlateId, count: number | null, seen: string | null) => post<{ have: number | null }>("/api/today/stock", { material: r.material, thk: r.thk, sheet: r.sheet, count, seen }),
  received: (r: PlateId, received: number, seen: string | null) => post<{ have: number | null }>("/api/today/stock", { material: r.material, thk: r.thk, sheet: r.sheet, received, seen }),
  done: (plan: string, program: string, sheets: number | null, minutes: number | null, cut_before: number) =>
    post<{ id: number; sheets: number; left: number; have: number | null }>("/api/today/done", { plan, program, sheets, minutes, cut_before }),
  time: (id: number, minutes: number | null) => post<unknown>("/api/today/time", { id, minutes }),
  undo: (id: number) => post<{ program: string; sheets: number }>("/api/today/undo", { id }),
  papers: (plan: string, programs: string[], order: CutOrder) => `${BASE}/api/today/papers?plan=${q(plan)}&order=${order}&names=${programs.map(q).join(",")}`,
};
/** A plan that something changes in: a laser down, an urgent order (core/plan_change.py) */
export const change = {
  view: (path: string) => call<ChangeView>(`/api/change?path=${q(path)}`),
  start: (path: string, asked: Asked, cutOk: boolean) => post<{ id: string }>("/api/change/start", { path, ...asked, ...(cutOk ? { cut_ok: true } : {}) }),
  status: (id: string) => call<ChangeStatus>(`/api/change/status?id=${q(id)}`),
  build: (id: string, way: WayId, thenNest: boolean) => post<{ run_id: string }>("/api/change/build", { id, way, then_nest: thenNest }),
};
/** The server asks first: sheets of that day are cut already. */
export const cutAlready = (e: unknown) => e instanceof ApiError && !!(e.body as { cut_already?: boolean } | null)?.cut_already;

/** URLs the browser opens itself (downloads, images). */
export const urls = {
  download: (path: string) => `${BASE}/api/download?path=${q(path)}`,
  cutsTemplate: (planId: string) => `${BASE}/api/plan/cuts/template?plan=${q(planId)}`,
  projectCounts: () => `${BASE}/api/projects/counts`,
  dayExcel: (path: string, day: string) => `${BASE}/api/day_excel?path=${q(path)}&day=${q(day)}`,
  image: (path: string) => `${BASE}/api/image?path=${q(path)}`,
};

/** Fetch a file and hand it to the browser as a download (keeps the page; reports the server's error). */
export async function downloadFile(url: string, filename: string) {
  const r = await fetch(url, { cache: "no-store" });
  if (!r.ok) {
    let msg = r.statusText;
    try { msg = (await r.json()).error ?? msg; } catch { /* keep */ }
    throw new ApiError(msg, r.status);
  }
  const blob = await r.blob();
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = filename;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1500);
}
