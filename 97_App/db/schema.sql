-- schema.sql: the CURRENT full schema = every migration in db/migrations applied in order (reference copy).
-- The app builds the database from the migrations, not from this file. When you add a migration, update this
-- file too: tests/test_db.py checks that both give the same schema.

-- Library tables: one per CSV (core/library.py TABLES + 97_App/data/app_runs.csv). Columns = the CSV's
-- columns in the same order, all TEXT exactly as in the file (round trip is byte for byte), plus:
--   _ord  row position in the file (export order)
--   _fmt  NULL, or JSON {"q": "0101..", "eol": "\r\n"} for a row quoted / ended unlike the file's style
-- The file style (BOM, line ending, quoting, last newline) is kept in csv_sync.format_json.

-- ---------------- meta ----------------
CREATE TABLE IF NOT EXISTS schema_migrations (
    version    INTEGER PRIMARY KEY,
    name       TEXT NOT NULL,
    sha256     TEXT NOT NULL,
    applied_at TEXT NOT NULL            -- UTC ISO
);

-- Registry: which SQL table holds which CSV, and its key.
CREATE TABLE lib_tables (
    table_id   TEXT PRIMARY KEY,        -- id used by the app (library.TABLES id)
    sql_table  TEXT NOT NULL UNIQUE,
    csv_path   TEXT NOT NULL,           -- relative to the library root, '/' separators
    key_cols   TEXT NOT NULL,           -- JSON list of key columns
    key_unique INTEGER NOT NULL,        -- 1 = key is the PRIMARY KEY; 0 = not unique in the data (rowid + index)
    kind       TEXT NOT NULL CHECK (kind IN ('library', 'app'))
);

-- Every row change, from the app or from a CSV import.
CREATE TABLE audit_log (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    ts          TEXT NOT NULL,          -- UTC ISO, e.g. 2026-12-02T14:30:00Z
    actor       TEXT NOT NULL,
    table_name  TEXT NOT NULL,          -- lib_tables.table_id
    row_key     TEXT NOT NULL,          -- key values joined by '|' (+ '#n' occurrence when the key is not unique)
    op          TEXT NOT NULL CHECK (op IN ('insert', 'update', 'delete')),
    before_json TEXT,
    after_json  TEXT,
    source      TEXT NOT NULL CHECK (source IN ('app', 'csv-import', 'migration')),
    note        TEXT NOT NULL DEFAULT ''
);
CREATE INDEX ix_audit_table ON audit_log(table_name, id);

-- Sync state per CSV. audit_mark = last audit_log.id of the table that the CSV already contains.
CREATE TABLE csv_sync (
    table_name     TEXT PRIMARY KEY,    -- lib_tables.table_id
    csv_path       TEXT NOT NULL,
    sha256         TEXT,                -- of the CSV bytes at the last import / export
    rows           INTEGER,
    last_import_ts TEXT,
    last_export_ts TEXT,
    audit_mark     INTEGER NOT NULL DEFAULT 0,
    format_json    TEXT                 -- {"bom", "eol", "final_newline", "quoting", "header_fmt"}
);

-- 0005: the CSV contents a database edit replaced (a CSV that goes back to one of them is older, not a pull to take in)
CREATE TABLE csv_superseded (
    table_name TEXT NOT NULL,       -- lib_tables.table_id
    sha256     TEXT NOT NULL,       -- of the CSV bytes with LF line endings
    ts         TEXT NOT NULL,       -- UTC ISO time the database export replaced it
    PRIMARY KEY (table_name, sha256)
);

-- Demand files received by the app (97_App/data/demand_inbox).
CREATE TABLE demand_files (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    stored_path   TEXT NOT NULL UNIQUE, -- relative to 97_App/data, '/' separators
    original_name TEXT NOT NULL,
    uploaded_at   TEXT NOT NULL,        -- ISO
    sha256        TEXT NOT NULL
);
CREATE INDEX ix_demand_sha ON demand_files(sha256);

