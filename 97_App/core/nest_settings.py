"""Nesting settings Beda picks in the app (Beda 02-12 13:14): written to the library file
10_TX_Library/nesting/nest_settings.json, which the ONE build reads (the TX plan thread owns the engine side; CLI flags
override the file; values go to Build info; defaults reproduce today's results).

The app never hard-codes the engine: keys it knows get Arabic labels and choices below; any other key found in the file
is shown as a plain field and written back unchanged in type. Every save: backup of the previous file, audit row in the
database (D066), atomic write. No save while a plan is being built (the build would read a half-changed setting)."""
import datetime as dt, json, os, shutil

REL = os.path.join('10_TX_Library', 'nesting', 'nest_settings.json')

# key -> UI description. 'choices' = (value, label); value None in a text field = engine default.
KNOWN = {
    'nest_mode': dict(label='Nesting method', type='choice', default='hybrid_repeat', group='Method',   # Beda 02-12 13:23
                      choices=[('hybrid_repeat', 'Hybrid, prefer repeated unit layouts (only if no extra sheets)'),
                               ('hybrid', 'Hybrid only (best utilization, D060)'),
                               ('repeat_hybrid', 'Repeat kit, hybrid when it needs fewer sheets and not more programs (D112)'),
                               ('unit_repeat_best', 'Repeat kit, kit size chosen (fewest sheets, like the operator)'),
                               ('unit_repeat_1', 'Repeat 1 unit (same unit layout repeated)'),
                               ('unit_repeat_2', 'Repeat 2 units together')],
                      help='Repeated layouts are easier for the shop (one drawing cut several times); the default uses them only when they need no more sheets than the hybrid.'),
    'sheet_limit': dict(label='Sheet limit', type='sheet_limit', default='none', group='Method',
                        choices=[('none', 'No limit'), ('zero_extra', 'Zero extra sheets (hard cap on the issue)'), ('pct', 'Up to ...% extra')],
                        help='Zero extra = a hard cap: a block never gets more sheets than the plan calculated; a block whose drawing needs more is flagged and the release check fails.'),
    'cut_path': dict(label='Cut path', type='choice', default='short', group='Method',      # Beda 02-12 13:23: on by default
                     choices=[('off', 'Normal'), ('short', 'Shortest cut path')]),
    'repeat_extra_max': dict(label='Repeat allowance', type='text', default='max(1,3%)', group='Method',
                             pattern=r'^(\d+(\.\d+)?%?|max\(\d+(\.\d+)?%?,\d+(\.\d+)?%?\))$',
                             help='Repeated layouts are used if they need at most this many extra sheets per block: 0, a number '
                                  'of sheets, a % of the hybrid sheets, or max(a,b). Default max(1,3%).'),
    # library rules (tx_nest_rules.csv; TX plan thread 02-12: the build stops if the file differs): shown, never changed here
    'gap': dict(label='Part gap', type='number', unit='mm', default=0, min=0, max=20, step=0.5, group='Spacing',
                help='0 = common-line cutting (D061).', readonly='NR01'),
    'edge': dict(label='Sheet edge margin', type='number', unit='mm', default=3, min=0, max=30, step=0.5, group='Spacing', readonly='NR02'),
    'edge_min': dict(label='Minimum edge (part that does not fit)', type='number', unit='mm', default=1.5, min=0, max=30, step=0.5, group='Spacing',
                     readonly='NR23'),
    'nestbolt_seconds': dict(label='Search time per nest', type='number', unit='s', default=30, min=5, max=600, step=5, group='Advanced',
                             help='More time may save a sheet but the plan takes longer.', readonly='NR22'),
    'seed': dict(label='Seed', type='number', default=1, min=0, max=999999, step=1, group='Advanced',
                 help='Fixed so the same inputs give the same plan.', readonly='NR24'),
}


def path(cfg):
    return os.path.join(cfg['library_root'], REL)


