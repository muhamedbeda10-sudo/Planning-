import clroot as _CLR  # D059 portable paths
import openpyxl, html, re, sys
wb=openpyxl.load_workbook(_CLR.CL + '/90_Plans/Cutting_Plan_W48_TX_v2_BOM.xlsx',data_only=True)
E=lambda v: '' if v is None else html.escape(str(v)).replace('\n','<br>')
def isnum(v): return isinstance(v,(int,float)) or (isinstance(v,str) and re.fullmatch(r'[\d.\- x]+|-',v or ''))
def td(v,cls=''):
    c='num' if isnum(v) else ''
    if cls: c=(c+' '+cls).strip()
    if isinstance(v,float): v=f'{v:.2f}'
    return f'<td class="{c}">{E(v)}</td>' if c else f'<td>{E(v)}</td>'
def table(hdr,rows,cls=''):
    h=''.join(f'<th>{E(x)}</th>' for x in hdr)
    return f'<div class="tw"><table class="{cls}"><thead><tr>{h}</tr></thead><tbody>{"".join(rows)}</tbody></table></div>'
def doc(t2):
    return f'<header class="doc"><div class="t1">TRANSFORMER CUTTING PLAN - WEEK 48</div><div class="t2">{E(t2)}</div><div class="t3">Department: Cutting - Steel Fabrication <span>|</span> Issue date: 01-Dec-2026 <span>|</span> v2 (BOM based)</div></header>'
def rows_of(ws): return [list(r) for r in ws.iter_rows(values_only=True)]
out=[]
days=wb.sheetnames[2:]
nav='<nav class="tabs"><a href="#summary">Summary</a>'+''.join(f'<a href="#d{i}">{E(d)}</a>' for i,d in enumerate(days))+'</nav>'
# summary
R=rows_of(wb['Summary']); i=4
def take(start,ncol):
    hdr=[x for x in R[start][:ncol]]; body=[]; k=start+1
    while k<len(R) and R[k][0] not in (None,''):
        body.append(R[k][:ncol]); k+=1
    return hdr,body,k
s='<section class="page" id="summary">'+doc('Tue 01-Dec-2026 to Thu 03-Dec-2026')
hdr,body,k=take(4,5)
s+='<h2>Complete sets</h2>'+table(hdr,[('<tr class="tot">' if str(b[0]).startswith('Total') else '<tr>')+''.join(td(x if x is not None else '') for x in b)+'</tr>' for b in body])
k+=1; 
while R[k][0] is None or not str(R[k][0]).startswith('Sheets required'): k+=1
hdr,body,k=take(k+1,7)
s+='<h2>Sheets required (Bodor) by material, thickness and size</h2>'+table(hdr,[('<tr class="tot">' if str(b[0]).startswith('Total') else '<tr>')+''.join(td(x if x is not None else '') for x in b)+'</tr>' for b in body])
while not (R[k][0] and str(R[k][0]).startswith('Machine summary')): k+=1
hdr,body,k=take(k+1,6)
s+='<h2>Machine summary</h2>'+table(hdr,['<tr>'+''.join(td(x) for x in b)+'</tr>' for b in body])
s+='</section>'; out.append(s)
U=rows_of(wb['Units Summary'])
units={r[0]:r for r in U[5:] if r[0]}
NAMES={'TN':'Tank','CB':'Cable Box','TC':'Top Cover','CF':'Core Frame','SET':'Complete sets','FF':'Fin panels'}
for di,d in enumerate(days):
    R=rows_of(wb[d]); s=f'<section class="page" id="d{di}">'+doc(R[1][0].replace('    ','  '))
    cards=''
    for code in ['TN','CB','TC','CF','SET','FF']:
        v=units[code][2+di]
        cards+=f'<div class="card{" tot" if code=="SET" else ""}"><div class="ch"><b class="code">{code}</b><span>{NAMES[code]}</span></div><div class="big num">{E(v)}</div><div class="cs">{"panels" if code=="FF" else "units"}</div></div>'
    s+='<h2>Units to cut</h2><div class="cards">'+cards+'</div>'
    k=4; hdr=R[k+1][1:6]; body=[]; k+=2
    while R[k][1]!='Total': body.append('<tr>'+''.join(td(x) for x in R[k][1:6])+'</tr>'); k+=1
    body.append('<tr class="tot"><td>Total</td><td></td><td></td><td></td>'+td(R[k][5])+'</tr>')
    s+='<div class="keep"><h2>Sheets to issue (Bodor)</h2>'+table(hdr,body,'sheets')+'</div>'
    # parts
    while R[k][0]!='Bodor parts': k+=1
    hdr=R[k+1][:14]; k+=2; body=[]; band=0; prev=None
    def flush(): pass
    while k<len(R) and R[k][0]!='Hegstar / Saw (profiles, flat bar, rod)':
        r=R[k]
        if isinstance(r[0],str) and ' mm  -  ' in r[0]: body.append(f'<tr class="grp"><td colspan="14">{E(r[0])}</td></tr>'); prev=None
        elif r[0]=='Subtotal sheets': body.append(f'<tr class="tot"><td colspan="12">Subtotal sheets</td>{td(r[12])}<td></td></tr>')
        elif isinstance(r[0],int):
            key=(r[5],r[7])
            if prev is not None and key!=prev: band=(band+1)%4
            if prev is None: band=1
            prev=key
            cells=''.join(td(x if x is not None else '', 'mo' if j in(6,7) else ('part' if j==9 else ('chk' if j==13 else ''))) for j,x in enumerate(r[:14]))
            body.append(f'<tr class="b{band}">'+cells+'</tr>')
        k+=1
    s+='<h2>Bodor parts</h2>'+table(hdr,body,'plan')
    for title,stop in [('Hegstar / Saw (profiles, flat bar, rod)','Fin machine (corrugated fins)'),('Fin machine (corrugated fins)',None)]:
        while R[k][0]!=title: k+=1
        hdr=R[k+1][:11]; k+=2; body=[]; prev=None; band=1
        while k<len(R) and R[k][0] not in (None,stop):
            r=R[k]
            if isinstance(r[0],int):
                key=(r[1],r[2],r[4])
                if prev is not None and key!=prev: band=(band+1)%4
                prev=key
                body.append(f'<tr class="b{band}">'+''.join(td(x if x is not None else '','mo' if j in(3,4) else ('part' if j==6 else ('chk' if j==10 else ''))) for j,x in enumerate(r[:11]))+'</tr>')
            else:
                body.append(f'<tr class="tot"><td colspan="9">{E(r[0])}</td>{td(r[9])}<td></td></tr>')
            k+=1
        s+=f'<h2>{E(title)}</h2>'+table(hdr,body,'plan')
    s+='</section>'; out.append(s)
head=open('head.html').read().replace('<title>Transformer Cutting Plan W48</title>','<title>Transformer Cutting Plan W48</title>')
page=head+'<main class="wrap">'+nav+''.join(out)+'</main>'
open(_CLR.CL + '/90_Plans/cutting-plan-w48-v2.html','w', newline='\n').write(page)
pr=page.replace('<main class="wrap">','<script>document.body.classList.add("print")</script><main class="wrap">').replace('<nav class="tabs">','<nav class="tabs" hidden>')
open('print.html','w', newline='\n').write('<!doctype html><html><head><meta charset=utf-8></head><body>'+pr+'</body></html>')
print(len(page))
