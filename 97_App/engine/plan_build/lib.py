import clroot as _CLR  # D059 portable paths
import pandas as pd, os, shutil
R=_CLR.CL + ''
P=pd.read_pickle('P.pkl')
X=_CLR.INPUTS + '/part_master/component_master/TX_Component_Master_v1.xlsx'
SUM=pd.read_excel(X,sheet_name='Summary'); GP=pd.read_excel(X,sheet_name='Gaps')
d=f'{R}/10_TX_Library'; os.makedirs(d,exist_ok=True)
# 12-12 (#418): the assemblies, ERP materials, shared designs and sheets-per-unit files left the library (unread; in git history)
GRP={'TN':'TN','MB':'TN','FF':'TN','CF':'CF','TC':'TC','AR':'TC','CB':'CB'}
# models
m=SUM.rename(columns={'BOM (model)':'model_id','kVA':'kva','Dec qty':'dec_2026_qty','In W48':'in_w48','Assemblies in set':'assemblies','Bodor sheets/unit (BOM, 1220x2440 eq)':'bodor_sheets_per_unit_eq','Bodor cut parts (lines)':'bodor_part_lines','Profile parts (Hegstar/saw)':'profile_part_lines','Fins (fin machine)':'has_fins','Status':'status','Gaps':'gap_count'})
m.columns=[c.replace(' mm','mm').replace(' ','_') if c.endswith(' mm') else c for c in m.columns]
m['family']=m.model_id.str[:5]; m['rev']=m.model_id.str[5:]
m.to_csv(f'{d}/tx_models.csv',index=False, lineterminator='\n')
# cut parts with ids
p=P.copy(); p['plan_group']=p.set_group.map(GRP).fillna('')
fx=p.fixed_part_id if 'fixed_part_id' in p else pd.Series(None,index=p.index)   # D053: added parts keep their fixed id
f=p[fx.notna()].copy(); f['part_id']=f.fixed_part_id; p=p[fx.isna()]
from part_ids import assign   # D073 stable ids: a part keeps its library id, new parts get the next free number (same call as geom_apply)
p['part_id'],_=assign(p,f'{d}/tx_cut_parts.csv',reserved=f.part_id.tolist())
p=pd.concat([p,f],ignore_index=True).sort_values(['model','part_id']).reset_index(drop=True)
p['design_code']=p.fb.str[3:]
cols=['part_id','model','plan_group','design_code','assembly','part','size_text','thk_mm','L_mm','W_mm','area_mm2','material','qty_per_assy','qty_per_unit','kind','machine','in_cut_set','source','drawing','confidence']
for c in cols:
    if c not in p: p[c]=None
p[cols].rename(columns={'model':'model_id','part':'part_name'}).to_csv(f'{d}/tx_cut_parts.csv',index=False, lineterminator='\n')
GP.to_csv(f'{d}/tx_gaps.csv',index=False, lineterminator='\n')
shutil.copy(X,f'{d}/TX_Component_Master_v1.xlsx')
print(len(m),len(p),len(GP))
