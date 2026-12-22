# G7 | Grouping by material and thickness

Status: implemented (D212), checked by Claude. Code: `nestlab/geometry/grouping.py`.

## What it does

**`propose(sheet)`** says under which heading each outline is drawn, and on what basis:

| Basis | When |
|---|---|
| `cell` | the drawing has a table (G3 frames): the heading in the same cell |
| `near` | no table: groups grow from the headings, always by the nearest outline |
| `file name` | no heading in the drawing, but the file name is one (`5mm S.S.dwg`) |

A heading is a text that names a thickness, a material or both and nothing else (`5M`, `5 mm`, `S.S`, `5mm SS`). Anything else is
listed as another text. What cannot be decided stays open: no heading, two headings in one cell, another heading nearly as
close, a material without a thickness.

**`draft` / `confirm`** make a part list with source file and hash. A list is a draft until somebody puts a name under it; that is
refused while an outline is open or has a defect, or when the drawing has changed since. No quantity is in it.

**`disagree(identity, groupings)`** lists parts drawn under more than one thickness or material.

**`settle(identity, groupings)`** compares the complete drawing with the drawings per thickness. Rule (Beda, D212): where they
differ, the drawing per thickness is right, in shape and in thickness. Result per part: `same`, `replaced`, `only_complete`,
`only_thickness`. The last two are listed and not decided.

## Configurable parameters

| Parameter | Default |
|---|---|
| `HEADING`, the pattern of a heading (`pattern=` of `propose`) | thickness `5M`, `5mm`; materials SS, MS, GI, AL |
| `CLOSE`: a group is sure where the next one is at least this many times as far away | 1.5 (proposed) |

## Tests and results

Synthetic: `tests/test_g7_grouping.py`, 21 tests. Real, checked against the drawings per thickness, which the proposal does not look at:

| Order | Outlines | Under the same thickness in both | Other |
|---|---|---|---|
| 1 (table) | 45 | 30 of the 31 found again | 1 is drawn under 5 mm in the complete drawing and under 3 mm in its own; 4 stand in cells without a heading |
| 2 (loose headings) | 36 | 32 of the 32 found again | none open |

After `settle`: order 1 has 31 parts the same, 2 replaced, 12 only in the complete drawing, 3 only in a drawing per thickness;
order 2 has 32, 0, 4 and 2.

## Use

```bash
cd 97_App/engine
python -m nestlab.geometry complete.dwg --groups --png groups.png
python -m nestlab.geometry complete.dwg --groups --set 8,22=2mm --accept 9 --confirm "Name" --save-list parts.json
python -m nestlab.geometry complete.dwg --same 3mm.dwg 4mm.dwg
```

## Known limits

- `5M` is read as 5 mm.
- A part is `replaced` when the two outlines agree within the limit of G6 (2 mm). Two parts that differ by more are listed as two parts.
- Whether a part that stands only in the complete drawing is still made is for the factory to say, before quantities (stage 4).
