# Nesting Lab | Engineering roadmap: one capability at a time

Status: order approved by Beda (D206). G1 to G8, R1 to R7, P1 to P8, D1 to D7, S1 to S5 and A1 to A4 are implemented (`g1_geometry_extraction.md`, `g2_topology.md`, `g3_part_recognition.md`,
`g4_validation_measures.md`, `g5_viewer.md`, `g6_identity.md`, `g7_grouping.md`, `g8_tessellation.md`, `r_rules.md`, `p_place.md`, `d_demand.md`, `s_produce.md`, `a_copilot.md`).
Source: Beda's roadmap clarification: geometry first, then rules, then placement; production data, production
strategies and the AI Copilot are parked until stages 4 to 6.

Working rules for every capability:
- one capability is specified, implemented, checked against the drawings and corrected before the next one starts (Beda 22-12: Claude
  does the checking and goes on without waiting; Beda is told after each one);
- new code lives in an isolated package; existing planner modules are not changed until a capability replaces a
  proven-wrong behaviour, and then only with its own approval;
- factory files are test fixtures only: no part number, sheet size or operator value is written into code, and no
  acceptance criterion says "match the operator's layout";
- synthetic fixtures live in git; real factory fixtures stay in a private fixture folder and their tests are skipped
  when the folder is absent.

Tags: RUN = executed during the audit on a scratch copy of the repository, READ = from code, U = unverified.

## 1. Stages

| Stage | Content | Status |
|---|---|---|
| 1 | Geometry extraction and validation | done: G1 to G8 |
| 2 | Fundamental nesting rules and constraints | done: R1 to R7 |
| 3 | Placement algorithms and optimization | done: P1 to P8 |
| 4 | Production data and BOM integration | done: D1 to D7; gaps in the data stay open part by part |
| 5 | Production nesting strategies | done: S1 to S5 |
| 6 | AI orchestration | done: A1 to A4; not tried with the real model yet |

## 2. Test environment

| Item | State |
|---|---|
| Python 3.13 venv: shapely 2.2, ezdxf 1.4.5, numpy, pandas, matplotlib, pytest, spyrrow | ready (RUN) |
| DWG reading: LibreDWG 0.13.3 `dwg2dxf` built locally; `ezdwg` as second reader | ready (RUN) |
| Existing test suites | 87 + 9 + 131 pass (RUN) |
| Synthetic capability probe of the existing engine (audit script, not in the repository) | results in section 4 (RUN) |
| Nestbolt 0.2.0 binary | built from its public source at tag `v0.2.0` and run (RUN); see `p_place.md` |

The engine lays the synthetic and the private jobs without a violation, and two runs with the same seed give the same sheets
(`tests/test_p_place.py`, `tests/test_p_factory.py`).

## 3. Classification

| Class | Meaning | Members |
|---|---|---|
| **A. Mandatory geometric constraints** | physics and bookkeeping; never configurable, never relaxed by an objective | no two parts overlap; every part lies inside the usable sheet region; a part's geometry is never changed (rigid motion only: no scaling, no stretching, no simplification that moves an edge inward); a child part lies fully inside the hole it is placed in; every placed piece is an instance of a known part; one numeric tolerance set |
| **B. Configurable engineering rules** | hard once chosen; the value comes from an approved profile | sheet sizes; margin per side; part-to-part gap; allowed rotation set per part; mirror permission; clearance inside a hole; which holes may host parts; common line allowed, minimum shared length, maximum parts per line; minimum remnant size; forbidden zones |
| **C. Placement preferences** | soft; a solver may trade them | flush to a corner or edge; rows / columns / grids of equal parts; same orientation; fill direction; fill holes first; keep the free area in one rectangle |
| **D. Optimization objectives** | rank feasible layouts | sheets used; utilisation; cut length (with holes, with common lines); pierces; remnant size; solver time |

Completed units, kits, programs, repeat counts, pull-ahead and due dates are production concepts (stages 4 and 5).

## 4. Capability audit of the existing code

