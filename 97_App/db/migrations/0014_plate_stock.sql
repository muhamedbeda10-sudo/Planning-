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
