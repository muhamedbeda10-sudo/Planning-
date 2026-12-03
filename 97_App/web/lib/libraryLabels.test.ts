// Run: npm test (node --test, no test library; Node 22.18+ reads TypeScript itself). The heads of the library columns.
import { test } from "node:test";
import assert from "node:assert/strict";
import { columnLabel, thicknessOf } from "./libraryLabels.ts";

test("named columns", () => {
  assert.equal(columnLabel("model_id"), "Model");
  assert.equal(columnLabel("BOM (model)"), "Model");
  assert.equal(columnLabel("bodor_sheets_per_unit_eq"), "Sheets / unit");
  assert.equal(columnLabel("cut_speed_m_min"), "Cut speed (m/min)");
});

test("words written out, units in brackets", () => {
  assert.equal(columnLabel("kva"), "kVA");
  assert.equal(columnLabel("thk_mm"), "Thickness (mm)");
  assert.equal(columnLabel("coil_thk_mm"), "Coil thickness (mm)");
  assert.equal(columnLabel("L_mm"), "Length (mm)");
  assert.equal(columnLabel("W_mm"), "Width (mm)");
  assert.equal(columnLabel("area_mm2"), "Area (mm²)");
  assert.equal(columnLabel("qty_per_assy"), "Qty / assembly");
  assert.equal(columnLabel("erp_fb_code"), "ERP FB code");
  assert.equal(columnLabel("machine_id"), "Machine ID");
  assert.equal(columnLabel("fin_units_per_day"), "Fin units / day");
  assert.equal(columnLabel("uom"), "Unit");
  assert.equal(columnLabel("status"), "Status");
});

test("the month and the week of the demand columns follow the file", () => {
  assert.equal(columnLabel("dec_2026_qty"), "Dec 2026 qty");
  assert.equal(columnLabel("jan_2027_qty"), "Jan 2027 qty");
  assert.equal(columnLabel("in_w48"), "In W48");
  assert.equal(columnLabel("in_w2"), "In W2");
});

test("thickness columns", () => {
  assert.equal(thicknessOf("1.5mm"), 1.5);
  assert.equal(thicknessOf("20mm"), 20);
  assert.equal(thicknessOf("thk_mm"), null);
  assert.equal(thicknessOf("mm"), null);
  assert.equal(columnLabel("1.5mm"), "1.5 mm");
});

test("a column not seen before is still readable", () => {
  assert.equal(columnLabel("new_setup_time"), "New setup time");
  assert.equal(columnLabel("mm"), "Mm");
  assert.equal(columnLabel(""), "");
  assert.equal(columnLabel("constructor_notes"), "Constructor notes");   // not a word of Object.prototype
  assert.equal(columnLabel("constructor"), "Constructor");
});
