# G2 | Topology: closed contours and the repair report

Status: implemented (D207), waiting for Beda's visual acceptance. Code: `nestlab/geometry/topology.py` (connecting and
reporting), `nestlab/geometry/curves.py` (exact measurements on one curve).

## Purpose

Connect the entities of a G1 drawing into closed contours and say exactly what does not close, where, and by how much.

## What it does

`connect(drawing)` returns a `Topology`. Every curve of the drawing is in exactly one of its four groups:

| Group | Meaning |
|---|---|
| `loops` | Closed contours, counter-clockwise, largest first, each with exact area and length. `simple = False` when the contour crosses or touches itself; its area is then not a real area |
| `chains` | Connected curves with two loose ends |
| `networks` | Connected curves with branches (three or more ends at one point). Which contours they form is ambiguous, so none is chosen; G3 does that (`g3_part_recognition.md`) |
| `set_aside` | The second copy of a curve drawn twice, curves shorter than the tolerance, and splines that define no curve |

| Topic | Behaviour |
|---|---|
| Coordinates | Never moved. A joined gap stays in the data; for the area it is bridged by a straight line, for the length it is not counted |
| Joining | Two ends within the snap tolerance are the same point. A polyline is one piece as the drawing made it and is never split |
| Measurements | Area and length of lines, arcs, circles and the area of ellipses are analytic; ellipse length and splines are integrated numerically |
| Order | The result does not depend on the order or the direction of the entities in the file |
| Layers, linetypes | Not looked at. Text is ignored |
| Entities G1 could not hold | Listed in `not_read` (dimensions, hatches, text and other annotation left out). While there is one, the drawing is not `clean` |
| Nearly straight bulge | Below 1e-8 a polyline bulge is a straight line (bow under 0.00002 mm on 3 m) |
| Full turn rounded up | An arc or ellipse whose end is written up to one millionth of a turn beyond the full turn is the full turn |

Reported defects (`issues`: code, position, size in mm, the entities concerned, whether it blocks `clean`):

| Code | Meaning | Blocks `clean` |
|---|---|---|
| `open_end` | nothing continues the curve; size = distance to the nearest other loose end | yes |
| `t_junction` | the curve ends on the side of another one; the ending curve is named first | yes |
| `branch` | more than two ends at one point | yes |
| `self_intersection` | a contour or chain crosses or touches itself | yes |
| `duplicate` | drawn twice, one copy set aside; size = its length | yes |
| `overlap` | two curves share a stretch; size = length of the stretch | yes |
| `snap_chained` | a row of ends joined into one point wider than the tolerance | yes |
| `curve_interpolated` | spline given by fit points only; when it is marked closed, the last stretch back to its first point is ours | yes |
| `bad_curve` | a spline whose definition gives no curve; set aside | yes |
| `snapped` | a gap above the reporting threshold was joined | no |
| `zero_length` | curve shorter than the tolerance, set aside | no |

## Configurable parameters

| Parameter | Where | Default |
|---|---|---|
| Snap tolerance | `connect(snap_tol=)`, CLI `--snap` | 0.01 mm (approved by Beda 2026-12-22, D208); above 0.1 mm is refused |
| Reporting threshold for joins | `connect(report_above=)` | 0.001 mm (approved with it) |

## Tests

Synthetic: `tests/test_g2_topology.py`, 38 tests, in git. Every case also checks that each curve is in exactly one group
unchanged, that shuffling the entities gives the identical result, and that drawing the lines the other way round gives
the same contours and defects. Real: `tests/test_g2_factory.py`, private,
skipped without `NESTLAB_FIXTURES`.

## Acceptance criteria and results

| Criterion | Synthetic | Factory set (29 files) |
|---|---|---|
| 0 open chains on a clean drawing | pass | pass: 8 of 13 DWG are clean. The other 5 are listed below |
| Every planted defect is found and located | pass (every code above) | no planted defects; every reported DWG defect was looked up in the drawing's coordinates and is real |
| Independent of entity order | pass | pass on 29 of 29 |
| Area and length equal the analytic value within 1e-6 relative | pass (line, arc, bulge, circle, ellipse, spline; also far from the origin) | area checked against another library (shapely, sampled contour) within 2e-5 on every simple contour, and shapely agrees that each is simple |
| 5 mm tolerance must fail | pass (refused with an error) | same rule |

Observed on the factory set (facts, not rules):

- Widest gap joined: 0.0065 mm between two ends (each 0.0032 mm from their middle). With a tolerance of 0.001 mm one
  contour stays open; 0.01 and 0.1 mm give the same contours on every file.
- Defects in source DWG: an edge drawn twice; a long edge drawn over its own shorter pieces (branches, so the contour
  is not closed here); side lines running 0.1 mm past the bottom line, so that outline does not close; axis lines on
  their own layer lying on an outline and closing it by accident; table frames in a master drawing.
- The chains of the 16 result DXF end on the side of a neighbour: a shared cut is drawn once. A result file is
  therefore not a source of part contours by itself.

## Visual verification

```bash
cd 97_App/engine
python -m nestlab.geometry drawing.dxf --contours --png check.png
```

Closed contours in blue, open chains in red, branching groups in orange, curves set aside in grey, one marker per
defect at its position. Without `--png` the same list is printed (`--json` for a machine).

## Regression

The synthetic suite is in git. For the factory set, the counts, total area and length, every defect with its position,
and the counts at 0.001 / 0.01 / 0.1 mm are a private snapshot (`NESTLAB_SNAPSHOT_G2`).

## Known limits

- A branching group is not resolved into contours here (G3 does), and crossings inside it are not looked for.
- Crossings between two different contours are not reported here (G4).
- Shared stretches (longer than the tolerance) are looked for between lines, arcs and circles only. An ellipse or spline
  drawn exactly twice is found, whatever its start point; two that overlap partly are not.
- Crossings and touching ends on ellipses and splines are measured on chords that stay within a tenth of the snap
  tolerance of the curve.
- A row of curves each shorter than the tolerance is set aside whole, which leaves a gap: the contour is then reported
  open.
- Speed: 30,000 lines, circles and polylines take about 5 s. An ellipse or spline costs about 0.03 s each, so a drawing
  with hundreds of them takes several seconds. Hundreds of copies of one curve on the same spot are slow too.
