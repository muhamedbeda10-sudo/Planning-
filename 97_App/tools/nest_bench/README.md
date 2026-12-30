# Nesting bench

Measures the nesting engine against the operator's real CypNest programs. Read-only on the library.

- **Blocks.** One block per operator nest file and sheet size: 153 blocks, 2,338 sheets, from `10_TX_Library/nesting/patterns/tx_nest_patterns.json.gz`.
- **Pieces.** The engine gets the operator's exact pieces and quantities. The default uses his own outlines, so the test is engine against engine. With `SHAPES=lib` it uses the library outline where one matches.
- **New order.** By default (`new`) the order's own programs are kept out of the operator-program reuse (D164), as for an order that was never cut before.

## Run

On the PC, from `planner/97_App/tools/nest_bench` (Python of the planner venv):

```
python make_blocks.py <planner root>                     # writes blocks.csv (once; same file -> same block ids)
python run.py <planner root> <out_dir> 14 repeat_fill all # all blocks, 14 at a time, biggest first
python report.py <out_dir>                               # our sheets vs the operator's, per method
```

- `run.py` takes these methods, comma-separated: `rect`, `hybrid`, `repeat_fill`, `lab` and `kK`.
  - `lab` gives the same pieces to the lab engine (`engine/nestlab`) by its own defaults (`lab_lane.py`): whole jobs, the operator's outlines.
  - `kK` is a fixed kit of K whole units, for the batch study: `k1,k2,k3,k4,k6,k8`.
  - Write `python report.py <out_dir> kits` for that table.
- To choose blocks, give ids (`B075,B078`) or a filter (`filter:pieces<=2000`).
- Set `ORDER=small` to run the small blocks first.
- `run.py` skips a job whose result JSON is already there. To re-run a job, delete its JSON. Leaving the cache folder in `<out_dir>/cache` gives the warm timing.
- Set `NESTBOLT` when the binary is not in `engine/nestbolt`. Without Nestbolt, every method nests with rectangles only.
- `keys.py` holds the keys both scripts share (piece type, sheet size, result file name), so blocks.csv and the bench always agree.
- `run.py` points `NEST_SETTINGS` at a file that does not exist, so every PC nests with the methods' own settings; each JSON records them (`nest_settings`).
- One result JSON per job holds:
  - our sheets and programs, against the operator's sheets and programs;
  - the lower bound `ceil(true area / sheet area)`;
  - the layout chosen and the kit sizes tried (`choice.cands`);
  - the run time, geometry problems (`n_bad`), and whether every piece was placed (`placed_ok`).

## Whole orders (#465)

The operator nests a whole order per thickness, not a day at a time. `orders.csv` (written by `make_blocks.py` beside `blocks.csv`) holds one job per order (month + BOM folder), material, thickness and sheet size: the order's blocks of that sheet together, the order's units from its folder name, and `case` = one of the six orders of the operator nesting report (`keys.REPORT_ORDERS`).

```
python run.py <planner root> <out_dir> 1 repeat_fill cases       # the six orders, each nested whole
python run.py <planner root> <out_dir> 1 repeat_fill cases-u30   # the same pieces day by day, 30 units a day
python report.py <out_dir> orders                                # writes orders_report.csv + orders_report.md
```