-- ---------------- library tables (headers of the real CSVs on 2026-12-02) ----------------
-- 10_TX_Library/tx_models.csv
CREATE TABLE lib_models (
    "model_id" TEXT NOT NULL DEFAULT '',
    "kva" TEXT NOT NULL DEFAULT '',
    "dec_2026_qty" TEXT NOT NULL DEFAULT '',
    "in_w48" TEXT NOT NULL DEFAULT '',
    "assemblies" TEXT NOT NULL DEFAULT '',
    "bodor_sheets_per_unit_eq" TEXT NOT NULL DEFAULT '',
    "1mm" TEXT NOT NULL DEFAULT '',
    "1.5mm" TEXT NOT NULL DEFAULT '',
    "2mm" TEXT NOT NULL DEFAULT '',
    "3mm" TEXT NOT NULL DEFAULT '',
    "4mm" TEXT NOT NULL DEFAULT '',
    "5mm" TEXT NOT NULL DEFAULT '',
    "6mm" TEXT NOT NULL DEFAULT '',
    "8mm" TEXT NOT NULL DEFAULT '',
    "10mm" TEXT NOT NULL DEFAULT '',
    "16mm" TEXT NOT NULL DEFAULT '',
    "20mm" TEXT NOT NULL DEFAULT '',
    "bodor_part_lines" TEXT NOT NULL DEFAULT '',
    "profile_part_lines" TEXT NOT NULL DEFAULT '',
    "has_fins" TEXT NOT NULL DEFAULT '',
    "status" TEXT NOT NULL DEFAULT '',
    "gap_count" TEXT NOT NULL DEFAULT '',
    "family" TEXT NOT NULL DEFAULT '',
    "rev" TEXT NOT NULL DEFAULT '',
    _ord INTEGER NOT NULL,   -- row position in the CSV file
    _fmt TEXT,               -- NULL, or JSON {q, eol} when the row is quoted / ended unlike the file
    PRIMARY KEY ("model_id")
);
CREATE UNIQUE INDEX ux_lib_models_ord ON lib_models(_ord);

-- 10_TX_Library/tx_cut_parts.csv
CREATE TABLE lib_parts (
    "part_id" TEXT NOT NULL DEFAULT '',
    "model_id" TEXT NOT NULL DEFAULT '',
    "plan_group" TEXT NOT NULL DEFAULT '',
    "design_code" TEXT NOT NULL DEFAULT '',
    "assembly" TEXT NOT NULL DEFAULT '',
    "part_name" TEXT NOT NULL DEFAULT '',
    "size_text" TEXT NOT NULL DEFAULT '',
    "thk_mm" TEXT NOT NULL DEFAULT '',
    "L_mm" TEXT NOT NULL DEFAULT '',
    "W_mm" TEXT NOT NULL DEFAULT '',
    "area_mm2" TEXT NOT NULL DEFAULT '',
    "material" TEXT NOT NULL DEFAULT '',
    "qty_per_assy" TEXT NOT NULL DEFAULT '',
    "qty_per_unit" TEXT NOT NULL DEFAULT '',
    "kind" TEXT NOT NULL DEFAULT '',
    "machine" TEXT NOT NULL DEFAULT '',
    "in_cut_set" TEXT NOT NULL DEFAULT '',
    "source" TEXT NOT NULL DEFAULT '',
    "drawing" TEXT NOT NULL DEFAULT '',
    "confidence" TEXT NOT NULL DEFAULT '',
    _ord INTEGER NOT NULL,   -- row position in the CSV file
    _fmt TEXT,               -- NULL, or JSON {q, eol} when the row is quoted / ended unlike the file
    PRIMARY KEY ("part_id")
);
CREATE UNIQUE INDEX ux_lib_parts_ord ON lib_parts(_ord);

-- 10_TX_Library/tx_assemblies.csv  (key model_id + erp_fb_code is NOT unique: rowid + non-unique index)
CREATE TABLE lib_assemblies (
    "model_id" TEXT NOT NULL DEFAULT '',
    "erp_fb_code" TEXT NOT NULL DEFAULT '',
    "design_code" TEXT NOT NULL DEFAULT '',
    "assy_code" TEXT NOT NULL DEFAULT '',
    "assembly" TEXT NOT NULL DEFAULT '',
    "set_group" TEXT NOT NULL DEFAULT '',
    "plan_group" TEXT NOT NULL DEFAULT '',
    "qty_per_unit" TEXT NOT NULL DEFAULT '',
    "erp_desc" TEXT NOT NULL DEFAULT '',
    _ord INTEGER NOT NULL,   -- row position in the CSV file
    _fmt TEXT               -- NULL, or JSON {q, eol} when the row is quoted / ended unlike the file
);
CREATE UNIQUE INDEX ux_lib_assemblies_ord ON lib_assemblies(_ord);
CREATE INDEX ix_lib_assemblies_key ON lib_assemblies("model_id", "erp_fb_code");

