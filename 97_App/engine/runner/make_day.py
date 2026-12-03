# One-day copy of a delivered plan Excel (Beda 02-12 10:34: "send me tomorrow's sheet only").
# Keeps Summary, Units Summary, the chosen day sheet, its nesting tabs and the hidden data sheets; removes the other day
# sheets, their nesting tabs and their rows on the Nesting index / Remnants sheets. Excel (COM) does the edit and recalculates.
# Usage: python make_day.py <full plan.xlsx> <day sheet name, e.g. "03-Dec Thu"> <output.xlsx>
import os, sys, shutil, json
import win32com.client as wc
src, day, out = os.path.abspath(sys.argv[1]), sys.argv[2], os.path.abspath(sys.argv[3])
pre = day[:3]                                    # nesting tab names start with the day's first 3 characters
shutil.copy(src, out)
xl = wc.DispatchEx('Excel.Application'); xl.Visible = False; xl.DisplayAlerts = False
try:
    wb = xl.Workbooks.Open(out)
    names = [s.Name for s in wb.Worksheets]
    days = [n for n in names if len(n) == 10 and n[2] == '-' and n[6] == ' ']          # day sheets 'dd-Mon Ddd'
    tabs = [n for n in names if len(n) > 4 and n[2] == '-' and n[3] == ' ' and n[4] == 'N']  # nest tabs 'dd- Nnn ...'
    for n in days:
        if n != day: wb.Worksheets(n).Delete()
    for n in tabs:
        if not n.startswith(pre): wb.Worksheets(n).Delete()
    lab = day.split()[1] + ' ' + day.split()[0] + '-2026'
    for sh, col in (('Nesting', 1), ('Remnants', 2)):
        if sh not in names: continue
        ws = wb.Worksheets(sh); last = ws.UsedRange.Rows.Count + ws.UsedRange.Row
        for r in range(last, 4, -1):
            v = ws.Cells(r, col).Value
            if isinstance(v, str) and v.endswith('-2026') and v != lab: ws.Rows(r).Delete()
    xl.CalculateFull(); wb.Save(); wb.Close(SaveChanges=False)
finally:
    xl.Quit()
print('saved', out)