| Capability | Exists | State | Evidence |
|---|---|---|---|
| Read DWG / DXF drawings into parts | G1 to G4 | entities are read exactly, connected into contours, recognised as parts with holes, checked and measured by `nestlab.geometry`; the planner does not use it. The code that built `tx_geometry.json` is not in the repository | READ |
| Read a CypNest project | yes (`tools/nest_patterns`) | works; **incorrect**: joins open chains up to 5 mm silently | READ; 5 mm destroys the factory drawings (RUN) |
| Geometry model | polygons + a separate circle list | **limited**: arcs are flattened with no stated error; no exact arcs; no linetype or layer kept | READ |
| Outline preparation `make_part` | yes | **incorrect for gap 0**: `simplify(0.2)` removes material. A circle of radius 100 drawn with 720 points keeps 64 points and the real part sticks out of the nest outline by 0.137 mm (0.158 mm at radius 500). Two such parts placed touching overlap in reality. Holes are not simplified | RUN |
| Plan size vs drawing size | outline scaled to the plan size (D073) | **incorrect**: the DXF then writes the true size; 0.46 x 1400 mm overlap reproduced | RUN |
| Circles in the export | yes | **incorrect**: lost when a CHECK piece is placed as a true shape | RUN |
| Rectangle packing (MaxRects) | yes | works: gap 0 / 5 / 2 and edge 3 / 0 respected exactly, rotation 0 / 90 | RUN |
| True-shape placement (Nestbolt) | yes | U here. Parts are handed over as SVG with 4 decimals; rotations fixed to 0 / 90 / 180 / 270 in the call; the import check accepts a difference up to 0.5 % of area + 1 mm2 | READ |
| Part in hole | yes | works: gap 0 gives 0.000 clearance, gap 2 gives 2.000, no overlap. **Limited**: 5 mm grid (84 % window fill at gap 0), holes narrower than 60 mm skipped, one level, no eligibility rule | RUN |
| Overlap check | six checkers | **incorrect tolerance model**: the limit is an area (0.01 mm2). A spike 2 mm deep and 0.009 mm wide passes; an overlap 0.00002 mm deep over 1000 mm is rejected. Gap and edge have a hardcoded 0.05 mm slack | RUN |
| Margin | one value for all four sides (+ a fallback value) | **limited**: no per-side margin | READ |
| Rotation rule | NR03 exists | **dead**: read nowhere; hardcoded in four files; no free angle, no per-part set | RUN / READ |
| Mirror | never | consistent, not configurable | READ |
| Common line | gap 0 lets parts touch | **incomplete**: no eligible-edge rule; the export writes both contours (double cut) | READ |
| Forbidden zones, irregular remnants as stock | no | **missing** | READ |
| Alignment preferences | no (guillotine blocks for big parts only) | **missing** | READ |
| Metrics | sheets, programs, cut length | **incorrect**: three utilisation definitions; cut length without circles | RUN |
| Engine record | no | **missing**: engine, version and fallback per block are not recorded; a rectangle fallback can be released | RUN |

Architectural limitations: rules, policies, strategy parameters and solver budgets share one table; geometry
preparation, placement, planning and reporting sit in the same functions (`nesting.py`); six checkers; the solver choice
is made at import time; preview and build use different logic.

## 5. Dependency order

```
G1 reader + geometry model
 └ G2 topology (loops, repairs)
    └ G3 part recognition (outer, holes, marks)
       ├ G4 geometry validation + measures
       ├ G5 visual verification viewer
       ├ G6 identity / signature / handedness
       ├ G7 grouping + mapping review (no quantities)
       └ G8 tessellation with a guaranteed error bound
          └ R1 validator (A constraints)
             ├ R2 sheet model + margins      ├ R3 spacing      ├ R4 rotation / mirror
             ├ R5 part in hole               └ R6 common line
             └ R7 rule profile (collects R2-R6 values)
                └ P1 solver adapter + run record (needs Nestbolt)
                   ├ P2 rectangle baseline   ├ P3 true shape   ├ P4 part-in-hole placement
                   ├ P5 placement preferences
                   └ P6 metrics → P7 objectives → P8 exact export
```

## 6. Stage 1: geometry extraction and validation

### G1 Drawing reader and canonical geometry model (DONE: `g1_geometry_extraction.md`)
- **Purpose**: turn a drawing file into exact, lossless entities that every later step uses.
- **Current implementation**: `97_App/engine/nestlab/geometry` since D206. Before it: none for drawings; the CypNest
  reader handles Circle, LwPolyline with bulge, Line, PolyBezier.
- **Expected behaviour**: read model space only; keep LINE, ARC, CIRCLE, LWPOLYLINE (with bulges), ELLIPSE, SPLINE and
  TEXT as typed entities with layer, linetype, colour and source handle; expand block references; arcs stay arcs;
  record units and file hash. Unsupported entities are listed, never dropped silently. DWG goes through a converter
  whose output is checked (entity counts per type and layout).
