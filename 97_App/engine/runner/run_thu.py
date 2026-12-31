# TX cutting plan from pLAN 1 (all open quantities, Thu 03-Dec to Thu 10-Dec-2026, 30 sets/day): the ONE build (99_Scripts/tx/plan_build, unchanged) (quantities only; nested when NEST=1).
# Usage:  E:\CL\.venv\Scripts\python run_thu.py [VERSION]     (default v1)
# 1 demand (make_demand.py)  2 fresh copy of the build code + the assemblies / ERP pickles into _run (the cut parts are read from the library, ADR 0053)  3 plan.py  4 build_xlsx3.py
# 5 recalc in Office (Excel COM / LibreOffice)  6 plan flags  7 release_check2.py
import os, sys, shutil, subprocess, json, glob, hashlib, time, re
HERE = os.path.dirname(os.path.abspath(__file__)); CL = os.path.normpath(os.path.join(HERE, '..', '..'))
SRC = os.path.join((os.environ.get('ATC_ENGINE') or os.path.join(CL, '99_Scripts', 'tx')), 'plan_build'); RUN = os.path.join(HERE, '_run'); PLAN = os.path.join(RUN, 'plan')
VER = sys.argv[1] if len(sys.argv) > 1 else 'v1'; NAME = os.environ.get('PLAN_NAME', 'pLAN1_03-10Dec')
PY = sys.executable; T0 = time.time()
env = dict(os.environ, CL_ROOT=CL, PLAN_VER=VER, PLAN_OUT=os.path.join(RUN, 'out'), PLAN_DAYTXT=os.environ.get('PLAN_DAYTXT', 'Thu 03-Dec-2026 to Thu 10-Dec-2026'), PLAN_ISSUE=os.environ.get('PLAN_ISSUE', '02-Dec-2026'), PYTHONUTF8='1', PYTHONIOENCODING='utf-8')
shutil.rmtree(RUN, ignore_errors=True); os.makedirs(PLAN, exist_ok=True); os.makedirs(env['PLAN_OUT'], exist_ok=True)
for f in ('A.pkl', 'B.pkl'): shutil.copy(os.path.join(SRC, f), RUN)
for f in glob.glob(os.path.join(SRC, 'plan', '*.py')): shutil.copy(f, PLAN)
# B4: the clock of the build -> stage_times.json beside the plan (stage_clock.py); a stage ends where CK.lap names it
env['NEST_COUNT'] = os.path.join(RUN, 'nest_count.log')
# B2: the app's data folder keeps the batch study of each model (study_cache.py); a build that is not the app's (no such folder) keeps none
if 'STUDY_CACHE' not in env and os.path.isdir(_D := os.path.join(os.path.dirname(os.path.dirname(SRC)), 'data')): env['STUDY_CACHE'] = os.path.join(_D, 'study_cache')
sys.path.insert(0, PLAN)
import stage_clock, parts_source
CK = stage_clock.Clock(os.path.join(HERE, 'stage_times.json'), env['NEST_COUNT'], 'stages', T0); CK.lap('copying the build code')


def run(args, *, stage, cwd=PLAN, out=None):
    r = subprocess.run([PY] + args, cwd=cwd, env=env, stdout=out or subprocess.DEVNULL, stderr=subprocess.STDOUT if out else None)
    CK.lap(stage, parts=stage_clock.take_parts(PLAN))
    print(f'  [{" ".join(args)} {CK.laps[-1]["seconds"]:.0f} s] exit {r.returncode}', flush=True); return r.returncode


