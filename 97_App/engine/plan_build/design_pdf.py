# Complete Design PDFs (E:\Design, READ-ONLY) -> pipeline inputs for build.py / cf_pdf.py / parts.py  (D072, W49 models)
#   text M..  : txtp_<M>.txt = pypdf layout text of the model's Complete Design PDF (raw; cf_pdf.py reads it next to txt_<M>.txt)
#               txt_<M>.txt  = the same text with the page-continuation indent fix, ONLY when no stored txt_<M>.txt exists
#               (the stored txt files are the ERP-tree source build.py has always used; they are never overwritten).
#               Validated: the fixed text gives the same build.py A/B rows as the stored txt for 48 of 52 models (4 = no PDF / other rev).
#   tank M..  : 022 tank BOM table printed on the drawing pages (rows glued into one text run per row, e.g. the 14004 USS corrugated
#               tank) -> tank_extra.json key '022-<M>' (rows = dict(qty,item,drawing,desc,material,size,src)). Only the visible page box
#               is read (a 14004 sheet also carries an off-page copy of another list). Existing keys are never overwritten.
# Design root: env DESIGN_ROOT (default E:\Design\Design Confirmation Folder). Parallel over models, deterministic output.
import os, re, sys, json
from concurrent.futures import ProcessPoolExecutor
ROOT = os.environ.get('DESIGN_ROOT') or r'E:\Design\Design Confirmation Folder'
NL, FF = chr(10), chr(12)
HERE = os.path.dirname(os.path.abspath(__file__))


def pdf_for(model):
    """Complete Design PDF of a model: <root>/<kVA top>/<family>/<E..M..>/, name has 'Compl'/'Copl' + the model id; highest -R wins."""
    d = os.path.join(ROOT, model[:2], model[:5], model[5:])
    best = None
    for n in (sorted(os.listdir(d)) if os.path.isdir(d) else []):
        if not n.lower().endswith('.pdf') or not re.search(r'co(m)?pl', n, re.I) or model.upper() not in n.upper(): continue
        r = re.search(r'-R(\d+)', n, re.I); k = (int(r.group(1)) if r else 0, n)
        if best is None or k > best[0]: best = (k, os.path.join(d, n))
    return best[1] if best else None


def _pypdf():
    import pypdf, logging
    from pypdf._configuration import CURRENT_CONFIGURATION, get_configuration
    CURRENT_CONFIGURATION.set(get_configuration().with_overwrites(stream_parsing_work_maximum_count=200_000_000))  # drawing pages = huge vector streams
    logging.getLogger('pypdf').setLevel(logging.ERROR)
    return pypdf


def raw_text(p):
    rd = _pypdf().PdfReader(p)
    return (NL + FF).join(pg.extract_text(extraction_mode='layout') for pg in rd.pages)


BR = re.compile(r'^( *)\[')


def fix_pages(txt):
    """pypdf layout maps x to text columns per page, so a BOM tree continued on the next page can come out 1 column off.
    erp.parse reads tree depth from the indentation -> shift that page's bracket lines back (only when exactly 1 column off)."""
    last = None; out = []
    for pg in txt.split(FF):
        L = pg.split(NL); first = next((len(m.group(1)) for m in map(BR.match, L) if m), None)
        off = (last - first) if (last is not None and first is not None and abs(last - first) == 1) else 0
        if off:
            L = [(' ' * off + l if off > 0 else l[1:] if l.startswith(' ') else l) if BR.match(l) else l for l in L]
        out.append(NL.join(L))
        lb = [len(m.group(1)) for m in map(BR.match, L) if m]
        if lb: last = lb[-1]
    return FF.join(out)


def text_job(m):
    p = pdf_for(m)
    if not p: return m, None, 'no Complete Design PDF'
    txt = raw_text(p)
    with open(os.path.join(HERE, f'txtp_{m}.txt'), 'w', encoding='utf-8', newline=NL) as fh: fh.write(txt)
    made = ''
    out = os.path.join(HERE, f'txt_{m}.txt')
    if not os.path.exists(out):
        with open(out, 'w', encoding='utf-8', newline=NL) as fh: fh.write(fix_pages(txt))
        made = ' + txt (new)'
    return m, os.path.relpath(p, ROOT), 'txtp' + made


