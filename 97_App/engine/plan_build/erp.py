import re,glob,json,sys
LINE=re.compile(r'^(\s*)\[([^\]]+)\]\s*(.*?)\s{2,}([\d.,]+)\s+([A-Za-z/._\-]+)')
LINE2=re.compile(r'^(\s*)\[([^\]]+)\]\s*(.*)$')
ASM={'058':'CF Core Frame','022':'TN Tank','051':'TC Top Cover','024':'CB Cable Box','052':'MB Mono/Link Box','036':'FF Fins','045':'Earthing/Lug','118':'Bushing Plate/Flange','032':'Pipe Conn.','027':'AR Arrester Bracket','137':'Trunk','035':'Conservator','046':'Marshalling Box','049':'Support Plate','040':'Flange','037':'Cover','029':'Wheel/Base'}
def parse(fn):
  L=open(fn,errors='ignore').read().split('\n')
  i0=next((i for i,l in enumerate(L) if re.search(r'\[(FG|FA|FB)-',l)),None)
  if i0 is None: return None
  out=[];stack=[];fa_seen=False   # entries: dict(ind, node(FB dict or None), ci=first child indent, nested=bool, fa=FA/FG line)
  for l in L[i0:]:
    m=LINE.match(l)
    if not m:
      m2=LINE2.match(l)
      if not m2: continue
      ind,code,desc=m2.groups(); qty=None; uom=''
    else:
      ind,code,desc,qty,uom=m.groups(); qty=float(qty.replace(",",""))
    code=code.strip(); i=len(ind)
    isasm=code.startswith('FB-') or re.match(r'(FA|CC|CO|WI|MH|FG|LV|HV)-',code)
    if isasm:
      if re.match(r'(FA|FG)-',code): stack.clear(); fa_seen=True
      while stack and stack[-1]['ind']>=i: stack.pop()
    if not isasm:
      # close nested sub-assemblies (FB under FB) once a line comes back left of their children
      while stack and stack[-1]['nested'] and stack[-1]['ci'] is not None and i<stack[-1]['ci']: stack.pop()
    if stack and stack[-1]['ci'] is None: stack[-1]['ci']=i
    if isasm:
      node=None
      if code.startswith('FB-'):
        par=next((e['node'] for e in reversed(stack) if e['node'] is not None),None)
        node={'code':code,'a3':code[3:6],'desc':desc.strip(),'qty':qty,'mat':[],'parent':par,
              'in_fa':any(e.get('fa') for e in stack)}; out.append(node)
      nested=bool(node) and any(e['node'] is not None for e in stack)
      stack.append(dict(ind=i,node=node,ci=None,nested=nested,fa=bool(re.match(r'(FA|FG)-',code)))); continue
    owner=next((e['node'] for e in reversed(stack) if e['node'] is not None),None)
    if owner is None and out: owner=out[-1]  # old sequential behaviour as fallback
    # earthing lug 045 only owns its SS strip + fasteners; anything else listed after it belongs to the parent
    if owner is not None and owner['a3']=='045' and owner.get('parent') is not None and not re.match(r'T-SSS|C-CON-',code):
      owner=owner['parent']
    if owner is not None: owner['mat'].append((code,desc.strip(),qty,uom))
  # D073 fix: a Complete Design PDF may print a sub-assembly BOM on its own (before the FA tree) AND inside the FA tree
  # (14006E16M16: LV link box FB-052-00003D15 with FB-068 / FB-052-00003S14 -> every part and ERP sheet counted twice).
  # An FB printed outside the FA tree is dropped when the same FB code is inside the FA tree; FBs found only outside stay.
  if fa_seen:
    infa={n['code'] for n in out if n['in_fa']}
    out=[n for n in out if n['in_fa'] or n['code'] not in infa]
  return out
if __name__=='__main__':
  r=parse(sys.argv[1])
  for a in r:
    print(a['code'],a['qty'],a['desc'][:60])
    for m in a['mat']: print('    ',m)
