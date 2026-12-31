"""The paper of a cutting program, one A4 page each: its sheet with every piece lettered by its order and numbered by its part, the
table that says what they are, and the places to write what happened. The letters and numbers say everything, so black and white
print loses nothing; the colours are the same orders again."""
import io, re, threading

FACES = ('#9ecae1', '#fdc086', '#a1d99b', '#d4b9da', '#f4a6a0', '#fff2a8', '#b3ded8', '#e0cfb8', '#c6c9e8', '#d9d9d9')
W, H, M = 210.0, 297.0, 11.0                    # mm
_LOCK = threading.Lock()                        # matplotlib draws one figure at a time


def pdf(programs):
    """programs = [(today._public(...) with plan_name and title, [(label, shape in mm)])] -> the PDF's bytes"""
    from matplotlib.backends.backend_pdf import PdfPages
    from matplotlib.figure import Figure
    import matplotlib
    out = io.BytesIO()
    # the image has Liberation, every matplotlib brings DejaVu; real font files in the PDF, so a printer takes them as they are
    with _LOCK, matplotlib.rc_context({'font.family': ['Liberation Sans', 'DejaVu Sans'], 'pdf.fonttype': 42}), PdfPages(out, metadata=dict(Title='Cutting programs', Creator='ATC Planner')) as book:
        for p, shapes in programs:
            rows = list(p['parts']); page = 1
            while True:
                f = Figure(figsize=(W / 25.4, H / 25.4)); ax = f.add_axes((0, 0, 1, 1)); ax.set_xlim(0, W); ax.set_ylim(H, 0); ax.axis('off')
                y = _head(ax, p, page); y = _sheet(ax, p, shapes, y) if page == 1 else y
                rows = _table(ax, p, rows, y); _foot(ax, p, page, bool(rows)); book.savefig(f)
                if not rows: break
                page += 1
    return out.getvalue()


def _t(ax, x, y, s, size=9, **kw): return ax.text(x, y, s, fontsize=size, va=kw.pop('va', 'baseline'), color=kw.pop('color', '#111'), parse_math=False, **kw)


def _day(iso):
    import datetime as dt
    return dt.date.fromisoformat(iso).strftime('%a %d %b %Y')


def _head(ax, p, page):
    _t(ax, M, 17, p['name'], 19, weight='bold'); _t(ax, W - M, 14, f"{p['title']}", 12, weight='bold', ha='right'); _t(ax, W - M, 19.5, _day(p['day']), 10, ha='right')
    a, b = p['sheet'].split('x')
    _t(ax, M, 25.5, f"{p['material']} {p['thk']:g} mm   ·   {a} × {b}   ·   cut {p['runs']} time{'s'[:p['runs'] != 1]}", 13, weight='bold')
    said = f"{p['pieces']} pieces a sheet" + (f"   ·   about {p['minutes']:.0f} min a sheet (estimate)" if p['minutes'] else '') + (f"   ·   {p['cut']} cut already" if p['cut'] else '') + (f'   ·   page {page}' if page > 1 else '')
    _t(ax, M, 31, said, 9.5)
    if page == 1 and p.get('turn'):
        n = sum(c['units'] for c in p['closes']); text = f"{p['turn']} of {p['of']} on this laser" + (f"   ·   makes {n} assembl{'y' if n == 1 else 'ies'} whole: " + ', '.join(f"{c['units']} {c['assy']} {c['model']}" for c in p['closes']) if n else '')
        _t(ax, M, 36, text if len(text) <= 118 else text[:117] + '…', 9)
    if (p['check'] or p['old']) and page == 1:
        _t(ax, W - M, 31, 'NO READY FILE: make its DXF files again' if p['old'] else f"NOT READY: {p['check']} piece{'s'[:p['check'] != 1]} without a drawing", 9, weight='bold', ha='right')
    if p.get('near') and page == 1:
        _t(ax, W - M, 25.5, f"CHECK: {p['near']} place{'s'[:p['near'] != 1]} with two cuts less than 2 mm apart", 9, weight='bold', ha='right')
    return 41 if page == 1 and p.get('turn') else 36


