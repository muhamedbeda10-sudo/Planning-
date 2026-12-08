import type { Layout, ManualDay, ManualLine } from "./manual";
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
}
export interface ProfileRow {
  Day: string; Machine: string; "Model (BOM)": string; MO: string | null; Assy: string; Part: string; Size: string;
  Units: number | null; "Qty (pcs)": number | null; Note: string | null;
}
export interface FinRow {
  Day: string; Machine: string; "Model (BOM)": string; MO: string | null; Assy: string; Part: string; Size: string;
  Units: number | null; Panels: number | null;
}
export interface Plan {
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
  check: PlanCheck;
  check_path: string | null;
  flags_path: string | null;
  day_excel: boolean;
}

// ---------------------------------------------------------------- nesting
/** dxf = cut-ready DXF of the layout (one cutting program, cut `sheets` times); dxf_check = its pieces on the red CHECK layer. */
export interface NestLayout { layout: number; sheets: number | null; pieces: number | null; image: string | null; dxf?: string | null; dxf_check?: number; dxf_check_text?: string }
export interface NestBlock {
  tab: string; machine: string; material: string; thk_mm: number; sheet: string;
  net_sheets: number; issue_sheets: number; raised_from_net: string | null; expected_sheets: number; drawn_sheets: number;
  layouts: number; util_used_pct: number; util_source: string; drawing_util_pct: number; pieces: number;
  real_outline_pct: number; edge_mm: number; review: boolean; review_text: string; pulled_in_pieces: number;
  remnant_sheets: number; offcuts: number; offcut_m2: number; images: string[]; layout_list: NestLayout[];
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
export interface NestDay { day: string; nest_day: string; summary: NestSummary; pulls_in: NestPull[]; images_overwritten: boolean; blocks: NestBlock[]; dxf_zip?: string | null }
export type Nesting =
  | { available: false; reason: string; plan?: string; engine?: string | null }
  | {
      available: true; plan: string; source: string; files: Record<string, string>; engine: string | null; mode: string | null;
      true_shapes: boolean; days: NestDay[]; total: NestSummary & { pull_pieces: number; pull_sheets: number }; warnings: string[];
    };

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
  /** 'weekly_plan' = Beda's weekly plan workbook (D068): demand + due dates in one file */
  kind?: "weekly_plan" | string;
  /** sheets = every WEEK-nn sheet of the workbook, newest first */
  weekly?: { sheet: string; sheets: string[]; week: number; oven_days: string[]; orders: number; balances: number;
    undated: { model: string; mo: string; row: number }[]; not_in_library: { model: string; mo: string; row: number }[] };
}
export interface RunRow {
  run_id: string; created_at: string; demand_file: string; mode: "auto" | "sets" | "sheets" | string; per_day: string;
  start_date: string; priority_first: string; nesting: "yes" | "no" | string; folder: string;
  status: "running" | "done" | "release_failed" | "failed" | string; exit_code: string; seconds: string; excel: string; release: string;
  /** why the build is not done (stopped, or the release check failed / gave no verdict) */
  error?: string;
}
export interface RunStatus { running: boolean; run_id: string | null; started: string | null; log: string; runs: RunRow[] }

export type Preset = "balanced" | "delivery" | "sets" | "sheets";
export type Weights = Preset | [number, number, number];
export interface UrgentOrder { model: string; so: string; TN?: number; CB?: number; TC?: number; CF?: number; due: string }
/** complete units of each assembly cut per day (engine contract 03-12; a missing assembly uses default) */
export type DayUnits = Partial<Record<"default" | Assy, number>>;
/** one day's own limit (holiday = 0, short day = 15) */
export interface CapacityChange { date: string; units: Partial<Record<Assy, number>> }
export interface Shortage { material: string; thk: number; size: string; until: string }
export interface Scenario { urgent?: UrgentOrder[]; capacity?: CapacityChange[]; shortage?: Shortage[] }

