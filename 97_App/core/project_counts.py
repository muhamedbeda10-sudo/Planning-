"""The counts of the projects' parts by an Excel file, in place of typing them on each project: the same answers, the same rules
(projects.answer), another way in.

- template(): one row per part of every project whose newest version waits to be confirmed, with a small drawing of the part and what is
  known of it already; workbook() writes them as an .xlsx.
- apply(): the filled file. A cell left empty says nothing, so a file may be filled piece by piece and sent again: a row that says what
  stands already changes nothing. 0 pieces = the outline is no part of the unit. A row that cannot be taken refuses the WHOLE file, and the
  report names each. dry_run (the default) says what the file would do and writes nothing.
It confirms nothing: a person looks at a project and presses Confirm."""
import io, math
from . import projects
from .cut_import import _text, _units, read_file

COLS = ('model', 'version', 'no', 'thickness_mm', 'material', 'length_mm', 'width_mm', 'holes', 'machine', 'assembly', 'pieces', 'name', 'key', 'seen')
FILL = ('thickness_mm', 'material', 'machine', 'assembly', 'pieces', 'name')          # what a person may write; the rest says which part it is
SHEET, WHAT = 'Counts', "the projects' counts"
MAX_OPEN = 120 * 1024 * 1024                        # unpacked: some 4,000 parts with their pictures are 10 MB
WORDS = {'TN': 'TN', 'TANK': 'TN', 'TC': 'TC', 'TOP COVER': 'TC', 'CF': 'CF', 'CORE FRAME': 'CF', 'CB': 'CB', 'CABLE BOX': 'CB'}
SAID = {'laser': 'laser', 'saw': 'saw', 'none': 'none', 'not cut': 'none'}
PIC = 56                                            # px


def _standing(cfg, model):
    """(the newest version, its confirmed list or None, its parts as they stand, [part that a person took out], its answers)"""
    v = projects._versions(model)[-1]; done = projects._load(projects._at(model, v, 'confirmed.json'))
    x = done or projects._look(cfg, model, v)
    return v, done, x['parts'], x['out'], projects._answers(model, v)


def template(cfg, model=None):
    """[{COLS…, picture: the part}] of the projects that wait (model = that one alone, whose list must wait)"""
    names = [projects._model(model)] if model else projects.names()
    out = []
    for m in names:
        if not projects._versions(m): raise FileNotFoundError(f'{m} has no drawing yet')
        v, done, parts, gone, answers = _standing(cfg, m)
        if done and model: raise RuntimeError(f'{m} is confirmed already: press Change the list on its page first')
        if done: continue
        off = {p['key'] for p in gone}
        for n, p in enumerate(sorted([*parts, *gone], key=lambda p: (p['key'] in off, p['thickness'] or 0, -p['length'], -p['width'])), 1):
            out.append(dict(model=m, version=v, no=n, thickness_mm=p['thickness'], material=p['material'], length_mm=round(p['length'], 1), width_mm=round(p['width'], 1), holes=p['holes'], machine=p['machine'],
                            assembly=p['group'], pieces=0 if p['key'] in off else p['pieces'], name=p['name'], key=p['key'], seen=(answers.get('part:' + p['key']) or {}).get('rev', 0), picture=p))
    if not out: raise FileNotFoundError('No project waits for its counts: upload a drawing first')
    return out


def _picture(p):
    """the part as a small picture"""
    from PIL import Image, ImageDraw
    from .project_library import _points
    x1, y1, x2, y2 = p['box']; k = 3; side = PIC * k; s = (side - 6 * k) / max(x2 - x1, y2 - y1, 1e-6)
    at = lambda q: (side / 2 + (q[0] - (x1 + x2) / 2) * s, side / 2 - (q[1] - (y1 + y2) / 2) * s)
    im = Image.new('L', (side, side), 255); d = ImageDraw.Draw(im)
    for c in (p['outline'], *p['inside']):
        pts = [at(q) for q in _points(c)]
        if len(pts) > 1: d.line(pts + pts[:1], fill=0, width=k)
    f = io.BytesIO(); im.resize((PIC, PIC), Image.LANCZOS).quantize(8).save(f, 'PNG', optimize=True); f.seek(0)
    return f


