/** A line's units that are cut after their cutting due (late.csv of a plan, written by its build); working days. */
export interface LateRow { model: string; so: string; mo: string; assy: string; units: number; due: string; planned: string; days_late: number }

/** A CSV text as its rows by their heading; a field in quotes may hold a comma, a quote or a line break. */
export function parseCsv(text: string): Record<string, string>[] {
  const lines: string[][] = [[""]];
  let quoted = false;
  for (let i = 0; i < text.length; i++) {
    const c = text[i], line = lines[lines.length - 1];
    if (c === '"') { if (quoted && text[i + 1] === '"') { line[line.length - 1] += '"'; i++; } else quoted = !quoted; }
    else if (!quoted && c === ",") line.push("");
    else if (!quoted && c === "\n") lines.push([""]);
    else if (quoted || c !== "\r") line[line.length - 1] += c;
  }
  const [head, ...body] = lines;
  const names = head.map((h, i) => (i ? h : h.replace(/^\uFEFF/, "")));
  return body.filter((l) => l.length > 1 || l[0] !== "").map((l) => Object.fromEntries(names.map((h, i) => [h, l[i] ?? ""])));
}

/** The late lines of the file, the latest first. Its last row is a total and no line. A file that is cut off or does not add up to it is refused: the
 *  card shows a dash then, never 0. */
export function parseLate(text: string): LateRow[] {
  const rows = parseCsv(text), total = rows.at(-1);
  if (!total || total.model !== "TOTAL" || !("days_late" in total)) throw new Error("The list of late units is not whole");
  const lines = rows.slice(0, -1).map((r) => ({ model: r.model, so: r.so, mo: r.mo, assy: r.assy, units: Number(r.units), due: r.due, planned: r.planned, days_late: Number(r.days_late) }))
    .sort((a, b) => b.days_late - a.days_late);
  if (unitsOf(lines) !== Number(total.units)) throw new Error("The list of late units does not add up to its own total");
  return lines;
}

/** How many units a list holds: the card's figure and its list go by the same rows. */
export const unitsOf = (rows: { units: number | string }[]) => rows.reduce((n, r) => n + Number(r.units || 0), 0);