// ---------------------------------------------------------------- D079-D082 plan / nesting methods, build days
export type AutoPlanMethod = "as_file" | "by_model" | "complete_sets" | "least_scrap";
/** D124: manual = Beda's own layout (manual_days), checked by the engine like a method's plan */
export type PlanMethod = AutoPlanMethod | "manual";
export type NestMethod = "operator" | "repeat_fill" | "hybrid" | "auto";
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
  method?: NestMethod; totals?: NestTotals; sheets?: PreviewSheet[]; blocks?: PreviewBlock[]; seconds?: number;
  /** the sheets carry their piece rectangles (pictures); can_draw = an older preview whose pictures can still be drawn */
  pictures?: boolean; can_draw?: boolean;
}

export interface RunStartBody {
  demand_id: string; mode: "auto" | "sets"; per_day?: number; start_date: string; first: string[];
  per_day_units?: DayUnits | null;
  nesting: boolean; weights: Weights; tracker_id?: string | null; scenario?: Scenario | null;
  /** nesting choices of this run, written to nest_settings.json before the build starts */
  nest_settings?: NestValues | null;
  /** D067: cutting due = weekly plan date minus this many days */
  lead_days?: number;
  /** D068: the WEEK-nn sheet of a weekly plan workbook (null = the newest) */
  sheet?: string | null;
  plan_method?: PlanMethod; nest_method?: NestMethod; build_days?: BuildDays;
  /** D124 plan_method manual: Beda's layout */
  manual_days?: Layout | null;
}

// ---------------------------------------------------------------- D124 manual plan
/** the numbers a plan is compared on (estimate before nesting) */
export interface ManualSummary {
  complete_sets_week: number; complete_sets_total: number; complete_sets_per_day: Record<string, number>; late_units: number;
  late_unit_days: number; issued: number; waste: number; overflow_units: number; days: number;
}
export interface ManualIssue {
  level: "error" | "warning"; rule: string; text: string; date: string | null; model: string | null; so: string | null; mo: string | null;
  assy: string | null; units: number | null;
}
export interface ManualCompareRow { measure: keyof ManualSummary; manual: number; best: number; delta: number; better: "higher" | "lower"; methods: Record<AutoPlanMethod, number> }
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
  days: number; sets: number; issued: number; net: number; waste: number; blocks: number; late_units: number;
  late_unit_days: number; max_late_days: number; units_with_due: number; units_without_due: number; avg_set_day: number;
  obj_delivery: number; obj_sets: number; obj_sheets: number;
}
export interface SimDay { day: string; date: string; sets: number; issued: number; net: number; blocks: number; waste: number; late_units: number; capacity: number }
export interface SimLate { day: string; model: string; so: string; assy: string; set_k: number; due: string; late_days: number }
export interface SimPlan { kpis: SimKpis; per_day: SimDay[]; sets_plan: { model: string; day: string; sets: number }[]; late: SimLate[]; seed: string; score: number; weights?: number[] }
export interface SimMoved { model: string; so: string; assy: string; day: string; base: number; scenario: number }
export interface SimResult { base: SimPlan; scenario: SimPlan; moved: SimMoved[]; seconds: number; need_rows?: number }
export interface SimParams {
  demand_file: string; tracker_file: string | null; start_date: string; weights: Weights; priority_first: string[];
  scenario: Scenario; demand_id?: string; tracker_id?: string | null;
}
export interface SimStatus { sim_id: string | null; running: boolean; result?: SimResult; params?: SimParams; error?: string }
export interface SimStartBody { demand_id: string; start_date: string; first: string[]; weights: Weights; tracker_id?: string | null; scenario?: Scenario | null; lead_days?: number; sheet?: string | null; per_day_units?: DayUnits | null }

export interface CompareKpis extends SimKpis { complete_sets_total?: number; complete_sets_per_day?: number; due_infeasible_sets?: number }
export interface CompareRow {
  objective: AutoPlanMethod; plan_method: AutoPlanMethod; running: boolean; kpis?: CompareKpis; per_day?: SimDay[]; score?: number; seed?: string; error?: string;
  /** D081 rough nesting preview of the four nesting methods on this plan */
  nest?: Record<NestMethod, NestTotals> | null; seconds?: number; nest_seconds?: number;
}
export interface CompareStatus { compare_id: string | null; running: boolean; rows: CompareRow[]; params?: SimParams | null }
export interface CompareStartBody { demand_id: string; start_date: string; first: string[]; tracker_id?: string | null; lead_days?: number; sheet?: string | null; per_day_units?: DayUnits | null; nest_method?: NestMethod }

