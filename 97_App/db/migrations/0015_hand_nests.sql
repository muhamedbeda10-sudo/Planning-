-- 0015_hand_nests (A042, D253): a nest changed by hand. Rows are only added: the last one of a block is the one in force, sheets NULL = the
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
