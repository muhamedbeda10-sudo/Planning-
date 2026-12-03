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
    start a normal minimized Excel ('excel /x', our own: closed when the build ends) and try once more."""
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
            if k == 0:
                t0 = time.time()
                if not _start_helper(): time.sleep(max(0, 5 - (time.time() - t0)))    # it waits for the Excel it starts
    raise ExcelStartError(EXCEL_HELP.format(err=err)) from err


# The normal Excel window that makes DispatchEx work on Click-to-Run. Under the app (OFFICE_PIDFILE set) it is recorded in
# <OFFICE_PIDFILE>.helper: the engine processes of a build share ONE and the APP closes it when the build ends (end_helpers;
# laptop 03-12: closed by each engine process at its exit it was still open after the build). Run by hand: this process
# keeps it in _helper and closes it at exit. It is a normal Excel window: only ever asked to close, never killed, and only
# the Excel we started is recorded, never one the user opened.
_helper = []          # [(process id, start time)]
HELPER_WAIT = 8       # seconds a just started Excel needs before DispatchEx works
HELPER_TRIES = 3      # starts of the helper: the first Excel start after a long idle ends by itself (laptop 03-12)
HELPER_RETRY_WAIT = 10    # seconds before the next start
TURN_WAIT = HELPER_TRIES * (HELPER_WAIT + HELPER_RETRY_WAIT)     # seconds another process' start of the helper is waited for
MARK_MAX = 300        # seconds a 'starting' marker counts at most (a start takes far less)
CLOSE_WAIT = 2        # seconds an Excel asked to close gets before it counts as still open
_NO_WINDOW = getattr(subprocess, 'CREATE_NO_WINDOW', 0)


def _helper_file(pidfile=None):
    f = pidfile or os.environ.get('OFFICE_PIDFILE')
    return f + '.helper' if f else None


def _excel_pids():
    """ids of the EXCEL.EXE processes running now (Windows); None when they cannot be listed"""
    try:
        r = subprocess.run(['tasklist', '/FI', 'IMAGENAME eq EXCEL.EXE', '/FO', 'CSV', '/NH'], capture_output=True, text=True,
                           timeout=30, creationflags=_NO_WINDOW)
        cells = [line.split('","') for line in r.stdout.splitlines()]
        return {int(c[1]) for c in cells if len(c) > 1 and c[1].isdigit()}
    except Exception:
        return None


def _live(path):
    """the windows listed in a helper file that still run (same id + start time): [(process id, start time)]"""
    out = []
    if not path or not os.path.exists(path): return out
    for line in open(path, encoding='utf-8').read().splitlines():
        p = line.split('\t')
        if len(p) == 2 and p[0].isdigit() and _start_time(int(p[0])) == p[1]: out.append((int(p[0]), p[1]))
    return out


def helpers(pidfile=None):
    """the helper windows engine processes may count on"""
    return _live(_helper_file(pidfile))


def _write(path, windows, mode):
    with open(path, mode, encoding='utf-8') as fh: fh.writelines(f'{p}\t{t}\n' for p, t in windows)


def _keep(windows, pidfile=None):
    f = _helper_file(pidfile)
    if not f: _helper.extend(windows)
    elif windows: _write(f, windows, 'a')


def _settled(windows):
    """a helper another process started gets the rest of its HELPER_WAIT; -> one of them still runs"""
    age = [time.time() - b.timestamp() for b in (_born(p) for p, _ in windows) if b is not None]
    if age and min(age) < HELPER_WAIT: time.sleep(min(HELPER_WAIT, HELPER_WAIT - min(age)))
    return any(_start_time(p) == t for p, t in windows)


def _held(mark):
    """the ids of the live processes a 'starting' marker belongs to; none when it is older than a start can take"""
    try:
        return [p for p, _ in _live(mark)] if time.time() - os.path.getmtime(mark) <= MARK_MAX else []
    except OSError:
        return []


def _take_turn(f):
    """<helper file>.starting: ONE process starts the helper at a time (the app's warm-up, the engine processes of a build),
    so a start that is being repeated is not doubled by another process. Waits while a live process holds the marker
    (TURN_WAIT at most); the marker of a process that is gone is taken away by one process only (renamed first).
    -> the marker's path when it is this process' turn (_release it after), else None"""
    mark = f + '.starting'
    for _ in range(TURN_WAIT // 2 + 1):
        try:
            _write(mark, [(os.getpid(), _start_time(os.getpid()))], 'x'); return mark
        except FileExistsError: pass
        except OSError: return None
        try:
            if _held(mark) or time.time() - os.path.getmtime(mark) <= 5: time.sleep(2); continue     # held, or just being written
            old = f'{mark}.{os.getpid()}'; os.replace(mark, old)
            if _held(old): os.rename(old, mark)          # a new one after all (another process took the old one first): back
            else: os.remove(old)
        except OSError: pass                             # gone or taken meanwhile: try again
    return None


def _release(mark):
    """remove this process' marker (tried again while another process is reading it: Windows refuses that)"""
    for _ in range(5):
        try:
            if os.getpid() in _held(mark): os.remove(mark)
            return
        except OSError: time.sleep(0.2)


def _start_helper(pidfile=None, warm=False):
    """start 'excel /x' minimized and wait until it is up (Windows); -> True when this call started one (False: one runs
    already, or it cannot start). Recorded at once, so a second engine process does not start its own, and nothing is
    started where the processes cannot be followed (it could not be closed again).
    Click-to-Run may hand the window over to another EXCEL.EXE and end the one we started: then, and only then, the
    Excel processes that appeared after our start are recorded instead (never one that ran before, never when the list
    could not be read).
    The first Excel start after a long idle ends by itself within seconds (laptop 03-12: the build then failed after
    118 s): when neither our Excel nor a new one runs after the wait, it is started again, HELPER_TRIES starts in all.
    warm = the app's warm-up: ONE start (its job is to spend the start that ends by itself) and no hand-over recorded
    (the user may have opened an Excel meanwhile)."""
    if os.name != 'nt' or _helper or _start_time(os.getpid()) is None: return False
    if _settled(helpers(pidfile)): return False              # one runs already
    f = _helper_file(pidfile); mark = _take_turn(f) if f else None
    if f and not mark: return False                          # another process is still starting it
    try:
        if _settled(helpers(pidfile)): return False          # started while this process waited for its turn
        return _start(pidfile, adopt=not warm, tries=1 if warm else HELPER_TRIES)
    finally:
        if mark: _release(mark)


def _start(pidfile, adopt, tries):
    before, t0 = _excel_pids(), time.time()

    def handed_over(now):
        new = [(p, _born(p)) for p in sorted((now or set()) - before)]
        new = [(p, str(b)) for p, b in new if b is not None and b.timestamp() >= t0 - 1]
        if adopt: _keep(new, pidfile)
        return bool(new)
    for k in range(tries):
        if k:
            time.sleep(HELPER_RETRY_WAIT)
            if handed_over(_excel_pids()): return True       # a hand-over slower than the wait
        try:
            r = subprocess.run(['powershell', '-NoProfile', '-Command',
                                "(Start-Process excel -ArgumentList '/x' -WindowStyle Minimized -PassThru).Id"],
                               capture_output=True, text=True, timeout=60, creationflags=_NO_WINDOW)
            pid = int(r.stdout.strip())
        except Exception:
            return False
        born = _start_time(pid)
        if born: _keep([(pid, born)], pidfile)
        time.sleep(HELPER_WAIT)
        if before is None or _start_time(pid) is not None: return True      # it runs (or the list cannot tell: one start)
        now = _excel_pids()
        if now is None or pid in now or handed_over(now): return True
    return False


def warm(pidfile):
    """the app, when it starts: start the helper Excel once, so the Excel start that ends by itself after a long idle is
    spent here and not in the first build. The app closes it like any helper (end_helpers); a build that starts
    meanwhile finds it recorded and uses it. -> True when it started and stayed"""
    return backend() == 'excel' and _start_helper(pidfile, warm=True)


def _close(windows):
    """ask each Excel to close if it is still that process (same id + start time). A polite close, no force: an Excel
    the user opened a workbook in asks to save, it is not killed. -> how many were asked"""
    n = 0
    for pid, born in windows:
        if _start_time(pid) == born:
            subprocess.run(['taskkill', '/PID', str(pid)], capture_output=True, creationflags=_NO_WINDOW); n += 1
    return n


def _end_helper():
    _close(_helper); _helper.clear()


def end_helpers(pidfile):
    """the app, when nothing of its own needs Excel: ask the recorded helper windows to close. Not while an engine process
    that used Excel still runs (an orphan build of a closed app window still counts on it). A window that stays open (it
    asks to save) moves to <helper file>.closing: no build counts on it any more, and it is asked again next time.
    Not while another process is starting the helper.
    -> how many were asked"""
    f = _helper_file(pidfile); closing = f + '.closing'
    files = [x for x in (f, closing) if os.path.exists(x)]
    if not files or any(p != os.getpid() for p in _held(f + '.starting')): return 0     # nothing, or being started now
    if any(_start_time(owner) == owner_born for _, _, _, owner, owner_born in _records(pidfile)): return 0
    windows = helpers(pidfile) + _live(closing)
    for x in files: os.remove(x)        # first: no engine process counts on a window that is closing
    n = _close(windows)
    if n: time.sleep(CLOSE_WAIT)
    left = [(p, t) for p, t in windows if _start_time(p) == t]
    if left: _write(closing, left, 'w')
    return n


# A build that is cut off must not leave a hidden EXCEL.EXE behind (PC 03-12): every Excel this process starts is quit at
# exit (an error, Ctrl+C), and its process id + start time go to OFFICE_PIDFILE (the app sets it), so the next build ends
# the ones a hard kill left (reap). Only a process with the same id AND start time is ended: never the user's own Excel.
_opened = []


@atexit.register
def _quit_all():
    for xl in list(_opened):
        try: quit_excel(xl)
        except Exception: pass
    _end_helper()                 # a run by hand: kept until now, every later Excel start of this process needs it too


def _open_process(pid, terminate=False):
    """-> (handle, creation time) of a live process (Windows), else (None, None). The caller closes the handle."""
    try:
        import win32api, win32con, win32process
        h = win32api.OpenProcess(win32con.PROCESS_QUERY_INFORMATION | (win32con.PROCESS_TERMINATE if terminate else 0), False, pid)
        return h, win32process.GetProcessTimes(h)['CreationTime']
    except Exception:
        return None, None


def _born(pid):
    h, t = _open_process(pid)
    if h is not None: h.Close()
    return t


def _start_time(pid):
    """the start time of a live process as text (what the id files hold), None when it is gone"""
    t = _born(pid)
    return None if t is None else str(t)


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


def _records(pidfile):
    """the lines of the Excel id file: [(line, Excel id, its start time, owner engine process id, its start time)]"""
    out = []
    if not pidfile or not os.path.exists(pidfile): return out
    for line in open(pidfile, encoding='utf-8').read().splitlines():
        parts = line.split('\t')
        if len(parts) != 4: continue
        try:
            out.append((line, int(parts[0]), parts[1], int(parts[2]), parts[3]))
        except ValueError:
            continue
    return out


def reap(pidfile):
    """end the Excel processes a killed build left: same id + start time as recorded, and the engine process that started
    it is gone (an orphan build of a closed app window may still be using it). -> how many; the ended ones leave the file."""
    if not os.path.exists(pidfile): return 0
    n, keep = 0, []
    for line, pid, born, owner, owner_born in _records(pidfile):
        if _start_time(owner) == owner_born: keep.append(line); continue    # its build still runs (an orphan of a closed app window)
        h, now = _open_process(pid, terminate=True)
        try:
            if now is not None and str(now) == born:                # same process (not gone, id not reused)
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
