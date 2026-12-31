# Release checklist (Beda 01-12-2026, README 2b) for the W48 TX plan v2.4 (Excel only, BOM drop-down filter).
# A plan is sent ONLY if every item passes. "Marked"/estimated rows do NOT pass item 1.
import clroot as _CLR  # D059 portable paths
import parts_source
import glob, openpyxl, json, math, re, collections, subprocess, shutil, os, sys, time
import stage_clock
_CK = stage_clock.Clock(stage_clock.PARTS)        # B4: the seconds of each part of this check, beside it (not in the report: that has no clock in it)
import pandas as pd
import nesting                     # NR18 pull horizon, engine
import machines as MC             # #256: the machines active in Plant setup when the plan was made
XL = sys.argv[1] if len(sys.argv) > 1 else _CLR.CL + '/90_Plans/Cutting_Plan_W48_TX_v2_BOM.xlsx'
RAW = os.path.join(os.getcwd(), 'raw_plan.xlsx')
L = pd.read_pickle('L_sorted.pkl'); S = json.load(open('sched.json')); UNITS = pd.read_pickle('UNITS.pkl'); SETS = pd.read_pickle('SETS.pkl')
EXPECTED_UNITS = sum(u['units'] for v in S.values() for u in v)      # the schedule's units (the demand file's, make_demand.py)
NEST = os.environ.get('NEST', '0') == '1'      # the build nests (Generate nesting): items 9 and 11 check the nesting, else N/A
O = json.load(open('other.json')); PR = pd.DataFrame(_pr := [x for v in O['prof'].values() for x in v], columns=None if _pr else MC.PROFILE_LINE); FN = pd.DataFrame(_fn := [x for v in O['fins'].values() for x in v], columns=None if _fn else MC.FIN_LINE)
M = pd.read_csv(parts_source.file('tx_models.csv')); GP = pd.read_csv(_CLR.CL + '/10_TX_Library/tx_gaps.csv')
DAYS = list(S); SH = {'1220 x 2440': (1220, 2440), '1500 x 3000': (1500, 3000)}
# D184 (Beda 04-12: a day of a build is that day of the week plan): WEEK_DAYS = the days of the plan that DAYS are days of (sched_week.json,
# only for a build of some of them). L_base.pkl holds the rows of all of them. The pull ledger then also has rows that leave DAYS:
# pieces of a later day cut on a day made (pull rows on its sheet), and pieces of a day made that an earlier day cuts (not in the file)
WEEK_DAYS = list(nesting.week_sched(S))
res = collections.OrderedDict((k, []) for k in range(1, 14)); info = []
PULLTAG = ' - pull-ahead from '
LB = pd.read_pickle('L_base.pkl') if os.path.exists('L_base.pkl') else L.copy()
# D076 rolling carry-over: pieces cut ahead in an older plan for carried units, taken off their first day by plan.py.
# ADR 0071 (#463): the pieces the papers recorded beyond the complete units too, on Bodor rows (CAA) and on profile
# lines (CAP, by order line with its SO, the part as item 12 names a profile part); CAS = the Bodor rows' pieces by
# order line (with its SO); CAU = the units of a line's Bodor rows that lost pieces (a line whose rows of a day are all
# cut already has no row left and still counts on its day, item 6)
CAA = collections.Counter(); CAP = collections.Counter(); CAS = collections.Counter(); CAU = {}
_pkey = lambda p: str(p).strip().replace(' PCs', '').lower()
for x in (json.load(open('cut_ahead_applied.json', encoding='utf-8')) if os.path.exists('cut_ahead_applied.json') else []):
    if x.get('kind') == 'profile': CAP[(x['day'], x['model'], x.get('so', ''), x['mo'], x['assy'], _pkey(x['part']))] += int(x['pieces'])
    else:
        CAA[(x['day'], x['model'], x['mo'], x['assy'], x['part'])] += int(x['pieces'])
        CAS[(x['day'], x['model'], x.get('so', ''), x['mo'], x['assy'], x['part'])] += int(x['pieces'])
        k = (x['day'], x['model'], x['mo'], x['assy']); CAU[k] = max(CAU.get(k, 0), int(x.get('units') or 0))
BAD = re.compile(r'\brest\b|\bother\b|unlisted|parts listed above|not shown on drawing|scrap', re.I)
RAWNAME = re.compile(r'\bPCs?\b|Cahnger|Su pport|\bHuck\b|Lifiting|Cuation|Birdge|^\(\d', re.I)
def tf(t): return int(t) if float(t).is_integer() else float(t)
def sz(s): return s.replace('x', ' x ')
wb = openpyxl.load_workbook(XL, data_only=True)
def rows(ws): return [list(r) for r in ws.iter_rows(values_only=True)]
def _cutlen(size, part):
    """Independent D047 test: the profile line shows its cut length (explicit Lg / length / xL / 'mm long', or enough numbers:
    rod / bar (Ø, n) >= 2, angle / channel >= 4, other >= 3). 'length per drawing' and pipe threads (R1") never count."""
    sz, t = str(size or ''), f'{size} {part}'
    if 'length per drawing' in sz.lower(): return False
    if re.search(r'(?:\blg|length)\s*[=\-:]?\s*\d{2,}|x\s*L\s*[=\-]?\s*\d{2,}|\d+\s*mm long', t, re.I): return True
    if re.search(r'R\s*\d+"', sz): return False
    n = len(re.findall(r'\d+(?:\.\d+)?', sz))
    need = 2 if re.match(r'\s*[Øn]', sz) else (4 if re.search(r'angle|channel|^\s*L\s*\d', sz, re.I) and not re.search(r'\bL\s*\d+x\d+\s*x\s*\d{3,}', sz) else 3)
    return n >= need
def section(R, title, ncol):
    i = [k for k, r in enumerate(R) if r[0] == title][0] + 2; out = []
    while i < len(R) and not (isinstance(R[i][0], str) and R[i][0].startswith('Total')):
        if R[i][1] not in (None, ''): out.append(R[i][:ncol])
        i += 1
    return out, R[i]
def issue_table(R):
    i = [k for k, r in enumerate(R) if str(r[0]).startswith('Sheets to issue (Bodor)')][0] + 2; out = {}
    while R[i][1] != 'Total':
        out[(R[i][1], R[i][2], float(R[i][3]), R[i][4])] = (R[i][5] or 0, R[i][6] or 0); i += 1   # (issue all BOMs, selected net)
    return out, R[i]
def _band(t):
    """'Bodor 1  -  MS HR  5 mm  -  1500 x 3000' -> (machine, material, thk, size)."""
    mch, mt_t, size = [x.strip() for x in t.split('  -  ')]
    mt, t_ = mt_t.rsplit('  ', 1)
    return mch, mt.strip(), tf(float(t_.replace('mm', '').strip())), size
def _moc(x): return str(x).replace('PF01/MO/', '').replace('\n', ', ')
def _mo(x):
    """D050 view shows MO without 'PF01/MO/' and one line; map back to the plan MO."""
    if not isinstance(x, str) or not x: return x
    global MOI
    if 'MOI' not in globals(): MOI = {_moc(m): m for m in list(L.mo) + list(PR.mo) + list(FN.mo)}
    return MOI.get(x, x)
def read_views(wb):
    """D050 layout (A #, B Model, C MO, D Assy, E Part, F Size, G Units, H Qty, I Sheets, J Done, K Note) translated to the
    row shapes the checks use: Bodor [#, machine, material, thk, size, model, SO, MO, assy, part, units, qty, sheets, done, note],
    profiles [#, machine, model, SO, MO, assy, part, size, units, qty, done, note], fins [#, machine, model, SO, MO, assy, part, size, units, panels, done]."""
    V = {}
    for d in DAYS:
        R = rows(wb[d]); it, itot = issue_table(R)
        k0 = [k for k, r in enumerate(R) if r[0] == 'Bodor parts'][0] + 1
        b, blocks, cur, btot = [], [], None, None
        for r in R[k0:]:
            a0 = r[0]
            if isinstance(a0, str) and a0.startswith('Total sheets'): btot = [a0] + [None] * 11 + [r[8]]; break
            if isinstance(a0, str) and ' mm  -  ' in a0: cur = _band(a0); blocks.append([a0, [], None])
            elif isinstance(a0, (int, float)) and not isinstance(a0, bool):
                row = [int(a0), *cur, r[1], None, _mo(r[2]), r[3], r[4], r[6], r[7], r[8], r[9], r[10]]
                b.append(row); blocks[-1][1].append(r[8])
            elif a0 == 'Subtotal sheets': blocks[-1][2] = r[8]
        p, f, sec, mch = [], [], None, None
        for r in R[k0:]:
            a0 = r[0]
            if a0 == 'Hegstar / Saw (profiles, flat bar, rod)': sec = 'p'; continue
            if a0 == 'Fin machine (corrugated fins)': sec = 'f'; mch = 'Fin machine'; continue
            if sec == 'p' and isinstance(a0, str) and a0.split('  -  ')[0] in ('HEGSTAR', 'SAW'): mch = a0.split('  -  ')[0].title()
            if sec and isinstance(a0, (int, float)) and not isinstance(a0, bool):
                if sec == 'p': p.append([int(a0), mch, r[1], None, _mo(r[2]), r[3], r[4], r[5], r[6], r[7], r[9], r[10]])
                else: f.append([int(a0), mch, r[1], None, _mo(r[2]), r[3], r[4], r[5], r[6], r[7], r[9]])
        V[d] = dict(issue=it, itot=itot, bodor=b, btot=btot, prof=p, fins=f, blocks=blocks)
    return V
