# G6 | Identity: the same part, the other hand, nearly the same

Status: implemented (D211), reviewed by Claude (Beda 22-12: Claude checks each stage itself). Code: `nestlab/geometry/identity.py`.

## What it does

`identify([sheet, ...])` compares the valid parts of one or several drawings:

| Result | Meaning |
|---|---|
| `kinds` | outlines that are the same part: one can be turned and moved, not flipped, so that every contour lies within the tolerance of the other. How a contour was drawn does not matter |
| `twin` | the other hand: it fits only when it is flipped. Linked, never merged: whether a plate may be turned over is for the user to say (rule R4) |
| `symmetric` | the part equals its own mirror image: it has no hand |
| `near` | outlines that agree within a limit but are not the same part, with every difference and its place: outline, moved, size, missing, extra |
| `not_compared` | outlines with a defect (G4) |

It compares the contours themselves, not a stored key: a rounded key would part two equal parts that fall on the two sides of a
rounding step. This replaces the "signature" of the roadmap.

## Configurable parameters

| Parameter | Option | Default |
|---|---|---|
| Two contours are the same | `tol`, `--match-tol` | 0.05 mm (proposed) |
| Parts are listed as nearly the same | `near`, `--near` | 2 mm (proposed) |

## Tests and results

- Synthetic: `tests/test_g6_identity.py`, 15 tests: turned, moved and flipped copies, symmetric parts, other ways to draw the same
  contour, each kind of difference, both sides of the tolerance, 100 random parts.
- Real: `tests/test_g6_factory.py`, private: area, cut length and holes, which the comparison does not use as proof, agree in every group.

| Criterion | Result |
|---|---|
| No false merge on the synthetic set | pass |
| Every planted difference reported | pass |
| Complete drawing against the drawings per thickness | order 1: 30 of 45 outlines found again; order 2: 33 of 36. The others are listed, see the next section |

## What it found in the factory drawings

- No left and right pair in either order.
- Some parts of the complete drawing are not in any drawing per thickness, and a few of the drawings per thickness are in no
  complete drawing. Close ones differ by 0.1 mm and 2 mm in a side, and by one hole of 22 mm. Which drawing is right is a
  question for the factory (roadmap, stage 4: source of truth).

## Use

```bash
cd 97_App/engine
python -m nestlab.geometry complete.dwg --same 3mm.dwg 4mm.dwg --png differences.png
```

## Known limits

- The first outline of a kind stands for it: the others are compared with it and not with each other.
- Outlines are laid on each other by their middle. Where the outline itself is off by nearly the tolerance, the part is listed as
  nearly the same and not as the same.
- Material and thickness are not compared (G7). The number of outlines is not a quantity.
- 45 to 70 outlines take about a second, 1,000 outlines of 200 kinds about 40 seconds.
