# The plan is built from the library's cut parts, not from a frozen pickle

Planner audit 12-12 (#461, G1; #462). The planning library lives in the app (ADR 0043): its cut parts are edited on Admin › Planning library and written over `10_TX_Library/tx_cut_parts.csv` before every engine run. The build did not read that file. `plan.py` read `plan_build/P.pkl`, a pickle of the same list made on 04-12 by the old library scripts, which no edit ever reached. On 12-12 it differed from the library on 176 laser part lines of 43 of the 65 models (151 library parts never planned, 20 other quantities, 5 parts the library no longer cuts), and every plan failed release check item 12 ("plan = the library's full cut-part list"), W50 with 120 rows.

## Decision

1. **One reader of the parts list:** `plan_build/plan/parts_source.py`, `load()`. It reads `10_TX_Library/tx_cut_parts.csv` and gives the build the rows it had before: `model`, `part`, `fb` (`FB-` + design code), `grp` (the plan group TN / TC / CF / CB) and `set_group`, the detailed group (`MB`, `FF`, `AR` named by the row's assembly when that group belongs to the row's plan group, else the plan group; `GRP` maps them back).
2. **The cut set is the library's:** a laser row is read only when `in_cut_set` is `Yes` or `Yes (size TBD)`, the rule of release check item 12. A part taken out of the cut set in the app is not planned, whatever its machine says. Profile, fin and bought rows are read as they are.
3. **Row order is the part id** (model, then part id), so the order of the file's rows never changes a plan.
4. **Every script that needs the parts calls it:** `plan.py`, and the scheduler's check for a cut part with no quantity (now keyed by the plan group, so an MB / FF / AR part blocks its TN / TC assembly as `plan.py` would). Nothing on the build path opens `P.pkl` any more (a test holds it); the build record (a plan's and its nesting's) and the schedule's fingerprint hash the cut parts file in its place.
5. **The file `P.pkl` stays in the folder, unread, for one reason:** a plan folder pins the scheduler it was built with (`_scheduler/`, D074), and "Generate nesting" of a plan built before this runs that pinned copy, which opens `P.pkl` for its missing-quantity check. It goes with the dead scripts of #464, once no plan built before this deploy waits for its nesting.
6. **Assemblies and ERP sheet lines stay in `A.pkl` / `B.pkl`** until they are library tables too (#466).
7. **A row the build could only drop without a word stops it:** a plan group that is not TN, TC, CF or CB, or a laser row whose `in_cut_set` is neither of the two cut values nor a `No ...`, raises in `load()` with the part ids and where to correct them. The app's Cut parts table takes a plan group only from the same four values (`PLAN_GROUPS` on both sides, a test keeps the two lists equal), so the typo is refused where it is typed. Spaces around either value are not another value.
8. **Free nesting brings the library in before it reads a model's parts** (its part list and its fill from orders), once per request: the parts cache follows the file, and the file follows the app.

## Considered options

- **Regenerate `P.pkl` from the library before each build.** Rejected: a second copy with a step that can be skipped, the fault this fixes.
- **Read the app's table over HTTP in `plan.py`.** Rejected: the sync already writes the file once per run, the release check reads the same file, and a build must not depend on the app being up mid-run.

## Consequences

- A plan built after this is deployed has the library's parts: for one unit of every model, 4,565 laser pieces instead of 4,385 (1,860 part lines instead of 1,714); release check item 12 passes on the parts list. Plans built before keep their files; build a new plan to get the missing parts. The nesting of a plan accepted before the deploy is built with the library's parts too, so it holds the parts its plan lacked.
- A library edit made between a plan's acceptance and its nesting reaches the nesting build (the pickle never pinned it either). The nesting build's release check compares with the library as it is then.
- Sheets and machine hours of a plan move with the parts added. W50 (by model, six days, no nesting) built before and after: 928 -> 1,033 part rows, 9,780 -> 10,496 laser pieces (716 pieces the week's units need were not in the plan), 431.9 -> 437.2 net sheets, 201.6 -> 205.7 Bodor hours; the release check goes from BLOCKED (item 12, 120 rows) to OK.
- The old library-making scripts beside the build (`parts.py`, `geom_apply.py`, `lib.py`, `excel.py`, `run_all.py`) still name `P.pkl`; nothing runs them, and they go with the dead scripts of #464.
- Transformers only: LV and MB have no cutting planner (ADR 0026).