if run([os.path.join(HERE, 'make_demand.py'), 'rates'], cwd=HERE, stage='demand, first pass'): sys.exit('demand (rates) failed')
if run(['plan.py'], stage='plan rows, first pass'): sys.exit('plan.py (rates) failed')                     # sheets per unit per block for the day grouping
shutil.copy(os.path.join(PLAN, 'L.pkl'), os.path.join(PLAN, 'L_rates.pkl'))   # D081: the rough nesting preview needs the rates rows
BK = os.path.join(HERE, 'batch_k.json')
if os.path.exists(BK): os.remove(BK)                                          # never an older run's batch sizes
_SP = json.load(open(os.path.join(HERE, 'sched_params.json'), encoding='utf-8-sig'))      # the plan's parameters (the runner writes them before every build)
_FIT = _SP.get('plan_method') == 'fit_nesting'                         # ADR 0067
if not _FIT and _SP.get('plan_method') != 'manual' and os.environ.get('BATCH_STUDY', '1') != '0':
    # D211 batch per model (scheduler plans; a manual plan, D190, keeps Beda's own days and a fit_nesting plan, ADR 0067, moves whole BoMs by sheets a day): the options of every model's batch size K on all its thicknesses, Beda's pick
    # (batch_picks.json) else the best K -> batch_k.json: the scheduler puts whole batches on a day, the nesting cuts kits of K
    with open(os.path.join(HERE, 'batch_study.log'), 'w', encoding='utf-8', newline='\n') as f:
        if run(['study_cache.py', os.path.join(PLAN, 'L_rates.pkl'), os.path.join(PLAN, 'sched.json'), os.path.join(HERE, 'batch_study.json'),
                os.path.join(HERE, 'batch_picks.json'), BK], out=f, stage='batch study'):
            print('batch study failed (plan is built without batches): see batch_study.log')
    if os.path.exists(BK): env['NEST_BATCH_K'] = open(BK, encoding='utf-8').read()
    _PK = os.path.join(HERE, 'batch_picks.json')
    if os.path.exists(_PK): env['NEST_BATCH_PICKS'] = open(_PK, encoding='utf-8').read()      # a person's pick holds; the best K is one way of a block (R12)
DG = os.path.join(HERE, f'{NAME}_{VER}_day_grouping.txt')
with open(DG, 'w', encoding='utf-8', newline='\n') as f: bad = run([os.path.join(HERE, 'make_demand.py')], cwd=HERE, out=f, stage='demand and days')
if bad: sys.exit('The days could not be planned: ' + (open(DG, encoding='utf-8', errors='replace').read().strip().splitlines() or ['no reason given'])[-1])      # its last line is the reason
print(open(os.path.join(HERE, f'{NAME}_{VER}_day_grouping.txt'), encoding='utf-8').read())
# the title's day range is known only now, from the scheduler's own report: the workshop days of the plan
import datetime as _dt; _R = json.load(open(os.path.join(HERE, 'schedule_report.json'), encoding='utf-8')); _W = set(_R.get('workshop_days') or [x['day'] for x in _R['per_day']]); _D = [_dt.date.fromisoformat(x['date']) for x in _R['per_day'] if x['day'] in _W]
env['PLAN_DAYTXT'] = f'{_D[0]:%a %d-%b-%Y}' + (f' to {_D[-1]:%a %d-%b-%Y}' if len(_D) > 1 else '')
if run(['plan.py'], stage='plan rows'): sys.exit('plan.py failed')
# D081 preview build: fast rough nesting per expected sheet (no drawing). ADR 0067: a fit_nesting plan's days are checked
# on it for the operator's own nesting (plan_fit, the warning before Accept), so that plan gets it with its nesting too
if os.environ.get('NEST', '0') != '1' or _FIT:
    with open(os.path.join(HERE, 'nest_preview.log'), 'w', encoding='utf-8', newline='\n') as f:
        if run(['nest_preview.py', os.path.join(PLAN, 'L_rates.pkl'), os.path.join(PLAN, 'sched.json'),
                os.path.join(HERE, 'nest_preview.json')], out=f, stage='rough nesting'):
            print('rough nesting preview failed (plan is still built): see nest_preview.log')
    print(open(os.path.join(HERE, 'nest_preview.log'), encoding='utf-8', errors='replace').read().strip()[-400:])
print('step: the workbook' + (' and its nesting' if os.environ.get('NEST', '0') == '1' else ''), flush=True)   # #377 the badge's progress
if run(['build_xlsx3.py'], stage='workbook and nesting' if os.environ.get('NEST', '0') == '1' else 'workbook'): sys.exit('build_xlsx3 failed')
os.environ.update(env)
import office
print('step: recalculating the workbook', flush=True)
lo = os.path.join(PLAN, 'lo'); office.recalc([os.path.join(PLAN, 'raw_plan.xlsx')], lo)
XL = os.path.join(HERE, f'Cutting_Plan_TX_{NAME}_{VER}.xlsx'); shutil.copy(os.path.join(lo, 'raw_plan.xlsx'), XL)
CK.lap('recalculating the workbook')
import pandas as pd
O = json.load(open(os.path.join(PLAN, 'other.json'), encoding='utf-8'))
pd.DataFrame(O['flags'], columns=['day', 'model', 'assy', 'thk_mm', 'flag', 'drawing_sheets', 'erp_sheets']).drop_duplicates(
    ['model', 'assy', 'thk_mm', 'flag']).to_csv(os.path.join(HERE, f'{NAME}_{VER}_plan_flags.csv'), index=False, lineterminator='\n')
