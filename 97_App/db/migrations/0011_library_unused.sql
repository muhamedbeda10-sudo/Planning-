-- 0011_library_unused (14-12, #774, Beda's card "الاتنين"): the library's "Sheet cut times" (minutes per sheet by
-- thickness, Low / Medium-Low estimates) timed no plan since ADR 0057 (the laser cut parameters do) and its last
-- reader, the Capacity tab's estimate for a plan with no hours file, is gone. The app drops its table; this drops the
-- planner's old copy, its registry row and sync state, as 0008 did. audit_log keeps its past rows as history.
DELETE FROM csv_superseded WHERE table_name = 'cut_times';
DELETE FROM csv_sync WHERE table_name = 'cut_times';
DELETE FROM lib_tables WHERE table_id = 'cut_times';
DROP TABLE lib_cut_times;
-- Models (BOM) keeps the three columns the build reads (model_id, kva, status); the other 21 were a snapshot of the old
-- component master nothing reads. A row's quoting mask (_fmt) was by the old columns: cleared (the three are never quoted).
ALTER TABLE lib_models DROP COLUMN "dec_2026_qty";
ALTER TABLE lib_models DROP COLUMN "in_w48";
ALTER TABLE lib_models DROP COLUMN "assemblies";
ALTER TABLE lib_models DROP COLUMN "bodor_sheets_per_unit_eq";
ALTER TABLE lib_models DROP COLUMN "1mm";
ALTER TABLE lib_models DROP COLUMN "1.5mm";
ALTER TABLE lib_models DROP COLUMN "2mm";
ALTER TABLE lib_models DROP COLUMN "3mm";
ALTER TABLE lib_models DROP COLUMN "4mm";
ALTER TABLE lib_models DROP COLUMN "5mm";
ALTER TABLE lib_models DROP COLUMN "6mm";
ALTER TABLE lib_models DROP COLUMN "8mm";
ALTER TABLE lib_models DROP COLUMN "10mm";
ALTER TABLE lib_models DROP COLUMN "16mm";
ALTER TABLE lib_models DROP COLUMN "20mm";
ALTER TABLE lib_models DROP COLUMN "bodor_part_lines";
ALTER TABLE lib_models DROP COLUMN "profile_part_lines";
ALTER TABLE lib_models DROP COLUMN "has_fins";
ALTER TABLE lib_models DROP COLUMN "gap_count";
ALTER TABLE lib_models DROP COLUMN "family";
ALTER TABLE lib_models DROP COLUMN "rev";
UPDATE lib_models SET _fmt = NULL;