// ---------------------------------------------------------------- backlog (Beda 03-12: rolling carry-over)
/** open units of released plans that the next plan takes first */
export interface BacklogPlan { plan_id: string; source_plan: string; units: Record<Assy, number>; oldest_due: string | null }
export interface BacklogRow { plan_id: string; model: string; so: string; mo: string; assy: Assy | string; open_units: number; due: string | null; [k: string]: unknown }
/** an accepted plan whose actual cut units are not entered yet (the next plan waits for them) */
export interface PendingActuals { plan_id: string; source_plan: string; rows: number; units: number; excel?: string | null }
/** live_error: why the machines' records in Production Control could not be read just now (the cuts shown are the last read) */
export interface Backlog { plans: BacklogPlan[]; rows: BacklogRow[]; total: Record<Assy, number>; pending?: PendingActuals[]; live_error?: string | null }

// ---------------------------------------------------------------- actual cuts of an accepted plan (Beda 03-12)
export interface ActualRow {
  plan_id: string; model: string; so: string; mo: string; assy: Assy; planned_units: number; cut_units: number; open_units: number;
  in_workshop: number; overflow: number; status: "open" | "carried" | "closed"; cut_source: string; entered: boolean; editable: boolean;
  carried_to_plan: string | null; actual_at: string | null;
}
export interface Actuals { plan_id: string; accepted: boolean; entered: boolean; rows: ActualRow[]; totals: Record<Assy, { planned: number; in_workshop: number }>; live_error?: string | null }
export interface ActualCut { model: string; so: string; mo: string; assy: string; cut: number }

// ---------------------------------------------------------------- capacity of a plan (library machines vs the plan's load)
export interface CapResource {
  id: string; name: string; kind: "machine" | "assembly"; unit: string; confidence: string; source: string;
  load: number; capacity: number; util: number | null; peak_day: string | null; peak_util: number | null; over_days: number; no_capacity?: boolean;
}
export interface CapCell { day: string; resource: string; load: number; capacity: number | null; util: number | null; no_capacity?: boolean }
export interface PlanCapacity {
  days: string[]; dates: Record<string, string | null>; resources: CapResource[]; cells: CapCell[]; notes: string[];
  bottleneck: { resource: string; name: string; day: string; util: number | null } | null;
  overflow: { model: string; so: string; mo: string; assy: string; demand: string; units: string }[];
}
/** one row of the engine's backlog_conflicts.csv: the workbook and the backlog give different units for one
 *  SO / MO / assembly (the build used the workbook value). CSV values arrive as text. */
export interface BacklogConflict { plan_id: string; model: string; so: string; mo: string; assy: string; backlog_units: string; workbook_units: string; note: string }
/** D120 one row of the engine's balance_trimmed.csv: the workbook's balance was larger than the app's open units (cut after
 *  the workbook was issued); the build used the smaller. Information only. */
export interface BalanceTrimmed { plan_id: string; model: string; so: string; mo: string; assy: string; file_balance: string; app_open: string; used: string; note: string }
export interface BacklogResolveBody { plan_id: string; model: string; so: string; mo: string; assy: string; keep: "workbook" | "backlog" }

// ---------------------------------------------------------------- library
export interface TableInfo { id: string; title: string; group: string; path: string }
export interface LibTable {
  id: string; title: string; path: string; key: string | null; columns: string[]; rows: Record<string, string>[];
  /** D085 machines: where the list comes from, what to know, and the columns Production Control owns (read-only) */
  source?: string; notes?: string[]; readonly_columns?: string[];
}