- A job is `O###` (whole) or `O###-uN` (each day its own block of N units' share of every piece, as a plan nests them; `keys.day_shares`). `orders` instead of `cases` runs every order.
- Each job gives sheets, use (parts area / sheets area), **weak sheets** (used under NR42's 40 %) and programs, beside the operator's: his sheets, use, weak sheets (programs he cut under 40 %) and programs. Use is the parts' true area over the sheets for both sides; weak sheets come from `nesting.kpis`, the rule behind every plan's `nest_kpis.csv`. Programs of a day-by-day job count a program cut on two days once (a plan's `nest_kpis.csv` counts them per block, as each day loads its own).
- The report's Shapes column says `rectangles (Nestbolt missing)` when Nestbolt was not found: those figures are not the build's. For the lane `lab` the column says nothing to go by: look whether NESTBOLT was set.

## The 22 `cases` jobs, 30-12

Sheets / programs / weak sheets. "Before" = `b90afce`; "A1 to A3" = sheet edge 0.5 mm where a part needs it (NR23), `sheet_limit` `within:3` (NR30), at most 3 units a program (NR43); of the three only NR23 is in the plan's engine (D240). The lab ran 3 jobs at a time, the plan engine 4, from an empty cache: the seconds compare roughly.

| Job | Operator | Plan engine before 30-12 | Plan engine, A1 to A3 | Lab engine | Seconds, plan before / lab |
|---|---|---|---|---|---|
| O006 | 105 / 1 / 0 | 122 / 14 / 1 | 105 / 17 / 0 | 105 / 17 / 0 | 646 / 110 |
| O007 | 72 / 3 / 1 | 72 / 3 / 0 | 72 / 3 / 0 | 72 / 3 / 0 | 1114 / 468 |
| O014 | 23 / 1 / 0 | 23 / 1 / 0 | 23 / 1 / 0 | 23 / 1 / 0 | 101 / 35 |
| O015 | 11 / 1 / 0 | 11 / 3 / 0 | 11 / 3 / 0 | 11 / 3 / 0 | 53 / 8 |
| O016 | 10 / 2 / 1 | 10 / 2 / 0 | 10 / 2 / 1 | 10 / 2 / 1 | 24 / 27 |
| O017 | 2 / 2 / 0 | 2 / 2 / 0 | 2 / 2 / 0 | 2 / 2 / 0 | 26 / 16 |
| O019 | 20 / 2 / 0 | 20 / 2 / 0 | 20 / 2 / 0 | 20 / 2 / 0 | 157 / 20 |
| O020 | 5 / 3 / 0 | 5 / 3 / 0 | 5 / 3 / 0 | 5 / 3 / 0 | 137 / 174 |
| O021 | 1 / 1 / 0 | 1 / 1 / 0 | 1 / 1 / 0 | 1 / 1 / 0 | 33 / 72 |
| O055 | 26 / 1 / 0 | 26 / 2 / 0 | 26 / 2 / 0 | 26 / 1 / 0 | 105 / 36 |
| O056 | 2 / 2 / 1 | 2 / 2 / 1 | 2 / 2 / 1 | 2 / 2 / 1 | 31 / 13 |
| O069 | 43 / 6 / 0 | 41 / 29 / 0 | 41 / 29 / 0 | 43 / 12 / 0 | 153 / 25 |
| O070 | 76 / 10 / 0 | 75 / 16 / 0 | 75 / 16 / 0 | 75 / 11 / 0 | 34 / 15 |
| O071 | 23 / 11 / 1 | 23 / 18 / 1 | 23 / 18 / 1 | 23 / 10 / 0 | 133 / 26 |
| O072 | 11 / 4 / 2 | 29 / 3 / 29 | 10 / 4 / 0 | 29 / 3 / 29 | 120 / 163 |
| O073 | 2 / 2 / 2 | 2 / 1 / 0 | 2 / 2 / 2 | 2 / 1 / 2 | 19 / 61 |
| O074 | 5 / 2 / 1 | 5 / 2 / 1 | 5 / 2 / 1 | 5 / 2 / 1 | 261 / 179 |
| O124 | 3 / 3 / 0 | 3 / 3 / 0 | 3 / 3 / 0 | 3 / 3 / 0 | 10 / 6 |
| O125 | 3 / 3 / 0 | 3 / 3 / 0 | 3 / 3 / 0 | 3 / 3 / 0 | 28 / 32 |
| O126 | 10 / 2 / 0 | 10 / 2 / 0 | 10 / 2 / 0 | 10 / 2 / 0 | 30 / 17 |
| O127 | 5 / 1 / 0 | 5 / 1 / 0 | 5 / 1 / 0 | 5 / 1 / 0 | 103 / 34 |
| O128 | 1 / 1 / 1 | 1 / 1 / 1 | 1 / 1 / 1 | 1 / 1 / 1 | 0 / 5 |
| **22 jobs** | 459 / 64 / 10 | 491 / 114 / 34 | 455 / 119 / 7 | 476 / 86 / 35 | 3318 / 1542 |

- **What each change gives, in sheets:** NR23 alone moves one job, O072 (29 to 10). NR30 alone: 474, all of it O006 (122 to 105). Both: 455. NR43 on top: 455 as well, no sheet more; one program more (O073, 1 to 2) and three weak sheets more.
- **Programs do not fall:** 114 before, 119 after. NR30 takes a layout with fewer sheets and more programs (O006, 14 to 17), and an order cut whole never needed kits over 3 units but for O073 and O016 (a weak sheet more). The programs are where the operator is still ahead (64).
- **On a real week the picture is another one, so NR30 and NR43 stay as they were (D234). NR23 is in the plan's engine since the choice of a way (D240).** One plan of a week, nested whole four times with true shapes, before the change = 100: every version has one sheet less, and the final layouts (`layouts` of `nest_blocks.csv`) come to 102 with NR23, 100 with NR23 and NR30, 106 with all three. These jobs are whole orders nested alone and cannot show that: measure a nesting rule on a whole week too. And count `layouts`, not `programs`: that column counts the layout as it was chosen, before its free room is filled with pieces of later days.
- **The lab engine** needs 476 sheets and 86 programs: fewer programs in O055, O069, O070 and O071, the same sheets but for O069 (43 against 41) and O072 (29: it lowers the edge only for a part that does not fit at all).

## A dense one-sheet kit like the operator's (O006), 30-12

The operator cuts one program of 28 pieces 105 times, at 93 %. Three tries on the bench; nothing of it is in the plan's engine.

| Try | Result |
|---|---|
| 1. The lab engine on those 28 pieces | **One sheet, 93.0 %**, with its rectangles in under a second and with Nestbolt in 11 s |
| 2. The same, each part turned a quarter before the start | With the long side of the parts along the long side of the sheet: one sheet. Across it: 27 pieces on the first sheet, one on a second |
| 3. The whole job with the kit counted as the pieces ask (105 kits, not the 210 units of the folder's name) | Lab engine: **105 sheets, 1 program**, the operator's own figure. Plan engine (`k1`): 105 sheets, 17 programs |

Why the engine never found it: two of the parts come once for two units (105 pieces for 210 units), so they are no whole pieces of one unit and are laid loose, outside every kit. A kit counted by what the pieces share (here 105) holds them. The way into the plan's engine is two steps: count the kit that way, and lay it as the lab's rectangles do. That is a new item, not done here.

## Limits

- **Units are inferred.** `make_blocks.py` guesses a block's unit count from its piece counts (ties go to the folder's `NNU`). So `k6` is 6 kits of the block's pieces, which is 6 transformers only when `units` matches `units_folder`. Check that column before reading the kit table as whole units.
- **One block = one thickness.** A unit is complete only when every thickness of its order is cut. The kit table is per block; to judge a batch for a whole order, read the blocks of that order together.
- **Order units.** An order's units come from its folder name (`12007 E17M15 - 210U` = 210), else the layouts table. A folder with a second run inside (`10017E11M11-22U` holds a `7U` run) is one order of the folder's units; the day split then has fewer days than the pieces would need.
- **Sheet size.** An order job keeps the operator's sheet size; the engine does not choose another one (the plan takes the library's size per part).
- **Server.** The live server has 2 cores and runs the app too. Run at most `1` job at a time there (`python run.py <root> <out_dir> 1 ...`). Measured 09-12: 9 blocks cold 23 min, warm 47 s.
