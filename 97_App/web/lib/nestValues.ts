import type { NestOption, NestValues } from "./api";

// What may be typed in the nesting settings: the limits of the server (97_App/core/nest_settings.py), said before it is asked.

export const PCT = "pct:";
/** "At most 1 extra sheet, or n %": the share a person may change (A2 of the efficiency plan; the server takes over 0 to 100). */
export const WITHIN = "within:";
export const shareOf = (v: unknown, mark: string) => (typeof v === "string" && v.startsWith(mark) ? Number(v.slice(mark.length)) : null);
export const badShare = (n: number) => Number.isNaN(n) || n <= 0 || n > 100;
/** Why the number typed for a setting is not taken: the server's own limits (97_App/core/nest_settings.py). */
export const badNumber = (o: NestOption, v: unknown) => {
  if (typeof v !== "number" || Number.isNaN(v)) return "A number";
  const lo = o.min ?? -Infinity, hi = o.max ?? Infinity;
  return v < lo || v > hi || (o.step === 1 && !Number.isInteger(v)) ? `${o.step === 1 ? "A whole number" : "A number"}, ${o.min} to ${o.max}` : null;
};
/** A box somebody left empty, or a number the server refuses: the nesting is not started with it. */
export const nestValuesBad = (v: NestValues | null, schema: NestOption[]) => !!v && schema.some((o) => {
  if (o.readonly || !(o.key in v)) return false;
  const share = o.type === "sheet_limit" ? shareOf(v[o.key], PCT) ?? shareOf(v[o.key], WITHIN) : null;
  return share !== null ? badShare(share) : o.type === "number" && !!badNumber(o, v[o.key]);
});