def expected(sel):
    Ls = L if sel == 'All' else L[L.model == sel]
    E = {}
    for d in DAYS:
        Ld = Ls[Ls.day == d]
        blk = Ld.groupby(['machine', 'mat', 'thk', 'size']).sheets.sum()
        La = L[L.day == d]; blka = La.groupby(['machine', 'mat', 'thk', 'size']).sheets.sum()
        E[d] = dict(rows=[[r.machine, r.mat, tf(r.thk), sz(r['size']), r.model, r.assy, r.part, int(r.units), int(r.qty), round(float(r.sheets), 2)] for _, r in Ld.iterrows()],
                    issue={(k[0], k[1], float(k[2]), sz(k[3])): math.ceil(round(v, 2) - 1e-9) for k, v in blka.items() if v > 0},
                    net={(k[0], k[1], float(k[2]), sz(k[3])): round(v, 2) for k, v in blk.items() if v > 0},
                    prof=int(((PR.day == d) & ((PR.model == sel) | (sel == 'All'))).sum()), fins=int(((FN.day == d) & ((FN.model == sel) | (sel == 'All'))).sum()),
                    pq=int(PR[(PR.day == d) & ((PR.model == sel) | (sel == 'All'))].qty.sum()), fq=int(FN[(FN.day == d) & ((FN.model == sel) | (sel == 'All'))].qty.sum()))
    return E
def compare(V, sel, k8):
    E = expected(sel); tag = f'[{sel}]'
    for d in DAYS:
        v, e = V[d], E[d]
        got = [[r[1], r[2], r[3], r[4], r[5], r[8], r[9], r[10], r[11], round(r[12], 2)] for r in v['bodor']]
        if got != e['rows']: k8.append((tag, d, 'Bodor rows differ from plan data', len(got), len(e['rows'])))
        if [r[0] for r in v['bodor']] != list(range(1, len(got) + 1)): k8.append((tag, d, 'row numbers'))
        iss = {k: x[0] for k, x in v['issue'].items() if x[0]}
        if iss != e['issue']: k8.append((tag, d, 'issue table (all BOMs) differs', sum(iss.values()), sum(e['issue'].values())))
        net = {k: round(x[1], 2) for k, x in v['issue'].items() if x[1]}
        if any(abs(net.get(k, 0) - e['net'].get(k, 0)) > 0.011 for k in set(net) | set(e['net'])): k8.append((tag, d, 'selected net per block differs'))
        if v['itot'][5] != sum(e['issue'].values()): k8.append((tag, d, 'issue total', v['itot'][5]))
        for name, rows_, sub in v['blocks']:
            if sub is None or abs(round(sum(x for x in rows_ if isinstance(x, (int, float))), 2) - sub) > 0.011: k8.append((tag, d, 'subtotal != rows', name, sub))
        if abs((v['btot'][12] or 0) - round(sum(r[9] for r in e['rows']), 2)) > 0.011: k8.append((tag, d, 'sheet total', v['btot'][12]))
        if len(v['prof']) != e['prof'] or len(v['fins']) != e['fins']: k8.append((tag, d, 'profile/fin rows', len(v['prof']), e['prof'], len(v['fins']), e['fins']))
        if sum(r[9] for r in v['prof']) != e['pq'] or sum(r[9] for r in v['fins']) != e['fq']: k8.append((tag, d, 'profile/fin qty'))
    # summary + units
    R = rows(wb_sel['Summary']) if False else None
    return E

V = read_views(wb); E = expected('All')
# pull-ahead ledger (hidden sheet Data_Pull): pieces taken OUT of their own day
PLG = [r for r in rows(wb['Data_Pull'])[1:] if r[0]] if 'Data_Pull' in wb.sheetnames else []
PO = collections.Counter()
for r in PLG: PO[(r[1], r[6], r[8], r[9], r[10])] += int(r[11])      # (from day, model, mo, assy, part)
PLG_IN = [r for r in PLG if r[0] in DAYS]                             # cut on a day made (all rows, unless D184)
EARLY = [r for r in PLG if r[0] not in DAYS]                          # D184: pieces of a day made, cut on an earlier day not made
LEDGER = pd.read_pickle('PULLS.pkl') if os.path.exists('PULLS.pkl') else None      # the build's ledger (units_src, item 6)
if LEDGER is not None and 'units_src' not in LEDGER.columns: LEDGER = None             # a build made before D184: its rows carry units_src
# 4 (#550, ADR 0070): a plan that splits a heavy BoM between the lasers by units keeps on every row the units its order line
# cuts that day (line_units). There a part of a line can have a row on each laser, or one row left when the other was all
# pulled ahead, and the pieces pulled out of a day are known per part: the part's rows are read together over the line's
# units (machines.LINE_UNITS). A plan with no such column (every other method): row by row, as before
LU = dict(zip(zip(LB.day, LB.model, LB.mo, LB.assy, LB.part), LB[MC.LINE_UNITS].astype(int))) if MC.LINE_UNITS in LB.columns else {}
# ---- 1, 2, 3, 4 on plan rows (all BOMs)
MS = MC.load(); OFF = collections.Counter()        # 3 (#256, #492): rows per day + machine on a machine inactive in Plant setup or that does not cut the row's thickness (not in it: information)
for d in DAYS:
    QT = collections.Counter()                      # the pieces left on the day's own rows of a part (LU above)
    for r in V[d]['bodor']:
        if PULLTAG not in str(r[9]) and isinstance(r[11], int): QT[(r[5], r[7], r[8], str(r[9]))] += r[11]
    for r in V[d]['bodor']:
        part = str(r[9])
        if BAD.search(part) or not part.strip(): res[1].append((d, r[0], part))
        if RAWNAME.search(part): res[1].append((d, r[0], 'raw/typo name', part))
        if not isinstance(r[12], (int, float)) or r[12] < 0 or (r[12] == 0 and PULLTAG not in part): res[2].append((d, r[0], part, r[12]))   # #458: a pulled row may ride on issued sheets (0)
        if any(v in (None, '', '-') for v in (r[1], r[2], r[3], r[4])): res[3].append((d, r[0], 'missing thk/material/size/machine'))
        elif (why := MC.off(r[1], MS, r[3])): OFF[(d, r[1], why)] += 1
        if PULLTAG in part: continue                     # pull-ahead rows: reconciled piece by piece in item 9
        k = (r[5], r[7], r[8], part); u = LU.get((d, *k)); q, u = (QT[k], u) if u else (r[11], r[10])
        if not isinstance(r[11], int) or not isinstance(r[10], int) or not u or (q + PO.get((d, *k), 0) + CAA.get((d, *k), 0)) % u: res[4].append((d, r[0], part, r[10], r[11]))
    for r in V[d]['prof'] + V[d]['fins']:
        if BAD.search(str(r[6])) or RAWNAME.search(str(r[6])): res[1].append((d, 'profile/fin', r[6]))
        if not isinstance(r[9], (int, float)) or r[9] <= 0: res[2].append((d, 'profile/fin', r[6], r[9]))
        if r[1] in (None, '', '-'): res[3].append((d, 'profile/fin machine missing', r[6]))
        elif (why := MC.off(r[1], MS)): OFF[(d, r[1], why)] += 1
        if r[1] in ('Hegstar', 'Saw') and not _cutlen(r[7], r[6]) and not (len(r) > 11 and str(r[11] or '').strip()):
            res[3].append((d, 'profile without cut length and no note (D047)', r[2], r[6], r[7]))
        if r[1] != 'Fin machine' and (not isinstance(r[8], int) or not r[8] or (r[9] + CAP.get((d, r[2], r[3], r[4], r[5], _pkey(r[6])), 0)) % r[8]): res[4].append((d, 'profile', r[6], r[8], r[9]))
