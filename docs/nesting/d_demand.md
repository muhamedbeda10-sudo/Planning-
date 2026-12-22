# D1 to D4 | How many of each part

Status: implemented (D217), checked by Claude. Code: `nestlab/demand/`. First part of stage 4.

## What it does

```python
from nestlab.demand import count, drawn, jobs, link, read_parts, write_differences
rows = read_parts('10_TX_Library/tx_cut_parts.csv', model)                                  # D1
links = link(drawn(identify(sheets), [propose(s) for s in sheets]), rows)                   # D2
write_differences(links, 'differences.csv')                                                 # D3
todo = count(links, units, accept={'5mm.dwg #5'}, given={'8mm.dwg #2': 14}, leave={'3mm.dwg #17'})     # D4
for stock, job in jobs(todo, sheet_of_each_stock, profile).items(): run(with_room(job, least), engine)
```

| | What | How |
|---|---|---|
| D1 | The part table of a model | The component library, and the older list of parts found in drawings and nests. Read, never written. Materials get the words of the drawings (`M.S`, `HR`, `MS HR` are MS). A model that is not in the table is an error. A row the table itself is not sure of (count worked out from a nest or taken from another model, low confidence) is marked |
| D2 | Which row a drawn part is | By size, thickness and material, or by area where the row has one. The surest links are made first. A part that agrees in all but one of them is linked and stays open. The drawing per thickness is right where drawings differ (D212) |
| D3 | The list of what does not agree | Drawn and not in the table, in the table and not drawn, another thickness, material or size, no count, drawn only in the complete drawing. What was cut can be shown beside it; it decides nothing |
| D4 | The jobs of an order | Pieces = count for a unit x units, one job for each stock. Nothing is laid on a guess: while a part is open the order is refused and says what is open. A person accepts the link, gives the count, or leaves the part out |

Settled is only what can be meant in one way. Several rows for one drawn part, one row for several drawn parts, an area that does not fit the size,
a material the table does not name, and a thickness the drawing leaves in doubt: all of these stay open, with a proposed count where there is one.
An outline with a defect stops the order, since it would be missing from it, unless it is left out by name.

## The margin (D216)

`with_room(job, least)` lowers the margin only for a job with a part that does not fit otherwise, to as much as that part leaves and never below
`least`. The value is given, not written in the code. Beda: 0.5 mm.

## Parameters

| Parameter | Default |
|---|---|
| `SAME`: two sizes are the same | 1 mm |
| `AREA`: two areas are the same | 0.2 % |
| `NEAR`: may be the same part in two versions (stays open) | 15 mm |

## Tests and results

Synthetic: `tests/test_d_demand.py`, 19 tests. Real: `tests/test_d_factory.py`, private: the drawings and cutting programs of two orders against the
two part tables of the repository.

| Criterion | Result |
|---|---|
| Every drawn part and every row to cut is in exactly one place: linked, or in the list | pass, both orders, both tables |
| Order 1: counts settled by the library against the pieces really cut | 22 of 23 the same; the other one is in the list |
| Order 1: drawn parts settled | 23 of 48; 12 of the open ones are drawn only in the complete drawing and were not cut |
| Order 2 | the model is not in the library; the older table has it, with 5 of 38 parts settled, since most of its counts come from nests |
| Jobs from the settled counts are laid without a violation | pass |

## Remaining limitations

- Lines that form no closed contour are no part and are not counted here; G2 and G3 list them.
- Names are not compared: the drawings carry none.
- Rows without a size and without an area cannot be linked.
- The older table has no row ids; its rows are named by their line in the file.
- Versions of a model are told apart only by the model id. Demand from the plan (units per order) is given by the caller.
