"""Nesting settings Beda picks in the app (Beda 02-12 13:14), read by the ONE build (engine/plan_build/plan/nest_modes.py).
The file is 97_App/data/nest_settings.json, in the data volume, so a saved choice outlives a release; until 30-12 it was in
the library, inside the image, and every release lost it (REL_OLD: copied once when the new one is not there yet).

It holds the user's options alone, and of those only the ones that differ from the library's value (tx_nest_rules.csv): an
option left as the library has it goes on following the library when its rule changes. The library rules (gap, edge, search
time, seed) are shown from tx_nest_rules.csv and never written here. Every save: backup of the previous file, audit row in
the database (D066), atomic write. No save while a plan is being built (the build would read a half-changed setting)."""
import csv, datetime as dt, json, os, shutil, threading

REL = os.path.join('97_App', 'data', 'nest_settings.json')
REL_OLD = os.path.join('10_TX_Library', 'nesting', 'nest_settings.json')
RULES = os.path.join('10_TX_Library', 'nesting', 'tx_nest_rules.csv')
_LOCK = threading.Lock()      # the one copy of the old file never lands on top of a save

# key -> UI description. 'choices' = (value, label). rule = the row of tx_nest_rules.csv that holds an option's own value;
# readonly = a library rule, shown and never changed here. default = used only when the rules file has no such row.
KNOWN = {
    'sheet_limit': dict(label='Sheet limit', type='sheet_limit', default='none', group='Method', rule='NR30',
                        choices=[('none', 'No limit'), ('zero_extra', 'Zero extra sheets (hard cap on the issue)'), ('pct', 'Up to ...% extra')],
                        help='Zero extra = a hard cap: a block never gets more sheets than the plan calculated; a block whose drawing needs more is flagged and the release check fails.'),
    'cut_path': dict(label='Cut path', type='choice', default='short', group='Method', rule='NR29',      # Beda 02-12 13:23: on by default
                     choices=[('off', 'Normal'), ('short', 'Shortest cut path')]),
    'gap': dict(label='Part gap', type='number', unit='mm', default=0, min=0, max=20, step=0.5, group='Spacing',
                help='0 = common-line cutting (D061).', readonly='NR01'),
    'edge': dict(label='Sheet edge margin', type='number', unit='mm', default=3, min=0, max=30, step=0.5, group='Spacing', readonly='NR02'),
    'edge_min': dict(label='Least edge (a block that needs it)', type='number', unit='mm', default=0.5, min=0, max=30, step=0.5, group='Spacing',
                     help='A part does not fit the sheet with the usual margin, or that margin keeps it from lying along one side of the sheet.',
                     readonly='NR23'),
    'nestbolt_seconds': dict(label='Search time per nest', type='number', unit='s', default=30, min=5, max=600, step=5, group='Advanced',
                             help='More time may save a sheet but the plan takes longer.', readonly='NR22'),
    'seed': dict(label='Seed', type='number', default=1, min=0, max=999999, step=1, group='Advanced',
                 help='Fixed so the same inputs give the same plan.', readonly='NR24'),
}
OPTIONS = [k for k, d in KNOWN.items() if not d.get('readonly')]


def path(cfg):
    return os.path.join(cfg['library_root'], REL)


def _load(p):
    """{key: value} of a settings file, {} when it is not there"""
    if not os.path.exists(p): return {}
    with open(p, encoding='utf-8-sig') as f:
        return json.load(f)


def _library(cfg):
    """the value of every known key as the library has it (tx_nest_rules.csv, else the built-in default)"""
    with open(os.path.join(cfg['library_root'], RULES), encoding='utf-8-sig', newline='') as f:
        rows = {r['rule_id']: (r['value'] or '').strip() for r in csv.DictReader(f)}
    out = {}
    for k, d in KNOWN.items():
        v = rows.get(d.get('readonly') or d['rule'])
        out[k] = (_number(v) if d['type'] == 'number' else v) if v else d['default']
    return out


def _number(v):
    n = float(v)
    return int(n) if n.is_integer() else n


def _own(vals, lib):
    """the user's options of `vals` that differ from the library's value: all that a settings file holds. Anything else in
    an older file (copies of the library rules, notes, removed settings) is left out."""
    return {k: vals[k] for k in OPTIONS if k in vals and str(vals[k]).strip() and vals[k] != lib[k]}


def _write(p, out):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    tmp = p + '.tmp'
    with open(tmp, 'w', encoding='utf-8', newline='\n') as f:
        json.dump(out, f, indent=1, ensure_ascii=False); f.write('\n')
    os.replace(tmp, p)


def _file(cfg, lib):
    """the user's options in the settings file; the file of the old place is copied to the new one when that has none
    (the caller holds _LOCK)"""
    p, old = path(cfg), os.path.join(cfg['library_root'], REL_OLD)
    if not os.path.exists(p) and os.path.exists(old): _write(p, _own(_load(old), lib))
    return _own(_load(p), lib)


def _answer(cfg, lib, own):
    schema = []
    for k, d in KNOWN.items():
        d = {a: b for a, b in d.items() if a != 'rule'}
        d.update(key=k, default=lib[k], in_file=k in own, choices=[dict(value=a, label=b) for a, b in d.get('choices', [])])
        schema.append(d)
    p = path(cfg); there = os.path.exists(p)
    return dict(file=REL.replace('\\', '/'), exists=there, values={**lib, **own}, schema=schema,
                modified=dt.datetime.fromtimestamp(os.path.getmtime(p)).isoformat(timespec='seconds') if there else None)


def read(cfg):
    with _LOCK:
        lib = _library(cfg)
        return _answer(cfg, lib, _file(cfg, lib))


def _check(k, v):
    d = KNOWN[k]
    if d['type'] == 'choice':
        if v not in [a for a, _ in d['choices']]: raise ValueError(f'{d["label"]}: value not allowed {v!r}')
        return v
    if d['type'] == 'sheet_limit':
        v = str(v)
        if v in ('none', 'zero_extra'): return v
        if v.startswith('pct:'):
            n = float(v[4:])
            if not 0 < n <= 100: raise ValueError('Extra % must be between 0 and 100')
            return f'pct:{n:g}'
        raise ValueError(f'Sheet limit: value not allowed {v!r}')
    raise ValueError(f'{d["label"]}: not set here')


def save(cfg, new_vals, actor='Beda (app)', busy=False, conn=None):
    if busy:
        raise RuntimeError('A plan is being built now; save the settings after it finishes')
    new = {k: _check(k, v) for k, v in (new_vals or {}).items() if k in OPTIONS}      # library rules and unknown keys: never from the app
    with _LOCK:
        lib = _library(cfg); old = _file(cfg, lib); out = _own({**old, **new}, lib)
        if out == old:
            return dict(changed=False, **_answer(cfg, lib, old))
        p = path(cfg)
        if os.path.exists(p):           # backup before the change (README: no version control in this folder)
            bdir = os.path.join(cfg['library_root'], '98_Backup', f'{dt.date.today():%Y-%m-%d}_app_settings', os.path.dirname(REL))
            os.makedirs(bdir, exist_ok=True)
            shutil.copy2(p, os.path.join(bdir, f'nest_settings_{dt.datetime.now():%H%M%S}.json'))
        _write(p, out)
        if conn is not None:
            from . import db
            db._audit(conn, actor, 'nest_settings', REL.replace('\\', '/'), 'update' if old else 'insert',
                      old or None, out, 'app', 'nesting settings saved in the app')
            conn.commit()
        return dict(changed=True, **_answer(cfg, lib, out))
