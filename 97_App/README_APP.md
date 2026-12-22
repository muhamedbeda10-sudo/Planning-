# 97_App: local planning app (v2, 2026-12-02)

Open: double-click `Start_App.bat` (keep its window open). It opens http://127.0.0.1:8765 in the browser. Offline, local only.
Local only: nothing is pushed to GitHub / Production-Control until Beda says so (Beda 02-12 12:03).

## Parts
- **Backend** `app.py` (Python stdlib server, `E:\CL\.venv`), `core/`:
  `plans.py` (reads plan Excel), `runner.py` (new plan, simulation, one-day Excel), `nesting.py` (nest outputs of a plan),
  `library.py` (library CSV tables), `db.py` (SQLite, D066), `common.py`.
- **Planner** `99_Scripts/tx/scheduler` (D065): `make_demand.py` adapter is copied into each 'auto' plan folder;
  `simulate.py` runs what-ifs in `data/sims/<id>`.
- **Database** `data/atc.db` (D066, D171): `db/migrations/*.sql`; at start every library CSV is synced (taken in if it
  changed alone, e.g. a git pull; export after app edits in the exact CSV format; same rows = in sync, line endings are
  not a change; a table changed in both places with different rows = conflict for Beda). CLI
  `tools/db_sync.py status|sync|export`. Tests `tests/test_db.py`, `tests/test_nesting.py`.
- **UI** `web/` (Next.js static export, design + components from Beda's repo, read-only reference clone in
  `_ref/Production-Control`). Build: `tools\build_web.cmd` -> `web/out`, served by app.py at `/` (the v1 page in `static/` is shown only when `web/out` was never built; no second UI).
  Portable Node in `tools/node` (`tools/get_node.ps1`). Checks in `web/`: `npm run typecheck`, `npm run lint`, `npm test`
  (node --test, Node 22.18+; `happy-dom`, a dev-only library, is the page for a test that reads one: `lib/pageBar.test.ts`).

## Screens (one workflow, Beda 03-12: no duplicate screens)
1. **New plan**: demand file -> objective, dates, day limit, priority -> the **preview** builds by itself (scheduler, no
   nesting) with its capacity bottleneck -> **What-if** (step 5, optional: urgent order / capacity / shortage tried on the
   same inputs and the same backlog, then "Use in the plan" rebuilds the preview with it) -> **Generate nesting** (step 6:
   the same plan with drawings; it reuses the preview's backlog files and pinned scheduler, so the days are the same).
2. **Plan** (Plans -> a plan), three tabs (D178): **Overview** (sets and sheets per day, then the plan's **capacity**:
   library machines 02_Machines vs this plan — Bodor hours of the engine (= release check info) vs 22 h, fin machine by
   kVA, Hegstar frame sets, units of each assembly vs the day limit; bottleneck; units outside the week), **Days**,
   **Nesting** (Generate nesting on top while the plan has none). The **release badge** in the bar opens the release
   check; **Accept** is in the bar. **Actual cuts** (after the week: units really cut per Bom/SO/MO/assembly; planned -
   cut = the next plan's backlog; the next plan is not built until they are entered) is a fourth tab only when the app
   is not connected to Production Control (connected, the cuts are recorded there, D086; `?tab=actuals` still opens it).
3. Dashboard, Library, Database (sync state, conflicts, audit log), Settings. `/simulate/` now opens New plan step 5.
4. **Nesting lab** (D221, `docs/nesting/screen.md`): trials of the engine `engine/nestlab` on the library's parts, compared and drawn; the decisions about open parts
   and sheet sizes; the copilot. It writes only to `data/nest_lab/`, never to a plan. The copilot is off until the package `anthropic` and `ANTHROPIC_API_KEY` are on the server.

## Audit fixes 03-12 (ATC_Planner_Full_Audit.pdf)
- Workshop file = the days up to the week end only; what does not fit is `overflow.csv` (shown on Capacity / Actual cuts).
- Backlog = planned - ACTUAL cut (db migration 0003 `actual_at`); acceptance is one transaction (a retry works).
- What-if: capacity rows in units per assembly are used (0 = no cutting); it takes the same backlog as a build.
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
- Start_App: if the port is held by ANOTHER copy of the app (an old E:\CL copy did), it says so and does not open it
  (`/api/ping` returns the app folder). Nestbolt is found in `engine/nestbolt` (it fell back to rectangles before).
- P1 verification matrix: `engine/scheduler/verify_plan.py <plan folder>[::<demand file>] ...` checks every plan method x
  order priority x backlog on a plan folder's inputs against the hard rules and each method's promise; a pass / fail table
  and `--out verify_report.json` (nothing in the plan folder changes). Heavy: run on the laptop / PC.
- Tests: `tests/test_backlog.py`, `test_capacity.py`, `test_runner_audit.py`, `test_app_ping.py`,
  `engine/scheduler/tests/test_audit_fixes.py`, `engine/plan_build/tests/test_audit_nesting.py` (+ the existing suites).

## Rules the app follows
- Plans come only from the ONE build (`99_Scripts/tx/plan_build`) through the demand-file runner copied into
  `90_Plans/TX_APP_<date-time>_<demand>/`; parameters by exact one-time text replacements of that copy only.
- Nesting ON = the build's engine (hybrid, D060); the copy's nonest.py no longer forces the old rectangle engine.
- The app does not edit `99_Scripts`. Library CSVs change only through the database layer (audit + export + backup in
  `98_Backup/<date>_app_db/`); no editing screen yet.

## Data written by the app
`data/atc.db`, `data/app_runs.csv`, `data/demand_inbox/`, `data/tracker_inbox/`, `data/sims/`, `data/day_exports/`,
`data/server.log`, `data/excel_pids.txt` (the Excel processes the engine started: id + start time + the engine process;
office.reap ends only those a killed build left, at app start and before each build, Windows only).

## Server for Production Control (03-12, D090)
- HTTP/1.1 keep-alive: every reply has a Content-Length, every request body is read first, idle connections close after 60 s.
- `GET /api/busy` -> `{run, sim, compare, redraw, day_sheet, busy}`: the stop / update scripts end the app only when `busy` is false.
- Inside the PC frame every route change posts `{type: "planning:location", href}` to the parent (its own origin only).
