# 97_App: the planning app

Runs on the server only, as an application of its own (ADR 0110, see `../README.md`).

## Parts
- **Backend** `app.py` (Python stdlib server), `core/`:
  `plans.py` (reads plan Excel), `runner.py` (new plan, simulation, one-day Excel), `nesting.py` (nest outputs of a plan),
  `library.py` (library CSV tables), `db.py` (SQLite, D066), `common.py`.
- **Planner** `99_Scripts/tx/scheduler` (D065): `make_demand.py` adapter is copied into each plan folder (every plan is the scheduler's, ADR 0073);
  `simulate.py` runs what-ifs in `data/sims/<id>`.
- **Database** `data/atc.db`: the plans' backlog and actual cuts and the audit log, made by `db/migrations/*.sql`. The library is not in it:
  it is this repo's CSV files (ADR 0110). Tests `tests/test_db.py`.
- `tools/nest_bench/`: nesting bench, re-nests every operator CypNest program and compares sheets (read-only; see its README).
- **UI** `web/` (Next.js static export, design + components from Beda's repo, read-only reference clone in
  `_ref/Production-Control`). Build: `tools\build_web.cmd` -> `web/out`, served by app.py at `/`. `web/out` is committed: the server image copies it, with no Node build of its own. `npm run build` also writes `out/.source-hash`; the planner image workflow fails when
  the web source changed without a rebuild (`node tools/source-hash.mjs --check`).
  Portable Node in `tools/node` (`tools/get_node.ps1`). Checks in `web/`: `npm run typecheck`, `npm run lint`, `npm test`
  (node --test, Node 22.18+; `happy-dom`, a dev-only library, is the page for a test that reads one: `lib/pageBar.test.ts`).

## Screens (one workflow, Beda 03-12: no duplicate screens)
1. **New plan**: demand file -> plan method (Batch by model; Fit the nesting; Manual), dates, day limit, priority (what the file holds shows at once) -> **Build** makes the **preview** (scheduler, no
   nesting; Stop ends it) with its capacity bottleneck -> **What-if** (step 5, optional: urgent order / capacity / shortage / laser down tried on the
   same inputs and the same backlog, then "Use in the plan" puts it into the next build) -> **Generate nesting** (step 6:
   the same plan with drawings, nested the one way, Repeat + fill (ADR 0073); it reuses the preview's backlog files and
   pinned scheduler, so the days are the same).
2. **Plan** (Plans -> a plan), three tabs (D178): **Overview** (sets and sheets per day, then the plan's **capacity**:
   library machines 02_Machines vs this plan — Bodor hours of the engine (= release check info) vs 22 h, fin machine by
   kVA, Hegstar frame sets, units of each assembly vs the day limit; bottleneck; units outside the week), **Days**,
   **Nesting** (Generate nesting on top while the plan has none). The **release badge** in the bar opens the release
   check; **Accept** is in the bar. **Actual cuts** (after the week: units really cut per Bom/SO/MO/assembly; planned -
   cut = the next plan's backlog; the next plan is not built until they are entered) is a fourth tab only when the app
   is not connected to Production Control (connected, the cuts are recorded there, D086; `?tab=actuals` still opens it).
3. Dashboard, Settings (admins only, #416). The Library and Database screens were removed (#418); the library is this
   repo's files (ADR 0110).
4. **Nest** (D248, `docs/design.md`): any parts and quantities laid without a plan, trials side by side, their cutting files.
   The Nesting lab has no screen any more; its service is still on the server and the API (D221, `docs/nesting/screen.md`): trials of the engine `engine/nestlab` on the library's parts, compared and drawn; the decisions about open parts
   and sheet sizes; the copilot. It writes only to `data/nest_lab/`, never to a plan. The copilot is off until the package `anthropic` and `ANTHROPIC_API_KEY` are on the server.

## Audit fixes 03-12 (ATC_Planner_Full_Audit.pdf)
- Workshop file = the days up to the week end only; what does not fit is `overflow.csv` (shown on Capacity / Actual cuts).
- Backlog = planned - ACTUAL cut (db migration 0003 `actual_at`); acceptance is one transaction (a retry works).
- Actual cuts by a file (`core/cut_import.py`): `template` = the accepted plan's open rows with an empty `cut`, `apply` = the filled file, whole or not at all
  (a dry run first; a file older than the records is refused). The same records as typing them.
- What-if: capacity rows in units per assembly are used (0 = no cutting); it takes the same backlog as a build.
- What-if laser down (ADR 0056): a set whose plate no laser up cuts waits for another day; each laser's sheets and hours per day
  (before / after, hours provisional) and, ticked, a rough Repeat + fill nesting (`engine/plan_build/plan/laser_days.py`).
- Sheets per unit for the scheduler = block sheets / units of all order lines (was / the largest single order).
- Complete sets counted per unit of an MO line (the CB own set no longer counts a unit twice or zero times).
- Year change: newest WEEK sheet by its dates; balance weeks across the year; `demand_days.csv` has full dates.
- Lead days must be whole (3.9 is refused, not cut to 3).
- Build status: `done` only with RELEASE OK; `release_failed` (verdict not OK or none) and the error are in the builds list.
- One-day export file keyed by plan folder + content (two plans with the same name no longer share it).
- Nesting: cache key holds the holes and the whole outline; sheet signature holds the true shape (180 deg turns);
  release item 11 tests every close pair on the true shapes (thin overlaps fail), placements written to 1e-6 mm;
  `sheet_limit = zero_extra` is a hard cap on the sheets issued (flagged + release fails instead of a raise);
  an outline of another part name is used only as Medium with a note. requirements: matplotlib + pillow.
- `/api/ping` returns the app folder, so a start script can tell this copy from another one on the port. Nestbolt is found in `engine/nestbolt` (it fell back to rectangles before).
- P1 verification matrix: `engine/scheduler/verify_plan.py <plan folder>[::<demand file>] ...` checks the plan method
  (`scheduler.PLAN_METHODS`) x order priority x backlog on a plan folder's inputs against the hard rules; a pass / fail table
  and `--out verify_report.json` (nothing in the plan folder changes). Heavy: run on the laptop / PC.
- Tests: `tests/test_backlog.py`, `test_capacity.py`, `test_runner_audit.py`, `test_app_ping.py`,
  `engine/scheduler/tests/test_audit_fixes.py`, `engine/plan_build/tests/test_audit_nesting.py` (+ the existing suites).

## Rules the app follows
- Plans come only from the ONE build (`99_Scripts/tx/plan_build`) through the demand-file runner copied into
  `90_Plans/TX_APP_<date-time>_<demand>/`; parameters in its sched_params.json and the build's environment (the copy stays the engine's own text, ADR 0073).
- Nesting ON = the build's engine (hybrid, D060); nesting OFF = quantities only (`nesting.no_nest`, #644).
- The app does not edit `99_Scripts`. The library's CSVs change only in this repository (a pull request), never in the app.

## Data written by the app
`data/atc.db`, `data/app_runs.csv`, `data/demand_inbox/`, `data/tracker_inbox/`, `data/sims/`, `data/day_exports/`,
`data/server.log`, `data/excel_pids.txt` (the Excel processes the engine started: id + start time + the engine process;
office.reap ends only those a killed build left, at app start and before each build, Windows only).

## Server for Production Control (03-12, D090)
- HTTP/1.1 keep-alive: every reply has a Content-Length, every request body is read first, idle connections close after 60 s.
- `GET /api/busy` -> `{run, sim, compare, redraw, day_sheet, busy}`: the stop / update scripts end the app only when `busy` is false.
- `POST /api/run/cancel` `{run_id}` stops the build that runs, with everything it started: its row reads `cancelled`, its folder holds the mark `CANCELLED` and is no plan. Another `run_id`, or nothing running: 409. An accepted plan and the records stay as they are.
- `GET /api/plan` lists the plan's other files in `files` (the nesting PDF, `stage_times.json`, `late.csv`, `backlog_same.csv`: those that are there), each fetched by `/api/download`.
- A plan is nested from its own copy of the week's workbook, so the upload may be deleted after the build.
- The actual cuts by a file (D234): `GET /api/plan/cuts/template?plan=<plan_id>` gives the .xlsx to fill in, `POST /api/plan/cuts?plan=<plan_id>&dry_run=true` with the filled file as the body tells what it would do and writes nothing; `dry_run=false` writes it, as saving the Actual cuts screen does. Left out, it is a trial. A refused file answers 400, 409 when the records changed after it was made, with each reason in `errors`; a trial answers 200 with `ok: false`. A file over 1 MB is not read, trial or not: 413 with `error` alone; one that unpacks to more than 20 MB is refused like any other wrong file.
- `GET /api/library/tables`, `GET /api/library/table?name=`: the library's tables, read only; an unknown name is 404.
- **A nest changed by hand (D255):** `core/hand_nest.py` keeps the drafts and versions (tables `hand_drafts`, `hand_nests`), the engine's `hand_nest.py` reads a finished nesting, judges it and writes its files, `hand_ops.py` holds the moves. `GET hand_nest/list?nest=` (blocks), `state?nest=`, `open?nest=&block=` (shapes, versions); `POST hand_nest/do {nest, block, rev, ops: [{op, ...}], whole, go: undo|redo|drop|version, picture: program}` -> every program with its pieces by `id`, what was said to each op, the figures, a PNG when asked; `lay`, `save {rev, yes, note, keep, again}`, `nest {nest}` (a plan's nesting made again with what was saved). `nest` = a free nesting's id or the path of a nested plan's Excel file. The ops, each described at its `op_...` in `hand_ops.py`: move, turn, push, against, fit, swap, lock, unlock, group, ungroup, apart, share, off, put, program, fill, row, finish, press, rules, spread, split, runs, new, drop, measure.
- `/api/v1/<route>` answers a program with a token: the same routes, those its scope lists (`core/api_token.py`; made, changed and closed: `docs/deploy.md`).
- **A free nesting by a program** (token `all`): `GET free_nest/parts?model=<model>` gives the parts of one unit; `POST free_nest/start {"lines": [...]}` takes those of them that are to be cut, each with its key (`model, assy, part, thk, mat, size`), `qty` (pieces a unit x units), `units` (0 = loose pieces) and, to choose its sheet, `sheet` ("1220x2440", "1500x3000", or another); `GET free_nest/jobs` says when it is done; `GET free_nest/result?id=` gives the sheets, programs, use, the way each block was laid and why, and for each layout the path of its picture (`GET image?path=`) and its DXF (`GET download?path=`, all of them: `all_dxf`). Which way a block is laid is no input: the planner tries them all and takes the best.
- **Say what the nesting must do** (D256, the same `POST free_nest/start`, on its own or beside `lines`): `orders: [{model, mo?, so?, due?, units: 5 | {"TN": 3}, role: "whole" | "fill"}]`; `mix: "saves" | "always" | "never"`; `first: ["sheets", "programs", "clean", "due"]` in the order that matters; `sheets: [{mat, thk, sheet}]`; `edge: 0.5` (mm kept free at the sheet's edge for this nesting alone: the library's usual 3 without it, never under its least one, 0.5; the least one is still taken where a part fits no other way or two cuts would lie a hair apart, as with 3); `wishes: [{want: "alone" | "together", parts: [{model, assy, part, thk, mat}]}, {want: "per_sheet", model, mat, thk, n}, {want: "clean_end", mat, thk, n}]`; `variants: [{name, mix?, first?, sheets?, wishes?, edge?}]`, each a trial of its own, one after the other (`ids` in the answer). `GET free_nest/result` then says for each order what was cut, for each wish what it costs in sheets, and for each part its order. Trials only: nothing of a plan changes.
- Inside the PC frame every route change posts `{type: "planning:location", href}` to the parent (its own origin only).
