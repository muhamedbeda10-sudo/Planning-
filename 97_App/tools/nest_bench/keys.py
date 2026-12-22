# Keys shared by make_blocks.py, bench.py and run.py: one definition each, so blocks.csv and the bench always agree.
import gzip, json, os, re

# #465: the six orders of the operator nesting report (12-12), the bench's first cases (run.py ... cases)
REPORT_ORDERS = ('Sep- Bom Plan/10017E11M11-22U', 'Nov- Bom Plan/12007 E17M15 - 210U', 'Nov- Bom Plan/14004E21M16-23U',
                 'Nov- Bom Plan/14006e15m16-10U', 'Oct- Bom Plan/44001E12M12-78U', 'Sep- Bom Plan/71005E14M16- 5U')


def piece_sig(pc):
    """one operator piece type: area (50 mm2 steps), size (long x short side), hole count."""
    return round(float(pc['area']) / 50) * 50, round(pc['size'][0]), round(pc['size'][1]), len(pc.get('holes') or [])


def size_key(p):
    """sheet size of a program as 'short x long' mm."""
    return f"{int(min(p['W'], p['H']))}x{int(max(p['W'], p['H']))}"


def bbox_key(w, h):
    return f'{round(max(w, h))}x{round(min(w, h))}'


def kit_k(method):
    """K of a fixed-kit method 'kK', else 0."""
    return int(method[1:]) if method[:1] == 'k' and method[1:].isdigit() else 0


def tag(method, block, var, shapes=None):
    """file name stem of one job's result (bench.py writes it, run.py looks for it)."""
    shapes = os.environ.get('SHAPES') if shapes is None else shapes
    return f'{method}__{block}__{var}' + ('__lib' if shapes == 'lib' else '')


def patterns(path, version):
    """the whole pattern file (every program, also those nest_patterns.library() leaves out); stops on another version."""
    with gzip.open(path, 'rt', encoding='utf-8') as f:
        D = json.load(f)
    if D.get('version') != version: raise SystemExit(f'{path}: version {D.get("version")}, the engine reads {version}')
    return D


def folder(file):
    """the order of an operator file: its month folder + BOM folder ('Sep- Bom Plan/10017E11M11-22U')."""
    return '/'.join(file.split('/')[:2])


def folder_units(name, fallback):
    """an order's units from its folder name ('12007 E17M15 - 210U' -> 210, '10016E12M12 - 6' -> 6, '12003e13m12-14u-cb' -> 14),
    else the fallback (the layouts table's units)."""
    m = re.search(r'[-\s](\d+)\s*[uU]?(?:-cb)?\s*$', name.split('/')[-1])
    return int(m.group(1)) if m else int(fallback)


def job(spec):
    """a bench job: 'B025' (one operator file x sheet size) or 'O012' (one order x material x thickness x sheet size), with
    '-uN' = the order nested day by day, N units a day -> (id, N or 0)."""
    m = re.fullmatch(r'([BO]\d{3})(?:-u(\d+))?', spec)
    if not m or (m.group(2) and m.group(1)[0] != 'O'): raise SystemExit(f'job {spec!r}: B### | O### | O###-uN')
    return m.group(1), int(m.group(2) or 0)


def day_shares(q, units, per_day):
    """q pieces of an order of `units` units cut `per_day` units a day -> pieces per day (the day's units' share, rounded on
    the running total, so the days add up to q)."""
    ends = [min(units, per_day * k) for k in range(1, -(-units // per_day) + 1)]
    cum = [round(q * e / units) for e in ends]
    return [b - a for a, b in zip([0] + cum[:-1], cum)]
