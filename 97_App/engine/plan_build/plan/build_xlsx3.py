# W48 TX cutting plan - Excel with ONE BOM drop-down (Summary!C5) that filters every sheet (Beda 01-12-2026).
# Plain Excel formulas only (SUMIFS / COUNTIFS / INDEX / MATCH / CEILING) - works in Excel 2010+, Excel mobile, LibreOffice.
import clroot as _CLR  # D059 portable paths
import parts_source
import stage_clock; _CK = stage_clock.Clock(stage_clock.PARTS)      # B4: the parts of this stage of the build
import pandas as pd, json, math, re, collections, openpyxl, os
import nesting
import machines as MC      # the columns of a profile line (ADR 0071)
import nest_dxf     # stdlib + shapely only (ezdxf is imported inside to_dxf)
import day_summary
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter as CL
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.workbook.defined_name import DefinedName
from openpyxl.formatting.rule import FormulaRule

L = pd.read_pickle('L.pkl'); O = json.load(open('other_plan.json' if os.path.exists('other_plan.json') else 'other.json')); S = json.load(open('sched.json'))   # other_plan.json = plan.py's copy (nest_plan.py re-run)
M = pd.read_csv(parts_source.file('tx_models.csv'))
DAYS = list(S.keys())
# D184 (Beda 04-12: a day of a build is that day of the week plan): sched_week.json = the days of the plan that DAYS are days of,
# when the build makes only some of them. L.pkl holds the rows of all of them; the nesting walks through them and gives back the
# days made, and everything written here is of DAYS
WEEK_DAYS = list(nesting.week_sched(S))
DL = {d: nest_dxf.day_label(d) for d in WEEK_DAYS}      # the day labels of this plan (D184: of every day of its week)
ORDER_M = {'MS HR': 0, 'GI': 1, 'SS': 2, 'Aluzinc': 3, 'Aluminium': 4}
ASSY_ORDER = ['CF', 'TC', 'TN', 'CB']
F = 'Arial'; B = Font(name=F, bold=True); N = Font(name=F); HF = Font(name=F, bold=True, color='FFFFFF')
HDR = PatternFill('solid', fgColor='1F3864'); TOT = PatternFill('solid', fgColor='FFF2CC'); SELF = PatternFill('solid', fgColor='FFFF00')
BAND = PatternFill('solid', fgColor='EEF3FA'); SUBF = PatternFill('solid', fgColor='D9E1F2')
thin = Side(style='thin', color='BFBFBF'); BOX = Border(left=thin, right=thin, top=thin, bottom=thin)
CEN = Alignment(horizontal='center', vertical='center', wrap_text=True); LEFT = Alignment(horizontal='left', vertical='center', wrap_text=True)
NUM2 = '0.00;-0.00;"-"'; NUM0 = '0;-0;"-"'; GEN = 'General;-General;"-"'
SEL = 'SEL_BOM'
VER = os.environ.get('PLAN_VER', 'v2.5')
NEST = os.environ.get('NEST', '0') == '1'      # the build nests (Generate nesting); else quantities only, no nesting (Beda 02-12)
PULL = NEST      # D036: a nested build pulls ahead (Repeat + fill, the one way, ADR 0073)
DAYTXT = os.environ.get('PLAN_DAYTXT', 'Thu 03-Dec-2026'); ISSUE = os.environ.get('PLAN_ISSUE', '02-Dec-2026')      # the title's days + issue date (run_thu.py)
OUTDIR = os.environ.get('PLAN_OUT', _CLR.CL + '/90_Plans/TX_out')
os.makedirs(OUTDIR, exist_ok=True)
def tf(t): return int(t) if float(t).is_integer() else float(t)
def sz(s): return s.replace('x', ' x ')
def head(ws, t2, filt=True):
    ws['A1'] = f'TRANSFORMER CUTTING PLAN - {DAYTXT.upper()} ({VER}, BOM based)'; ws['A1'].font = Font(name=F, bold=True, size=14)
    ws['A2'] = t2; ws['A2'].font = B
    ws['A3'] = f'Department: Cutting - Steel Fabrication    |    Issue date: {ISSUE}'; ws['A3'].font = Font(name=F, color='595959')
    if filt:
        ws['A4'] = f'="BOM filter: "&{SEL}&"   (choose the BOM on the Summary sheet, cell C5)"'; ws['A4'].font = Font(name=F, bold=True, color='C00000')
def hdr(ws, r, vals, c0=1):
    for i, v in enumerate(vals):
        c = ws.cell(r, c0 + i, v); c.font = HF; c.fill = HDR; c.alignment = CEN; c.border = BOX
def put(ws, r, vals, c0=1, font=N, fill=None, fmt=None):
    for i, v in enumerate(vals):
        c = ws.cell(r, c0 + i, v); c.font = font; c.border = BOX
        c.alignment = LEFT if (isinstance(v, str) and len(v) > 18 and not v.startswith('=')) else CEN
        if fill: c.fill = fill
        if fmt and fmt[i]: c.number_format = fmt[i]
def widths(ws, w):
    for i, x in enumerate(w, 1): ws.column_dimensions[CL(i)].width = x

# ---------------- plan data ----------------
L['mat'] = L.mat.fillna('MS HR'); L['o'] = L.mat.map(ORDER_M)
L = L.sort_values(['day', 'machine', 'o', 'thk', 'size', 'model', 'mo', 'assy', 'part'], key=lambda c: c.map({d: i for i, d in enumerate(WEEK_DAYS)}) if c.name == 'day' else c).reset_index(drop=True)
PR = pd.DataFrame(_pr := [x for v in O['prof'].values() for x in v], columns=None if _pr else MC.PROFILE_LINE); FN = pd.DataFrame(_fn := [x for v in O['fins'].values() for x in v], columns=None if _fn else MC.FIN_LINE)
def clean_size(x):
    size = re.sub(r'^\s*\d+\.\d+\s*', '', str(x['size'])).strip()
    size = re.sub(r'\s+-\s+ready-made,\s+058 drawing.*$', ' (ready-made)', size)     # D050 print: drawing file name stays in the library
    return '-' if (size == x.part.strip() or size.lower() == 'nan' or not re.search(r'\d', size)) else size