for (d, m, why), n in OFF.items():
    if why == MC.UNKNOWN: info.append((f'{d}: {n} rows on {m}, {why} (no plan code there)', ''))
    else: res[3].append((d, m, why, f'{n} rows'))
if (unk := MC.unused(MS)): info.append(('Active in Plant setup, not used by the plan build yet: ' + ', '.join(unk), ''))
# duplicates: same model/assy/thk part listed twice in the same machine block (D045: a pulled line may be split over the two Bodors' blocks;
# #432: or over two sheet sizes of one Bodor, each its own block; #479)
dup = L[L.assign(blk_size=L['size'].where(L.part.astype(str).str.contains(PULLTAG, regex=False), '')).duplicated(['day', 'machine', 'model', 'mo', 'assy', 'thk', 'blk_size', 'part'], keep=False)]   # own rows: any size
for _, x in dup.iterrows(): res[1].append(('duplicate row', x.day, x.model, x.assy, x.part))
# 3: sheet must fit the part
for _, x in L.iterrows():
    if x.L == x.L and x.W == x.W and x.L:
        a, b = (1220, 2440) if x['size'] == '1220x2440' else (1500, 3000)
        if max(x.L, x.W) > b or min(x.L, x.W) > a: res[3].append((x.day, x.model, x.part, 'does not fit', x['size']))
# 4: qty/unit the same on every day for the same part (a row's pieces cut already count with it, D076 / ADR 0071)
q = LB.assign(qpu=(LB.qty + [CAS.get((r.day, r.model, r.so, r.mo, r.assy, r.part), 0) for r in LB.itertuples()]) / LB.units).groupby(['model', 'assy', 'part', 'thk']).qpu.nunique()
for k, v in q[q > 1].items(): res[4].append(('qty/unit differs between days', k))
# ---- 5 arithmetic + physical
for d in DAYS:
    for k, (iss, net) in V[d]['issue'].items():
        if iss != (math.ceil(round(net, 2) - 1e-9) if net > 0 else 0): res[5].append((d, k, 'issue != ceil(net)', net, iss))
    if V[d]['itot'][5] != sum(x[0] for x in V[d]['issue'].values()): res[5].append((d, 'issue total'))
    for name, rows_, sub in V[d]['blocks']:
        if sub is None or abs(round(sum(rows_), 2) - sub) > 0.011: res[5].append((d, name, 'subtotal != sum of rows', sub))
        k_ = re.match(r'(Bodor \d)  -  (.+?)  ([\d.]+) mm  -  (.+)$', name).groups(); k_ = (k_[0], k_[1], float(k_[2]), k_[3])
        if V[d]['issue'].get(k_, (None,))[0] != math.ceil(round(sub, 2) - 1e-9): res[5].append((d, name, 'issue != ceil(subtotal)', sub))
for _, x in L.iterrows():
    if x.sheets + 1e-9 < x.net and PULLTAG not in str(x.part): res[5].append((x.day, x.model, x.part, 'row sheets below net part area', round(x.sheets, 2), round(x.net, 2)))      # #458: a pulled row carries only the block's spare sheets
blk = L.groupby(['day', 'machine', 'mat', 'thk', 'size'])[['sheets', 'net']].sum()
for k, v in blk.iterrows():
    if math.ceil(round(v.sheets, 2) - 1e-9) < v.net - 1e-9: res[5].append((k, 'sheets issued below net area of the parts', v.sheets, v.net))
SR = rows(wb['Summary'])
ti = [k for k, r in enumerate(SR) if r[0] == 'Total sheets'][0]
for k, d in enumerate(DAYS):
    if SR[ti][3 + k] != V[d]['itot'][5]: res[5].append(('summary total sheets', d, SR[ti][3 + k], V[d]['itot'][5]))
mi = [k for k, r in enumerate(SR) if r[0] == 'Bodor 1'][0]
for k, d in enumerate(DAYS):
    if (SR[mi][2 + k] or 0) + (SR[mi + 1][2 + k] or 0) != V[d]['itot'][5]: res[5].append(('machine summary', d))
# ---- 6 units
U = {r[0]: r for r in rows(wb['Units Summary']) if r[0] in ('TN', 'CB', 'TC', 'CF', 'SET', 'FF')}
tot = 0
# D073 fix: a scheduled unit of an assembly that has NO part in the library cut list (part list missing, e.g. dry-type 64024 / 64025:
# no TN / TC / CB part list) can have no plan row. It counts as flagged when its model is not shown complete (item 7 checks the flag
# and gap count) AND the day sheet shows it in 'Units without a part list in the library (not planned)'; else it stays a failure.
_CP6 = pd.read_csv(parts_source.path())
_HAS6 = parts_source.listed(_CP6)
# T022: an assembly of a confirmed project whose drawn parts all go to the saw has no Bodor row: its units count on the saw rows that the plan has for it
_DR6 = set(parts_source.own('projects.json')); _LA6 = set(map(tuple, _CP6[_CP6.machine.astype(str).str.startswith(parts_source.LASER)][['model_id', 'plan_group']].astype(str).values))
_SAW6 = set(zip(PR.day, PR.model, PR.mo, PR.assy)) | {(k_[0], k_[1], k_[3], k_[4]) for k_ in CAP}
_ST6 = dict(zip(M.model_id, M.status)); _NOP6 = collections.Counter()
def _np_rows(d):
    # flagged rows (model, assy) -> units of the 'not planned' section of day sheet d (All view)
    R_ = rows(wb[d]); k_ = [i for i, r_ in enumerate(R_) if r_[0] == 'Units without a part list in the library (not planned)']
    out = collections.Counter()
    for r_ in (R_[k_[0] + 3:] if k_ else []):
        if r_[0] != '-': break
        if r_[4] == 'part list missing - not planned': out[(r_[1], r_[3])] += int(r_[6] or 0)
    return out
for k, d in enumerate(DAYS):
    c = collections.Counter()
    for u in S[d]: c[u['assy']] += u['units']
    tab = nesting.day_units(L, d, LEDGER)                                # D068: a unit whose pieces were all pulled ahead still counts on its day
    _gone = [(k_[3], n_) for k_, n_ in CAU.items() if k_[0] == d and k_[1:] not in tab.index]       # ADR 0071: and a line whose rows are all cut already
    tab = tab.groupby('assy').sum()
    for a_, n_ in _gone: tab[a_] = int(tab.get(a_, 0)) + n_
    _shown = _np_rows(d); _want = collections.Counter()
    for u in S[d]:
        if (u['model'], u['assy']) not in _HAS6 and str(_ST6.get(u['model'], '')) != 'COMPLETE': _want[(u['model'], u['assy'])] += u['units']
    for u in S[d]:
        if u['model'] in _DR6 and (u['model'], u['assy']) not in _LA6 and (d, u['model'], u['mo'], u['assy']) in _SAW6: tab[u['assy']] = int(tab.get(u['assy'], 0)) + u['units']
    for (m_, a_), n_ in _want.items():
        if _shown.get((m_, a_), 0) == n_: tab[a_] = int(tab.get(a_, 0)) + n_; _NOP6[(m_, a_)] += n_
        else: res[6].append((d, m_, a_, 'units without part list', n_, 'flagged on day sheet', _shown.get((m_, a_), 0)))
    for k_ in set(_shown) - set(_want): res[6].append((d, k_, 'flagged as not planned but not a part-list-missing unit of the schedule'))
    for a in ('TN', 'CB', 'TC', 'CF'):
        if U[a][2 + k] != c[a]: res[6].append((d, a, 'card', U[a][2 + k], 'schedule', c[a]))
        if int(tab.get(a, 0)) != c[a]: res[6].append((d, a, 'day table', int(tab.get(a, 0)), 'schedule', c[a]))
        tot += U[a][2 + k]
    if U['SET'][2 + k] != int(SETS[SETS.day == d].sets.sum()): res[6].append((d, 'sets'))
    st = [r for r in SR if r[0] == 'Total complete sets'][0]
    if st[2 + k] != U['SET'][2 + k]: res[6].append((d, 'summary sets != units card'))
