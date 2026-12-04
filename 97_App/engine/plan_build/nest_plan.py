# 'Generate nesting' on a plan that is already built (freeze 03-12; coordinator 03-12 05:07). The app calls it on a plan
# folder made by run_thu.py with NEST=0 (quantities only). It does NOT run the scheduler or plan.py: it re-runs only the
# build step (build_xlsx3.py through nonest.py) with NEST=1 on the plan's own pinned working copy (<plan>/_run/plan: the
# code, L.pkl, sched.json, other_plan.json of that build), so the units, days and parts stay exactly those of the built plan.
#
#   python nest_plan.py <plan folder> [--preview] [--version v1-nest] [--no-pull]
#
# Nest settings: <plan>/nest_settings.json if present (env NEST_SETTINGS -> nest_modes.py), else the library file
# 10_TX_Library/nesting/nest_settings.json (nest_mode hybrid_repeat, cut_path, gap / edge, nestbolt_seconds, seed).
# Output (plan folder): Cutting_Plan_TX_<name>_<version>.xlsx, <name>_<version>_build_record.json (code + input hashes +
# plan / nest fingerprints), <name>_<version>_release_check.txt (release_check2, nesting items included), nesting files in
# _run/out (nest_blocks / nest_placements / pull_ahead / remnants + images) and pulled_ahead.csv (D076, for the app).
# --preview: fast estimate with rectangles only (MaxRects), in a separate copy (_run/plan_preview, _run/out_preview):
#   file name and every sheet title say PREVIEW; the release check is written but the result is never RELEASE OK.
# Deterministic: same plan folder + same settings -> same fingerprints (nesting seeds fixed, content-hash cache).
import datetime as dt, glob, hashlib, json, os, re, shutil, subprocess, sys, time

T0 = time.time()
args = [a for a in sys.argv[1:] if not a.startswith('--')]
flags = [a for a in sys.argv[1:] if a.startswith('--')]
if len(args) != 1: sys.exit(__doc__ if __doc__ else 'usage: nest_plan.py <plan folder> [--preview] [--version v1-nest] [--no-pull]')
HERE = os.path.abspath(args[0]); PREVIEW = '--preview' in flags
VER = next((f.split('=', 1)[1] for f in flags if f.startswith('--version=')), 'v1-nest') + ('-PREVIEW' if PREVIEW else '')
RUN = os.path.join(HERE, '_run'); SRCPLAN = os.path.join(RUN, 'plan')
for f in ('L.pkl', 'sched.json', 'nonest.py', 'build_xlsx3.py', 'release_check2.py'):
    if not os.path.exists(os.path.join(SRCPLAN, f)): sys.exit(f'nest_plan: {HERE} is not a built plan (_run/plan/{f} missing): build it first (NEST=0)')
CL = os.path.normpath(os.path.join(HERE, '..', '..'))
RP = json.load(open(os.path.join(HERE, 'app_run_params.json'), encoding='utf-8')) if os.path.exists(os.path.join(HERE, 'app_run_params.json')) else {}
NAME = os.environ.get('PLAN_NAME') or RP.get('plan_name')
if not NAME:
    xs = sorted(glob.glob(os.path.join(HERE, 'Cutting_Plan_TX_*_v1.xlsx')))
    NAME = re.sub(r'^Cutting_Plan_TX_|_v1\.xlsx$', '', os.path.basename(xs[0])) if xs else 'plan'
PLAN = SRCPLAN
if PREVIEW:            # never touch the real working copy
    PLAN = os.path.join(RUN, 'plan_preview'); shutil.rmtree(PLAN, ignore_errors=True)
    shutil.copytree(SRCPLAN, PLAN, ignore=shutil.ignore_patterns('nest_cache', 'lo', '__pycache__'))
    if not os.path.exists(os.path.join(SRCPLAN, 'other_plan.json')): sys.exit('nest_plan: plan built before the freeze (no other_plan.json): re-build it once')
elif not os.path.exists(os.path.join(PLAN, 'other_plan.json')):
    sys.exit('nest_plan: plan built before the freeze (no other_plan.json): re-build it once, then Generate nesting')
OUT = os.path.join(RUN, 'out_preview' if PREVIEW else 'out'); shutil.rmtree(OUT, ignore_errors=True); os.makedirs(OUT)
SR = os.path.join(HERE, 'schedule_report.json')
_D = [dt.date.fromisoformat(x['date']) for x in json.load(open(SR, encoding='utf-8'))['per_day']] if os.path.exists(SR) else []
DAYTXT = (f'{_D[0]:%a %d-%b-%Y}' + (f' to {_D[-1]:%a %d-%b-%Y}' if len(_D) > 1 else '')) if _D else os.environ.get('PLAN_DAYTXT', '')
NS = os.path.join(HERE, 'nest_settings.json')
env = dict(os.environ, CL_ROOT=CL, PLAN_VER=VER, PLAN_OUT=OUT, NEST='1', PULL_AHEAD='0' if '--no-pull' in flags else '1',
           PLAN_DAYTXT=DAYTXT, PLAN_ISSUE=os.environ.get('PLAN_ISSUE', f'{dt.date.today():%d-%b-%Y}'), PYTHONUTF8='1', PYTHONIOENCODING='utf-8')