PR['size2'] = [clean_size(x) for _, x in PR.iterrows()]; PR['part'] = PR.part.str.replace(r'\s+PCs$', '', regex=True)
PR = PR.sort_values(['day', 'machine', 'model', 'mo', 'assy'], key=lambda c: c.map({d: i for i, d in enumerate(DAYS)}) if c.name == 'day' else c).reset_index(drop=True)
# ---- expected nesting + pull-ahead (D032-D036): last partial sheet per day takes D+1/D+2 parts; deducted from their own day
SORTK = ['day', 'machine', 'o', 'thk', 'size', 'model', 'mo', 'assy', 'part']
DKEY = lambda c: c.map({d: i for i, d in enumerate(WEEK_DAYS)}) if c.name == 'day' else c
L_base = L.copy(); L_base.to_pickle('L_base.pkl')
nesting.PROGRESS = True                 # #377 where the nesting is, in the build log
_CK.lap('reading the plan')
BL, L, PULLS = nesting.build(L, pull=PULL, days=DAYS) if NEST else nesting.no_nest(L, days=DAYS)
if NEST: _CK.lap('nesting')
nesting.progress('drawings, DXF files and the workbook')
# the pull ledger of a build of some days (D184): CUTS = the pieces cut on a day made (the pull rows of the day sheets); EARLY = the
# pieces of a day made that an EARLIER day of the week plan cuts and this build does not make: not on the day sheet, flagged
CUTS, EARLY = PULLS[PULLS.to_day.isin(DAYS)], PULLS[~PULLS.to_day.isin(DAYS)]
L = L.sort_values(SORTK, key=DKEY).reset_index(drop=True); BL = nesting.number(BL, L)
O['load'] = {d: {m: float(round(L[(L.day == d) & (L.machine == m)]['min'].sum() / 60, 1)) for m in ['Bodor 1', 'Bodor 2']} for d in DAYS}
for b_ in BL:      # D039: blocks raised to the drawn nest go to the plan flags
    if b_.get('raised'):
        O['flags'].append([b_['day'], ', '.join(sorted(b_['rows'].model.unique())), b_['machine'], b_['thk'],
                           f"sheets to issue raised to the drawn nest (D039): {b_['mat']} {b_['thk']:g} mm {b_['size']} {b_['raised'][0]:.2f} -> {b_['raised'][1]}", b_['raised'][1], b_['raised'][0]])
if 'note' in L.columns:   # D041: parts sized only in a sub-drawing - don't cut from the estimate
    for x in L[L.note.fillna('') != ''].itertuples():
        O['flags'].append([x.day, x.model, x.assy, x.thk, f'{x.part}: {x.note}', 0, round(float(x.sheets), 2)])
if 'note' in PR.columns:   # D047: profile / rod / pipe lines without a cut length
    for x in PR[PR.note.fillna('') != ''].itertuples():
        O['flags'].append([x.day, x.model, x.assy, '', f'{x.machine}: {x.part} ({x.size2}): {x.note}', 0, 0])
for b_ in BL:      # drawing needed more than the own plan before pulls; pull-ahead filled the space (no raise needed)
    if b_.get('drawing_need'):
        O['flags'].append([b_['day'], ', '.join(sorted(b_['rows'][b_['rows'].pull_from == ''].model.unique())), b_['machine'], b_['thk'],
                           f"drawing needs {b_['drawing_need'][1]} sheets for the own parts (plan {b_['drawing_need'][0]:.2f}, {b_['mat']} {b_['thk']:g} mm {b_['size']}); extra space filled by pull-ahead (D039/D045)", b_['drawing_need'][1], b_['drawing_need'][0]])
for (frm_, to_, m_, a_, t_), g_ in EARLY.groupby(['from_day', 'to_day', 'model', 'assy', 'thk_mm'], sort=False):
    O['flags'].append([frm_, m_, a_, t_, f"{int(g_.pieces.sum())} pcs of {frm_} are cut on {to_} in the week plan (pull-ahead), not in this build (D184): "
                       + ', '.join(f'{int(n_)} x {p_}' for p_, n_ in g_.groupby('part', sort=False).pieces.sum().items()), 0, 0])
json.dump(O, open('other.json', 'w', newline='\n'), indent=1, default=str)
PL = nesting.placements(BL); NS = nesting.summary(BL); RM = nesting.remnants(BL)
RM.to_csv(os.path.join(OUTDIR, 'remnants.csv'), index=False, lineterminator='\n')
PL.to_csv(os.path.join(OUTDIR, 'nest_placements.csv'), index=False, lineterminator='\n'); NS.to_csv(os.path.join(OUTDIR, 'nest_blocks.csv'), index=False, lineterminator='\n')
if NEST and nesting.HN.inputs()['blocks']:                        # A047: what became of the nests a hand changed, also of a plan this one changes
    json.dump(nesting.HN.said(BL, set(DAYS), set(WEEK_DAYS)), open(os.path.join(OUTDIR, 'hand_said.json'), 'w', encoding='utf-8', newline='\n'), indent=1, ensure_ascii=False)
nesting.kpis(BL).to_csv(os.path.join(OUTDIR, 'nest_kpis.csv'), index=False, lineterminator='\n')     # #465 use per thickness vs the operator
CUTS.drop(columns=['rid_from', 'rid_to', 'units_src'], errors='ignore').to_csv(os.path.join(OUTDIR, 'pull_ahead.csv'), index=False, lineterminator='\n')
FP_PLAN = nesting.fingerprint(L[['day', 'machine', 'mat', 'thk', 'size', 'model', 'so', 'mo', 'assy', 'part', 'units', 'qty', 'sheets']].astype(str))
FP_NEST = nesting.fingerprint(PL)
ISS = L.groupby(['day', 'machine', 'mat', 'thk', 'size'], sort=False).sheets.sum().reset_index()
ISS['n'] = ISS.sheets.apply(lambda x: math.ceil(round(x, 2) - 1e-9) if x > 0 else 0)
ISS['o'] = ISS.mat.map(ORDER_M)
UNITS = pd.DataFrame([dict(day=d, **u) for d, v in S.items() for u in v])
_SP = pd.read_csv('sets_plan.csv')      # complete sets per model + day from the demand file (make_demand.py; blank = finished)
SETS = _SP[_SP.day.isin(DAYS)][['model', 'day', 'sets']].reset_index(drop=True)

models = list(UNITS.groupby('model').units.sum().sort_values(ascending=False).index)
models += sorted(set(L.model) - set(models))      # D184: a model whose only pieces here are pulled from a later day that is not made (0 sets)
def status_text(st, n):
    """BOM status column of the Summary (release item 7). D073: the count is the model's rows in tx_gaps.csv (the number item 7
    checks), also for 'part list missing' / 'part list from geometry' / missing BOM, which before showed no count."""
    if st == 'COMPLETE': return 'Complete'
    if re.match(r'^PARTIAL - \d+ item\(s\) estimated/to confirm$', st): return f'Partial - {n} parts estimated'
    if st.startswith('PARTIAL - '): return f'Partial - {st[10:]} - {n} gaps'
    return f'{st} - {n} gaps' if st else st


STAT = dict(zip(M.model_id, M.status))
_CPL = pd.read_csv(parts_source.path()); HASPART = parts_source.listed(_CPL)
NOTPLANNED = UNITS[[(m_, a_) not in HASPART for m_, a_ in zip(UNITS.model, UNITS.assy)]]   # D073: no part list -> flagged, not planned
_GP = pd.read_csv(_CLR.CL + '/10_TX_Library/tx_gaps.csv'); NGAP = _GP.groupby(_GP.columns[0]).size().to_dict()   # D073: gap count per model

