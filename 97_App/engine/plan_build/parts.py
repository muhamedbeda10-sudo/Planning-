import os
import clroot as _CLR  # D059 portable paths
import re,pandas as pd,numpy as np
def _xe_need(m,code):
  # D073: the dry-type enclosure drawing (Complete Design PDF) lists its sub-assembly drawings 40x-XE-nnnnn; none is in E:\Design
  if code[:3]!='059': return 'Drawing / BOM table for '+code
  xe=[]
  for f in ('txtp_'+m+'.txt','txt_'+m+'.txt'):
    if os.path.exists(f):
      for x in re.findall(r'40[0-2]-\d\d-XE-\d{5}',open(f,encoding='utf-8',errors='ignore').read()):
        if x not in xe: xe.append(x)
  return ('Enclosure sub-assembly drawings with part list (not in E:\\Design): '+', '.join(sorted(xe))) if xe else 'Drawing / BOM table for '+code
A=pd.read_pickle('A.pkl');B=pd.read_pickle('B.pkl')
d=pd.read_pickle(_CLR.INPUTS + '/bom.pkl')
d['mr']=d['الموديل'].apply(lambda x: str(int(x)) if x==x else '')+d['الإصدار'].fillna('').astype(str)
d['a3']=d['التجميعة'].astype(str).str[:3]
d['file']=d['ملف الرسمة'].astype(str)
# D073: a drawing whose title names the tank / top plate belongs to that assembly even when its file-name prefix says otherwise
# (40018E11M11: the tank and top-plate DXFs carry the 058- prefix). Only prefixed files are retagged; no other model changes.
d['a3']=['022' if re.match(r'\d{3}-',f) and re.search(r'tank_?single|tank_assembly|tank assembly',f,re.I) else '051' if re.match(r'\d{3}-',f) and re.search(r'top_?plate',f,re.I) else a for f,a in zip(d.file,d.a3)]
pm=pd.read_csv(_CLR.INPUTS + '/part_master/tx_cut_parts.csv')
pm['mr']=pm.model.astype(str)+pm.rev.astype(str); pm['a3']=pm.assy.astype(str).str[:3]
NOTCUT=re.compile(r'stud|bolt|\bnut\b|washer|screw|rivet',re.I)
PURCH=re.compile(r'bakelite|insulat|copper|press ?board|gasket|valve|socket|thermometer|indicator|grommet|cork|rubber|plug|wheel|bushing(?! *(plate|flange))|tap ?changer|breather|relay|gauge|label|name ?plate|rating plate(?! support)|cap\b|terminal box|cable gland',re.I)
FIN=re.compile(r'cooling fin|corrugat|^fins?\b(?!.*(pocket|support|stiffener|rod|cover|frame|filler|side wall))|fin wall',re.I)
def nums(s): return [float(x) for x in re.findall(r'\d+(?:\.\d+)?',s)]
def classify(desc,size,flatbars):
  size=re.sub(r'^\s*\d+(?:\.\d+)?\s+(?=\d+(?:\.\d+)?\s*(?:th|thk)?\s*[xX])','',size or '')
  ds=f'{desc} {size}'
  if FIN.search(desc) : return 'Fins','Fin machine (not Bodor)',None,None,None
  if re.search(r'\d\s*x\s*1(?:\.\d+)?\s*x\s*\d+\s*x\s*\d+\s*@\s*\d+',size or ''): return 'Fins','Fin machine (not Bodor)',None,None,None   # D073 fin panel spec <fins>x<thk>x<depth>x<length>@<pitch> (14004 'Short Side Fin -Left')
  if NOTCUT.search(desc) or re.match(r'^\s*M\d',size or ''): return 'Bolt/stud','Not cut (bolt/stud)',None,None,None
  if not size or size=='nan' or not re.search(r'\d',size): 
    return ('Purchased','Purchased / not cut',None,None,None) if PURCH.search(desc) else ('No size','Sub-assy / no size in BOM',None,None,None)
  if PURCH.search(desc) and not (re.search(r'bracket|support|stiffener|cover plate',desc,re.I) and len(nums(size))==3): return 'Purchased','Purchased / not cut',None,None,None
  if re.search(r'Ø|dia|rod|\bn\d|threaded',ds,re.I): return 'Rod','Saw / manual',None,None,None
  if re.search(r'pipe|tube',desc,re.I): return 'Pipe','Saw / Hegstar',None,None,None
  n=nums(size)
  if len(n)==3 and not re.search(r'UPN|L\s*\d+\s*x',size,re.I):
    t,a,b=n
    if 'th' not in size.lower() and t>a: t,a=a,t
    if re.search(r'channel|angle',desc,re.I) and min(a,b)<=120 and t>3: return ('Channel' if 'channel' in desc.lower() else 'Angle'),'Hegstar / saw',t,max(a,b),min(a,b)
  if re.search(r'UPN',ds,re.I) or (re.search(r'channel',ds,re.I) and len(n)!=3): return 'Channel','Hegstar / saw',None,None,None
  if (re.search(r'angle',ds,re.I) and len(n)!=3) or len(n)>=4: return 'Angle','Hegstar / saw',(n[0] if n else None),None,None
  if len(n)==3:
    t,a,b=n
    if 'th' not in size.lower() and t>a: t,a=a,t
    if t>25 or t<=0: return 'Check','Check',t,max(a,b),min(a,b)
    L,W=max(a,b),min(a,b)
    if W<=120 and any(abs(W-fw)<1 and abs(t-ft)<.6 for fw,ft in flatbars): return 'Flat bar','Hegstar / saw',t,L,W
    return 'Sheet part','Bodor laser',t,L,W
  if len(n)==1 and n[0]<=3 and re.search(r'\bfins?\b',desc,re.I) and not re.search(r'filler|pocket|support|cover|rod|stiffener',desc,re.I): return 'Fins','Fin machine (not Bodor)',None,None,None
  if len(n)==1 or re.search(r'thk\.?$',size,re.I): return 'No size','Sub-assy / no size in BOM',None,None,None
  return 'Check','Check',None,None,None
