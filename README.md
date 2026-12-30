# ATC Planner (TX steel cutting planning)

The web app that builds the weekly cutting plan for the transformer (TX) steel fabrication from the library and
the rules. It is an application of its own (ADR 0110): it runs on the server only, at its own address behind the
login proxy, with its own data, and shares nothing with Production-Control at run time.

The code moved to the `planner/` folder of Production-Control on 09-12 and came back here on 22-12 (D222). Since
24-12 the server's image (`atc-planner`) is built and released from here (`docs/deploy.md`). The database
`97_App/data/atc.db`, the plans (`90_Plans`) and the backups (`98_Backup`)
live in the server's volumes and are never in git.

## Develop and test

Python 3.13: `python -m venv .venv`, `pip install -r requirements.txt pytest`, `python 97_App/tools/get_nestbolt.py` (the nesting
engine; without it the nests fall back to rectangles), then from `97_App`:
`python -m pytest tests`, `python -m pytest engine/plan_build/tests`, `python -m pytest engine/scheduler/tests`
and `python -m pytest engine/nestlab`
(all of them, as `.github/workflows/image.yml` does).

## Use

1. **New plan**: upload the weekly plan Excel and pick the week sheet. Press **Build** for the plan
   (scheduler only, a minute or more): 30 complete units of each assembly (CF, TC, TN, CB) per day, one week.
2. Open the plan and press **Generate nesting** for the real sheet nesting.
3. A plan with nesting and RELEASE OK can be **Accepted**: what it does not cut becomes backlog that the next plan
   schedules first.
4. **Delete** moves a plan or an uploaded file to `98_Backup` (never erased) and logs it.

## Folder

| path | what |
|---|---|
| `97_App/app.py`, `97_App/core` | the app server (Python standard library) |
| `97_App/engine` | the build engine: scheduler, plan build, nesting (`nestbolt` binary with its licence) |
| `97_App/web` | the screens (Next.js); `web/out` is the built site the server shows |
| `97_App/db`, `97_App/data/atc.db` | the database: the plans' backlog, actual cuts and the audit log |
| `10_TX_Library`, `02_Machines`, `80_Data_Log` (report gaps) | the library |
| `90_Plans` | plans built by the app (made on first build) |
| `98_Backup` | backups and deleted items (made when needed) |

Rebuild the screens after a change in `97_App/web`: `97_App/tools/build_web.cmd` (needs Node; `get_node.ps1`).

`.gitignore` keeps the factory data out of a repository: the database, uploads, plans and backups.
Settings: `97_App/config.json` (all paths relative to `97_App`).

## Server (Hostinger VPS, D083)

The same app runs on the server in one container (`Dockerfile`), at its own address behind the login proxy (Authelia, ADR 0110),
so it is never open to the internet without a login. With `PLANNING_SHARED_KEY` set it answers only calls that carry that key (audit H1,
`core/access_key.py`; `/api/ping` and `/api/busy` stay open for the start/stop scripts): a lock kept until Authelia in front of it is verified. Inside the container it listens on `0.0.0.0:8765` (`ATC_HOST`, `ATC_PORT`). The
screens are built for the prefix `/planning` (D084, `ATC_BASE_PATH` / `NEXT_PUBLIC_BASE_PATH`, default `/planning`).

- Volumes (survive a redeploy): `/app/97_App/data` (database, uploads, nest cache), `/app/90_Plans`, `/app/98_Backup`.
- First start on an empty data volume: `atc.db` is created from `deploy/seed_atc.db` (no plans or backlog; the library's old tables in it are left over, nothing reads them).
  To start from a PC's database instead, copy that `atc.db` into the data volume before the first start.
- LibreOffice (headless) recalculates the plan Excel; Nestbolt (Linux x64) is downloaded during the image build.
- Limit the container (for example 1.5 CPU, 4 GB) so a nesting run never slows Production-Control on the same server.

### No connection to Production-Control (ADR 0110)

The planner reads nothing from Production-Control and the app sends it nothing: its library, machines (`02_Machines/machines.csv`),
weekly plan (uploaded file) and actual cuts (typed on a plan's Actual cuts tab) are its own. The old connected mode
(`core/main_app.py`: library sync, Plant setup machines, the weekly plan, live actuals, Free nesting from orders and its
filler) was removed 16-12 (#1105).
