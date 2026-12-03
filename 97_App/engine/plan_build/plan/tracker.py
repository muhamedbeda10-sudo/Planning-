# FAB need per (model, assy, day) from the Plan Tracker (weekly plan 48). Req minus Fab = still needed that day.
import clroot as _CLR  # D059 portable paths
import openpyxl, re, collections, json
TR=_CLR.INPUTS + '/uploads/ebf36c8a-a860-4372-aac5-4808d0c02912'
DAYMAP={'Sat 28 Nov':'Sat 28-Nov','Sun 29 Nov':'Sun 29-Nov','Mon 30 Nov':'Mon 30-Nov','Tue 1 Dec':'Tue 01-Dec','Wed 2 Dec':'Wed 02-Dec','Thu 3 Dec':'Thu 03-Dec'}
def need():
    ws=openpyxl.load_workbook(open(TR,'rb'),data_only=True).active
    day=None; out=collections.defaultdict(int)
    for r in ws.iter_rows(values_only=True):
        if isinstance(r[0],str) and r[0].strip() in DAYMAP: day=DAYMAP[r[0].strip()]
        cells=[str(x) if x is not None else '' for x in r]
        mi=[i for i,c in enumerate(cells[:3]) if re.match(r'\d{5}E\d\dM\d\d',c)]
        if not mi or day is None: continue
        m=re.match(r'(\d{5}E\d\dM\d\d)',cells[mi[0]]).group(1)
        for k,a in enumerate(['CF','TC','TN','CB']):
            req,fab=r[7+2*k],r[8+2*k]
            req=req if isinstance(req,(int,float)) else 0; fab=fab if isinstance(fab,(int,float)) else 0
            if req-fab>0: out[(m,a,day)]+=int(req-fab)
    return out
if __name__=='__main__':
    n=need(); S=json.load(open('sched.json')); DAYS=list(S)
    order=['Sat 28-Nov','Sun 29-Nov','Mon 30-Nov']+DAYS
    cut=collections.defaultdict(int)
    for d,v in S.items():
        for u in v: cut[(u['model'],u['assy'],d)]+=u['units']
    print('tracker open need total',sum(n.values()),'plan cut',sum(cut.values()))
    keys=sorted({(m,a) for m,a,_ in n}|{(m,a) for m,a,_ in cut})
    for m,a in keys:
        nd=[(d,n.get((m,a,d),0)) for d in order if n.get((m,a,d),0)]
        ct=[(d,cut.get((m,a,d),0)) for d in DAYS if cut.get((m,a,d),0)]
        print(m,a,'need',nd,'cut',ct)

def sets_by_day(S, nd=None):
    """Complete sets per (model, day): a set is complete on the day its last required assembly is cut.
    Required = assemblies planned this week + assemblies with an open tracker need that are not planned (they block the set)."""
    import pandas as pd
    nd = need() if nd is None else nd; DAYS = list(S)
    U = pd.DataFrame([dict(day=d, **u) for d, v in S.items() for u in v]); out = []
    for m, g in U.groupby('model', sort=False):
        asy = set(g.assy) | {a for (mm, a, _), v in nd.items() if mm == m and v > 0}
        done = 0
        for d in DAYS:
            cum = min(g[(g.assy == a) & (g.day.map(DAYS.index) <= DAYS.index(d))].units.sum() for a in asy)
            if cum - done: out.append(dict(model=m, day=d, sets=int(cum - done)))
            done = cum
    return pd.DataFrame(out, columns=['model', 'day', 'sets'])

ORDER = ['Sat 28-Nov', 'Sun 29-Nov', 'Mon 30-Nov', 'Tue 01-Dec', 'Wed 02-Dec', 'Thu 03-Dec']
def need_rank(m, a, nd=None):
    """Index of the earliest FAB day with an open tracker need for (model, assy); 99 = no need this week (latest)."""
    nd = need() if nd is None else nd
    ds = [ORDER.index(d) for (mm, aa, d), v in nd.items() if mm == m and aa == a and v > 0 and d in ORDER]
    return min(ds) if ds else 99
