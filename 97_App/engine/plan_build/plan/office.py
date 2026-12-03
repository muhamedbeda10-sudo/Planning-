# D059 office back-end: recalculate an .xlsx (formula values cached) and print it to PDF.
# LibreOffice (soffice) if present, else Microsoft Excel through COM (Windows, pywin32). Beda 02-12: his PC uses Excel.
import atexit, os, shutil, subprocess, time


def soffice():
    for c in (os.environ.get('SOFFICE'), shutil.which('soffice'), shutil.which('soffice.exe'),
              r'C:\Program Files\LibreOffice\program\soffice.exe', r'C:\Program Files (x86)\LibreOffice\program\soffice.exe',
              '/Applications/LibreOffice.app/Contents/MacOS/soffice'):          # D078 macOS
        if c and os.path.exists(c): return c
    return None


_excel_down = False   # Excel failed to start in this process and LibreOffice took over: the rest of the run stays there


def backend():
    """'soffice' or 'excel'. OFFICE=excel is a preference: when Excel cannot start and LibreOffice is there, LibreOffice
    does the work (laptop test 03-12) and this then says so, so reports name the back end that was really used."""
    if _excel_down: return 'soffice'
    if os.environ.get('OFFICE', '').lower() == 'excel': return 'excel'
    return 'soffice' if soffice() else 'excel'


EXCEL_HELP = ('Microsoft Excel could not start ({err}). Open Excel once and close it (it may be waiting on a first-start or '
              'recovery window, or a stopped build left it half open: end EXCEL.EXE in Task Manager), then build again. '
              'Installing LibreOffice also works: the plan then uses it instead.')
NO_EXCEL = ('Neither LibreOffice nor Microsoft Excel is installed ({err}): install LibreOffice (free) and build again.')
_NOT_INSTALLED = -2147221005     # CO_E_CLASSSTRING: no Excel at all -> no retry, other advice; any other error gets one retry


class ExcelStartError(RuntimeError):
    pass


def _hresult(e):
    return e.args[0] if e.args and isinstance(e.args[0], int) else None


def excel():
    """Excel through COM (every Excel start goes through here). When it does not start: Microsoft 365 Click-to-Run does not
    register with DCOM in /automation mode (DCOM 10010, laptop 03-12) and a killed build can leave Excel half open, so
    start a normal minimized Excel ('excel /x', our own: closed when this process ends) and try once more."""
    try:
        import win32com.client as wc
    except ImportError as e:
        raise ExcelStartError(NO_EXCEL.format(err=e)) from e
    err = None
    for k in range(2):
        xl = None
        try:
            xl = wc.DispatchEx('Excel.Application'); xl.Visible = False; xl.DisplayAlerts = False
            _opened.append(xl); _record(xl)
            return xl
        except Exception as e:          # pywintypes.com_error
            err = e
            if xl is not None:          # started but busy: do not leave a hidden EXCEL.EXE behind
                try: quit_excel(xl)
                except Exception: pass
            if _hresult(e) == _NOT_INSTALLED: raise ExcelStartError(NO_EXCEL.format(err=e)) from e
            if k == 0: time.sleep(8 if _start_helper() else 5)
    raise ExcelStartError(EXCEL_HELP.format(err=err)) from err


_helper = []          # the normal Excel we started so DispatchEx works (Click-to-Run): (process id, start time)


