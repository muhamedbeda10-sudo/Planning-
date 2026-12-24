# S1 to S5 | How an order is made

Status: implemented (D219), checked by Claude. Code: `nestlab/produce/`. This is stage 5.

## What it does

```python
from nestlab.produce import Later, Order, PRESETS, REPEAT_FILL, Search, compare, complete_units, fill, limiting, produce, search
order = Order(sheet, needs_of_one_unit, units, profile)                                     # S1
result, tried = search(order, engines, Search(budget=30, least_margin=least))               # S2
result, left = produce(order, REPEAT_FILL, engines, later, model)                           # S3, S4
rows = compare(order, PRESETS, engines, later, model)                                       # S5
complete_units([result_of_each_stock, ...]), limiting([...])                                # units that are whole over all stocks
```

| | What | How |
|---|---|---|
| S1 | Programs and complete units | A program is one layout and how often it is cut; equal sheets are one program, also between a kit and the rest. A unit is complete when every part of it is there: the smallest of pieces / count over all parts, and over all thicknesses. `missing` compares the pieces of all programs with the order, both ways: nothing is rounded up. `finished()` says how many units are complete after each sheet |
| S2 | A kit that is repeated | K units are laid together and cut floor(units / K) times; the units left over and single pieces are laid on their own. The search lays the kits with the lowest sheet bound (by area) first, the smallest kit of every bound before the second one, and skips a kit that cannot win. Fewest sheets, then fewest programs, then the smaller kit (D163, D176) |
| S3 | Kit or free layout | A written rule: always the kit, always free, `repeat_first` (the kit, unless the free layout needs fewer sheets with no more programs: D180, D183), or `within` (the kit while it saves programs and needs at most 1 sheet or 3 % more: D072). The figures of both are in the notes of the result |
| S4 | Pieces of later days | The free room of the sheets, holes included, is given to the engine; the pieces that lie there do not move and no sheet is added. Pieces of the same model first, then fillers of any model, of each the nearest day first (D167); with the scope `any` the day comes before the model (D045). Programs cut most often choose first. Every piece taken is taken off its own day once. `Order.less` is the later order without them: whole units, and the pieces beyond them; the units it completes are still counted over the whole order |
| S5 | Presets side by side | `operator`, `repeat_fill`, `hybrid`, `auto`, as the planner names them (D080), or an own `Strategy`; for each one sheets, programs, kit, complete units, utilisation, cut length, pierces and pieces pulled |

Every layout, also a filled one, goes through the validator of stage 2.

## Parameters

| Parameter | Default |
|---|---|
| `Search.fill`: part of a sheet nobody fills more than; a lower value leaves out more kits unseen | 1.0 (nothing is left out wrongly) |
| `Search.sheets`: a kit holds at most about so many sheets of pieces | 4 |
| `Search.tries`: kits that are laid | 6; one unit on its own comes on top |
| `Strategy.extra_sheets`, `extra_share`: what `within` allows | 1, 3 % |
| `Strategy.scope`, `days`: what may be pulled, and from how many days ahead | same model and fillers, all days given |

## Tests and results

Synthetic: `tests/test_s_produce.py`, 26 tests (two need `NESTBOLT`). The engine changes: `tests/test_p_place.py`, 54 tests.

| Criterion | Result |
|---|---|
| Every kit from 1 to 6 units makes exactly the pieces of the order, with the units left over and pieces beyond whole units | pass |
| Kit search on shapes where the best kit is known | pass |
| The rule between a kit and a free layout against a table of cases | pass |
| Pulled and left pieces add up to what the later days needed; pieces of the day do not move; no sheet is added | pass, also on a real model |
| An order without the pieces already cut: whole units and single pieces add up to the rest | pass |

By hand, on the most complete model of the library (stage 4; not a test in the repository, no violation in any layout):

| Stock | Units | Kit | Free layout | `repeat_first` | `within` |
|---|---|---|---|---|---|
| 5 mm | 210 | 7 units: 90 sheets, 3 programs | 89 sheets, 13 programs | kit | kit |
| 3 mm | 210 | 9 units: 117 sheets, 6 programs | 117 sheets, 10 programs | kit | kit |
| 4 mm | 30 | 4 units: 38 sheets, 8 programs | 32 sheets, 31 programs | kit | free |

In 4 mm, with two later days of 20 units each of the same model (days made up for the trial), the free room takes the kit layout from 72 % to 88 % and
the free layout from 85 % to 91 % on the same sheets. That took 160 to 280 s for one layout.

Two faults of stage 3 were found and corrected on the way: Nestbolt takes the hole of a zone for a part of the zone, so a zone is now cut into pieces
without holes; and `Rectangles` gave up when one piece had no place on a given number of sheets, instead of leaving only that piece out.

## Remaining limitations

- A program that is cut several times takes the same later pieces every time. It takes none of a part when the later day needs fewer than one for each run, the runs of an equal sheet of the rest included;
  the program is not split for them.
- One sheet size for one stock. Two sizes are two orders, laid and compared one after the other.
- A kit is searched for one kind of unit. Several models in one day are laid freely (`mixed`), or each with its own kit.
- The engine is told nothing of kits: that a kit layout is the best there is, is not proved. `tried` shows what was laid.
- The order in which programs are cut is not planned; `finished()` takes the kits first and the rest at the end.
