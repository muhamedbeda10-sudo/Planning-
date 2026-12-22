# P1 to P8 | Laying the parts on sheets

Status: implemented (D215), checked by Claude. Code: `nestlab/place/`. The eight capabilities work on one object, a run, so they have one record.

## What it does

```python
from nestlab.place import InHoles, Job, Need, Nestbolt, Objective, Rectangles, better, metrics, run, run_first, settle, write_sheet
job = Job(sheet, [Need(shape, 12), ...], profile)                      # shapes, sheet and profile of nestlab.rules
runs = [settle(run(job, e, seed=1, budget=30)) for e in (InHoles(Nestbolt()), Nestbolt(), Rectangles())]
best = better(runs, Objective(('sheets', 'material', 'cut_length')))   # P7
metrics(best).row(); best.record()                                     # P6, P1
for k, report in enumerate(best.reports): write_sheet(report, f'sheet{k}.dxf')          # P8
```

No engine judges itself: every sheet of every engine goes through the validator of stage 2 before anything else sees it.

| | What | How |
|---|---|---|
| P1 | One way to call an engine, and a record of each run | Engine, version, seed, budget, time, hash of the job, violations, pieces missing. `run_first` takes the first engine that lays the job without a violation, and the run says which one did not and why (`degraded`). Where a sheet breaks a rule no engine knows (short or crowded common lines, depth in holes) the job is laid once more in a way that cannot, and the run says so |
| P2 | Rectangles | MaxRects on the boxes of the parts, quarter turns. Fast, needs no other program |
| P3 | True shapes | Nestbolt 0.2.0 by its command line. It gets the polygons of G8, which hold all of the true part, and adds nothing. Its work is counted, not timed: the same job, seed and budget give the same sheets. A run stopped by the clock is an error, not a result |
| P4 | Holes first | One search fills all holes of all hosts; then each host goes on the sheet as a full plate and takes along what lies in it |
| P5 | Pushed together | Pieces slide towards one or two sides until they meet, so that straight edges can be cut once and the free room is in one place. Kept only where the sheet is still right |
| P6 | Numbers | Sheets, utilisation (net area), offcut, material, length to cut with shared lines once, starts of the torch, pieces in holes. Each has one definition, in `metrics.py` |
| P7 | Which run is better | An order of numbers, and how much of one may be given up for another, in its own unit. No hidden weights. A run with a violation or a missing piece never wins |
| P8 | The file for the cutting software | True lines and arcs, never the polygons. Every part whole, or every line once. The file is read again and judged; one that does not hold the sheet is not kept |

## The true-shape engine

Nestbolt (MIT) is built from its public source at tag `v0.2.0`: `cargo build --release --locked --bin nestbolt`. Its path is given or read from
`NESTBOLT`. It is not needed for the rest of the package. Without it `run_first` goes on to the next engine.

Two of its habits are made up for:

- it keeps the gap to the edge of the sheet as well, so the sheet is given with that much around it;
- it searches in single precision with a reserve that grows with the sheet, up to 0.6 mm on a sheet 6 m long. A part as wide as the usable sheet
  is then refused. Such a part is given a little narrower in that direction only and put back exactly between the margins.

## Tests and results

Synthetic: `tests/test_p_place.py`, 45 tests, 12 of them need the engine. Real: `tests/test_p_factory.py`, private: the 12 cutting programs
of two orders. The job is the pieces of the program, the margin the one it was cut with.

| Criterion | Result |
|---|---|
| Every sheet of every engine, before and after pushing together, without a violation and complete | pass, 12 of 12 jobs, 3 engines |
| Files written both ways and read again | pass, first 3 sheets of each run |
| The same job, seed and budget twice | the same sheets |
| Sheets against what was cut (15 s of search) | as many on 11 jobs, one more on 1 job |
| Rectangles alone | one sheet more on 2 jobs |

The job that needs one more sheet: the operator filled one sheet to 92.4 % net. The engine lays all but 3 of the 56 pieces on it, the small ones
left over; four seeds and up to 90 s of search did not change that. For several kits at once the loss is smaller: 10 kits take 11 sheets.

Pushing together matters at gap 0: the engine leaves hairlines between the parts, so nothing is shared. On the job with the most to cut,
814 m of contours become 617 m.

## Remaining limitations

- Compared by sheets with what was cut, not by the time on the machine: the speed of cutting and the cost of a start are not known here.
- One sheet size for a job; remnants and several sizes are for stage 5.
- `settle` moves pieces only straight towards a side; it does not turn or exchange them.
- The order of cutting, leads and bridges stay with the cutting software.
- The engine knows one distance: a clearance in holes below the gap is not used.
- A narrowed part (above) whose outline has pockets may get a neighbour in one of them that is up to 0.3 mm too near; the validator then refuses the
  sheet and `run_first` goes on.
