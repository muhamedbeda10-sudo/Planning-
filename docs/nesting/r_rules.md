# R1 to R7 | The rules of a layout, and one judge for them

Status: implemented (D214), checked by Claude. Code: `nestlab/rules/`. The seven capabilities share one validator, so they have one record.

## What it does

```python
from nestlab.rules import Layout, Piece, Placement, Profile, Shape, Sheet, render_layout, validate
profile = Profile.from_rules('tx_nest_rules.csv')                      # R7
layout = Layout(Sheet(length, width), [Piece('a', Shape.of('a', part), Placement(x, y, 90)), ...])
report = validate(layout, profile)                                     # R1
report.valid, report.violations, report.shared, report.hosts
render_layout(report, 'layout.png')
```

`validate` knows nothing of who made the layout: an engine, a program of the cutting software or a person.

| | What is judged | How |
|---|---|---|
| R1 | Parts go into each other; a part leaves the sheet; a part of another material or thickness than the sheet | Depth in mm, never an area. The depth of an overlap is how far the deepest common point lies inside either part: a hairline of 0.02 mm over 900 mm is 0.02 deep, a spike 0.04 mm wide that reaches 30 mm into its neighbour is 30 deep. Wrong under every profile |
| R2 | A margin of its own for each side; zones no part may use | `Sheet.usable(margins)` gives the region as a polygon |
| R3 | The distance between two parts | On the true curves. Gap 0 = they may touch, no more |
| R4 | The angles a part may take, and whether it may be turned over | A list, a step, or free; for each part or for all. A way of lying that looks the same as an allowed one is allowed; `orientations` lists each way once |
| R5 | A part in a hole: clearance, smallest hole, depth, holes that must stay empty | The clearance (the gap, unless told otherwise) counts to the edge of the hole, the gap between two parts in one hole |
| R6 | Straight cutting lines two parts share: allowed, shortest length, most parts on one unbroken line, sheet edge | Edges against each other within the tolerance. Corners and curves that touch share nothing |
| R7 | The values of R2 to R6 | Checked for range and contradiction, with a hash. The rule file in use is read (NR01, NR02, NR03), never written |

The engine in use judges an overlap by its area (0.01 mm2): the hairline above has 18 mm2 and the spike 0.6 mm2, although the spike
is the worse one.

## Configurable parameters

All of R2 to R6 are in `Profile`; the neutral profile has no margin, no gap and quarter turns. Not in it, since it is no choice: `TOL` =
0.005 mm, the one allowance for numbers. The curves are held within 0.0005 mm.

## Tests and results

Synthetic: `tests/test_r_rules.py`, 44 tests against answers worked out by hand. Real: `tests/test_r_factory.py`, private: the 28 sheets of
the cutting programs of two orders, 770 pieces.

| Criterion | Result |
|---|---|
| Every planted violation found, none on the clean layouts | pass |
| Result independent of the order of the pieces and of moving everything together | pass (16 pieces in 5 orders; 3 moves of a random layout) |
| Margins, gaps, clearances, shared lengths equal the worked-out value | pass, within 0.001 mm |
| What was cut could be cut: no fixed limit broken | pass, 28 of 28 sheets |
| The same sheets with one piece moved 0.02 mm into its neighbour | the overlap is found each time |
| Time | at most 0.1 s for a sheet (152 pieces) |

Found on the way: under the rules in use the 28 programs break one rule only, the 3 mm margin, on 5 sheets. Those were cut with a margin of
1 mm (3 sheets) and 0.5 mm (2 sheets), which is also below the 1.5 mm the rule file allows as an exception (NR23).

## Remaining limitations

- Loose pieces inside a hole (the inside of a letter) are not kept clear of. The inside of a letter of a project's drawing is cut before the letter; where another piece lies in that hole it is left out.
- A shape given as points only (`Shape.of_polygon`) counts the chords of an arc as straight edges; a shape from a drawing does not.
- Two parts that lie closer than the width of the cut without sharing a line are judged by the gap only. Whether such a sliver is
  allowed is for the shop to say.
