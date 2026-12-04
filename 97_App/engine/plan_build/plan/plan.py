import pandas as pd, json, math, os, re, collections
P=pd.read_pickle('../P.pkl'); A=pd.read_pickle('../A.pkl'); B=pd.read_pickle('../B.pkl')
MADE=list(json.load(open('sched.json')))      # the days this build makes
# D118 (Beda 04-12: a day of a build is that day of the week plan): when the build makes only some days, make_demand also writes
# sched_week.json = the schedule of the plan they are days of. The Bodor rows (L.pkl) are made for ALL its days, so the pieces
# cut ahead (D076) and the pull-ahead of the nesting are those of the week plan; profiles, fins and flags only for the days made
S=json.load(open('sched_week.json' if os.path.exists('sched_week.json') else 'sched.json'))
GRP={'TN':'TN','MB':'TN','FF':'TN','CF':'CF','TC':'TC','AR':'TC','CB':'CB'}
A['grp']=A.set_group.map(GRP)
P['grp']=P.set_group.map(GRP)
def canon_name(p):
    # D073: a drawing label that starts with a rating tag '(1KV_4500A) Non magnetic plate' -> 'Non magnetic plate (1KV_4500A)'
    return re.sub(r'^\s*\((\d[^)]*)\)\s*(\S.*)$', r'\2 (\1)', str(p))
P['part']=P.part.map(canon_name)
# D073: one Bodor part (same name, size, thk, material) listed in two or more drawings of one model + plan group (71049E11M11:
# the same bracket in each of its three cable boxes) = ONE plan row with the summed qty/unit (a plan label names one part)
_K=['model','grp','part','L_mm','W_mm','thk_mm','material','machine','kind']
_B=P[P.machine.astype(str).str.startswith('Bodor laser')]
_q=_B.groupby(_K,dropna=False,sort=False).qty_per_unit.transform('sum')
P.loc[_B.index,'qty_per_unit']=_q
P=P.drop(_B.index[_B.duplicated(_K,keep='first')])
B=B.merge(A[['model','fb','grp']].drop_duplicates(['model','fb']),on=['model','fb'],how='left')
# sheet-metal sub-assembly fbs (Sxx) map to parent
miss=B.grp.isna()
for i in B[miss].index:
    fb=B.at[i,'fb']; par=fb[:-3]+'D'+fb[-2:]
    g=A[(A.model==B.at[i,'model'])&(A.fb.str[:-3]==fb[:-3])]
    B.at[i,'grp']=g.grp.iloc[0] if len(g) else None
SH={'1220x2440':(1220,2440),'2440x1220':(1220,2440),'1500x3000':(1500,3000),'':(1220,2440)}
MINS={1.5:9,2:10,3:12,4:8.5,5:31,6:36,8:45,10:55,12:65,16:90,20:120}   # min per 1220x2440 sheet incl. load (calibration 30-11, med-low)
def mins(t): 
    k=min(MINS,key=lambda x:abs(x-t)); return MINS[k]
UTIL=0.85
def tfmt(t): return int(t) if float(t).is_integer() else t
# ERP sheets per unit by (model,grp,thk,size) in ACTUAL sheet size
bs=B[(B.kind=='Sheet')&B.grp.notna()].copy()
bs['size']=bs.sheet_size.fillna('').replace({'2440x1220':'1220x2440'}).replace({'':'1220x2440'})
bs['ratio']=bs['size'].map(lambda s: (SH[s][0]*SH[s][1])/(1220*2440))
bs['sh_act']=bs.std_sheet_eq/bs.ratio
def matc(d):
    d=str(d).lower()
    if 'aluz' in d: return 'Aluzinc'
    if re.search(r'\balu\b|alumin',d): return 'Aluminium'
    if 'g.i' in d or 'galv' in d or 'gi sheet' in d: return 'GI'
    if re.search(r'stainless|s\.s\b|\bss\b|\bsss\b',d): return 'SS'
    return 'MS HR'