- **Configurable parameters**: unit when the file does not state it; converter path. No geometric tolerance here.
- **Test cases**: synthetic DXF files written by the test (each entity type, a block with rotation and scale, a
  paper-space decoy, inch units); real: the 13 factory DWG and 16 result DXF.
- **Acceptance criteria**: entity counts per type equal an independent reader for every fixture; paper-space content
  never appears; write-back to DXF and re-read gives the same entities within 1e-9; every unsupported entity is reported.
- **Visual verification**: side-by-side render of the source file and of the parsed entities, coloured by type.
- **Regression tests**: the synthetic set in git; counts and bounding boxes of the factory set as a private snapshot.

### G2 Topology: loops, tolerance and repair report (DONE: `g2_topology.md`)
- **Purpose**: connect entities into closed contours and say exactly what does not close.
- **Current implementation**: `build_patterns.stitch` joins gaps up to 5 mm with no record.
- **Expected behaviour**: snap endpoints inside a small tolerance; build closed loops and open chains; detect duplicate
  and overlapping segments, T-junctions, self-intersections, zero-length entities. Every snap larger than the reporting
  threshold is listed with its position. Nothing above the tolerance is joined.
- **Configurable parameters**: snap tolerance (proposed default 0.01 mm, allowed up to 0.1 mm); reporting threshold.
- **Test cases**: synthetic: a square with a 0.005 mm gap (closes), with a 0.5 mm gap (reported open), doubled edge,
  T-junction, figure-eight, nested frames; real: factory drawings (largest endpoint move seen 0.0032 mm).
- **Acceptance criteria**: 0 open chains on a clean drawing; every planted defect is found and located; result does not
  depend on entity order; loop area and length equal the analytic value within 1e-6 relative.
- **Visual verification**: overlay with loops in one colour, open ends and repairs marked.
- **Regression tests**: the defect set; the tolerance sweep 0.001 / 0.01 / 0.1 / 5 mm on one fixture (5 mm must fail).

### G3 Part recognition: outer contour, holes, islands, marks
- **Purpose**: decide which loops form a part, which are its holes, and what is not cut geometry.
- **Current implementation**: outline + circle list from the library; none from drawings.
- **Expected behaviour**: even-odd nesting of loops gives parts with holes; an island inside a hole is reported, not
  turned into a part automatically; frames and headings are separated; candidates for non-cut marks (dashed linetype,
  open chains, text) are classified and shown, never deleted by layer name.
- **Configurable parameters**: minimum part area; the linetypes treated as mark candidates; frame detection on / off.
- **Test cases**: synthetic: plate with holes, hole with an island, two parts sharing an edge, a part inside a frame,
  a real hole placed on a layer named like an axis layer; real: the 8 mm top plate (94 holes) and both master drawings.
- **Acceptance criteria**: part and hole counts equal the known answer on every synthetic case; no loop is unassigned;
  shared-edge outlines are flagged as "possibly two parts"; a layer name never changes the result.
- **Visual verification**: each part filled, holes white, marks in a third colour, flags listed beside it.
- **Regression tests**: counts and net areas per fixture.

### G4 Geometry validation and measures
- **Purpose**: give each part trusted numbers and block invalid geometry.
- **Current implementation**: areas in library CSVs; no validation step.
- **Expected behaviour**: validity (simple, closed, holes inside and disjoint); net area, outer area, perimeter, cut
  length (outer + holes), bounding box, minimum rotated rectangle, hole count, smallest feature and web width.
- **Configurable parameters**: thresholds for warnings (smallest feature, web width). No pass / fail threshold is tuned
  to a fixture.
- **Test cases**: analytic shapes (rectangle, disc, annulus, L, slot); real parts cross-checked with the areas stored in
  the CypNest projects (known to differ on hole-rich parts).
- **Acceptance criteria**: analytic values within 1e-6 relative with exact arcs; invalid inputs rejected with a reason.
- **Visual verification**: measure sheet per part (dimensions drawn on the thumbnail).
- **Regression tests**: measure table snapshot.

### G5 Visual verification viewer (DONE: `g5_viewer.md`)
- **Purpose**: let Beda see what was extracted before anything is trusted.
- **Current implementation**: nest preview screens only.
- **Expected behaviour**: source drawing and extracted parts overlaid, zoom and pan, per-part thumbnail, toggle for
  holes / marks / repairs; read-only, Lab only.
