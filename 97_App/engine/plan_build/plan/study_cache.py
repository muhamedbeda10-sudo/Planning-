"""B2: the batch study (batch_study.py, D211) kept per model. Every change of an input on the New plan screen builds in a new
folder and the study, most of a preview's time, was made again for every model though nothing of the model had changed.

run_thu.py runs this in place of batch_study.py: the same arguments, the same files (it IS batch_study.main, only its study is
looked up first). A model's study is taken from the folder of env STUDY_CACHE when its KEY is there; the rest are studied by
batch_study.study and put there. Without that folder, or when it cannot be used, everything is studied, as before.

The key holds all that a study reads:
  the model's blocks as they are nested: the week's rows (MO, assembly, units, pieces, sheets, machine, sheet size) with what
  the library says of each part (size, area, group), the outlines of those parts and the block's edge    -> not the days: a
  plan that starts another day has the same study;
  the nest settings in force, the rules table, the use table and the operator's programs (whole files);
  the build's own code (every program of this folder) and the versions of Python and the libraries that work out the shapes:
  a release that changes any of it studies once again.
A result is the study as batch_study writes it (JSON), so a kept one and a fresh one write the same file."""
import glob, hashlib, json, os, sys
import numpy, pandas, shapely
import batch_study as BS, nest_ways as NW
import nesting as N
import hand_nest as HN
import nest_modes as NM
import nest_patterns as NP
import nest_preview as PV

HERE = os.path.dirname(os.path.abspath(__file__))
FILES = [os.path.join(N.NEST, f) for f in ('tx_nest_rules.csv', 'tx_nest_util.csv')]


def _sha(*parts):
    h = hashlib.sha256()
    for p in parts: h.update(p if isinstance(p, bytes) else json.dumps(p, sort_keys=True, default=str).encode()); h.update(b'\0')
    return h.hexdigest()


def _read(f):
    if not os.path.exists(f): return b'none'
    with open(f, 'rb') as fh: return fh.read()


def common():
    """the part of the key that is the same for every model"""
    s, _, rules = NM.settings([])
    env = {k: os.environ.get(k, '') for k in ('NEST_BATCH_K',)}
    if (kept := HN.inputs()['keep']): env['kept hand nests'] = kept          # D254: one more way of a block
    code = [_sha(os.path.basename(f), _read(f)) for f in sorted(glob.glob(os.path.join(HERE, '*.py'))) + NW.lab_files()]
    soft = [sys.version, shapely.__version__, shapely.geos_version, numpy.__version__, pandas.__version__]
    return _sha('study 1', soft, s, rules, env, N.ENGINE, bool(N.TRUE_SHAPES), code, *(_read(f) for f in FILES + [NP.PATH]))


def key(L, sched, model, units, lib, base):
    """the model's own part of the key; None = it has no rows to nest (batch_study gives no study for it)"""
    D = BS.model_rows(L, sched, model)
    if not len(D): return None
    B = [[b[k] for k in ('machine', 'mat', 'thk', 'size', 'edges', 'rows')] for b in BS._blocks(lib, D)]
    drawn = sorted({r['outline'] for b in B for r in b[-1] if isinstance(r['outline'], str)})
    return _sha(base, model, units, B, [lib.O.get(o) for o in drawn])


def study(L, sched, folder, fresh):
    """{model: study} in model order; fresh = batch_study.study, asked for the models that are not in `folder`"""
    base, lib, mu = common(), PV._Lib(None), BS.model_units(sched)
    try: os.makedirs(folder, exist_ok=True)
    except OSError as e: print('studies not kept:', e, flush=True)       # each is studied, none is written
    path, out = {}, {}
    for m, n in mu.items():
        k = key(L, sched, m, n, lib, base)
        if k is None: continue
        path[m] = os.path.join(folder, k[:32] + '.json')
        try:
            with open(path[m], encoding='utf-8') as f: r = json.load(f)
            if r['model'] == m and r['options']: out[m] = r
        except (OSError, ValueError, TypeError, KeyError): pass       # not there, not whole or not a study: studied
    todo = [m for m in path if m not in out]
    print(f'batch study: {len(out)} models kept from before, {len(todo)} studied', flush=True)
    for m, r in (fresh(L, sched, models=todo) if todo else {}).items():
        out[m] = r = json.loads(json.dumps(r, default=str)); tmp = path[m] + f'.{os.getpid()}.tmp'
        try:
            with open(tmp, 'w', encoding='utf-8', newline='\n') as f: json.dump(r, f, ensure_ascii=False)
            os.replace(tmp, path[m])
        except OSError as e: print('study not kept:', e, flush=True)
    return {m: out[m] for m in mu if m in out}


def main(argv):
    folder, fresh = os.environ.get('STUDY_CACHE', '').strip(), BS.study
    if folder: BS.study = lambda L, sched: study(L, sched, folder, fresh)
    try: BS.main(argv)
    finally: BS.study = fresh


if __name__ == '__main__':
    main(sys.argv)
