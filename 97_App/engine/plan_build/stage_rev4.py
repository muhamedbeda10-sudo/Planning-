# Build the library decision files for geometry rev 4 (Beda 02-12: PG6-PG10 -> D051-D054, D056) from the proposal folder.
import clroot as _CLR  # D059 portable paths
import pandas as pd, json, sys
SRC = _CLR.CL + '/90_Plans/part_geometry'; LIB = _CLR.CL + '/10_TX_Library/geometry'
OUT = sys.argv[1] if len(sys.argv) > 1 else LIB
DMAP = {'PG6': 'D051', 'PG7': 'D052', 'PG8': 'D053', 'PG9': 'D054', 'PG10': 'D056'}
K = pd.read_csv(f'{SRC}/tx_material_kind_checks.csv')
rows = []
for r in K.itertuples():
    ch = r.proposed_kind == 'Channel'
    rows.append(dict(part_id=r.part_id, model_id=r.model_id, part_name=r.part_name,
        action='to_profile_channel' if ch else 'remove_from_cut',
        new_kind=r.proposed_kind, new_machine='Hegstar / saw' if ch else f'Not cut ({DMAP[r.decision_ref]})', new_in_cut_set=r.proposed_in_cut_set,
        new_thk_mm=6.0 if ch else None, new_size_text=(f"{r.proposed_size_text} mm ({r.section_code})" if ch else None),
        confidence=r.confidence, basis=r.basis, status=r.status, decision_id=DMAP[r.decision_ref], applied='yes'))
C = pd.read_csv(f'{SRC}/tx_kind_change_proposals.csv'); C = C[C.decision_ref.str.contains('PG9')]
for r in C.itertuples():
    src = str(r.source_file).replace('.dxf', '')
    rows.append(dict(part_id=r.part_id, model_id=r.model_id, part_name=r.part_name, action='angle_drawn_section',
        new_kind='Angle', new_machine='Hegstar / saw', new_in_cut_set='Yes (profile)', new_thk_mm=float(r.drawn_thk_mm),
        new_size_text=f"Angle L{r.leg_a_mm:g}x{r.leg_b_mm:g}x{r.drawn_thk_mm:g} (drawn section, D054) x {r.cut_length_mm:g} mm long - ready-made, 058 drawing {src}",
        confidence=r.confidence, basis=r.thk_basis, status='decided', decision_id='D054', applied='yes'))
# PG10 (D056): every library Flat bar row leaves the cutting plan (ready stock, not cut); Bodor sheet rows stay as they are
FB = pd.read_csv(f'{SRC}/tx_flat_bar_rule_proposals.csv')
FB = FB[(FB.current_kind == 'Flat bar') & (FB.proposed_in_cut_set == 'No') & ~FB.part_id.isin([x['part_id'] for x in rows])]
for r in FB.itertuples():
    rows.append(dict(part_id=r.part_id, model_id=r.model_id, part_name=r.part_name, action='remove_from_cut',
        new_kind='Flat bar', new_machine='Not cut (D056)', new_in_cut_set='No', new_thk_mm=None, new_size_text=None,
        confidence=r.confidence, basis=f'PG10 flat bar rule; ERP item {r.erp_flat_bar_item}; nest evidence {r.nest_status}',
        status=r.status, decision_id='D056', applied='yes'))
KD = pd.DataFrame(rows); assert KD.part_id.is_unique
KD.to_csv(f'{OUT}/tx_part_kind_decisions.csv', index=False, lineterminator='\n')
N = pd.read_csv(f'{SRC}/tx_new_part_proposals.csv').rename(columns={'suggested_part_id': 'part_id'})
N['area_mm2'] = N.net_area_mm2; N['erp_fb_code'] = 'FB-022-' + N.model_id; N['decision_id'] = 'D053'; N['applied'] = 'yes'
N['source'] = N.source.str.replace('| PG8', '| D053', regex=False)
N.to_csv(f'{OUT}/tx_new_parts.csv', index=False, lineterminator='\n')
J = json.load(open(f'{SRC}/tx_geometry.json')); L = json.load(open(f'{LIB}/tx_geometry.json'))
for g in N.geom_id.unique():
    o = {k: v for k, v in J[g].items() if k != 'used_by_new_parts'}; o['used_by_parts'] = int((N.geom_id == g).sum()); L[g] = o
json.dump(L, open(f'{OUT}/tx_geometry.json', 'w', newline='\n'))
I = pd.read_csv(f'{LIB}/tx_part_geometry_index.csv'); I = I[~I.part_id.isin(N.part_id)]
add = pd.DataFrame(dict(part_id=N.part_id, model_id=N.model_id, plan_group=N.plan_group, design_code=N.design_code, part_name=N.part_name,
    thk_mm=N.thk_mm, material='MS HR', lib_L_mm=N.L_mm, lib_W_mm=N.W_mm, lib_confidence=N.confidence, geom_id=N.geom_id,
    geom_L_mm=N.L_mm, geom_W_mm=N.W_mm, net_area_mm2=N.net_area_mm2, gross_area_mm2=N.gross_area_mm2,
    fill_ratio=(N.net_area_mm2 / (N.L_mm * N.W_mm)).round(4), n_holes=0, match_method='standard_pdf_dims', source_region='pdf_flat_view',
    source_file='037-00001D11.pdf', geometry_confidence=N.confidence))
pd.concat([I, add], ignore_index=True).to_csv(f'{OUT}/tx_part_geometry_index.csv', index=False, lineterminator='\n')
print('kind decisions', KD.action.value_counts().to_dict(), '| new parts', len(N), '| geoms', len(L))