def _start_helper():
    """start 'excel /x' minimized (Windows); -> True when it runs. Not in the reap file: it is a normal Excel window
    the user may open a workbook in, so only this process closes it (at exit), never a later build."""
    if _helper or os.name != 'nt': return bool(_helper)
    try:
        r = subprocess.run(['powershell', '-NoProfile', '-Command',
                            "(Start-Process excel -ArgumentList '/x' -WindowStyle Minimized -PassThru).Id"],
                           capture_output=True, text=True, timeout=60, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        pid = int(r.stdout.strip())
    except Exception:
        return False
    _helper.append((pid, _start_time(pid)))
    return True


def _end_helper():
    """close the Excel we started, if it is still that process (same id + start time); a polite close, no force: an
    Excel the user opened a workbook in asks to save, it is not killed"""
    while _helper:
        pid, born = _helper.pop()
        if born and _start_time(pid) == born:
            subprocess.run(['taskkill', '/PID', str(pid)], capture_output=True)


# A build that is cut off must not leave a hidden EXCEL.EXE behind (PC 03-12): every Excel this process starts is quit at
# exit (an error, Ctrl+C), and its process id + start time go to OFFICE_PIDFILE (the app sets it), so the next build ends
# the ones a hard kill left (reap). Only a process with the same id AND start time is ended: never the user's own Excel.
_opened = []


@atexit.register
def _quit_all():
    for xl in list(_opened):
        try: quit_excel(xl)
        except Exception: pass
    _end_helper()                 # kept for the whole run: every later Excel start of this process needs it too


def _open_process(pid, terminate=False):
    """-> (handle, creation time) of a live process (Windows), else (None, None). The caller closes the handle."""
    try:
        import win32api, win32con, win32process
        h = win32api.OpenProcess(win32con.PROCESS_QUERY_INFORMATION | (win32con.PROCESS_TERMINATE if terminate else 0), False, pid)
        return h, str(win32process.GetProcessTimes(h)['CreationTime'])
    except Exception:
        return None, None


def _start_time(pid):
    h, t = _open_process(pid)
    if h is not None: h.Close()
    return t


def _record(xl):
    """OFFICE_PIDFILE line: Excel id, its start time, and this engine process' id + start time (the owner)"""
    f = os.environ.get('OFFICE_PIDFILE')
    if not f: return
    try:
        import win32process
        pid = win32process.GetWindowThreadProcessId(xl.Hwnd)[1]
        born, me = _start_time(pid), os.getpid()
        if born:
            with open(f, 'a', encoding='utf-8') as fh: fh.write(f'{pid}\t{born}\t{me}\t{_start_time(me)}\n')
    except Exception:
        pass


def quit_excel(xl):
    try: xl.Quit()
    finally:
        if xl in _opened: _opened.remove(xl)


def reap(pidfile):
    """end the Excel processes a killed build left: same id + start time as recorded, and the engine process that started
    it is gone (an orphan build of a closed app window may still be using it). -> how many; the ended ones leave the file."""
    if not os.path.exists(pidfile): return 0
    n, keep = 0, []
    for line in open(pidfile, encoding='utf-8').read().splitlines():
        parts = line.split('\t')
        if len(parts) != 4: continue
        try:
            pid, born, owner, owner_born = int(parts[0]), parts[1], int(parts[2]), parts[3]
        except ValueError:
            continue
        if _start_time(owner) == owner_born: keep.append(line); continue    # its build still runs (an orphan of a closed app window)
        h, now = _open_process(pid, terminate=True)
        try:
            if now == born:                                         # same process (not gone, id not reused)
                import win32api; win32api.TerminateProcess(h, 1); n += 1
        except Exception:
            keep.append(line)
        finally:
            if h is not None: h.Close()
    if keep:
        with open(pidfile, 'w', encoding='utf-8') as fh: fh.write('\n'.join(keep) + '\n')
    else:
        os.remove(pidfile)
    return n


def _out(f, outdir, ext):
    return os.path.join(outdir, os.path.splitext(os.path.basename(f))[0] + ext)


def _soffice(args, outs, timeout):
    """run LibreOffice; a failed conversion is an error, never a silently missing or stale file"""
    ins = {os.path.abspath(a) for a in args}
    for o in outs:
        if os.path.abspath(o) not in ins and os.path.exists(o): os.remove(o)     # never the input itself
    r = subprocess.run([soffice(), '--headless'] + args, capture_output=True, timeout=timeout)
    miss = [o for o in outs if not os.path.exists(o)]
    if r.returncode or miss:
        tail = (r.stderr or r.stdout or b'').decode('utf-8', 'replace').strip()[-400:]
        raise RuntimeError(f'LibreOffice failed (exit {r.returncode}, missing {", ".join(map(os.path.basename, miss)) or "-"}): {tail}')


def _soffice_recalc(files, outdir):
    _soffice(['--calc', '--convert-to', 'xlsx:Calc MS Excel 2007 XML', '--outdir', outdir] + list(files),
             [_out(f, outdir, '.xlsx') for f in files], 1800)


def _soffice_pdf(f, outdir):
    _soffice(['--convert-to', 'pdf', '--outdir', outdir, f], [_out(f, outdir, '.pdf')], 900)


def _excel_or_soffice():
    """Excel, or None when LibreOffice should do it (chosen, or Excel cannot start and LibreOffice is there)."""
    if backend() == 'soffice': return None
    global _excel_down
    try:
        return excel()
    except ExcelStartError:
        if not soffice(): raise
        _excel_down = True
        print('Excel could not start: using LibreOffice instead')
        return None


def recalc(files, outdir):
    """files -> outdir/<same name>.xlsx with every formula value calculated and stored."""
    os.makedirs(outdir, exist_ok=True)
    xl = _excel_or_soffice()
    if xl is None:
        return _soffice_recalc(files, outdir)
    try:
        for f in files:
            wb = xl.Workbooks.Open(os.path.abspath(f), UpdateLinks=0, ReadOnly=True)
            xl.CalculateFull()
            dst = os.path.abspath(os.path.join(outdir, os.path.basename(f)))
            if os.path.exists(dst): os.remove(dst)
            wb.SaveAs(dst, FileFormat=51); wb.Close(SaveChanges=False)
    finally:
        quit_excel(xl)


def to_pdf(f, outdir):
    os.makedirs(outdir, exist_ok=True)
    xl = _excel_or_soffice()
    if xl is None:
        return _soffice_pdf(f, outdir)
    try:
        wb = xl.Workbooks.Open(os.path.abspath(f), UpdateLinks=0, ReadOnly=True)
        dst = os.path.abspath(_out(f, outdir, '.pdf'))
        wb.ExportAsFixedFormat(0, dst)          # 0 = PDF, visible sheets, their own print settings
        wb.Close(SaveChanges=False)
    finally:
        quit_excel(xl)
