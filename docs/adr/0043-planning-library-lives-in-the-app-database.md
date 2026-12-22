# The planning library lives in the app's database; Plant setup is the one machine source

Beda 12-12 (thread "Remove leftover tabs and dead pages", relayed from his chat; cards "شاشة في التطبيق", "ماشي ابعتها"): the planner's library is a set of CSV files kept in sync with the planner's own SQLite (`core/db.py`: CSV ⇄ database sync, conflicts, a Database screen). He wants it as real tables in the app's PostgreSQL, edited in the app, with one source for every machine figure.

## Decision

1. **Six tables move into the app's database**, with keys, relations and checks. Every row is checked on the way in, and the CSV and database row counts are compared at import.

   | Planner file | App | Key |
   |---|---|---|
   | `10_TX_Library/tx_models.csv` | `LibModel` | `modelId` |
   | `10_TX_Library/tx_cut_parts.csv` | `LibCutPart` (→ `LibModel`) | `partId` |
   | `10_TX_Library/tx_gaps.csv` | `LibGap` (→ `LibModel`) | id |
   | `02_Machines/sheet_cut_times.csv` | `LibSheetCutTime` (dropped #774: ADR 0057 times the lasers) | `thkMm` |
   | `02_Machines/fin_capacity.csv` | `LibFinRate` | `bandId` (kVA band) |
   | `02_Machines/machines.csv` | **merged into `Machine` (Plant setup)** by `planCode` | — |

   The six are seeded from the CSVs in git by a migration. An import test proves that the rows written back out are identical, cell for cell, to the CSV they came from.
2. **Plant setup is the one source of machines and their hours** (ADR 0033 already makes it the source of the planner's active machines). `machines.csv`'s capacity columns become `Machine` fields: the rate (`rateValue`, `rateUnit`, e.g. the Hegstar's frame sets a day), and its source and confidence. Hours a day are Plant setup's own: units × shifts × (shift + overtime) × availability. The planner's capacity (`core/capacity.py`) and the Capacity tab both read them. The fin rates by kVA and the sheet cut minutes by thickness are read by both from `LibFinRate` and `LibSheetCutTime`. **Every capacity figure that moves because the two sources disagreed is listed to Beda before the deploy.**
3. **The planner reads the library from the app.** `GET /api/planning/library` (planner key, ADR 0034 addendum) answers the six tables in the files' own layout. Before every build, what-if, capacity read and nesting, the planner writes them as its library CSVs (a cache under its library root), so the engine's pandas code is untouched. If the app cannot be reached, the last cache is used and the screen says so. It never falls back silently to the git copy.
4. **Edited in the app, on Admin → Planning library.** Anyone who sees Planning reads it. Only an admin edits (key `planLibrary.edit`, admin-only in the access matrix). Every edit is checked (types, ranges, a part's model must exist), reviewed, then confirmed, and recorded in Change history (who, when, old → new) through the audit triggers. **Parts maps move there**, beside Cut parts, with the same rights as today (`partsMap.edit`) and the same review and history (#386, #391). Shortcuts open a BoM's map from the Plan Tracker BoM row, the MO Parts window and the "no parts map" note.
5. **Removed from the planner:** the Library and Database screens, the SQLite library tables with their CSV sync and conflict handling (`app_runs` stays), and the eight tables nothing reads: assemblies, ERP materials, shared designs, fin coils, products, assembly codes, data sources log and sheets per unit. They are removed after a row count and a backup; their CSVs stay in git history. `build_xlsx3.INPUTS` stops listing the sheet standards file. A plan's input hash changes once, so plans built before this read as built on older inputs.

## Acceptance

- CSV → database → CSV gives back each file as it is (an automated test).
- An existing plan (W49 04-12, the server's only nested plan) is built again on the cache and compared with the original: rows, nests, DXF files, the release check and capacity must be identical. Any difference blocks the merge.
- Transformers only. LV and MB have no cutting library (ADR 0026: nothing it applies to). Plant setup's machines serve all three lines, as today.

## Considered options

- **Keep the CSVs and the planner's SQLite, and edit them in a planner screen.** Rejected: two databases, a sync with conflicts, and an edit outside the app's rights and Change history.
- **The planner reads Postgres directly.** Rejected: a second writer and reader of the app's schema. The planner already reads the app over HTTP with its key (`main_app.py`).
- **Make the engine read JSON from the app instead of CSVs.** Rejected for now: dozens of pandas readers (`build_xlsx3`, `release_check2`, `parts.py`, `scheduler`) would change, and identical results could not be proven as simply.

## Consequences

- One machine list, one set of hours: a shift change on Plant setup moves the planner's capacity and the Capacity tab together.
- The library is in the database backup (`/app/uploads` and Postgres, #212) and no longer only in git.
- Library edits made after the deploy are not in git. The CSVs in `planner/` stop being the source, and a guard keeps them from being read as one.

## Step 5 (12-12, #418)
The planner's `main_app.machines()` takes `hoursPerDay` (`machineHoursPerDay`: units × shifts × (shift + overtime) × availability, 0 when stopped) and the rate from `GET /api/planning/machines`; `machines.csv` fills only what is not sent. The Capacity tab's steps on the fin machine (plan code `FIN`) given as a rate a day are costed at `LibFinRate` of the order's kVA (`withFinRate`, `lib/domain/capacity.ts`). Figures that moved, listed to Beda before any deploy: fin rate for 301-499 kVA 30 → 37, for 501-999 kVA 25 → 30 (the Capacity tab's kVA bands 100/200/300 → 37, 500 → 30, 1000+ → 25 costed a kVA between two bands at the band above it; the library's bands are 0-499, 500-999, 1000+). Hours a day and the Hegstar / GR rates were already equal. A machine's rate is changed on Plant setup (the machine's window). Left: the Capacity tab's own fin kVA-band steps stay in its setup (ignored on the fin machine, said there); folding them into `LibFinRate` is a later clean-up.
