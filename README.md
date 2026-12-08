# ATC Planner (TX steel cutting planning)

A local web app that builds the weekly cutting plan for the transformer (TX) steel fabrication from the library
and the rules. It runs on your own computer (Mac or Windows); nothing is sent anywhere.

GitHub (`muhamedbeda10-sudo/planning-`, private) holds the CODE only and is its single source (D078): change it
there, then `git pull` on each computer. GitHub does not run the app. The database `97_App/data/atc.db`, plans
(`90_Plans`) and backups (`98_Backup`) stay on each computer and are never uploaded.

## Needs

- Windows 10/11 with Microsoft Excel (used to recalculate and print the plan Excel; LibreOffice also works).
- Python 3.13 (python.org).

## Install (once)

Mac (Apple silicon): install Python 3.13 (python.org) and LibreOffice (libreoffice.org), then in Terminal:

    git clone https://github.com/muhamedbeda10-sudo/planning-.git ~/Desktop/ATC_Planner
    cd ~/Desktop/ATC_Planner && ./Setup.command

Windows: `git clone https://github.com/muhamedbeda10-sudo/planning-.git D:\ATC_Planner`, then double-click
`Setup.bat`. Setup makes `.venv`, installs `requirements.txt` and downloads the Nestbolt nesting engine for the
machine. Copy `97_App/data/atc.db` from the working PC (it is not on GitHub).

Update later: `git pull` in the folder (run Setup again only if `requirements.txt` changed).

## Run

Mac: double-click `Start_App.command` (or `./Start_App.command`). Windows: double-click `Start_App.bat`. The screens are at
http://127.0.0.1:8765/planning/ (the root opens it; D084). The app opens in the browser at http://127.0.0.1:8765 . Keep the black window open
while you work. Starting it a second time just opens the browser again.

## Use

1. **New plan**: upload the weekly plan Excel and pick the week sheet. The plan is built by itself
   (scheduler only, under a minute): 30 complete units of each assembly (CF, TC, TN, CB) per day, one week.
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
| `97_App/db`, `97_App/data/atc.db` | the database (source of truth, audit log); the library CSVs are its exports |
| `10_TX_Library`, `01_Decisions_Log.csv`, `02_Machines`, `03_Products`, `04_Codes`, `80_Data_Log` | the library |
| `90_Plans` | plans built by the app (made on first build) |
| `98_Backup` | backups and deleted items (made when needed) |

Rebuild the screens after a change in `97_App/web`: `97_App/tools/build_web.cmd` (needs Node; `get_node.ps1`).

`.gitignore` keeps the factory data out of a repository: the database, uploads, plans and backups.
Settings: `97_App/config.json` (all paths relative to `97_App`).

## Server (Hostinger VPS, D083)

The same app runs on the server in one container (`Dockerfile`), behind the login proxy (Authelia), so it is never
open to the internet without a login. With `PLANNING_SHARED_KEY` set it answers only calls that carry that key (audit H1;
`/api/ping` and `/api/busy` stay open for the start/stop scripts): Production-Control's `/planning` route signs the person
in and adds the key, so the screens are reached only through it. Inside the container it listens on `0.0.0.0:8765` (`ATC_HOST`, `ATC_PORT`). It is published at
`atc.bedaaps.tech/planning` behind Production-Control's login: the proxy strips `/planning` (stripPrefix) and the
screens are built for that prefix (D084, `ATC_BASE_PATH` / `NEXT_PUBLIC_BASE_PATH`, default `/planning`).

- Volumes (survive a redeploy): `/app/97_App/data` (database, uploads, nest cache), `/app/90_Plans`, `/app/98_Backup`.
- First start on an empty data volume: `atc.db` is created from `deploy/seed_atc.db` (the library, no plans or backlog).
  To start from a PC's database instead, copy that `atc.db` into the data volume before the first start.
- LibreOffice (headless) recalculates the plan Excel; Nestbolt (Linux x64) is downloaded during the image build.
- Limit the container (for example 1.5 CPU, 4 GB) so a nesting run never slows Production-Control on the same server.

### Connection to Production-Control (D085-D088)

Set the same secret on both apps: `PLANNING_SHARED_KEY` (sent as `X-Planning-Key`), and on the planner `ATC_APP_URL`
(default `http://127.0.0.1:3000`; `ATC_PUBLIC_URL` = where a browser reaches it, when not the same address: a screen
opened on the planner's own port is sent there). Then Production-Control is the one source of:
- machines: `GET /api/planning/machines` (Plant setup; `planCode` = library `machine_id`; `machines.csv` keeps the capacity),
- the week's plan: `GET /api/planning/weekly-plan` (New plan → "Take the weekly plan from Production Control"),
- actual cuts (D191): the planner reads them live, `GET /api/planning/actuals?plan=<id>&plan=<id>` (one call: each
  accepted plan's complete units from its own machine records), at every build and when the New plan page or a plan's Actual cuts tab opens;
  nothing posts them and the Actual cuts screen is read-only. A build waits while Production Control does not answer
  or an accepted plan is not on its machines yet.
Without the key the planner works alone on its library files and uploads, as before.
