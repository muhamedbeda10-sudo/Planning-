import clroot as _CLR  # D059 portable paths
import pandas as pd,openpyxl,collections,re
from openpyxl.styles import Font,PatternFill,Alignment
from openpyxl.utils import get_column_letter
A=pd.read_pickle('A.pkl');B=pd.read_pickle('B.pkl');P=pd.read_pickle('P.pkl');G=pd.read_pickle('G.pkl')
ws=openpyxl.load_workbook(_CLR.INPUTS + '/up/73f80987.xlsx',data_only=True).active
dec=collections.Counter();kva={}
for r in ws.iter_rows(min_row=2,values_only=True):
  b=r[6]
  if isinstance(b,str) and re.match(r'\d{5}E\d\dM\d\d',b.strip()):
    dec[b.strip()]+=float(r[12] or 0); kva[b.strip()]=r[7]
W48='10017E11M11 12006E18M15 12007E15M13 12007E17M15 12013E13M13 14002E13M13 14006E15M16 44002E17M14 44002E18M14 44003E19M13 44003E19M14 44008E11M11'.split()
# D073: models of the W49 weekly plan (WEEK - 49 PLAN workbook, D069) that are not in the Dec file or W48
W49='10017E12M12 12007E15M16 12012E14M14 14004E17M15 14004E21M16 40016E12M12 40018E11M11 77019E12M12 77023E13M13 78014E11M11 78020E11M11'.split()
allm=sorted(set(dec)|set(W48)|set(W49))
# D073: kVA of a model the Dec file does not list = the rating its Complete Design PDF text (txt_<m>.txt) names most often
# (W49 models only: the 3 W48 models with a blank kVA stay blank - filling them moves similar-model size borrowing, separate item)
import os
for _m in allm:
  if _m in W49 and _m not in dec and kva.get(_m) in (None,'') and os.path.exists(f'txt_{_m}.txt'):
    _c=collections.Counter(int(x) for x in re.findall(r'(\d{2,5})\s*kVA',open(f'txt_{_m}.txt',encoding='utf-8',errors='ignore').read(),re.I))
    if _c: kva[_m]=_c.most_common(1)[0][0]
G=pd.concat([G,pd.DataFrame([dict(model='14007E14M14',fb='-',assembly='All',issue='No design folder for E14M14 in E:\\Design (only E14M13 exists)',need='Complete Design PDF + DXF for 14007E14M14 (or confirm it = E14M13)',sheets_in_ERP=None)])],ignore_index=True)
# D022: a BOM is COMPLETE only if every Bodor part has its own size from a drawing; estimated parts are listed as gaps
_bp=P[P.machine.str.startswith('Bodor laser')]
_est=_bp[(_bp.L_mm.isna()&_bp.area_mm2.isna())|_bp.confidence.astype(str).str.startswith('Low')|(_bp.machine!='Bodor laser')]
def _why(r):
  c=str(r.confidence)
  if 'similar model' in c: return 'Part size not on drawing - size taken from similar model (estimate)'
  if r.machine!='Bodor laser': return 'Part size only in accessory sub-drawing - not read (estimate)'
  if 'bent from ERP' in c: return 'Bent part, no flat size on drawing - sheet share estimated'
  if r.L_mm!=r.L_mm: return 'Part size not on drawing - sheet share estimated from ERP'
  return 'Low-confidence part data ('+c+')'
G=pd.concat([G,pd.DataFrame([dict(model=r.model,fb=r.fb,assembly=r.assembly,issue=_why(r)+': '+str(r.part),need='Flat size (L x W) and thk of '+str(r.part)+' from drawing '+str(r.drawing),sheets_in_ERP=None) for _,r in _est.iterrows()])],ignore_index=True)
S=B[(B.kind=='Sheet')&(B.a3!='036')]
rows=[]
for m in allm:
  a=A[A.model==m]; s=S[S.model==m]; p=P[P.model==m]; g=G[G.model==m]
  byt=s.groupby('thk_mm').std_sheet_eq.sum()
  sets=sorted(set(a.set_group)-{'other','-','FF'})
  if not len(a): st='MISSING (no BOM)'
  elif (g.issue.str.startswith('No part')).any(): st='PARTIAL - part list missing for some assemblies'
  elif g.issue.str.startswith('Drawing has no BOM').any(): st='PARTIAL - part list from geometry (qty to verify)'
  elif len(g): st=f'PARTIAL - {len(g)} item(s) estimated/to confirm'
  else: st='COMPLETE'
  rows.append({'BOM (model)':m,'kVA':kva.get(m,''),'Dec qty':dec.get(m,0),'In W48':'Yes' if m in W48 else '','Assemblies in set':' + '.join(sets),
   'Bodor sheets/unit (BOM, 1220x2440 eq)':round(byt.sum(),2),**{f'{t:g} mm':round(v,3) for t,v in byt.items() if v>=0.001},
   'Bodor cut parts (lines)':int((p.machine=='Bodor laser').sum()),'Profile parts (Hegstar/saw)':int(p.machine.str.startswith('Hegstar').sum()),
   'Fins (fin machine)':'Yes' if (a.a3=='036').any() else '', 'Status':st,'Gaps':len(g)})