def workbook(rows):
    """template()'s rows as the bytes of an .xlsx: the cells to fill are yellow, the texts are text"""
    import openpyxl
    from openpyxl.drawing.image import Image
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.worksheet.datavalidation import DataValidation
    wb = openpyxl.Workbook(); ws = wb.active; ws.title = SHEET
    head = ('picture', *COLS); ws.append(head); ws.freeze_panes = 'D2'; fill = PatternFill('solid', fgColor='FFF2CC')
    for c in ws[1]: c.font = Font(bold=True)
    for i, r in enumerate(rows, 2):
        ws.row_dimensions[i].height = PIC * .75 + 3
        for j, col in enumerate(COLS, 2):
            c = ws.cell(i, j, r[col]); c.alignment = Alignment(vertical='center')
            if isinstance(r[col], str): c.data_type = 's'; c.number_format = '@'
            if col in FILL: c.fill = fill
        ws.add_image(Image(_picture(r['picture'])), f'A{i}')
    letter = lambda col: ws.cell(1, head.index(col) + 1).column_letter
    for col, words in (('assembly', projects.GROUPS), ('material', projects.MATERIALS), ('machine', projects.MACHINES)):
        v = DataValidation(type='list', formula1='"' + ','.join(words) + '"', allow_blank=True, showErrorMessage=True); ws.add_data_validation(v); v.add(f'{letter(col)}2:{letter(col)}{len(rows) + 1}')
    v = DataValidation(type='whole', operator='between', formula1='0', formula2=str(projects.MOST_PIECES), allow_blank=True, showErrorMessage=True, error='A whole number; 0 = not a part of the unit')
    ws.add_data_validation(v); v.add(f"{letter('pieces')}2:{letter('pieces')}{len(rows) + 1}")
    for col, w in dict(picture=9, model=15, version=8, no=5, thickness_mm=13, material=10, length_mm=11, width_mm=10, holes=7, machine=9, assembly=10, pieces=8, name=26, key=22, seen=6).items(): ws.column_dimensions[letter(col)].width = w
    ws.auto_filter.ref = f'B1:{ws.cell(1, len(head)).column_letter}{len(rows) + 1}'
    out = io.BytesIO(); wb.save(out)
    return out.getvalue()


def _number(v):
    if isinstance(v, bool): return None
    try: n = float(_text(v))
    except ValueError: return None
    return n if math.isfinite(n) else None


def _wanted(x, p, out, said):
    """a row of the file against its part as it stands -> the answer it gives, {} where it says nothing new. ValueError: it cannot be taken.
    said = what a person answered of the part before: a count that waits for another answer is not on the part yet"""
    now = lambda k: said.get(k) if p.get(k) is None else p[k]
    v = {}; group = _text(x['assembly']); material = _text(x['material']).upper(); machine = _text(x['machine']).lower()
    if group:
        if group.upper() not in WORDS: raise ValueError(f'the assembly is one of {", ".join(projects.GROUPS)}, not {group[:20]!r}')
        group = WORDS[group.upper()]
        if group != now('group'): v['group'] = group
    if _text(x['pieces']):
        n = _units(x['pieces'])
        if n is None or not 0 <= n <= projects.MOST_PIECES: raise ValueError(f"the pieces are a whole number from 0 to {projects.MOST_PIECES}, not {_text(x['pieces'])[:20]!r}")
        if n == 0: return {} if out else dict(out=True)
        if out: v['out'] = False
        if out or n != now('pieces') or 'group' in v: v['pieces'] = n
        if not (group or now('group')): raise ValueError('it has pieces and no assembly')
        if 'pieces' in v: v['group'] = group or now('group')
    elif out: return {}                                      # taken out, and nothing said against it
    if _text(x['thickness_mm']):
        t = _number(x['thickness_mm'])
        if t is None: raise ValueError(f"the thickness is a number, not {_text(x['thickness_mm'])[:20]!r}")
        if now('thickness') is None or abs(t - now('thickness')) > 1e-6 or material and material != now('material'):
            if not (material or now('material')): raise ValueError('it has a thickness and no material')
            v.update(thickness=t, material=material or now('material'))
    elif material and material != now('material'): raise ValueError('it has a material and no thickness')
    if machine:
        if machine not in SAID: raise ValueError(f'the machine is one of {", ".join(projects.MACHINES)}, not {machine[:20]!r}')
        if SAID[machine] != p['machine']: v['machine'] = SAID[machine]
    name = _text(x['name'])
    if name and name != p['name']: v['name'] = name
    return v


