"""The actual cuts of an accepted plan by a file, in place of typing them on its Actual cuts screen: the same units, the same
rule (backlog.set_actuals), another way in.

- template(): one row per open row of the plan, `cut` empty, with the mark (`seen`) of the records it was read from;
  workbook() writes the rows as an .xlsx.
- apply(): the filled file. Every open row of the plan must be in it with a whole number from 0 to its planned units. A
  blank cell, a row the plan does not have open, a missing row, a row twice or a number out of range refuses the WHOLE file,
  and the report names each. A file made before the records changed (typed on the screen, another file, units taken by a
  later plan) is refused, as the screen's save is. dry_run (the default) says what the file would do and writes nothing.
A row cut in full is closed and in no template any more: it is corrected on the screen."""
import io, re, zipfile
from . import backlog

COLS = ('plan_id', *backlog.KEY, 'planned_units', 'cut', 'seen')
SHEET = 'Actual cuts'
MAX_ROWS = 20000            # far over any plan: a sheet with rows without end is not read to its end
MAX_FILE, MAX_OPEN = 1024 * 1024, 20 * 1024 * 1024          # bytes, as sent and unpacked: a plan's file is some 20 KB, and a small one can unpack without end
STALE = 'The actual cuts of this plan changed after this file was made: download it again and fill the new one'


def _open(rows):
    """the plan's open rows: units left, or its actual cuts not entered yet; not one a later plan took or its workbook closed"""
    return [r for r in rows if r['status'] == 'open' and r['cut_source'] != 'workbook']


def _read(conn, plan_id):
    rows = [dict(r) for r in conn.execute('SELECT * FROM open_demand WHERE plan_id=? ORDER BY model, so, mo, assy', (plan_id,))]
    if not rows:
        raise FileNotFoundError(f'Plan {plan_id} is not accepted')
    return rows, backlog._seen(rows)


def template(conn, plan_id):
    """the open rows of an accepted plan -> [{plan_id, model, so, mo, assy, planned_units, cut: None, seen}]. planned_units =
    the units the row still holds for this plan (less what a later plan took while it ran), the most its cut can be."""
    rows, seen = _read(conn, plan_id)
    return [dict(plan_id=plan_id, **{k: r[k] for k in backlog.KEY}, planned_units=backlog._kept(r), cut=None, seen=seen) for r in _open(rows)]


def workbook(rows):
    """template()'s rows as the bytes of an .xlsx: the texts as text (an MO keeps its zeros, nothing is read as a formula)"""
    import openpyxl
    from openpyxl.styles import Font, PatternFill
    wb = openpyxl.Workbook(); ws = wb.active; ws.title = SHEET
    ws.append(COLS); ws.freeze_panes = 'A2'
    for c in ws[1]: c.font = Font(bold=True)
    for i, r in enumerate(rows, 2):
        for j, col in enumerate(COLS, 1):
            c = ws.cell(i, j)
            if col in ('planned_units', 'cut'):
                c.value = r[col]
            else:
                c.value = str(r[col] or ''); c.data_type = 's'; c.number_format = '@'
            if col == 'cut': c.fill = PatternFill('solid', fgColor='FFF2CC')
    for j, w in enumerate((44, 16, 16, 16, 8, 14, 10, 20), 1): ws.column_dimensions[ws.cell(1, j).column_letter].width = w
    out = io.BytesIO(); wb.save(out)
    return out.getvalue()


def _text(v):
    """a cell as text: a number typed over a text cell reads as it is shown (4100123, not 4100123.0)"""
    if v is None: return ''
    if isinstance(v, float) and v.is_integer(): v = int(v)
    return str(v).strip()


def _units(v):
    """a whole number of units, or None: a number, or digits a sheet kept as text"""
    if isinstance(v, bool): return None
    if isinstance(v, str) and re.fullmatch(r'\s*[0-9]{1,9}\s*', v): v = int(v)
    if isinstance(v, (int, float)) and float(v).is_integer(): return int(v)
    return None


