import re,glob,json,collections
import pandas as pd
from erp import parse
ASM={'058':'CF Core Frame','022':'TN Tank','051':'TC Top Cover','024':'CB Cable Box','052':'MB Mono/Link Box','036':'FF Fins (corrugated)','045':'Earthing Lug (strip)','118':'LV Bushing Plate/Flange','032':'Pipe Connection','027':'AR Arrester Bracket','137':'Trunk','035':'Conservator','046':'Marshalling Box','049':'Support Plate','040':'Flange','037':'Cover','136':'Accessories (CC-ACC)','029':'Base/Wheel','068':'Link Busbar','067':'Busbar','059':'Enclosure (dry type)'}
SET={'059':'EN','058':'CF','051':'TC','022':'TN','024':'CB','052':'MB','027':'AR','045':'TN','118':'TN','032':'TN','137':'CB'}
STEEL=re.compile(r'^(C-SHR|C-SGI|T-SSS|C-SSS|C-SAB|C-SFB|C-SPR|C-UPN|C-SCH|T-CRC|C-SPI|C-SRT|C-SSQ|C-SCR|C-SAL|C-SPL)')
def thk_of(code,desc):
  m=re.search(r'(?:SHR|SGI|SSS)-(\d+(?:\.\d+)?)',code) or re.search(r'(\d+(?:\.\d+)?)\s*mm',desc) or re.search(r'(\d+(?:\.\d+)?)X1220',code.upper())
  if m:
    v=float(m.group(1)); return v/10 if code.startswith('C-SHR') and v>=10 and len(m.group(1))==3 and v<100 and False else v
  m=re.search(r'(\d+(?:\.\d+)?)[xX]1220',desc) or re.search(r'1220x2440x(\d+(?:\.\d+)?)',desc)
  return float(m.group(1)) if m else None
def mat_kind(code):
  if code.startswith(('C-SHR','C-SGI','T-SSS','C-SSS')): return 'Sheet','Bodor laser'
  if code.startswith('T-CRC'): return 'Coil (fins)','Fin machine (not Bodor)'
  if code.startswith(('C-SAB','C-UPN','C-SCH')): return 'Angle/Channel','Hegstar / saw'
  if code.startswith('C-SFB'): return 'Flat bar','Hegstar / saw'
  if code.startswith(('C-SPR','C-SPI')): return 'Rod/Pipe','Saw / manual'
  return 'Other steel','Check'
models=sorted(re.search(r'txt_(.*)\.txt',f).group(1) for f in glob.glob('txt_*.txt'))
A=[];B=[]
for m in models:
  for a in parse(f'txt_{m}.txt'):
    code=a['code'][3:]; a3=a['a3']; sm=code.endswith(('S11','S12','S13','S14')) and not re.search(r'\d{5}E\d\d',code)
    A.append(dict(model=m,fb=a['code'],a3=a3,assembly=ASM.get(a3,a3),set_group=SET.get(a3,'-' if a3=='036' else 'other'),qty_per_unit=a['qty'],erp_desc=a['desc'][:80],sheetmetal_sub=sm))
    for c,d,q,u in a['mat']:
      isheet=bool(re.search(r'sheet',d,re.I)) and not re.search(r'board|paper|wood|lamin|rubber|cork|bakelite|poly|insul',d,re.I)
      if not (STEEL.match(c) or isheet or re.search(r'Angle Bar|Flat Bar|Channel|Round Rod|Cold Rolled Coil',d,re.I)): continue
      k,mach=mat_kind(c)
      if isheet: k,mach='Sheet','Bodor laser'
      elif re.search(r'Cold Rolled Coil',d,re.I): k,mach='Coil (fins)','Fin machine (not Bodor)'
      t=None
      if k=='Sheet':
        mm=re.search(r'(\d+(?:\.\d+)?)\s*mm',d) or re.search(r'x(\d+(?:\.\d+)?)mm',d)
        mm2=re.search(r'-(\d{3})$',c) or re.search(r'-(\d+(?:\.\d+)?)MM',c.upper()) or re.search(r'-(\d+(?:\.\d+)?)X1220',c.upper())
        t=float(mm2.group(1)) if mm2 else (float(mm.group(1)) if mm else None)
        if t and t>=100: t=None
        if t is None:
          mm3=re.search(r'(\d+(?:\.\d+)?)\s*mm',d) or re.search(r'(\d+(?:\.\d+)?)\s*[xX]\s*1220',d)
          t=float(mm3.group(1)) if mm3 else None
      sz=re.search(r'(\d{3,4})\s*[xX]\s*(\d{3,4})',d); size=f"{sz.group(1)}x{sz.group(2)}" if sz else ('1500x3000' if re.search(r'1\.50?\s*x\s*3\s*MTR',d,re.I) else '')
      eq=(int(sz.group(1))*int(sz.group(2)))/(1220*2440) if sz and k=='Sheet' else (1500*3000/(1220*2440) if re.search(r'1\.50?\s*x\s*3\s*MTR',d,re.I) else 1.0)
      B.append(dict(model=m,fb=a['code'],a3=a3,assembly=ASM.get(a3,a3),material=c,material_desc=d,kind=k,thk_mm=t,qty_per_assy=q,uom=u,qty_per_unit=(q or 0)*(a['qty'] or 1),sheet_size=size,std_sheet_eq=round(((q or 0)/(1.22*2.44*(t or 1)*7.85) if (u or '').upper().startswith('KG') and k=='Sheet' else (q or 0)*eq)*(a['qty'] or 1),4),machine=mach))
A=pd.DataFrame(A);B=pd.DataFrame(B)
A.to_pickle('A.pkl');B.to_pickle('B.pkl')
print(len(A),len(B)); print(B[B.kind=='Sheet'].groupby('thk_mm').size())
print(B[B.kind=='Sheet'].material.unique())