def apply(cfg, body, dry_run=True):
    """the filled file on the projects -> dict(ok, dry_run, applied, errors [{row (in the sheet, None = the file), model, error}], projects [{model,
    version, parts (that change), open_before, open_after (questions)}], same (rows that change nothing)). ok False = refused: nothing is written."""
    rep = dict(ok=False, dry_run=bool(dry_run), applied=False, errors=[], projects=[], same=0)
    try: given = read_file(body or b'', COLS, SHEET, WHAT, MAX_OPEN)
    except ValueError as e: return dict(rep, errors=[dict(row=None, model='', error=str(e))])
    if not given: return dict(rep, errors=[dict(row=None, model='', error='The file has no rows')])
    with projects._L:                                        # read, checked and written on the same answers
        errors, by, same, rowed, data = [], {}, 0, {}, projects.rows(cfg)
        for i, x in given:
            m = _text(x['model'])
            try:
                if m not in by:
                    if not projects.MODEL.fullmatch(m) or not projects._versions(m): raise ValueError(f'{m[:20] or "this row"} is no project here')
                    v, done, parts, gone, answers = _standing(cfg, m)
                    by[m] = dict(version=v, done=done, parts={p['key']: p for p in parts}, gone={p['key']: p for p in gone}, answers=answers, found=projects._load(projects._at(m, v, 'read.json')), give=[])
                b = by[m]; key = _text(x['key'])
                if (m, key) in rowed: raise ValueError(f'this part is in the file twice, in row {rowed[m, key]} too')
                rowed[m, key] = i
                if _units(x['version']) != b['version']: raise ValueError(f"the file is of version {_text(x['version'])[:10] or '(none)'}, the newest drawing is version {b['version']}: download the counts again")
                p = b['parts'].get(key) or b['gone'].get(key)
                if p is None: raise ValueError('the project has no such part any more: download the counts again')
                was = b['answers'].get('part:' + key) or {}
                want = _wanted(x, p, key in b['gone'], was.get('value') or {})
                if not want: same += 1; continue
                if b['done']: raise ValueError('this project is confirmed: press Change the list on its page first')
                if _units(x['seen']) != was.get('rev', 0): raise ValueError('this part was answered on the page after the file was made, and the file says another thing: download the counts again')
                projects._checked('part:' + key, want, b['found'], data, m)
                b['give'].append(dict(key='part:' + key, seen=was.get('rev', 0), value=want))
            except ValueError as e: errors.append(dict(row=i, model=m, error=str(e)))
        rep['same'] = same
        if errors: return dict(rep, errors=errors)
        new = {}
        for m, b in by.items():
            if not b['give']: continue
            now = new[m] = projects._answered(cfg, m, b['version'], b['give'])
            rep['projects'].append(dict(model=m, version=b['version'], parts=len(b['give']), open_before=len(projects._look(cfg, m, b['version'])['questions']), open_after=len(projects._look(cfg, m, b['version'], now)['questions'])))
        if not dry_run:
            for m, now in new.items(): projects._save(projects._at(m, by[m]['version'], 'answers.json'), now)
    return dict(rep, ok=True, applied=not dry_run)
