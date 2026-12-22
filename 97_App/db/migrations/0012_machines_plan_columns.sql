-- 0012_machines_plan_columns (15-12, #818, ADR 0110): the planner is a separate application and no longer reads the
-- machines from Production Control's Plant setup. Its own 02_Machines/machines.csv carries what that feed gave a build:
-- the lines a machine works for, whether it is active, its cutting speed (%) and its handling (min / sheet).
ALTER TABLE lib_machines ADD COLUMN "lines" TEXT NOT NULL DEFAULT '';
ALTER TABLE lib_machines ADD COLUMN "active" TEXT NOT NULL DEFAULT '';
ALTER TABLE lib_machines ADD COLUMN "speed_pct" TEXT NOT NULL DEFAULT '';
ALTER TABLE lib_machines ADD COLUMN "handling_min_sheet" TEXT NOT NULL DEFAULT '';
