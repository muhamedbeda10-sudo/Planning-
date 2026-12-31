# S1 to S5 | How an order is made

Status: implemented (D219), checked by Claude. Code: `nestlab/produce/`. This is stage 5.

## What it does

```python
from nestlab.produce import Later, Order, Search, complete_units, limiting, produce, ways
order = Order(sheet, needs_of_one_unit, units, profile)                                     # S1
result, left = produce(order, engines, later, model, Search(budget=2))                      # S2 to S5
result.way, result.tried                                                                    # the way taken, every way with sheets and programs
complete_units([result_of_each_stock, ...]), limiting([...])                                # units that are whole over all stocks
```

| | What | How |
|---|---|---|
| S1 | Programs and complete units | A program is one layout and how often it is cut; equal sheets are one program, also between a kit and the rest. A unit is complete when every part of it is there: the smallest of pieces / count over all parts, and over all thicknesses. `missing` compares the pieces of all programs with the order, both ways: nothing is rounded up. `finished()` says how many units are complete after each sheet |
| S2 | The ways of laying a block | `free`: everything laid once. `kit 1` to `kit 3`: whole units laid together and that layout cut again and again, the rest laid on its own (a block of one model). `repeated`: one full sheet that can be cut many times is taken off, then the next one, and what is left is laid freely; a sheet so much fuller than those of the free layout is a way of its own (`ways.FULLER`). A way that does not make exactly the pieces wanted is not given back |
| S3 | The one choice between them | `strategy.pick`, for a block of a plan and for a trial alike: the fewest sheets, then the fewest programs, then the shortest cut, then the smaller kit. One sheet more than the fewest is taken only when it saves 5 programs or more (`WORTH`). Nothing is picked by hand. The reason is in the notes of the result |
| S4 | Pieces of later days | The free room of the sheets, holes included, is given to the engine; the pieces that lie there do not move and no sheet is added. Pieces of the same model first, then fillers of any model, of each the nearest day first (D167); with the scope `any` the day comes before the model (D045). Programs cut most often choose first. Every piece taken is taken off its own day once. `Order.less` is the later order without them: whole units, and the pieces beyond them; the units it completes are still counted over the whole order |
| S5 | The same for plan and lab | `produce` lays every way that fits, takes one by S3, settles its layouts and fills the free room (S4). `tried` holds every way with its sheets and programs |

Every layout, also a filled one, goes through the validator of stage 2.

## Parameters

| Parameter | Default |
|---|---|
| `Search.budget`: work of the engine for one sheet; twice that for a whole layout | 2 |
| `KITS`: units of a kit | 1, 2, 3 |
| `TRIES`: layouts tried for one repeated sheet; `FULLER`: how much fuller it must be than the sheets of the free layout | 14; +3 %, 0, -8 % |
| `WORTH`: programs one sheet more must save | 5 |
| `fill(scope, days)`: what may be pulled, and from how many days ahead | same model and fillers, all days given |

## Tests and results

Synthetic: `tests/test_s_produce.py`, 35 tests (two need `NESTBOLT`). The engine changes: `tests/test_p_place.py`, 54 tests.

| Criterion | Result |
|---|---|
| Every way makes exactly the pieces of the order, with the units left over and pieces beyond whole units | pass |
| The choice between the ways against a table of cases | pass |
| Pulled and left pieces add up to what the later days needed; pieces of the day do not move; no sheet is added | pass, also on a real model |
| An order without the pieces already cut: whole units and single pieces add up to the rest | pass |

By hand, on the most complete model of the library (stage 4, with the kit search of that time; not a test in the repository, no violation in any layout). `repeat_first` and `within` were two rules between a kit and a free layout; both are gone (2026-12-30):

| Stock | Units | Kit | Free layout | `repeat_first` | `within` |
|---|---|---|---|---|---|
| 5 mm | 210 | 7 units: 90 sheets, 3 programs | 89 sheets, 13 programs | kit | kit |
| 3 mm | 210 | 9 units: 117 sheets, 6 programs | 117 sheets, 10 programs | kit | kit |
| 4 mm | 30 | 4 units: 38 sheets, 8 programs | 32 sheets, 31 programs | kit | free |

In 4 mm, with two later days of 20 units each of the same model (days made up for the trial), the free room takes the kit layout from 72 % to 88 % and
the free layout from 85 % to 91 % on the same sheets. That took 160 to 280 s for one layout.

Two faults of stage 3 were found and corrected on the way: Nestbolt takes the hole of a zone for a part of the zone, so a zone is now cut into pieces
without holes; and `Rectangles` gave up when one piece had no place on a given number of sheets, instead of leaving only that piece out.

## S7 and S8: the operator's way in straight rows (D250)

`Rows` (S7) knows the parts and lays one sheet: the tiles a row is made of (one part, two that face each other, a chain with shorter steps), small parts in the
windows of big ones (`_fill`: straight blocks of one part, the largest that goes in first; `facing`: two big ones whose open corners make one larger window), blocks, and their places in the largest free rectangles, or the same blocks laid by Nestbolt. `arranged` (S8) decides which sheets are made
and how often each is cut: several passes follow several orders of doing it, each pass starts with another first sheet; the sheets of the other ways are laid
again in rows too, where they fit. Then the last two sheets that are cut once are laid again, one pressed to one end, and every sheet is laid 3,600 times over
for the tidiest. Tries are counted, never timed. Free nesting asks for it (`nest_ways.rows_on`); a plan's nesting too (the runner sets NEST_ROWS). NEST_ROWS is how many passes it makes at most: 6 in free nesting, 2 for a week plan, 0 = not laid so.

## S9: the free room of a larger sheet first (D251)
`room.py`. Some parts of a thickness lie only on the larger sheet, and beside them there is often room for what would open smaller sheets. For each program of
the larger sheets, the pieces that wait for a smaller one are offered, as many as every run can have; the fullest of 1,600 sheets in rows and 12 of the engine that
still holds the program's own pieces says what goes along. Free nesting then lays both blocks again and keeps them only where fewer sheets are cut in all and not one
more of the larger. A piece whose sheet a person chose stays on it. 23 units of one model, 16 mm: 69 sheets / 3 programs before, 46 / 2 after. Plans do not ask for it:
their pull-ahead fills the larger sheets already (week 49: 88 to 98 % on every block with two sizes).

## S8, `once_more`: a sheet that got its pieces one by one (D257)
A pull ahead, a filler or an engine that knows no rows puts small parts wherever there is room. `once_more` takes what lies on one sheet and lays it again whole:
pressed to one end, then the tidiest of 7,200 tries that may use a fiftieth of the sheet more. `nesting.lay_again` asks for it once the sheets are final, one program at
a time, and takes it only where all of it lies on that one sheet, the clean end is not more than a twentieth of the sheet shorter and the cut not more than 4 % longer.
Operator programs and sheets a wish keeps stay. No sheet or program is added.

## Remaining limitations

- In rows, the parts touch: a block with a gap between its parts (NR01 above 0) is not laid so.

- A program that is cut several times takes the same later pieces every time. It takes none of a part when the later day needs fewer than one for each run, the runs of an equal sheet of the rest included;
  the program is not split for them.
- One sheet size for one stock. Two sizes are two orders, laid and compared one after the other.
- A kit is of one kind of unit. A block of several models is laid freely or as repeated sheets.
- The engine is told nothing of kits: that a kit layout is the best there is, is not proved. `tried` shows what was laid.
- The order in which programs are cut is not planned; `finished()` takes the kits first and the rest at the end.
