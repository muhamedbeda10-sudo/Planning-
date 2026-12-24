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

- `run.py` takes these methods, comma-separated: `rect`, `hybrid`, `repeat_fill` and `kK`.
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
- The report's Shapes column says `rectangles (Nestbolt missing)` when Nestbolt was not found: those figures are not the build's.

## Limits

- **Units are inferred.** `make_blocks.py` guesses a block's unit count from its piece counts (ties go to the folder's `NNU`). So `k6` is 6 kits of the block's pieces, which is 6 transformers only when `units` matches `units_folder`. Check that column before reading the kit table as whole units.
- **One block = one thickness.** A unit is complete only when every thickness of its order is cut. The kit table is per block; to judge a batch for a whole order, read the blocks of that order together.
- **Order units.** An order's units come from its folder name (`12007 E17M15 - 210U` = 210), else the layouts table. A folder with a second run inside (`10017E11M11-22U` holds a `7U` run) is one order of the folder's units; the day split then has fewer days than the pieces would need.
- **Sheet size.** An order job keeps the operator's sheet size; the engine does not choose another one (the plan takes the library's size per part).
- **Server.** The live server has 2 cores and runs the app too. Run at most `1` job at a time there (`python run.py <root> <out_dir> 1 ...`). Measured 09-12: 9 blocks cold 23 min, warm 47 s.
