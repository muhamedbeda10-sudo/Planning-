# G3 | Part recognition: outlines, holes, islands, marks

Status: implemented (D208), waiting for Beda's visual acceptance. Code: `nestlab/geometry/parts.py` (what is a part),
`nestlab/geometry/faces.py` (outlines that G2 could not close alone).

## Purpose

Say which contours of a drawing are parts, which are their holes, and what is not a contour, and name every guess.

## What it does

`recognise(connect(drawing))` returns a `Recognition`. Every curve of the drawing ends up in one of its groups:

| Group | Meaning |
|---|---|
| `parts` | Outlines standing alone, largest first, each with `holes`, `islands`, `net_area` and `findings`. `certain` = no finding |
| `small` | Outlines standing alone below the smallest part area |
| `frames` | Cells of a drawing table, sheet outlines |
| `marks` | Curves of no contour: `line`, `dashed`, `tail` (cut off an outline), `repeated` (lies on another curve), `pitch_circle` |

| Topic | Behaviour |
|---|---|
| Nesting | Contours inside each other are read in turn as part, hole, island. An island is listed under its part, never made a part, never added to the net area |
| Completing an outline | Where G2 found branches or loose ends, the drawn curves are cut where they meet and every smallest enclosed area becomes a contour. Lines and arcs are cut exactly. Nothing is moved or extended: a gap stays open |
| Pitch circle | A circle inside a part that passes through the centres of three or more circles is the layout line of these holes: a mark. It cannot be cut as drawn, each hole would break into it |
| Table | Rectangles side by side (or one rectangle divided into rectangles) with a text standing free in a cell and, in two cells or more, contours that have contours inside. The contours in the cells then stand alone |
| Linetype | A closed contour with a mark-like linetype is kept as a real contour and named; an open one is a mark |
| Layer names | Never looked at: real holes were found on layers named like axis layers |
| Quantity | The number of outlines says how often something is drawn. It is **not** a quantity per unit |

Findings (`findings`: code, position, size in mm, part):

| Code | Meaning |
|---|---|
| `completed` | the outline was put together from lines that branch or overlap |
| `trimmed` | a line ran past the outline; the tail was left out; size = its length |
| `shared_edge` | two outlines share an edge: two parts cut by one line, or one part with a line across |
| `divided` | lines run across the contour from side to side: a bend line, or several parts |
| `island` | a contour inside a hole: a letter, a loose piece, or a part of its own |
| `possible_frame` | a rectangle holding contours that have contours inside: a plate, or a frame around parts |
| `pitch_circle` | see above |
| `dashed` | drawn with a linetype used for marks |
| `touching` | a hole shares a stretch with the outline around it |
| `crossing` | two contours cross; neither was put inside the other |
| `small`, `frame` | listed in that group, not made a part |
| `open_line` | lines that enclose nothing |
| `not_cut` | a spline that another line meets on its side cannot be cut there |
| `bad_curve`, `curve_interpolated`, `snap_chained` | defects of G2 that are not settled here, passed on to the part concerned |

## Configurable parameters

| Parameter | Where | Default |
|---|---|---|
| Smallest part area | `min_part_area`, `--min-area` | 100 mm2 (proposed, to be approved); no outline of the source DWG is below it |
| Linetypes that suggest a mark | `mark_linetypes`, `--mark-linetypes` | every linetype but CONTINUOUS (proposed) |
| Frames | `frames`, `--frames` | `auto` = labelled tables only; `off`; `all` = also every outermost rectangle around other contours: for files with a sheet outline only, loose plates would be taken as frames too |

The snap tolerance is the one of G2 (0.01 mm, approved).

## Tests

Synthetic: `tests/test_g3_parts.py`, 47 tests, in git. Every case also checks that no curve is lost, that the drawn length
is accounted for, and that shuffling the entities and giving them other layer names changes nothing. Real:
`tests/test_g3_factory.py`, private, skipped without `NESTLAB_FIXTURES`. Once, outside git: 12,441 random drawings of plates
with known holes and planted defects (edges too long, split, doubled, overlapping, turned): every count and net area right.

## Acceptance criteria and results

| Criterion | Synthetic | Factory set (29 files) |
|---|---|---|
| Part and hole counts equal the known answer | pass | top plate: 94 holes, as expected. For the other files no approved count exists; the two master drawings were compared with the drawings per thickness (below) |
| No loop is unassigned | pass | pass on 29 of 29 |
| Shared-edge outlines are flagged | pass (`shared_edge` or `divided`) | pass: result files are full of shared cuts and nearly every outline in them is flagged |
| A layer name never changes the result | pass | pass on 29 of 29 (random layer names) |

Observed on the factory set (facts, not rules):

- The five drawings with defects from G2 now give complete outlines, flagged `completed` or `trimmed`.
- Master drawing A holds 45 outlines, its thickness files 36; B holds 36 and 34. 31 and 32 of them are equal in size, hole
  count and net area. The rest are real differences between the drawings and are for Beda to settle: which one is valid.
- Pitch circles are drawn in the masters and left out of the thickness files and of the cut results.
- The dashed circles are cut in the results: a dashed linetype alone does not mean "not cut".
- Letters cut through a plate give islands, which fall out when cut.

## Visual verification

```bash
cd 97_App/engine
python -m nestlab.geometry drawing.dxf --parts --png check.png
```

Blue = certain, orange = to be looked at, holes white, islands purple, marks red, frames dashed grey; the findings are listed
beside the picture. Without `--png` the same list is printed (`--json` for a machine).

## Regression

The synthetic suite is in git. For the factory set, holes, islands, net area and findings of every part are a private
snapshot (`NESTLAB_SNAPSHOT_G3`).

## Known limits

- Whether a flagged outline is one part or two, and whether an island is waste or a part, is not decided: a person says.
- A pitch circle with fewer than three holes on it, or drawn with arcs, is not recognised and is reported as `crossing`.
- Only rectangles along the axes are recognised as frames.
- Two holes that cross each other are both subtracted from `net_area` in full; the part is flagged `crossing`. Rejecting
  such a part is G4.
- A spline met on its side by another line is not cut there; the outline may stay open (`not_cut`).
