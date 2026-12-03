# D042 / D044 (Beda 01-12): apply the drawing-geometry decisions to the part list BEFORE the library CSVs and the plan.
# Source: 10_TX_Library/geometry/tx_part_size_decisions.csv, rows with applied == 'yes' only ('hold' rows wait for a drawing check).
#   fill / replace_drawing_wins / confirm -> L_mm, W_mm, area_mm2, confidence from the drawing (D042: drawing wins on size)
#   ready_made_angle -> not cut from sheet: Hegstar / saw profile, thk stays ERP (D043), no sheet size (D044)
# part_id is computed exactly as lib.py does (model - plan_group - seq), so the decisions file keys stay stable.
import clroot as _CLR  # D059 portable paths
import pandas as pd, sys
LIB = _CLR.CL + '/10_TX_Library'
P = pd.read_pickle('P.pkl')
import os
from part_ids import assign                                                                       # D073 stable ids, same call as lib.py
_NPF = f'{LIB}/geometry/tx_new_parts.csv'
_fixed = pd.read_csv(_NPF).part_id.tolist() if os.path.exists(_NPF) else []
P['part_id'], OLD_IDS = assign(P, f'{LIB}/tx_cut_parts.csv', reserved=_fixed)
D = pd.read_csv(f'{LIB}/geometry/tx_part_size_decisions.csv')
import re
EV = pd.read_csv(f'{LIB}/geometry/tx_part_geometry_evidence.csv').drop_duplicates('part_id').set_index('part_id').note.to_dict()
def angle_size(pid, thk, src):
    """D044/D047: ready-made angle section + cut length from the 058 drawing profile view (evidence 'legs a x b tN length L').
    Thickness stays ERP (D043); the drawing thickness is shown next to it."""
    m = re.search(r'legs\s*([\d.]+)x([\d.]+)\s*t([\d.]+)\s*length\s*([\d.]+)', str(EV.get(pid, '')))
    if not m: return None
    a, b, t, Ln = (float(x) for x in m.groups())
    td = '' if abs(t - thk) < 1e-6 else f', drawing shows t{t:g}'
    return f"Angle L{a:g}x{b:g}x{thk:g} (thk ERP{td}) x {Ln:g} mm long - ready-made, 058 drawing {src}"

D = D[D.applied.astype(str).str.lower() == 'yes']
miss = sorted(set(D.part_id) - set(P.part_id))
if miss: sys.exit(f'geom_apply: {len(miss)} decision part_ids not in the part list (ids moved?): {miss[:5]}')
n = dict(size=0, angle=0, name_mismatch=0)
for d in D.itertuples():
    i = P.index[P.part_id == d.part_id][0]
    if str(P.at[i, 'part']).strip() != str(d.part_name).strip(): n['name_mismatch'] += 1; continue
    if d.action == 'ready_made_angle':
        P.at[i, 'machine'] = 'Hegstar / saw'; P.at[i, 'kind'] = 'Angle'; P.at[i, 'in_cut_set'] = 'Yes (profile)'
        P.at[i, 'L_mm'] = None; P.at[i, 'W_mm'] = None; P.at[i, 'area_mm2'] = None
        P.at[i, 'size_text'] = angle_size(d.part_id, float(P.at[i, 'thk_mm']), str(d.source_file).replace('.dxf', '')) or f"Ready-made angle, thk {P.at[i, 'thk_mm']:g} mm (ERP), length per drawing"
        P.at[i, 'source'] = f"{P.at[i, 'source']} | D044 ready-made angle"; P.at[i, 'confidence'] = 'High'; n['angle'] += 1
    else:
        L, W = float(d.new_L_mm), float(d.new_W_mm)
        P.at[i, 'L_mm'] = max(L, W); P.at[i, 'W_mm'] = min(L, W); P.at[i, 'area_mm2'] = float(d.new_area_mm2)
        P.at[i, 'confidence'] = str(d.new_confidence).split(' ')[0]
        P.at[i, 'source'] = f"{P.at[i, 'source']} | {d.decision_id} drawing {d.source_file}"; n['size'] += 1
# D051-D054 (Beda 02-12, geometry rev 4): kind / machine changes per part (UPN -> Hegstar, flat bar + copper + bakelite out, drawn angle section)
import os
KDF = f'{LIB}/geometry/tx_part_kind_decisions.csv'
if os.path.exists(KDF):
    KD = pd.read_csv(KDF); KD = KD[KD.applied.astype(str).str.lower() == 'yes']
    miss = sorted(set(KD.part_id) - set(P.part_id))
    if miss: sys.exit(f'geom_apply: {len(miss)} kind-decision part_ids not in the part list: {miss[:5]}')
    for d in KD.itertuples():
        i = P.index[P.part_id == d.part_id][0]
        if str(P.at[i, 'part']).strip() != str(d.part_name).strip(): n['name_mismatch'] += 1; continue
        P.at[i, 'kind'] = d.new_kind; P.at[i, 'machine'] = d.new_machine; P.at[i, 'in_cut_set'] = d.new_in_cut_set
        if d.action in ('to_profile_channel', 'angle_drawn_section'):
            P.at[i, 'thk_mm'] = float(d.new_thk_mm); P.at[i, 'size_text'] = d.new_size_text
            P.at[i, 'L_mm'] = None; P.at[i, 'W_mm'] = None; P.at[i, 'area_mm2'] = None
        P.at[i, 'source'] = f"{P.at[i, 'source']} | {d.decision_id} {d.action}"; P.at[i, 'confidence'] = d.confidence
        n[d.action] = n.get(d.action, 0) + 1