- **Configurable parameters**: none that affect geometry.
- **Test cases**: every G1-G4 fixture renders; a large drawing (about 1,500 entities) stays usable.
- **Acceptance criteria**: every entity of the source is visible in exactly one category; light and dark mode readable.
- **Visual verification**: this capability is the visual check; reviewed by Beda on two drawings.
- **Regression tests**: the drawn path of every entity compared with the entity (instead of image snapshots, see the record).

### G6 Identity: signature, duplicates, handedness (DONE: `g6_identity.md`)
- **Purpose**: recognise the same part again and keep left and right hand apart.
- **Current implementation**: size and shape tolerance matching (`NR37`, `NR38`); mirrored shapes rejected.
- **Expected behaviour**: a rotation- and translation-invariant signature including holes; mirrored twins get different
  signatures and are linked as a pair; near-duplicates listed with their difference.
- **Configurable parameters**: matching tolerance.
- **Test cases**: synthetic: rotated copy (same), mirrored copy (pair), one hole moved 0.5 mm (different), symmetric part
  (mirror equals itself); real: master drawing vs per-thickness drawing of the same part.
- **Acceptance criteria**: no false merge on the synthetic set; every planted difference reported.
- **Visual verification**: difference overlay of two parts.
- **Regression tests**: signature table.

### G7 Grouping and mapping review (no quantities) (DONE: `g7_grouping.md`)
- **Purpose**: attach each part to the material / thickness group drawn on the sheet, with the user confirming.
- **Current implementation**: none.
- **Expected behaviour**: groups from frames when present, otherwise from headings by proximity, always shown as a
  proposal; unlabeled groups allowed; the result is a draft part list with source file and hash. No Qty per Unit, no BOM.
- **Configurable parameters**: heading pattern; frame detection.
- **Test cases**: synthetic sheets with frames, with loose headings, with an unlabeled cell; real: both master drawings.
- **Acceptance criteria**: every part has exactly one proposed group or "unassigned"; nothing is saved without confirmation.
- **Visual verification**: groups coloured on the overlay.
- **Regression tests**: proposal table on the synthetic sheets.

### G8 Tessellation with a guaranteed error bound (DONE: `g8_tessellation.md`)
- **Purpose**: give solvers polygons that are safe, while exports keep exact arcs.
- **Current implementation**: 0.2 mm chord in the pattern builder; `simplify(0.2)` in `make_part`, which removes material.
- **Expected behaviour**: two polygon forms from the exact geometry: an outer-bound form (never inside the true part) for
  collision work and an exact form for export; the maximum deviation is stored with the part.
- **Configurable parameters**: chord tolerance (proposed 0.01 to 0.05 mm).
- **Test cases**: disc, annulus, slot, part with a small radius; real: the top plate.
- **Acceptance criteria**: the true part is contained in the outer-bound polygon; deviation at most the tolerance; hole
  polygons never larger than the true hole.
- **Visual verification**: magnified edge with true arc and polygon.
- **Regression tests**: containment property test on random arcs.

## 7. Stage 2: fundamental rules and constraints

### R1 One validator for the mandatory constraints (DONE: `r_rules.md`)
- **Purpose**: a single, independent judge of any layout, from any source.
- **Current implementation**: six checkers; overlap limit is an area of 0.01 mm2; hardcoded 0.05 mm slack.
- **Expected behaviour**: input = exact parts, rigid placements, sheet region, rule values; output = a list of violations
  with pair, location and depth. Overlap is judged by penetration depth, not area.
- **Configurable parameters**: none for class A except the numeric tolerance (one documented value).
- **Test cases**: synthetic: touching, 0.001 mm apart, 0.02 mm penetration over a long edge, a deep thin spike, part
  crossing the sheet edge, child crossing its hole; real: the 28 saved layouts as inputs (reported, not required to pass).
- **Acceptance criteria**: every planted violation found, no false alarm on the clean set, result independent of piece
  order; the spike and the long sliver are both judged by depth.
- **Visual verification**: violation markers on the layout.
- **Regression tests**: the violation set; property test: a random valid layout stays valid under a rigid move of the
  whole sheet.

### R2 Sheet model and margins (DONE: `r_rules.md`)
- **Purpose**: define where parts may lie.
- **Current implementation**: rectangle with one margin value (and a fallback value).
- **Expected behaviour**: sheet rectangle with a margin per side; usable region as a polygon so that forbidden zones and
  irregular remnants fit the same model later.
