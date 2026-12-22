# G8 | Polygons with a guaranteed error bound

Status: implemented (D213), checked by Claude. Code: `nestlab/geometry/tessellate.py`.

## What it does

`outer_bound(part, tol)` gives a polygon with holes that holds all of the true part. If two such polygons do not overlap, the real
parts do not overlap. The engine in use does the opposite: `make_part` simplifies by 0.2 mm and takes material away.

- An arc with the material on the side of its centre is replaced by tangents, an arc that cuts into the material by chords.
- A hole is treated the other way round: it comes out never larger than it is, and one flatter than the tolerance is left out.
- Ellipses and splines are known by chords only: the contour is moved out by a tenth of the tolerance.
- Where a contour was drawn with ends that pass each other (within the snap tolerance), it is moved out by as much as they stick out.
- `deviation` says how far the polygon is off at most.

Exports do not use these polygons. The exact lines and arcs stay in the part.

## Configurable parameters

| Parameter | Default |
|---|---|
| `tol`: how far the polygon may lie outside the true contour | 0.02 mm (proposed); two parts are kept apart by at most twice that |

## Tests and results

Synthetic: `tests/test_g8_tessellate.py`, 7 tests with 60 random arcs. Real: `tests/test_g8_factory.py`, private: every valid part.
The tests compare points of the exact curves with the polygon and use nothing of the tessellation.

| Criterion | Result |
|---|---|
| The true part lies in the polygon | pass, 151 outlines |
| Deviation at most the tolerance | pass; for the few contours with ends that pass each other up to 1.5 times the overrun more, and `deviation` says so |
| Hole polygons never larger than the hole | pass |
| Size at 0.02 mm | at most 3,538 points for one part (94 holes and letters) |
