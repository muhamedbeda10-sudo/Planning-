# The "Finished today" table beside every day's "Sheets to issue" table (Beda 02-12 10:34 / 10:46): per model the day's
# complete sets (Data_Sets) and complete assemblies (Data_Units), formulas that follow the BOM filter, inside A:K (D050).
# build_xlsx3.py calls add() before it saves the workbook (was runner/nonest.py's save hook, #644).


def add(wb, S):
    """Beda 02-12 10:34: beside the 'Sheets to issue' table of every day, a summary per model of what that day finishes:
    complete sets (Data_Sets) and, Beda 02-12 10:46, complete assemblies per model (TN / CB / TC / CF units of the day,
    Data_Units) instead of Bodor pieces. Stays inside columns A:K (D050). Formulas follow the BOM filter."""
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
    if 'Data_Bodor' not in wb.sheetnames: return
    DB, DS = wb['Data_Bodor'], wb['Data_Sets']
    nB, nS = DB.max_row, DS.max_row
    hb = [c.value for c in DB[1]]; hs = [c.value for c in DS[1]]
    from openpyxl.utils import get_column_letter as CLm
    cB = {k: CLm(hb.index(k) + 1) for k in ('Day', 'Model (BOM)', 'Qty (pcs)', 'Show')}
    cS = {k: CLm(hs.index(k) + 1) for k in ('Day', 'Model (BOM)', 'Sets', 'Show')}
    DU = wb['Data_Units']; nU = DU.max_row; hu = [c.value for c in DU[1]]
    cU = {k: CLm(hu.index(k) + 1) for k in ('Day', 'Model (BOM)', 'Assy', 'Units', 'Show')}
    ASSY = {'TN': 'Tank', 'CB': 'Cable box', 'TC': 'Top cover', 'CF': 'Core frame'}   # tx_assemblies.csv names; Beda's order
    sets = {}
    for r in DS.iter_rows(min_row=2, values_only=True): sets[(r[0], r[1])] = sets.get((r[0], r[1]), 0) + (r[2] or 0)
    pcs = {}
    for r in DB.iter_rows(min_row=2, values_only=True): pcs[(r[hb.index('Day')], r[hb.index('Model (BOM)')])] = pcs.get((r[hb.index('Day')], r[hb.index('Model (BOM)')]), 0) + (r[hb.index('Qty (pcs)')] or 0)
    thin = Side(style='thin', color='BFBFBF'); BOX = Border(left=thin, right=thin, top=thin, bottom=thin)
    HF = Font(name='Arial', bold=True, color='FFFFFF', size=10); HDR = PatternFill('solid', fgColor='1F3864'); TOT = PatternFill('solid', fgColor='FFF2CC')
    for d in S:
        if d not in wb.sheetnames: continue
        w = wb[d]
        hr = next(r for r in range(1, 40) if w.cell(r, 2).value == 'Machine')          # header row of the issue table
        tr = next(r for r in range(hr + 1, hr + 200) if w.cell(r, 2).value == 'Total')
        models = sorted({m for (dd, m) in pcs if dd == d} | {m for (dd, m) in sets if dd == d}, key=lambda m: (-sets.get((d, m), 0), m))
        if len(models) > tr - hr: models = models[:tr - hr]      # never write into the Bodor section below (all models fit in practice)
        w.column_dimensions['I'].width = 13
        w.cell(hr - 1, 9, 'Finished today').font = Font(name='Arial', bold=True, size=11)
        w.cell(hr - 1, 11, 'TN tank · CB cable box · TC top cover · CF core frame').font = Font(name='Arial', italic=True, size=8)
        for j, t in enumerate(['Model (BOM)', 'Complete sets', 'Complete assemblies (units)'], 9):
            c = w.cell(hr, j, t); c.font = HF; c.fill = HDR; c.border = BOX; c.alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)

        def units(a, mref):
            """Complete assemblies a of the day (Data_Units, BOM filter); mref = model cell, None = all models."""
            m_ = f',Data_Units!${cU["Model (BOM)"]}$2:${cU["Model (BOM)"]}${nU},{mref}' if mref else ''
            return (f'SUMIFS(Data_Units!${cU["Units"]}$2:${cU["Units"]}${nU},Data_Units!${cU["Day"]}$2:${cU["Day"]}${nU},"{d}"{m_},'
                    f'Data_Units!${cU["Assy"]}$2:${cU["Assy"]}${nU},"{a}",Data_Units!${cU["Show"]}$2:${cU["Show"]}${nU},1)')

        def text(mref):      # Beda 02-12 10:46: how many tanks, cable boxes, ... come out complete (only assemblies > 0)
            return '=MID(' + '&'.join(f'IF({units(a, mref)}>0,"  ·  {a} "&{units(a, mref)},"")' for a in ASSY) + ',6,200)'
        r = hr + 1
        for m in models:
            w.cell(r, 9, m)
            w.cell(r, 10, f'=SUMIFS(Data_Sets!${cS["Sets"]}$2:${cS["Sets"]}${nS},Data_Sets!${cS["Day"]}$2:${cS["Day"]}${nS},"{d}",Data_Sets!${cS["Model (BOM)"]}$2:${cS["Model (BOM)"]}${nS},I{r},Data_Sets!${cS["Show"]}$2:${cS["Show"]}${nS},1)')
            w.cell(r, 11, text(f'I{r}'))
            for j in (9, 10, 11):
                c = w.cell(r, j); c.border = BOX; c.font = Font(name='Arial', size=10); c.alignment = Alignment(horizontal='center', vertical='center')
                if j == 10: c.number_format = '0;-0;"-"'
            r += 1
        w.cell(r, 9, 'Total'); w.cell(r, 10, f'=SUM(J{hr + 1}:J{r - 1})'); w.cell(r, 11, text(None))
        for j in (9, 10, 11):
            c = w.cell(r, j); c.border = BOX; c.fill = TOT; c.font = Font(name='Arial', bold=True, size=10); c.alignment = Alignment(horizontal='center')
            if j == 10: c.number_format = '0'