def _sheet(ax, p, shapes, y0):
    """the sheet lying, turned a quarter (never mirrored), and the corner that is 0,0 in the cutting file"""
    from matplotlib.patches import PathPatch, Rectangle
    from matplotlib.path import Path
    from shapely.affinity import affine_transform
    from shapely.geometry import box
    a, b = (float(x) for x in p['sheet'].split('x')); k = min((W - 2 * M) / b, 105 / a); x0 = (W - b * k) / 2
    # file (x, y), y up -> page (y, x), y down: a quarter turn of the sheet as it is seen on the machine's screen
    put = lambda g: affine_transform(g, [0, k, k, 0, x0, y0])
    face = {o['letter']: FACES[i % len(FACES)] for i, o in enumerate(p['orders'])}
    ax.add_patch(Rectangle((x0, y0), b * k, a * k, fc='white', ec='#111', lw=1.6, zorder=1))
    for label, g in shapes:
        g = put(g); letter = label.rstrip('0123456789')
        for q in getattr(g, 'geoms', [g]):
            v, c = [], []
            for ring in [q.exterior, *q.interiors]:
                xy = list(ring.coords); v += xy; c += [Path.MOVETO] + [Path.LINETO] * (len(xy) - 2) + [Path.CLOSEPOLY]
            ax.add_patch(PathPatch(Path(v, c), fc=face[letter], ec='#222', lw=.45, zorder=2))
        # the label in the middle of the piece, else where it is widest, upright or along it, as large as it fits
        g = max(getattr(g, 'geoms', [g]), key=lambda q: q.area); at = [g.centroid, _inside(g)]; c, size, turn = at[1], 3.2, 0
        for s in (13, 11, 9.5, 8, 7, 6, 5, 4.2):
            w, h = len(label) * s * .26, s * .33
            fit = next(((o, r) for o in at for r, (dx, dy) in ((0, (w, h)), (90, (h, w))) if g.covers(box(o.x - dx / 2, o.y - dy / 2, o.x + dx / 2, o.y + dy / 2))), None)
            if fit: (c, turn), size = fit, s; break
        ax.text(c.x, c.y, label, fontsize=size, ha='center', va='center_baseline' if not turn else 'center', rotation=turn, color='#000', weight='bold', zorder=3)
    ax.plot([x0 - 1.6, x0 - 1.6, x0 + 5], [y0 + 5, y0 - 1.6, y0 - 1.6], color='#111', lw=1.2); _t(ax, x0 + 6, y0 - .9, '0,0', 6.5)
    return y0 + a * k + 4


def _inside(g):
    """a point well inside a shape"""
    from shapely import maximum_inscribed_circle
    import shapely
    try: return shapely.get_point(maximum_inscribed_circle(g, tolerance=.3), 0)
    except shapely.errors.GEOSException: return g.representative_point()


def _named(r):
    """the part's name without the size it repeats: the size has its own column"""
    m = re.fullmatch(r'(.+?)\s*\((\d+)×(\d+)\)', r['part'])
    return m[1] if m and sorted(map(int, m.groups()[1:])) == sorted((round(r['L']), round(r['W']))) else r['part']


COLS = (('', 0, 'left'), ('Model', 12, 'left'), ('MO', 40, 'left'), ('Part', 72, 'left'), ('Size, mm', 161, 'right'), ('A sheet', 175, 'right'), ('In all', 188, 'right'))
FOOT = H - 19


def _table(ax, p, rows, y):
    """the parts that fit on the page; -> the rest"""
    from matplotlib.patches import FancyBboxPatch
    room = FOOT - 3 - y - 5; h = max(3.8, min(5.6, room / max(1, len(rows)))); n = int(room // h + 1e-6)
    for name, x, ha in COLS: _t(ax, M + x, y + 3.4, name, 7.5, ha=ha, color='#444')
    ax.plot([M, W - M], [y + 4.8] * 2, color='#111', lw=.8); face = {o['letter']: FACES[i % len(FACES)] for i, o in enumerate(p['orders'])}
    s = min(8.5, h * 1.75); y += 5
    for r in rows[:n]:
        b = y + h * .72
        ax.add_patch(FancyBboxPatch((M + .4, y + h * .12), 8.6, h * .76, boxstyle='round,pad=0,rounding_size=.7', fc=face[r['label'].rstrip('0123456789')], ec='none'))
        _t(ax, M + 4.7, b, r['label'], s, weight='bold', ha='center')
        name = f"{r['assy']} · {_named(r)}"; name = name if len(name) <= 52 else name[:51] + '…'
        for (_, x, ha), v in zip(COLS[1:], (r['model'], r['mo'] or '—', name, f"{r['L']:.0f} × {r['W']:.0f}", r['qty'], r['qty'] * p['runs'])): _t(ax, M + x, b, str(v), s if ha == 'right' or x != 72 else min(s, 8), ha=ha)
        y += h; ax.plot([M, W - M], [y] * 2, color='#ccc', lw=.4)
    return rows[n:]


def _foot(ax, p, page, more):
    if more: _t(ax, W - M, FOOT, 'the other parts are on the next page', 8, ha='right')
    else:
        for x, w, end, what in ((0, 13, 33, 'Started'), (37, 11, 68, 'Ended'), (72, 32, 116, f"Sheets cut (of {p['runs']})"), (120, 14, 147, 'Minutes'), (151, 10, 188, 'Name')):
            _t(ax, M + x, H - 13, what, 9); ax.plot([M + x + w + 1, M + end], [H - 12.6] * 2, color='#111', lw=.7)
    _t(ax, M, H - 6.5, f"{p['plan_name']}   ·   {p['id']}   ·   {p['file'] or 'no cutting file'}", 6.8, color='#444')
