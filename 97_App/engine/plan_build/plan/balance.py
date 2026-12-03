# D025 (Beda 01-12): 30 complete sets/day; Bodor <= 22 h per machine. Overload on a day is moved to the next day(s)
# with room, only units that do NOT change any day's complete sets (sets stay 30/day). Nothing beyond Thu is added.
import json, math, sys, pandas as pd
TARGET=float(sys.argv[1]) if len(sys.argv)>1 else 43.0   # h per day for 2 Bodors (22 h each, margin for nest groups)
S=json.load(open('sched.json')); L=pd.read_pickle('L.pkl'); DAYS=list(S)
# D039: hours the drawn-nest raise adds on a day (nest_pre.py) -> that day is planned lower so each Bodor stays <= 22 h
import os
EXTRA=json.load(open('nest_extra.json')) if os.path.exists('nest_extra.json') else {}
def day_target(d): return TARGET-EXTRA.get(d,0.0)
mpu=(L.groupby(['day','model','assy'])['min'].sum()/L.groupby(['day','model','assy']).units.max()).to_dict()
from tracker import sets_by_day, need, need_rank, ORDER
_ND=need()
def need_qty(m,a):
    r=need_rank(m,a,_ND)
    return _ND.get((m,a,ORDER[r]),0) if r<99 else 0
def sets(S):
    x=sets_by_day(S,_ND); return {(r.model,r.day):r.sets for r in x.itertuples()}
def load(S,d): return sum(u['units']*mpu.get((d0,u['model'],u['assy']),0) for d0 in [d] for u in S[d] if (d0,u['model'],u['assy']) in mpu)/60 + \
    sum(u['units']*next((v for (dd,m,a),v in mpu.items() if m==u['model'] and a==u['assy']),0) for u in S[d] if (d,u['model'],u['assy']) not in mpu)/60
base=sets(S); moves=[]
for i,d in enumerate(DAYS[:-1]):
    guard=0
    while load(S,d)>day_target(d) and guard<50:
        guard+=1; ex=(load(S,d)-day_target(d))*60; done=False
        # prefer moving a WHOLE item (no MO split): smallest whole item that clears the excess, else the biggest that fits
        def try_move(u,k,d2):
            global S
            m,a=u['model'],u['assy']
            T=json.loads(json.dumps(S)); uu=[x for x in T[d] if x['model']==m and x['assy']==a and x['mo']==u['mo']][0]
            uu['units']-=k
            if uu['units']==0: T[d].remove(uu)
            tgt=[x for x in T[d2] if x['model']==m and x['assy']==a and x['mo']==u['mo']]
            if tgt: tgt[0]['units']+=k
            else: T[d2].append(dict(model=m,so=u['so'],mo=u['mo'],assy=a,units=k))
            if sets(T)!=base: return False
            S=T; moves.append((d,d2,m,a,k,round(k*mpu[(d,m,a)]/60,2))); return True
        # D025b (coordinator 01-12): earliest assembly need is cut first -> move the item whose tracker need date is LATEST;
        # whole item if it fits, else the units needed. Sets of every day must not change.
        cands=sorted([u for u in S[d] if mpu.get((d,u['model'],u['assy']))],key=lambda u:(-need_rank(u['model'],u['assy'],_ND),need_qty(u['model'],u['assy']),-u['units']*mpu[(d,u['model'],u['assy'])]))
        for u in cands:
            p=mpu[(d,u['model'],u['assy'])]
            kn=min(u['units'],max(math.ceil(ex/p),1))
            # one destination for the units moved: the earliest later day that takes them all; else the day with most room
            dest=[x for x in DAYS[i+1:] if (day_target(x)-load(S,x))*60>kn*p] or sorted(DAYS[i+1:],key=lambda x:load(S,x))[:1]
            for d2 in dest[:1]:
                k=min(kn,int((day_target(d2)-load(S,d2))*60//p))
                while k>0 and not done:
                    done=try_move(u,k,d2); k-=1
            if done: break
        if not done: print('cannot balance',d,round(load(S,d),1)); break
for d in DAYS: print(d,'load h',round(load(S,d),1))
for x in moves: print('move',x)
json.dump(S,open('sched.json','w', newline='\n'),indent=1); json.dump(moves,open('moves.json','w', newline='\n'))