def read(cfg):
    p = path(cfg)
    file_vals = {}
    if os.path.exists(p):
        with open(p, encoding='utf-8-sig') as f:
            file_vals = json.load(f)
    vals = {k: d['default'] for k, d in KNOWN.items()}
    vals.update(file_vals)
    schema = []
    vals = {k: v for k, v in vals.items() if not k.startswith('_')}   # _about / _options notes: kept in the file, not shown
    for k, v in vals.items():
        if k in KNOWN:
            d = dict(KNOWN[k]); d['choices'] = [dict(value=a, label=b) for a, b in d.get('choices', [])]
        else:      # a key the engine added that the app has no label for yet
            d = dict(label=k, type='number' if isinstance(v, (int, float)) and not isinstance(v, bool) else
                     'bool' if isinstance(v, bool) else 'text', default=None, group='Other')
        if k in file_vals:      # the library file is the default (the TX plan thread sets it; Beda 02-12 13:23)
            d['default'] = file_vals[k]
        d['key'] = k; d['in_file'] = k in file_vals
        schema.append(d)
    return dict(file=REL.replace('\\', '/'), exists=os.path.exists(p), values=vals, schema=schema,
                modified=dt.datetime.fromtimestamp(os.path.getmtime(p)).isoformat(timespec='seconds') if os.path.exists(p) else None)


def _check(k, v, old):
    d = KNOWN.get(k)
    if d is None:      # unknown key: keep its type
        if isinstance(old, bool): return bool(v)
        if isinstance(old, (int, float)): return type(old)(float(v)) if isinstance(old, float) else int(float(v))
        return str(v)
    if d['type'] == 'text' and d.get('pattern'):
        import re
        v = str(v).replace(' ', '')
        if not re.match(d['pattern'], v): raise ValueError(f'{d["label"]}: value not allowed {v!r}')
        return v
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
    if d['type'] == 'number':
        n = float(v)
        if not d['min'] <= n <= d['max']: raise ValueError(f'{d["label"]} must be between {d["min"]} and {d["max"]}')
        return int(n) if float(d['step']).is_integer() and n.is_integer() and k in ('seed', 'nestbolt_seconds') else n
    return v


def save(cfg, new_vals, actor='Beda (app)', busy=False, conn=None):
    if busy:
        raise RuntimeError('A plan is being built now; save the settings after it finishes')
    cur = read(cfg)
    old_file = {}
    p = path(cfg)
    if os.path.exists(p):
        with open(p, encoding='utf-8-sig') as f:
            old_file = json.load(f)
    out = dict(old_file)
    for k, v in (new_vals or {}).items():
        if k.startswith('_') or KNOWN.get(k, {}).get('readonly'):
            continue                # library rules (tx_nest_rules.csv) are never changed from the app
        out[k] = _check(k, v, cur['values'].get(k))
    for k, d in KNOWN.items():      # every editable known key written explicitly so the build sees the full set
        if not d.get('readonly'):
            out.setdefault(k, d['default'])
    if out == old_file:
        return dict(changed=False, **read(cfg))
    if os.path.exists(p):           # backup before the change (README: no version control in this folder)
        bdir = os.path.join(cfg['library_root'], '98_Backup', f'{dt.date.today():%Y-%m-%d}_app_settings', os.path.dirname(REL))
        os.makedirs(bdir, exist_ok=True)
        shutil.copy2(p, os.path.join(bdir, f'nest_settings_{dt.datetime.now():%H%M%S}.json'))
    os.makedirs(os.path.dirname(p), exist_ok=True)
    tmp = p + '.tmp'
    with open(tmp, 'w', encoding='utf-8', newline='\n') as f:
        json.dump(out, f, indent=1, ensure_ascii=False); f.write('\n')
    os.replace(tmp, p)
    if conn is not None:
        from . import db
        db._audit(conn, actor, 'nest_settings', REL.replace('\\', '/'), 'update' if old_file else 'insert',
                  old_file or None, out, 'app', 'nesting settings saved in the app')
        conn.commit()
    return dict(changed=True, **read(cfg))
