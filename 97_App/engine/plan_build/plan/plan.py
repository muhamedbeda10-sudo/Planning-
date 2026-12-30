import pandas as pd, json, math, os, re, collections
import machines as MC, parts_source, cut_time as CT, materials
MS=MC.from_env()          # #256: the machines active in Plant setup (machines.json for the release check)
P=parts_source.load()        # ADR 0053: the library's cut parts as the app sent them (was a frozen pickle)
A=pd.read_pickle('../A.pkl'); B=pd.read_pickle('../B.pkl')
MADE=list(json.load(open('sched.json')))      # the days this build makes
# D184 (Beda 04-12: a day of a build is that day of the week plan): when the build makes only some days, make_demand also writes
# sched_week.json = the schedule of the plan they are days of. The Bodor rows (L.pkl) are made for ALL its days, so the pieces
# cut ahead (D076) and the pull-ahead of the nesting are those of the week plan; profiles, fins and flags only for the days made
S=json.load(open('sched_week.json' if os.path.exists('sched_week.json') else 'sched.json'))
GRP=parts_source.GRP; DRAWN=set(parts_source.own('projects.json')); UNDRAWN=parts_source.own('undrawn.json')
A['grp']=A.set_group.map(GRP)      # P carries its plan group (grp) from the library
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
def pmat(r): return materials.plate(r.material,r.part)      # the one rule: materials.py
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