// ---------------------------------------------------------------- database
/** D105 core/db.py table_state: the database and its CSV meet by themselves; only a conflict (both changed) waits for a choice */
export type DbState = "unchanged" | "csv_changed" | "db_changed" | "conflict" | "csv_missing" | "missing";
export interface DbTableState {
  table: string; csv_path: string; csv_sha256: string | null; synced_sha256: string | null; db_changes: number; first: boolean;
  state: DbState; rows: number; last_import_ts: string | null; last_export_ts: string | null;
  /** db_changed: the file went back to a content the database already replaced, so it is written again */
  csv_older?: boolean;
}
export interface DbSyncInfo extends Partial<DbTableState> { table: string; inserted?: number; updated?: number; deleted?: number }
export interface DbSyncResult {
  imported: DbSyncInfo[]; exported: DbSyncInfo[]; unchanged: string[]; missing: string[]; conflicts: DbSyncInfo[];
  errors: { table: string; error: string }[];
}
export interface DbStatus { status: DbTableState[]; last_sync: DbSyncResult | null; path: string }
export interface AuditRow {
  id: number; ts: string; actor: string; table_name: string; row_key: string; op: string;
  before_json: string | null; after_json: string | null; source: string; note: string | null;
}

// ---------------------------------------------------------------- the calls
export class ApiError extends Error {
  constructor(message: string, public status: number) { super(message); }
}

/** D084: the pages and the API live under this prefix (/planning); "" = served at the root */
export const BASE = process.env.NEXT_PUBLIC_BASE_PATH ?? "";
const at = (url: string) => (url.startsWith("/") ? BASE + url : url);

