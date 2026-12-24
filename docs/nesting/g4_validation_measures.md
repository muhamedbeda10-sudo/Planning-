# G4 | Geometry validation and measures

Status: implemented (D209), waiting for Beda's visual acceptance. Code: `nestlab/geometry/measures.py` (is a part sound, its
numbers), `nestlab/geometry/widths.py` (its narrowest places).

## Purpose

Give every part numbers that can be trusted, and give a part with a defect no numbers at all, only the reason and the place.

## What it does

`measure(recognise(connect(drawing)))` returns a `MeasureSheet` with one `Checked` per part of G3, in the same order.

`valid` and `certain` are two questions. `valid` (G4): the geometry is sound. `certain` (G3): nothing had to be guessed when
the drawing was read. A part can be valid and still need a look.

Defects (the part gets no numbers):

| Code | Meaning |
|---|---|
| `not_closed` | the ends of a contour do not meet |
| `crosses_itself` | a contour crosses itself |
| `contact` | two contours of the part touch or cross (within the snap tolerance) |
| `hole_outside` | a hole lies outside the outline |
| `hole_in_hole` | a hole lies inside another hole |
| `overlap` | the outline overlaps the outline of something else that is drawn; a shared edge is no overlap |

Numbers of a valid part (mm, mm2):

| Number | How |
|---|---|
| Outer area, net area | from the exact curves; net = outline less holes, islands are not added back |
| Perimeter, holes length, cut length | cut length = outline + holes, as drawn. Islands are listed apart. No common-line saving, no lead-in, no kerf |
| Size along x and y, smallest box | the smallest box is the rectangle of least area at any angle; exact for lines, arcs and ellipses |
| Hole count | contours inside the outline |
| Narrowest material | the smallest circle in the material that touches the contours on two opposite sides: a bridge between two holes, the strip beside an edge, a narrow tongue |
| Narrowest opening | the same in the open: the width of a hole, slot or notch |

Both narrowest places come with their two contact points, so they can be drawn.

Warnings (the numbers stay): `thin_material`, `narrow_opening`, only against a limit the caller gives. Each part is
warned once per kind, at its narrowest place; other places of the same part may be below the limit too.

## Configurable parameters

| Parameter | Where | Default |
|---|---|---|
| Thinnest material without a warning | `min_material`, `--min-material` | none. A limit depends on thickness, machine and material: it is Beda's decision (rules, stage 2) |
| Narrowest opening without a warning | `min_opening`, `--min-opening` | none, as above |

`TAPER` (30 degrees) says when two straight sides count as facing each other. It is a definition, not a production value.

## Tests

Synthetic: `tests/test_g4_measures.py`, 42 tests, in git: shapes with calculated numbers, every defect, turned and shuffled
drawings. Real: `tests/test_g4_factory.py`, private, skipped without `NESTLAB_FIXTURES`: areas, lengths, boxes and narrowest
places checked against `shapely`. Once, outside git: several hundred random shapes against an independent sampled search for
the narrowest places: no difference.

## Acceptance criteria and results

| Criterion | Result |
|---|---|
| Analytic values within 1e-6 relative | pass |
| Invalid input rejected with a reason | pass, for each of the six codes |
| Source drawings (13 DWG) | 151 outlines, all valid |
| Result files (16 DXF) | valid but for one outline in each of two files (`contact`): sheets with common cuts, where the outline is the whole sheet and not a part |
| Areas stored in the CypNest projects (74 records) | 73 compared, all explained, see below; one record has no outline of its size in the drawings |

Comparison with the stored areas (facts, not rules):

- 70 records agree within 0.03 %. The stored area is nearly always slightly larger, by about 0.05 to 0.5 % of the area of the
  round holes: consistent with circles stored as polygons.
- Three plates are stored too large because holes are missing from the stored area: 40 round holes (3,167 mm2, 0.9 %), the
  letters (4,787 mm2, 0.7 %), and all round holes and letters (19,038 mm2, 3.0 %). The missing contours add up to these
  differences. A weight taken from the stored area is too high by that share.

Observed in the source drawings: thinnest material 2.5 mm, narrowest opening 1.0 mm.

## Visual verification

```bash
cd 97_App/engine
python -m nestlab.geometry drawing.dxf --measures --png check.png
```

One card per part: dashed = smallest box, red = narrowest material, green = narrowest opening; orange fill = to be looked at
(G3). Without `--png` the same table is printed (`--json` for a machine).

## Regression

The synthetic suite is in git. For the factory set, the numbers of every part are a private snapshot
(`NESTLAB_SNAPSHOT_G4`).

## Known limits

- A shape that runs to a point (a triangle, a spike) has no two sides facing each other there: no narrowest place, no
  warning.
- Curved sides that taper towards each other are measured only where they face each other squarely.
- A shallow step in an edge is not a narrow opening.
- Where straight sides taper the width is found within 0.1 %; everywhere else within the tolerance.
- The numbers are those of the drawing: kerf, lead-ins and common cuts belong to later capabilities.
- The number of outlines is not a quantity. Qty per Unit stays unconfirmed.