wb = Workbook()
ws = wb.active; ws.title = 'Summary'
dsheets = {d: wb.create_sheet(d) for d in DAYS}
wu = wb.create_sheet('Units Summary')
# hidden data sheets
def datasheet(name, cols, rows, keycols, showcol_model):
    """Hidden data sheet + Show (BOM filter) + Key = key columns & running number of shown rows (views look rows up by key)."""
    w = wb.create_sheet(name); w.append(cols + ['Show', 'Key'])
    nc = len(cols); sc = CL(nc + 1); kc = CL(nc + 2); mc = CL(cols.index(showcol_model) + 1)
    kl = [CL(cols.index(k) + 1) for k in (keycols or [cols[0]])]
    for i, r in enumerate(rows, start=2):
        kx = '&"|"&'.join(f'{c}{i}' for c in kl); cnt = ','.join(f'{c}$2:{c}{i},{c}{i}' for c in kl)
        w.append(r + [f'=IF(OR({SEL}="All",{mc}{i}={SEL}),1,0)', f'=IF({sc}{i}=1,{kx}&"|"&COUNTIFS({cnt},{sc}$2:{sc}{i},1),"")'])
    w.sheet_state = 'hidden'
    return w, len(rows) + 1, sc, kc
BCOLS = ['Block', 'Day', 'Machine', 'Material', 'Thk (mm)', 'Sheet size', 'Model (BOM)', 'SO', 'MO', 'Assy', 'Part', 'Units', 'Qty (pcs)', 'Sheets', 'Note', 'Part size (mm)']
def psize(x):
    try:
        a, b = float(x.L), float(x.W)
        return '-' if not (a > 0 and b > 0) else f'{tf(round(max(a, b), 1))} x {tf(round(min(a, b), 1))}'
    except Exception: return '-'
BLK = lambda x: f"{x.day}|{x.machine}|{x.mat}|{tf(x.thk)}|{x['size']}"
brows = [[BLK(x), x.day, x.machine, x.mat, tf(x.thk), sz(x['size']), x.model, x.so, x.mo, x.assy, x.part, int(x.units), int(x.qty), round(float(x.sheets), 2), (x.note if 'note' in x and isinstance(x.note, str) else ''), psize(x)] for _, x in L.iterrows()]
DB, nB, sB, kB = datasheet('Data_Bodor', BCOLS, brows, ['Block'], 'Model (BOM)')
PCOLS = ['Day', 'Machine', 'Model (BOM)', 'SO', 'MO', 'Assy', 'Part', 'Size', 'Units', 'Qty (pcs)', 'Note']
prows = [[x.day, x.machine, x.model, x.so, x.mo, x.assy, x.part, x.size2, int(x.units), int(x.qty), (x.note if isinstance(x.get('note'), str) else '')] for _, x in PR.iterrows()]
DP, nP, sP, kP = datasheet('Data_Profiles', PCOLS, prows, ['Day', 'Machine'], 'Model (BOM)')
FCOLS = ['Day', 'Machine', 'Model (BOM)', 'SO', 'MO', 'Assy', 'Part', 'Size', 'Units', 'Panels']
frows = [[x.day, 'Fin machine', x.model, x.so, x.mo, x.assy, x.part, x['size'], int(x.units), int(x.qty)] for _, x in FN.iterrows()]
DF, nF, sF, kF = datasheet('Data_Fins', FCOLS, frows, ['Day'], 'Model (BOM)')
DU, nU, sU, _ = datasheet('Data_Units', ['Day', 'Model (BOM)', 'SO', 'MO', 'Assy', 'Units'], [[x.day, x.model, x.so, x.mo, x.assy, int(x.units)] for _, x in UNITS.iterrows()], ['Day'], 'Model (BOM)')
DS, nS, sS, _ = datasheet('Data_Sets', ['Day', 'Model (BOM)', 'Sets'], [[x.day, x.model, x.sets] for _, x in SETS.iterrows()], ['Day'], 'Model (BOM)')
DPL = wb.create_sheet('Data_Pull'); DPL.append(['To day', 'From day', 'Machine', 'Material', 'Thk (mm)', 'Sheet size', 'Model (BOM)', 'SO', 'MO', 'Assy', 'Part', 'Pieces', 'Sheets', 'Priority'])
for x in (PULLS.itertuples() if len(PULLS) else []):
    DPL.append([x.to_day, x.from_day, x.machine, x.material, tf(x.thk_mm), sz(x.sheet), x.model, x.so, x.mo, x.assy, x.part, int(x.pieces), float(x.sheets), x.priority])
DPL.sheet_state = 'hidden'
# Calc: one row per (day, machine, material, thk, size) block - net sheets of the selected BOM and sheets to issue (ceil)
CA = wb.create_sheet('Calc'); CA.append(['Day', 'Machine', 'Material', 'Thk (mm)', 'Sheet size', 'Sheets (selected BOM)', 'Sheets (all BOMs)', 'Sheets to issue (all BOMs)'])
ISS = ISS.sort_values(['day', 'machine', 'o', 'thk', 'size'], key=lambda c: c.map({d: i for i, d in enumerate(DAYS)}) if c.name == 'day' else c).reset_index(drop=True)
crow = {}
for i, x in ISS.iterrows():
    r = i + 2; crow[(x.day, x.machine, x.mat, x.thk, x['size'])] = r
    CA.append([x.day, x.machine, x.mat, tf(x.thk), sz(x['size']),
               f'=SUMIFS(Data_Bodor!$N$2:$N${nB},Data_Bodor!$B$2:$B${nB},A{r},Data_Bodor!$C$2:$C${nB},B{r},Data_Bodor!$D$2:$D${nB},C{r},Data_Bodor!$E$2:$E${nB},D{r},Data_Bodor!$F$2:$F${nB},E{r},Data_Bodor!${sB}$2:${sB}${nB},1)',
               f'=SUMIFS(Data_Bodor!$N$2:$N${nB},Data_Bodor!$B$2:$B${nB},A{r},Data_Bodor!$C$2:$C${nB},B{r},Data_Bodor!$D$2:$D${nB},C{r},Data_Bodor!$E$2:$E${nB},D{r},Data_Bodor!$F$2:$F${nB},E{r})',
               f'=IF(G{r}>0.0001,CEILING(ROUND(G{r},2)-0.000001,1),0)'])
nC = len(ISS) + 1; CA.sheet_state = 'hidden'
LI = wb.create_sheet('Lists'); LI.append(['All'])
for m in sorted(models): LI.append([m])
LI.sheet_state = 'hidden'
wb.defined_names[SEL] = DefinedName(SEL, attr_text="Summary!$C$5")