# D053: new library parts (drain valve cover); part_id is fixed (next free number), other ids do not move
NPF = f'{LIB}/geometry/tx_new_parts.csv'
if os.path.exists(NPF):
    NP = pd.read_csv(NPF); NP = NP[NP.applied.astype(str).str.lower() == 'yes']
    if set(NP.part_id) & set(P.part_id): sys.exit('geom_apply: new part_id already used')
    # D073: ids are stable (part_ids.assign keeps the fixed ids reserved), so a new part may now be numbered after a fixed id
    add = pd.DataFrame(dict(model=NP.model_id, set_group=NP.plan_group, fb=NP.erp_fb_code, assembly=NP.assembly, part=NP.part_name,
        size_text=NP.size_text, thk_mm=NP.thk_mm, L_mm=NP.L_mm, W_mm=NP.W_mm, material=NP.material, qty_per_assy=NP.qty_per_assy,
        qty_per_unit=NP.qty_per_unit, kind=NP.kind, machine=NP.machine, in_cut_set=NP.in_cut_set, source=NP.source, drawing=NP.drawing,
        confidence=NP.confidence, area_mm2=NP.area_mm2, uom=None, part_id=NP.part_id))
    P['fixed_part_id'] = None; add['fixed_part_id'] = add.part_id
    P = pd.concat([P, add], ignore_index=True); n['new_parts'] = len(add)
# D077 (Beda 03-12, staged): accessory parts whose size is only in an accessory sub-drawing (045 lug, 049 support plate) get the
# flat size read from that sub-drawing; profile rows get their cut length from the drawing view. Rows applied = 'hold' (BOM and
# drawing disagree) wait for Beda and stay 'Yes (size TBD)'.
ADF = f'{LIB}/geometry/tx_accessory_size_decisions.csv'
if os.path.exists(ADF):
    AD = pd.read_csv(ADF, dtype=str).fillna(''); AD = AD[AD.applied.str.lower() == 'yes']
    miss = sorted(set(AD.part_id) - set(P.part_id))
    if miss: sys.exit(f'geom_apply: {len(miss)} accessory-size part_ids not in the part list: {miss[:5]}')
    for d in AD.itertuples():
        i = P.index[P.part_id == d.part_id][0]
        if str(P.at[i, 'part']).strip() != str(d.part_name).strip(): n['name_mismatch'] += 1; continue
        if d.action == 'accessory_size':
            td, a, b = float(d.thk_mm), float(d.L_mm), float(d.W_mm)
            te = pd.to_numeric(P.at[i, 'thk_mm'], errors='coerce')          # D023 / D043: thickness follows ERP when it has one
            t = float(te) if pd.notna(te) and te > 0 else td
            note = '' if abs(t - td) < 1e-6 else f', thk ERP, drawing shows t{td:g}'
            P.at[i, 'thk_mm'] = t; P.at[i, 'L_mm'] = max(a, b); P.at[i, 'W_mm'] = min(a, b); P.at[i, 'area_mm2'] = None
            P.at[i, 'size_text'] = f"{t:g}x{max(a, b):g}x{min(a, b):g} (accessory drawing {d.sub_drawing.split(' (')[0]}{note})"
        elif d.action == 'profile_cut_length':
            P.at[i, 'size_text'] = f"{str(P.at[i, 'size_text']).strip()}x{float(d.cut_length_mm):g} L"
            P.at[i, 'L_mm'] = None; P.at[i, 'W_mm'] = None; P.at[i, 'area_mm2'] = None
        else:
            sys.exit(f'geom_apply: unknown accessory-size action {d.action}')
        P.at[i, 'kind'] = d.kind; P.at[i, 'machine'] = d.machine; P.at[i, 'in_cut_set'] = d.in_cut_set
        P.at[i, 'source'] = f"{P.at[i, 'source']} | {d.decision_id} {d.action} {d.sub_drawing}"; P.at[i, 'confidence'] = d.confidence
        n[d.action] = n.get(d.action, 0) + 1
# D073: parts without a per-part kind decision row get the decided kind rules as rules (existing parts got them as rows):
# D056 every Flat bar leaves the cutting plan (ready stock); D052 copper / bakelite / wood rows are not cut (non-steel).
NONSTEEL = re.compile(r'bakelite|copper|wood|teak|press ?board', re.I)
_kd = set(KD.part_id) if os.path.exists(KDF) else set()
for i in P.index[~P.part_id.isin(_kd) & P.get('fixed_part_id', pd.Series(None, index=P.index)).isna()]:
    if NONSTEEL.search(str(P.at[i, 'material'])) and not str(P.at[i, 'machine']).startswith(('Not cut', 'Purchased')):
        P.at[i, 'kind'] = 'Non-steel part'; P.at[i, 'machine'] = 'Not cut (D052)'; P.at[i, 'in_cut_set'] = 'No'
        P.at[i, 'source'] = f"{P.at[i, 'source']} | D052 rule (material {P.at[i, 'material']})"; n['new_nonsteel'] = n.get('new_nonsteel', 0) + 1
    elif P.at[i, 'kind'] == 'Flat bar' and not str(P.at[i, 'machine']).startswith('Not cut'):
        P.at[i, 'machine'] = 'Not cut (D056)'; P.at[i, 'in_cut_set'] = 'No'
        P.at[i, 'source'] = f"{P.at[i, 'source']} | D056 rule (flat bar = ready stock)"; n['new_flatbar'] = n.get('new_flatbar', 0) + 1
n['new_parts_in_library'] = int((~P.part_id.isin(OLD_IDS) & P.get('fixed_part_id', pd.Series(None, index=P.index)).isna()).sum())
if n['name_mismatch']: sys.exit(f"geom_apply: {n['name_mismatch']} rows: part name differs from the decision row - ids moved, check before applying")
P.drop(columns=['part_id']).to_pickle('P.pkl')
print('geom_apply', n)
