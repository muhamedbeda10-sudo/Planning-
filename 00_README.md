# ATC Steel Fabrication: Planning Library

This is Claude's permanent library for production planning in the Steel Fabrication department at ATC. It holds the concept, the rules and the reference data. Plans are built from it, and later the software/app will be built on top of it.

- Owner: Beda (production planning).
- Current phase: CUTTING, transformers first. LV, meter box and the other sections come later and follow the same pattern.
- Last update: 2026-12-01.

---

## 1. Working cycle

```
LIBRARY  ->  TRIAL PLAN  ->  WORKSHOP TEST  ->  BEDA'S CORRECTIONS  ->  UPDATE LIBRARY  ->  next plan
```

1. Every plan is built from this library and these rules only. Nothing is typed into a plan by hand. (D190: in the Manual plan method Beda chooses the days of the units; the engine still checks every rule and builds the plan from the library.)
2. Beda tests the plan in the workshop and comes back with corrections.
3. Each correction becomes a change in the library: the data, a rule, or both.
4. Every change is logged in `01_Decisions_Log.csv`.
5. Every new file Beda sends (daily reports, plans, drawings, trackers) is examined and used to add to or correct the library. Each one is logged in `80_Data_Log/data_sources_log.csv`.

---

## 2. Planning concept (cutting)

| # | Rule | Source |
|---|------|--------|
| 1 | Plan by **quantity per day**: 30 units of EACH assembly (CF / TC / TN / CB) per day, complete sets, never above 30 (D074; e.g. 10 USS, 300 MB for other sections). This is the ONLY day limit: sheets per day and Bodor hours are information, they never move units. | D006, D025, D026, D074 |
| 2 | Main KPI = **maximum complete sets per day**, meaning all parts of a unit cut on all machines. Schedule by unit set, not by part. | D005 |
| 3 | **Plan first, nest after.** The plan uses the standard library; nesting is done afterwards to follow the plan. | D004 |
| 4 | **BOM is the only component source.** Components are fixed per BOM. Nests are used only to learn layout and order. Material consumption actuals are reference only. | D010 |
| 5 | **TX nesting is by thickness.** All parts of a unit with the same thickness go in one nest. A model's thickness nest stays on one Bodor and is never split. | D007 |
| 6 | Fins (corrugated) run on the fin machine, not the Bodor. The earthing stud is a bolt and is not cut. The earthing strip (045, SS 5 mm) is cut. | D011 |
| 7 | One design can be shared by many models (standard CB 024-000xx, accessories, reused model drawings). It is kept once and linked. | D015 |
| 8 | 22 h/day per machine (2 shifts x (8 + 3 OT)) is the machine time available: shown as information per day, not a planning limit until Beda adds machine parameters (D074). | D002, D074 |
| 9 | Routing is typical, not absolute: Bodor = TX; punches = LV + simple TX + SMB doors; GR/GF = meter box; Hegstar = profiles; fin machine = fins. | D003 |
| 10 | Priority: urgent first, then due date. Cutting due date = weekly plan (FAB need) date minus **4 days** (Friday -> Thursday); was minus 1 day. | project rules, D067 |
| 10b | **Weekly plan as demand** (Beda's WEEK-nn workbook): every oven-day cell = an order with due = oven day - 4 days; a balance carried from an earlier week (remark '<n> CF, TN & TC BLNC FRM WEEK-nn') = an order due at that week's last oven day - 4 days, so the oldest are cut first; a row with no day and no balance remark is not planned that week; models not in the library and assemblies with a missing part quantity are left out and listed. | D069 |
| 11 | **Automatic day planning** (demand-file plans): the scheduler decides the complete sets of each day by a weighted score of delivery (late days vs Plan Tracker due dates - 4 days, D067), complete sets early, and sheet use; presets balanced (default) / delivery / sets / sheets or any mix; same inputs -> same plan. Day limit (D074): 30 units of EACH assembly per day (sched_params per_day_units, per assembly; capacity_overrides per date, 0 = holiday), complete sets, balances first; no sheets or hours limit. The tank (TN) and its top cover (TC) of one unit are cut on the same day (joined per model + SO + MO line, the later one pulled forward). Horizon (D075): one week; order = backlog oldest first, then due date (due dates set the order, never the day; sched_params week_priority backlog_first (default) | week_first); the cable box (CB) fills free CB capacity on its own days (CF / TC / TN of a unit stay together); days packed full from the first day; what does not fit by the week's last working day is listed as overflow (MO, assembly, units). Calendar: Friday off; holidays as capacity_overrides. Carry-over (D076): the unfinished remainder of older plans is backlog of the new plan (the app writes backlog_in.csv + backlog_pieces_in.csv into the plan folder; workbook wins on a conflict, listed in backlog_conflicts.csv; D185: where the workbook gives the line + assembly a balance, the backlog is compared with that balance only, not with the row's new-week days; D186: a balance larger than the app's open units (cut after the workbook was issued; 0 for a line the latest plan's actual cuts closed) is cut down to them, TN and TC each by its own units, the smaller is planned, listed in balance_trimmed.csv and on the plan page); pieces already cut ahead for backlog units are taken off; this plan's pull-ahead pieces go to pulled_ahead.csv for the app. The plan folder pins the scheduler code (_scheduler/) and schedule_report.json carries an inputs fingerprint. What-if: urgent order, units per date (machine down), material shortage. Release item 6: units per assembly per day <= per_day_units; TN day = TC day per unit. | D065, D074, D075, D076, D185, D186 |
| 11m | **Manual plan method** (D190): Beda places the units of each order line on the days in the New plan editor; the engine checks it (hard: 30 of each assembly per day, TN + TC on one day, every unit once, working days; warnings: late, backlog not first), compares it with the four methods and builds it like any plan (Excel, release check, nesting unchanged). | D190 |