- **Configurable parameters**: size, four margins.
- **Test cases**: synthetic: part exactly at each margin, 0.01 mm over; asymmetric margins. Real sizes as data only.
- **Acceptance criteria**: validator verdicts match the analytic answer on each side.
- **Visual verification**: usable region drawn on the sheet.
- **Regression tests**: margin matrix.

### R3 Part-to-part spacing (DONE: `r_rules.md`)
- **Purpose**: minimum distance between parts, including zero (touching).
- **Current implementation**: one gap for all pairs; works in the rectangle packer (RUN).
- **Expected behaviour**: distance measured on exact geometry; gap 0 allows touching and nothing more.
- **Configurable parameters**: gap value; later per material / thickness.
- **Test cases**: pairs at gap, gap minus 0.01, curved neighbours, part inside a concave pocket of another.
- **Acceptance criteria**: verdicts match analytic distances.
- **Visual verification**: closest-pair markers.
- **Regression tests**: distance matrix.

### R4 Rotation and mirror permission (DONE: `r_rules.md`)
- **Purpose**: say which orientations a part may take.
- **Current implementation**: 0 / 90 / 180 / 270 hardcoded in four files; NR03 unused; mirror never.
- **Expected behaviour**: an allowed set per part (fixed list, step, or free); mirror allowed only when the part says so;
  the validator rejects a placement outside the set.
- **Configurable parameters**: rotation set, mirror flag, per part or default.
- **Test cases**: synthetic placements at allowed and not-allowed angles; a mirrored asymmetric part.
- **Acceptance criteria**: exact acceptance / rejection; symmetric parts do not create duplicate orientations.
- **Visual verification**: orientation arrow on each piece.
- **Regression tests**: orientation matrix.

### R5 Part-in-hole constraints (DONE: `r_rules.md`)
- **Purpose**: rules for placing a part inside another part's hole.
- **Current implementation**: any hole of at least 60 mm, clearance = gap, one level.
- **Expected behaviour**: child fully inside the hole with its own clearance value; hole eligibility by size and by a
  flag on the hole; nesting depth limit.
- **Configurable parameters**: clearance, minimum hole size, depth, eligibility flag.
- **Test cases**: child touching the hole edge, crossing it, in a non-eligible hole, child inside a child.
- **Acceptance criteria**: verdicts match the planted cases.
- **Visual verification**: host / child colouring.
- **Regression tests**: case table.

### R6 Common-line constraints (DONE: `r_rules.md`)
- **Purpose**: define when two parts may share a cut edge.
- **Current implementation**: gap 0 lets parts touch; nothing defines an eligible edge.
- **Expected behaviour**: detect shared straight segments; rule on minimum shared length, maximum parts on one line and
  whether sharing with the sheet edge is allowed. The single toolpath in the export belongs to P8.
- **Configurable parameters**: allowed yes / no, minimum length, maximum count, sheet-edge sharing.
- **Test cases**: full-edge share, partial share, corner touch only, three parts on one line, curved contact.
- **Acceptance criteria**: shared length equals the analytic value; classification matches the planted cases.
- **Visual verification**: shared segments highlighted.
- **Regression tests**: case table.

### R7 Rule profile (DONE: `r_rules.md`)
- **Purpose**: one typed, versioned place for the values of R2-R6.
- **Current implementation**: `tx_nest_rules.csv` + `nest_settings.json` mixed with policy and solver settings.
- **Expected behaviour**: a profile object with validation of ranges and dependencies, a version and a hash; class A
  constraints are not in it. The existing rule file is read, not changed.
- **Configurable parameters**: the values themselves.
- **Test cases**: invalid ranges rejected; two profiles compared; the same layout validated under two profiles.
- **Acceptance criteria**: a value changes behaviour in exactly one place (the validator and the solver input).
- **Visual verification**: profile shown beside every validated layout.
- **Regression tests**: profile round trip.

## 8. Stage 3: placement and optimization (DONE: `p_place.md`)

| ID | Capability | Depends on | Note |
|---|---|---|---|
| P1 | Solver adapter interface and run record (engine, version, seed, budget, degraded flag) | R1, R7, Nestbolt binary | removes the import-time engine choice and the silent fallback |
| P2 | Rectangle baseline (MaxRects) under the validator | P1 | existing packer reused |
| P3 | True-shape placement (Nestbolt adapter), rotations from the profile | P1, G8 | first real engine verification |
| P4 | Part-in-hole placement | R5, P3 | replaces the 5 mm grid if measured worse |
| P5 | Placement preferences (class C) | P2, P3 | alignment, grids, flush |
| P6 | Metric dictionary | G4, R6 | one utilisation, cut length with holes and common lines, pierces |
| P7 | Objectives and ranking (class D) | P6 | explicit trade-offs |
| P8 | Export with exact geometry, single-path common lines, validator on the written file | R6, P3 | replaces polygon export step by step |