-- 10_TX_Library/tx_sheet_standards.csv
CREATE TABLE lib_sheets (
    "std_id" TEXT NOT NULL DEFAULT '',
    "model_id" TEXT NOT NULL DEFAULT '',
    "plan_group" TEXT NOT NULL DEFAULT '',
    "material" TEXT NOT NULL DEFAULT '',
    "thk_mm" TEXT NOT NULL DEFAULT '',
    "sheet_size" TEXT NOT NULL DEFAULT '',
    "sheets_per_unit" TEXT NOT NULL DEFAULT '',
    "sheets_per_unit_eq_1220x2440" TEXT NOT NULL DEFAULT '',
    "source" TEXT NOT NULL DEFAULT '',
    "valid_from" TEXT NOT NULL DEFAULT '',
    "actual_factor" TEXT NOT NULL DEFAULT '',
    _ord INTEGER NOT NULL,   -- row position in the CSV file
    _fmt TEXT,               -- NULL, or JSON {q, eol} when the row is quoted / ended unlike the file
    PRIMARY KEY ("std_id")
);
CREATE UNIQUE INDEX ux_lib_sheets_ord ON lib_sheets(_ord);

-- 10_TX_Library/tx_materials_erp.csv  (key model_id + erp_fb_code + material_code is NOT unique: rowid + non-unique index)
CREATE TABLE lib_materials (
    "model_id" TEXT NOT NULL DEFAULT '',
    "erp_fb_code" TEXT NOT NULL DEFAULT '',
    "assy_code" TEXT NOT NULL DEFAULT '',
    "material_code" TEXT NOT NULL DEFAULT '',
    "material_desc" TEXT NOT NULL DEFAULT '',
    "kind" TEXT NOT NULL DEFAULT '',
    "thk_mm" TEXT NOT NULL DEFAULT '',
    "sheet_size" TEXT NOT NULL DEFAULT '',
    "qty_per_assy" TEXT NOT NULL DEFAULT '',
    "uom" TEXT NOT NULL DEFAULT '',
    "qty_per_unit" TEXT NOT NULL DEFAULT '',
    "std_sheet_eq" TEXT NOT NULL DEFAULT '',
    "machine" TEXT NOT NULL DEFAULT '',
    _ord INTEGER NOT NULL,   -- row position in the CSV file
    _fmt TEXT               -- NULL, or JSON {q, eol} when the row is quoted / ended unlike the file
);
CREATE UNIQUE INDEX ux_lib_materials_ord ON lib_materials(_ord);
CREATE INDEX ix_lib_materials_key ON lib_materials("model_id", "erp_fb_code", "material_code");

-- 10_TX_Library/tx_shared_components.csv
CREATE TABLE lib_shared (
    "design_code" TEXT NOT NULL DEFAULT '',
    "assembly" TEXT NOT NULL DEFAULT '',
    "type" TEXT NOT NULL DEFAULT '',
    "used_by_count" TEXT NOT NULL DEFAULT '',
    "models" TEXT NOT NULL DEFAULT '',
    "dec_units" TEXT NOT NULL DEFAULT '',
    "part_list_status" TEXT NOT NULL DEFAULT '',
    "erp_sheets_per_unit" TEXT NOT NULL DEFAULT '',
    _ord INTEGER NOT NULL,   -- row position in the CSV file
    _fmt TEXT,               -- NULL, or JSON {q, eol} when the row is quoted / ended unlike the file
    PRIMARY KEY ("design_code")
);
CREATE UNIQUE INDEX ux_lib_shared_ord ON lib_shared(_ord);

-- 10_TX_Library/tx_fin_coils.csv
CREATE TABLE lib_fin_coils (
    "model_id" TEXT NOT NULL DEFAULT '',
    "kva" TEXT NOT NULL DEFAULT '',
    "fin_capacity_band" TEXT NOT NULL DEFAULT '',
    "fin_units_per_day" TEXT NOT NULL DEFAULT '',
    "coil_thk_mm" TEXT NOT NULL DEFAULT '',
    "coil_width_mm" TEXT NOT NULL DEFAULT '',
    "drawing_fin_length_mm" TEXT NOT NULL DEFAULT '',
    "width_check" TEXT NOT NULL DEFAULT '',
    "capacity_source" TEXT NOT NULL DEFAULT '',
    "confidence" TEXT NOT NULL DEFAULT '',
    _ord INTEGER NOT NULL,   -- row position in the CSV file
    _fmt TEXT,               -- NULL, or JSON {q, eol} when the row is quoted / ended unlike the file
    PRIMARY KEY ("model_id")
);
CREATE UNIQUE INDEX ux_lib_fin_coils_ord ON lib_fin_coils(_ord);

