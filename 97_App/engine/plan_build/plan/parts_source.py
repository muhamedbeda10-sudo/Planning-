# The plan's parts list = the library's cut parts (ADR 0053, #462).
# The library is the planner's own 10_TX_Library/*.csv (ADR 0110) and the release check compares the plan with tx_cut_parts.csv (item 12). The build used to
# read a frozen pickle of the same list (P.pkl) that no library edit reached: on 12-12 it lacked 151 laser parts of 43
# models. load() is the ONE reader of the parts list: every script that needs it (plan.py, the scheduler's missing-quantity
# check) calls it, so a part added, corrected or taken out of the cut set in the app is in the next build.
import json, os
import pandas as pd

FILE = os.path.join('10_TX_Library', 'tx_cut_parts.csv')
LASER = 'Bodor laser'                    # a laser part's machine starts with this (plan.py, release_check2 item 12)
CUT = ('Yes', 'Yes (size TBD)')          # a laser part is cut only when its in_cut_set is one of these (item 12's rule)
GRP = {'TN': 'TN', 'MB': 'TN', 'FF': 'TN', 'CF': 'CF', 'TC': 'TC', 'AR': 'TC', 'CB': 'CB'}   # detailed group -> plan group
DRAWN = 'Drawn part'                     # kind of a part of a confirmed project (T022): its drawing's own shape, thickness, material and count
SAW = ('Hegstar / saw', 'Saw / Hegstar', 'Saw / manual')   # the machines of a row that plan.py puts among the profiles
PLAN_GROUPS = ('TN', 'TC', 'CF', 'CB')   # the only plan groups a library row may name (the app's Cut parts table holds the same list)


def file(name, root=None):
    """a file of the library as this build reads it (root = the planner's root; left out = the build's own, clroot.CL). Env PLAN_LIBRARY
    names a plan's own folder of library files (T022, R15): the app writes there, once, the files that a confirmed project changes, so that
    each script reads one source and a later version of the project changes no plan that was built. A file not there = 10_TX_Library's"""
    own = os.environ.get('PLAN_LIBRARY')
    if own and os.path.exists(os.path.join(own, name)): return os.path.join(own, name)
    if root is None:
        import clroot              # here, not at the top: the scheduler loads this file by its path, with its own root
        root = clroot.CL
    return os.path.join(root, '10_TX_Library', name)


def path(root=None): return file(os.path.basename(FILE), root)


def own(name):
    """a file of the plan's own library that says how its projects were read (projects.json: {model: version}, undrawn.json: {model:
    [assembly]}, names.json), empty for a plan of today's data alone"""
    f = os.path.join(os.environ.get('PLAN_LIBRARY') or '', name)
    if not os.path.exists(f): return {}
    with open(f, encoding='utf-8') as h: return json.load(h)


def listed(C, projects=None):
    """{(model, plan group)} that have a part list in the cut parts C. For a model with a confirmed project (T022) an assembly has one only
    where a part of it is cut, on the laser or the saw: what today's data has beside them (bolts, bought parts) is no part list, and
    the units of an assembly the drawing does not show are said on the day sheet as not planned (R9). projects: those models, left out = the build's own (projects.json)."""
    g = C.assembly.fillna('').astype(str).str.strip().str[:2].str.upper(); drawn = C.model_id.isin(set(own('projects.json') if projects is None else projects))
    cut = (C.machine.astype(str).str.startswith(LASER) & C.in_cut_set.isin(CUT)) | (C.machine.isin(SAW) & ((g != 'FF') | (C.kind == DRAWN)))
    return set(map(tuple, C[~drawn | cut][['model_id', 'plan_group']].astype(str).values))


def renamed(name):
    """{(model, plan group, a part's name in an earlier plan): (plan group, its name in this one)}: the pieces cut ahead under the names of
    another version of the project belong to the same parts (names.json beside the plan's library, T022). `name` =
    how the build names a part (canon_name). A name that would mean two parts of this plan means none."""
    called = lambda p: name(p['name']) + (f" ({round(p['L'])}×{round(p['W'])})" if p['laser'] and p['L'] and p['W'] else '')
    out = {}
    for m, was, now in own('names.json') or (): out.setdefault((m, was['group'], called(was)), set()).add((now['group'], called(now)))
    return {k: next(iter(v)) for k, v in out.items() if len(v) == 1}


def load(root=None):
    """the library's cut parts as the build reads them: one row per library part, in part id order (the order of the
    file's rows never changes a plan). Columns: model, grp (the plan group), set_group (the detailed group: MB, FF or AR
    from the row's assembly when that group belongs to its plan group, else the plan group), fb ('FB-' + design code),
    part and the library's own columns.
    A laser row that is not in the cut set ('No (dropped ...)') is left out: it is not cut, whatever its machine says.
    A row the build could only drop without a word stops it instead (ValueError naming the parts): a plan group that is
    not one of PLAN_GROUPS, or a laser row whose in_cut_set is neither of CUT nor a 'No ...'."""
    C = pd.read_csv(path(root))
    for c in ('plan_group', 'in_cut_set'): C[c] = C[c].str.strip()
    laser, cut = C.machine.astype(str).str.startswith(LASER), C.in_cut_set.isin(CUT)

    def refuse(bad, what):
        if bad.any():
            ids = list(C.part_id[bad].astype(str))
            raise ValueError(f"{FILE}: {what} ({len(ids)} part{'s' if len(ids) > 1 else ''}: {', '.join(ids[:5])}{' ...' if len(ids) > 5 else ''}); "
                             'correct it on Admin > Planning library > Cut parts')
    refuse(~C.plan_group.isin(PLAN_GROUPS), 'plan_group must be one of ' + ', '.join(PLAN_GROUPS))
    refuse(laser & ~cut & ~C.in_cut_set.fillna('').str.startswith('No'), "in_cut_set of a laser part must be '" + "', '".join(CUT) + "' or start with 'No'")
    C = C[~laser | cut].sort_values(['model_id', 'part_id'], kind='stable').reset_index(drop=True)
    a2 = C.assembly.fillna('').astype(str).str.strip().str[:2].str.upper()
    P = C.rename(columns={'model_id': 'model', 'part_name': 'part', 'plan_group': 'grp'})
    P['set_group'] = a2.where(a2.map(GRP) == C.plan_group, C.plan_group)      # MB / FF / AR only inside their own plan group
    P['fb'] = 'FB-' + C.design_code.astype(str)
    return P.drop(columns=['design_code'])
