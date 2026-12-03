-- 0003_actual_cuts (audit 03-12, Beda: the backlog comes from the ACTUAL cuts, not from the plan's days).
-- An accepted plan's rows wait for the actual cut quantities (Plans -> the plan -> Actual cuts). Until they are entered
-- the rows are not backlog and the next plan cannot be built, so no unit is carried twice or lost.
-- actual_at: UTC ISO time the actual cut units were entered (NULL = not entered yet).
ALTER TABLE open_demand ADD COLUMN actual_at TEXT;
