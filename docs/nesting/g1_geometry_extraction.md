# G1 | Geometry extraction: drawing reader and canonical geometry model

Status: implemented (D206), waiting for Beda's visual acceptance. Code: `97_App/engine/nestlab/geometry/`.

## Purpose

Turn a drawing file into exact, lossless, typed entities. Every later capability (loops, parts, validation, placement,
export) reads drawings through this model only.

## What it does

| Topic | Behaviour |
|---|---|
| Scope | Model space only. Paper space (layouts, title blocks, viewports) is never read |
| Entities held | LINE, ARC, CIRCLE, LWPOLYLINE and old 2D POLYLINE (bulges kept), ELLIPSE, SPLINE (degree, control points, knots, weights, fit points, end tangents), TEXT / MTEXT / block attributes, constant ones included |
| Exactness | No tolerance, no rounding, no repair. An arc stays an arc; a polyline bulge is turned into its exact arc on request (`Polyline.segments()`); a spline is kept as defined, not sampled |
| Everything else | HATCH, DIMENSION, POINT, SOLID, 3D entities, entities without points and anything unknown go to `Drawing.unsupported` with a code (`not_held`, `tilted_plane`, `no_points`, `not_2d`, `missing_block`, `too_deep`, `not_expanded`) and the reason in words. Nothing is dropped silently |
| Block references | Expanded, nested to 16 levels, with rotation, scale, mirroring and grid references (MINSERT). Layer 0 and BYBLOCK inside a block take the reference's values. Each entity keeps the handle of its reference and the block path |
| Style | Effective layer, linetype and ACI colour per entity (BYLAYER and BYBLOCK resolved; layer names ignore letter case; a layer missing from the table is reported), plus the layer table |
| Planes | An entity drawn on the plane seen from below (extrusion 0, 0, -1) is converted exactly. Any other tilted plane is listed as unsupported. A Z that is not 0 is reported |
| Units | The result is always millimetres. The file's unit is read from the file itself; a file that states none is read with `unit_if_missing` and marked `unit_stated = False` |
| What the reader did | `Drawing.warnings`: notes with a code (`unit_assumed`, `z_dropped`, `recovered`, `unknown_layer`, `unequal_scale`, `empty_block`, `curve_fit_polyline`, `converter_exit`) and a text, so a later step can act on the code |
| Identity | File name, SHA-256 of the file as given, DXF version, reader tools and versions |
| DWG | Converted by LibreDWG `dwg2dxf`, then read as DXF. When a second DWG reader (`ezdwg`) is installed the conversion is checked against it: entity counts per type, then every LINE, CIRCLE and ARC matched by handle and compared number by number (limit 1e-9). The outcome is `Drawing.dwg_check` = `equal`, `differs` or `not_checked`, with the detail in words |
| No judgement | G1 does not decide what is a part, a hole, a frame or an annotation, and joins nothing. That is G2 and G3 |

## Configurable parameters

| Parameter | Where | Default |
|---|---|---|
| Unit when the file states none | `read_drawing(unit_if_missing=)`, CLI `--unit` | `mm` (reported as a warning every time it is used) |
| DWG converter | `read_drawing(dwg_converter=)`, CLI `--dwg2dxf`, environment `NESTLAB_DWG2DXF`, else `dwg2dxf` on PATH | none: without a converter a DWG is refused with a clear error |

There is no geometric tolerance in G1.

## Tests

Synthetic (`tests/test_g1_geometry.py`, 36 tests, in git, written by the test itself): every entity type with exact
values; layer / linetype / colour / handle; layer names in another letter case and a layer missing from the table;
spline end tangents; text with formatting characters; constant block attribute; entities without points; block with rotation and scale; nested blocks; mirrored block; different X
and Y scale; grid reference and attribute; empty block; paper-space decoy on two layouts; inch file; file without a
unit; file without a header; binary DXF; unknown unit code; unsupported types at top level and inside a block; Z not 0;
missing block definition; not a drawing; a DXF typed by hand with an inverted and a tilted plane; bulge geometry
against its definition; exact bounding boxes of arcs, polylines and ellipses; write-back and re-read; same file same
result; converter missing; converter called (stand-in script); conversion compared with a second reader (equal, moved
coordinate, different counts, unmatched handle, no second reader); command line; picture written.

On every synthetic file the entity counts are compared with `tests/rawdxf.py`, a reader of the raw DXF tags that shares
no code with the reader under test.

Real (`tests/test_g1_factory.py`, private, skipped without `NESTLAB_FIXTURES`): the 13 factory DWG and 16 result DXF of
the two benchmark cases.

## Acceptance criteria and results

| Criterion | Synthetic | Factory set (29 files, 8,844 model-space entities) |
|---|---|---|
| Entity counts per type equal an independent reader | pass on every file (raw tag reader) | pass: 16 DXF against the raw tag reader, 13 DWG against `ezdwg` 0.24.0. In the 13 DWG all 4,508 LINE / CIRCLE / ARC also equal `ezdwg` by handle within 1e-9 |
| Paper-space content never appears | pass (decoy on two layouts) | pass (follows from the equal counts) |
| Write-back to DXF and re-read gives the same entities within 1e-9 | pass | pass on 29 of 29 |
| Every unsupported entity is reported | pass (6 types and 3 entities without points listed, also inside a block) | 0 unsupported: 3,251 LINE, 3,802 CIRCLE, 1,522 LWPOLYLINE, 255 ARC, 14 TEXT, all held |
| Every model-space entity is either held or listed | pass | pass on 29 of 29 |

Observed on the factory set (facts, not rules): the 13 DWG state millimetres; the 16 result DXF state no unit and were
read as millimetres with the warning; no block reference, ellipse or spline occurs in them.
The same 16 result DXF use layers that are missing from their own layer table (29 `unknown_layer` notes): their linetype
and colour cannot be known from the file.

## Visual verification

`python -m nestlab.geometry FILE --png OUT` writes the source model space drawn by ezdxf's own renderer next to the
parsed entities coloured by type, with the counts and the list of types not held. Curves are sampled for the picture
only. The 29 factory pictures were produced and stay private.

## Regression

The synthetic suite is in git. For the factory set, entity counts, unsupported counts, unit and bounding box per file
are kept as a private snapshot (`NESTLAB_SNAPSHOT`) and compared on every run.

## Known limits

- DWG needs LibreDWG. It is not in the production image and not in `requirements.txt`; adding it there is a separate
  decision. DXF reading has no such need.
- The DWG cross-check covers counts of every type and coordinates of LINE, CIRCLE and ARC. Polylines, ellipses,
  splines and text inside a DWG are checked by count only, and so are entities drawn on a plane seen from below.
  Without `ezdwg` the drawing says `dwg_check = not_checked`.
- Kept per entity: layer, linetype name, ACI colour. Not kept: true colour, lineweight, linetype dash pattern, text
  style and alignment point (the first insertion point is kept).
- A block inserted with different X and Y scale turns arcs into ellipses and splits polylines into segments (exact, with
  a warning). Block units different from the drawing units are not rescaled. External references are not followed.
- Curve-fitted old polylines are read as the vertices the file stores (with a warning).
- The picture is for checking, not for speed: about 20 s at 30,000 entities (the source panel draws one object per
  entity). Reading itself takes about 1 s at that size. Above 300 texts the picture marks them without writing them.
- Splines are kept exactly but not evaluated; their bounding box is the box of their control points. Evaluation with a
  guaranteed error bound is G8.