def read_file(file, cols=COLS, sheet=SHEET, what='the actual cuts', most=MAX_OPEN):
    """the filled .xlsx (a path, its bytes or an open file) -> [(the row's number in the sheet, {column: value})]. ValueError:
    not such a file. A row with every cell empty is no row. cols, sheet, what, most: another file of the kind (project_counts.py)."""
    import openpyxl
    src = io.BytesIO(file) if isinstance(file, (bytes, bytearray)) else file
    try:
        with zipfile.ZipFile(src) as z: size = sum(i.file_size for i in z.infolist())
        if hasattr(src, 'seek'): src.seek(0)
    except Exception as e:
        raise ValueError(f'This is not an Excel file (.xlsx) of {what}') from e
    if size > most: raise ValueError('This Excel file is far larger than the one that was downloaded: fill the file as it was downloaded')
    try:
        wb = openpyxl.load_workbook(src, read_only=True, data_only=True)
    except Exception as e:
        raise ValueError(f'This is not an Excel file (.xlsx) of {what}') from e
    try:
        ws = wb[sheet] if sheet in wb.sheetnames else wb.worksheets[0]
        it = ws.iter_rows(values_only=True)
        head = [_text(c).lower() for c in next(it, ())]
        miss = [c for c in cols if c not in head]
        if miss: raise ValueError('The file has no column ' + ', '.join(miss) + ': fill the file as it was downloaded')
        twice = [c for c in cols if head.count(c) > 1]
        if twice: raise ValueError('The file has the column ' + ', '.join(twice) + ' twice: fill the file as it was downloaded')
        at = {c: head.index(c) for c in cols}; out = []
        for i, r in enumerate(it, 2):
            if i > MAX_ROWS: raise ValueError(f'The sheet has more than {MAX_ROWS} rows: fill the file as it was downloaded')
            x = {c: (r[j] if j < len(r) else None) for c, j in at.items()}
            if any(_text(v) for v in x.values()): out.append((i, x))
        return out
    except ValueError:
        raise
    except Exception as e:          # the sheet inside is broken: it opens, its rows do not
        raise ValueError('This Excel file is damaged: download it again and fill the new one') from e
    finally:
        wb.close()


def _check(plan_id, rows, given):
    """the file's rows against the plan's -> (errors [{row, model, so, mo, assy, error}], {key: cut})"""
    have = {backlog._key(r): r for r in _open(rows)}; known = {backlog._key(r) for r in rows}
    errors, cuts = [], {}
    err = lambda i, k, text: errors.append(dict(row=i, **dict(zip(backlog.KEY, k)), error=text))
    for i, x in given:
        k = tuple(_text(x[c]) for c in backlog.KEY); pid = _text(x['plan_id'])
        if pid != plan_id: err(i, k, f'a row of plan {pid or "(none)"}, not of {plan_id}'); continue
        if k not in have: err(i, k, 'this row is closed or taken by a later plan' if k in known else 'the plan has no such row'); continue
        if k in cuts: err(i, k, 'this row is in the file twice'); continue
        top = backlog._kept(have[k]); n = _units(x['cut']); cuts[k] = n
        if _units(x['planned_units']) != top:          # a column sorted or pasted on its own: the cuts stand beside other rows
            err(i, k, f'the planned units are {top}, the file says {_text(x["planned_units"]) or "nothing"}: fill the file as it was downloaded')
        elif n is None or not 0 <= n <= top:
            err(i, k, 'no actual cut filled in (0 when none was cut)' if not _text(x['cut']) else
                f'the actual cut must be a whole number from 0 to {top}, got {_text(x["cut"])!r}')
    for k in have:
        if k not in cuts: err(None, k, 'this open row of the plan is not in the file')
    return errors, cuts


def apply(conn, plan_id, file, by='Beda', dry_run=True):
    """the filled file on the plan's records -> report dict(plan_id, ok, stale, dry_run, applied, errors [{row (in the sheet,
    None = missing), model, so, mo, assy, error}], rows [{model, so, mo, assy, planned_units, cut_before (None = not entered),
    cut, open_before, open_after}], units dict(cut_before, cut, open_before, open_after), updated). ok False = refused:
    nothing is written, errors says why. FileNotFoundError: the plan is not accepted."""
    rep = dict(plan_id=plan_id, ok=False, stale=False, dry_run=bool(dry_run), applied=False, errors=[], rows=[], units=None, updated=0)
    no = lambda text: dict(rep, errors=[dict(row=None, **dict.fromkeys(backlog.KEY, ''), error=text)])
    _read(conn, plan_id)
    try:
        given = read_file(file)
    except ValueError as e:
        return no(str(e))
    if not given:
        return no('The file has no rows')
    if dry_run:
        return _apply(conn, plan_id, given, by, rep, no)
    with backlog.Tx(conn):          # checked and written on the same records
        return _apply(conn, plan_id, given, by, rep, no)


def _apply(conn, plan_id, given, by, rep, no):
    rows, seen = _read(conn, plan_id)
    if all(_text(x['plan_id']) == plan_id for _, x in given) and {_text(x['seen']) for _, x in given} != {seen}:
        return dict(no(STALE), stale=True)
    errors, cuts = _check(plan_id, rows, given)
    if errors:
        return dict(rep, errors=errors)
    out = []
    for r in _open(rows):
        k = backlog._key(r); top = backlog._kept(r); was = r['cut_units'] if r['actual_at'] else None
        out.append(dict(zip(backlog.KEY, k), planned_units=top, cut_before=was, cut=cuts[k], open_before=top - (was or 0), open_after=top - cuts[k]))
    units = {c: sum(x[c] or 0 for x in out) for c in ('cut_before', 'cut', 'open_before', 'open_after')}
    rep = dict(rep, ok=True, rows=out, units=units)
    if rep['dry_run']:
        return rep
    done = backlog.set_actuals(conn, plan_id, [dict(zip(backlog.KEY, k), cut=n) for k, n in cuts.items()], f'{by} (cut file)', seen)
    return dict(rep, applied=True, updated=done['updated'])
