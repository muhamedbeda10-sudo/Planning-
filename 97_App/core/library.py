"""Read-only library browser: the CSVs in the library are the data (README section 4). No edits in v1."""
import os
from .common import read_csv

# id, Arabic title, group, relative path, key column
TABLES = [
    ('models', 'Models (BOM)', 'TX', '10_TX_Library/tx_models.csv', 'model_id'),
    ('parts', 'Cut parts', 'TX', '10_TX_Library/tx_cut_parts.csv', 'part_id'),
    ('assemblies', 'Assemblies', 'TX', '10_TX_Library/tx_assemblies.csv', 'model_id'),
    ('sheets', 'Sheets per unit', 'TX', '10_TX_Library/tx_sheet_standards.csv', 'std_id'),
    ('materials', 'ERP materials', 'TX', '10_TX_Library/tx_materials_erp.csv', 'model_id'),
    ('shared', 'Shared designs', 'TX', '10_TX_Library/tx_shared_components.csv', 'design_code'),
    ('fin_coils', 'Fin coils', 'TX', '10_TX_Library/tx_fin_coils.csv', 'model_id'),
    ('gaps', 'Gaps', 'TX', '10_TX_Library/tx_gaps.csv', None),
    ('machines', 'Machines', 'Machines', '02_Machines/machines.csv', 'machine_id'),
    ('cut_times', 'Sheet cut times', 'Machines', '02_Machines/sheet_cut_times.csv', 'thk_mm'),
    ('fin_capacity', 'Fin machine capacity', 'Machines', '02_Machines/fin_capacity.csv', 'band_id'),
    ('products', 'Products', 'General', '03_Products/products.csv', 'product_id'),
    ('assy_codes', 'Assembly codes', 'General', '04_Codes/tx_assembly_codes.csv', 'assy_code'),
    ('decisions', 'Decisions log', 'General', '01_Decisions_Log.csv', 'decision_id'),
    ('sources', 'Data sources log', 'General', '80_Data_Log/data_sources_log.csv', 'source_id'),
]


def list_tables(cfg):
    out = []
    for tid, title, group, rel, key in TABLES:
        p = os.path.join(cfg['library_root'], rel)
        if os.path.exists(p):
            out.append(dict(id=tid, title=title, group=group, path=rel))
    return out


def get_table(cfg, tid):
    for t, title, group, rel, key in TABLES:
        if t == tid:
            cols, rows = read_csv(os.path.join(cfg['library_root'], rel))
            out = dict(id=t, title=title, path=rel, key=key, columns=cols, rows=rows)
            if t == 'machines':
                out.update(_machines(cols, rows))
            return out
    raise KeyError(tid)


def model_ids(cfg):
    _, rows = read_csv(os.path.join(cfg['library_root'], '10_TX_Library/tx_models.csv'))
    return {r['model_id']: r for r in rows}


def _machines(cols, rows):
    """D085: the machine list, name, section, thickness and active come from Production Control Plant setup (read-only
    here); machines.csv keeps the capacity (hours, rates) by machine_id = Plant setup planning code"""
    from . import main_app
    merged, src, notes = main_app.merge_machines(rows)
    cols = list(cols) + [c for c in ('lines', 'active', 'source') if c not in cols]
    ro = list(main_app.IDENTITY) if src != 'library' else []
    return dict(columns=cols, rows=merged, source=src, notes=notes, readonly_columns=ro)