**Sheets per unit** come from the ERP BOM. They are stored in `tx_sheet_standards.csv` as sheets of the actual size, plus a 1220x2440 equivalent.

In a plan, every sheet goes to a NAMED BOM part (D020). There is no "Rest of nest" row and no part without sheets:
- Parts with a size share the ERP figure of their (model, group, thickness) nest by area (nest scrap spread over them).
- Parts without a size get the remainder by pieces (or, if the sized parts already use it all, a share equal to the smallest sized piece).
- A drawing thickness that is not in the ERP takes the ERP thickness. An ERP thickness that no drawing part uses is shown as "<t> mm part not shown on drawing (ERP sheet on <FB>)" and listed as an open item.
- The minimum shown per row is 0.01 sheet.

---

**D022 (2026-12-01, after independent review):** a sized part never gets fewer sheets than its own drawing area / 0.85; if the ERP figure is lower the plan follows the drawing and the line is listed in the plan flags. **D023 (Beda):** thickness follows the ERP when it differs from the drawing: a part goes to the ERP thickness whose sheet area matches its drawing area (e.g. CF base foot -> 8 mm, 14006 turret plate -> 5 mm). Not marked in the workshop Excel; listed in the plan flags csv. An ERP sheet with no part on the drawing is not planned and is listed in the plan flags. Same standard design with conflicting ERP lines between BOMs -> use the line that matches the drawing (e.g. CB 024-00013 iron sheet 1 mm, not 1.5 mm x 1.4). ERP "1.50 x 3 MTR" = 1500x3000 sheet. A model is COMPLETE only if every Bodor part has its own drawing size.

## 2b. Release checklist (Beda 2026-12-01, v2 after independent review)

No plan is sent until `99_Scripts/tx/release_check2.py` passes (run everything with `run_all.sh`) all 12 items AND the coordinator's independent review passes. The result is written in the reply that delivers the plan. A "marked" or estimated row does NOT pass.