bs['mat']=bs.material_desc.map(matc)
bs=bs.drop_duplicates(['model','fb','thk_mm','mat','std_sheet_eq'])
def pmat(r):
    t=f"{r.material} {r.part}".lower()
    if re.search(r'stainless|s\.s\b|\bss\b|non.?magnetic|sus ?304',t): return 'SS'
    if re.search(r'g\.i\b|galv|\bgi\b',t): return 'GI'
    if 'aluz' in t or 'iron sheet' in t: return 'Aluzinc'
    if re.search(r'\balu\b|alumin',t): return 'Aluminium'
    return 'MS HR'
# D022: same standard design (FB code) with conflicting ERP lines across BOMs -> use the variant whose thk matches the
# drawing (same code = same drawing). Logged as ERP conflict.
ERPFIX=[]
for (fb,mt),g_ in bs[~bs.fb.str.contains(r'\d{5}E\d\dM\d\d',regex=True)].groupby(['fb','mat']):
    if g_.groupby('model').size().max()>1: continue      # only one line per BOM for this material
    var=g_.drop_duplicates(['thk_mm','std_sheet_eq'])
    if len(var)<2: continue
    dr=P[(P.fb.str[:12]==fb[:12])&P.machine.str.startswith('Bodor laser')]
    dt={round(x,2) for x,mm in zip(dr.thk_mm,[pmat(r) for _,r in dr.iterrows()]) if mm==mt and x==x}
    good=var[var.thk_mm.round(2).isin(dt)]
    if len(good)!=1 or len(dt)!=1: continue
    gv=good.iloc[0]
    for i in g_[(g_.thk_mm-gv.thk_mm).abs()>0.01].index:
        ERPFIX.append(dict(model=bs.at[i,'model'],fb=fb,material=mt,erp_thk=bs.at[i,'thk_mm'],erp_qty=bs.at[i,'std_sheet_eq'],used_thk=gv.thk_mm,used_qty=gv.std_sheet_eq,reason=f'same design {fb[3:]} is {gv.thk_mm:g} mm on drawing and in other BOMs'))
        bs.loc[i,['thk_mm','std_sheet_eq','sh_act','material_desc']]=[gv.thk_mm,gv.std_sheet_eq,gv.sh_act,gv.material_desc]
pd.DataFrame(ERPFIX).to_csv('erp_fix.csv',index=False, lineterminator='\n')
ERP=bs.groupby(['model','grp','thk_mm','size','mat']).sh_act.sum().reset_index()
def ar(r):
    if r.L_mm==r.L_mm and r.W_mm==r.W_mm and r.L_mm: return r.L_mm*r.W_mm
    a=r.get('area_mm2') if hasattr(r,'get') else None
    return a if a==a and a else None
def nm(r):
    p=str(r.part).strip()
    if r.L_mm==r.L_mm and r.W_mm==r.W_mm and r.L_mm: p+=f' ({int(round(r.L_mm))}×{int(round(r.W_mm))})'
    return p