# ---- glued table rows: "<size><std code><material><description><drawing no><item><qty>" + a separate "<net wt><unit wt>" run ----
MAT = r'(MS|SS|GI|CRC|AL|CU|M\.S|S\.S)'
ROW = re.compile(r'^(?P<size>.*?)(?P<code>(?:C|T|FB)-.+?)?' + MAT + r'(?P<rest>[A-Z].*?)(?P<digits>\d+)$')
WT = re.compile(r'^(\d+\.\d{2})(\d+\.\d{3})$')


def page_items(pg):
    out = []
    def v(text, cm, tm, fd, fs):
        t = text.strip()
        if t: out.append((round(tm[4] * cm[0] + tm[5] * cm[2] + cm[4], 1), round(tm[4] * cm[1] + tm[5] * cm[3] + cm[5], 1), t))
    pg.extract_text(visitor_text=v)
    return out


def glued_rows(pg, prev=0):
    W, H = float(pg.cropbox.width), float(pg.cropbox.height)
    it = [(x, y, t) for x, y, t in page_items(pg) if 0 <= x <= W and 0 <= y <= H]
    out = []
    for hx, hy in [(x, y) for x, y, t in it if t.endswith('ItemQty')]:
        wts = [(y, t) for x, y, t in it if abs(x - (hx + 37)) < 12 and y > hy and WT.match(t)]
        for y, x, t in sorted((y, x, t) for x, y, t in it if hx - 200 < x < hx and y > hy and ROW.match(t)):
            m = ROW.match(t); g = m.groupdict(); mat = m.group(3); digits = g['digits']
            w = min(wts, key=lambda a: abs(a[0] - y)) if wts else None
            net, unit = (float(WT.match(w[1]).group(1)), float(WT.match(w[1]).group(2))) if w and abs(w[0] - y) < 4 else (None, None)
            best = None
            for i in range(len(digits)):              # digits = <drawing tail?><item><qty>: item runs upward, qty = net / unit weight
                for j in range(i + 1, len(digits)):
                    pre, item, qty = digits[:i], int(digits[i:j]), int(digits[j:])
                    if digits[i] == '0' or digits[j] == '0' or qty == 0: continue
                    s = 0 if item == prev + 1 else 1 if prev < item <= prev + 5 else 9
                    if net and unit and unit >= 0.05: s += 0 if abs(net - qty * unit) <= 0.02 * max(net, 1) else 4
                    k = (s, len(pre), -j)
                    if best is None or k < best[0]: best = (k, pre, item, qty)
            if not best: continue
            _, pre, item, qty = best; prev = item
            desc = g['rest'] + pre; dm = re.search(r'(\d{3}-\d{4,5}D\d\d(?:-\d)?)$', desc)
            drw = dm.group(1) if dm else ''
            if drw: desc = desc[:dm.start()]
            out.append(dict(qty=float(qty), item=str(item), drawing=drw, desc=re.sub(r'\s+', ' ', desc).strip(), material=mat,
                            size=re.sub(r'\s+', ' ', g['size']).strip(), code=(g['code'] or '').strip(), net_kg=net, unit_kg=unit))
    return out, prev


def tank_job(m):
    """022 table of model m: drawing pages whose text names 022-<family><E..> and carry a glued BOM table, in page order."""
    p = pdf_for(m)
    if not p: return m, None, []
    rd = _pypdf().PdfReader(p); pre = '022-' + m[:8]; rows = []; prev = 0; pages = []
    for i, pg in enumerate(rd.pages):
        if pre not in pg.extract_text(): continue
        r, prev = glued_rows(pg, prev)
        if r: rows += r; pages.append(i + 1)
    src = f'Complete Design PDF {os.path.basename(p)} pages {pages} (visible BOM table, glued rows)'
    return m, src, [dict(qty=r['qty'], item=r['item'], drawing=r['drawing'], desc=r['desc'], material=r['material'], size=r['size'], src=src) for r in rows]


if __name__ == '__main__':
    cmd, ms = sys.argv[1], sys.argv[2:]
    with ProcessPoolExecutor(min(14, max(1, len(ms)))) as ex:
        if cmd == 'text':
            for m, src, what in ex.map(text_job, ms): print(m, src, what)
        elif cmd == 'tank':
            f = os.path.join(HERE, 'tank_extra.json'); TX = json.load(open(f))
            for m, src, rows in ex.map(tank_job, ms):
                k = '022-' + m
                if k in TX: print(k, 'already in tank_extra.json - kept'); continue
                if not rows: print(k, 'no glued 022 table found', src); continue
                TX[k] = rows; print(k, len(rows), 'rows', src)
            json.dump(TX, open(f, 'w', newline='\n'), indent=1)
