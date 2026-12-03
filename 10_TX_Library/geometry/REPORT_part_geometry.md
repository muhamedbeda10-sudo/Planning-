# TX part geometry library: proposal (2026-12-01)

Status: PROPOSAL only. Nothing in `E:\CL` (or its copy `CL_library/`) was changed. The single library-writer thread decides what to adopt, with a decision row per adopted rule.

Skills (Beda's standing rule): `validate-data` was run before delivery (result in section 6). `xlsx` was not needed: this work reads and writes no Excel file. `explore-data` applies to new files Beda sends; none was sent in this thread, the inputs are the existing `E:\Design` drawings and the nest outline library, which the scripts profile file by file.

## 1. What was asked
For every Bodor sheet part in `tx_cut_parts.csv` (1,311 rows, 54 models, 1,016 distinct design parts): the true flat outline with holes as an app-ready geometry, plus the 263 missing sizes, with confidence, conflicts listed and a gaps list.

## 2. Result in one table

| Geometry confidence | Rows | Share | Meaning |
|---|---|---|---|
| High | 1,085 | 82.8% | True outline with holes from the drawing's 1:1 cut block, a dimensioned view, the referenced standard drawing, a standard PDF with explicit dimensions, or the real nest; size agrees with the library or is named on the drawing |
| Medium | 136 | 10.4% | True outline found, but one link is inferred (see gap line per row) |
| Low | 70 | 5.3% | Rectangle of the BOM size (34) or a folded/section view (36) |
| None | 20 | 1.5% | No size and no outline found |

The 263 rows that had NO size: 189 now High, 37 Medium, 17 Low, 20 still open. The 338 rows that were not High or had no size: 240 High, 43 Medium, 35 Low, 20 open.

By group: TN 460 High / 42 Medium / 11 Low. TC 144 / 29 / 14. CB 193 / 11 / 2 / 6 open. CF 288 / 54 / 43 / 14 open.

Independent check against real nests: 90 parts also have an outline from the actual CypNest files. 83 agree with the drawing outline (box within 2 mm, net area within 3%; median area ratio 1.0001). The 7 that differ are listed as conflicts.

## 3. How a part gets its shape (explicit logic, in `code/`)
Evidence classes (`match_method`), tried in this order:

1. `cut_size`: the Creo drawings carry a 1:1 "cut block" outside the sheet frame (bounded by PHANTOM lines) with the flat patterns and holes. A cut-block shape of the part's own drawing whose box equals the library size within 1 mm. High.
2. `view_size`: a dimensioned view of the own drawing whose true size (view scale taken from displayed vs measured dimension values) equals the library size. High. Without dimensions: `view_size_nodim`, Medium.
3. `std_size`: size match in the standard accessory drawing named in the BOM text (045, 049...). High. `std_size_any`: same size found in another standard accessory drawing. Medium.
4. `label_cut`: for parts with no size. The part name is found as a label on the drawing, the label's nearest view is taken, and the identical shape (same box and area) is found in the cut block. High.
5. `label_view`: label and dimensioned view only, no cut-block twin. Medium for flat pieces, Low when only a folded or assembly view exists.
6. `angle_development`: bent angles with no flat pattern: blank width = leg a + leg b - 1.6 x t, length from the face view. The 1.6 x t deduction is the designers' own value seen on their developed blanks (65 + 65 - 120.4 = 9.6 = 1.6 x 6). Holes not captured. Medium.
7. `pdf_dimensions`: standard parts that exist only as PDF with explicit dimensions (earthing lug 50x40x5 SS304 with one 13 mm hole; pipe connection cover plate 230x40x4 and 138x40x4 with two 13 mm holes). High. See `tx_pdf_dimension_parts.csv`.
8. `nest_outline`: outline from the real nest when the drawing gave nothing better and the nest box agrees with the library size. High.
9. `rect_from_library_size`: rectangle of the BOM size. Low. Every such row is in the gaps file.

Rules that protect accuracy: a trusted library size (High) is never replaced by a label-derived shape of a different size; the two values go to the conflicts file instead. A stiffener or rib longer than 450 mm from a label is rejected. Bolt pitch circles and centre/hidden/phantom lines are not treated as cuts. Thickness is not changed anywhere (D023: thickness follows ERP); drawing thickness that differs is only listed.

## 4. Files

| File | Rows | Content |
|---|---|---|
| `tx_part_geometry_index.csv` | 1,311 | Key `part_id`. Library values copied unchanged, `geom_id`, outline box L x W, net area, gross area, fill ratio, hole count, `match_method`, `source_region`, `source_file`, `geometry_confidence`, nest cross-check |
| `tx_geometry.json` | 667 | Key `geom_id` (hash of the geometry, stable). `bbox`, `outer`, `holes`, `circles` [cx, cy, r], areas. Same field names as `tx_part_outlines.json`, so `nest_engine.py` can read it |
| `dxf/<geom_id>.dxf` | 667 | One DXF per geometry, mm, layers OUTER and HOLES |
| `tx_size_fill_proposals.csv` | 316 | Proposed sizes: 243 fill a missing size, 53 replace a size that was copied from a similar model, 20 confirm an inferred size |
| `tx_geometry_conflicts.csv` | 110 | Both values side by side, nothing chosen silently |
| `tx_geometry_gaps.csv` | 226 | One line for every row that is not High, with exactly what closes it |
| `tx_cutblock_unassigned_shapes.csv` | 327 | Shapes in the drawings' cut blocks that no library sheet-part row claims |
| `tx_part_geometry_evidence.csv` | 1,311 | Drawing label text and notes per part (free text kept out of the index) |
| `tx_pdf_dimension_parts.csv` | 3 | Dimensions read from the standard PDFs |
| `qa/` | | Contact sheets of the shapes and `validation_result.txt` |
| `code/` | | The pipeline: extract, shapes, match, build_geometry, write_outputs, validate_outputs |

## 5. Conflicts (110 rows, 5 types)
- `size_similar_model_vs_own_drawing` (53): the library size was copied from a similar model; the part's own drawing gives a different size. Example: 44008E11M11 Base Foot, library 430x100 (from 14007E14M13), own drawing 300x80.
- `variant_ambiguous` (27): two or more shapes share the size but have different cut-outs (HV and LV versions of a beam or wall) and the drawing does not say which is which. Shape kept at Medium.
- `thickness_drawing_vs_library` (12): supporting rod angles are drawn as 6 mm (10 mm on 44005E11M11) sections; the library has 5 mm. Thickness left as in the library.
- `size_library_vs_drawing` (11): Fin Side Wall 10004: BOM 1220x281, cut block 1400x280.7. Arrester bracket-2: BOM 570x80, drawing 320x80 and 420x80. Arrester bracket stiffener: BOM 200x150, drawing 300x150. Core Lifting Support: 208x120 vs 213x120 and 203x120. 40021 Base Foot: 420x120 vs 420x100. 60002 connection bridge support: 150x50 vs 143.4x50.
- `drawing_vs_nest` (7): the nest outline linked to the part differs from the drawing. In 5 of the 7 the nest file belongs to another model, so the nest link is the likely cause, not the drawing.

## 6. Validation (validate-data skill + `code/validate_outputs.py`)
Overall: share with the caveats below. All 16 automatic checks pass: `part_id` unique and equal to the library's 1,311 sheet parts; library columns copied unchanged; every `geom_id` has a JSON record and a DXF; 0 < net <= gross <= L x W; net area recomputed from the outline equals the stored value; DXF read-back equals JSON; size-matched rows equal the library size within 1.5 mm; High comes only from the allowed evidence classes; every non-High row has a gap line; the same design part gets one geometry in every model; the build is deterministic (two runs, identical files).

Caveats:
1. High means the outline and size are supported by the drawing itself. It was not checked piece by piece by a person. The only independent check is the 90 parts with real nests (83 agree).
2. `label_cut` (160 rows) depends on the nearest-label rule. The shapes look right on the contact sheets (trapezoid stiffeners, ribs), but a wrong label link is possible where two details sit close together.
3. Holes: 2 geometries (S.S plate for monoblock, 4 rows) have overlapping inner circles and are held at Medium.
4. The drawings were read at the revision present in `E:\Design` on 2026-12-01. A later revision changes the result; the build is repeatable.
5. 327 cut-block shapes are not claimed by any library row. Many are pieces of sub-assemblies the library lists without size (for example cable box bottom supports 700x83, 610x83, 97x83, 47x83 on 10004E13M14). They may be laser-cut parts missing from `tx_cut_parts.csv`. This needs a decision, not a guess.

## 7. What is still open and what closes it
- 20 rows with nothing: cable box 024-00022D13 (6 parts, the drawing has no part sizes), 14 CF small parts (Tapchanger Support Stiffener, Upper rib stiffener, some angle ribs) whose label has no dimensioned view next to it. Needed: the detail DXF or a dimensioned sketch.
- 34 rows on a plain rectangle: flat bars and stiffeners (most are really rectangles), 3 tank bases, 2 aluminium gland plates, arrester bracket parts, LV neutral busbar connection. Needed: the flat DXF, or Beda's confirmation that a plain rectangle is right.
- 23 bent parts where only the folded view was found. Needed: the developed (flat) view.
- 60 standard lugs and plate supports matched by size in a standard drawing that the BOM does not name. Needed: the 045/049 code per part.
- 16 bent angles with a computed blank. Needed: confirm they are bent from sheet and not cut from rolled angle, and their holes.
- 13 parts whose found shape looks like a section, which suggests a rolled profile rather than a sheet part.

## 8. Suggested next steps for the writer thread
1. Adopt `tx_geometry.json` + the index as the outline source for the nesting tabs (replaces rectangles for 1,221 rows).
2. Apply the 189 High size fills; hold the Medium and Low ones for Beda.
3. Put the 5 conflict types in front of Beda as decisions.
4. Review `tx_cutblock_unassigned_shapes.csv` against the "No size / sub-assembly" rows.