1. Every row is a part named from the BOM. No "Rest", "Other", "unlisted", "not shown on drawing", duplicate rows or raw/typo names.
2. Every row has sheets > 0 (profiles/fins: qty > 0). No "-" and no blank.
3. Every row has thickness, material, sheet size and machine; the sheet size is big enough for the part. Hegstar / saw lines show their cut length, or carry the note "length not in the library: take it from drawing" and are in the plan flags (D047).
4. Qty = units x qty per unit per part per day after pulls (a pull row has units 0 and qty = pulled pieces; its source row has qty minus the pulled pieces); qty per unit is the same on every day.
5. Subtotal sheets = sum of rows per machine + thickness + size; sheets to issue = ceil(subtotal) in the All view; totals = sums; every row and every block >= the net area of its parts.
6. Unit cards = day tables = schedule; total = Plan Tracker cut quantity; 30 units of each assembly per day at most (D074; Bodor hours shown as information); TN and TC of one unit on the same day; no move delays an assembly with an earlier need while a later-need item could move (D025). FAB timing vs tracker is reported (late assembly is accepted).
7. Every model in the plan is COMPLETE in the master, or shown as "Partial - n parts estimated" with n = its gaps in tx_gaps.
8. Excel views = plan data, for "All" and for every BOM in the drop-down (tested by recalculating in LibreOffice).
9. Exact to the piece (D037): per part per day cut - pulled in + pulled out = units x qty/unit; week total = demand; nested pieces = planned pieces; pulls only from later days of the week (D049) into drawn sheets of the same material + thk + size (D045), never raising the sheets to issue. A build of some days of the week (D184): the pieces that leave the days made (a later day's pieces cut here, a made day's pieces cut on an earlier day) are reconciled through the pull ledger (items 4, 6, 9 and 12; item 10 re-runs the same week walk).
10. Same inputs = same plan (D035): a re-run gives the same plan and nesting fingerprints.
11. Nest drawing is real (D039): every piece inside the sheet edge (the block's edge: NR02, or NR23 where a part needs it, D061), no overlap (part gap kept; gap 0 = parts may touch, overlap of the true outlines incl. holes > 0.01 mm2 fails, D068; on a sheet reused from an operator program only an overlap that remains with every piece shrunk by NR40 fails, and the edge is NR40 wider, D175), placed rectangle = part size (a piece cut at the operator's angle is measured turned back, D173); issued sheets >= drawn sheets in every block; a raised block = its drawn sheets. Remnants (D040): whole remnant sheets = issued - drawn; every offcut inside the sheet and clear of parts.
12. Plan = full BOM (D038): every Bodor part (in_cut_set Yes / Yes size TBD) and every profile part of `tx_cut_parts.csv` for every scheduled unit is in the plan with qty = qty/unit x units. Checked against the library, not against the plan's own demand.
13. Print-ready (D050): every visible sheet A4 + fit to page width with page numbers; day sheets landscape, title rows on every page, a new page per machine, nothing right of column K; data / Calc / Build info sheets hidden; the delivered Excel exports to PDF in LibreOffice (page count reported).

Delivery format (Beda 2026-12-01, D024): Excel only, no PDF. One drop-down (Summary!C5) with All + every BOM; every sheet follows it. Day sheets keep a "Subtotal sheets" row per machine + thickness + size. Sheets are issued from the All view: the issue table always shows all BOMs, with the selected BOM's net sheets next to it.

