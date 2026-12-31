"""Delete what Beda does not want any more (Beda 03-12): a plan (90_Plans), an uploaded demand file or Plan Tracker, a
free nesting, a trial of the Nesting lab (Beda 30-12).
Nothing is erased: the file or folder is MOVED to 98_Backup/<date>_deleted/<same relative path> (README: the folder has no
version control), one audit_log row per delete (who, what, where it went), and a build row of the app gets status
'deleted' so the lists stop showing it. Restore = move it back by hand.
An accepted plan is not deleted (D223): its actual cuts and open units are what the next plans are built from. Without
its folder the actual cuts could not be entered any more, and every later build waits for them."""
import datetime as dt, glob, hashlib, json, os, shutil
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


def _run_ids(rel):
    """the builds of the app (app_runs.csv) that made this plan Excel"""
    from .runner import RUNS_CSV
    norm = lambda p: os.path.normcase((p or '').replace('/', os.sep))
    return [r['run_id'] for r in read_csv(RUNS_CSV)[1] if r.get('excel') and norm(r['excel']) == norm(rel)]


def _refusal(cfg, conn, rel=None, run_id=None):
    """why this plan (its Excel) or build is not deleted -> dict(reason, actuals = the Excel whose Actual cuts tab is the way on),
    None when it can be. Its builds are known by its folder's app_run_params.json and by app_runs.csv."""
    if conn is None:
        return None
    from . import backlog, runner
    rel = rel or runner.excel_of_run(cfg, run_id)
    ids, nest_of = ([run_id] if run_id else []) + (_run_ids(rel) if rel else []), None
    if rel:
        try:
            p = runner._folder_json(os.path.join(cfg['library_root'], os.path.dirname(rel)), 'app_run_params.json') or {}
            ids.append(p.get('run_id')); nest_of = p.get('nest_of')
        except (OSError, ValueError, AttributeError):       # not a plan of the app, or not readable
            pass
    rid = next((i for i in ids if i and backlog.is_accepted(conn, i)), None)
    if rid is None and any(r.get('nest_of') in ids and r.get('status') == 'running' for r in read_csv(runner.RUNS_CSV)[1]) and any(ids):
        return dict(reason='The nesting of this plan is running: stop it first, or wait until it finishes', actuals=None)
    if rid is None:
        # its nesting is what the workshop cuts from, and the pieces it cuts ahead are counted on the plan while its build is there
        # (runner.link_nests): without it a later plan could cut them again. One that failed is not linked, and one whose every
        # day a newer nesting made has no days left (backlog._nest_pieces): these can go
        nests = runner.nests_of(cfg, nest_of) if nest_of and backlog.is_accepted(conn, nest_of) else []
        at = next((i for i, n in enumerate(nests) if n[0] in ids), None)
        # sheets cut from it are recorded (page Today): said before anything else, whatever became of the plan
        from . import today
        if cut := today.why_kept(conn, {*ids, nest_of}): return dict(reason=cut, actuals=None)
        if at is None or (nests[at][2] and set(nests[at][2]) <= {d for n in nests[at + 1:] for d in n[2]}):
            return None
        rid, why = nest_of, ('This is the nesting of an accepted plan, so it cannot be deleted: the workshop cuts from it, and the pieces it cuts '
                             'ahead are counted on that plan. It can go once a new nesting of the same days is made')
    elif any(w['plan_id'] == rid for w in backlog.pending_actuals(conn)):
        why = ('This plan is accepted, so it cannot be deleted: the next plan waits for its actual cuts. Enter them in its Actual cuts '
               '(0 for what was not cut), and what is left goes into the next plan')
    else:
        why = 'This plan is accepted, so it cannot be deleted: its actual cuts and open units are what the next plans are built from'
    return dict(reason=why, actuals=runner.excel_of_run(cfg, rid))