def area_net(r): return (ar(r) or 0)*r.qty_per_unit
def map_thk(m,g,bod,e):
    """Thickness per ERP (D010/D020/D022). Returns parts with planned thk + notes."""
    notes=[]; bod=bod.copy()
    et=sorted(set(e.thk_mm.round(2)))
    if not et: return bod,notes
    cap={t:sum(r.sh_act*SH[r['size']][0]*SH[r['size']][1] for _,r in e[(e.thk_mm-t).abs()<0.01].iterrows()) for t in et}
    bodp=bod[bod.machine=='Bodor laser'].copy(); bodp['note']=''
    bodp['thk_mm']=bodp.thk_mm.map(lambda x: x if round(x,2) in et else (min(et,key=lambda y:abs(y-x)) if min(abs(y-x) for y in et)<=0.6 else x))
    def free(): return [y for y in et if not ((bodp.thk_mm-y).abs()<0.01).any()]
    # 1. drawing thk not in ERP -> a free ERP thk (else nearest)
    fr=free()
    for i,r in bodp.iterrows():
        if r.thk_mm==r.thk_mm and round(r.thk_mm,2) not in et:
            cand=fr or et; y=min(cand,key=lambda y:abs(y-r.thk_mm))
            notes.append((y,f'thk per ERP: {r.part} drawing {r.thk_mm:g} -> {y:g}',0,0))
            bodp.at[i,'thk_mm']=y; bodp.at[i,'confidence']='Medium (thk per ERP)'
            if y in fr: fr.remove(y)
    # 2. ERP thk with no part (or with parts far below its ERP area): move the drawing-sized part(s) whose area matches
    #    the ERP sheet area left (x0.85, +-35%). Thk change limited to x0.5..x2. For an under-used thk the parts come only
    #    from thicknesses whose drawing area is above their ERP area.
    import itertools
    def parea(t): return sum(area_net(r) for _,r in bodp[(bodp.thk_mm-t).abs()<0.01].iterrows())
    emat={t:set(e[(e.thk_mm-t).abs()<0.01].mat) for t in et}
    for y in et:
        pa=parea(y); c=cap[y]*UTIL-pa
        if not (pa==0 or (pa<0.35*cap[y]*UTIL and c>=1e5)): continue
        over=None if pa==0 else [t for t in et if parea(t)>0.9*cap[t]*UTIL]
        cand=[(i,area_net(r)) for i,r in bodp.iterrows() if r.L_mm==r.L_mm and r.L_mm and abs(r.thk_mm-y)>0.01
              and 0.5<=y/r.thk_mm<=2.0 and pmat(r) in emat[y] and (over is None or any(abs(r.thk_mm-t)<0.01 for t in over))]
        best=None
        for k in (1,2,3):
            for comb in itertools.combinations(cand,k):
                a_=sum(x for _,x in comb); q=a_/c
                if 0.65<=q<=1.5:
                    src=[bodp.at[i,'thk_mm'] for i,_ in comb]
                    left={t:((bodp.thk_mm-t).abs()<0.01).sum()-sum(1 for s_ in src if abs(s_-t)<0.01) for t in set(src)}
                    if any(v<=0 for v in left.values()): continue      # never empty a thk the ERP still needs
                    sc=abs(1-q)+0.05*k
                    if best is None or sc<best[0]: best=(sc,comb)
        if best:
            for i,_ in best[1]:
                notes.append((y,f'thk per ERP (area match): {bodp.at[i,"part"]} drawing {bodp.at[i,"thk_mm"]:g} -> {y:g}',0,0))
                bodp.at[i,'thk_mm']=y; bodp.at[i,'confidence']='Medium (thk per ERP, matched by area)'
    # 3. unsized parts on a thk whose ERP area is already taken by sized parts -> thk with the most room left
    def room(t): 
        pp=bodp[(bodp.thk_mm-t).abs()<0.01]; return cap[t]*UTIL-sum(area_net(r) for _,r in pp.iterrows())
    for t in et:
        pp=bodp[(bodp.thk_mm-t).abs()<0.01]; un=pp[pp.L_mm.isna()&pp.get('area_mm2',pd.Series(index=pp.index,dtype=float)).isna()]
        if len(un) and room(t)<0.05*cap[t]:
            y=max(et,key=room)
            if y!=t and room(y)>max(0.15*cap[y],1e5):
                for i in un.index:
                    notes.append((y,f'thk per ERP (room left): {bodp.at[i,"part"]} drawing {bodp.at[i,"thk_mm"]:g} -> {y:g}',0,0))
                    bodp.at[i,'thk_mm']=y; bodp.at[i,'confidence']='Low (thk per ERP balance, size not on drawing)'
    # 4. unsized accessory parts (size in a sub-drawing) fill an ERP thk that still has no part
    #    D038: never dropped. No free thk left -> by part type: lifting lug/stiffener -> the thick ERP thk (>=8 mm) with
    #    the most room; marking/caution/name plate support -> the thinnest ERP thk; else the thk with the most room.
    fr=free()
    for i,r in bod[bod.machine.str.startswith('Bodor laser (')].iterrows():
        rr=r.copy(); rr['machine']='Bodor laser'
        mc=re.search(r'drawing\s+([0-9A-Z-]+)',str(r.machine))
        rr['note']=f"size from sub-drawing {mc.group(1) if mc else '?'}: don't cut from this estimate (D041)"
        if fr:
            y=max(fr); fr.remove(y); rr['confidence']='Low (thk from ERP, size in sub-drawing)'
        else:
            pn=str(r.part).lower()
            em=[t for t in et if pmat(r) in emat[t]] or et      # only ERP thicknesses of the part's own material (M.S -> MS HR)
            thick=[t for t in em if t>=8]
            if re.search(r'lifting|lug',pn) and thick: y=max(thick,key=room)
            elif re.search(r'marking|caution|caustion|rating|logo|name',pn): y=min(em)
            else: y=max(em,key=room)
            rr['confidence']='Low (thk by part type, size in sub-drawing)'
            notes.append((y,f'size in sub-drawing, no free ERP thk: {r.part} -> {y:g} (D038)',0,0))
        rr['thk_mm']=y
        bodp.loc[i]=rr
    return bodp,notes
