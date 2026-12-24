import type { SimDay } from "./api.ts";

/** The complete units of a simulated plan (TN + TC + CF + CB of one unit all cut) on a day or in all of it; null when
 *  the result does not say. Not the scheduler's `sets`: it places a unit's CB by itself, so that is about twice as many. */
export const completeSets = (days: Pick<SimDay, "complete_sets">[]): number | null =>
  days.some((d) => typeof d.complete_sets !== "number") ? null : days.reduce((a, d) => a + (d.complete_sets ?? 0), 0);
