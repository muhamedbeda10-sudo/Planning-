import type { ActualRow } from "./api";

export const actualKey = (r: Pick<ActualRow, "model" | "so" | "mo" | "assy">) => `${r.model}|${r.so}|${r.mo}|${r.assy}`;
/** What a row's cell shows before anybody types in it: its recorded cut, empty while none is entered. */
export const recordedCut = (r: Pick<ActualRow, "entered" | "editable" | "cut_units">) => (r.entered || !r.editable ? String(r.cut_units) : "");

/** A row that changed after this screen read it: what it was, what it is now, what was typed here when that is neither of
 *  the two (null = nothing of this screen's own), and whether a later plan took units of it. */
export interface Meanwhile { was: string; now: string; typed: string | null; taken: boolean }

/** The records changed before this screen saved. Nothing typed is lost: a row that did not change there keeps what was typed
 *  here, a row that only changed there takes the new figure, and a row that changed in both keeps the typed one and says so.
 *  marks = those of the refusal before (a second one in a row): one stays while it is still true, so no old figure is
 *  offered as the other screen's. */
export function mergeActuals(before: ActualRow[], typed: Record<string, string>, now: ActualRow[], marks: Record<string, Meanwhile> = {}):
  { val: Record<string, string>; changed: Record<string, Meanwhile> } {
  const old = new Map(before.map((r) => [actualKey(r), r]));
  const val: Record<string, string> = {};
  const changed: Record<string, Meanwhile> = {};
  for (const r of now) {
    const k = actualKey(r);
    const b = old.get(k);
    const was = b ? recordedCut(b) : "";
    const theirs = recordedCut(r);
    const mine = (typed[k] ?? "").trim();
    const own = mine !== was && !same(mine, theirs);
    val[k] = own && r.editable ? mine : theirs;
    const taken = !!b && ((r.carried_units ?? 0) !== (b.carried_units ?? 0) || r.editable !== b.editable);
    const last = marks[k];
    if (taken || (theirs !== was && (own || mine === was))) changed[k] = { was: last?.was ?? was, now: theirs, typed: own ? mine : null, taken: taken || !!last?.taken };
    else if (last && last.now === theirs) changed[k] = { ...last, typed: own ? mine : null };
  }
  return { val, changed };
}

const same = (a: string, b: string) => a === b || (a !== "" && b !== "" && Number(a) === Number(b));