-- 10_TX_Library/tx_gaps.csv  (key BOM (model) + fb is NOT unique: rowid + non-unique index)
CREATE TABLE lib_gaps (
    "BOM (model)" TEXT NOT NULL DEFAULT '',
    "fb" TEXT NOT NULL DEFAULT '',
    "assembly" TEXT NOT NULL DEFAULT '',
    "issue" TEXT NOT NULL DEFAULT '',
    "need" TEXT NOT NULL DEFAULT '',
    "sheets_in_ERP" TEXT NOT NULL DEFAULT '',
    _ord INTEGER NOT NULL,   -- row position in the CSV file
    _fmt TEXT               -- NULL, or JSON {q, eol} when the row is quoted / ended unlike the file
);
CREATE UNIQUE INDEX ux_lib_gaps_ord ON lib_gaps(_ord);
CREATE INDEX ix_lib_gaps_key ON lib_gaps("BOM (model)", "fb");

-- 02_Machines/machines.csv
CREATE TABLE lib_machines (
    "machine_id" TEXT NOT NULL DEFAULT '',
    "machine_name" TEXT NOT NULL DEFAULT '',
    "section" TEXT NOT NULL DEFAULT '',
    "type" TEXT NOT NULL DEFAULT '',
    "primary_products" TEXT NOT NULL DEFAULT '',
    "secondary_products" TEXT NOT NULL DEFAULT '',
    "thickness_range_mm" TEXT NOT NULL DEFAULT '',
    "hours_per_day" TEXT NOT NULL DEFAULT '',
    "shifts" TEXT NOT NULL DEFAULT '',
    "rate_value" TEXT NOT NULL DEFAULT '',
    "rate_unit" TEXT NOT NULL DEFAULT '',
    "rate_source" TEXT NOT NULL DEFAULT '',
    "confidence" TEXT NOT NULL DEFAULT '',
    "notes" TEXT NOT NULL DEFAULT '',
    _ord INTEGER NOT NULL,   -- row position in the CSV file
    _fmt TEXT,               -- NULL, or JSON {q, eol} when the row is quoted / ended unlike the file
    PRIMARY KEY ("machine_id")
);
CREATE UNIQUE INDEX ux_lib_machines_ord ON lib_machines(_ord);

-- 02_Machines/sheet_cut_times.csv
CREATE TABLE lib_cut_times (
    "thk_mm" TEXT NOT NULL DEFAULT '',
    "cut_speed_m_min" TEXT NOT NULL DEFAULT '',
    "pierce_s" TEXT NOT NULL DEFAULT '',
    "min_per_sheet_1220x2440" TEXT NOT NULL DEFAULT '',
    "source" TEXT NOT NULL DEFAULT '',
    "confidence" TEXT NOT NULL DEFAULT '',
    _ord INTEGER NOT NULL,   -- row position in the CSV file
    _fmt TEXT,               -- NULL, or JSON {q, eol} when the row is quoted / ended unlike the file
    PRIMARY KEY ("thk_mm")
);
CREATE UNIQUE INDEX ux_lib_cut_times_ord ON lib_cut_times(_ord);

-- 02_Machines/fin_capacity.csv
CREATE TABLE lib_fin_capacity (
    "band_id" TEXT NOT NULL DEFAULT '',
    "kva_min" TEXT NOT NULL DEFAULT '',
    "kva_max_excl" TEXT NOT NULL DEFAULT '',
    "units_per_day" TEXT NOT NULL DEFAULT '',
    "unit" TEXT NOT NULL DEFAULT '',
    "source" TEXT NOT NULL DEFAULT '',
    "confidence" TEXT NOT NULL DEFAULT '',
    "notes" TEXT NOT NULL DEFAULT '',
    _ord INTEGER NOT NULL,   -- row position in the CSV file
    _fmt TEXT,               -- NULL, or JSON {q, eol} when the row is quoted / ended unlike the file
    PRIMARY KEY ("band_id")
);
CREATE UNIQUE INDEX ux_lib_fin_capacity_ord ON lib_fin_capacity(_ord);

-- 03_Products/products.csv
CREATE TABLE lib_products (
    "product_id" TEXT NOT NULL DEFAULT '',
    "product_name" TEXT NOT NULL DEFAULT '',
    "status" TEXT NOT NULL DEFAULT '',
    "cutting_route" TEXT NOT NULL DEFAULT '',
    "planning_unit" TEXT NOT NULL DEFAULT '',
    "notes" TEXT NOT NULL DEFAULT '',
    _ord INTEGER NOT NULL,   -- row position in the CSV file
    _fmt TEXT,               -- NULL, or JSON {q, eol} when the row is quoted / ended unlike the file
    PRIMARY KEY ("product_id")
);
CREATE UNIQUE INDEX ux_lib_products_ord ON lib_products(_ord);