import json
CFT=json.load(open('cf_titles.json'))
# standard drawings whose PDF has a parts list without sizes (area from weight: kg / (t*7.85e-6))
STDP={'024-00022D13':[('Cover plate',3,13.28,1),('Back plate',3,8.52,1),('Top plate',3,7.40,1),('Side plate right',3,6.74,1),('Side plate left',3,6.75,1),('Gland plate (A&B)',3,5.34,1),('Lifting lug',6,0.11,1)]}
STDQ=[(r'(hv/lv|lv/hv).*upper',2),(r'(hv/lv|lv/hv).*lower',2),(r'^(hv|lv) .*upper',1),(r'base foot',2),(r'core clamp bridge',2),(r'upper supporting rod angle',4)]
def cf_rows(m,a,ref,q,sheet):
  out=[]
  thk=sheet.groupby('thk_mm').std_sheet_eq.sum().idxmax() if len(sheet) else None
  for p in CFT.get(ref,[]):
    n=p['name']; nl=n.lower()
    if re.search(r'bakelite|winding|block|unbend',nl): continue
    qa=p['qty']; conf='High (name+qty on drawing)'
    if qa is None:
      qa=next((v for pat,v in STDQ if re.search(pat,nl)),None); conf='Medium (qty = standard, verify)' if qa else 'Low (qty not on drawing)'
    isang=bool(re.search(r'angle',nl)) and not re.search(r'rib',nl)
    out.append(dict(model=m,set_group=a.set_group,fb=a.fb,assembly=a.assembly,part=n,thk_mm=None if isang else thk,material='HR (per ERP)',qty_per_assy=qa,qty_per_unit=(qa or 0)*q if qa else None,kind='Angle' if isang else 'Sheet part',machine='Hegstar / saw' if isang else 'Bodor laser',in_cut_set='Yes (profile)' if isang else 'Yes',source='058 drawing labels (no BOM table); thk = main ERP thickness, size from DXF',drawing='058-'+ref,confidence=conf))
  return out