# ---------------- Summary ----------------
head(ws, DAYTXT, filt=False)
ws['A5'] = 'Select BOM  ▼'; ws['A5'].font = Font(name=F, bold=True, size=12)
ws['C5'] = 'All'; ws['C5'].font = Font(name=F, bold=True, size=12); ws['C5'].fill = SELF; ws['C5'].border = BOX; ws['C5'].alignment = CEN
ws.merge_cells('A5:B5')
dv = DataValidation(type='list', formula1=f'=Lists!$A$1:$A${len(models) + 1}', allow_blank=False, showDropDown=False, showErrorMessage=True, showInputMessage=True)
dv.error = 'Choose a BOM from the list'; dv.errorTitle = 'BOM filter'; dv.prompt = 'Choose All or one BOM - every sheet follows'; dv.promptTitle = 'BOM filter'
ws.add_data_validation(dv); dv.add('C5')
r = 7; ws.cell(r, 1, 'Complete sets by model').font = B; r += 1
hdr(ws, r, ['Model (BOM)', 'Assemblies'] + [DL[d] for d in DAYS] + ['Total', 'BOM status']); r += 1
r0 = r
for m in models:
    asy = ' + '.join(a for a in ASSY_ORDER if a in set(UNITS[UNITS.model == m].assy))
    st = str(STAT.get(m, ''))
    stx = status_text(st, NGAP.get(m, 0))
    vals = [m, asy] + [f'=IF(OR({SEL}="All",{SEL}=$A{r}),SUMIFS(Data_Sets!$C$2:$C${nS},Data_Sets!$A$2:$A${nS},"{d}",Data_Sets!$B$2:$B${nS},$A{r}),0)' for d in DAYS] + [f'=SUM(C{r}:{CL(2 + len(DAYS))}{r})', stx]
    put(ws, r, vals, fmt=[None, None] + [NUM0] * (len(DAYS) + 1) + [None]); r += 1
put(ws, r, ['Total complete sets', ''] + [f'=SUM({CL(3 + k)}{r0}:{CL(3 + k)}{r - 1})' for k in range(len(DAYS) + 1)] + [''], font=B, fill=TOT, fmt=[None, None] + [NUM0] * (len(DAYS) + 1) + [None])
# grey-out rows of other BOMs
ws.conditional_formatting.add(f'A{r0}:{CL(4 + len(DAYS))}{r - 1}', FormulaRule(formula=[f'AND({SEL}<>"All",$A{r0}<>{SEL})'], font=Font(color='BFBFBF')))
r += 2; ws.cell(r, 1, 'Sheets (Bodor) by material, thickness and sheet size   -   All = sheets to issue; one BOM = its net sheets').font = B; r += 1
hdr(ws, r, ['Material', 'Thickness (mm)', 'Sheet size (mm)'] + [DL[d] for d in DAYS] + ['Total']); r += 1
combos = ISS.drop_duplicates(['mat', 'thk', 'size']).sort_values(['o', 'thk', 'size'])
r0 = r
for _, x in combos.iterrows():
    vals = [x.mat, tf(x.thk), sz(x['size'])] + [f'=IF({SEL}="All",SUMIFS(Calc!$H$2:$H${nC},Calc!$A$2:$A${nC},"{d}",Calc!$C$2:$C${nC},$A{r},Calc!$D$2:$D${nC},$B{r},Calc!$E$2:$E${nC},$C{r}),ROUND(SUMIFS(Calc!$F$2:$F${nC},Calc!$A$2:$A${nC},"{d}",Calc!$C$2:$C${nC},$A{r},Calc!$D$2:$D${nC},$B{r},Calc!$E$2:$E${nC},$C{r}),2))' for d in DAYS] + [f'=ROUND(SUM(D{r}:{CL(3 + len(DAYS))}{r}),2)']
    put(ws, r, vals, fmt=[None, None, None] + [GEN] * (len(DAYS) + 1)); r += 1
put(ws, r, ['Total sheets', '', ''] + [f'=ROUND(SUM({CL(4 + k)}{r0}:{CL(4 + k)}{r - 1}),2)' for k in range(len(DAYS) + 1)], font=B, fill=TOT, fmt=[None] * 3 + [GEN] * (len(DAYS) + 1)); r += 2
ws.cell(r, 1, 'Machine summary').font = B; r += 1
hdr(ws, r, ['Machine', 'Unit'] + [DL[d] for d in DAYS] + ['Total']); r += 1
for mch, unit in [('Bodor 1', 'sheets'), ('Bodor 2', 'sheets'), ('Hegstar', 'pcs'), ('Saw', 'pcs'), ('Fin machine', 'panels')]:
    if mch.startswith('Bodor'):
        f = lambda d: f'=IF({SEL}="All",SUMIFS(Calc!$H$2:$H${nC},Calc!$A$2:$A${nC},"{d}",Calc!$B$2:$B${nC},"{mch}"),ROUND(SUMIFS(Calc!$F$2:$F${nC},Calc!$A$2:$A${nC},"{d}",Calc!$B$2:$B${nC},"{mch}"),2))'
    elif mch == 'Fin machine':
        f = lambda d: f'=SUMIFS(Data_Fins!$J$2:$J${nF},Data_Fins!$A$2:$A${nF},"{d}",Data_Fins!${sF}$2:${sF}${nF},1)'
    else:
        f = lambda d: f'=SUMIFS(Data_Profiles!$J$2:$J${nP},Data_Profiles!$A$2:$A${nP},"{d}",Data_Profiles!$B$2:$B${nP},"{mch}",Data_Profiles!${sP}$2:${sP}${nP},1)'
    put(ws, r, [mch, unit] + [f(d) for d in DAYS] + [f'=ROUND(SUM(C{r}:{CL(2 + len(DAYS))}{r}),2)'], fmt=[None, None] + [GEN] * (len(DAYS) + 1)); r += 1
put(ws, r, ['Punch 1-4', 'pcs'] + [0] * len(DAYS) + [0], fmt=[None, None] + [NUM0] * (len(DAYS) + 1)); r += 1
widths(ws, [16, 18, 18, 18, 18, 12, 28])
ws.freeze_panes = 'A6'

# ---------------- Units Summary ----------------
head(wu, f'Units to cut - {DAYTXT}')
r = 6; hdr(wu, r, ['Assy', 'Assembly'] + [DL[d] for d in DAYS] + ['Total']); r += 1
NAMES = {'TN': 'Tank', 'CB': 'Cable Box', 'TC': 'Top Cover', 'CF': 'Core Frame'}
for a in ['TN', 'CB', 'TC', 'CF']:
    put(wu, r, [a, NAMES[a]] + [f'=SUMIFS(Data_Units!$F$2:$F${nU},Data_Units!$A$2:$A${nU},"{d}",Data_Units!$E$2:$E${nU},"{a}",Data_Units!${sU}$2:${sU}${nU},1)' for d in DAYS] + [f'=SUM(C{r}:{CL(2 + len(DAYS))}{r})'], fmt=[None, None] + [NUM0] * (len(DAYS) + 1)); r += 1
