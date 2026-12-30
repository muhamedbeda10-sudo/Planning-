# Nesting Lab | Documentation index

The Nesting Lab builds the sheet-metal nesting capabilities of ATC Planner one at a time. Each capability is specified,
implemented in the isolated package `97_App/engine/nestlab/`, tested, checked against the drawings and corrected before the next one starts.
Decisions are rows of `01_Decisions_Log.csv` (first one: D206).

| Document | Content |
|---|---|
| `roadmap.md` | The stages, the split into mandatory constraints / configurable rules / preferences / objectives, the audit of the existing engine, the dependency order and the specification sheet of every capability |
| `g1_geometry_extraction.md` | Capability G1 as built: what the reader does, its parameters, tests, results and known limits |
| `g2_topology.md` | Capability G2 as built: closed contours, open chains and the list of defects with their positions |
| `g3_part_recognition.md` | Capability G3 as built: parts, holes, islands, frames and marks, and the list of guesses to look at |
| `g4_validation_measures.md` | Capability G4 as built: which parts are sound, their areas, lengths, sizes and narrowest places |
| `g5_viewer.md` | Capability G5 as built: one page per drawing to look through everything that was read and found |
| `g6_identity.md` | Capability G6 as built: the same part again, its other hand, and parts that only look the same |
| `g7_grouping.md` | Capability G7 as built: which material and thickness each outline is drawn under, the list somebody confirms, and which drawing is right |
| `g8_tessellation.md` | Capability G8 as built: polygons for solvers that never lie inside the true part |
| `r_rules.md` | R1 to R7: the rules of a layout and the one validator that judges it |
| `p_place.md` | P1 to P8: engines that lay the parts, the numbers of a run, which run is better, and the file for the cutting software |
| `d_demand.md` | D1 to D7: counts for a unit from the part table, what does not agree with the drawings, shapes from the component library, units from the plan, the jobs of an order, and what differs between revisions |
| `s_produce.md` | S1 to S5: how an order is made: programs and complete units, the ways of laying a block and the one choice between them, pieces of later days |
| `a_copilot.md` | A1 to A4: trials by hand and by the copilot on one service, its tools and what it may not do, the budget, the Claude API |
| `screen.md` | The screen in the planner: trials, decisions, copilot |

Rules that hold for every capability:

- The package is isolated. The planner, the app server, the database and the plans do not import it, and it does not
  import them, until a capability is approved to replace a planner behaviour.
- Factory drawings are private fixtures. They are never committed; their tests are skipped when the fixture folder is
  absent; no part number, sheet size or operator value is written into code or into an acceptance criterion.
- Counts come from the part table and from people, never from a nest. The copilot chooses among what a person approved and decides nothing.