-- 04_Codes/tx_assembly_codes.csv
CREATE TABLE lib_assy_codes (
    "assy_code" TEXT NOT NULL DEFAULT '',
    "abbr" TEXT NOT NULL DEFAULT '',
    "assembly" TEXT NOT NULL DEFAULT '',
    "plan_group" TEXT NOT NULL DEFAULT '',
    "in_complete_set" TEXT NOT NULL DEFAULT '',
    "cut_machine" TEXT NOT NULL DEFAULT '',
    "notes" TEXT NOT NULL DEFAULT '',
    _ord INTEGER NOT NULL,   -- row position in the CSV file
    _fmt TEXT,               -- NULL, or JSON {q, eol} when the row is quoted / ended unlike the file
    PRIMARY KEY ("assy_code")
);
CREATE UNIQUE INDEX ux_lib_assy_codes_ord ON lib_assy_codes(_ord);

-- 01_Decisions_Log.csv
CREATE TABLE lib_decisions (
    "decision_id" TEXT NOT NULL DEFAULT '',
    "date" TEXT NOT NULL DEFAULT '',
    "area" TEXT NOT NULL DEFAULT '',
    "decision" TEXT NOT NULL DEFAULT '',
    "decided_by" TEXT NOT NULL DEFAULT '',
    "status" TEXT NOT NULL DEFAULT '',
    _ord INTEGER NOT NULL,   -- row position in the CSV file
    _fmt TEXT,               -- NULL, or JSON {q, eol} when the row is quoted / ended unlike the file
    PRIMARY KEY ("decision_id")
);
CREATE UNIQUE INDEX ux_lib_decisions_ord ON lib_decisions(_ord);

-- 80_Data_Log/data_sources_log.csv
CREATE TABLE lib_sources (
    "source_id" TEXT NOT NULL DEFAULT '',
    "date_received" TEXT NOT NULL DEFAULT '',
    "source" TEXT NOT NULL DEFAULT '',
    "type" TEXT NOT NULL DEFAULT '',
    "used_for" TEXT NOT NULL DEFAULT '',
    _ord INTEGER NOT NULL,   -- row position in the CSV file
    _fmt TEXT,               -- NULL, or JSON {q, eol} when the row is quoted / ended unlike the file
    PRIMARY KEY ("source_id")
);
CREATE UNIQUE INDEX ux_lib_sources_ord ON lib_sources(_ord);

-- 97_App/data/app_runs.csv
CREATE TABLE app_runs (
    "run_id" TEXT NOT NULL DEFAULT '',
    "created_at" TEXT NOT NULL DEFAULT '',
    "demand_file" TEXT NOT NULL DEFAULT '',
    "mode" TEXT NOT NULL DEFAULT '',
    "per_day" TEXT NOT NULL DEFAULT '',
    "start_date" TEXT NOT NULL DEFAULT '',
    "priority_first" TEXT NOT NULL DEFAULT '',
    "nesting" TEXT NOT NULL DEFAULT '',
    "folder" TEXT NOT NULL DEFAULT '',
    "status" TEXT NOT NULL DEFAULT '',
    "exit_code" TEXT NOT NULL DEFAULT '',
    "seconds" TEXT NOT NULL DEFAULT '',
    "excel" TEXT NOT NULL DEFAULT '',
    "release" TEXT NOT NULL DEFAULT '',
    _ord INTEGER NOT NULL,   -- row position in the CSV file
    _fmt TEXT,               -- NULL, or JSON {q, eol} when the row is quoted / ended unlike the file
    "error" TEXT NOT NULL DEFAULT '',   -- 0004: the end of the log of a failed build (runner RUN_COLS)
    PRIMARY KEY ("run_id")
);
CREATE UNIQUE INDEX ux_app_runs_ord ON app_runs(_ord);

