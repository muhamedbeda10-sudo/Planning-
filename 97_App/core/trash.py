"""Delete what Beda does not want any more (Beda 03-12): a plan (90_Plans), an uploaded demand file or Plan Tracker.
Nothing is erased: the file or folder is MOVED to 98_Backup/<date>_deleted/<same relative path> (README: the folder has no
version control), one audit_log row per delete (who, what, where it went), and a build row of the app gets status
'deleted' so the lists stop showing it. Restore = move it back by hand."""
import datetime as dt, glob, hashlib, os, shutil
from .common import DATA_DIR, inside, read_csv, update_row
from .plans import _plan_files

ACTOR = 'Beda (app)'


def _dest(cfg, src):
    rel = os.path.relpath(src, cfg['library_root'])
    d = os.path.join(cfg['library_root'], '98_Backup', f'{dt.date.today():%Y-%m-%d}_deleted', rel)
    if os.path.exists(d):
        base, ext = os.path.splitext(d)
        d = f'{base}_{dt.datetime.now():%H%M%S}{ext}'
    os.makedirs(os.path.dirname(d), exist_ok=True)
    return d


def _audit(conn, table, key, before, after, note):
    if conn is None:
        return
    from . import db
    db._audit(conn, ACTOR, table, key, 'delete', before, after, 'app', note)
    conn.commit()


def delete_plan(cfg, rel, conn=None, busy_folder=None, note=''):
    """rel = the plan Excel (library-relative, as /api/plans lists it). The plan's folder goes when it holds no other
    plan; otherwise only this Excel (and its flags file) goes."""
    root = os.path.join(cfg['library_root'], '90_Plans')
    path = os.path.join(cfg['library_root'], rel)
    if not inside(root, path) or not os.path.isfile(path) or not os.path.basename(path).startswith('Cutting_Plan'):
        raise FileNotFoundError(rel)
    folder = os.path.dirname(path)
    if busy_folder and inside(os.path.abspath(busy_folder), folder):
        raise RuntimeError('This plan is being built now; delete it after the build ends')
    others = [p for p in glob.glob(os.path.join(folder, '**', 'Cutting_Plan*.xlsx'), recursive=True)
              if os.path.normcase(p) != os.path.normcase(path) and os.sep + '_run' not in p and not os.path.basename(p).startswith('~$')]
    whole = not others and os.path.normcase(folder) != os.path.normcase(root)
    src = folder if whole else path
    before = dict(path=rel.replace('\\', '/'), size=os.path.getsize(path), whole_folder=whole,
                  folder=os.path.relpath(folder, cfg['library_root']).replace('\\', '/'))
    moved = []
    side = [] if whole else [f for f in _plan_files(folder, path).values() if f and os.path.exists(f)]   # its release check + flags
    d = _dest(cfg, src); shutil.move(src, d); moved.append(d)
    for f in side:
        d2 = _dest(cfg, f); shutil.move(f, d2); moved.append(d2)
    runs = _mark_runs(rel)
    _audit(conn, 'plans', before['path'], before,
           dict(moved_to=[os.path.relpath(m, cfg['library_root']).replace('\\', '/') for m in moved], app_runs=runs),
           note or 'plan deleted in the app (moved to 98_Backup)')
    return dict(moved_to=[os.path.relpath(m, cfg['library_root']) for m in moved], whole_folder=whole, runs=runs)


def _mark_runs(rel):
    from .runner import RUNS_CSV, RUN_COLS
    _, rows = read_csv(RUNS_CSV)
    norm = lambda p: os.path.normcase((p or '').replace('/', os.sep))
    ids = [r['run_id'] for r in rows if r.get('excel') and norm(r['excel']) == norm(rel)]
    for i in ids:
        update_row(RUNS_CSV, RUN_COLS, 'run_id', i, dict(status='deleted'))
    return ids


def delete_run(cfg, run_id, conn=None, busy_run=None):
    """a build row whose plan is already gone (failed build, or plan deleted outside): hidden from the lists"""
    from .runner import RUNS_CSV, RUN_COLS
    if run_id == busy_run:
        raise RuntimeError('This build is running now')
    _, rows = read_csv(RUNS_CSV)
    r = next((x for x in rows if x['run_id'] == run_id), None)
    if r is None:
        raise FileNotFoundError(run_id)
    if r.get('excel') and os.path.exists(os.path.join(cfg['library_root'], r['excel'])):
        return delete_plan(cfg, r['excel'], conn)
    update_row(RUNS_CSV, RUN_COLS, 'run_id', run_id, dict(status='deleted'))
    _audit(conn, 'app_runs', run_id, dict(r), dict(status='deleted'), 'build row deleted in the app (no plan file)')
    return dict(runs=[run_id])


def _upload_dir(kind):
    d = os.path.join(DATA_DIR, {'demand': 'demand_inbox', 'tracker': 'tracker_inbox'}[kind])
    return d


def sha1(path):
    h = hashlib.sha1()
    with open(path, 'rb') as f:
        for b in iter(lambda: f.read(1 << 16), b''):
            h.update(b)
    return h.hexdigest()


def same_copies(kind, fid):
    """the uploaded files with the same bytes as this one (the same file uploaded several times)"""
    d = _upload_dir(kind); p = os.path.join(d, os.path.basename(fid))
    h = sha1(p)
    return [n for n in sorted(os.listdir(d)) if os.path.isfile(os.path.join(d, n)) and sha1(os.path.join(d, n)) == h]


def delete_upload(cfg, kind, fid, conn=None):
    """an uploaded demand file / Plan Tracker, with every identical copy of it"""
    if kind not in ('demand', 'tracker'):
        raise ValueError('kind must be demand or tracker')
    d = _upload_dir(kind); p = os.path.join(d, os.path.basename(fid))
    if not os.path.isfile(p):
        raise FileNotFoundError(fid)
    moved = []
    for n in same_copies(kind, fid):
        src = os.path.join(d, n); dst = _dest(cfg, src)
        shutil.move(src, dst); moved.append(os.path.relpath(dst, cfg['library_root']).replace('\\', '/'))
    _audit(conn, 'uploads', f'{kind}/{os.path.basename(fid)}', dict(kind=kind, id=os.path.basename(fid), copies=len(moved)),
           dict(moved_to=moved), f'uploaded {kind} file deleted in the app (moved to 98_Backup)')
    return dict(moved_to=moved)