SUM=pd.DataFrame(rows)
# ---- shared components: one design code used by several BOMs
Ac=A.copy(); Ac['code']=Ac.fb.str[3:]
Ac=Ac[~Ac.code.str.match(r'.*S1\d$') & ~Ac.a3.isin(['068','136','135','128','095','030','036'])]
Gc=G.copy(); Gc['code']=Gc.fb.astype(str).str[3:]
srows=[]
for code,g in Ac.groupby('code'):
  ms=sorted(set(g.model))
  if len(ms)<2: continue
  own=re.match(r'\d{3}-(\d{5}E\d\dM\d\d)$',code)
  typ='Model drawing reused' if own else 'Standard design'
  gg=Gc[Gc.code==code]
  if not len(gg): stt='Complete'
  elif gg.issue.str.startswith('No part').any(): stt='Missing part list'
  else: stt='Geometry only (verify once)'
  per=[round(S[(S.model==mm)&(S.fb==g.fb.iloc[0])].std_sheet_eq.sum(),3) for mm in ms]
  srows.append({'Design code':code,'Assembly':g.assembly.iloc[0],'Type':typ,'Used by (BOMs)':len(ms),'BOMs':', '.join(ms),'Dec units':int(sum(dec.get(mm,0) for mm in ms)),
    'Part list':stt,'ERP sheets/unit (min-max)':f'{min(per):g}' if min(per)==max(per) else f'{min(per):g} - {max(per):g}'})
SH=pd.DataFrame(srows).sort_values(['Part list','Used by (BOMs)'],ascending=[False,False])
thkcols=sorted([c for c in SUM.columns if c.endswith(' mm')],key=lambda c:float(c.split()[0]))
SUM=SUM[[c for c in SUM.columns if not c.endswith(' mm')][:6]+thkcols+[c for c in SUM.columns if not c.endswith(' mm')][6:]]
BT=S.groupby(['model','thk_mm']).agg(sheets_per_unit=('std_sheet_eq','sum'),assemblies=('a3',lambda x:' + '.join(sorted(set(x))))).reset_index()
pc=P[P.machine=='Bodor laser'].groupby(['model','thk_mm']).agg(parts=('part','count'),pcs_per_unit=('qty_per_unit','sum')).reset_index()
BT=BT.merge(pc,on=['model','thk_mm'],how='left').round(3)
BT['note']='One nest per thickness per unit (all assemblies together)'
README=[
['Transformer Component Master (fixed per BOM) - v1  |  ماستر مكونات المحول الثابت لكل BOM'],
['Built 2026-12-01 from the official ERP BOM tree inside each model\'s "Complete Design" PDF (E:\\Design\\Design Confirmation Folder) + the BOM tables on the model drawings (DXF).'],
[''],
['RULES (Beda, 2026-12-01)'],
['1. Plan by BOM only. Nests = layout/order reference only, NOT a source of components. Material consumption report = actuals (substitutions) -> NOT a source.'],
['2. Same BOM -> same component list every time. If the BOM code (e.g. 44002E18M14) uses another model\'s tank (FB-022-44002E17M14) the master follows the BOM.'],
['3. FINS (FB-036, cold rolled coil 1.2) = dedicated fin machine, NOT Bodor. Excluded from Bodor nesting and sheet counts.'],
['4. Earthing STUD / welding studs / bolts = purchased, not cut -> excluded. Earthing LUG strip (FB-045, SS 5mm) IS cut on Bodor -> kept.'],
['5. Nesting is by THICKNESS: per unit, all Bodor parts of one thickness (any assembly) go in one nest. See sheet By_Thickness.'],
['6. Unit set (complete set) = CF 058 + TC 051 + TN 022 (+045/118/032 small parts) + CB 024 + MB 052 + AR 027, whatever exists in that BOM.'],
[''],
['SHEETS'],
['Shared_Components = one design code (standard CB/accessory or reused model drawing) used by 2+ BOMs; fix the part list once, all BOMs follow.'],
['Summary = one row per BOM: assemblies, Bodor sheets per unit by thickness (from ERP BOM), status, gap count.'],
['Structure = assemblies (FB codes) and qty per unit, as in the ERP BOM.'],
['Material_ERP = steel material per assembly from the ERP BOM (sheets as fraction of a sheet; 1500x3000 converted to 1220x2440 equivalent).'],
['Cut_Parts = every line of the drawing BOM tables with machine routing: Bodor / Hegstar-saw (angles, flat bars, channels) / Fin machine / Not cut.'],
['By_Thickness = per BOM x thickness: sheets per unit + number of Bodor parts = one nest group.'],
['Gaps = exactly what is missing per BOM (drawing BOM table / design files) for Beda to supply.'],
[''],
['CONFIDENCE'],
['High = ERP BOM or drawing BOM table.  Medium = ERP line for small std parts (earthing lug, pipe cover).  Low = DXF geometry only (no BOM table on drawing; qty taken from old nests -> verify).'],
['Sheet counts per thickness are 100% from the ERP BOM for all BOMs listed (even when the part list has gaps), so planning by BOM can use them now.'],
[''],
['HOW TO UPDATE: new BOM -> take its Complete Design PDF + DXF, re-run the build (code in project files: part_master/component_master/). Never edit components from nests or actual consumption.'],
]
out=_CLR.INPUTS + '/part_master/component_master/TX_Component_Master_v1.xlsx'
import os; os.makedirs(os.path.dirname(out),exist_ok=True)
Acols=A[~A.fb.str.contains(r'S1\d$')].rename(columns={'fb':'FB code','a3':'Code','set_group':'Set group','qty_per_unit':'Qty/unit','erp_desc':'ERP description','assembly':'Assembly','model':'BOM (model)'}).drop(columns=['sheetmetal_sub'])
Bc=B.rename(columns={'model':'BOM (model)'}).round(4)
Pc=P.rename(columns={'model':'BOM (model)'}).copy()
Pc=Pc[['BOM (model)','set_group','fb','assembly','part','size_text','thk_mm','L_mm','W_mm','material','qty_per_assy','qty_per_unit','kind','machine','in_cut_set','source','drawing','confidence']]
with pd.ExcelWriter(out,engine='openpyxl') as xw:
  pd.DataFrame(README).to_excel(xw,sheet_name='README',index=False,header=False)
  SUM.to_excel(xw,sheet_name='Summary',index=False)
  Acols.to_excel(xw,sheet_name='Structure',index=False)
  Bc.to_excel(xw,sheet_name='Material_ERP',index=False)
  Pc.to_excel(xw,sheet_name='Cut_Parts',index=False)
  BT.rename(columns={'model':'BOM (model)'}).to_excel(xw,sheet_name='By_Thickness',index=False)
  G.rename(columns={'model':'BOM (model)'}).to_excel(xw,sheet_name='Gaps',index=False)
  SH.to_excel(xw,sheet_name='Shared_Components',index=False)
