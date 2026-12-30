"""The counts of the projects' parts by an Excel file, in place of typing them on each project: the same answers, the same rules
(projects.answer), another way in.

- template(): one row per part of every project whose newest version waits to be confirmed, with a small drawing of the part and what is
  known of it already; workbook() writes them as an .xlsx.
- apply(): the filled file. A cell left empty says nothing, so a file may be filled piece by piece and sent again: what stands already
  changes nothing. 0 pieces = the outline is no part of the unit. A row that cannot be taken refuses the WHOLE file, and the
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
        said = lambda p: (answers.get('part:' + p['key']) or {}).get('value') or {}
        for n, p in enumerate(sorted([*parts, *gone], key=lambda p: (p['key'] in off, p['thickness'] or 0, -p['length'], -p['width'])), 1):
            out.append(dict(model=m, version=v, no=n, thickness_mm=p['thickness'], material=p['material'], length_mm=round(p['length'], 1), width_mm=round(p['width'], 1), holes=p['holes'], machine=_now(p, {})['machine'],
                            assembly=p['group'], pieces=0 if p['key'] in off else p['pieces'], name=_now(p, said(p))['name'], key=p['key'], seen=f"{(answers.get('part:' + p['key']) or {}).get('rev', 0)}/{'' if p['key'] in off else p['pieces'] or ''}/{p['group'] or ''}/{p['thickness'] or ''}", picture=p))
    if not out: raise FileNotFoundError('No project waits for its counts: upload a drawing first')
    return out


def _picture(p):
    """the part as a small picture"""
    from PIL import Image, ImageDraw
    from .project_library import _points
    x1, y1, x2, y2 = p['box']; k = 3; side = PIC * k; s = (side - 6 * k) / max(x2 - x1, y2 - y1, 1e-6)
    at = lambda q: (side / 2 + (q[0] - (x1 + x2) / 2) * s, side / 2 - (q[1] - (y1 + y2) / 2) * s)
    im = Image.new('L', (side, side), 255); d = ImageDraw.Draw(im)
    for c in (p['outline'], *p['inside'], *p['letters']):
        pts = [at(q) for q in _points(c)]
        if len(pts) > 1: d.line(pts + pts[:1], fill=0, width=k)
    f = io.BytesIO(); im.resize((PIC, PIC), Image.LANCZOS).quantize(8).save(f, 'PNG', optimize=True); f.seek(0)
    return f


def workbook(rows):
    """template()'s rows as the bytes of an .xlsx: the cells to fill are yellow, the texts are text"""
    import openpyxl
    from openpyxl.drawing.image import Image
    from openpyxl.drawing.spreadsheet_drawing import AnchorMarker, TwoCellAnchor
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.worksheet.datavalidation import DataValidation
    wb = openpyxl.Workbook(); ws = wb.active; ws.title = SHEET
    head = ('picture', *COLS); ws.append(head); ws.freeze_panes = 'D2'; fill = PatternFill('solid', fgColor='FFF2CC')
    for c in ws[1]: c.font = Font(bold=True)
    for i, r in enumerate(rows, 2):
        ws.row_dimensions[i].height = (PIC + 4) * .75
        for j, col in enumerate(COLS, 2):
            c = ws.cell(i, j, r[col]); c.alignment = Alignment(vertical='center')
            if isinstance(r[col], str): c.data_type = 's'; c.number_format = '@'
            if col in FILL: c.fill = fill
        im = Image(_picture(r['picture'])); edge = lambda n: n * 9525          # px to EMU. Tied to its cell on both ends: it goes with its row when the sheet is sorted or filtered
        im.anchor = TwoCellAnchor(editAs='twoCell', _from=AnchorMarker(0, edge(2), i - 1, edge(2)), to=AnchorMarker(0, edge(2 + PIC), i - 1, edge(2 + PIC))); ws.add_image(im)
    letter = lambda col: ws.cell(1, head.index(col) + 1).column_letter
    for col, words in (('assembly', projects.GROUPS), ('material', projects.MATERIALS), ('machine', projects.MACHINES)):
        v = DataValidation(type='list', formula1='"' + ','.join(words) + '"', allow_blank=True, showErrorMessage=True); ws.add_data_validation(v); v.add(f'{letter(col)}2:{letter(col)}{len(rows) + 1}')
    v = DataValidation(type='whole', operator='between', formula1='0', formula2=str(projects.MOST_PIECES), allow_blank=True, showErrorMessage=True, error='A whole number; 0 = not a part of the unit')
    ws.add_data_validation(v); v.add(f"{letter('pieces')}2:{letter('pieces')}{len(rows) + 1}")
    for col, w in dict(picture=9, model=15, version=8, no=5, thickness_mm=13, material=10, length_mm=11, width_mm=10, holes=7, machine=9, assembly=10, pieces=8, name=26, key=22, seen=6).items(): ws.column_dimensions[letter(col)].width = w
    ws.auto_filter.ref = f'A1:{ws.cell(1, len(head)).column_letter}{len(rows) + 1}'
    out = io.BytesIO(); wb.save(out)
    return out.getvalue()