put(wu, r, ['SET', 'Complete sets'] + [f'=SUMIFS(Data_Sets!$C$2:$C${nS},Data_Sets!$A$2:$A${nS},"{d}",Data_Sets!${sS}$2:${sS}${nS},1)' for d in DAYS] + [f'=SUM(C{r}:{CL(2 + len(DAYS))}{r})'], font=B, fill=TOT, fmt=[None, None] + [NUM0] * (len(DAYS) + 1)); r += 1
put(wu, r, ['FF', 'Fin panels'] + [f'=SUMIFS(Data_Fins!$J$2:$J${nF},Data_Fins!$A$2:$A${nF},"{d}",Data_Fins!${sF}$2:${sF}${nF},1)' for d in DAYS] + [f'=SUM(C{r}:{CL(2 + len(DAYS))}{r})'], fmt=[None, None] + [NUM0] * (len(DAYS) + 1)); r += 1
widths(wu, [8, 18, 18, 18, 18, 10])

# ---------------- Day sheets (D050: print-ready layout, one set of 11 columns for every section) ----------------
# A #  | B Model (BOM) | C MO | D Assy | E Part | F Size (mm) | G Units | H Qty (pcs) | I Sheets | J Done | K Note
# SO, block key, material / thk / sheet size per row stay in the hidden data sheets; material + thk + sheet size are on the block band.
from openpyxl.worksheet.pagebreak import Break
RED = Font(name=F, bold=True, color='C00000'); LINKF = Font(name=F, color='0563C1', underline='single'); WARN = PatternFill('solid', fgColor='FCE4D6')
F10 = Font(name=F, size=10); F10B = Font(name=F, size=10, bold=True); NOTEF = Font(name=F, size=9, bold=True, color='C00000')
MCH_FILL = {'Bodor 1': 'DDEBF7', 'Bodor 2': 'E2EFDA', 'Hegstar': 'FCE4D6', 'Saw': 'EDEDED', 'Fin machine': 'E4DFEC'}
MCH_BAR = {'Bodor 1': '2F5597', 'Bodor 2': '548235', 'Hegstar': 'C55A11', 'Saw': '595959', 'Fin machine': '7030A0'}
DCOLS = ['#', 'Model (BOM)', 'MO (PF01/MO/...)', 'Assy', 'Part', 'Size (mm)', 'Units', 'Qty (pcs)', 'Sheets', 'Done ✓', 'Note']
DW = [5, 13, 21, 6, 36, 22, 7, 9, 8, 8, 34]
NC = len(DCOLS)
ZEBRA = PatternFill('solid', fgColor='F7F9FC')
def put2(ws_, r_, vals, c0=1, font=N, fill=None, left=()):
    for i_, v_ in enumerate(vals):
        c_ = ws_.cell(r_, c0 + i_, v_); c_.font = font; c_.border = BOX; c_.alignment = LEFT if i_ in left else CEN
        if fill: c_.fill = fill
        if isinstance(v_, (int, float)) and not isinstance(v_, bool): c_.number_format = 'General'
def bar(w, r, text, color, size=12):
    """Section title bar across the 11 columns (machine / section)."""
    for j in range(1, NC + 1): w.cell(r, j).fill = PatternFill('solid', fgColor=color)
    c = w.cell(r, 1, text); c.font = Font(name=F, bold=True, size=size, color='FFFFFF'); c.alignment = Alignment(vertical='center')
    w.row_dimensions[r].height = 20
def colhead(w, r, labels=DCOLS):
    hdr(w, r, labels)
    for j in range(1, NC + 1): w.cell(r, j).font = Font(name=F, bold=True, size=10, color='FFFFFF')
    w.row_dimensions[r].height = 28
def band(w, r, text, color, issue_ref=None, link=None):
    """Block band: machine - material thk - sheet size (text kept exactly for the release check parser)."""
    f_ = PatternFill('solid', fgColor=color)
    for j in range(1, NC + 1):
        c = w.cell(r, j); c.fill = f_; c.border = BOX
    c = w.cell(r, 1, text); c.font = Font(name=F, bold=True, size=11); c.alignment = Alignment(vertical='center')
    if issue_ref:
        c = w.cell(r, 8, 'Issue'); c.font = F10B; c.alignment = CEN
        c = w.cell(r, 9, issue_ref); c.font = Font(name=F, bold=True, size=11); c.alignment = CEN; c.number_format = NUM0
    if link:
        c = w.cell(r, 11, 'Expected nesting >>'); c.hyperlink = link; c.font = Font(name=F, size=10, color='0563C1', underline='single'); c.alignment = Alignment(horizontal='right', vertical='center')
    w.row_dimensions[r].height = 18
def rowfmt(w, r, numcols=(), notecol=11):
    for j in range(1, NC + 1):
        c = w.cell(r, j); c.font = F10; c.border = BOX
        c.alignment = Alignment(horizontal='left', vertical='center', wrap_text=True) if j in (2, 3, 5, 6, 11) else CEN
    for j, fmt_ in numcols: w.cell(r, j).number_format = fmt_
    w.cell(r, notecol).font = NOTEF
def totrow(w, r, label, col, formula, fmt_):
    for j in range(1, NC + 1):
        c = w.cell(r, j); c.fill = TOT; c.border = BOX; c.font = F10B
    w.cell(r, 1, label).alignment = Alignment(horizontal='left', vertical='center')
    c = w.cell(r, col, formula); c.number_format = fmt_; c.alignment = CEN
def pbreak(w, r):
    w.row_breaks.append(Break(id=r - 1))          # page starts at row r
def view(w, r, dsheet, n_rows, key0, cols, fmts, nkey, txtcols=('K',), mocol='E'):
    """n_rows formula rows listing the rows of key0 ("day|machine" or "day") that pass the BOM filter, in plan order.
    cols = data-sheet column letters for B..K (None = empty cell)."""
    r0 = r
    for i in range(1, n_rows + 1):
        m_ = f'MATCH("{key0}|{i}",{dsheet}!${nkey}$2:${nkey}$1000,0)'
        vals = [f'=IF(ISNA({m_}),"",{i})']
        for c in cols:
            if c is None: vals.append('')
            elif c == mocol: vals.append(f'=IFERROR(SUBSTITUTE(SUBSTITUTE(INDEX({dsheet}!${c}$2:${c}$1000,{m_}),"PF01/MO/",""),CHAR(10),", "),"")')
            elif c in txtcols: vals.append(f'=IFERROR(INDEX({dsheet}!${c}$2:${c}$1000,{m_})&"","")')
            else: vals.append(f'=IFERROR(INDEX({dsheet}!${c}$2:${c}$1000,{m_}),"")')
        for j, v in enumerate(vals, 1): w.cell(r, j, v)
        rowfmt(w, r, fmts); r += 1
    if r > r0: w.conditional_formatting.add(f'A{r0}:{CL(NC)}{r - 1}', FormulaRule(formula=[f'AND($A{r0}<>"",MOD($A{r0},2)=0)'], fill=ZEBRA))
    return r0, r