if tot != EXPECTED_UNITS: res[6].append(('total units', tot, 'expected', EXPECTED_UNITS))
# D074 (Beda 03-12): the tank (TN) and its top cover (TC) of one unit are cut on the same day. Per model + MO line the units
# cut on the same day must be the most that can pair (min of the line's TN and TC units in the plan); any other split fails
_TT = UNITS[UNITS.assy.isin(['TN', 'TC'])].groupby(['model', 'mo', 'day', 'assy']).units.sum().unstack('assy', fill_value=0).reindex(columns=['TN', 'TC'], fill_value=0)
_TTn = 0
for (m_, mo_), g_ in _TT.groupby(level=[0, 1]):
    same_, can_ = int(g_.min(axis=1).sum()), int(min(g_.TN.sum(), g_.TC.sum())); _TTn += same_
    if same_ != can_: res[6].append(('TN and TC of one unit on different days (D074)', m_, mo_, {d_: (int(r_.TN), int(r_.TC)) for (_, _, d_), r_ in g_.iterrows()}))
info.append((f'TN + TC same day (D074): {_TTn} units with tank and top cover cut on the same day, 0 split', '') if not any('D074' in str(x) for x in res[6]) else ('TN + TC same day (D074): SPLIT units, see item 6', ''))
if _NOP6: info.append(('Units scheduled without any Bodor cut part in the library (part list missing; model flagged, item 7):', sorted((m_, a_, n_) for (m_, a_), n_ in _NOP6.items())))
for k, d in enumerate(DAYS):
    # item 6: the day's target = the scheduler's complete sets of that day (Bodor hours are information only, D074)
    if U['SET'][2 + k] != int(SETS[SETS.day == d].sets.sum()): res[6].append((d, 'complete sets', U['SET'][2 + k], 'target (scheduler)', int(SETS[SETS.day == d].sets.sum())))
info.append(('Bodor hours per machine (information, D074): ' + str(O['load']), ''))
# D074: the only day limit = units of EACH assembly per day <= per_day_units (capacity.json of make_demand; a date in
# capacity_overrides uses its own units). Sheets per day and Bodor hours are information only.
if os.path.exists('capacity.json'):
    _CAP = json.load(open('capacity.json', encoding='utf-8')); _PU = _CAP.get('per_day_units') or {}
    _OV = {o['date']: o['units'] for o in (_CAP.get('capacity_overrides') or [])}
    _SR = '../../schedule_report.json'
    _DT = {x['day']: x['date'] for x in json.load(open(_SR, encoding='utf-8'))['per_day']} if os.path.exists(_SR) else {}
    _OL = _CAP.get('units_over_limit') or {}         # ADR 0067: a fit_nesting day's units over the limit on purpose
    for (d_, a_), n_ in UNITS.groupby(['day', 'assy']).units.sum().items():
        lim_ = int(_OV.get(_DT.get(d_), {}).get(a_, _PU.get(a_, 30))) + int((_OL.get(d_) or {}).get(a_, 0))
        if n_ > lim_: res[6].append((d_, a_, 'units', int(n_), '> per_day_units (D074)' + (' + the units over it on purpose (ADR 0067)' if _OL else ''), lim_))
    info.append((f"Day limit (D074): {_PU} units per assembly per day; overrides {_OV or '-'}; week end {_CAP.get('week_end') or '-'}, "
                 f"overflow units {_CAP.get('overflow_units') or '-'} (D075)", ''))
    if _CAP.get('sheets_per_day_limit'):
        info.append((f"Fit the nesting (ADR 0067): {_CAP['sheets_per_day_limit']} sheets a day; units over the day limit on purpose {_OL or '-'}", ''))
    _PK = _CAP.get('plan_picks')                     # ADR 0069: the plan's own inputs on its order lines (make_demand.py names them)
    if _PK:
        info.append((f"This plan's own inputs (ADR 0069): orders first {_PK['orders_first'] or '-'}; oven days typed for this plan {_PK['oven_days'] or '-'}; "
                     f"picked with nothing to cut in this plan {_PK['left_out'] or '-'}; late units {_PK['late_units']} (without them {_PK['late_units_without']})", ''))
# ---- 7 models complete or clearly flagged with the right count
stat = dict(zip(M.model_id, M.status)); ng = GP.groupby(GP.columns[0]).size()
mrow = {r[0]: r for r in SR if isinstance(r[0], str) and re.match(r'\d{5}E\d\dM\d\d', r[0])}
for m in sorted(L.model.unique()):
    s_ = str(stat.get(m, '')); shown = str(mrow.get(m, [None] * 99)[3 + len(DAYS)])      # the status column, after the days
    if s_ == 'COMPLETE':
        if shown != 'Complete': res[7].append((m, 'complete in master but not shown', shown))
    else:
        mm = re.search(r'(\d+) (?:parts estimated|gaps)', shown)        # D073: 'part list missing ... - n gaps' is flagged too
        if not mm or int(mm.group(1)) != int(ng.get(m, 0)): res[7].append((m, 'not flagged with the gap count', shown, int(ng.get(m, 0))))
# ---- 9 piece-by-piece reconciliation (Beda 01-12: the plan must be exact to the piece)
# demand(part, day) = units of its assembly that day (schedule) x qty/unit (base plan, item 4)
QPU = {}
for _, x in LB.iterrows(): QPU[(x.model, x.mo, x.assy, x.part)] = (x.qty + CAA.get((x.day, x.model, x.mo, x.assy, x.part), 0)) / x.units
UN = collections.Counter()
for d in DAYS:
    for u in S[d]: UN[(d, u['model'], u['mo'], u['assy'])] += u['units']
cut = collections.Counter(); pin = collections.Counter(); keys = set()
for d in DAYS:
    for r in V[d]['bodor']:
        part = str(r[9]); m, mo, a = r[5], r[7], r[8]
        if PULLTAG in part:
            base, frm = part.split(PULLTAG); cut[(d, m, mo, a, base)] += r[11]; pin[(d, m, mo, a, base)] += r[11]; keys.add((m, mo, a, base))
        else:
            cut[(d, m, mo, a, part)] += r[11]; keys.add((m, mo, a, part))
# D184: pieces that leave the days made, per part: out = of a day made, cut on an earlier day not made; in = of a later day not made
XOUT = collections.Counter(); XIN = collections.Counter()
for r in EARLY: XOUT[(r[6], r[8], r[9], r[10])] += int(r[11]); keys.add((r[6], r[8], r[9], r[10]))
for r in PLG_IN:
    if r[1] not in DAYS: XIN[(r[6], r[8], r[9], r[10])] += int(r[11])
for (m, mo, a, part) in sorted(keys):
    if (m, mo, a, part) not in QPU: res[9].append(('part not in the base plan', m, mo, a, part)); continue
    tc = td = 0
    for d in DAYS:
        dem = UN[(d, m, mo, a)] * QPU[(m, mo, a, part)]
        diff = cut[(d, m, mo, a, part)] - pin[(d, m, mo, a, part)] + PO.get((d, m, mo, a, part), 0) + CAA.get((d, m, mo, a, part), 0) - dem
        if abs(diff) > 1e-9: res[9].append((d, m, mo, a, part, 'cut', cut[(d, m, mo, a, part)], 'in', pin[(d, m, mo, a, part)], 'out', PO.get((d, m, mo, a, part), 0), 'demand', dem))
        tc += cut[(d, m, mo, a, part)] + CAA.get((d, m, mo, a, part), 0); td += dem
    tc += XOUT[(m, mo, a, part)] - XIN[(m, mo, a, part)]
    if abs(tc - td) > 1e-9: res[9].append(('week', m, mo, a, part, 'cut', tc, 'demand', td))
info.append((f'Carried units, pieces cut ahead in an older plan (D076): {sum(CAA.values())} pcs on {len(CAA)} rows', sorted(CAA.items())[:20]))
if CAP: info.append((f'Profile pieces cut already, taken off (ADR 0071): {sum(CAP.values())} pcs on {len(CAP)} lines', sorted(CAP.items())[:20]))
# every base-plan part is still cut in the week
for (m, mo, a, part) in sorted(set(zip(*(LB[LB.day.isin(DAYS)][c_] for c_ in ('model', 'mo', 'assy', 'part'))))):      # LB = the whole plan (D184)
    if (m, mo, a, part) not in keys: res[9].append(('base part missing from the plan', m, mo, a, part))
