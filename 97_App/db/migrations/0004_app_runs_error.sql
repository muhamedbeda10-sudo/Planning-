-- 0004_app_runs_error (laptop test 03-12): the runner writes app_runs.csv with an "error" column (the end of the log of
-- a failed build), but the table had no such column, so every sync of app_runs stopped with "columns changed".
ALTER TABLE app_runs ADD COLUMN "error" TEXT NOT NULL DEFAULT '';
