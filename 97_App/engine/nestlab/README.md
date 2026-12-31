# nestlab | Nesting Lab

Nesting capabilities built and validated one at a time. Roadmap and records: `docs/nesting/`.

The package is isolated: nothing in the planner, the app server or the database imports it, and it imports none of
them. It needs only `ezdxf`, `numpy`, `shapely` and `matplotlib`, all already in `requirements.txt`.

| Capability | Module | State |
|---|---|---|
| G1 Geometry extraction | `nestlab.geometry` | done (`docs/nesting/g1_geometry_extraction.md`) |
| G2 Topology: contours and defects | `nestlab.geometry` (`connect`) | done (`docs/nesting/g2_topology.md`) |
| G3 Parts, holes, islands, marks | `nestlab.geometry` (`recognise`) | done (`docs/nesting/g3_part_recognition.md`) |
| G4 Validation and measures | `nestlab.geometry` (`measure`) | done (`docs/nesting/g4_validation_measures.md`) |
| G5 Page to look through a drawing | `nestlab.geometry` (`write_view`) | done (`docs/nesting/g5_viewer.md`) |
| G6 Same part, other hand, nearly the same | `nestlab.geometry` (`identify`) | done (`docs/nesting/g6_identity.md`) |
| G7 Material and thickness | `nestlab.geometry` (`propose`, `confirm`, `settle`) | done (`docs/nesting/g7_grouping.md`) |
| G8 Safe polygons for solvers | `nestlab.geometry` (`outer_bound`) | done (`docs/nesting/g8_tessellation.md`) |
| R1 to R7 Rules of a layout, and one validator | `nestlab.rules` (`validate`, `Profile`) | done (`docs/nesting/r_rules.md`) |
| P1 to P9 Laying, numbers, ranking, export, no two cuts a hair apart | `nestlab.place` (`run`, `settle`, `metrics`, `better`, `write_sheet`, `close`) | done (`docs/nesting/p_place.md`) |
| D1 to D7 Counts for a unit, differences, library shapes, plan, orders, revisions | `nestlab.demand` (`read_parts`, `link`, `from_library`, `asked`, `count`, `jobs`, `compare`) | done (`docs/nesting/d_demand.md`) |
| S1 to S5 Programs, complete units, the ways of a block and the choice between them, later pieces | `nestlab.produce` (`Order`, `ways`, `pick`, `produce`, `fill`) | done (`docs/nesting/s_produce.md`) |
| S7, S8 A sheet in straight rows, and which sheets are made so (the operator's way) | `nestlab.produce` (`arranged`) | done (`docs/nesting/s_produce.md`) |
| A1 to A4 Trials, tools, conversation, Claude API | `nestlab.copilot` (`Lab`, `TOOLS`, `Copilot`, `Claude`; `python -m nestlab.copilot`) | done, not tried with the real model (`docs/nesting/a_copilot.md`) |

## Use

```bash
cd 97_App/engine
python -m nestlab.geometry drawing.dxf --png check.png
python -m nestlab.geometry drawing.dxf --contours --png contours.png
python -m nestlab.geometry drawing.dxf --parts --png parts.png
python -m nestlab.geometry drawing.dxf --measures --png measures.png
python -m nestlab.geometry drawing.dxf --measures --html check.html      # opens in a browser, needs nothing else
python -m nestlab.geometry complete.dxf --same 3mm.dxf 4mm.dxf           # the same parts in several drawings
```

```python
from nestlab.geometry import connect, measure, read_drawing, recognise, write_view
d = read_drawing('drawing.dxf')          # entities in mm; d.unsupported and d.warnings say what was not held
t = connect(d)                           # t.loops, t.chains, t.networks, t.set_aside; t.issues says what does not close
r = recognise(t)                         # r.parts with holes, r.frames, r.marks; r.findings says what is a guess
m = measure(r)                           # m.parts: areas, lengths, sizes, narrowest places; a defect instead where a part is not sound
write_view(m, 'check.html')               # everything above on one page, to be looked at
```

DWG files need LibreDWG's `dwg2dxf` on PATH, or its path in `NESTLAB_DWG2DXF`. DXF files need nothing.
The copilot needs `pip install anthropic` and a key in `ANTHROPIC_API_KEY`; trials by hand need neither.
True shapes need the program Nestbolt 0.2.0, its path in `NESTBOLT`; `Rectangles` needs nothing (`docs/nesting/p_place.md`).

## Tests

```bash
python -m pytest -q 97_App/engine/nestlab
```

The synthetic tests write their own drawings. `test_g1_factory.py` to `test_g8_factory.py` read private drawings and are
skipped unless `NESTLAB_FIXTURES` points at a folder of them; no drawing is kept in the repository.
`test_r_factory.py` and `test_p_factory.py` do the same with private cutting programs. The tests of the true-shape engine take the Nestbolt shipped in `97_App/engine/nestbolt` (`tests/conftest.py`), or the one `NESTBOLT` names; with neither they are skipped.
