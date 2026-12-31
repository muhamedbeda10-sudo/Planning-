// The words of a way of laying pieces, one place for the Nesting lab and a plan's nesting. Nobody picks a way: every way that
// fits is laid and one is taken by its figures (engine/nestlab/produce/strategy.py).

export interface WayFigures { way: string; sheets: number; programs: number }
export interface ShownWay { title: string; sheets: number; programs: number; taken: boolean }

const OLD: Record<string, string> = { operator: "Operator", repeat_fill: "Repeat + fill", auto: "Auto" };   // what a person picked before 2026-12-30

/** 'free', 'repeated -0.04', 'kit 2' (a plan writes 'unit_repeat_2' as well), and the names of old trials */
export function wayTitle(name: string): string {
  if (name === "free" || name === "hybrid") return "Laid freely";
  if (name === "hand") return "Changed by hand";
  if (name.startsWith("kept_")) return "A nest kept from your own changes";
  if (name.startsWith("repeated ")) return "One full sheet repeated";
  const kit = /^(?:kit |unit_repeat_)(\d+)$/.exec(name);
  if (kit) return `${kit[1]} unit${kit[1] === "1" ? "" : "s"} repeated`;
  return OLD[name] ?? name;
}

/** the server's reason for a choice, its ways in words: 'kit 2: 15 sheets …', 'one sheet more than free for 6 programs fewer' */
export const reasonWords = (text: string) =>
  text.replace(/\b(repeated [+-][\d.]+|unit_repeat_\d+|kit \d+|hybrid|free)(?=:| \d+ sheets?| for \d)/g, (name) => wayTitle(name).toLowerCase());

/** nest_blocks.csv `ways`: "hybrid 15/9; repeated +0.00 15/6; kit 2 15/3", each a name and its sheets/programs */
export function parseWays(text: string): WayFigures[] {
  return text.split(";").flatMap((s) => {
    const m = /^\s*(.+?)\s+(\d+)\/(\d+)\s*$/.exec(s);
    return m ? [{ way: m[1], sheets: Number(m[2]), programs: Number(m[3]) }] : [];
  });
}

/** The ways as a person reads them, the taken one marked; those with the same words and figures show once. `programs`: of the taken
 *  one, where a name was tried twice (two sheet edges of a plan's block). */
export function shownWays(tried: WayFigures[], taken: string, programs?: number): ShownWay[] {
  const mine = tried.find((t) => t.way === taken && (programs === undefined || t.programs === programs));
  const out = new Map<string, ShownWay>();
  for (const t of tried) {
    const title = wayTitle(t.way), key = `${title}|${t.sheets}|${t.programs}`, was = out.get(key);
    if (was) was.taken ||= t === mine;
    else out.set(key, { title, sheets: t.sheets, programs: t.programs, taken: t === mine });
  }
  return [...out.values()];
}
