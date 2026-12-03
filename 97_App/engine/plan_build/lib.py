import clroot as _CLR  # D059 portable paths
import pandas as pd, re, os, shutil, json, csv
R=_CLR.CL + ''
A=pd.read_pickle('A.pkl'); B=pd.read_pickle('B.pkl'); P=pd.read_pickle('P.pkl'); G=pd.read_pickle('G.pkl')
X=_CLR.INPUTS + '/part_master/component_master/TX_Component_Master_v1.xlsx'
SUM=pd.read_excel(X,sheet_name='Summary'); SH=pd.read_excel(X,sheet_name='Shared_Components'); GP=pd.read_excel(X,sheet_name='Gaps')
d=f'{R}/10_TX_Library'; os.makedirs(d,exist_ok=True)
GRP={'TN':'TN','MB':'TN','FF':'TN','CF':'CF','TC':'TC','AR':'TC','CB':'CB'}
# models
m=SUM.rename(columns={'BOM (model)':'model_id','kVA':'kva','Dec qty':'dec_2026_qty','In W48':'in_w48','Assemblies in set':'assemblies','Bodor sheets/unit (BOM, 1220x2440 eq)':'bodor_sheets_per_unit_eq','Bodor cut parts (lines)':'bodor_part_lines','Profile parts (Hegstar/saw)':'profile_part_lines','Fins (fin machine)':'has_fins','Status':'status','Gaps':'gap_count'})
m.columns=[c.replace(' mm','mm').replace(' ','_') if c.endswith(' mm') else c for c in m.columns]
m['family']=m.model_id.str[:5]; m['rev']=m.model_id.str[5:]
m.to_csv(f'{d}/tx_models.csv',index=False, lineterminator='\n')
# assemblies
a=A.copy(); a['design_code']=a.fb.str[3:]; a['plan_group']=a.set_group.map(GRP).fillna('')
a.rename(columns={'model':'model_id','fb':'erp_fb_code','a3':'assy_code','assembly':'assembly','set_group':'set_group','qty_per_unit':'qty_per_unit'})[['model_id','erp_fb_code','design_code','assy_code','assembly','set_group','plan_group','qty_per_unit','erp_desc']].to_csv(f'{d}/tx_assemblies.csv',index=False, lineterminator='\n')
# materials
b=B.rename(columns={'model':'model_id','fb':'erp_fb_code','a3':'assy_code','material':'material_code'})
b[['model_id','erp_fb_code','assy_code','material_code','material_desc','kind','thk_mm','sheet_size','qty_per_assy','uom','qty_per_unit','std_sheet_eq','machine']].to_csv(f'{d}/tx_materials_erp.csv',index=False, lineterminator='\n')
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
SH.rename(columns={'Design code':'design_code','Assembly':'assembly','Type':'type','Used by (BOMs)':'used_by_count','BOMs':'models','Dec units':'dec_units','Part list':'part_list_status','ERP sheets/unit (min-max)':'erp_sheets_per_unit'}).to_csv(f'{d}/tx_shared_components.csv',index=False, lineterminator='\n')
GP.to_csv(f'{d}/tx_gaps.csv',index=False, lineterminator='\n')
# sheet standards per model x plan group x material x thk x size
SZ={'1220x2440':(1220,2440),'2440x1220':(1220,2440),'1500x3000':(1500,3000),'':(1220,2440),'1220x2050':(1220,2050),'1250x2500':(1250,2500)}
def matc(x):
    x=str(x).lower()
    if 'aluz' in x: return 'Aluzinc'
    if re.search(r'\balu\b|alumin',x): return 'Aluminium'
    if 'g.i' in x or 'galv' in x or 'gi sheet' in x: return 'GI'
    if re.search(r'stainless|s\.s\b|\bss\b|\bsss\b',x): return 'SS'
    return 'MS HR'
s=B[(B.kind=='Sheet')&(B.a3!='036')].merge(A[['model','fb','set_group']].drop_duplicates(['model','fb']),on=['model','fb'],how='left')
for i in s[s.set_group.isna()].index:
    fb=s.at[i,'fb']; g=A[(A.model==s.at[i,'model'])&(A.fb.str[:-3]==fb[:-3])]
    s.at[i,'set_group']=g.set_group.iloc[0] if len(g) else None
s['plan_group']=s.set_group.map(GRP)
s['sheet_size']=s.sheet_size.fillna('').replace({'2440x1220':'1220x2440','':'1220x2440'})
s['material']=s.material_desc.map(matc)
s=s.drop_duplicates(['model','fb','thk_mm','material','std_sheet_eq'])
s['sheets_per_unit']=s.apply(lambda r: r.std_sheet_eq/((SZ[r.sheet_size][0]*SZ[r.sheet_size][1])/(1220*2440)),axis=1)
st=s[s.plan_group.notna()].groupby(['model','plan_group','material','thk_mm','sheet_size']).agg(sheets_per_unit=('sheets_per_unit','sum'),sheets_per_unit_eq_1220x2440=('std_sheet_eq','sum')).reset_index()
st=st.round(4); st.insert(0,'std_id',st.model+'-'+st.plan_group+'-'+st.material.str.replace(' ','')+'-'+st.thk_mm.map(lambda t:f'{t:g}')+'-'+st.sheet_size)
st['source']='ERP BOM (Complete Design PDF)'; st['valid_from']='2026-12-01'; st['actual_factor']=''
st.rename(columns={'model':'model_id','thk_mm':'thk_mm'}).to_csv(f'{d}/tx_sheet_standards.csv',index=False, lineterminator='\n')
shutil.copy(X,f'{d}/TX_Component_Master_v1.xlsx')
print(len(m),len(a),len(b),len(p),len(SH),len(GP),len(st))