shutil.copy(os.path.join(PLAN, 'erp_fix.csv'), os.path.join(HERE, f'{NAME}_{VER}_erp_conflicts_used.csv'))
# ADR 0071 (#463): <plan folder>/cut_already.csv = the pieces this plan does not cut because they are cut already (the
# papers' pieces beyond the complete units, an older plan's pieces pulled ahead), row by row of the days made: the plan
# page lists them and Production Control counts them on its plan lines. A row cut already in full is in no sheet of the
# workbook, so each row carries what a line of the Machine plan needs: the row's units, machine and sheet (a sheet
# row: thickness, material, sheet size; a profile row: its cut size). Always written (header only when none).
_CAP = os.path.join(PLAN, 'cut_ahead_applied.json')
pd.DataFrame([dict(day=x['day'], model=x['model'], so=x['so'], mo=x['mo'], assy=x['assy'], part_id=x['part'], qty=int(x['pieces']),
                   kind=x.get('kind') or 'sheet', source_plan=x.get('source_plan') or '', units=int(x.get('units') or 0),
                   machine=x.get('machine') or '', thk_mm=x.get('thk', ''), material=x.get('mat') or '', size=x.get('size') or '')
              for x in (json.load(open(_CAP, encoding='utf-8')) if os.path.exists(_CAP) else []) if x['day'] in O['prof']],
             columns=['day', 'model', 'so', 'mo', 'assy', 'part_id', 'qty', 'kind', 'source_plan', 'units', 'machine', 'thk_mm', 'material', 'size']).to_csv(
    os.path.join(HERE, 'cut_already.csv'), index=False, lineterminator='\n')
_LOOSE = os.path.join(PLAN, 'cut_loose.json')      # {model: pieces cut already under a name this plan does not have}
if os.path.exists(_LOOSE) and json.load(open(_LOOSE)): shutil.copy(_LOOSE, os.path.join(HERE, 'cut_loose.json'))
# build record: code + input hashes (D035 same inputs -> same plan)
h = lambda p: hashlib.sha256(open(p, 'rb').read()).hexdigest()[:16]
rec = {os.path.relpath(p, CL): h(p) for p in sorted(glob.glob(os.path.join(SRC, 'plan', '*.py'))) + [os.path.join(SRC, f) for f in ('A.pkl', 'B.pkl')] + [parts_source.path(CL)]
       + sorted(p for d in ('geometry', 'place', 'produce', 'rules') for p in glob.glob(os.path.join(CL, '97_App', 'engine', 'nestlab', d, '**', '*.py'), recursive=True))       # the ways of a block (nest_ways.py)
       + [os.path.join(HERE, 'input', 'pLAN 1.xlsx'), os.path.join(PLAN, 'sched.json')]
       + [p for p in [os.path.join(PLAN, 'sched_week.json'), BK, os.path.join(PLAN, 'machines.json')] if os.path.exists(p)]}      # D184: the plan the days made are days of; #256 the machines
rec['fingerprint'] = json.load(open(os.path.join(PLAN, 'fingerprint.json')))
json.dump(rec, open(os.path.join(HERE, f'{NAME}_{VER}_build_record.json'), 'w', newline='\n'), indent=1)
CK.lap('flags and build record')
with open(os.path.join(HERE, f'{NAME}_{VER}_release_check.txt'), 'w', encoding='utf-8', newline='\n') as f:
    print('step: release check', flush=True); run(['release_check2.py', XL], out=f, stage='release check')
print('  release check seconds:', ', '.join(f"{x['part']} {x['seconds']:g}" for x in CK.laps[-1].get('parts', [])), flush=True)     # where the check's time went
for line in open(os.path.join(HERE, f'{NAME}_{VER}_release_check.txt'), encoding='utf-8', errors='replace'):
    if re.match(r'^[0-9]+\.|RELEASE|sheets issued|(INFO )?(Pieces|Fingerprints)|Traceback|Error', line): print(line.rstrip())
CK.lap('reading the verdict'); CK.write(done=True)
print('Excel ->', XL, f'TOTAL {time.time() - T0:.0f} s')

