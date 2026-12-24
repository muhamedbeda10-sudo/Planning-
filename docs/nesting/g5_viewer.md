# G5 | Visual verification viewer

Status: implemented (D210), checked by Claude (Beda 22-12: Claude checks each stage itself). Code: `nestlab/geometry/viewer.py` (what is shown),
`nestlab/geometry/viewer.html` (the page).

## Purpose

Let Beda see what was read from a drawing, and what was guessed, before any number of it is used.

## What it does

`write_view(measure(...), 'check.html')` writes one page that opens in any browser. It needs no server, no network and no
other file, and it changes nothing. A page holds the geometry of the drawing: treat it as private, like the drawing itself.

| On the page | Content |
|---|---|
| Picture | the drawing with the parts filled below it; wheel, drag, two fingers, buttons, or arrow keys and `+ - 0` |
| Lines of the drawing | every entity in exactly one category, each with its count and a switch |
| Added by the check | parts filled, part numbers, findings and repairs, narrowest material, narrowest opening, smallest box |
| Findings | one button per kind of G2, G3 and G4 finding; each press goes to the next place |
| Outlines | picture, size, holes, cut length, net area, narrowest places, and what to look at; a press shows the part |
| Bottom line | the entity under the pointer (category, type, length, layer, linetype, handle) and the position in the drawing |

Categories. An entity that serves two contours belongs to the first one in this list:

`Outline`, `Hole`, `Inside a hole`, `Too small for a part`, `Frame`, `Not a contour`, `Drawn twice or no length`, `Text`,
and `Not placed`. The last one must be empty: it is shown as an alarm if an entity was claimed by no step. Entities that
the model does not hold have no shape to draw; they are listed by type, with an alarm when one could be part of a contour.

Fill: blue = certain, orange = to be looked at (G3), red = not valid (G4), purple = a contour inside a hole. The same is
written beside each part.

## Configurable parameters

None that affect geometry. `CHORD_TOL` (0.05 mm) is for drawing ellipses and splines; lines and arcs are drawn as such.

## Tests

- Synthetic: `tests/test_g5_viewer.py`, 24 tests, in git: the category of every entity, and the path of every curve drawn
  a second time by the rules of SVG and compared with the entity; texts that try to leave the script; nothing from outside.
- Real: `tests/test_g5_factory.py`, private, skipped without `NESTLAB_FIXTURES`: the same check on every drawing.
- Once, outside git, in Chromium: the box of every entity as the browser draws it against the exact box of the entity;
  zoom, drag, keys, switches, selection; contrast of all colours in both modes; phone width.

## Acceptance criteria and results

| Criterion | Result |
|---|---|
| Every entity of the source is visible in exactly one category | pass: 29 files, 8,844 entities, none `Not placed` |
| Drawn where it is | pass: largest difference in the browser 0.0014 mm |
| Large drawing (about 1,500 entities) stays usable | pass: 1,371 entities open in under 0.1 s; 24,000 synthetic ones in under 1 s, but each zoom step then takes about 0.2 s (measured without a graphics card) |
| Light and dark mode readable | pass: text at least 4.5:1, lines at least 3:1 on every background |
| Reviewed on two drawings | by Claude, for Beda: the 8 outlines to be looked at were compared with the programs really cut, see below |

The roadmap asked for image snapshots as regression. The tests compare the drawn paths instead: pictures differ between
machines and fonts, and a wrong path says which entity is wrong.

## Review of the guesses

The 8 outlines marked "to be looked at" in the two complete drawings were compared with the cutting programs (CypNest projects) of the
same parts: outline size, number and radius of the round holes, letters.

- 7 agree with what was cut: holes drawn dashed were cut, pitch circles were not, letters and the pieces inside them were cut, and
  outlines completed from doubled lines have the right size.
- 1 cannot be decided from the drawing: two lines 0.1 mm apart along one edge. The program was cut on the inner line, G3 takes the outer
  one; for the part drawn the same way in the other order the outer line was cut. It stays marked.

## Use

```bash
cd 97_App/engine
python -m nestlab.geometry drawing.dxf --measures --html check.html
```

The options of `--measures` apply (`--frames all` for a file with a sheet outline).

## Known limits

- Read-only: a finding cannot be accepted or corrected on the page. Confirming groups is G7.
- It shows the entities as read by G1, not the file itself. G1 is checked against independent readers.
- Text is drawn in the browser's font, at about its height: its place is exact, its width is not.
- A line far away from all the rest (kilometres) is itself drawn less exactly; the parts keep their place.
- Not part of the planner's screens: it is a file written by the command above.