# ledger = pull rows, and pulls follow D036
for r in PLG:
    to, frm, mch, mt, t, szz, m, so, mo, a, part, n, shs, pr = r[:14]
    if frm not in WEEK_DAYS or to not in WEEK_DAYS or not (0 < WEEK_DAYS.index(frm) - WEEK_DAYS.index(to) <= (len(WEEK_DAYS) if nesting._PH == 'week' else int(float(nesting._PH)))): res[9].append(('pull not from a later day of the horizon (NR18)', to, frm, part))
    if to in DAYS and pin[(to, m, mo, a, part)] < n: res[9].append(('ledger pieces not on the day sheet', to, part, n))
if sum(int(r[11]) for r in PLG_IN) != sum(pin.values()): res[9].append(('ledger total != pull rows', sum(int(r[11]) for r in PLG_IN), sum(pin.values())))
if WEEK_DAYS != DAYS: info.append((f'Days made {len(DAYS)} of the {len(WEEK_DAYS)} days of their plan (D184): {sum(XIN.values())} pcs of later days not made are cut here; '
                             f'{sum(XOUT.values())} pcs of these days are cut on an earlier day not made (not in this file)', [tuple(r[:2]) + (r[6], r[10], r[11]) for r in EARLY][:20]))
for (d, mt, t, szz), g in collections.Counter((r[0], r[3], r[4], r[5]) for r in PLG).items():
    pass
recv = {}
for r in PLG: recv.setdefault((r[0], r[3], float(r[4]), r[5]), set()).add(r[2])
# D045: pulls may go into any drawn sheet of the day (same material + thk, any sheet size since #432); limits are checked below (issue not raised)
# sheets to issue per day must not go up because of pulls (base plan vs this plan)
def raised_by_pulls(lb, l, pulls, base):
    """item 9: [(what, (day, mat, thk, size), sheets without the pulls, with them)] of the blocks a pull went into and that issue
    more sheets for it. lb = the base plan's rows, l = this plan's, pulls = the ledger rows of the days made, base(rows) -> the
    base plan after the D039 raise (drawn nest) before any pull. A block is nested from its own rows alone, and its drawing only
    ever RAISES the sheets of its rows (nesting._raise): one that issues no more than its rows ask for was not raised by a pull,
    whatever its drawing. So base is asked only for the blocks that issue more than that (B3)."""
    to = {(r[0], r[3], round(float(r[4]), 6)) for r in pulls}      # day + material + thk that takes pulled pieces
    if not to: return []      # nothing pulled in: nothing to compare with (a whole nesting run less, laptop 04-12)
    into = lambda X: X[[k in to for k in zip(X.day, X.mat, X.thk.astype(float).round(6))]]
    issue = lambda X: X.groupby(['day', 'machine', 'mat', 'thk', 'size']).sheets.sum().apply(lambda x: math.ceil(round(x, 2) - 1e-9)).groupby(level=[0, 2, 3, 4]).sum()
    own, now = into(lb), issue(into(l))      # sheets are issued per machine block (ceil per block), summed per day + material + thk + size
    least = issue(own) if len(own) else {}; more = {k for k, v in now.items() if v > least.get(k, 0)}
    own = own[[k in more for k in zip(own.day, own.mat, own.thk, own['size'])]]
    before = issue(base(own)) if len(own) else {}
    return [('pull raised sheets to issue', k, before.get(k, 0), v) for k, v in now.items() if k in more and v > before.get(k, 0)]


_CK.lap('reading the workbook, items 1 to 7')
res[9] += raised_by_pulls(LB, L, PLG_IN, lambda X: (nesting.build(X, pull=False, days=DAYS) if NEST else nesting.no_nest(X, days=DAYS))[1])
_CK.lap('nesting without the pulls (item 9)')
# nested pieces = planned pieces (every row, every day)
NP = os.environ.get('PLAN_OUT', _CLR.CL + '/90_Plans/TX_out') + '/nest_placements.csv'
if NEST and os.path.exists(NP):
    P_ = pd.read_csv(NP); nested = (P_.assign(n=1).groupby(['day', 'plan_row', 'layout', 'repeat']).n.sum().reset_index())
    nested = (nested.n * nested.repeat).groupby([nested.day, nested.plan_row]).sum().to_dict()
    for d in DAYS:
        for r in V[d]['bodor']:
            if nested.get((d, r[0]), 0) != r[11]: res[9].append((d, '#', r[0], r[9], 'nested', nested.get((d, r[0]), 0), 'planned', r[11]))
    info.append((f'Pieces: planned {sum(r[11] for d in DAYS for r in V[d]["bodor"])} = nested {int(sum(nested.values()))}; pulled ahead {sum(int(r[11]) for r in PLG_IN)} pcs', ''))
elif NEST: res[9].append(('nest_placements.csv missing', NP))
else: info.append(('Item 9 nested pieces = planned pieces: N/A (no nesting in this plan)', ''))

def pair_violation(gap, tol, a, b, ga=None, gb=None):
    """two placed pieces break the nest rule? a, b = (x, y, w, h) of their rectangles, ga / gb = true shapes (or None).
    gap <= 0.05 (D061 common line): the shapes may touch, an overlap above tol mm2 fails, however thin.
    gap > 0.05: the shapes must keep the gap (0.11 mm drawing tolerance)."""
    x, y, w, h = a; x2, y2, w2, h2 = b
    g = max(gap, 0.0)
    if not (x < x2 + w2 + g and x2 < x + w + g and y < y2 + h2 + g and y2 < y + h + g):
        return False                                        # rectangles apart by the gap or more: shapes are too
    if ga is None or gb is None:
        import shapely
        ga = ga if ga is not None else shapely.box(x, y, x + w, y + h)
        gb = gb if gb is not None else shapely.box(x2, y2, x2 + w2, y2 + h2)
    if gap <= 0.05:
        return ga.intersection(gb).area > tol
    return ga.distance(gb) < gap - 0.11 or ga.intersection(gb).area > tol


def fallback_warnings(nbk):
    """B5: the blocks of nest_blocks.csv that were drawn with rectangles because their true-shape nest gave none (column
    `fallback` = the reason, empty for every other block; a file from before it has no such column) -> lines for item 11."""
    if 'fallback' not in nbk.columns: return []
    fb = nbk[nbk.fallback.fillna('').astype(str).str.strip() != '']
    return ([f'WARNING (no failure): {len(fb)} of {len(nbk)} blocks nested as rectangles, not true shapes: they may take more sheets than they need']
            + [f'WARNING {r.day}, block {r.block}: {r.fallback}' for r in fb.itertuples()]) if len(fb) else []


warn = {}         # item -> lines said under it, whatever its verdict: they never make an item fail
# ---- 11 nest geometry (independent of the engine): every piece inside the sheet, no overlap (gap kept), placed size = part
#      size, issued sheets >= drawn sheets per block, no pull into a raised block
NR = pd.read_csv(_CLR.CL + '/10_TX_Library/nesting/tx_nest_rules.csv').set_index('rule_id').value
GAP_, EDGE_ = float(NR['NR01']), float(NR['NR02'])
EDGE_MIN_ = float(NR['NR23']) if 'NR23' in NR.index else EDGE_            # D061 / NR23: 0.5 mm only for a block that needs it
HAIR_ = float(NR['NR40']) if 'NR40' in NR.index else 0.0                  # operator program sheets only (nest_patterns.HAIRLINE_MM)
def edge_needed(L, W, SW, SH, edge, edge_min, tol=0.05 + 1e-6):
    """a block's parts (L x W) need an edge under `edge` (D061, NR23): one does not fit the sheet with it, or lies along the
    sheet's width or length only with edge_min. tol: nest_placements.csv holds the sizes to 0.1 mm."""
    inside = lambda s, side: s <= side - 2 * edge - tol
    return (not all(inside(min(a, c), SW) and inside(max(a, c), SH) for a, c in zip(L, W))
            or any(not inside(s, side) and s <= side - 2 * edge_min + tol for s in (*L, *W) for side in (SW, SH)))
