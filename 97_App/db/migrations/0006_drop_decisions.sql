-- 0006_drop_decisions (10-12): the decision log left the library. Decisions are ADRs in docs/adr/ of the repo
-- (ADR 0001); the old rows stay in git history. The table, its registry row and its sync state go; audit_log keeps
-- its past rows of the table as history.
DELETE FROM csv_superseded WHERE table_name = 'decisions';
DELETE FROM csv_sync WHERE table_name = 'decisions';
DELETE FROM lib_tables WHERE table_id = 'decisions';
DROP INDEX ux_lib_decisions_ord;
DROP TABLE lib_decisions;
