import clroot as _CLR  # D059 portable paths
import openpyxl, json, collections
wb=openpyxl.load_workbook(_CLR.INPUTS + '/cutting_plan_old/Cutting_Plan_W48_TX_Official_EN.xlsx',data_only=True)
S=collections.OrderedDict()
for n in wb.sheetnames[2:]:
    ws=wb[n]; seen={}
    for r in ws.iter_rows(values_only=True):
        if isinstance(r[0],int) and r[1] and str(r[1]).startswith('Bodor'):
            key=(r[4],r[5],r[6],r[7]); u=r[9]
            seen.setdefault(key,set()).add(u)
    S[n]=[dict(model=k[0],so=k[1],mo=k[2],assy=k[3],units=max(v)) for k,v in seen.items()]
    bad={k:v for k,v in seen.items() if len(v)>1}
    if bad: print('multi',n,bad)

for d,rows in S.items():
    t=collections.Counter()
    for r in rows: t[r['assy']]+=r['units']
    print(d,dict(t))
json.dump(S,open('sched.json','w', newline='\n'),indent=1)
