# ONE build (D035 plans are code, D059 portable): library -> plan -> balance -> pull-ahead + expected nesting -> Excel
# -> release check. Same inputs -> same plan. Works on Windows and Linux.
# Usage:  python run_all.py [VERSION] [OUTPUT_FOLDER]      (defaults: v2.5, <CL>\90_Plans\TX_W48_<VERSION>)
import os, sys, subprocess, shutil, json, time, glob
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from clroot import CL
PLAN = os.path.join(HERE, 'plan'); PY = sys.executable; T0 = time.time()
VER = (sys.argv[1] if len(sys.argv) > 1 else None) or os.environ.get('PLAN_VER') or 'v2.5'
OUT = (sys.argv[2] if len(sys.argv) > 2 else None) or os.environ.get('PLAN_OUT') or os.path.join(CL, '90_Plans', f'TX_W48_{VER}')
os.makedirs(OUT, exist_ok=True)
os.environ.update(PLAN_VER=VER, PLAN_OUT=OUT)
os.environ.setdefault('NEST_CACHE', os.path.join(PLAN, 'nest_cache'))   # D048: true-shape nests cached by content hash
os.environ.setdefault('PYTHONIOENCODING', 'utf-8'); os.environ.setdefault('PYTHONUTF8', '1')   # same text encoding on Windows and Linux


import office
print('office  ->', office.backend())


def run(script, *args, cwd=HERE, quiet=False, ok=(0,)):
    t = time.time()
    r = subprocess.run([PY, script, *args], cwd=cwd, stdout=subprocess.DEVNULL if quiet else None)
    print(f'  [{script} {time.time() - t:.0f} s]', flush=True)
    if r.returncode not in ok: sys.exit(f'{script} failed (exit {r.returncode})')
    return r.returncode


print('library ->', CL); print('output  ->', OUT)
for s in ('build.py', 'parts.py', 'geom_apply.py', 'excel.py', 'lib.py'):
    run(s, quiet=(s != 'geom_apply.py'))
if os.path.exists(os.path.join(PLAN, 'nest_extra.json')): os.remove(os.path.join(PLAN, 'nest_extra.json'))
for it in range(6):                       # D039 loop: a drawn-nest raise that puts a Bodor over 22 h plans that day lower
    run('sched.py', cwd=PLAN, quiet=True); run('plan.py', cwd=PLAN, quiet=True)
    run('balance.py', '43.7', cwd=PLAN); run('plan.py', cwd=PLAN, quiet=True)
    if run('nest_pre.py', cwd=PLAN, ok=(0, 3)) == 0: break
run('build_xlsx3.py', cwd=PLAN)
lo = os.path.join(PLAN, 'lo'); shutil.rmtree(lo, ignore_errors=True); os.makedirs(lo)
office.recalc([os.path.join(PLAN, 'raw_plan.xlsx')], lo)   # LibreOffice or MS Excel (D059)
XL = os.path.join(OUT, f'Cutting_Plan_W48_TX_{VER}.xlsx'); shutil.copy(os.path.join(lo, 'raw_plan.xlsx'), XL)
import pandas as pd
O = json.load(open(os.path.join(PLAN, 'other.json')))
F = pd.DataFrame(O['flags'], columns=['day', 'model', 'assy', 'thk_mm', 'flag', 'drawing_sheets', 'erp_sheets']).drop_duplicates(['model', 'assy', 'thk_mm', 'flag'])
F.to_csv(os.path.join(OUT, f'W48_{VER}_plan_flags.csv'), index=False, lineterminator='\n')
shutil.copy(os.path.join(PLAN, 'erp_fix.csv'), os.path.join(OUT, f'W48_{VER}_erp_conflicts_used.csv'))
rc = os.path.join(OUT, f'W48_{VER}_release_check.txt')
try:
    with open(rc, 'w', encoding='utf-8', newline='\n') as f:
        subprocess.run([PY, 'release_check2.py', XL], cwd=PLAN, stdout=f, stderr=subprocess.STDOUT, timeout=1800)
except subprocess.TimeoutExpired:
    print('release check timed out')
import re
for line in open(rc, encoding='utf-8', errors='replace'):
    if re.match(r'^[0-9]+\.|RELEASE|sheets issued|(INFO )?(Pieces|Fingerprints)', line): print(line.rstrip())
print(f'TOTAL {time.time() - T0:.0f} s')
