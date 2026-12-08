# TX cutting plan from pLAN 1 (all open quantities, Thu 03-Dec to Thu 10-Dec-2026, 30 sets/day): the ONE build (99_Scripts/tx/plan_build, unchanged) in no-nesting, quantities-only mode.
# Usage:  E:\CL\.venv\Scripts\python run_thu.py [VERSION]     (default v1)
# 1 demand (make_demand.py)  2 fresh copy of the build code + library pickles into _run  3 plan.py  4 build_xlsx3.py via nonest.py
# 5 recalc in Office (Excel COM / LibreOffice)  6 plan flags  7 release_check2.py via nonest.py
import os, sys, shutil, subprocess, json, glob, hashlib, time, re
HERE = os.path.dirname(os.path.abspath(__file__)); CL = os.path.normpath(os.path.join(HERE, '..', '..'))
SRC = os.path.join((os.environ.get('ATC_ENGINE') or os.path.join(CL, '99_Scripts', 'tx')), 'plan_build'); RUN = os.path.join(HERE, '_run'); PLAN = os.path.join(RUN, 'plan')
VER = sys.argv[1] if len(sys.argv) > 1 else 'v1'; NAME = os.environ.get('PLAN_NAME', 'pLAN1_03-10Dec')
PY = sys.executable; T0 = time.time()
env = dict(os.environ, CL_ROOT=CL, PLAN_VER=VER, PLAN_OUT=os.path.join(RUN, 'out'), PULL_AHEAD=os.environ.get('PULL_AHEAD', '0'), PLAN_DAYTXT=os.environ.get('PLAN_DAYTXT', 'Thu 03-Dec-2026 to Thu 10-Dec-2026'), PLAN_ISSUE='02-Dec-2026', PYTHONUTF8='1', PYTHONIOENCODING='utf-8')
shutil.rmtree(RUN, ignore_errors=True); os.makedirs(PLAN, exist_ok=True); os.makedirs(env['PLAN_OUT'], exist_ok=True)
for f in ('P.pkl', 'A.pkl', 'B.pkl'): shutil.copy(os.path.join(SRC, f), RUN)
for f in glob.glob(os.path.join(SRC, 'plan', '*.py')) + [os.path.join(SRC, 'plan', 'head.html')]: shutil.copy(f, PLAN)
shutil.copy(os.path.join(HERE, 'nonest.py'), PLAN)


def run(args, cwd=PLAN, out=None):
    t = time.time(); r = subprocess.run([PY] + args, cwd=cwd, env=env, stdout=out or subprocess.DEVNULL, stderr=subprocess.STDOUT if out else None)
    print(f'  [{" ".join(args)} {time.time() - t:.0f} s] exit {r.returncode}', flush=True); return r.returncode


if run([os.path.join(HERE, 'make_demand.py'), 'rates'], cwd=HERE): sys.exit('demand (rates) failed')
if run(['plan.py']): sys.exit('plan.py (rates) failed')                     # sheets per unit per block for the day grouping
shutil.copy(os.path.join(PLAN, 'L.pkl'), os.path.join(PLAN, 'L_rates.pkl'))   # D081: the rough nesting preview needs the rates rows
with open(os.path.join(HERE, f'{NAME}_{VER}_day_grouping.txt'), 'w', encoding='utf-8', newline='\n') as f:
    if run([os.path.join(HERE, 'make_demand.py')], cwd=HERE, out=f): sys.exit('demand failed')
print(open(os.path.join(HERE, f'{NAME}_{VER}_day_grouping.txt'), encoding='utf-8').read())
if run(['plan.py']): sys.exit('plan.py failed')
if os.environ.get('NEST', '0') != '1':          # D081 preview build: fast rough nesting per expected sheet (no drawing)
    with open(os.path.join(HERE, 'nest_preview.log'), 'w', encoding='utf-8', newline='\n') as f:
        if run(['nest_preview.py', os.path.join(PLAN, 'L_rates.pkl'), os.path.join(PLAN, 'sched.json'),
                os.environ.get('NEST_METHOD') or 'repeat_fill', os.path.join(HERE, 'nest_preview.json')], out=f):
            print('rough nesting preview failed (plan is still built): see nest_preview.log')
    print(open(os.path.join(HERE, 'nest_preview.log'), encoding='utf-8', errors='replace').read().strip()[-400:])
json.dump([], open(os.path.join(PLAN, 'moves.json'), 'w'))      # quantities only: balance.py (Bodor hours) is not run -> no moves
if run(['nonest.py', 'build_xlsx3.py']): sys.exit('build_xlsx3 failed')
sys.path.insert(0, PLAN); os.environ.update(env)
import office
lo = os.path.join(PLAN, 'lo'); office.recalc([os.path.join(PLAN, 'raw_plan.xlsx')], lo)
XL = os.path.join(HERE, f'Cutting_Plan_TX_{NAME}_{VER}.xlsx'); shutil.copy(os.path.join(lo, 'raw_plan.xlsx'), XL)
import pandas as pd
O = json.load(open(os.path.join(PLAN, 'other.json'), encoding='utf-8'))
pd.DataFrame(O['flags'], columns=['day', 'model', 'assy', 'thk_mm', 'flag', 'drawing_sheets', 'erp_sheets']).drop_duplicates(
    ['model', 'assy', 'thk_mm', 'flag']).to_csv(os.path.join(HERE, f'{NAME}_{VER}_plan_flags.csv'), index=False, lineterminator='\n')
shutil.copy(os.path.join(PLAN, 'erp_fix.csv'), os.path.join(HERE, f'{NAME}_{VER}_erp_conflicts_used.csv'))
# build record: code + input hashes (D035 same inputs -> same plan)
h = lambda p: hashlib.sha256(open(p, 'rb').read()).hexdigest()[:16]
rec = {os.path.relpath(p, CL): h(p) for p in sorted(glob.glob(os.path.join(SRC, 'plan', '*.py'))) + [os.path.join(SRC, f) for f in ('P.pkl', 'A.pkl', 'B.pkl')]
       + [os.path.join(HERE, 'input', 'pLAN 1.xlsx'), os.path.join(PLAN, 'sched.json'), os.path.join(HERE, 'nonest.py')]
       + [p for p in [os.path.join(PLAN, 'sched_week.json')] if os.path.exists(p)]}      # D184: the plan the days made are days of
rec['fingerprint'] = json.load(open(os.path.join(PLAN, 'fingerprint.json')))
json.dump(rec, open(os.path.join(HERE, f'{NAME}_{VER}_build_record.json'), 'w', newline='\n'), indent=1)
with open(os.path.join(HERE, f'{NAME}_{VER}_release_check.txt'), 'w', encoding='utf-8', newline='\n') as f:
    run(['nonest.py', 'release_check2.py', XL], out=f)
try: print('  release check seconds:', open(os.path.join(PLAN, 'release_check_times.json'), encoding='utf-8').read().replace('\n', ''), flush=True)
except OSError: pass          # where the check's time went; a check that stopped early wrote none
for line in open(os.path.join(HERE, f'{NAME}_{VER}_release_check.txt'), encoding='utf-8', errors='replace'):
    if re.match(r'^[0-9]+\.|RELEASE|sheets issued|(INFO )?(Pieces|Fingerprints)|Traceback|Error', line): print(line.rstrip())
print('Excel ->', XL, f'TOTAL {time.time() - T0:.0f} s')