rows=[];gaps=[]
import json
TX=json.load(open('tank_extra.json'))
CFP=json.load(open('cf_pdf.json'))
# std accessory sizes (thk,L,W) from accessories library geometry (tx_cut_parts) / drawing tables
exec(open('cb_parts.py').read())
NID=pd.read_csv(_CLR.INPUTS + '/nesting/part_identification.csv')
ACC={'049-00013':(3,265,120),'049-00010':(3,200,125),'049-00011':(3,250,200),'049-00001':(3,100,50),'049-00012':(3,265,134),'045-00003':(10,100,100),'045-00007':(16,174,180)}
for m,g in A.groupby('model'):
  bm=B[B.model==m]
  for _,a in g.iterrows():
    fb=a.fb; code=fb[3:]; a3=a.a3; q=a.qty_per_unit or 1
    if re.search(r'S1\d$',code): continue
    ms=bm[bm.fb.isin([fb,fb[:-3]+'S'+fb[-2:]]) | (bm.fb.str.match(re.escape(fb[:-3])+r'S\d\d$') & ~bm.fb.isin([fb[:-3]+'S'+fb[-2:]]) & (fb[:-3]+'S'+fb[-2:] not in set(bm.fb)))]
    sheet=ms[ms.kind=='Sheet']
    fl=[]
    for mt in ms[ms.kind=='Flat bar'].material:
      x=nums(mt); 
      if len(x)>=2: fl.append((x[0],x[1])) ; fl.append((x[1],x[0]))
    if a3 in ('068','136','135','128','095','030'): continue
    if a3=='036':
      for _,r in ms.iterrows(): rows.append(dict(model=m,set_group='FF',fb=fb,assembly=a.assembly,part=('Fins (corrugated) - '+r.material_desc) if r.kind!='Rod/Pipe' else 'Fin supporting rod '+r.material_desc,thk_mm=1.2 if r.kind!='Rod/Pipe' else None,L_mm=None,W_mm=None,qty_per_assy=r.qty_per_assy,uom=r.uom,qty_per_unit=r.qty_per_unit,kind=r.kind,machine=r.machine,in_cut_set='No - separate fin line' if r.kind!='Rod/Pipe' else 'No',source='ERP BOM',drawing=fb,confidence='High'))
      continue
    m5=re.match(r'\d{3}-(\d{5}E\d\dM\d\d)$',code)
    src=None
    cfp_union=False
    if m5:
      ref=m5.group(1); s=d[(d.mr==ref)&(d.a3==a3)]
      if len(s):
        src=('Drawing BOM table',s)
        # D073: a 058 DXF table that misses the core-assembly-table rows of the Complete Design PDF (40015, 600xx: only lug / core /
        # busbar rows) gets the PDF rows whose name it does not have; each row keeps its own source
        if a3=='058' and a3+'-'+ref in CFP:
          _h={re.sub(r'[^a-z]','',str(x).lower()) for x in s['الوصف']}
          _x=[r for r in CFP[a3+'-'+ref] if re.sub(r'[^a-z]','',r['desc'].lower()) not in _h]
          if _x:
            src=('Drawing BOM table',pd.concat([s,pd.DataFrame([{'الوصف':r['desc'],'المقاس':r['size'],'العدد/وحدة':r['qty'],'رقم رسمة فرعية':'','الخامة':r['material'],'ملف الرسمة':r['drawing'],'_src':'Drawing BOM table (Complete Design PDF, core assembly table; not in the DXF table)'} for r in _x])],ignore_index=True)); cfp_union=True
      elif a3+'-'+ref in CFP:
        src=('Drawing BOM table (Complete Design PDF, core assembly table)',pd.DataFrame([{'الوصف':r['desc'],'المقاس':r['size'],'العدد/وحدة':r['qty'],'رقم رسمة فرعية':'','الخامة':r['material'],'ملف الرسمة':r['drawing']} for r in CFP[a3+'-'+ref]]))
      elif a3+'-'+ref in TX:
        src=('Drawing BOM table (Complete Design PDF)',pd.DataFrame([{'الوصف':r['desc'],'المقاس':r['size'],'العدد/وحدة':r['qty'],'رقم رسمة فرعية':r['drawing'],'الخامة':r['material'],'ملف الرسمة':a3+'-'+ref} for r in TX[a3+'-'+ref]]))
    else:
      s=d[(d['المصدر']=='Accessories')&(d.file.str.startswith(code[:12]))]
      if len(s): src=('Accessory drawing BOM table',s)
      # D073 / PG11: the std trunk FB (ERP 'TRUNK_XMR_STD_MATERIAL...', 052-00004M12 / 137-00004M12) has no std drawing; the model's own
      # trunk drawings (center box + HV / LV cable box extension, file <024|052|137>-<model>D1x) are used when no other FB of the model owns them
      elif str(a.erp_desc).upper().startswith('TRUNK'):
        own={x[3:6] for x in g.fb if re.search(r'\d{5}E\d\dM\d\d$',x)}
        s=d[(d.mr==m)&d.a3.isin(['024','052','137'])&~d.a3.isin(own)&(d.file.str[4:13]==m[:8]+'D')]
        if len(s): src=('Model trunk drawing BOM table (DXF, linked by model number - PG11)',s)
    got=0
    if src:
      seen={}; trunk=src[0].startswith('Model trunk')
      for _,r in src[1].iterrows():
        desc=str(r['الوصف']).strip(); size=str(r['المقاس']).strip()
        key=(desc.lower(),size.lower())
        if key in seen:
          # D073 / PG11: the same part on more trunk drawings (HV + LV cable box extension, center box) counts on each drawing:
          # ONE row per part, qty = sum over the drawings, drawing = the files joined (a plan row is unique per part)
          i_,files_=seen[key]; f_=str(r['ملف الرسمة'])
          if trunk and i_ is not None and f_ not in files_:
            q_=pd.to_numeric(r['العدد/وحدة'],errors='coerce'); q_=1 if q_!=q_ else q_
            x_=rows[i_]; x_['qty_per_assy']+=q_; x_['qty_per_unit']=x_['qty_per_assy']*q; x_['drawing']+=' + '+f_; files_.add(f_)
          continue
        seen[key]=(None,{str(r['ملف الرسمة'])})
        k,mach,t,L,W=classify(desc,size,fl)
        qa=pd.to_numeric(r['العدد/وحدة'],errors='coerce'); qa=1 if qa!=qa else qa
        sub=r['رقم رسمة فرعية'] if isinstance(r['رقم رسمة فرعية'],str) else ''
        if k=='No size' and sub:
          if re.match(r'0(45|49|27|118)',sub) and not re.search(r'terminal|earthing',desc,re.I):
            acc=ACC.get(sub[:9])
            if acc:
              t,L,W=acc[0],acc[1],acc[2]; k,mach='Sheet part','Bodor laser'; size=f"{t:g}thx{L:g}x{W:g} (std accessory {sub})"
            else:
              k,mach='Accessory sub-drawing','Bodor laser (size in accessory drawing '+sub+')'
          else: k,mach='Sub-drawing ref','Own FB line / accessory '+sub
        if desc.lower()=='nan': continue
        seen[key]=(len(rows),seen[key][1])
        rows.append(dict(model=m,set_group=a.set_group,fb=fb,assembly=a.assembly,part=desc,size_text=size,thk_mm=t,L_mm=L,W_mm=W,material=str(r['الخامة']),qty_per_assy=qa,qty_per_unit=qa*q,kind=k,machine=mach,in_cut_set='Yes' if mach=='Bodor laser' else 'Yes (size TBD)' if mach.startswith('Bodor laser (') else ('Yes (profile)' if 'Hegstar' in mach else 'No'),source=(r['_src'] if isinstance(r.get('_src'),str) else src[0]),drawing=str(r['ملف الرسمة']),confidence='High' if src[0].startswith('Drawing') or src[0].startswith('Accessory') else 'Medium'))
        got+= mach=='Bodor laser'
    if a3=='058' and m5 and src and ('core assembly' in src[0] or cfp_union) and m5.group(1) in CFT:
      have={re.sub(r'[^a-z]','',x['part'].lower()) for x in rows if x['model']==m and x['fb']==fb}
      for x in cf_rows(m,a,m5.group(1),q,sheet):
        k_=re.sub(r'[^a-z]','',x['part'].lower())
        if any(k_ in h or h in k_ for h in have) or re.search(r'pressing beam (upper|lower)$|base foot|clamp bridge',x['part'].lower()): continue
        x['source']='058 drawing label (not in core assembly table); size not on drawing'; rows.append(x)
    if a3 in ('045','032') and len(sheet):
      rows[:]=[x for x in rows if not (x['model']==m and x['fb']==fb)]
      for _,r in sheet.iterrows():
        rows.append(dict(model=m,set_group=a.set_group,fb=fb,assembly=a.assembly,part=('Earthing lug strip (cut)' if a3=='045' else 'Pipe connection cover plate'),thk_mm=r.thk_mm,material=r.material_desc,qty_per_assy=1,qty_per_unit=q,kind='Sheet part',machine='Bodor laser',in_cut_set='Yes',source='ERP BOM (small std part); area from ERP sheet qty x 0.85',drawing=code,confidence='Medium',area_mm2=r.std_sheet_eq*1220*2440*0.85/(r.qty_per_unit/r.qty_per_assy if r.qty_per_assy else 1)))
      continue
    if a3=='058' and m5 and got==0 and m5.group(1) in CFT and len(CFT[m5.group(1)]):
      rows.extend(cf_rows(m,a,m5.group(1),q,sheet)); continue
    if got==0 and code[:12] in CBP:
      for nm_,t,mt,L,Wd,qn,mach,conf,note in CBP[code[:12]]:
        nn=0
        if L:
          Lx,Wx=max(L,Wd),min(L,Wd); nn=int((((NID.L-Lx).abs()<=3)&((NID.W-Wx).abs()<=3)).sum())
        src=('Std drawing DXF: '+note if code.startswith('118') else 'Std CB drawing DXF: detail label + qty, flat view size ('+note+')')+(f'; same size found in {nn} old nests' if nn else '')
        if nn and conf=='Medium': conf='High'
        rows.append(dict(model=m,set_group=a.set_group,fb=fb,assembly=a.assembly,part=nm_,size_text=(f'{t:g}thx{max(L,Wd):g}x{min(L,Wd):g}' if L else 'Ø8 rod'),thk_mm=(float(t) if t else None),L_mm=(max(L,Wd) if L else None),W_mm=(min(L,Wd) if L else None),material=mt,qty_per_assy=qn,qty_per_unit=qn*q,kind=('Sheet part' if mach=='Bodor laser' else 'Rod'),machine=mach,in_cut_set=('Yes' if mach=='Bodor laser' else 'No'),source=src,drawing=code[:12],confidence=conf))
        if 'Alumin' in note and 'ERP has no Alu' in note and nm_=='Gland plate 1':
          gaps.append(dict(model=m,fb=fb,assembly=a.assembly,issue='Material conflict: drawing says gland plates Aluminium 4mm, ERP BOM has MS 3mm only (planned as MS 3mm per BOM)',need='Confirm gland plate material for '+code[:12],sheets_in_ERP=round(sheet.std_sheet_eq.sum(),3)))
      continue
    if got==0 and code in STDP:
      for nm_,t,kg,qn in STDP[code]:
        rows.append(dict(model=m,set_group=a.set_group,fb=fb,assembly=a.assembly,part=nm_,size_text=f'{t}thk, {kg} kg',thk_mm=float(t),material='M.S',qty_per_assy=qn,qty_per_unit=qn*q,kind='Sheet part',machine='Bodor laser',in_cut_set='Yes',source='Standard drawing parts list (PDF); size from weight',drawing=code,confidence='Medium',area_mm2=kg/(t*7.85e-6)))
      continue
    if got==0 and len(sheet):
      # fallback: geometry parts identified from the same drawing (qty from nests) -> medium/low
      ref=m5.group(1) if m5 else None
      if ref: s=pm[(pm.mr==ref)&(pm.a3==a3)&pm.source.str.contains('geometry|BOM|label',na=False)]
      else: s=pm[pm.drawing.astype(str).str.startswith(code[:12])]
      s=s.drop_duplicates(['part_name','thk_mm','L_mm','W_mm'])
      if a3=='045' and not len(s):
        for _,r in sheet.iterrows():
          rows.append(dict(model=m,set_group=a.set_group,fb=fb,assembly=a.assembly,part='Earthing lug strip (cut)',thk_mm=r.thk_mm,material=r.material_desc,qty_per_assy=1,qty_per_unit=q,kind='Sheet part',machine='Bodor laser',in_cut_set='Yes',source='ERP BOM (no drawing table)',drawing=code,confidence='Medium'))
        got=1
      elif len(s):
        for _,r in s.iterrows():
          rows.append(dict(model=m,set_group=a.set_group,fb=fb,assembly=a.assembly,part=str(r.part_name),thk_mm=r.thk_mm,L_mm=r.L_mm,W_mm=r.W_mm,material=r.material,qty_per_assy=r.qty_per_unit,qty_per_unit=(r.qty_per_unit if r.qty_per_unit==r.qty_per_unit else 1)*q,kind='Sheet part',machine='Bodor laser',in_cut_set='Yes',source='Drawing geometry (no BOM table) - qty from nest, verify',drawing=str(r.drawing),confidence='Low'))
        gaps.append(dict(model=m,fb=fb,assembly=a.assembly,issue='Drawing has no BOM table - part list from DXF geometry, quantities from old nests',need='BOM table (part, thk x size, qty) for '+code,sheets_in_ERP=round(sheet.std_sheet_eq.sum(),3)))
        got=1
      else:
        gaps.append(dict(model=m,fb=fb,assembly=a.assembly,issue='No part list found (no drawing BOM table, no DXF geometry)',need=_xe_need(m,code),sheets_in_ERP=round(sheet.std_sheet_eq.sum(),3)))
    elif got==0 and a3=='059':
      gaps.append(dict(model=m,fb=fb,assembly=a.assembly,issue='No part list found and no sheet line in the ERP BOM of the enclosure',need=_xe_need(m,code)+'; ERP BOM sheet lines of '+code,sheets_in_ERP=0.0))