def has_len(kind, size, name):
    """D047: a profile / rod / pipe line must carry its cut length. Length = an explicit 'Lg / length / L' value in the size or
    name, or enough numbers in the size: rod >= 2 (dia x L), flat bar >= 3 (t x w x L), angle / channel >= 4 (t x a x b x L)."""
    sz=str(size); txt=sz+' '+str(name)
    if 'length per drawing' in sz.lower(): return False
    if re.search(r'(?:\blg|length)\s*[=\-:]?\s*\d{2,}|x\s*L\s*[=\-]?\s*\d{2,}|\d+\s*mm long',txt,re.I): return True
    sz=re.sub(r'\s*x?\s*\d+(?:\.\d+)?\s*(?:mtrs?|meters?|metres?)\b','',sz,flags=re.I)   # D073: bar stock length (6mtr) is not the cut length
    nums=re.findall(r'\d+(?:\.\d+)?',re.sub(r'^\s*\d+\.\d+\s*','',sz))
    k=str(kind).lower(); need=2 if ('rod' in k or k=='pipe') else (4 if ('angle' in k or 'channel' in k) else 3)
    if k=='pipe' or 'R1' in sz: need=99
    return len(nums)>=need
out=collections.OrderedDict(); prof=collections.OrderedDict(); fins=collections.OrderedDict(); flags=[]
for day,rows in S.items():
    lines=[]; plines=[]; flines=[]
    for u in rows:
        m,g,n=u['model'],u['assy'],u['units']
        e=ERP[(ERP.model==m)&(ERP.grp==g)]
        parts=P[(P.model==m)&(P.grp==g)]
        bod=parts[parts.machine.str.startswith('Bodor laser')]
        bod,notes=map_thk(m,g,bod,e)
        for x in notes: flags.append((day,m,g)+x)
        for t,et_g in e.groupby('thk_mm'):
            et_g=et_g.sort_values('sh_act',ascending=False)
            pp=bod[(bod.thk_mm-t).abs()<0.01].copy()
            mats=list(et_g.mat)
            pp['pm']=pp.apply(lambda r: pmat(r) if pmat(r) in mats else mats[0],axis=1)
            # one ERP line per (size, material): a part goes to the line of its own FB (same design code) that its size fits,
            # else the biggest line of that material it fits
            keys=[(eg['size'],eg.mat) for _,eg in et_g.iterrows()]
            fbp={k:{f[:12] for f in bs[(bs.model==m)&(bs.grp==g)&((bs.thk_mm-t).abs()<0.01)&(bs.mat==k[1])&(bs['size']==k[0])].fb} for k in keys}
            def fits(r,size):
                if not (r.L_mm==r.L_mm and r.W_mm==r.W_mm and r.L_mm): return True
                a,b=SH[size]; return max(r.L_mm,r.W_mm)<=b and min(r.L_mm,r.W_mm)<=a
            pp['key']=None
            for i,r in pp.iterrows():
                c=[k for k in keys if k[1]==r.pm]
                ch=[k for k in c if str(r.fb)[:12] in fbp[k] and fits(r,k[0])] or [k for k in c if fits(r,k[0])] or c
                pp.at[i,'key']=ch[0]
                if not fits(r,ch[0][0]): flags.append((day,m,g,t,f'part does not fit ERP sheet {ch[0][0]}: {r.part}',0,0))
            for k,(_,eg) in enumerate(et_g.iterrows()):
                size,mat=eg['size'],eg.mat; tot=eg.sh_act*n
                sw,sh=SH[size]; area=sw*sh*UTIL
                est=[(r, (ar(r)*r.qty_per_unit*n/area) if ar(r) else None) for _,r in pp[pp.key.map(lambda x:x==(size,mat))].iterrows()]
                s_=sum(x for _,x in est if x)
                # D020/D022: every sheet goes to a NAMED BOM part (no 'rest' rows).
                # sized part >= its own drawing area (/0.85); ERP sheets above that are shared by area (or go to unsized parts by pcs);
                # if the ERP sheets are below the drawing area the plan follows the drawing (more sheets) and the line is flagged.
                sz=[(r,x) for r,x in est if x]; un=[(r,x) for r,x in est if not x]
                shares=[]
                if sz and not un:
                    k_=max(1.0,tot/s_) ; shares=[(r,x*k_,x) for r,x in sz]
                    if s_>tot*1.005: flags.append((day,m,g,t,'ERP sheets below drawing area -> planned by drawing',round(s_,2),round(tot,2)))
                elif sz and un:
                    R=tot-s_; pcs=sum(r.qty_per_unit for r,_ in un) or 1
                    mn=min(x/r.qty_per_unit for r,x in sz)
                    if R>0.01*tot:   # room left in the ERP figure for the unsized parts
                        shares=[(r,x,x) for r,x in sz]+[(r,R*r.qty_per_unit/pcs,0) for r,_ in un]
                    else:                # no room: unsized parts get the smallest sized piece as proxy, total goes above ERP
                        shares=[(r,x,x) for r,x in sz]+[(r,mn*r.qty_per_unit*0.5,0) for r,_ in un]
                        flags.append((day,m,g,t,'ERP sheets below drawing area -> unsized parts added on top',round(s_,2),round(tot,2)))
                elif un:
                    qs=sum(r.qty_per_unit for r,_ in un) or 1
                    shares=[(r,tot*r.qty_per_unit/qs,0) for r,_ in un]
                rows_=[]
                for r,x,fl in shares:
                    rows_.append(dict(day=day,model=m,so=u['so'],mo=u['mo'],assy=g,thk=t,size=size,mat=mat,part=nm(r),units=n,qty=int(round(r.qty_per_unit))*n,sheets=x,floor=fl,conf=r.confidence,kind='part',note=(r.note if 'note' in r and r.note==r.note else ''),L=r.L_mm,W=r.W_mm,net=(ar(r)*r.qty_per_unit*n/(sw*sh) if ar(r) else 0)))
                if not shares and tot>0.004:
                    fbs=bs[(bs.model==m)&(bs.grp==g)&((bs.thk_mm-t).abs()<0.01)&(bs.mat==mat)&(bs['size']==size)].fb.unique()
                    flags.append((day,m,g,t,f'ERP sheet with no part on drawing ({mat} {size}, '+' + '.join(f[3:] for f in fbs)+') - not planned',round(tot,3),round(tot,3)))
                # rounding: 2 decimals, never below the part's own area, never 0.00; row sum = ERP figure where possible
                for x in rows_:
                    x['sheets']=max(0.01,math.ceil(x['floor']*100-1e-6)/100,round(x['sheets'],2))
                if rows_:
                    target=round(max(tot,sum(x['floor'] for x in rows_)),2)
                    diff=round(target-sum(x['sheets'] for x in rows_),2)
                    for x in sorted(rows_,key=lambda x:-x['sheets']):
                        if abs(diff)<0.005: break
                        room=x['sheets']-max(0.01,math.ceil(x['floor']*100-1e-6)/100)
                        step=diff if diff>0 else -min(room,-diff)
                        x['sheets']=round(x['sheets']+step,2); diff=round(diff-step,2)
                lines.extend(rows_)
        # Bodor parts with a thickness not in ERP for this group
        et=set(e.thk_mm.round(2))
        for _,r in bod.iterrows():
            if round(r.thk_mm,2) not in et:
                if not (r.L_mm==r.L_mm and r.W_mm==r.W_mm): flags.append((day,m,g,r.thk_mm,'no size, thk not in ERP: '+str(r.part),0,0)); continue
                x=r.L_mm*r.W_mm*r.qty_per_unit*n/(1220*2440*UTIL)
                lines.append(dict(day=day,model=m,so=u['so'],mo=u['mo'],assy=g,thk=r.thk_mm,size='1220x2440',mat='MS HR',part=nm(r),units=n,qty=int(round(r.qty_per_unit))*n,sheets=round(x,2),conf=r.confidence,kind='part'))
                lines[-1]['sheets']=max(0.01,lines[-1]['sheets'])
                flags.append((day,m,g,r.thk_mm,'thk not in ERP for this assy: '+str(r.part),round(x,2),0))
        # profiles
        pr=parts[parts.machine.isin(['Hegstar / saw','Saw / Hegstar','Saw / manual'])]
        hasrod=(pr.set_group!='FF').any() and (pr[pr.set_group!='FF'].kind=='Rod').any()
        for _,r in pr.iterrows():
            if r.set_group=='FF' and (hasrod or r.kind!='Rod/Pipe'): continue
            mach='Saw' if (r.machine=='Saw / manual' or r.kind in('Rod','Rod/Pipe','Pipe')) else 'Hegstar'
            q=r.qty_per_unit; qi=int(math.ceil(q-1e-9)) if r.set_group=='FF' else int(round(q))
            sz_=str(r.size_text if r.size_text==r.size_text else r.part).strip()
            plines.append(dict(day=day,machine=mach,model=m,so=u['so'],mo=u['mo'],assy=g,part=str(r.part).strip(),size=sz_,units=n,qty=qi*n,conf=r.confidence,
                               note='' if has_len(r.kind,sz_,r.part) else f"length not in the library: take it from drawing {str(r.drawing).replace('.dxf','')} - don't cut from this line (D047)"))
        fn=parts[parts.machine=='Fin machine (not Bodor)']
        dr=fn[fn.kind=='Fins']
        for _,r in (dr if len(dr) else fn).iterrows():
            if r.kind=='Fins':
                txt=f"{r.part} {r.size_text}"
                mm=re.search(r'(\d+)\s*x\s*(?:1\.[25]\s*x\s*)?(\d+)\s*x\s*(\d+)',txt)
                q=r.qty_per_unit; nf=int(mm.group(1)) if mm else None
                panels=max(1,int(round(q/nf))) if (nf and q>=nf) else int(round(q))
                desc=f"Fin panel {nf} fins x {mm.group(2)} x {mm.group(3)}" if mm else str(r.part).strip()
                nm_=re.sub(r'\s*(\(|\d+\s*x\s*\d).*$','',str(r.part)).strip() or 'Fin panel'
                flines.append(dict(day=day,model=m,so=u['so'],mo=u['mo'],assy=g,part=nm_,size=(f"{nf} fins x {mm.group(2)} x {mm.group(3)}" if mm else ''),units=n,qty=panels*n,uom='panels'))
            else:
                flines.append(dict(day=day,model=m,so=u['so'],mo=u['mo'],assy=g,part='Fins set (CR coil 1.2 mm)',size=str(r.part).replace('Fins (corrugated) - ',''),units=n,qty=int(round(r.qty_per_unit*n)),uom='kg'))
    out[day]=lines; prof[day]=plines; fins[day]=flines
