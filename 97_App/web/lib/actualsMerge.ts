import type { ActualRow } from "./api";

export const actualKey = (r: Pick<ActualRow, "model" | "so" | "mo" | "assy">) => `${r.model}|${r.so}|${r.mo}|${r.assy}`;
/** What a row's cell shows before anybody types in it: its recorded cut, empty while none is entered. */
export const recordedCut = (r: Pick<ActualRow, "entered" | "editable" | "cut_units">) => (r.entered || !r.editable ? String(r.cut_units) : "");

/** A row another screen saved after this one was opened: what it was, what it is now, and what was typed here when that is
 *  neither of the two (null = nothing of this screen's own). */
export interface Meanwhile { was: string; now: string; typed: string | null }

/** Another screen saved first. Nothing typed is lost: a row that did not change there keeps what was typed here, a row that
 *  only changed there takes the new figure, and a row that changed in both keeps the typed one and says so. */
export function mergeActuals(before: ActualRow[], typed: Record<string, string>, now: ActualRow[]): { val: Record<string, string>; changed: Record<string, Meanwhile> } {
  const old = new Map(before.map((r) => [actualKey(r), recordedCut(r)]));
  const val: Record<string, string> = {};
  const changed: Record<string, Meanwhile> = {};
  for (const r of now) {
    const k = actualKey(r);
    const was = old.get(k) ?? "";
    const theirs = recordedCut(r);
    const mine = (typed[k] ?? "").trim();
    const own = mine !== was && !same(mine, theirs);
    val[k] = own && r.editable ? mine : theirs;
    if (own ? theirs !== was || !r.editable : theirs !== was && mine === was) changed[k] = { was, now: theirs, typed: own ? mine : null };
  }
  return { val, changed };
}

const same = (a: string, b: string) => a === b || (a !== "" && b !== "" && Number(a) === Number(b));