P=pd.DataFrame(rows);G=pd.DataFrame(gaps)
# --- name cleanup + de-duplication of drawing labels (review W48 v2, item E) ---
_FIX=[(r'\bCahnger\b','Changer'),(r'\bSu\s+pport\b','Support'),(r'\bHuck\b','Hook'),(r'\bLifiting\b','Lifting'),(r'\bCuation\b','Caution'),(r'\bBirdge\b','Bridge'),(r'SupportingRod','Supporting Rod'),(r'\bTap\s+Changer\b','Tapchanger')]
def _clean(p):
  p=str(p)
  p=re.sub(r'^\s*\(\d+(?:\s*,\s*\d+)*\)\s*','',p)                      # "(4,5)Core ..." drawing item refs
  p=re.sub(r'\s*\((?:\d+\s*PCs?\b|1\s*PC\b)[^)]*\)','',p,flags=re.I)     # "(2 PCs)" "(1 PC Right 1 PC Left)"
  p=re.sub(r'\s+\d*\s*PCs?\.?\s*$','',p,flags=re.I)                       # trailing "  PCs"
  for a,b in _FIX: p=re.sub(a,b,p,flags=re.I)
  return re.sub(r'\s+',' ',p).strip()
P['part']=P.part.map(_clean)
def _dk(x): return re.sub(r'\s+',' ',re.sub(r'[^a-z0-9/& ]','',str(x).lower()).replace('lv/hv','hv/lv')).strip()
_drop=[]
_lab=P.source.astype(str).str.contains('label',na=False)
for (m_,fb_),g_ in P[_lab].groupby(['model','fb']):
  keys={}
  for i,r in g_.iterrows(): keys.setdefault(_dk(r.part),[]).append(i)
  for k,ix in keys.items():
    if len(ix)>1:      # same part labelled twice on the drawing -> one row, qty = max label qty
      keep=max(ix,key=lambda i:(P.at[i,'L_mm']==P.at[i,'L_mm'],P.at[i,'qty_per_unit']))
      P.at[keep,'qty_per_unit']=max(P.loc[ix,'qty_per_unit']); P.at[keep,'qty_per_assy']=max(P.loc[ix,'qty_per_assy'])
      _drop+=[i for i in ix if i!=keep]
  for k,ix in keys.items():   # combined "HV/LV X" label when separate "HV X" and "LV X" rows exist
    if 'hv/lv ' in k:
      a_=k.replace('hv/lv ','hv ',1); b_=k.replace('hv/lv ','lv ',1)
      if a_ in keys and b_ in keys: _drop+=ix