def delete_check(cfg, conn, rel=None, run_id=None):
    """would a delete of this plan (its Excel) or build go through -> dict(ok, reason, actuals); read only, the delete checks again"""
    if rel and not inside(os.path.join(cfg['library_root'], '90_Plans'), os.path.join(cfg['library_root'], rel)):
        raise FileNotFoundError(rel)
    no = _refusal(cfg, conn, rel, run_id)
    return dict(ok=no is None, reason=no and no['reason'], actuals=no and no['actuals'])


def deleted_to(cfg, conn, run_id):
    """where the folder of a deleted plan went (library-relative, still there), None when it is not known"""
    for r in conn.execute("SELECT after_json FROM audit_log WHERE table_name='plans' AND op='delete' ORDER BY id DESC"):
        a = json.loads(r[0] or '{}')
        if run_id in (a.get('app_runs') or []):
            return next((m for m in a.get('moved_to') or [] if os.path.exists(os.path.join(cfg['library_root'], m))), None)
    return None


def delete_plan(cfg, rel, conn=None, busy_folder=None, note=''):
    """rel = the plan Excel (library-relative, as /api/plans lists it). The plan's folder goes when it holds no other
    plan; otherwise only this Excel (and its flags file) goes. An accepted plan is refused."""
    from .runner import _ACCEPT_LOCK
    with _ACCEPT_LOCK:          # an accept sent at the same moment is before this check, or finds the plan gone
        return _delete_plan(cfg, rel, conn, busy_folder, note)


def _delete_plan(cfg, rel, conn, busy_folder, note):
    root = os.path.join(cfg['library_root'], '90_Plans')
    path = os.path.join(cfg['library_root'], rel)
    if not inside(root, path) or not os.path.isfile(path) or not os.path.basename(path).startswith('Cutting_Plan'):
        raise FileNotFoundError(rel)
    folder = os.path.dirname(path)
    if busy_folder and inside(os.path.abspath(busy_folder), folder):
        raise RuntimeError('This plan is being built now; delete it after the build ends')
    no = _refusal(cfg, conn, rel)
    if no:
        raise RuntimeError(no['reason'])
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
    ids = _run_ids(rel)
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
    no = _refusal(cfg, conn, run_id=run_id)
    if no:
        raise RuntimeError(no['reason'])
    update_row(RUNS_CSV, RUN_COLS, 'run_id', run_id, dict(status='deleted'))
    # 'builds', never 'app_runs': a planner from before D238, gone back to, would take that name for an edit against app_runs.csv
    _audit(conn, 'builds', run_id, dict(r), dict(status='deleted'), 'build row deleted in the app (no plan file)')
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


def delete_free_nest(cfg, jid, conn=None):
    """a free nesting with its drawings and DXF files. No plan and no backlog stands on it"""
    from . import free_nest, runner
    with runner._LOCK:
        jid, f = free_nest._folder(jid)
        if jid == free_nest._JOB['id'] and free_nest.running() or jid in free_nest._QUEUE: raise RuntimeError('This free nesting is running or waits its turn: stop it first')
        if conn is not None:
            from . import today
            if cut := today.why_kept(conn, [jid]): raise RuntimeError(cut)
        d = _dest(cfg, f); shutil.move(f, d)
    return _kept(cfg, conn, 'free_nest', jid, dict(id=jid), [d], 'free nesting')


def delete_trial(cfg, tid, conn=None):
    """a trial of the Nesting lab with its drawings"""
    from . import nest_lab
    to = []

    def dest(p): to.append(_dest(cfg, p)); return to[-1]
    e = nest_lab.take_out(cfg, tid, dest)
    return _kept(cfg, conn, 'nest_lab', tid, dict(id=tid, config=e.get('config')), to, 'trial of the Nesting lab')


def _kept(cfg, conn, table, key, before, to, what):
    moved = [os.path.relpath(d, cfg['library_root']).replace('\\', '/') for d in to]
    _audit(conn, table, key, before, dict(moved_to=moved), f'{what} deleted in the app (moved to 98_Backup)')
    return dict(moved_to=moved)