L=pd.DataFrame([x for v in out.values() for x in v])
# D076 rolling carry-over: pieces already cut ahead in an older plan for units carried into this plan (make_demand writes
# cut_ahead.json from the app's backlog_pieces_in.csv) come off those units' first day here, row by row in day order; the sheets /
# net area of the row shrink in proportion; a row cut ahead completely is dropped. cut_ahead_applied.json = the ledger
# release item 9 adds back (cut + carried-ahead = demand).
import os as _os
CA_IN=json.load(open('cut_ahead.json',encoding='utf-8')) if _os.path.exists('cut_ahead.json') else []
CA=[]
for x in CA_IN:
    left=int(x['pieces'])
    for i in L.index[(L.model==x['model'])&(L.so==x['so'])&(L.mo==x['mo'])&(L.assy==x['assy'])&(L.part==canon_name(x['part']))]:
        if left<=0: break
        q=int(L.at[i,'qty']); take=min(left,q)
        if take<=0: continue
        f=(q-take)/q
        for c in ('sheets','net','floor'): L.at[i,c]=L.at[i,c]*f
        L.at[i,'qty']=q-take; left-=take
        CA.append(dict(day=L.at[i,'day'],model=x['model'],so=x['so'],mo=x['mo'],assy=x['assy'],part=L.at[i,'part'],pieces=take,
                       cut_day=x.get('cut_day',''),source_plan=x.get('source_plan','')))
    if left>0: flags.append(('cut ahead','',x['model'],x['assy'],x['part'],f'{left} pcs cut ahead not in this plan (D076)'))
