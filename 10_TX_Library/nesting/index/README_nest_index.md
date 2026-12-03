# TX nest index (D056)

Permanent index of the operators' Bodor laser nests (CypNest `.nsds` projects and `.nrp` results) from `E:\Nesting\Tx`.
It is the base for progress tracking from operator nests (thread "Track plan progress from operator nests").

## Run
```
python3 99_Scripts/tx/nest_index/nest_index.py <copy of E:\Nesting\Tx> 10_TX_Library/nesting/index [scan date]
```
- Re-runnable. Each file is parsed once (raw cache keyed by md5). New files are added, files already indexed are kept
  even when they are not in the scanned folder (`present_in_last_scan = No`).
- Matching to BOM parts is re-run on every run against the current `tx_cut_parts.csv`, so library changes reach old nests too.
- Same inputs = same tables (tested: second run gives byte-identical tables).

## Tables (CSV, app-ready)
| file | key | one row per |
|---|---|---|
| `tx_nest_files.csv` | `path` (+ `nest_file_id` = F + md5[:10]) | file seen on E: (duplicates point to the first copy in `dup_of`) |
| `tx_nests.csv` | `nest_id` = `nest_file_id` + `-R<result>` | nest program (one Nest Result of one file) |
| `tx_nest_parts.csv` | `nest_id` + `line` | nest part line of a program, with pieces per sheet and the matched BOM part |
| `tx_nest_part_alias.csv` | `models` + `nest_part_name` | manual fix: nest part name -> library `part_id` (wins over auto match) |
| `raw/tx_nest_raw_parts.csv`, `raw/tx_nest_raw_layouts.csv` | `md5` | parsed content of each unique file (cache) |
| `ref/part_master_tx_cut_parts.csv` | | Part Master snapshot used for older models that are not in the library |

Key columns of `tx_nests.csv`: plan_month, order_folder, models, order_units, machine (Bodor laser), material (as typed), material_std (MS -> MS HR, S.S -> SS), thk_mm,
sheet_L_mm, sheet_W_mm, sheets, util_pct, nest_date + date_source, traceable (Yes = layout known, Estimated = nrp with one result,
No = nrp with several results and no project), lines_on_library, lines_unmatched.

Key columns of `tx_nest_parts.csv`: nest_part_name, w_mm, h_mm, pcs_per_sheet, part_id (library) or part_master_key (older model),
match_status (1 Library BOM part, 2 Part Master, 3 size match / name unclear, 4 not matched), match_confidence, match_source (auto / alias).

## Rules
- Machine = Bodor laser for every CypNest file in E:\Nesting\Tx (High).
- Date: `.nrp` CreateTime (High); `.nsds` last save inside the file (Medium).
- Units of the order come from the order folder name (`... - 46U`); blank when the folder has none.
- Same file in two folders (same md5) = one nest; the copy seen first is the main one.
- A file changed in place keeps its old version as history (`path @md5`), the new version is indexed as a new nest.
