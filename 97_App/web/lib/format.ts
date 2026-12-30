// Figures as the plant reads them: Latin digits, thousands separators, at most
// two decimals, trailing zeros dropped.

const NF = new Intl.NumberFormat("en-US", { maximumFractionDigits: 2 });
const NF1 = new Intl.NumberFormat("en-US", { maximumFractionDigits: 1 });

export const num = (v: number | null | undefined, digits = 2): string => {
  if (v === null || v === undefined || Number.isNaN(v)) return "—";
  return digits === 1 ? NF1.format(v) : NF.format(v);
};
export const pct = (v: number | null | undefined, digits = 1) =>
  v === null || v === undefined ? "—" : `${v.toFixed(digits).replace(/\.0+$/, "")}%`;

/** A signed change: +3, −1.5, 0 */
export const signed = (v: number, digits = 1) => {
  const r = Math.round(v * 10 ** digits) / 10 ** digits;
  return r > 0 ? `+${NF.format(r)}` : r < 0 ? `−${NF.format(-r)}` : "0";
};

/** "2026-12-02T15:10:12" -> "02-Dec 15:10" */
export const stamp = (iso: string | null | undefined) => {
  if (!iso) return "—";
  const d = new Date(iso.endsWith("Z") || iso.includes("+") ? iso : iso.replace(/_(\d\d)(\d\d)(\d\d)$/, "T$1:$2:$3").replace(" ", "T"));
  if (Number.isNaN(d.getTime())) return iso;
  return `${String(d.getDate()).padStart(2, "0")}-${d.toLocaleString("en-US", { month: "short" })} ${String(d.getHours()).padStart(2, "0")}:${String(d.getMinutes()).padStart(2, "0")}`;
};

const hm = (d: Date) => `${String(d.getHours()).padStart(2, "0")}:${String(d.getMinutes()).padStart(2, "0")}`;
/** epoch seconds -> "2026-12-02 15:10", which sorts and filters by date */
export const isoMinute = (s: number) => { const d = new Date(s * 1000); return `${localIso(d)} ${hm(d)}`; };
/** How long something took: "0.8s", "12s", "2m 05s". */
export function durationText(ms: number): string {
  const s = Math.max(0, ms) / 1000;
  if (s < 9.95) return `${s.toFixed(1)}s`;
  const whole = Math.round(s);
  if (whole < 60) return `${whole}s`;
  const m = Math.floor(whole / 60);
  return `${m}m ${String(whole - m * 60).padStart(2, "0")}s`;
}
/** epoch seconds -> "02-Dec-2026 15:10" */
export const fromEpoch = (s: number) => {
  const d = new Date(s * 1000);
  return `${String(d.getDate()).padStart(2, "0")}-${d.toLocaleString("en-US", { month: "short" })}-${d.getFullYear()} ${hm(d)}`;
};

export const bytes = (n: number) => (n < 1024 ? `${n} B` : n < 1048576 ? `${(n / 1024).toFixed(0)} KB` : `${(n / 1048576).toFixed(1)} MB`);

/** "2026-12-03" -> "Thu 03-Dec" */
export const isoDay = (iso: string) => {
  const d = new Date(`${iso}T00:00`);
  if (Number.isNaN(d.getTime())) return iso;
  return `${d.toLocaleString("en-US", { weekday: "short" })} ${String(d.getDate()).padStart(2, "0")}-${d.toLocaleString("en-US", { month: "short" })}`;
};

/** The next working day from today (Friday is off), as yyyy-mm-dd. */
export function nextWorkDay(from = new Date()): string {
  const d = new Date(from);
  d.setDate(d.getDate() + 1);
  if (d.getDay() === 5) d.setDate(d.getDate() + 1);
  return localIso(d);
}
export const localIso = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
export const isFriday = (iso: string) => new Date(`${iso}T00:00`).getDay() === 5;

/** "PF01/MO/46492 PF01/MO/46493" -> "46492, 46493" */
export const shortMo = (mo: string | null | undefined) =>
  String(mo ?? "").replace(/PF01\/MO\//g, "").split(/[\s,]+/).filter(Boolean).join(", ");

/** "Cutting_Plan_TX_pLAN1_30sets_v1.xlsx" -> "pLAN1_30sets_v1" */
export const planLabel = (name: string) => name.replace(/^Cutting_Plan_(?:W48_)?(?:TX_)?/, "").replace(/\.xlsx$/i, "");

const METHOD: Record<string, string> = { by_model: "One model at a time", fit_nesting: "By sheets a day", manual: "Placed by hand" };
/** The plan's name as a person says it: "Week 49 · One model at a time · nested"; a name made another way stays as it is. */
export function planTitle(name: string) {
  const label = planLabel(name), m = /^(.+?)_(by_model|fit_nesting|manual)(?:-repeat_fill)?((?:_(?:replan|all|d\d+|\d+d\d{4}))*)(_nest)?(?:_v(\d+))?$/.exec(label);
  if (!m) return label;
  const parts = m[3].split("_").filter(Boolean).map((x) => {      // what the build adds to the name (runner.start)
    const n = parseInt(x.replace(/^d/, ""), 10);
    return x === "replan" ? "planned again" : x === "all" ? "whole quantity" : n === 1 && x[0] === "d" ? "first day" : `${x[0] === "d" ? "first " : ""}${n} day${n === 1 ? "" : "s"}`;
  });
  return [weekOf(m[1]) || m[1].replace(/_/g, " "), METHOD[m[2]], ...parts, m[4] && "nested", Number(m[5]) > 1 && `version ${m[5]}`].filter(Boolean).join(" · ");
}

function releaseOK(verdict: string) {
  const m = /^RELEASE OK(?: \((\d+)\/(\d+)\))?$/.exec(verdict.trim());
  return !!m && (!m[1] || (Number(m[1]) > 0 && Number(m[1]) === Number(m[2])));
}

export function releaseState(check: { verdict?: string | null; passed?: number; total?: number }) {
  if (!check.verdict && !check.total) return "none";
  return !!check.verdict && releaseOK(check.verdict) && (!check.total || check.passed === check.total) ? "ok" : "blocked";
}

/** Rows to a CSV file the browser saves (UTF-8 with BOM so Excel reads non-ASCII text). */
export function downloadCsv(rows: Record<string, unknown>[], columns: string[], filename: string) {
  const cell = (v: unknown) => {
    const s = v === null || v === undefined ? "" : String(v);
    return /[",\n\r]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
  };
  const text = [columns.map(cell).join(","), ...rows.map((r) => columns.map((c) => cell(r[c])).join(","))].join("\r\n");
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob(["﻿" + text], { type: "text/csv;charset=utf-8" }));
  a.download = filename;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1500);
}

/** A plan's day as it stands in a file's name: "03-Dec Thu" -> "03-Dec_Thu". */
export const fileDay = (day: string) => day.replace(" ", "_");

/** Rows with their place in the list, for a key where a row has none of its own. */
export const numbered = <T,>(rows: T[]) => rows.map((r, at) => ({ ...r, at }));

/** The address of a plan's page. */
export const planHref = (path: string, extra = "") => `/plans/view/?path=${encodeURIComponent(path)}${extra}`;

/** "WEEK - 49 PLAN.xlsx / WEEK-49", "Cutting_Plan_TX_WEEK-49PLAN_by_model_v1.xlsx" -> "Week 49"; a name with no week -> "" */
export const weekOf = (name: string | null | undefined) => { const w = /week\W*(\d+)/i.exec(name ?? "")?.[1]; return w ? `Week ${w}` : ""; };
