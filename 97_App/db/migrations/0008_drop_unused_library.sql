-- 0008_drop_unused_library (12-12, #418, Beda "أيوه امسح وانشر"): the eight library tables nothing reads left the
-- library: assemblies, sheets per unit, ERP materials, shared designs, fin coils, products, assembly codes and the data
-- sources log. Counted on the server first (548 / 673 / 1323 / 32 / 56 / 7 / 15 / 16 rows) and the database file
-- backed up; their CSVs stay in git history. The tables, their registry rows and sync state go; audit_log keeps its
-- past rows of them as history.
DELETE FROM csv_superseded WHERE table_name IN ('assemblies', 'sheets', 'materials', 'shared', 'fin_coils', 'products', 'assy_codes', 'sources');
DELETE FROM csv_sync WHERE table_name IN ('assemblies', 'sheets', 'materials', 'shared', 'fin_coils', 'products', 'assy_codes', 'sources');
DELETE FROM lib_tables WHERE table_id IN ('assemblies', 'sheets', 'materials', 'shared', 'fin_coils', 'products', 'assy_codes', 'sources');
DROP TABLE lib_assemblies;
DROP TABLE lib_sheets;
DROP TABLE lib_materials;
DROP TABLE lib_shared;
DROP TABLE lib_fin_coils;
DROP TABLE lib_products;
DROP TABLE lib_assy_codes;
DROP TABLE lib_sources;