## 9. Stages 4 to 6

- Stage 4, done (`d_demand.md`): Qty per Unit from the part table, material names, source-of-truth between drawings and table, shapes from the
  component library, demand from the plan, model revisions.
- Stage 5, done (`s_produce.md`): programs and complete units, kits that are repeated, the rule between a kit and a free layout, pull-ahead, presets.
- Stage 6, done (`a_copilot.md`): one service for trials by hand and by the copilot, typed tools, the conversation with its budget, the Claude API.

## 10. Progress

| Capability | State | Record |
|---|---|---|
| G1 Drawing reader and canonical geometry model | done, waiting for Beda's visual acceptance | `g1_geometry_extraction.md` |
| G2 Topology: loops, tolerance and repair report | done, waiting for Beda's visual acceptance | `g2_topology.md` |
| G3 Part recognition: outlines, holes, islands, marks | done, accepted by Beda (D209) | `g3_part_recognition.md` |
| G4 Geometry validation and measures | done, checked by Claude | `g4_validation_measures.md` |
| G5 Visual verification viewer | done, checked by Claude | `g5_viewer.md` |
| G6 Identity: same part, other hand, nearly the same | done, checked by Claude | `g6_identity.md` |
| G7 Grouping by material and thickness, confirmed list | done, checked by Claude | `g7_grouping.md` |
| G8 Tessellation with a guaranteed error bound | done, checked by Claude | `g8_tessellation.md` |
| R1 One validator | done, checked by Claude | `r_rules.md` |
| R2 Sheet and margins | done, checked by Claude | `r_rules.md` |
| R3 Spacing | done, checked by Claude | `r_rules.md` |
| R4 Rotation and mirror | done, checked by Claude | `r_rules.md` |
| R5 Part in hole | done, checked by Claude | `r_rules.md` |
| R6 Common line | done, checked by Claude | `r_rules.md` |
| R7 Rule profile | done, checked by Claude | `r_rules.md` |
| P1 Engine interface and run record | done, checked by Claude | `p_place.md` |
| P2 Rectangles | done, checked by Claude | `p_place.md` |
| P3 True shapes (Nestbolt) | done, checked by Claude | `p_place.md` |
| P4 Holes first | done, checked by Claude | `p_place.md` |
| P5 Pushed together | done, checked by Claude | `p_place.md` |
| P6 Metrics | done, checked by Claude | `p_place.md` |
| P7 Objectives and ranking | done, checked by Claude | `p_place.md` |
| P8 Exact export | done, checked by Claude | `p_place.md` |
| D1 Part table | done, checked by Claude | `d_demand.md` |
| D2 Which row a drawn part is | done, checked by Claude | `d_demand.md` |
| D3 List of differences | done, checked by Claude | `d_demand.md` |
| D4 Jobs of an order | done, checked by Claude | `d_demand.md` |
| D5 Shapes from the component library | done, checked by Claude | `d_demand.md` |
| D6 Units from the plan | done, checked by Claude | `d_demand.md` |
| D7 Revisions of a model | done, checked by Claude | `d_demand.md` |
| S1 Programs and complete units | done, checked by Claude | `s_produce.md` |
| S2 Kits that are repeated | done, checked by Claude | `s_produce.md` |
| S3 Kit or free layout, by a written rule | done, checked by Claude | `s_produce.md` |
| S4 Pieces of later days in the free room | done, checked by Claude | `s_produce.md` |
| S5 Presets side by side | done, checked by Claude | `s_produce.md` |
| A1 Experiments, one service for both ways of working | done, checked by Claude | `a_copilot.md` |
| A2 Typed tools without any that decides | done, checked by Claude | `a_copilot.md` |
| A3 Conversation, budget, check of the numbers | done, checked by Claude | `a_copilot.md` |
| A4 Claude API | done, checked by Claude, not with the real model | `a_copilot.md` |
| Screen in the planner | done on the branch, checked by Claude (D221) | `screen.md` |

The snap tolerance of G2 (0.01 mm) is approved (D208).
