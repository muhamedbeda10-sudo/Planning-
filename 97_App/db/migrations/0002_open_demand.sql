-- 0002_open_demand: rolling carry-over (Beda 2026-12-03). Every plan covers one week at 30 complete units of each
-- assembly per day; what a plan did not cut becomes backlog that the next uploaded plan schedules first (oldest
-- plan first, TN+TC as a pair). Not CSV-backed (app tables, not in lib_tables).
--
-- The app writes a plan's rows only after its build passes the release check (never mid-run). The engine reads
-- rows with status open/carried as balances.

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