def _number(v):
    if isinstance(v, bool): return None
    try: n = float(_text(v))
    except ValueError: return None
    return n if math.isfinite(n) else None


def _filled(x):
    """what a row of the file says, as an answer's fields: only the cells that are filled. ValueError: a cell that cannot be taken"""
    v = {}; group, machine = _text(x['assembly']), _text(x['machine']).lower()
    if group:
        if group.upper() not in WORDS: raise ValueError(f'the assembly is one of {", ".join(projects.GROUPS)}, not {group[:20]!r}')
        v['group'] = WORDS[group.upper()]
    if _text(x['pieces']):
        v['pieces'] = _units(x['pieces'])
        if v['pieces'] is None or not 0 <= v['pieces'] <= projects.MOST_PIECES: raise ValueError(f"the pieces are a whole number from 0 to {projects.MOST_PIECES}, not {_text(x['pieces'])[:20]!r}")
    if _text(x['thickness_mm']):
        v['thickness'] = _number(x['thickness_mm'])
        if v['thickness'] is None: raise ValueError(f"the thickness is a number, not {_text(x['thickness_mm'])[:20]!r}")
    if _text(x['material']): v['material'] = _text(x['material']).upper()
    if machine:
        if machine not in SAID: raise ValueError(f'the machine is one of {", ".join(projects.MACHINES)}, not {machine[:20]!r}')
        v['machine'] = SAID[machine]
    if _text(x['name']): v['name'] = _text(x['name'])
    return v


def _seen(x):
    """(the part's answer the file was made on, the count, the assembly and the thickness that stood in its row then)"""
    a = (_text(x['seen']).split('/') + ['', '', ''])[:4]
    return _units(a[0]), _units(a[1]) if a[1] else None, a[2], _number(a[3])


def _wanted(v, p, out, said):
    """the filled cells against the part as it stands -> the answer they give, {} where they say nothing new. ValueError: it cannot be taken.
    said = what a person answered of the part before: a count that waits for another answer is not on the part yet"""
    if v.get('pieces') == 0: return {} if out else dict(out=True)
    now = _now(p, said)
    if out and 'pieces' not in v:                                 # taken out; what stood in its row before says nothing against it
        if _apart(v, now): raise ValueError('this part is taken out: write its pieces to bring it back, or 0')
        return {}
    if not v: return {}
    if not out and not _apart(v, now): return {}
    if 'pieces' in v and not (v.get('group') or now['group']): raise ValueError('it has pieces and no assembly')
    if 'thickness' in v and not (v.get('material') or now['material']): raise ValueError('it has a thickness and no material')
    if 'material' in v and not (v.get('thickness') or now['thickness']): raise ValueError('it has a material and no thickness')
    # whole, not only the cell that differs: a part of another thickness is looked for again in today's data, and would bring that part's count
    give = dict(v)
    if 'pieces' in v: give['group'] = v.get('group') or now['group']
    if 'thickness' in v or 'material' in v: give.update(thickness=v.get('thickness') or now['thickness'], material=v.get('material') or now['material'])
    return give | (dict(out=False) if out else {})