wb=openpyxl.load_workbook(out)
hdr=PatternFill('solid',fgColor='1F4E78');fill={'COMPLETE':'C6EFCE','PARTIAL':'FFEB9C','MISSING':'FFC7CE'}
for ws in wb:
  if ws.title=='README':
    ws['A1'].font=Font(bold=True,size=14); ws.column_dimensions['A'].width=150
    for r in (4,12,20): ws.cell(r,1).font=Font(bold=True)
    continue
  for c in ws[1]: c.font=Font(bold=True,color='FFFFFF'); c.fill=hdr; c.alignment=Alignment(wrap_text=True,vertical='top')
  ws.freeze_panes='B2'; ws.auto_filter.ref=ws.dimensions
  for i,col in enumerate(ws.iter_cols(min_row=1,max_row=min(ws.max_row,200)),1):
    w=max(len(str(c.value or '')) for c in col); ws.column_dimensions[get_column_letter(i)].width=min(max(9,w+2),45)
  if ws.title=='Summary':
    sc=[c.value for c in ws[1]].index('Status')+1
    for r in range(2,ws.max_row+1):
      v=str(ws.cell(r,sc).value); f=fill[v.split()[0]]
      ws.cell(r,sc).fill=PatternFill('solid',fgColor=f)
wb.save(out)
SUM.to_csv(out.replace('.xlsx','_summary.csv'),index=False, lineterminator='\n'); P.to_csv(out.replace('TX_Component_Master_v1.xlsx','cut_parts.csv'),index=False, lineterminator='\n'); G.to_csv(out.replace('TX_Component_Master_v1.xlsx','gaps.csv'),index=False, lineterminator='\n')
print(SUM[['BOM (model)','Dec qty','Assemblies in set','Bodor sheets/unit (BOM, 1220x2440 eq)','Status','Gaps']].to_string())
print(SUM.Status.str.split().str[0].value_counts(), SUM.groupby(SUM.Status.str.split().str[0])['Dec qty'].sum())