P=P.drop(index=sorted(set(_drop))).reset_index(drop=True)
# profile parts with no size (D020): section from the ERP profile line of the same FB; if the FB has no profile
# material in ERP the part is bent from sheet -> Bodor, on the main ERP sheet thickness of that FB.
_secre=re.compile(r'(\d+)\s*[xX]\s*(\d+)\s*[xX]\s*(\d+)')
for i,r in P[P.machine.isin(['Hegstar / saw','Saw / Hegstar'])&P.kind.isin(['Angle','Channel'])].iterrows():
  st=str(r.size_text) if r.size_text==r.size_text else ''
  bm=B[(B.model==r.model)&(B.fb.str[:12]==r.fb[:12])]
  if r.L_mm==r.L_mm and r.W_mm==r.W_mm and r.L_mm and r.thk_mm==r.thk_mm:
    # flat (developed) size on the drawing + no profile in ERP + ERP sheet of the same thk -> bent from sheet on Bodor
    if not (bm.kind=='Angle/Channel').any() and ((bm.kind=='Sheet')&((bm.thk_mm-r.thk_mm).abs()<0.01)).any():
      P.loc[i,['machine','kind','in_cut_set']]=['Bodor laser','Sheet part','Yes']
      P.loc[i,'source']=str(r.source)+'; flat size on drawing, no profile in ERP -> bent from sheet (Bodor)'
    continue
  if len(re.findall(r'\d+(?:\.\d+)?',re.sub(r'^\s*\d+\.\d+\s+','',st)))>=2: continue
  pr=bm[bm.kind=='Angle/Channel']
  if len(pr):
    used={_secre.search(str(x)).groups() for x in P[(P.model==r.model)&(P.fb==r.fb)&P.size_text.notna()].size_text if _secre.search(str(x))}
    cand=[x for x in pr.material_desc if _secre.search(x) and tuple(sorted(_secre.search(x).groups()))  not in {tuple(sorted(u)) for u in used}] or list(pr.material_desc)
    sec=_secre.search(cand[0]); sec_txt=f"L{sec.group(1)}x{sec.group(2)}x{sec.group(3)}" if sec else cand[0]
    kg=re.match(r'^\s*(\d+\.\d+)',st)
    P.loc[i,'size_text']=sec_txt+(f' ({kg.group(1)} kg)' if kg else '')+' - section per ERP, length per drawing'
    P.loc[i,'confidence']='Low (section from ERP)'
  else:
    sh=bm[bm.kind=='Sheet'].sort_values('std_sheet_eq',ascending=False)
    if not len(sh): continue
    P.loc[i,['machine','kind','in_cut_set','thk_mm']]=['Bodor laser','Sheet part','Yes',float(sh.thk_mm.iloc[0])]
    P.loc[i,'source']=str(r.source)+'; no profile in ERP for this assembly -> bent from sheet (Bodor)'
    P.loc[i,'confidence']='Low (bent from ERP sheet, no size)'