OVL_TOL_ = 0.01                                                            # D061 gap 0: touching allowed; D068: overlap <= 0.01 mm2 only (was 0.5)
NB = os.environ.get('PLAN_OUT', _CLR.CL + '/90_Plans/TX_out') + '/nest_blocks.csv'
if NEST and os.path.exists(NP) and os.path.exists(NB):
    P_ = pd.read_csv(NP); NBk = pd.read_csv(NB); nov = 0
    BE_ = NBk.set_index('block').edge_mm.to_dict() if 'edge_mm' in NBk.columns else {}
    EL_ = NBk.set_index('block').edge_low_mm.to_dict() if 'edge_low_mm' in NBk.columns else BE_        # a full sheet may give up some of its edge down to NR23 (nest_tidy.press)
    res[11] += [(b, 'sheet edge', e, '< NR23', EDGE_MIN_) for b, e in EL_.items() if float(e) < EDGE_MIN_ - 1e-6]
    for b_ in NBk.itertuples():                                            # a block below NR02 must need it (edge_needed)
        e_ = float(BE_.get(b_.block, EDGE_))
        if e_ < EDGE_MIN_ - 1e-6: res[11].append((b_.block, 'sheet edge', e_, '< NR23', EDGE_MIN_))
        if e_ < EDGE_ - 1e-6:
            gb_ = P_[P_.block == b_.block]; SW_, SH_ = [int(x) for x in str(b_.sheet).split('x')]
            if not edge_needed(gb_.L_mm, gb_.W_mm, SW_, SH_, EDGE_, EDGE_MIN_):
                res[11].append((b_.block, 'sheet edge', e_, 'below NR02 but every part fits both ways with', EDGE_))
    for (blk, lay), g in P_.groupby(['block', 'layout']):
        SWH = [int(x) for x in g.sheet.iloc[0].split('x')]; Wd, Hd = SWH; E_ = float(EL_.get(blk, EDGE_))
        A = g[['x_mm', 'y_mm', 'w_mm', 'h_mm', 'L_mm', 'W_mm', 'plan_row']].to_numpy()
        G_ = None
        if 'geom_wkt' in g.columns and g.geom_wkt.fillna('').astype(str).str.len().gt(0).any():   # true-shape engine: test shapes
            import shapely
            G_ = [shapely.from_wkt(w_) if isinstance(w_, str) and w_ else shapely.box(x_, y_, x_ + ww, y_ + hh)
                  for w_, x_, y_, ww, hh in zip(g.geom_wkt, g.x_mm, g.y_mm, g.w_mm, g.h_mm)]
        # D164 operator program sheet: a piece cut at the operator's angle is measured turned back (angle_deg), and NR40
        # lets its pieces enter each other / the edge by that hairline (0 = as every other sheet)
        t_ = HAIR_ if 'operator_program' in g.columns and g.operator_program.fillna('').astype(str).str.len().gt(0).any() else 0.0
        ANG_ = pd.to_numeric(g.angle_deg, errors='coerce').to_numpy() if 'angle_deg' in g.columns else [float('nan')] * len(A)
        for i_, (x, y, w, h, Lp, Wp, no) in enumerate(A):
            if x < E_ - 0.06 - t_ or y < E_ - 0.06 - t_ or x + w > Wd - E_ + 0.06 + t_ or y + h > Hd - E_ + 0.06 + t_: res[11].append((blk, lay, '#', int(no), 'outside the sheet'))
            if G_ is not None and ANG_[i_] == ANG_[i_] and ANG_[i_] % 90:
                from shapely import affinity as _aff
                bx_ = _aff.rotate(G_[i_], -ANG_[i_], origin='centroid').bounds; w, h = bx_[2] - bx_[0], bx_[3] - bx_[1]
            if not (abs(max(w, h) - max(Lp, Wp)) <= 0.6 and abs(min(w, h) - min(Lp, Wp)) <= 0.6): res[11].append((blk, lay, '#', int(no), 'placed size', w, h, 'part size', Lp, Wp))
        for i in range(len(A)):
            x, y, w, h = A[i][:4]
            for j in range(i + 1, len(A)):
                x2, y2, w2, h2 = A[j][:4]
                # audit 03-12: every pair whose boxes come closer than the gap is tested on its true shapes (the old 0.11 mm
                # box margin let a 0.08 mm wide, 0.8 mm2 overlap through although the limit is 0.01 mm2)
                if pair_violation(GAP_, OVL_TOL_, (x, y, w, h), (x2, y2, w2, h2), G_[i] if G_ is not None else None, G_[j] if G_ is not None else None) and not (
                        t_ > 0 and G_ is not None and not pair_violation(GAP_, OVL_TOL_, (x, y, w, h), (x2, y2, w2, h2), *(G_[q_].buffer(-t_, join_style='mitre') for q_ in (i, j)))):
                    nov += 1
                    if nov <= 20: res[11].append((blk, lay, 'overlap / gap < %g mm' % GAP_, '#', int(A[i][6]), (x, y), '#', int(A[j][6]), (x2, y2)))
    for b in NBk.itertuples():
        if b.drawing_sheets > b.plan_issue: res[11].append((b.block, 'drawn', b.drawing_sheets, '> issued', b.plan_issue))
        if str(b.raised_from_net) not in ('', 'nan') and b.plan_issue != b.drawing_sheets:      # D045: pulls may use drawn sheets, never lift a raised block above them
            res[11].append((b.block, 'raised block issue', b.plan_issue, '!= drawn', b.drawing_sheets))
    for b in NBk.itertuples():      # pulls never add a sheet: issue <= max(ceil(own net before pull), own drawn before pull)
        if 'own_net_before_pull' in NBk.columns and b.plan_issue > max(math.ceil(round(float(b.own_net_before_pull), 2) - 1e-9), int(b.own_drawn_before_pull)):
            res[11].append((b.block, 'issue', b.plan_issue, 'above own plan / own drawing before pulls', b.own_net_before_pull, b.own_drawn_before_pull))
    if 'drawing_need_filled_by_pull' in NBk.columns:
        dn = NBk[NBk.drawing_need_filled_by_pull.astype(str) == 'yes']
        info.append((f'Blocks where the drawing needed more than the own plan and pull-ahead filled it (no raise): {len(dn)}',
                     [(r.block, f'own {float(r.own_net_before_pull):.2f} -> drawn {int(r.own_drawn_before_pull)} = issue {r.plan_issue}') for r in dn.itertuples()]))
    RMP = os.environ.get('PLAN_OUT', _CLR.CL + '/90_Plans/TX_out') + '/remnants.csv'      # D040 remnants: full sheets = issued - drawn; offcuts inside, clear of parts
    if os.path.exists(RMP):
        RM_ = pd.read_csv(RMP); ms_ = float(NR['NR13'])
        fs = RM_[RM_.kind == 'full sheet'].groupby('block').size()
        for b in NBk.itertuples():
            if int(fs.get(b.block, 0)) != max(0, int(b.plan_issue) - int(b.drawing_sheets)): res[11].append((b.block, 'remnant full sheets', int(fs.get(b.block, 0)), 'issued - drawn', int(b.plan_issue) - int(b.drawing_sheets)))
        PG = {k: g[['x_mm', 'y_mm', 'w_mm', 'h_mm']].to_numpy() for k, g in P_.groupby(['block', 'layout'])}
        for r in RM_[(RM_.kind == 'offcut') & (RM_['copy'] == 1)].itertuples():
            Wd, Hd = [int(x) for x in r.sheet.split('x')]
            E_ = float(EL_.get(r.block, EDGE_))
            if min(r.w_mm, r.h_mm) < ms_ - 0.6 or r.x_mm < E_ - 0.06 or r.y_mm < E_ - 0.06 or r.x_mm + r.w_mm > Wd - E_ + 0.6 or r.y_mm + r.h_mm > Hd - E_ + 0.6:
                res[11].append((r.remnant_id, 'offcut outside the sheet or below NR13'))
            for x, y, w, h in PG.get((r.block, r.layout), []):
                if r.x_mm < x + w + GAP_ - 0.6 and x < r.x_mm + r.w_mm + GAP_ - 0.6 and r.y_mm < y + h + GAP_ - 0.6 and y < r.y_mm + r.h_mm + GAP_ - 0.6:
                    res[11].append((r.remnant_id, 'offcut overlaps a part')); break
        info.append((f"Remnants (D040): {int((RM_.kind == 'full sheet').sum())} whole sheets issued not drawn + {int((RM_.kind == 'offcut').sum())} offcuts >= {ms_:g} mm ({RM_[RM_.kind == 'offcut'].area_m2.sum():.1f} m2)", ''))
    else: res[11].append(('remnants.csv missing', RMP))
    for d in DAYS:      # nest_blocks issue = Excel issue table per block
        for b in NBk[NBk.day == d].itertuples():
            k = (b.machine, b.material, float(b.thk_mm), sz(b.sheet))
            if V[d]['issue'].get(k, (None,))[0] != b.plan_issue: res[11].append((d, k, 'Excel issue', V[d]['issue'].get(k, (None,))[0], 'nest issue', b.plan_issue))
    warn[11] = fallback_warnings(NBk)
    rz = NBk[NBk.raised_from_net.astype(str).str.len() > 0]; rz = rz[rz.raised_from_net.astype(str) != 'nan']
    info.append((f'Nest geometry: {len(P_)} placements checked pairwise (gap {GAP_:g} mm{" = common line, touching allowed, overlap <= %g mm2" % OVL_TOL_ if GAP_ <= 0.05 else ""}, edge {EDGE_:g} mm; '
                 f'{sum(1 for v in BE_.values() if float(v) < EDGE_ - 1e-6)} blocks at edge_min {EDGE_MIN_:g} mm); drawn {int(NBk.drawing_sheets.sum())} <= issued {int(NBk.plan_issue.sum())}; '
                 f'blocks raised to the drawn nest (D039): {len(rz)}', [(r.block, f'{float(r.raised_from_net):.2f} -> {r.plan_issue}') for r in rz.itertuples()]))
