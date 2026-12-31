"""Read-only library browser: the CSVs in the library are the data (README section 4). No edits in v1."""
import os
from .common import read_csv

# id, Arabic title, group, relative path, key column
TABLES = [
    ('models', 'Models (BOM)', 'TX', '10_TX_Library/tx_models.csv', 'model_id'),
    ('parts', 'Cut parts', 'TX', '10_TX_Library/tx_cut_parts.csv', 'part_id'),
    ('gaps', 'Gaps', 'TX', '10_TX_Library/tx_gaps.csv', None),
    ('machines', 'Machines', 'Machines', '02_Machines/machines.csv', 'machine_id'),
    ('fin_capacity', 'Fin machine capacity', 'Machines', '02_Machines/fin_capacity.csv', 'band_id'),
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


def _mm(cell):
    """a figure of the machines file: a number, or None for a blank cell"""
    cell = (cell or '').strip()
    return float(cell) if cell else None


def _thk_range(cell):
    """the thickness range a machine cuts, as the machines file writes it ('1-5', '>=1', '<=5', blank) -> [thinnest,
    thickest], None = that end is open"""
    cell = (cell or '').replace(' ', '')
    if cell.startswith('>='):
        return [_mm(cell[2:]), None]
    if cell.startswith('<='):
        return [None, _mm(cell[2:])]
    lo, _, hi = cell.partition('-')
    return [_mm(lo), _mm(hi)] if hi else [None, None]


def plan_machines(root=None):
    """ADR 0110: the planner is a separate application with its own data; a build reads each machine from its own
    02_Machines/machines.csv as it once read Production Control's Plant setup (#256, #492, #493, #526): {machine_id:
    {active, thk: [thinnest, thickest] mm, None = open, speed: its cutting speed setting in % (None = 100), handling: its
    minutes a 1220 x 2440 sheet (None = none)}}; None when the file names no machine (every machine, no limits)"""
    from . import db
    _, rows = read_csv(os.path.join(root or db.library_root(), '02_Machines', 'machines.csv'))
    out = {(r.get('machine_id') or '').strip(): dict(active=(r.get('active') or 'yes').strip().lower() != 'no',
                                                     thk=_thk_range(r.get('thickness_range_mm')), speed=_mm(r.get('speed_pct')),
                                                     handling=_mm(r.get('handling_min_sheet'))) for r in rows}
    out.pop('', None)
    return out or None


def model_ids(cfg, folder=None):
    _, rows = read_csv(os.path.join(cfg['library_root'], '10_TX_Library/tx_models.csv'))
    from . import project_library
    return project_library.model_ids({r['model_id']: r for r in rows}, folder)


def _machines(cols, rows):
    """the machine list = the planner's own 02_Machines/machines.csv (ADR 0110: a separate application, its own data)"""
    cols = list(cols) + [c for c in ('lines', 'active', 'source') if c not in cols]
    return dict(columns=cols, rows=[dict(r, source='library') for r in rows], source='library', notes=[], readonly_columns=[])