if CA: L=L[L.qty>0].reset_index(drop=True)
json.dump(CA,open('cut_ahead_applied.json','w',newline='\n'),indent=1,default=str)
# ---- Bodor assignment: nest group = (model, thk) per day, not split; LPT by minutes, prefer machine already on that thk
L['std']=L.apply(lambda r: r.sheets*(SH[r['size']][0]*SH[r['size']][1])/(1220*2440),axis=1)
L['min']=L.apply(lambda r: r['std']*mins(r.thk),axis=1)
L['machine']=''
load={}
for day,dl in L.groupby('day',sort=False):
    grp=dl.groupby(['model','thk'])['min'].sum().sort_values(ascending=False)
    ld={'Bodor 1':0.0,'Bodor 2':0.0}; th={'Bodor 1':set(),'Bodor 2':set()}
    for (m,t),mn in grp.items():
        a,b=sorted(ld,key=lambda k:ld[k])
        pick=a
        if t in th[b] and t not in th[a] and ld[b]+mn-ld[a] < 120: pick=b
        ld[pick]+=mn; th[pick].add(t)
        L.loc[(L.day==day)&(L.model==m)&(L.thk==t),'machine']=pick
    # improve balance: move or swap whole (model, thk) nest groups between the 2 Bodors while the max load drops
    asg={k:L.loc[(L.day==day)&(L.model==k[0])&(L.thk==k[1]),'machine'].iloc[0] for k in grp.index}
    for _ in range(200):
        a_,b_=sorted(ld,key=lambda k:-ld[k]); best=None; cur=ld[a_]
        for k1,v1 in grp.items():
            if asg[k1]!=a_: continue
            nm=max(ld[a_]-v1,ld[b_]+v1)
            if nm<cur-0.5 and (best is None or nm<best[0]): best=(nm,k1,None)
            for k2,v2 in grp.items():
                if asg[k2]!=b_ or v2>=v1: continue
                nm=max(ld[a_]-v1+v2,ld[b_]+v1-v2)
                if nm<cur-0.5 and (best is None or nm<best[0]): best=(nm,k1,k2)
        if not best: break
        _,k1,k2=best
        ld[a_]-=grp[k1]; ld[b_]+=grp[k1]; asg[k1]=b_
        if k2 is not None: ld[b_]-=grp[k2]; ld[a_]+=grp[k2]; asg[k2]=a_
    for k,mch in asg.items(): L.loc[(L.day==day)&(L.model==k[0])&(L.thk==k[1]),'machine']=mch
    load[day]={k:float(round(v/60,1)) for k,v in ld.items()}
L.to_pickle('L.pkl')
if len(MADE)<len(S):      # D118: the other days of the week plan are not written by this build
    prof,fins,load=({d:x[d] for d in MADE if d in x} for x in (prof,fins,load))
    flags=[f for f in flags if f[0] not in S or f[0] in MADE]
json.dump(dict(prof=prof,fins=fins,load=load,flags=flags),open('other.json','w', newline='\n'),indent=1,default=str)
# nest_plan.py (freeze 03-12): build_xlsx3 adds flags to other.json; other_plan.json keeps plan.py's own copy so a later
# 'Generate nesting' re-run of build_xlsx3 starts from the same input
json.dump(dict(prof=prof,fins=fins,load=load,flags=flags),open('other_plan.json','w', newline='\n'),indent=1,default=str)
print(load)
for f in flags: print(f)
print(L.groupby(['day','machine','thk','size','mat']).sheets.sum().round(2))
print(L.groupby('day',sort=False).sheets.sum())
