-- schema.sql: the CURRENT full schema = every migration in db/migrations applied in order (reference copy).
-- The app builds the database from the migrations, not from this file. When you add a migration, update this
-- file too: tests/test_db.py checks that both give the same schema.

-- The library's tables (lib_*), app_runs, demand_files, csv_sync and csv_superseded are left over from the time the database
-- held a copy of the library's CSV files (until D238): their rows stay, nothing reads or writes them.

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
    "status" TEXT NOT NULL DEFAULT '',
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
    "lines" TEXT NOT NULL DEFAULT '',               -- 0012 (ADR 0110): what a build took from Plant setup
    "active" TEXT NOT NULL DEFAULT '',
    "speed_pct" TEXT NOT NULL DEFAULT '',
    "handling_min_sheet" TEXT NOT NULL DEFAULT '',
    PRIMARY KEY ("machine_id")
);
CREATE UNIQUE INDEX ux_lib_machines_ord ON lib_machines(_ord);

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
    ('gaps', 'lib_gaps', '10_TX_Library/tx_gaps.csv', '["BOM (model)", "fb"]', 0, 'library'),
    ('machines', 'lib_machines', '02_Machines/machines.csv', '["machine_id"]', 1, 'library'),
    ('fin_capacity', 'lib_fin_capacity', '02_Machines/fin_capacity.csv', '["band_id"]', 1, 'library'),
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
    carried_units   INTEGER NOT NULL DEFAULT 0 CHECK (carried_units >= 0),  -- 0007: units later plans took while the row stays open (ADR 0031)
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

-- 0009 (ADR 0071): the pieces the cutting papers recorded for an order's item beyond its complete units, per part;
-- replaced at every read of the actual cuts. A build takes the larger of these and open_demand_pieces off the plan.
CREATE TABLE open_demand_paper_pieces (
    plan_id         TEXT NOT NULL,
    model           TEXT NOT NULL,
    so              TEXT NOT NULL DEFAULT '',
    mo              TEXT NOT NULL DEFAULT '',
    assy            TEXT NOT NULL,
    part_id         TEXT NOT NULL,                  -- the plan's part label, as Production Control's plan line names it
    qty             INTEGER NOT NULL CHECK (qty > 0),
    read_at         TEXT NOT NULL,                  -- UTC ISO
    PRIMARY KEY (plan_id, model, so, mo, assy, part_id),
    FOREIGN KEY (plan_id, model, so, mo, assy) REFERENCES open_demand (plan_id, model, so, mo, assy) ON DELETE CASCADE
);

-- 0010 (ADR 0072): an accepted plan a re-plan took over: it keeps its days up to kept_until (its frozen day), the
-- re-plan (replaced_by) holds the rest.
CREATE TABLE plan_replans (
    plan_id         TEXT PRIMARY KEY,               -- the accepted plan that was re-planned
    replaced_by     TEXT NOT NULL,                  -- the accepted re-plan
    kept_until      TEXT NOT NULL,                  -- ISO date: the last day the plan keeps (its frozen day)
    at              TEXT NOT NULL                   -- UTC ISO
);

-- 0014_plate_stock (page Today): how many sheets of plate there are, and which programs were cut from them.
-- plate_counts: what a person typed. kind count = there are qty of this sheet now (NULL: it is not followed any more),
-- received = qty came in after the last count. after_cut = the last cut already known when it was typed: the cuts up to it
-- are in the count and never come off again.
CREATE TABLE plate_counts (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    at        TEXT NOT NULL,                        -- UTC ISO
    actor     TEXT NOT NULL,
    material  TEXT NOT NULL,
    thk_mm    REAL NOT NULL,
    sheet     TEXT NOT NULL,                        -- 1220x2440, the short side first
    kind      TEXT NOT NULL CHECK (kind IN ('count', 'received')),
    qty       INTEGER CHECK (qty IS NULL OR qty >= 0),
    after_cut INTEGER NOT NULL
);
CREATE INDEX ix_plate_counts ON plate_counts(material, thk_mm, sheet, id);

-- program_cuts: a cutting program done, whole or some of its sheets. It holds what it cut itself, so it outlives a new
-- nesting of its day. Never deleted: taken back = undone_at.
CREATE TABLE program_cuts (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    at          TEXT NOT NULL,                      -- UTC ISO
    actor       TEXT NOT NULL,
    plan        TEXT NOT NULL,                      -- the plan's run id, or the free nesting's id
    day         TEXT NOT NULL,                      -- ISO date
    program     TEXT NOT NULL,                      -- its name on the paper
    mark        TEXT NOT NULL,                      -- of the program's own content: a new nesting gives another
    file        TEXT NOT NULL,
    machine     TEXT NOT NULL,
    material    TEXT NOT NULL,
    thk_mm      REAL NOT NULL,
    sheet       TEXT NOT NULL,
    sheets      INTEGER NOT NULL CHECK (sheets > 0),
    minutes     REAL CHECK (minutes IS NULL OR minutes > 0),    -- what those sheets took; NULL = not said
    planned_min REAL,                               -- a sheet, as estimated when it was cut
    pieces_json TEXT NOT NULL,                      -- [{model, mo, assy, part, qty}] of ONE sheet
    undone_at   TEXT,
    undone_by   TEXT
);
CREATE INDEX ix_program_cuts_plan ON program_cuts(plan, day);
CREATE INDEX ix_program_cuts_sheet ON program_cuts(material, thk_mm, sheet, id);

-- 0015 (A043, D254): a nest changed by hand. Rows are only added: the last one of a block is the one in force, sheets NULL = the
-- nest as it was made. nest = the free nesting (F...) or the plan build whose nesting was changed (R...); plan = the plan that build nested
-- (its next nesting takes these places as an input), '' for a free nesting.
CREATE TABLE hand_nests (
    id              INTEGER PRIMARY KEY,
    nest            TEXT NOT NULL,
    block           TEXT NOT NULL,                  -- the block's tab in that nesting
    version         INTEGER NOT NULL CHECK (version >= 1),
    plan            TEXT NOT NULL DEFAULT '',
    spot            TEXT NOT NULL,                  -- day | machine | material | thickness | sheet: the block in any nesting of the plan
    sheets          TEXT,                           -- JSON: the programs and the places of their pieces
    entry           TEXT,                           -- JSON: the same as an input of a build (hand_nest.entry), its shapes with it
    figures         TEXT,                           -- JSON: sheets, programs, use, metres, pierces, and those before
    keep            INTEGER NOT NULL DEFAULT 0,     -- 1 = later nestings may take it where it is as good as their own
    note            TEXT NOT NULL DEFAULT '',
    by              TEXT NOT NULL,
    at              TEXT NOT NULL,                  -- UTC ISO
    UNIQUE (nest, block, version)
);
CREATE INDEX hand_nests_plan ON hand_nests (plan, spot, id);
CREATE INDEX hand_nests_keep ON hand_nests (keep, id);

-- The change that is being made and not saved yet: one per block, the same on every screen and over the API.
CREATE TABLE hand_drafts (
    nest            TEXT NOT NULL,
    block           TEXT NOT NULL,
    rev             INTEGER NOT NULL,               -- goes up with every change: who sends an older one is told
    version         INTEGER NOT NULL,               -- the saved version it started from
    at_step         INTEGER NOT NULL,               -- the step that is shown (undo goes back, redo forward)
    steps           TEXT NOT NULL,                  -- JSON: [{sheets, said, by, at}]
    by              TEXT NOT NULL,
    at              TEXT NOT NULL,
    PRIMARY KEY (nest, block)
);
