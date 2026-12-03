# ATC Planner (TX steel cutting planning)

A local web app that builds the weekly cutting plan for the transformer (TX) steel fabrication from the library
and the rules. It runs on one Windows PC; nothing is sent anywhere.

## Needs

- Windows 10/11 with Microsoft Excel (used to recalculate and print the plan Excel; LibreOffice also works).
- Python 3.13 (python.org).

## Install (once)

1. Copy this folder anywhere, for example `D:\ATC_Planner`.
2. Double-click `Setup.bat`. It makes `.venv` here and installs the packages from `requirements.txt`.

## Run

Double-click `Start_App.bat`. The app opens in the browser at http://127.0.0.1:8765 . Keep the black window open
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