async function call<T>(url: string, init?: RequestInit): Promise<T> {
  let r: Response;
  try {
    r = await fetch(at(url), { cache: "no-store", ...init });
  } catch {
    throw new ApiError("The app server is not running or not responding (127.0.0.1:8765). Run Start_App.bat", 0);
  }
  const text = await r.text();
  let j: unknown = null;
  try { j = text ? JSON.parse(text) : null; } catch { /* not JSON */ }
  if (!r.ok) {
    const msg = j && typeof j === "object" && "error" in j ? String((j as { error: unknown }).error) : r.statusText || `HTTP ${r.status}`;
    throw new ApiError(msg, r.status);
  }
  if (j === null && text) throw new ApiError("Unreadable response from the app server", r.status);
  return j as T;
}
const q = (v: string) => encodeURIComponent(v);
const post = <T>(url: string, body: unknown) =>
  call<T>(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
const upload = <T>(url: string, file: File) =>
  file.arrayBuffer().then((buf) => call<T>(url, { method: "POST", headers: { "X-Filename": encodeURIComponent(file.name) }, body: buf }));

// ---------------------------------------------------------------- nesting settings
export interface NestChoice { value: string; label: string }
export interface NestOption {
  key: string; label: string; type: "choice" | "sheet_limit" | "number" | "bool" | "text"; group: string;
  default: string | number | boolean | null; choices: NestChoice[]; unit?: string; min?: number; max?: number; step?: number;
  help?: string; in_file: boolean;
  /** library rule id (tx_nest_rules.csv): shown, never changed from the app */
  readonly?: string; pattern?: string;
}
export type NestValues = Record<string, string | number | boolean>;
export interface NestSettings { file: string; exists: boolean; modified: string | null; values: NestValues; schema: NestOption[]; changed?: boolean }

export const api = {
  /** main_app: served inside Production Control (D084); connected: machines, actual cuts and the weekly plan come from it (D085-D087) */
  ping: () => call<{ app: string; version: string; main_app?: boolean; connected?: boolean }>("/api/ping"),
  mainApp: () => call<{ configured: boolean; url: string | null; ok: boolean | null; error: string | null; checked: string | null }>("/api/main-app"),
  plans: () => call<PlanListItem[]>("/api/plans"),
  plan: (path: string) => call<Plan>(`/api/plan?path=${q(path)}`),
  nesting: (path: string) => call<Nesting>(`/api/nesting?path=${q(path)}`),
  openFolder: (path: string) => post<{ ok: boolean }>("/api/open_folder", { path }),
  demand: () => call<DemandFile[]>("/api/demand"),
  demandPreview: (id: string, sheet?: string) => call<DemandPreview>(`/api/demand/preview?id=${q(id)}${sheet ? `&sheet=${q(sheet)}` : ""}`),
  uploadDemand: (f: File) => upload<{ id: string }>("/api/demand/upload", f),
  demandFromMainApp: () => post<{ id: string; name: string; new: boolean; rows?: number }>("/api/demand/main-app", {}),
  trackers: () => call<TrackerFile[]>("/api/trackers"),
  uploadTracker: (f: File) => upload<{ id: string }>("/api/tracker/upload", f),
  runStart: (b: RunStartBody) => post<{ run_id: string; folder: string }>("/api/run/start", b),
  runStatus: () => call<RunStatus>("/api/run/status"),
  simStart: (b: SimStartBody) => post<{ sim_id: string }>("/api/sim/start", b),
  simStatus: (id?: string) => call<SimStatus>(`/api/sim/status${id ? `?id=${q(id)}` : ""}`),
  sims: () => call<string[]>("/api/sims"),
  /** Beda 03-12: nothing is erased, the file / folder is moved to 98_Backup/<date>_deleted (audit row) */
  deletePlan: (path: string) => post<{ moved_to: string[]; whole_folder: boolean; runs: string[] }>("/api/plan/delete", { path }),
  deleteRun: (run_id: string) => post<{ runs: string[] }>("/api/run/delete", { run_id }),
  deleteUpload: (kind: "demand" | "tracker", id: string) => post<{ moved_to: string[] }>("/api/upload/delete", { kind, id }),
  /** Beda 03-12 two-step flow: the plan first (scheduler only), then nesting on it. 400 + message when not possible. */
  nestPlan: (path: string, nest_settings?: NestValues | null, nest_method?: NestMethod, days?: string[] | null) =>
    post<{ run_id: string; folder: string }>("/api/plan/nest", { path, nest_settings: nest_settings ?? null, nest_method, days: days ?? null }),
  planNestPreview: (path: string) => call<NestPreview>(`/api/plan/nest_preview?path=${q(path)}`),
  drawNestPreview: (path: string) => post<{ redrawn: boolean; sheets?: number }>("/api/plan/nest_preview/draw", { path }),
  planCapacity: (path: string) => call<PlanCapacity>(`/api/plan/capacity?path=${q(path)}`),
  planActuals: (path: string) => call<Actuals>(`/api/plan/actuals?path=${q(path)}&live=1`),
  saveActuals: (path: string, cuts: ActualCut[]) => post<{ updated: number; open_units: Record<Assy, number> }>("/api/plan/actuals", { path, cuts }),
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
  manualSave: (id: string, layout: Layout, note?: string) => post<{ saved: boolean }>("/api/manual/save", { session_id: id, layout, note }),
  compareStart: (b: CompareStartBody) => post<{ compare_id: string }>("/api/compare/start", b),
  compareStatus: (id?: string) => call<CompareStatus>(`/api/compare/status${id ? `?id=${q(id)}` : ""}`),
  tables: () => call<TableInfo[]>("/api/tables"),
  table: (id: string) => call<LibTable>(`/api/table?id=${q(id)}`),
  dbStatus: () => call<DbStatus>("/api/db/status"),
  dbAudit: (table?: string, limit = 200) => call<AuditRow[]>(`/api/db/audit?limit=${limit}${table ? `&table=${q(table)}` : ""}`),
  dbSync: () => post<DbSyncResult>("/api/db/sync", {}),
  dbResolve: (table: string, keep: "csv" | "db") => post<Record<string, unknown>>("/api/db/resolve", { table, keep }),
  nestSettings: () => call<NestSettings>("/api/nest_settings"),
  saveNestSettings: (values: NestValues) => post<NestSettings>("/api/nest_settings", { values }),
};

/** URLs the browser opens itself (downloads, images). */
export const urls = {
  download: (path: string) => `${BASE}/api/download?path=${q(path)}`,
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