if os.path.exists(NS): env['NEST_SETTINGS'] = NS
PY = sys.executable


def run(a, out=None):
    t = time.time(); r = subprocess.run([PY] + a, cwd=PLAN, env=env, stdout=out or subprocess.DEVNULL, stderr=subprocess.STDOUT if out else None)
    print(f'  [{" ".join(a)} {time.time() - t:.0f} s] exit {r.returncode}', flush=True); return r.returncode


PAS = [os.path.join(HERE, n) for n in ('pulled_ahead.csv', 'cut_on_earlier_day.csv')]     # build_xlsx3 writes them to the plan folder; a preview must not replace them
PA_KEEP = {p: open(p, 'rb').read() for p in PAS if PREVIEW and os.path.exists(p)}
if PREVIEW:            # rectangles only: the build step with the MaxRects engine
    open(os.path.join(PLAN, '_preview_build.py'), 'w', encoding='utf-8', newline='\n').write(
        "import runpy, sys, nesting\nnesting.ENGINE = 'maxrects'\nsys.argv = ['nonest.py', 'build_xlsx3.py']\n"
        "runpy.run_path('nonest.py', run_name='__main__')\n")
    rc = run(['_preview_build.py'])
else:
    rc = run(['nonest.py', 'build_xlsx3.py'])
for PA in (PAS if PREVIEW else []):
    if PA in PA_KEEP: open(PA, 'wb').write(PA_KEEP[PA])
    elif os.path.exists(PA): os.remove(PA)
if rc: sys.exit('nest_plan: build_xlsx3 failed')
sys.path.insert(0, PLAN); os.environ.update(env)
import office
lo = os.path.join(PLAN, 'lo'); office.recalc([os.path.join(PLAN, 'raw_plan.xlsx')], lo)
XL = os.path.join(HERE, f'Cutting_Plan_TX_{NAME}_{VER}.xlsx'); shutil.copy(os.path.join(lo, 'raw_plan.xlsx'), XL)
if PREVIEW:            # every sheet title says PREVIEW
    import openpyxl
    wb = openpyxl.load_workbook(XL)
    for ws in wb.worksheets:
        ws.sheet_properties.tabColor = 'FF9900'
        if ws.title in ('Summary', 'Build info'): ws.insert_rows(1); ws['A1'] = 'PREVIEW - rectangles only (MaxRects estimate), not the nesting of record; never released'
    wb.save(XL)
h = lambda p: hashlib.sha256(open(p, 'rb').read()).hexdigest()[:16]
rec = {os.path.relpath(p, CL): h(p) for p in sorted(glob.glob(os.path.join(PLAN, '*.py'))) + [os.path.join(RUN, f) for f in ('P.pkl', 'A.pkl', 'B.pkl')]
       + [os.path.join(PLAN, 'sched.json'), os.path.join(PLAN, 'sched_week.json'), os.path.join(PLAN, 'L.pkl')] + ([NS] if os.path.exists(NS) else []) if os.path.exists(p)}
rec['fingerprint'] = json.load(open(os.path.join(PLAN, 'fingerprint.json')))
rec['mode'] = 'PREVIEW (MaxRects)' if PREVIEW else 'nesting of record'
json.dump(rec, open(os.path.join(HERE, f'{NAME}_{VER}_build_record.json'), 'w', newline='\n'), indent=1)
RC = os.path.join(HERE, f'{NAME}_{VER}_release_check.txt')
with open(RC, 'w', encoding='utf-8', newline='\n') as f:
    if PREVIEW: f.write('PREVIEW - rectangles only; this is never RELEASE OK\n'); f.flush()
    run(['nonest.py', 'release_check2.py', XL], out=f)
try: print('  release check seconds:', open(os.path.join(PLAN, 'release_check_times.json'), encoding='utf-8').read().replace('\n', ''), flush=True)
except OSError: pass          # where the check's time went; a check that stopped early wrote none
if PREVIEW:            # a preview is never released
    t = open(RC, encoding='utf-8').read().replace('RELEASE OK', 'PREVIEW (not released)'); open(RC, 'w', encoding='utf-8', newline='\n').write(t)
for line in open(RC, encoding='utf-8', errors='replace'):
    if re.match(r'^[0-9]+\.|RELEASE|PREVIEW|(INFO )?(Pieces|Fingerprints)|Traceback|Error', line): print(line.rstrip())
print('fingerprint', rec['fingerprint'], '| Excel ->', XL, f'| TOTAL {time.time() - T0:.0f} s')