_CK.lap('data sheets')
TABS = {} if not NEST else nesting.add_to_workbook(wb, BL, os.path.join(OUTDIR, 'nest_img'), DL, dict(B=B, N=N, RED=RED, LINK=LINKF, TOT=TOT, WARN=WARN, hdr=hdr, put=put2, widths=widths), CUTS, RM, EARLY)
if NEST: _CK.lap('drawings')
_dd = os.path.join(OUTDIR, 'nest_dxf')
try:        # Beda 08-12: one cut-ready DXF per layout beside the drawings (nest_dxf.py); a failure here never stops the plan
    nest_dxf.write_all(BL, _dd, nesting.outlines(), DL)
except Exception as _e:
    import traceback; traceback.print_exc()
    nest_dxf.write_error(_dd, nest_dxf.failed(_e))
if NEST: _CK.lap('DXF files')
for d in DAYS:
    w = dsheets[d]; head(w, f'{DL[d]}')
    w['A2'].font = Font(name=F, bold=True, size=13, color='1F3864')
    r = 6; w.cell(r, 1, 'Sheets to issue (Bodor)  -  issue from the All view').font = Font(name=F, bold=True, size=12); r += 1
    hdr(w, r, ['Machine', 'Material', 'Thk', 'Sheet size (mm)', 'Sheets to issue', 'Net (sel. BOM)'], c0=2); w.row_dimensions[r].height = 42; r += 1
    I = ISS[ISS.day == d]; r0 = r
    for _, x in I.iterrows():
        cr = crow[(x.day, x.machine, x.mat, x.thk, x['size'])]
        put(w, r, [x.machine, x.mat, tf(x.thk), sz(x['size']), f'=Calc!H{cr}', f'=Calc!F{cr}'], c0=2, fmt=[None, None, None, None, NUM0, NUM2])
        w.cell(r, 2).fill = PatternFill('solid', fgColor=MCH_FILL.get(x.machine, 'FFFFFF')); r += 1
    put(w, r, ['Total', '', '', ''] + ([f'=SUM(F{r0}:F{r - 1})', f'=SUM(G{r0}:G{r - 1})'] if r > r0 else [0, 0]), c0=2,
        font=B, fill=TOT, fmt=[None] * 4 + [NUM0, NUM2]); r += 2      # a day with no sheets: 0, not a SUM over its own row
    # ---- Bodor: one page block per machine, a band per material + thk + sheet size
    w.cell(r, 1, 'Bodor parts').font = Font(name=F, bold=True, size=12); r += 1
    first = r; subs = []; cur = None
    Ld = L[L.day == d]
    for (mch, o_, mt, t, sz_), blk in Ld.groupby(['machine', 'o', 'mat', 'thk', 'size'], sort=True):
        if mch != cur:
            if cur is not None: pbreak(w, r)
            bar(w, r, f'{mch.upper()}  -  laser cutting  -  {DL[d]}', MCH_BAR.get(mch, '1F3864')); r += 1
            colhead(w, r); r += 1; cur = mch
        bid = f"{d}|{mch}|{mt}|{tf(t)}|{sz_}"
        tb = TABS.get((d, mch, mt, float(t), sz_)); cr = crow[(d, mch, mt, t, sz_)]
        band(w, r, f'{mch}  -  {mt}  {tf(t)} mm  -  {sz(sz_)}', MCH_FILL.get(mch, 'D9E1F2'), f'=Calc!H{cr}', f"#'{tb}'!A1" if tb else None); r += 1; b0 = r
        for i_ in range(1, len(blk) + 1):
            key = f'"{bid}|{i_}"'; m_ = f'MATCH({key},Data_Bodor!${kB}$2:${kB}${nB},0)'
            g = lambda col, txt=False: f'=IFERROR(INDEX(Data_Bodor!${col}$2:${col}${nB},{m_})' + ('&""' if txt else '') + ',"")'
            mo_ = f'=IFERROR(SUBSTITUTE(SUBSTITUTE(INDEX(Data_Bodor!$I$2:$I${nB},{m_}),"PF01/MO/",""),CHAR(10),", "),"")'
            vals = [f'=IF(B{r}="","",MAX(A${first}:A{r - 1})+1)', g('G'), mo_, g('J'), g('K'), g('P'), g('L'), g('M'), g('N'), '', g('O', True)]
            for j, v in enumerate(vals, 1): w.cell(r, j, v)
            rowfmt(w, r, [(7, '0'), (8, '0'), (9, '0.00')]); r += 1
        totrow(w, r, 'Subtotal sheets', 9, f'=ROUND(SUM(I{b0}:I{r - 1}),2)', NUM2); subs.append(r); r += 1
    if r > first:                                 # a day with no Bodor parts (e.g. a manual plan's empty day) has no rows
        w.conditional_formatting.add(f'A{first}:{CL(NC)}{r - 1}', FormulaRule(formula=[f'AND(ISNUMBER($A{first}),MOD($A{first},2)=0)'], fill=ZEBRA))
    totrow(w, r, 'Total sheets (net)', 9, '=ROUND(' + '+'.join(f'I{x}' for x in subs) + ',2)' if subs else 0, NUM2); r += 2
    # ---- Hegstar / Saw: own page, a band + header per machine
    pbreak(w, r)
    w.cell(r, 1, 'Hegstar / Saw (profiles, flat bar, rod)').font = Font(name=F, bold=True, size=12); r += 1
    for mch in ['Hegstar', 'Saw']:
        npf = int(((PR.day == d) & (PR.machine == mch)).sum())
        bar(w, r, f'{mch.upper()}  -  {"profiles (angle, channel)" if mch == "Hegstar" else "rod, pipe, flat bar"}  -  {DL[d]}', MCH_BAR[mch]); r += 1
        colhead(w, r, DCOLS[:8] + ['', 'Done ✓', 'Note']); r += 1
        a_, r = view(w, r, 'Data_Profiles', npf, f'{d}|{mch}', ['C', 'E', 'F', 'G', 'H', 'I', 'J', None, None, 'K'], [(7, '0'), (8, '0')], kP)
        totrow(w, r, f'Total {mch} (pcs)', 8, f'=SUM(H{a_}:H{r - 1})' if r > a_ else 0, NUM0); r += 2
    # ---- Fins
    nf = int((FN.day == d).sum())
    w.cell(r, 1, 'Fin machine (corrugated fins)').font = Font(name=F, bold=True, size=12); r += 1
    bar(w, r, f'FIN MACHINE  -  corrugated fin panels  -  {DL[d]}', MCH_BAR['Fin machine']); r += 1
    colhead(w, r, DCOLS[:7] + ['Panels', '', 'Done ✓', '']); r += 1
    a_, r = view(w, r, 'Data_Fins', nf, d, ['C', 'E', 'F', 'G', 'H', 'I', 'J', None, None, None], [(7, '0'), (8, '0')], kF, txtcols=())
    totrow(w, r, 'Total fin panels', 8, f'=SUM(H{a_}:H{r - 1})' if r > a_ else 0, NUM0); r += 1
    # ---- D073: scheduled units without a part list in the library (flagged, not planned); col A text = not a plan row
    NP_ = NOTPLANNED[NOTPLANNED.day == d]
    if len(NP_):
        r += 1; w.cell(r, 1, 'Units without a part list in the library (not planned)').font = Font(name=F, bold=True, size=12); r += 1
        bar(w, r, f'NOT PLANNED  -  part list missing  -  {DL[d]}', 'C00000'); r += 1
        colhead(w, r, ['', 'Model (BOM)', 'MO (PF01/MO/...)', 'Assy', 'Status', '', 'Units', '', '', '', 'Note']); r += 1
        for x in NP_.sort_values(['model', 'mo', 'assy']).itertuples():
            show = f'OR({SEL}="All",{SEL}="{x.model}")'
            vals = ['-', f'=IF({show},"{x.model}","")', f'=IF({show},"{str(x.mo).replace("PF01/MO/", "")}","")', f'=IF({show},"{x.assy}","")',
                    f'=IF({show},"part list missing - not planned","")', '', f'=IF({show},{int(x.units)},"")', '', '', '',
                    f'=IF({show},"{NGAP.get(x.model, 0)} gaps in the library (BOM status on Summary)","")']
            for j, v in enumerate(vals, 1): w.cell(r, j, v)
            rowfmt(w, r, [(7, '0')]); w.cell(r, 5).font = NOTEF; r += 1
    widths(w, DW)
    w.freeze_panes = 'A5'
    w.print_title_rows = '1:2'
    w.print_area = f'A1:{CL(NC)}{r}'
