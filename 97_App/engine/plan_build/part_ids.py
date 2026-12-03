# D073 stable part ids (extends D053 "existing part_ids never move"). Used by geom_apply.py and lib.py (same call, same result).
# A part keeps the id it has in the current library file 10_TX_Library/tx_cut_parts.csv; key = (model, plan group, design code,
# part name, n-th occurrence of that name in the drawing). A part that is not in the library gets the next free number of its
# model-plan group, in the old sort order (model, plan group, fb, part). With no library file this is exactly the old numbering
# (model - plan_group - seq), so models that did not change keep every id and new models are numbered as before.
import os
import pandas as pd
GRP = {'TN': 'TN', 'MB': 'TN', 'FF': 'TN', 'CF': 'CF', 'TC': 'TC', 'AR': 'TC', 'CB': 'CB'}       # same as lib.py


def assign(P, lib_csv, reserved=()):
    """-> (Series part_id on P.index, set of ids that already exist in the library). reserved = fixed ids (D053 new parts)
    that are added to the list outside this numbering: never given to another row, and numbering continues after them."""
    p = P.copy(); p['plan_group'] = p.set_group.map(GRP).fillna('')
    p = p.sort_values(['model', 'plan_group', 'fb', 'part'])                                      # same call as lib.py
    p['dc'] = p.fb.str[3:]; p['nm'] = p.part.astype(str)
    p['occ'] = p.groupby(['model', 'plan_group', 'dc', 'nm']).cumcount()
    p['grp'] = p.model + '-' + p.plan_group.replace('', 'X')
    reserved = set(reserved); old = {}; top = {}
    if lib_csv and os.path.exists(lib_csv):
        L = pd.read_csv(lib_csv, usecols=['part_id', 'model_id', 'plan_group', 'design_code', 'part_name'], dtype=str, keep_default_na=False)
        L['seq'] = L.part_id.str.rsplit('-', n=1).str[-1].astype(int); L['grp'] = L.part_id.str.rsplit('-', n=1).str[0]
        top = L.groupby('grp').seq.max().to_dict()
        L = L[~L.part_id.isin(reserved)].sort_values(['model_id', 'plan_group', 'design_code', 'part_name', 'seq'])
        L['occ'] = L.groupby(['model_id', 'plan_group', 'design_code', 'part_name']).cumcount()
        old = {(r.model_id, r.plan_group, r.design_code, r.part_name, r.occ): r.part_id for r in L.itertuples()}
    for r in reserved:
        g, s = r.rsplit('-', 1); top[g] = max(top.get(g, 0), int(s))
    ids = {}
    for r in p.itertuples():
        pid = old.get((r.model, r.plan_group, r.dc, r.nm, r.occ))
        if pid is None:
            top[r.grp] = top.get(r.grp, 0) + 1; pid = f'{r.grp}-{top[r.grp]:03d}'
        ids[r.Index] = pid
    out = pd.Series(ids).reindex(P.index)
    if out.duplicated().any(): raise SystemExit(f'part_ids: duplicate ids {sorted(out[out.duplicated()])[:5]}')
    return out, set(old.values())