# same plate listed on the model drawing and on its accessory sub-drawing (own ERP line) -> keep the accessory row
_bd=P[P.machine.str.startswith('Bodor laser')&P.L_mm.notna()]
_dd=[]
for (m_,sg_),g_ in _bd.groupby(['model','set_group']):
  acc=g_[~g_.fb.str.contains(m_[:5])]; own=g_[g_.fb.str.contains(m_[:5])]
  for i,r in own.iterrows():
    hit=acc[((acc.thk_mm-r.thk_mm).abs()<0.01)&(((acc.L_mm-r.L_mm).abs()<=1)&((acc.W_mm-r.W_mm).abs()<=1)|((acc.L_mm-r.W_mm).abs()<=1)&((acc.W_mm-r.L_mm).abs()<=1))]
    if len(hit): _dd.append(i)
P=P.drop(index=_dd).reset_index(drop=True)
def _nk(x): 
  x=re.sub(r'[^a-z/ ]','',str(x).lower()); x=x.replace('lv/hv','hv/lv').replace('birdge','bridge').replace(' assembly','')
  return re.sub(r'\s+',' ',x).strip()
KVA={}
try:
  _m=pd.read_csv(_CLR.CL + '/10_TX_Library/tx_models.csv'); KVA=dict(zip(_m.model_id,_m.kva))