INSERT INTO lib_tables (table_id, sql_table, csv_path, key_cols, key_unique, kind) VALUES
    ('models', 'lib_models', '10_TX_Library/tx_models.csv', '["model_id"]', 1, 'library'),
    ('parts', 'lib_parts', '10_TX_Library/tx_cut_parts.csv', '["part_id"]', 1, 'library'),
    ('assemblies', 'lib_assemblies', '10_TX_Library/tx_assemblies.csv', '["model_id", "erp_fb_code"]', 0, 'library'),
    ('sheets', 'lib_sheets', '10_TX_Library/tx_sheet_standards.csv', '["std_id"]', 1, 'library'),
    ('materials', 'lib_materials', '10_TX_Library/tx_materials_erp.csv', '["model_id", "erp_fb_code", "material_code"]', 0, 'library'),
    ('shared', 'lib_shared', '10_TX_Library/tx_shared_components.csv', '["design_code"]', 1, 'library'),
    ('fin_coils', 'lib_fin_coils', '10_TX_Library/tx_fin_coils.csv', '["model_id"]', 1, 'library'),
    ('gaps', 'lib_gaps', '10_TX_Library/tx_gaps.csv', '["BOM (model)", "fb"]', 0, 'library'),
    ('machines', 'lib_machines', '02_Machines/machines.csv', '["machine_id"]', 1, 'library'),
    ('cut_times', 'lib_cut_times', '02_Machines/sheet_cut_times.csv', '["thk_mm"]', 1, 'library'),
    ('fin_capacity', 'lib_fin_capacity', '02_Machines/fin_capacity.csv', '["band_id"]', 1, 'library'),
    ('products', 'lib_products', '03_Products/products.csv', '["product_id"]', 1, 'library'),
    ('assy_codes', 'lib_assy_codes', '04_Codes/tx_assembly_codes.csv', '["assy_code"]', 1, 'library'),
    ('decisions', 'lib_decisions', '01_Decisions_Log.csv', '["decision_id"]', 1, 'library'),
    ('sources', 'lib_sources', '80_Data_Log/data_sources_log.csv', '["source_id"]', 1, 'library'),
    ('app_runs', 'app_runs', '97_App/data/app_runs.csv', '["run_id"]', 1, 'app');

CREATE TABLE open_demand (
    plan_id         TEXT NOT NULL,                  -- the plan that planned these units (run id / plan folder)
    model           TEXT NOT NULL,
    so              TEXT NOT NULL DEFAULT '',
    mo              TEXT NOT NULL DEFAULT '',
    assy            TEXT NOT NULL CHECK (assy IN ('CF', 'TC', 'TN', 'CB')),
    planned_units   INTEGER NOT NULL CHECK (planned_units >= 0),
    cut_units       INTEGER NOT NULL DEFAULT 0 CHECK (cut_units >= 0),
    open_units      INTEGER NOT NULL CHECK (open_units >= 0),
    due             TEXT,                           -- ISO date (cut due = oven day - lead)
    source_plan     TEXT,                           -- the demand file / week sheet the units came from
    status          TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'carried', 'closed')),
    carried_to_plan TEXT,                           -- the later plan that took the open units as backlog
    cut_source      TEXT NOT NULL DEFAULT 'assumed' CHECK (cut_source IN ('actual', 'assumed', 'workbook')),
    cut_confidence  TEXT NOT NULL DEFAULT 'Medium' CHECK (cut_confidence IN ('High', 'Medium')),
    updated_at      TEXT NOT NULL,                  -- UTC ISO
    note            TEXT,
    actual_at       TEXT,                           -- 0003: UTC ISO time the actual cuts were entered (NULL = not yet)
    PRIMARY KEY (plan_id, model, so, mo, assy)
);
CREATE INDEX ix_open_demand_status_due ON open_demand(status, due);

-- Parts cut ahead for units that are still open (so the next plan does not cut them again).
CREATE TABLE open_demand_pieces (
    plan_id         TEXT NOT NULL,
    model           TEXT NOT NULL,
    so              TEXT NOT NULL DEFAULT '',
    mo              TEXT NOT NULL DEFAULT '',
    assy            TEXT NOT NULL,
    part_id         TEXT NOT NULL,
    qty_needed      INTEGER NOT NULL CHECK (qty_needed >= 0),
    qty_cut_ahead   INTEGER NOT NULL DEFAULT 0 CHECK (qty_cut_ahead >= 0),
    cut_day         TEXT,                           -- ISO date, NULL = not cut yet
    source          TEXT NOT NULL,                  -- where qty_cut_ahead comes from (plan, tracker, actual)
    PRIMARY KEY (plan_id, model, so, mo, assy, part_id),
    FOREIGN KEY (plan_id, model, so, mo, assy) REFERENCES open_demand (plan_id, model, so, mo, assy) ON DELETE CASCADE
);