elif NEST: res[11].append(('nest csv missing', NP, NB))
else: info.append(('Item 11 nest drawing / remnants: N/A (no nesting in this plan, Beda 02-12)', ''))
# ---- 12 plan = FULL BOM cut-part list of the library (tx_cut_parts.csv), not the plan's own demand:
#      every Bodor part (in_cut_set Yes / Yes (size TBD)) and every profile part of every scheduled unit, qty = qty/unit x units
CP = pd.read_csv(parts_source.path())
def bname(p):   # D073: names compared through the plan's rule for a leading rating tag ('(1KV_4500A) X' = 'X (1KV_4500A)')
    p = re.sub(r'\s*\(\d+×\d+\)$', '', str(p).split(PULLTAG)[0]).strip()
    return re.sub(r'^\s*\((\d[^)]*)\)\s*(\S.*)$', r'\2 (\1)', p).strip().lower()
BB = CP[CP.in_cut_set.isin(['Yes', 'Yes (size TBD)']) & CP.machine.astype(str).str.startswith('Bodor laser')].copy(); BB['b'] = BB.part_name.map(bname)
need = collections.Counter(); got = collections.Counter()
for d in DAYS:
    for u in S[d]:
        for r in BB[(BB.model_id == u['model']) & (BB.plan_group == u['assy'])].itertuples(): need[(d, u['model'], u['mo'], u['assy'], r.b)] += r.qty_per_unit * u['units']
    for r in V[d]['bodor']:
        part = str(r[9]); k = (d, r[5], r[7], r[8], bname(part))
        got[k] += r[11] if PULLTAG not in part else 0
        if PULLTAG in part and part.split(PULLTAG)[1] in DAYS: got[(part.split(PULLTAG)[1], r[5], r[7], r[8], bname(part))] += r[11]      # pulled pieces belong to their own day (D184: a day made)
for r in EARLY: got[(r[1], r[6], r[8], r[9], bname(r[10]))] += int(r[11])                              # D184: pieces of a day made, cut on an earlier day not made
for (d, m_, mo_, a_, part), n_ in CAA.items():
    if d in DAYS: got[(d, m_, mo_, a_, bname(part))] += n_                                              # D076 cut ahead in an older plan
for k in sorted(set(need) | set(got)):
    if abs(need[k] - got[k]) > 1e-6: res[12].append(('Bodor',) + k + ('BOM', need[k], 'plan', got[k]))
# profiles / rods: every library part on Hegstar or saw; a raw ERP rod line (kind Rod/Pipe) only when the group has no cut rod parts
PB = CP[CP.machine.isin(['Hegstar / saw', 'Saw / Hegstar', 'Saw / manual'])].copy(); PB['b'] = PB.part_name.astype(str).str.strip().str.replace(r'\s+PCs$', '', regex=True).str.lower()
needp = collections.Counter(); gotp = collections.Counter()
for d in DAYS:
    for u in S[d]:
        g_ = PB[(PB.model_id == u['model']) & (PB.plan_group == u['assy'])]; hasrod = (g_.kind == 'Rod').any()
        for r in g_.itertuples():
            if r.kind == 'Rod/Pipe' and hasrod: continue
            needp[(d, u['model'], u['mo'], u['assy'], r.b)] += (math.ceil(r.qty_per_unit - 1e-9) if r.kind == 'Rod/Pipe' else round(r.qty_per_unit)) * u['units']
for r in PR.itertuples(): gotp[(r.day, r.model, r.mo, r.assy, _pkey(r.part))] += r.qty
for k, n_ in CAP.items():
    if k[0] in DAYS: gotp[(k[0], k[1], k[3], k[4], k[5])] += n_                                                                      # ADR 0071 profile pieces cut already
for k in sorted(set(needp) | set(gotp)):
    if abs(needp[k] - gotp[k]) > 1e-6: res[12].append(('profile',) + k + ('BOM', needp[k], 'plan', gotp[k]))
info.append((f'BOM completeness: {int(sum(need.values()))} Bodor pcs + {int(sum(needp.values()))} profile pcs in the library cut list for the scheduled units; plan has {int(sum(got.values()))} + {int(sum(gotp.values()))}', ''))
_CK.lap('items 9, 11 and 12')
# ---- 8, first part: the workbook once per BOM of the drop-down, recalculated (D059: LibreOffice or MS Excel). LibreOffice
#      works in its own processes, so it starts here and runs while the nesting is run again below; Excel waits for its turn
sels = [r[0] for r in rows(wb['Lists'])]
if sels[0] != 'All' or sorted(sels[1:]) != sorted(L.model.unique()) and not set(L.model.unique()) <= set(sels): res[8].append(('drop-down list', sels))
tmp = os.path.join(os.getcwd(), 'ftest'); os.makedirs(tmp, exist_ok=True)
import office
from concurrent.futures import ThreadPoolExecutor
files = [(s_, f'{tmp}/sel_{s_}.xlsx') for s_ in sels[1:]]; _sel = [f for _, f in files]
try:
    office.copies_with_text(RAW, 'Summary', 'C5', files)      # the file's parts as they are, one cell changed
except ValueError as e_:          # a workbook written another way: every copy through openpyxl, as before
    print('filter test copies through openpyxl:', e_)
    for s_, f in files:
        w = openpyxl.load_workbook(RAW); w['Summary']['C5'] = s_; w.save(f)
def _recalc_timed():
    t_ = time.time(); office.recalc(_sel, tmp + '/out'); _CK.alongside('recalculation of the copies', time.time() - t_)