# visible order: Summary, Units Summary, days, then hidden data
wb.move_sheet('Units Summary', offset=-(len(DAYS)))
# Build info: same inputs -> same plan (D035). Input file hashes + plan / nesting fingerprints.
def _shv():
    try:
        import shapely; return shapely.__version__
    except Exception: return 'not installed'
BI = wb.create_sheet('Build info')
BI['A1'] = 'BUILD INFO  -  plans are code: the same inputs always give the same plan (D035)'; BI['A1'].font = Font(name=F, bold=True, size=13)
hdr(BI, 3, ['Item', 'Value'])
INPUTS = [parts_source.path(), _CLR.CL + '/10_TX_Library/geometry/tx_part_size_decisions.csv', parts_source.file('geometry/tx_geometry.json'), parts_source.file('geometry/tx_part_geometry_index.csv'), _CLR.CL + '/10_TX_Library/nesting/tx_nest_rules.csv', nesting.NM.settings_file(),
          parts_source.file('tx_models.csv'), _CLR.CL + '/10_TX_Library/tx_gaps.csv',
          _CLR.CL + '/10_TX_Library/nesting/tx_part_outlines.json', _CLR.CL + '/10_TX_Library/nesting/tx_nest_util.csv',
          _CLR.CL + '/10_TX_Library/nesting/tx_part_nest_shape.csv', _CLR.CL + '/10_TX_Library/nesting/tx_group_area_factor.csv',
          nesting.NP.PATH,                                       # D164 operator pattern library
          _CLR.INPUTS + '/uploads/ebf36c8a-a860-4372-aac5-4808d0c02912', 'sched.json', 'sched_week.json', 'L_base.pkl', os.environ.get('HAND_NESTS') or '-']          # D255 the nests a hand changed
rr = 4
for k_, v_ in [('Plan version', VER)] + ([('Days made, of the plan of (D184)', f"{', '.join(DAYS)}  of  {', '.join(WEEK_DAYS)}")] if WEEK_DAYS != DAYS else []) + [('Pull-ahead (D036)', 'on' if PULL else 'off'), ('Plan fingerprint (all Bodor rows)', FP_PLAN), ('Nesting fingerprint (all placements)', FP_NEST), ('Nesting engine (NR15, D060)', (nesting.ENGINE + (' (hybrid true shapes vs rectangles per block, fewer sheets wins)' if nesting.ENGINE == 'hybrid' else '')) if NEST else 'off (Beda 02-12: no nesting in this plan)'),
              ('shapely version', _shv()),
              ('Hybrid: Nestbolt version / seconds / seed (NR25 / NR22 / NR24)', (f"{nesting._NBV} / {nesting._NSCFG.seconds:g} / {nesting._NSCFG.seed}" if NEST and nesting.ENGINE == 'hybrid' else '-')),
              ('True-shape blocks drawn / total', f"{sum(1 for b_ in BL if b_['bins'] and b_['bins'][0].placed and getattr(b_['bins'][0].placed[0], 'geom', None) is not None)} / {len(BL)}" if NEST else 'off (Beda 02-12: no nesting in this plan)'),
              ('Nest settings (D072): ' + ' / '.join(nesting.NM.KEYS), ' / '.join(nesting.NSET[k_] for k_ in nesting.NM.KEYS)),
              ('Nest settings source', '; '.join(f"{k_}: {nesting.NSET_SRC[k_]}" for k_ in nesting.NM.KEYS)),
              ('Laid another way than the hybrid (blocks, R12)', f"{sum(1 for b_ in BL if (b_.get('nest_choice') or {}).get('layout', 'hybrid') != 'hybrid')} / {len(BL)}")] + \
              [(f'Input: {os.path.basename(p_)}', nesting.file_hash(p_)) for p_ in INPUTS if os.path.exists(p_)]:
    put(BI, rr, [k_, v_]); rr += 1