# T022 (R15, R21): the parts of a confirmed project are cut as its list says them: the drawing's thickness and material, never those of
# the ERP rows. Their sheet: of the sizes the operator has cut in that material and thickness the one that takes the least sheet area for the
# model's parts of it (at his own use of that size, and no less than a sheet for each part that fits only once); none known = 1220x2440
_USE=pd.read_csv(parts_source.file('nesting/tx_nest_util.csv')); _USE=_USE[(_USE.layout_type=='all')&_USE.sheet.isin(SH)]
def holds(size,r): return max(r.L_mm,r.W_mm)<=SH[size][1] and min(r.L_mm,r.W_mm)<=SH[size][0]
_SIZE={}
def drawn_size(r):
    k=(r.model,r.thk_mm,r.material)
    if k not in _SIZE:
        u=_USE[(_USE.material==str(r.material).replace(' HR',''))&((_USE.thk_mm-r.thk_mm).abs()<0.01)]; use=dict(zip(u.sheet,u.util_wavg_pct/100)) or {'1220x2440':UTIL}
        G=P[(P.model==k[0])&(P.thk_mm==k[1])&(P.material==k[2])&(P.kind==parts_source.DRAWN)&P.machine.astype(str).str.startswith(parts_source.LASER)]
        def need(s):
            w,h=SH[s]; once=lambda p: max((w//a)*(h//b) for a,b in ((p.L_mm,p.W_mm),(p.W_mm,p.L_mm)))<2
            return max(sum(p.L_mm*p.W_mm*p.qty_per_unit for p in G.itertuples())/use[s],w*h*sum(p.qty_per_unit for p in G.itertuples() if once(p)))
        _SIZE[k]=sorted(use,key=lambda s: (sum(not holds(s,p) for p in G.itertuples()),need(s),s))
    return next((s for s in dict.fromkeys(_SIZE[k]+['1220x2440','1500x3000']) if holds(s,r)),_SIZE[k][0])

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
        parts=P[(P.model==m)&(P.grp==g)]; drawn=m in DRAWN
        if g in UNDRAWN.get(m,()): flags.append((day,m,g,'',f'its sheet parts are not in the drawing of the project: not planned ({n} units)',0,0))
        e=ERP[(ERP.model==m)&(ERP.grp==g)&(not drawn)]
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
                    x['sheets']=CT.row_sheets(x['sheets'],x['floor'])
                if rows_:
                    target=round(max(tot,sum(x['floor'] for x in rows_)),2)
                    diff=round(target-sum(x['sheets'] for x in rows_),2)
                    for x in sorted(rows_,key=lambda x:-x['sheets']):
                        if abs(diff)<0.005: break
                        room=x['sheets']-CT.row_sheets(0,x['floor'])
                        step=diff if diff>0 else -min(room,-diff)
                        x['sheets']=round(x['sheets']+step,2); diff=round(diff-step,2)
                lines.extend(rows_)
        # Bodor parts with a thickness not in ERP for this group
        et=set(e.thk_mm.round(2))
        for _,r in bod.iterrows():
            if round(r.thk_mm,2) not in et:
                if drawn:
                    size=drawn_size(r); x=r.L_mm*r.W_mm*r.qty_per_unit*n/(SH[size][0]*SH[size][1])
                    if not holds(size,r): flags.append((day,m,g,r.thk_mm,f'part does not fit a sheet of {size}: {r.part}',0,0))
                    lines.append(dict(day=day,model=m,so=u['so'],mo=u['mo'],assy=g,thk=r.thk_mm,size=size,mat=r.material,part=nm(r),units=n,qty=int(round(r.qty_per_unit))*n,sheets=CT.row_sheets(x/UTIL,x/UTIL),floor=x/UTIL,conf=r.confidence,kind='part',note='',L=r.L_mm,W=r.W_mm,net=x)); continue
                if not (r.L_mm==r.L_mm and r.W_mm==r.W_mm): flags.append((day,m,g,r.thk_mm,'no size, thk not in ERP: '+str(r.part),0,0)); continue
                x=r.L_mm*r.W_mm*r.qty_per_unit*n/(1220*2440*UTIL)
                lines.append(dict(day=day,model=m,so=u['so'],mo=u['mo'],assy=g,thk=r.thk_mm,size='1220x2440',mat='MS HR',part=nm(r),units=n,qty=int(round(r.qty_per_unit))*n,sheets=round(x,2),conf=r.confidence,kind='part'))
                lines[-1]['sheets']=max(0.01,lines[-1]['sheets'])
                flags.append((day,m,g,r.thk_mm,'thk not in ERP for this assy: '+str(r.part),round(x,2),0))
        # profiles
        pr=parts[parts.machine.isin(['Hegstar / saw','Saw / Hegstar','Saw / manual'])]
        hasrod=(pr.set_group!='FF').any() and (pr[pr.set_group!='FF'].kind=='Rod').any()
        for _,r in pr.iterrows():
            if r.set_group=='FF' and r.kind!=parts_source.DRAWN and (hasrod or r.kind!='Rod/Pipe'): continue
            mach='Saw' if (r.machine=='Saw / manual' or r.kind in('Rod','Rod/Pipe','Pipe')) else 'Hegstar'
            if r.machine!='Saw / manual': mach=MC.pick(mach,MS)   # #256: the other one when it is off
            q=r.qty_per_unit; qi=int(math.ceil(q-1e-9)) if r.set_group=='FF' else int(round(q))
            sz_=str(r.size_text if r.size_text==r.size_text else r.part).strip()
            plines.append(dict(zip(MC.PROFILE_LINE,(day,mach,m,u['so'],u['mo'],g,str(r.part).strip(),sz_,n,qi*n,r.confidence,
                               '' if has_len(r.kind,sz_,r.part) else f"length not in the library: take it from drawing {str(r.drawing).replace('.dxf','')} - don't cut from this line (D047)"))))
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
# ADR 0071 (#463): the pieces are those the cutting papers recorded beyond the order's complete units too (the larger of
# the two per part), for every line of this plan, and a profile / rod part (Hegstar, saw) loses its pieces the same way
# (ledger kind 'profile'). An order's pieces come off its own SO's rows first, then its other lines (Production Control
# keys an order by its MO, or its BoM without one). A row that keeps pieces keeps a row's rounding (never 0.00 sheets,
# never under its net area). The ledger (written below, once the lasers are shared) keeps each row's units, sheet and
# machine: a line whose rows are all cut already still counts on its day (release item 6) and stays a line of the
# Machine plan (cut_already.csv). The plan's flags name each day's pieces taken off per order's item, and the pieces no row of this
# plan takes.
# ADR 0072 (#518) a re-plan: an entry of the plan it plans again may carry `held` (the units that plan still cuts on its
# frozen day), `first` (its units owed from the days before it, which this plan cuts) and `sure` (pieces a nesting of
# the kept days pulls ahead for this plan's units). The pieces cut beyond the complete units belong to the `first`
# units, then to the `held` ones, then to the rest: this plan takes off the first and the last, by the pieces one unit
# of the line takes of the part (this plan's own rows), and never less than `sure`. The frozen day's stay with it.
import os as _os
CA_IN=json.load(open('cut_ahead.json',encoding='utf-8')) if _os.path.exists('cut_ahead.json') else []
CA=[]
_pname=lambda p: re.sub(r'\s+PCs$','',str(p).strip())      # a profile line's part as the workbook names it
_mat=lambda v: v if isinstance(v,str) and v else 'MS HR'   # a row with no material is mild steel (build_xlsx3)
_rows={}                                                     # an order's item's part -> its rows, in day order
for i,k in zip(L.index,zip(L.model,L.mo,L.assy,L.part)) if CA_IN else (): _rows.setdefault(k,[]).append(i)
_line=lambda m,so,mo,a: (m,so if str(mo or '').strip() in ('','-') else '',mo,a)      # an order line: its MO, whatever its SO's text
_unit={}                                                     # ADR 0072: an order line's part -> [pieces, units] this plan cuts of it
if any(x.get('held') for x in CA_IN):
    for k,p,q,n in zip(zip(L.model,L.so,L.mo,L.assy),L.part,L.qty,L.units): u=_unit.setdefault(_line(*k)+(p,),[0,0]); u[0]+=q; u[1]+=n
    for pl in (pl for v in prof.values() for pl in v): u=_unit.setdefault(_line(pl['model'],pl['so'],pl['mo'],pl['assy'])+(_pname(pl['part']),),[0,0]); u[0]+=pl['qty']; u[1]+=pl['units']
def _mine(x):
    n=int(x['pieces']); held=int(x.get('held') or 0)
    if held:
        k=_line(x['model'],x['so'],x['mo'],x['assy']); u=_unit.get(k+(canon_name(x['part']),)) or _unit.get(k+(_pname(x['part']),))
        first=int(x.get('first') or 0); q=u[0]/u[1] if u and u[1] else 0
        n=min(n,round(first*q))+max(0,n-round((first+held)*q)) if q else 0
    return max(n,int(x.get('sure') or 0))
_of={**{(k[0],k[2],k[3]):1 for k in _rows},**{(pl['model'],pl['assy'],_pname(pl['part'])):1 for v in prof.values() for pl in v}} if CA_IN else {}
_now=parts_source.renamed(canon_name) if CA_IN else {}       # T022: cut under the name the part had in another version of its project
for x in CA_IN:
    if not any((x['model'],x['assy'],n) in _of for n in (canon_name(x['part']),_pname(x['part']))):
        _was=x['part']; x['assy'],x['part']=next((_now[k] for k in ((x['model'],x['assy'],canon_name(x['part'])),(x['model'],x['assy'],_pname(x['part']))) if k in _now),(x['assy'],x['part']))
        if x['part']!=_was: flags.append(('',x['model'],x['assy'],'',f"MO {x['mo'] or '-'}: {x['pieces']} pcs cut already as {_was} are {x['part']} in this plan",0,0))
# the pieces of a line this plan cuts, under a name it has no part of: cut again, unless the day a re-plan keeps is theirs. Counted per model for the plan's page
_lines={_line(*k) for k in zip(L.model,L.so,L.mo,L.assy)}|{_line(pl['model'],pl['so'],pl['mo'],pl['assy']) for v in prof.values() for pl in v} if CA_IN else set()
_loose=lambda x: _line(x['model'],x['so'],x['mo'],x['assy']) in _lines and not any((x['model'],x['assy'],n) in _of for n in (canon_name(x['part']),_pname(x['part'])))
LOOSE=collections.Counter(); _drawn=parts_source.own('projects.json')
for x in CA_IN:
    if _loose(x): LOOSE[x['model']]+=int(x['pieces'])
for x in CA_IN:
    left=int(x['pieces']) if x['model'] in _drawn and _loose(x) else _mine(x); src=dict(cut_day=x.get('cut_day',''),source_plan=x.get('source_plan',''))
    if left<int(x['pieces']): flags.append(('',x['model'],x['assy'],'',f"MO {x['mo'] or '-'}: {int(x['pieces'])-left} pcs of {x['part']} cut already stay with the day the accepted plan keeps (ADR 0072)",0,0))
    for i in sorted(_rows.get((x['model'],x['mo'],x['assy'],canon_name(x['part'])),()),key=lambda i: L.at[i,'so']!=x['so']):
        if left<=0: break
        q=int(L.at[i,'qty']); take=min(left,q)
        if take<=0: continue
        f=(q-take)/q
        for c in ('sheets','net','floor'): L.at[i,c]=L.at[i,c]*f
        if take<q: L.at[i,'sheets']=CT.row_sheets(L.at[i,'sheets'],L.at[i,'floor'])
        L.at[i,'qty']=q-take; left-=take
        CA.append(dict(day=L.at[i,'day'],model=x['model'],so=L.at[i,'so'],mo=x['mo'],assy=x['assy'],part=L.at[i,'part'],pieces=take,
                       units=int(L.at[i,'units']),thk=float(L.at[i,'thk']),mat=_mat(L.at[i,'mat']),size=str(L.at[i,'size']),**src))
    # the profile lines of that part, in day order. A part this line cuts in more than one size keeps its pieces: the
    # papers name the part, not the size, so the pieces cut cannot be told from those still to cut
    cand=[pl for v in prof.values() for pl in v if left>0 and (pl['model'],pl['mo'],pl['assy'])==(x['model'],x['mo'],x['assy']) and _pname(pl['part'])==_pname(x['part'])]
    cand.sort(key=lambda pl: pl['so']!=x['so'])
    if len({str(pl.get('size') or '') for pl in cand})>1:
        flags.append(('',x['model'],x['assy'],'',f"MO {x['mo'] or '-'}: {left} pcs of {x['part']} cut already, not taken off: this plan cuts the part in more than one size (ADR 0071)",0,0)); continue
    for pl in cand:
        if left<=0: break
        take=min(left,int(pl['qty']))
        if take<=0: continue
        pl['qty']=int(pl['qty'])-take; left-=take
        CA.append(dict(day=pl['day'],model=x['model'],so=pl['so'],mo=x['mo'],assy=x['assy'],part=_pname(pl['part']),pieces=take,
                       units=int(pl['units']),machine=pl.get('machine',''),size=str(pl.get('size') or ''),kind='profile',**src))
    if left>0: flags.append(('',x['model'],x['assy'],'',f"MO {x['mo'] or '-'}: {left} pcs of {x['part']} cut already, no row of this plan takes them (D076)",0,0))
if CA:
    L=L[L.qty>0].reset_index(drop=True)
    _kept=L.groupby(['day','model','so','mo','assy','part']).qty.sum().to_dict()      # #559: the pieces a part's rows keep that day (0 = cut already in full: no row left)
    for c in CA:
        if c.get('kind')!='profile': c['left']=int(_kept.get((c['day'],c['model'],c['so'],c['mo'],c['assy'],c['part']),0))
    prof=collections.OrderedDict((d,[pl for pl in v if pl['qty']>0]) for d,v in prof.items())
    _off=collections.OrderedDict()                              # each day's order's item: the pieces and parts taken off its rows
    for c in CA:
        o=_off.setdefault((c['day'],c['model'],c['mo'],c['assy']),dict(pcs=0,parts=set())); o['pcs']+=c['pieces']; o['parts'].add(c['part'])
    flags+=[(d,m,a,'',f"MO {mo or '-'}: {o['pcs']} pcs of {len(o['parts'])} part{'s'[:len(o['parts'])!=1]} cut already, taken off the rows of {d} (ADR 0071)",0,0) for (d,m,mo,a),o in _off.items()]
# ---- Bodor assignment (machines.share): nest group = (model, thk) per day, not split; LPT by minutes, prefer machine already on that thk.
# Only the Bodors active in Plant setup (#256, machines.py); one active Bodor takes every group. A thickness goes only on
# a Bodor whose Plant setup range holds it (#492, ADR 0054); none does = it stays planned on the active ones, flagged,
# and release item 3 fails. A row's minutes are each laser's own (#493, ADR 0057, cut_time.py: the library's cut
# parameters x the machine's speed setting, on the row's cut length and pierces): a group goes to the Bodor that would
# finish it first (no parameters in the library at all: the share goes by sheets). The minutes only share the groups
# between the Bodors that cut them, never a day or a quantity
BOD=MC.lasers(MS)
L['std']=L.apply(lambda r: r.sheets*(SH[r['size']][0]*SH[r['size']][1])/(1220*2440),axis=1)
TM=CT.Timer(MS); TM.weigh(L,BOD)                                          # each row's minutes on each Bodor
L['machine']=''
load={}
# ADR 0056: a What-if with a laser down, used in the plan: make_demand writes laser_down.json (plan day: plan codes down);
# that day's share leaves those lasers out (every laser down = all of them, flagged, as a thickness no laser cuts)
DOWN=json.load(open('laser_down.json')) if os.path.exists('laser_down.json') else {}
# #550 (ADR 0070): a plan of the method Fit the nesting puts a whole BoM on a day, so one (model, thk) group can be most
# of the day; make_demand writes laser_split.json for it and such a group is then split between the lasers by units
# (cut_time.by_units: a unit stays whole on one laser, its rows carry their own units, `line_units` the line's). No file
# (every other method, the rates pass) = whole groups, as before
SPLIT=os.path.exists('laser_split.json')
AHEAD=CT.ahead_rows(CA)         # day -> the rows that lost pieces cut ahead in an older plan (D076): their group stays whole
shared=[]
for day,dl in L.groupby('day',sort=False):
    up=[k for k in BOD if MC.CODE[k] not in DOWN.get(day,())]
    if not up: flags.append((day,'','','','no laser up (laser down in the What-if)',0,0))
    dl,mins,none,cuts=TM.share_day(dl,up or BOD,SPLIT,AHEAD.get(day,())); shared.append(dl)
    flags+=[(day,m,'',t,'no active laser cuts this thickness in Plant setup',0,0) for m,t in none]
    flags+=[(day,m,'',t,f'split between the lasers by units on {day} (ADR 0070): '+', '.join(f'{k} {n} units' for k,n in sorted(on.items())),0,0) for m,t,on in cuts]   # the day in the text: the flags file lists a text once
    load[day]={k:float(round(mins.get(k,0.0)/60,1)) for k in BOD}
L=pd.concat(shared,ignore_index=True) if shared else L
L['min']=[r['min:'+r.machine] for _,r in L.iterrows()]                    # the row's minutes on the Bodor it is on
L=L.drop(columns=['min:'+k for k in BOD])
L.to_pickle('L.pkl')
# ADR 0071: the laser of each row with pieces cut already (the row's; a row cut already in full: its (model, thickness)
# group's that day, else the first laser that cuts it), kept in the ledger for the Machine plan's line
_own={}; _grp={}
for r in L.itertuples() if CA else ():
    _own.setdefault((r.day,r.model,r.thk,r.so,r.mo,r.assy,r.part),r.machine); _grp.setdefault((r.day,r.model,r.thk),r.machine)
for c in CA:
    if c.get('kind')=='profile': continue
    k=(c['day'],c['model'],c['thk'])
    c['machine']=_own.get(k+(c['so'],c['mo'],c['assy'],c['part'])) or _grp.get(k) or next((b for b in BOD if MC.cuts(b,c['thk'],MS)),BOD[0])
json.dump(CA,open('cut_ahead_applied.json','w',newline='\n'),indent=1,default=str)
json.dump(LOOSE,open('cut_loose.json','w',newline='\n'))
if len(MADE)<len(S):      # D184: the other days of the week plan are not written by this build
    prof,fins,load=({d:x[d] for d in MADE if d in x} for x in (prof,fins,load))
    flags=[f for f in flags if f[0] not in S or f[0] in MADE]
# cut_time: what the Bodor hours rest on (#493): each laser's speed setting, the thicknesses read from a neighbouring row
OTHER=dict(prof=prof,fins=fins,load=load,flags=flags,cut_time=TM.notes(zip(L.machine,L.mat,L.thk)))
json.dump(OTHER,open('other.json','w', newline='\n'),indent=1,default=str)
# build_xlsx3 adds flags to other.json; other_plan.json keeps plan.py's own copy, so a later run of build_xlsx3 in the
# same folder starts from the same input
json.dump(OTHER,open('other_plan.json','w', newline='\n'),indent=1,default=str)
print(load)
for f in flags: print(f)
print(L.groupby(['day','machine','thk','size','mat']).sheets.sum().round(2))
print(L.groupby('day',sort=False).sheets.sum())