_recalc = ThreadPoolExecutor(1).submit(_recalc_timed) if office.backend() == 'soffice' else None
_CK.lap('copies per BOM')
# ---- 10 same inputs -> same plan: re-run the nesting + pull-ahead on the base plan and compare fingerprints
import nesting
FPJ = json.load(open('fingerprint.json'))
BL2, L2, P2 = nesting.build(LB, pull=FPJ.get('pull', True), days=DAYS) if NEST else nesting.no_nest(LB, days=DAYS)
L2 = L2.sort_values(['day', 'machine', 'o', 'thk', 'size', 'model', 'mo', 'assy', 'part'], key=lambda c: c.map({d: i for i, d in enumerate(DAYS)}) if c.name == 'day' else c).reset_index(drop=True)
BL2 = nesting.number(BL2, L2)
fp_plan = nesting.fingerprint(L2[['day', 'machine', 'mat', 'thk', 'size', 'model', 'so', 'mo', 'assy', 'part', 'units', 'qty', 'sheets']].astype(str)); fp_nest = nesting.fingerprint(nesting.placements(BL2))
BIr = {r[0]: r[1] for r in rows(wb['Build info']) if r[0]} if 'Build info' in wb.sheetnames else {}
if (fp_plan, fp_nest) != (FPJ['plan'], FPJ['nest']): res[10].append(('re-run gives another plan', fp_plan, FPJ['plan'], fp_nest, FPJ['nest']))
if BIr.get('Plan fingerprint (all Bodor rows)') != FPJ['plan'] or BIr.get('Nesting fingerprint (all placements)') != FPJ['nest']: res[10].append(('Build info fingerprints != build', BIr))
info.append((f'Fingerprints: plan {FPJ["plan"]}, nesting {FPJ["nest"]} (re-run identical: {not res[10]})', ''))
_CK.lap('nesting re-run (item 10)')
# ---- 8 Excel views = plan data, for All and for every BOM in the drop-down (recalculated in LibreOffice)
compare(V, 'All', res[8])
_recalc.result() if _recalc else _recalc_timed()
_CK.lap('waiting for the recalculation')
for s_, f in files:
    wsel = openpyxl.load_workbook(f'{tmp}/out/sel_{s_}.xlsx', data_only=True, read_only=True)      # values only: the sheets as they are read
    Vs = read_views(wsel); compare(Vs, s_, res[8])
    Rs = rows(wsel['Summary']); Us = {r[0]: r for r in rows(wsel['Units Summary']) if r[0] in ('TN', 'CB', 'TC', 'CF', 'SET')}
    for k, d in enumerate(DAYS):
        for a in ('TN', 'CB', 'TC', 'CF'):
            e_ = int(UNITS[(UNITS.day == d) & (UNITS.model == s_) & (UNITS.assy == a)].units.sum())
            if (Us[a][2 + k] or 0) != e_: res[8].append((f'[{s_}]', d, a, 'units', Us[a][2 + k], e_))
        e_ = int(SETS[(SETS.day == d) & (SETS.model == s_)].sets.sum())
        if (Us['SET'][2 + k] or 0) != e_: res[8].append((f'[{s_}]', d, 'sets', Us['SET'][2 + k], e_))
        t_ = [r for r in Rs if r[0] == 'Total sheets'][0][3 + k]
        if abs((t_ or 0) - round(Vs[d]['itot'][6] or 0, 2)) > 0.011: res[8].append((f'[{s_}]', d, 'summary sheets', t_, Vs[d]['itot'][6]))
    if not str(rows(wsel[DAYS[0]])[3][0]).startswith(f'BOM filter: {s_}'): res[8].append((f'[{s_}]', 'filter label'))
    wsel.close()
info.append((f'Filter tested in {office.backend()} for All + {len(files)} BOMs', ''))
_CK.lap('reading the recalculated copies')
# ---- 13 print-ready (D050): A4 + fit to width on every visible sheet; day sheets landscape, title rows repeated, a page per machine;
#      technical sheets hidden; the delivered Excel prints to PDF in LibreOffice
wbp = openpyxl.load_workbook(XL)
TECH = ('Data_Bodor', 'Data_Profiles', 'Data_Fins', 'Data_Units', 'Data_Sets', 'Data_Pull', 'Calc', 'Lists', 'Build info')
for ws_ in wbp.worksheets:
    if ws_.title in TECH:
        if ws_.sheet_state == 'visible': res[13].append((ws_.title, 'technical sheet visible'))
        continue
    if ws_.sheet_state != 'visible': continue
    ps = ws_.page_setup
    # OOXML default of fitToWidth / fitToHeight is 1 when the attribute is absent (MS Excel omits fitToWidth="1" on save)
    if str(ps.paperSize) != '9' or not ws_.sheet_properties.pageSetUpPr.fitToPage or int(ps.fitToWidth if ps.fitToWidth is not None else 1) != 1 or int(ps.fitToHeight if ps.fitToHeight is not None else 1) != 0:
        res[13].append((ws_.title, 'not A4 / fit to width', ps.paperSize, ps.fitToWidth, ps.fitToHeight))
    if ws_.title in DAYS:
        if ps.orientation != 'landscape': res[13].append((ws_.title, 'day sheet not landscape'))
        if not ws_.print_title_rows: res[13].append((ws_.title, 'title rows not repeated'))
        nb = len(ws_.row_breaks.brk); nm = len({r[1] for r in V[ws_.title]['bodor']})
        if nb < nm: res[13].append((ws_.title, 'page breaks', nb, 'machines + profiles', nm))
        if max(len(r) for r in rows(wb[ws_.title])) > 11 and any(c is not None for r in rows(wb[ws_.title])[5:] for c in r[11:]): res[13].append((ws_.title, 'cells right of column K'))
pdfd = os.path.join(tmp, 'pdf'); os.makedirs(pdfd, exist_ok=True)
for f_ in glob.glob(pdfd + '/*.pdf'): os.remove(f_)
_CK.lap('print checks')
office.to_pdf(XL, pdfd)
_CK.lap('PDF')
pdfs = glob.glob(pdfd + '/*.pdf')
if not pdfs: res[13].append(('PDF export failed',))
else:
    try:
        from pypdf import PdfReader; npg = len(PdfReader(pdfs[0]).pages)
    except Exception as e_: npg = f'? ({e_})'
    info.append((f'Print preview: LibreOffice PDF export OK, {npg} pages ({os.path.basename(pdfs[0])})', ''))
NAMES = {1: 'Every row = named BOM part (no Rest/Other/unlisted/"not shown"; no duplicate or raw names)', 2: 'Every row has sheets / qty > 0 (a pull-ahead row may carry 0 sheets: it rides on sheets already issued, ADR 0047)', 3: 'Every row has thk, material, size, machine (active in Plant setup, cutting that thickness); the sheet fits the part', 4: 'Qty = units x qty per unit per part per day after pulls (pull rows: units 0, qty = pulled pcs; source rows: qty - pulled pcs); same qty/unit every day', 5: 'Subtotal = sum of rows; issue = ceil(subtotal) per block (All view); totals = sum; rows and blocks >= net part area (pull-ahead rows: block only, ADR 0047)', 6: 'Unit cards = day tables = schedule; total = schedule units; day sets = schedule; units per assembly <= day limit (D074); Bodor hours = information (Capacity tab); tank + top cover of a unit on the same day (D074)', 7: 'Every model complete in master, or flagged with its gap count', 8: 'Excel views = plan data for All and for every BOM in the drop-down', 9: 'Piece by piece: per part per day cut - pulled in + pulled out = demand (units x qty/unit), week total = demand, nested pieces = planned pieces; pulls only from later days of the week (NR18, D049) into drawn sheets of the same material + thk (D045, any sheet size #432), sheets to issue not raised by pulls', 10: 'Same inputs = same plan (re-run fingerprint identical)', 11: ('' if NEST else 'N/A in this plan (no nesting, Beda 02-12) - ') + 'Nest drawing: every piece inside the sheet, no overlap (gap kept), placed size = part size; issued sheets >= drawn sheets per block; a raised block = its drawn sheets; remnants: whole sheets = issued - drawn, offcuts inside the sheet and clear of parts (D040)', 12: 'Plan = full BOM cut-part list of the library (every Bodor + profile part of every scheduled unit, qty/unit x units)', 13: 'Print-ready (D050): A4 + fit to width on every visible sheet; day sheets landscape, title rows on every page, a page per machine, nothing right of column K; technical sheets hidden; PDF export works'}
_drawn, _undrawn = parts_source.own('projects.json'), parts_source.own('undrawn.json')
if _drawn:                                          # T022: a plan with confirmed projects says where each model's sheet parts come from
    _ms = sorted(set(L.model) | set(PR.model) | set(FN.model))
    info.append(('Sheet parts from the project drawing: ' + (', '.join(f'{m} (version {_drawn[m]})' for m in _ms if m in _drawn) or 'none') + ' | from the old data: ' + (', '.join(m for m in _ms if m not in _drawn) or 'none'), ''))
    info += [(f'{m} {g}: its sheet parts are not in the drawing, so they are not in this plan', '') for m in _ms for g in _undrawn.get(m, ())]
ok = True
for k, v in res.items():
    print(f'{k}. {"PASS" if not v else "FAIL"}  {NAMES[k]}' + (f'  ({len(v)})' if v else ''))
    for e in v[:10] + warn.get(k, []): print('     ', e)
    ok &= not v
for t, x in info:
    print('INFO', t)
    for e in (x if isinstance(x, list) else []): print('     ', e)
for d in DAYS: print(d, V[d]['itot'][5], 'sheets issued |', len(V[d]['bodor']), 'Bodor rows |', round(sum(r[12] for r in V[d]['bodor']), 2), 'net sheets on rows')
_CK.lap('verdict')
print('RELEASE', 'OK' if ok else 'BLOCKED')
sys.exit(0 if ok else 1)