def _now(p, said):
    """what stands of a part, None where nothing does yet: a part that waits for an answer has no name yet, or one that
    today's data suggests, and its machine may still come from there once its thickness is known"""
    now = {k: said.get(k) if p.get(k) in (None, '') else p[k] for k in ('pieces', 'group', 'thickness', 'material', 'name')}
    if p.get('open') and 'name' in p['answered']: now['name'] = said.get('name')
    return now | dict(machine=p['machine'] if not p.get('open') or 'machine' in p['answered'] else None)


def _apart(v, now):
    """a filled cell says another thing than the part"""
    return any(now.get(k) is None or (abs(n - now[k]) > 1e-6 if k == 'thickness' else n != now[k]) for k, n in v.items())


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
                    by[m] = dict(version=v, done=done, parts={p['key']: p for p in parts}, gone={p['key']: p for p in gone}, answers=answers, found=projects._load(projects._at(m, v, 'read.json')), give=[], said=[])
                b = by[m]; key = _text(x['key'])
                if (m, key) in rowed: raise ValueError(f'this part is in the file twice, in row {rowed[m, key]} too')
                rowed[m, key] = i
                if _units(x['version']) != b['version']: raise ValueError(f"the file is of version {_text(x['version'])[:10] or '(none)'}, the newest drawing is version {b['version']}: download the counts again")
                p = b['parts'].get(key) or b['gone'].get(key)
                if p is None: raise ValueError('the project has no such part any more: download the counts again')
                was = b['answers'].get('part:' + key) or {}
                v = _filled(x); b['said'].append((i, key, dict(v))); rev, count, group, thick = _seen(x); now = _now(p, was.get('value') or {})
                if thick and v.get('thickness') == thick and now['thickness'] != thick and rev == was.get('rev', 0): raise ValueError("today's data says another thickness now than when the file was made: download the counts again")
                if count and v.get('pieces') == count and key not in b['gone'] and not (was.get('value') or {}).get('pieces') and not _apart({k: v[k] for k in ('thickness', 'material') if k in v}, now):
                    # today's count of a part that stays what it is: nobody typed it, so it is not written, and stays a question once several parts share it
                    if now['pieces'] not in (None, count): raise ValueError(f"today's data says {now['pieces']} pieces now, and {count} when the file was made: download the counts again")
                    v.pop('pieces')
                    if v.get('group') == group: v.pop('group')
                want = _wanted(v, p, key in b['gone'], was.get('value') or {})
                if not want: same += 1; continue
                if b['done']: raise ValueError('this project is confirmed: press Change the list on its page first')
                # answered since: taken where the file only adds to it, as when the same file is filled further
                if rev != was.get('rev', 0) and (key in b['gone'] or 'out' in want or _apart({k: n for k, n in v.items() if now[k] is not None}, now)): raise ValueError('this part was answered after the file was made, and the file says another thing: download the counts again')
                projects._checked('part:' + key, want, b['found'], data, m)
                b['give'].append(dict(key='part:' + key, seen=was.get('rev', 0), value=want))
            except ValueError as e: errors.append(dict(row=i, model=m, error=str(e)))
        rep['same'] = same
        if errors: return dict(rep, errors=errors)
        new = {}
        for m, b in by.items():
            if not b['give']: continue
            now = new[m] = projects._answered(cfg, m, b['version'], b['give']); after = {p['key']: p for p in projects._look(cfg, m, b['version'], now)['parts']}
            for i, key, v in b['said']:                      # what the file says is what stands, for every row of it; a part whose count waits for another answer has none yet
                p = after.get(key)
                if v and v.get('pieces') != 0 and p and _apart({k: n for k, n in v.items() if _now(p, {})[k] is not None}, _now(p, {})): errors.append(dict(row=i, model=m, error='the project would not say what this row says: answer this part on its page'))
            rep['projects'].append(dict(model=m, version=b['version'], parts=len(b['give']), open_before=len(projects._look(cfg, m, b['version'])['questions']), open_after=len(projects._look(cfg, m, b['version'], now)['questions'])))
        if errors: return dict(rep, errors=errors, projects=[])
        if not dry_run:
            for m, now in new.items(): projects._save(projects._at(m, by[m]['version'], 'answers.json'), now)
    return dict(rep, ok=True, applied=not dry_run)