# D074 / D075 / D076: the day limits, week and carry-over this plan was made with (capacity.json + open-demand ledgers)
if os.path.exists('capacity.json'):
    _cap = json.load(open('capacity.json', encoding='utf-8'))
    _ca = json.load(open('cut_ahead_applied.json', encoding='utf-8')) if os.path.exists('cut_ahead_applied.json') else []
    for k_, v_ in [('Day limit (D074): units per assembly per day', json.dumps(_cap.get('per_day_units'))),
                   ('Capacity overrides per date (D074; 0 = holiday)', json.dumps(_cap.get('capacity_overrides') or []) or '-'),
                   ('Sheets per day limit / Bodor hours limit (D074)', (f"{_cap['sheets_per_day_limit']} sheets a day (plan method Fit the nesting, ADR 0067)" if _cap.get('sheets_per_day_limit') else 'none') + ' / none (information only)'),
                   *([('Units over the day limit on purpose (ADR 0067)', json.dumps(_cap.get('units_over_limit') or {}))] if _cap.get('sheets_per_day_limit') else []),
                   *([('Orders first in this plan (ADR 0069)', '; '.join(_cap['plan_picks']['orders_first']) or 'none'),
                      ('Oven days typed for this plan (ADR 0069)', '; '.join(_cap['plan_picks']['oven_days']) or 'none'),
                      ('Picked lines with nothing to cut in this plan (ADR 0069)', '; '.join(_cap['plan_picks']['left_out']) or 'none')] if _cap.get('plan_picks') else []),
                   ('TN + TC of one unit on the same day (D074)', 'yes' if _cap.get('tn_tc_same_day') else 'no'),
                   ('Order (D075): backlog_first / week_first; CB on its own days', f"{_cap.get('week_priority') or 'backlog_first'}; CB own days {'yes' if _cap.get('cb_own_days', True) else 'no'}"),
                   ('Week end / capacity per assembly (D075)', f"{_cap.get('week_end') or '-'} / {json.dumps(_cap.get('week_capacity'))}"),
                   ('Overflow units past the week end (D075)', json.dumps(_cap.get('overflow_units') or {})),
                   ('Pieces cut ahead in an older plan, taken off (D076)', sum(int(x['pieces']) for x in _ca)),
                   ('Scheduler inputs fingerprint (D074, D035)', _cap.get('inputs_fingerprint') or '-')]:
        put(BI, rr, [k_, v_]); rr += 1
widths(BI, [44, 40])
json.dump(dict(plan=FP_PLAN, nest=FP_NEST, pull=PULL), open('fingerprint.json', 'w', newline='\n'))
order_ = ['Summary', 'Units Summary'] + DAYS + (['Nesting', 'Remnants'] if NEST else []) + [b_['tab'] for b_ in BL] + ['Build info']
wb._sheets = [wb[n_] for n_ in order_] + [x for x in wb._sheets if x.title not in order_]
# D050 print setup: A4, fit to page width, page numbers; day sheets landscape with the title rows on every page
from openpyxl.worksheet.page import PageMargins
def printset(ws_, landscape=True, title_rows=None):
    ws_.page_setup.paperSize = 9; ws_.page_setup.orientation = 'landscape' if landscape else 'portrait'
    ws_.page_setup.fitToWidth = 1; ws_.page_setup.fitToHeight = 0; ws_.sheet_properties.pageSetUpPr.fitToPage = True
    ws_.page_margins = PageMargins(left=0.35, right=0.35, top=0.45, bottom=0.55, header=0.2, footer=0.25)
    ws_.oddFooter.center.text = '&A  -  page &P of &N'; ws_.oddFooter.center.size = 8
    ws_.print_options.horizontalCentered = True
    if title_rows: ws_.print_title_rows = title_rows
for ws_ in wb.worksheets:
    if ws_.title in ('Summary', 'Units Summary', 'Build info'): printset(ws_, landscape=False, title_rows='1:3')
    elif ws_.title in DAYS: printset(ws_, title_rows='1:2')
    elif ws_.sheet_state == 'visible': printset(ws_, title_rows=None)
BI.sheet_state = 'hidden'     # D050: technical sheet, not printed
day_summary.add(wb, S)      # 'Finished today' beside each day's sheets to issue
_r = BI.max_row + 1; BI.cell(_r, 1, 'Mode'); BI.cell(_r, 2, 'quantities only (no Bodor hours limit, no balance); ' + ('nesting = library engine (NR15 hybrid, D060), pull-ahead on' if NEST else 'no nesting') + '; sets from the demand file')
wb.calculation.fullCalcOnLoad = True
out = os.path.join(os.getcwd(), 'raw_plan.xlsx')
wb.save(out); print('saved', out, 'rows', len(L), len(PR), len(FN))
L.to_pickle('L_sorted.pkl'); PULLS.to_pickle('PULLS.pkl'); ISS.to_pickle('ISS.pkl'); SETS.to_pickle('SETS.pkl'); UNITS.to_pickle('UNITS.pkl')
# D076 carry-over (app contract 03-12): this plan's pieces pulled ahead -> <plan folder>/pulled_ahead.csv, recorded by the
# app after RELEASE OK (open_demand_pieces). One row per model + SO + MO + assembly + part: part_id = the plan's part label,
# qty_cut_ahead = pieces cut on an earlier day than their units, qty_needed = pieces of that part the plan needs for that line
# (all days), cut_day = the cut date (schedule_report.json): one row per cut day (#429: a nesting of an accepted plan made day
# by day is recorded per day, runner.link_nests) and day the pieces belong to (from_day, ADR 0072: a re-plan of the plan
# takes off the pieces a kept day cuts for a day it plans again). Always written (header only when nothing was pulled).
_PAC = ['model', 'so', 'mo', 'assy', 'part_id', 'qty_cut_ahead', 'qty_needed', 'cut_day', 'from_day']
_SRJ = os.path.join('..', '..', 'schedule_report.json')
_DD = {x['day']: x['date'] for x in json.load(open(_SRJ, encoding='utf-8'))['per_day']} if os.path.exists(_SRJ) else {}
if len(CUTS):      # D184: only what this build cuts (a day made); L_base = the rows of the whole plan of these days
    _K = ['model', 'so', 'mo', 'assy', 'part']
    _PA = CUTS.assign(cut_day=CUTS.to_day.map(lambda d: _DD.get(d, d)), from_day=CUTS.from_day.map(lambda d: _DD.get(d, d))).groupby(_K + ['cut_day', 'from_day'], as_index=False).agg(qty_cut_ahead=('pieces', 'sum'))
    _PA = _PA.merge(L_base.groupby(_K, as_index=False).qty.sum().rename(columns={'qty': 'qty_needed'}), on=_K, how='left')
    _PA = _PA.fillna({'qty_needed': 0}).rename(columns={'part': 'part_id'}).astype({'qty_cut_ahead': int, 'qty_needed': int})[_PAC].sort_values(_PAC[:5] + ['cut_day', 'from_day'])
else:
    _PA = pd.DataFrame(columns=_PAC)
_PA.to_csv(os.path.join('..', '..', 'pulled_ahead.csv'), index=False, lineterminator=chr(10))
# D184: <plan folder>/cut_on_earlier_day.csv = the pieces of the days made that an earlier day of the week plan cuts and this
# build does not make (EARLY): they are in no file of this build, so the app does not accept it as the plan being cut while the
# file has rows. Always written (header only = the days made are complete on their own).
EARLY.assign(cut_day=EARLY.to_day.map(lambda d: _DD.get(d, d)), day=EARLY.from_day.map(lambda d: _DD.get(d, d))).rename(columns={'part': 'part_id', 'pieces': 'qty'})[
    ['model', 'so', 'mo', 'assy', 'part_id', 'qty', 'day', 'cut_day']].to_csv(os.path.join('..', '..', 'cut_on_earlier_day.csv'), index=False, lineterminator=chr(10))
print(SETS.groupby('day', sort=False).sets.sum())
_CK.lap('day sheets and saving')
