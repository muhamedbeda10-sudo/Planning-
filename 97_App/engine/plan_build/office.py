# D059 office back-end: recalculate an .xlsx (formula values cached) and print it to PDF.
# LibreOffice (soffice) if present, else Microsoft Excel through COM (Windows, pywin32). Beda 02-12: his PC uses Excel.
import os, shutil, subprocess


def soffice():
    for c in (os.environ.get('SOFFICE'), shutil.which('soffice'), shutil.which('soffice.exe'),
              r'C:\Program Files\LibreOffice\program\soffice.exe', r'C:\Program Files (x86)\LibreOffice\program\soffice.exe',
              '/Applications/LibreOffice.app/Contents/MacOS/soffice'):          # D078 macOS
        if c and os.path.exists(c): return c
    return None


def backend():
    if os.environ.get('OFFICE', '').lower() == 'excel': return 'excel'
    return 'soffice' if soffice() else 'excel'


def _excel():
    import win32com.client as wc
    xl = wc.DispatchEx('Excel.Application'); xl.Visible = False; xl.DisplayAlerts = False
    return xl


def recalc(files, outdir):
    """files -> outdir/<same name>.xlsx with every formula value calculated and stored."""
    os.makedirs(outdir, exist_ok=True)
    if backend() == 'soffice':
        subprocess.run([soffice(), '--headless', '--calc', '--convert-to', 'xlsx:Calc MS Excel 2007 XML', '--outdir', outdir] + list(files),
                       capture_output=True, timeout=1800)
        return
    xl = _excel()
    try:
        for f in files:
            wb = xl.Workbooks.Open(os.path.abspath(f), UpdateLinks=0, ReadOnly=True)
            xl.CalculateFull()
            dst = os.path.abspath(os.path.join(outdir, os.path.basename(f)))
            if os.path.exists(dst): os.remove(dst)
            wb.SaveAs(dst, FileFormat=51); wb.Close(SaveChanges=False)
    finally:
        xl.Quit()


def to_pdf(f, outdir):
    os.makedirs(outdir, exist_ok=True)
    if backend() == 'soffice':
        subprocess.run([soffice(), '--headless', '--convert-to', 'pdf', '--outdir', outdir, f], capture_output=True, timeout=900)
        return
    xl = _excel()
    try:
        wb = xl.Workbooks.Open(os.path.abspath(f), UpdateLinks=0, ReadOnly=True)
        dst = os.path.abspath(os.path.join(outdir, os.path.splitext(os.path.basename(f))[0] + '.pdf'))
        wb.ExportAsFixedFormat(0, dst)          # 0 = PDF, visible sheets, their own print settings
        wb.Close(SaveChanges=False)
    finally:
        xl.Quit()