except Exception: pass
T=P[(P.fb.str[3:6]=='058')&P.source.str.contains('core assembly table',na=False)&P.L_mm.notna()].copy(); T['nk']=T.part.map(_nk)
for i,r in P[(P.fb.str[3:6]=='058')&P.L_mm.isna()&(P.machine=='Bodor laser')].iterrows():
  c=T[(T.nk==_nk(r.part))&(T.model!=r.model)]
  if not len(c): continue
  fam=c[c.model.str[:5]==r.model[:5]]
  if len(fam): c=fam
  else:
    k0=KVA.get(r.model); c=c.assign(d=c.model.map(lambda x: abs((KVA.get(x) or 0)-(k0 or 0)) if k0==k0 and k0 else 0)).sort_values(['d','model'],kind='stable')   # D073: ties -> lowest model id (was row-order dependent)
  b=c.iloc[0]
  P.loc[i,['L_mm','W_mm']]=[b.L_mm,b.W_mm]; P.loc[i,'size_text']=f'{b.thk_mm:g}thx{b.L_mm:g}x{b.W_mm:g} (from {b.model})'
  P.loc[i,'source']=str(r.source)+f'; size from similar model {b.model} (core assembly table)'; P.loc[i,'confidence']='Low (size from similar model)'
P.to_pickle('P.pkl');G.to_pickle('G.pkl')
print(len(P),len(G)); print(P.machine.value_counts()); print(G.groupby('assembly').size())
