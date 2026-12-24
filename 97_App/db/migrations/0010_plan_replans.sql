-- 0010_plan_replans (ADR 0072, #518): an accepted plan a re-plan took over keeps its days up to its frozen day and
-- nothing after it: the re-plan holds the rest. One row per plan re-planned, written with the re-plan's accept. The
-- plans a re-plan took over, themselves re-planned before, are the rows that name it (a chain).
CREATE TABLE plan_replans (
    plan_id         TEXT PRIMARY KEY,               -- the accepted plan that was re-planned
    replaced_by     TEXT NOT NULL,                  -- the accepted re-plan
    kept_until      TEXT NOT NULL,                  -- ISO date: the last day the plan keeps (its frozen day)
    at              TEXT NOT NULL                   -- UTC ISO
);
