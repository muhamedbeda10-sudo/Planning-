// The library tables are CSV files, so a column carries a key (model_id, thk_mm, qty_per_assy). What a person reads at
// the head of that column instead. Drawing only: the key stays the data (search, column filters, the CSV download).

/** Columns whose name says too little, or too much, to be read from its words. */
const NAMED: Record<string, string> = {
  model_id: "Model", "BOM (model)": "Model", part_id: "Part", std_id: "Standard", band_id: "Band", decision_id: "No.", source_id: "No.",
  bodor_sheets_per_unit_eq: "Sheets / unit", sheets_per_unit_eq_1220x2440: "Sheets / unit (1220×2440)", min_per_sheet_1220x2440: "Min / sheet (1220×2440)",
  cut_speed_m_min: "Cut speed (m/min)", pierce_s: "Pierce (s)", kva_min: "kVA from", kva_max_excl: "kVA below",
  has_fins: "Fins", gap_count: "Gaps", used_by_count: "Used by", size_text: "Size",
};

/** Short words of the keys, written out. A value with a capital is kept as it is at the start of a label. */
const WORDS: Record<string, string> = {
  id: "ID", kva: "kVA", erp: "ERP", fb: "FB", bom: "BOM", thk: "thickness", assy: "assembly", desc: "description", uom: "unit",
  std: "standard", eq: "equiv.", abbr: "short name", l: "length", w: "width", per: "/",
};

const UNITS: Record<string, string> = { mm: "mm", mm2: "mm²" };
const THICKNESS = /^(\d+(?:\.\d+)?)mm$/;

/** The thickness a column stands for ("1.5mm" → 1.5), else null. */
export function thicknessOf(column: string): number | null {
  const m = THICKNESS.exec(column);
  return m ? Number(m[1]) : null;
}

/** The head of a library column: model_id → Model, thk_mm → Thickness (mm), dec_2026_qty → Dec 2026 qty, in_w48 → In W48. */
export function columnLabel(column: string): string {
  if (Object.hasOwn(NAMED, column)) return NAMED[column];
  const thk = thicknessOf(column);
  if (thk !== null) return `${thk} mm`;
  const parts = column.trim().split(/[_\s]+/).filter(Boolean);
  if (parts.length === 0) return column;
  const last = parts[parts.length - 1].toLowerCase();
  const unit = parts.length > 1 && Object.hasOwn(UNITS, last) ? UNITS[last] : undefined;
  if (unit) parts.pop();
  const words = parts.map((p, i) => {
    const low = p.toLowerCase();
    if (/^w\d+$/.test(low)) return low.toUpperCase();            // a week: w48 → W48
    const acronym = p.length > 1 && p === p.toUpperCase() && /[A-Z]/.test(p);   // sheets_in_ERP keeps its ERP
    const word = Object.hasOwn(WORDS, low) ? WORDS[low] : acronym ? p : low;
    return i === 0 && word === word.toLowerCase() ? word.charAt(0).toUpperCase() + word.slice(1) : word;
  });
  return words.join(" ") + (unit ? ` (${unit})` : "");
}