Print layout (Beda 2026-12-02, D050): day sheets in 11 columns (# | Model | MO | Assy | Part | Size | Units | Qty | Sheets | Done | Note). A coloured title bar and a new page per machine (Bodor 1 blue, Bodor 2 green, Hegstar orange, Saw grey, Fin machine purple); a band per material + thk + sheet size shows the sheets to issue and the link to the expected nesting. SO, block keys and drawing file names stay in the hidden data sheets and the library.

TX part changes 2026-12-02 (geometry rev 4, Beda): `10_TX_Library/geometry/tx_part_kind_decisions.csv` (D051 UPN -> Hegstar, D052 flat bar / copper / bakelite out of cutting, D054 drawn angle section) and `tx_new_parts.csv` (D053 drain valve cover, 22 rows with FIXED part_ids). Applied by `geom_apply.py` before `lib.py`; `lib.py` keeps fixed ids so no existing part_id moves. D055 (PG4) cross references logged; its 31 size fills come next round. D056 (PG10): all 84 library Flat bar rows + 3 more sheet rows leave the cutting plan (machine 'Not cut (D056)'); 117 rows out in total (D052 + D056).

Scheduling (Beda 2026-12-01, D025; D074 03-12): 30 units of each assembly per day is the target and the only limit; extra units are carried to the next plan even if assembly waits (D076 carry-over, backlog_in.csv). Old path only (balance.py, not used by the app): Bodor max 22 h per machine; overload moves to the next day(s) only with units that do not change any day's complete sets (`balance.py`). Earliest assembly need first: the item moved is the one whose tracker need date is latest; it goes whole to the earliest later day with room.

Fins and Hegstar angles (Beda 2026-12-01, D027-D030):
- **Day before the tank (D027, D029):** tank fins (fin machine) and tank (TN) angles (Hegstar) are done one day before the TN cutting day of the same units. If that day is already past, they go on the first plan day and are marked "Late".
- **Coil width (D028):** the last number of the fin size (e.g. 25x1.2x180x**700**@40) is the coil width and matches the ERP coil (C-CRC 1.2x700). Fins of different tanks with the same coil width run on the same day back-to-back to save setup. The day fin list is sorted by coil width and has a coil width column. Per-model widths: `10_TX_Library/tx_fin_coils.csv`.
- **Fin machine capacity (D030):** per day, 1000 kVA = 25, 500 kVA = 30, below 500 kVA = 37 complete fin sets of one transformer (`02_Machines/fin_capacity.csv`); 630/800 kVA = 30, above 1000 kVA = 25 (D031). A mixed day: each unit uses 1/rate of the day. Over capacity moves fins to an earlier day, never after the day before the tank.
- Fin order inside a day: need date (TN day) first, then coil width groups.

Nesting and pull-ahead (Beda 2026-12-01/02, D032-D048):
- **Co-nesting (D032):** TX sheets are nested by material + thickness across assemblies of the same units. 3 mm = CB + small TN parts + 049. 4 mm = tank walls. 5 mm = TC + CF + tank base, with fillers (AR, 118, CB 5 mm welding parts). Fillers never open a sheet of their own. Models mix only on tail sheets. Learned from 2,338 real CypNest sheets (`10_TX_Library/nesting/`).
- **Expected sheets (D033):** max(ceil(sum(true area x qty) / (sheet area x U)), pieces that fit only once). U = actual CypNest utilization per material + thk + sheet size. The sheets to ISSUE stay the ERP figure, except D039 below. Review when: plan below expected, plan above expected by more than max(1, 10%), or plan raised to the drawing. A block of 0.10 sheet or less is marked: cut from a remnant if one is in stock.
- **Expected-nesting tabs (D034):** every plan Excel has a Nesting index and one tab per day + machine + material + thk + size, drawn with real outlines where known.
- **Plans are code (D035):** same inputs -> same plan. Build info sheet = input hashes + fingerprints; release check item 10 re-runs and compares. The re-run nests again in its own process: inside one process a rectangle nest and a part's shape are worked out once and reused (D181), nothing of them is kept between processes. The true-shape nests of a day are solved in parallel worker processes that take them from one shared queue, biggest nest first; a nest that depends on an earlier result (the rest after the operator programs, a later kit size) is queued as soon as that result is in, not solved alone afterwards; part-in-hole is worked out once per nest (D182). Each nest is a function of its own rows, sheet and settings only, so the order and the number of workers never change the plan.
- **Pull-ahead (D036, widened by D045 below):** only the last partial sheet per material + thk + size per day takes D+1 (then D+2) parts of the same material + thk + size: standard/shared parts first (the part's OWN design code is a standard drawing, e.g. 024-000xx, 027-, 045-, 049-, 118-), then the same models. Only if the part fits the free space, the day's sheets to issue do not go up and Bodor stays <= 22 h. Pulled pieces are deducted from their own day.
- **Exact to the piece (D037):** release check item 9 = per part per day cut - pulled in + pulled out = units x qty/unit; week total = demand; nested pieces = planned pieces.
- **Unsized parts never dropped (D038):** a part whose size is only in a sub-drawing takes a free ERP thickness; if none is free, among the ERP thicknesses of the part's own material: lifting lug / stiffener -> the thick ERP thickness (>= 8 mm) with most room, marking / caution / rating / logo support -> the thinnest ERP thickness, else the thickness with most room (`tx_nest_rules.csv` NR12). Before this fix 32 such lines in 15 models were silently left out.
- **Issued >= drawn (D039):** if the drawn nest of a block needs more sheets than the plan figure, the block's rows are raised to the drawn sheets (extra shared by true part area) and flagged; pull-ahead may use its drawn sheets but never lifts it higher (D045); the extra Bodor hours go back into the D025 balance (`nest_pre.py` loop in `run_all.sh`). Part gap and sheet edge on the drawing (D061, replaces 2.5 / 2.5 of D039): part gap 0 mm = common-line cut as the operator does (parts touch, never overlap), sheet edge 3 mm, lowered to 1.5 mm (NR23) only for a block with a part that does not fit with 3 mm.
- **Remnants (D040):** sheets issued but not drawn are REMNANTS (kept whole, not returned to store). Free areas on drawn sheets with both sides >= 300 mm (NR13, Low confidence, inferred) are offcuts. Each has an ID `<block tab>-L<layout>-<copy>-R<n>` (whole sheet: `-S<n>`), size, position and status `available`. Plan output `remnants.csv` + Excel "Remnants" sheet + 3 columns on the Nesting index; offcuts are drawn green dashed. Later plans should use remnants first (not coded yet).
- **Sub-drawing parts flagged (D041):** parts sized only in a sub-drawing (e.g. Caution / Marking support plates, 049-00014D11) carry the note "size from sub-drawing <code>: don't cut from this estimate" in the day sheet Note column and in the plan flags.
- **Drawing wins on size (D042):** where the library size and the part's drawing geometry differ, the drawing is used. Applied from `10_TX_Library/geometry/tx_part_size_decisions.csv` (applied = yes: High fills, High/Medium drawing replacements, confirmations) by `geom_apply.py` before the library CSVs are written; 'hold' rows wait for a drawing check. Nesting uses the drawing outline (`geometry/tx_geometry.json`) first.
- **Rod angle thickness = ERP (D043):** fin supporting rod angles keep the ERP thickness.
- **Ready-made angles (D044):** the 16 supporting-rod / tap-changer lead support angles are ready-made angle profiles: not cut from sheet, not nested on Bodor; listed as Hegstar / saw profiles (length per drawing).
- **Issue stays ERP (D046, Beda option 2):** sheets to issue stay the ERP figure; sheets above the drawn nest stay whole remnants (D040).
- **Profile cut length (D047):** every Hegstar / saw line shows its cut length; ready-made angles take section + length from the 058 drawing (thk ERP). Missing length -> note + plan flag. Blocks where the drawing needed more than the own plan before pulls are flagged 'extra space filled by pull-ahead'.
- **Nesting engine 'best of both' (D048):** each block is nested twice, with the real part shapes (Sparrow / `spyrrow==0.10.0`, small parts inside the windows of big parts) and with rectangles (MaxRects); the drawing with fewer sheets is kept, a tie goes to the real shapes. Sheets to issue do not change. `tx_nest_rules.csv` NR15-NR17 (engine, seed 1, 2,000,000 evaluations). Scripts `nest_sparrow.py` + `nest_sparrow_adapter.py`; needs `pip install spyrrow==0.10.0 shapely`.
- **Nesting engine 'hybrid' (D060 Adopted, Beda 02-12 14:24; replaces Sparrow in NR15):** the real-shape nest of each block is the hybrid (`nest_hybrid.py`: lower bound, small parts into the holes of big parts, big parts as guillotine blocks kept only where they save a sheet, Nestbolt fill of the rest, tail compaction, geometry check); it still competes with the rectangles per block (fewer sheets wins, tie -> real shapes). Nestbolt 0.2.0 pinned (NR25, `tools/nestbolt`), --repeatable, NR22 30 s per call, NR24 seed 1. Rectangles only inside the D039 loop; the hybrid runs once after it. Sheets to issue do not change (D046); only the drawn / expected nest changes. `NR15 = sparrow` gives back D048.
- **Nest geometry check (D068):** part-in-hole places a hole part only with no overlap; every layout the true-shape engine returns (new or from the cache) is checked again on the true outlines incl. holes (overlap > 0.01 mm2, piece outside the sheet, piece count) -> that block is drawn with rectangles and flagged Review. The nest cache key includes the pipeline revision. A unit whose pieces were all pulled ahead still counts on its scheduled day (pull rows carry `units_src`).
- **Nest settings = user options (D072, Beda 02-12):** `10_TX_Library/nesting/nest_settings.json` (keys `nest_mode`, `repeat_extra_max`, `cut_path`, `sheet_limit`; defaults also in `tx_nest_rules.csv` NR27-NR30; env NEST_MODE / REPEAT_EXTRA_MAX / CUT_PATH / SHEET_LIMIT and `--nest-mode=` etc. override; shown in Build info, part of the nest cache key). nest_mode: `hybrid` (D060) | `hybrid_repeat` (default: hybrid, plus the unit-repeat layouts of the kit size search, D163, and the all-1-unit layout; a repeat layout is taken when its sheets <= hybrid + repeat_extra_max and it has fewer cutting programs or fewer sheets) | `unit_repeat_best` (D163: kit size K searched per block, fewest sheets, like the operator; D176: a bigger kit with the same sheet bound is nested too while it can still beat the best layout, before the kits of a higher bound; the pure repeat, a user option that no method uses since D183) | `repeat_first` (D180, Beda 04-12, the default method repeat_fill, and since D183, Beda 04-12, the method operator too: the `unit_repeat_best` layout, unless the block's hybrid needs fewer sheets with not more cutting programs, then the hybrid; same sheets, or a hybrid with more programs, keeps the repeat layout) | `unit_repeat_1` | `unit_repeat_2` (always the repeat layout: K units of a unit type = same model + same parts per unit, any MO, nested once and repeated units // K times; units left over + loose rows in one mixed nest). repeat_extra_max: extra sheets allowed per block (machine / material / thk / sheet size / day), default `max(1,3%)` (Beda APPROVED 02-12 16:25); a block that takes extra sheets is raised to its drawing (D039) and says so in Review. cut_path: `short` (default) = tie-breaker only: on equal sheets (and programs) the layout with the longest shared common-line edge = shortest net cut wins; never adds sheets; pierces reported only; no Nestbolt common-line / kerf. `off` = no tie-break. sheet_limit: `none` (default) | `zero_extra` | `pct:<n>` cap on any non-hybrid layout. nest_mode = hybrid + cut_path = off gives exactly the D068 nest. nest_blocks.csv shows per block the layout taken, programs and the hybrid's sheets / programs.
- **Nest DXF export (D196, Beda 08-12):** every nesting build writes `nest_dxf/` beside `nest_img/`: one DXF per layout (`..._N<block>_L<layout>_x<sheets>[_CHECK].dxf`), a ZIP per day, `ALL_DXF.zip` and `index.csv`; `97_App/engine/plan_build/plan/nest_dxf.py`. Layer CUT = High-confidence drawing geometry at true size (rigid placement), CHECK (red) = shape not sure (no drawing outline, CypNest-learned outline, Medium geometry, drawing not the plan size, shape or overlap check failed), SHEET = frame. No text, no lead-in / kerf / cut order (CypCut adds them).
- **Operator programs first (D164 / D169, Beda 03-12):** before the engine nests a block, the operator's own CypNest cutting programs (pattern library `10_TX_Library/nesting/patterns/tx_nest_patterns.json.gz`, built by `97_App/tools/nest_patterns/build_patterns.py`; env NEST_PATTERNS overrides the path) of the same thk and sheet (NR39: or a sheet a few mm smaller) whose pieces are all the same parts as the block's (size within NR37 mm, outline within NR38 by rotation, never mirrored; holes and areas not compared, D173; a plate whose outline fits both ways is laid the way its holes sit on the operator's) are reused, best utilization first; our part at the plan size (D073) is cut at the operator's place; a program that breaks the edge / gap / overlaps is skipped; the rest goes to the engine. Kept only if no more sheets than the engine alone (also per unit-repeat kit); when they need more, once again with only the programs whose sheet is filled at least as well as the engine's own nest of the block on average (D177: the operator's last sheet with a few pieces is not repeated). True-shape engines only; NR36 = 0 or no file = off. A program with a piece whose outline the builder could not read right (piece `exact` false) or a library file older than version 2 is never reused (D172). NR40 = 0.05 mm (D175, Beda 04-12): how far per part two parts, or a part and the sheet edge, may enter each other on a program sheet (the checks shrink clashing pieces by it; engine sheets keep D068). The rough preview (D081) applies the same rule with its rectangles for the rest (D174). nest_blocks.csv `operator_programs`, nest_placements.csv `operator_program` + `angle_deg`; file hash in Build info. New models: nearest-model target still open (D164).
- **Nesting Lab (D206, Beda 21-12):** nesting capabilities are rebuilt one at a time in the isolated package `97_App/engine/nestlab/` (geometry first, then rules, then placement; production data, strategies and the AI Copilot after). Nothing in the planner, the app or the database uses it yet: the planning and nesting above are unchanged. Roadmap and one record per capability: `docs/nesting/`. Done: G1 drawing reader (`python -m nestlab.geometry FILE`): DXF / DWG model space into exact entities in mm, nothing dropped silently; G2 contours (`--contours`, D207): closed contours, open chains and every defect with its position, no coordinate moved; G3 parts (`--parts`, D208): outlines with their holes, islands, drawing frames and marks, every guess named, layer names never used, drawn copies never read as a quantity. Factory drawings are private test fixtures and are never committed.
- **Wide pull-ahead (D045, Beda: empty last sheets):** the free space of EVERY drawn sheet of the day (emptiest first) takes parts of the same material + thk + size from the rest of the week (D049, NR18): since D167 (NR31 pull_scope = same_model_fillers) pieces of a model already on THAT sheet first, then fillers on any sheet, never another model (one model per sheet, like the operator); NR31 = any gives the D045 order (nearest day first: standard/shared design, then same model, then any model); bigger parts first. A line is pulled whole or leaves at least its net area (no 1-2 piece leftovers). Kept only if the day's sheets to issue do not go up, Bodor <= 22 h and the next days' sheets (incl. drawn) do not go up (NR14). Repeated layouts are re-mixed: each block tries the kit pack and a mixed pack and keeps the one with fewer sheets. **A build of some days is cut out of the week plan (D184, Beda 04-12):** the first N days, or chosen days, are made exactly as the whole-week build makes them: each takes pieces of ANY later day of the week (made or not), and has lost the pieces an earlier day of the week takes. Pieces of a later day cut here are recorded as cut ahead (pulled_ahead.csv, D076); pieces of a day made that an earlier day NOT in the file cuts are listed on the Nesting sheet ('NOT in this file'), in the plan flags and in `cut_on_earlier_day.csv` of the plan folder. Such a build can pass release (it is that day of the week plan) but the app does not accept it as the plan being cut while that file has rows: nest from the first day of the week up to those days and accept that.

---

## 3. Folder map

| Folder / file | What it holds | Key |
|---|---|---|
| `00_README.md` | This file: concept, rules, cycle, conventions | - |
| `01_Decisions_Log.csv` | Every decision Beda made, with its date | decision_id |
| `02_Machines/machines.csv` | Machines, type, products, hours, rates and their source | machine_id |
| `02_Machines/sheet_cut_times.csv` | Bodor speed and minutes per sheet by thickness | thk_mm |
| `02_Machines/fin_capacity.csv` | Fin machine units/day by kVA band (D030) | band_id |
| `02_Machines/capacity_gaps.csv` | Open data the capacity planner needs (D188): what is missing, its placeholder and confidence | gap_id |
| `03_Products/products.csv` | Products, status (active or excluded) and cutting route | product_id |
| `04_Codes/tx_assembly_codes.csv` | TX assembly codes (022 TN ...), plan group and machine | assy_code |
| `10_TX_Library/tx_models.csv` | One row per BOM: kVA, assemblies, sheets/unit by thickness, status | model_id |
| `10_TX_Library/tx_assemblies.csv` | BOM structure: model, ERP FB code, design code, plan group | model_id + erp_fb_code |
| `10_TX_Library/tx_materials_erp.csv` | ERP materials per assembly (sheets, angles, flat bar, rod, coil) | model_id + erp_fb_code + material_code |
| `10_TX_Library/tx_cut_parts.csv` | Fixed cut-part list per BOM: name, thickness, size, qty/unit, machine, source, confidence | part_id |
| `10_TX_Library/tx_shared_components.csv` | Designs used by 2+ BOMs and their part-list status | design_code |
| `10_TX_Library/tx_sheet_standards.csv` | Standard sheets/unit per model x group x material x thickness x size | std_id |
| `10_TX_Library/tx_fin_coils.csv` | Fin coil thickness + width per model, check vs drawing fin size, fin capacity band | model_id |
| `10_TX_Library/nesting/index/` | Permanent index of the operators' Bodor nests (D057): tx_nest_files / tx_nests / tx_nest_parts + alias overrides; built by `99_Scripts/tx/nest_index/nest_index.py`, incremental | README_nest_index.md |
| `10_TX_Library/nesting/` | Co-nest groups, utilization, true part areas + outlines (786 parts), real layouts, expected-sheets rule (`tx_nest_rules.csv`), operator pattern library (`patterns/`, D169) | see tx_nest_rules.csv |
| `10_TX_Library/tx_gaps.csv` | What is missing per model, and what is needed to close it | model + fb |
| `10_TX_Library/TX_Component_Master_v1.xlsx` | Human-readable view of the TX library | - |
| `80_Data_Log/data_sources_log.csv` | Every file received and what it was used for | source_id |
| `80_Data_Log/report_gaps.csv` | Open data the management daily report needs: what is missing and its stand-in | gap_id |
| `85_Production_Tracking_Sheet/metrics_registry.csv` | Metrics & rules registry of the production-tracking Google Sheet (D143): every number the sheet shows, its definition, the one engine function that computes it, where it shows, its decision. Generated from `ENG.REGISTRY` in the sheet's Apps Script (Engine.gs); never edited by hand | metric |
| `90_Plans/<PRODUCT>_<period>/` | Plans built from the library (outputs and examples) | - |
| `98_Backup/<date>_<reason>/` | Copy of the library + scripts before a big change | - |
| `99_Scripts/tx/` | Code that rebuilds the TX library and plans (`run_all.sh` = the one build; `nesting.py` + `nest_engine.py` = expected nesting + pull-ahead; `conest/` = how the nests were learned) | - |
| `99_Scripts/tx/scheduler/` | Automatic day planning (D065): `scheduler.py` (objectives, search), `tracker_due.py` (due dates from the Plan Tracker), `make_demand.py` (adapter for the demand-file runner), `simulate.py` (what-if, no Excel), `weekly_plan.py` (weekly plan workbook -> orders + due dates, D069) | - |
| `97_App/` | Local planning app (start `Start_App.bat`, http://127.0.0.1:8765): plans viewer, new plan, what-if, nesting view, library. Reads the library and calls the fixed scripts; its own data in `97_App/data/` (SQLite `atc.db`, D066) | - |

Future sections follow the same pattern: `20_LV_Library/`, `30_MeterBox_Library/`, then bending, welding and so on.

---

## 4. Conventions (database-ready)

- CSV, UTF-8, fixed columns, one header row, no merged cells. Excel files are only a view of the CSVs.
- **Database only (D070, updates D066, Beda 02-12 14:01):** `97_App/data/atc.db` is the ONLY store of the library tables (tx_models, tx_cut_parts, tx_assemblies, tx_sheet_standards, tx_materials_erp, tx_shared_components, tx_fin_coils, tx_gaps, machines, sheet_cut_times, fin_capacity, products, tx_assembly_codes, 01_Decisions_Log, data_sources_log). Write only through the database: the app, or `97_App/tools/db_write.py` (upsert / insert / delete / batch / replace, each with `--actor` and `--note` incl. the decision id; audit_log keeps before/after). Those CSVs are generated, **read-only** exports the build keeps reading; never edit them. A whole-table generator (lib.py) writes its output to a work file and runs `db_write.py replace`. Backup before a batch of writes: `db_write.py backup --topic <topic>`. Decision and data-source rows: `db_write.py insert decisions|sources`.
- **IDs**
  - model_id = BOM ref (`12006E18M15`).
  - design_code = drawing code (`024-00003D11`).
  - part_id = `<model>-<group>-<nnn>`.
  - std_id = `<model>-<group>-<material>-<thk>-<size>`.
  - machine_id = `BOD1`, `BOD2`, `PUN1-4`, `GR`, `GF`, `HEG`, `SAW`, `FIN`, `MBPRESS`.
- **Plan groups** for TX: TN (tank, with MB/045/032/049/fins), CB, TC (with AR/118), CF.
- **Confidence** on every inferred value: High (drawing table / ERP), Medium (standard qty or size from weight), Low (geometry / estimate). Confirmed and inferred values are kept apart.
- Dates are ISO (YYYY-MM-DD). Units are mm, pcs, sheets, panels and kg.

---

## 5. Status (2026-12-01)

**TX library**
- 54 BOMs from the December plan and W48.
- Status rule changed by D022: COMPLETE only when every Bodor part has its own drawing size. Now 1 COMPLETE (12013E13M13), 52 PARTIAL with the number of estimated parts (sizes not on drawing, sizes from a similar model, lifting lugs only in accessory sub-drawings). Every estimated part is a row in `tx_gaps.csv`.
- Fully missing part lists: 8 dry-type enclosures (059), core frame 058-40014E14M13, MB 052-00004M12 (no drawing).
- 1 missing: 14007E14M14 has no design folder.
- Standard CB 024-000xx: all 13 codes now have part lists inferred from their DXF (D018). See `tx_cut_parts.csv` source/confidence.
- Shared designs: 26 codes. See `tx_gaps.csv` and `tx_shared_components.csv`.

**Open data items**
- Fin machine rate: set and confirmed by Beda per kVA (D030, D031).
- kVA from monthly plan 11-2026 (S012): 12007E15M13 / 12007E17M15 = 300, 12013E13M13 = 200. 14007E14M13 is not in that plan: 500 kVA taken from 14007E14M14 (Medium).
- Fin coil width follows the ERP when the drawing differs (D031; 44003E19M13 = 700). 4 models have no ERP coil line and 6 have no drawing fin size (`tx_fin_coils.csv`).
- Punch use for TX: no TX punch programs were found.
- PSS status: not confirmed.

**First trial plan:** `90_Plans/TX_W48_2026` (v2, BOM based), waiting for workshop feedback.
