# Apps Script of the "planning" Google Sheet (snapshot)

Copy of the sheet's bound Apps Script project, kept in git so the engine is not only on the project-files mount.
Working copy: `/mnt/project-files/sheets/production-tracking/apps-script/` (pushed to the sheet with `gscript.py`).
This folder is a snapshot: refresh it when the engine changes (`Engine.gs` `VER` says which rules it holds).

- `Engine.gs`: every calculation, one pure function `ENG.computeAll(inp)`; no SpreadsheetApp calls. Ported to the app (Production-Control `lib/tracking/`).
- `Code.gs`: reads the input tabs (`readInputs_`), writes plan cells and views.
- `Report.gs`, `Excel.gs`, `Looker.gs`: report views, the Excel file, the Looker Studio tabs.

Snapshot: Engine VER 2026-12-09 B16 (D205).
