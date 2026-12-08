# D059 office back-end: recalculate an .xlsx (formula values cached) and print it to PDF.
# LibreOffice (soffice) if present, else Microsoft Excel through COM (Windows, pywin32). Beda 02-12: his PC uses Excel.
import atexit, contextlib, hashlib, os, pathlib, re, shutil, subprocess, tempfile, time, zipfile
import xml.etree.ElementTree as ET
from xml.sax.saxutils import escape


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
EXCEL_ENDS = ('Microsoft Excel ends by itself seconds after it starts ({n} starts in a row; {err}). Office does that while '
              'an update waits to be applied: open Excel by hand and let it finish updating (or restart the PC), then build '
              'again. Installing LibreOffice also works: the plan then uses it instead.')
NO_EXCEL = ('Neither LibreOffice nor Microsoft Excel is installed ({err}): install LibreOffice (free) and build again.')
_NOT_INSTALLED = -2147221005     # CO_E_CLASSSTRING: no Excel at all -> no retry, other advice; any other error gets one retry


class ExcelStartError(RuntimeError):
    pass


def _hresult(e):
    return e.args[0] if e.args and isinstance(e.args[0], int) else None


def excel():
    """Excel through COM (every Excel start goes through here). When it does not start: Microsoft 365 Click-to-Run does not
    register with DCOM in /automation mode (DCOM 10010, laptop 03-12) and a killed build can leave Excel half open, so
    start a normal minimized Excel ('excel /x', our own: closed when the build ends) and try once more. When every
    start of that Excel ended by itself (an Office update waiting to be applied) there is nothing to try again: the
    error says so at once, and the caller lets LibreOffice do the work when it is there."""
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
                if _start_helper(): continue                 # it waited for the Excel it started
                if _ended: break                             # every start ended by itself: nothing a second try could reach
                time.sleep(max(0, 5 - (time.time() - t0)))
    raise ExcelStartError((EXCEL_ENDS if _ended else EXCEL_HELP).format(n=_ended, err=err)) from err


# The normal Excel window that makes DispatchEx work on Click-to-Run. Under the app (OFFICE_PIDFILE set) it is recorded in
# <OFFICE_PIDFILE>.helper: the engine processes of a build share ONE and the APP closes it when the build ends (end_helpers;
# laptop 03-12: closed by each engine process at its exit it was still open after the build). Run by hand: this process
# keeps it in _helper and closes it at exit. It is a normal Excel window: only ever asked to close, never killed, and only
# the Excel we started is recorded, never one the user opened.
_helper = []          # [(process id, start time)]
HELPER_WAIT = 8       # seconds a just started Excel needs before DispatchEx works
HELPER_TRIES = 3      # starts of the helper: the first Excel start after a long idle ends by itself (laptop 03-12)
HELPER_RETRY_WAIT = 10    # seconds before the next start
HELPER_SLOW = (60, 120)   # seconds before two more starts when those all ended by themselves and no LibreOffice can do the
                          # work instead: an Office update waiting to be applied ends every start for minutes (laptop 04-12:
                          # 4 starts in a row ended within 2 s, one 2 minutes later stayed)
HELPER_WAITS = (HELPER_RETRY_WAIT,) * (HELPER_TRIES - 1)      # the waits before the quick starts after the first
HAND_OVER = HELPER_WAIT + HELPER_RETRY_WAIT    # seconds after our start in which a new Excel counts as its hand-over
START_COST = 5        # seconds allowed for one start itself (PowerShell, the process lists)
TURN_WAIT = (sum(HELPER_WAITS + HELPER_SLOW)      # seconds another process' start of the helper is waited for: the longest
             + (len(HELPER_WAITS + HELPER_SLOW) + 1) * (HELPER_WAIT + START_COST))
MARK_MAX = 2 * TURN_WAIT  # seconds a 'starting' marker counts at most (the longest start, with room)
ENDED_MAX = 1800      # seconds a note 'Excel ends by itself' counts at most (the app takes it away when the build ends)
_ended = 0            # starts of the helper that ended by themselves, when the last _start_helper got none to stay
_gave_up = 0          # the same, kept: this process does not start an Excel that ends by itself all over again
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
    (the user may have opened an Excel meanwhile).
    An Office update that waits to be applied ends EVERY start for minutes (laptop 04-12): with LibreOffice there the
    caller is told after the quick starts (excel() gives up, LibreOffice does the work); without it two more starts
    follow, HELPER_SLOW apart. _ended = the starts that ended by themselves when none stayed. That is noted
    (<helper file>.ended, and in this process), so the next Excel start of the build is told at once instead of
    spending the same minutes; the app takes the note away when the build ends (end_helpers): the next build tries."""
    global _ended, _gave_up
    _ended = 0
    if os.name != 'nt' or _helper or _start_time(os.getpid()) is None: return False
    if _settled(helpers(pidfile)): return False              # one runs already
    f = _helper_file(pidfile); mark = _take_turn(f) if f else None
    if f and not mark: return False                          # another process is still starting it
    try:
        if _settled(helpers(pidfile)): return False          # started while this process waited for its turn
        if warm: return _start(pidfile, adopt=False, waits=())[0]
        _ended = _gave_up or _noted(f)
        if _ended: return False                              # it ended by itself all through this build already
        ok, _ended = _start(pidfile, adopt=True, waits=HELPER_WAITS + (() if soffice() else HELPER_SLOW))
        _gave_up = _ended
        if f and _ended:
            with open(f + '.ended', 'w', encoding='utf-8') as fh: fh.write(str(_ended))
        return ok
    finally:
        if mark: _release(mark)


def _noted(f):
    """the starts in a fresh note 'Excel ends by itself' of this build (<helper file>.ended), else 0"""
    try:
        return int(open(f + '.ended', encoding='utf-8').read()) if f and time.time() - os.path.getmtime(f + '.ended') <= ENDED_MAX else 0
    except (OSError, ValueError):
        return 0


def _start(pidfile, adopt, waits):
    """one start, and one more after each of waits (seconds) while the Excel started ends by itself -> (one stays, the
    starts that ended by themselves when none did). A hand-over is an Excel that appeared within HAND_OVER seconds of
    our last start: one the user opens during a long wait is not ours."""
    before = _excel_pids()

    def handed_over(now):
        new = [(p, _born(p)) for p in sorted((now or set()) - before)]
        new = [(p, str(b)) for p, b in new if b is not None and t0 - 1 <= b.timestamp() <= t0 + HAND_OVER]
        if adopt: _keep(new, pidfile)
        return bool(new)
    for k, wait in enumerate((0,) + tuple(waits)):
        if k:
            print(f'Excel ended by itself: start {k + 1} in {wait} s', flush=True)
            time.sleep(wait)
            if handed_over(_excel_pids()): return True, 0       # a hand-over slower than the wait
        t0 = time.time()
        try:
            r = subprocess.run(['powershell', '-NoProfile', '-Command',
                                "(Start-Process excel -ArgumentList '/x' -WindowStyle Minimized -PassThru).Id"],
                               capture_output=True, text=True, timeout=60, creationflags=_NO_WINDOW)
            pid = int(r.stdout.strip())
        except Exception:
            return False, 0
        born = _start_time(pid)
        if born: _keep([(pid, born)], pidfile)
        time.sleep(HELPER_WAIT)
        if before is None or _start_time(pid) is not None: return True, 0      # it runs (or the list cannot tell: one start)
        now = _excel_pids()
        if now is None or pid in now or handed_over(now): return True, 0
    return False, len(waits) + 1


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
    files = [x for x in (f, closing, f + '.ended') if os.path.exists(x)]      # the note of this build goes with it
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


_LOCKS = shutil.ignore_patterns('.lock', '.~lock*')      # a running LibreOffice's marks in its settings folder: never copied


def _ready_profile():
    """where the ready settings folder of this LibreOffice is kept: the user's own place (nobody else can put one there),
    one per LibreOffice file (another version starts its own), however its path is spelled (laptop 04-12: two folders
    for D:\\BEDA\\tools\\... and D:\\BEDA\\Production-Control\\..\\tools\\...)"""
    exe = os.path.normcase(os.path.realpath(soffice())); st = os.stat(exe)
    key = hashlib.blake2b(f'{exe}|{st.st_size}|{st.st_mtime_ns}'.encode(), digest_size=6).hexdigest()
    base = os.environ.get('LOCALAPPDATA') or os.environ.get('XDG_CACHE_HOME') or os.path.join(os.path.expanduser('~'), '.cache')
    return os.path.join(base, 'atc_planner', 'lo_' + key)


def _keep_profile(p, ready):
    """p becomes the ready settings folder, in place of the one there: copied beside it, then renamed, so a reader finds
    a whole one or none. No place to keep it, or the old one is being read: the next run tries again."""
    with contextlib.suppress(OSError):
        os.makedirs(os.path.dirname(ready), exist_ok=True)
        with tempfile.TemporaryDirectory(prefix='part_', dir=os.path.dirname(ready), ignore_cleanup_errors=True) as part:
            if os.path.isdir(ready): os.rename(ready, os.path.join(part, 'old'))
            shutil.copytree(p, os.path.join(part, 'new'), ignore=_LOCKS)
            os.rename(os.path.join(part, 'new'), ready)     # refused when another run's is already there: that one stays


def _remove_profile(d):
    for wait in (0.1, 0.2, 0.4, 0.8, 1.6, 0):   # Windows: LibreOffice may hold its settings a moment after it ends
        shutil.rmtree(d, ignore_errors=True)
        if not os.path.exists(d): return
        time.sleep(wait)
    print('LibreOffice settings folder left behind:', d)


@contextlib.contextmanager
def _profile(new=False):
    """-> (a settings folder of its own for one LibreOffice run, removed after; whether it started as a copy of the ready
    folder). Its own, so runs at the same time, and the user's own LibreOffice, never share one; a copy, because a new one
    costs LibreOffice ~11 s on Windows (laptop 04-12: 19.7 s against 8.2 s for one file). A run that ends well in a new
    folder leaves it as the ready one: the first run, and with new = the run after one that failed on the ready one."""
    ready = _ready_profile(); tmp = tempfile.mkdtemp(prefix='atc_lo_'); p = os.path.join(tmp, 'p'); copied = False
    try:
        if not new:
            try: shutil.copytree(ready, p, ignore=_LOCKS); copied = True
            except OSError: shutil.rmtree(p, ignore_errors=True)    # none yet (or replaced half way): LibreOffice makes a new one
        yield p, copied
        if new or not os.path.isdir(ready): _keep_profile(p, ready)
    finally:
        _remove_profile(tmp)


def _soffice(args, outs, timeout):
    """run LibreOffice; a failed conversion is an error, never a silently missing or stale file. A run that fails on a
    copy of the ready settings is done once more with new ones (which then replace them), so settings gone bad cost one
    start and not every build after."""
    ins = {os.path.abspath(a) for a in args}
    copied = False
    for new in (False, True):
        for o in outs:
            if os.path.abspath(o) not in ins and os.path.exists(o): os.remove(o)     # never the input itself
        try:
            with _profile(new) as (p, copied):
                r = subprocess.run([soffice(), '-env:UserInstallation=' + pathlib.Path(p).resolve().as_uri(), '--headless'] + args,
                                   capture_output=True, timeout=timeout)
                miss = [o for o in outs if not os.path.exists(o)]
                if r.returncode or miss:
                    tail = (r.stderr or r.stdout or b'').decode('utf-8', 'replace').strip()[-400:]
                    raise RuntimeError(f'LibreOffice failed (exit {r.returncode}, missing {", ".join(map(os.path.basename, miss)) or "-"}): {tail}')
            return
        except RuntimeError:
            if new or not copied: raise


SOFFICE_MIN = 3       # files a LibreOffice process is worth starting for (its start costs about one file)
SOFFICE_MAX = 4       # LibreOffice processes at most: the most measured, and each holds the whole workbook in memory


def _soffice_recalc(files, outdir):
    """LibreOffice recalculates one file after the other (the release check: one per BOM of the drop-down, half its time
    on the laptop 04-12), so the files are shared out to several LibreOffice processes: half the PC's threads (laptop,
    4 cores, 22 files inside a build, each process starting on ready settings: 23.0 s in one process, 17.6 s in two,
    16.7 s in four), SOFFICE_MAX at most; SOFFICE_PROCS sets another limit. Every file is recalculated the same way
    whatever the number of processes."""
    try: most = int(os.environ['SOFFICE_PROCS'])
    except (KeyError, ValueError): most = SOFFICE_MAX
    files = list(files); n = max(1, min(len(files) // SOFFICE_MIN, (os.cpu_count() or 2) // 2, most))
    run = lambda part: _soffice(['--calc', '--convert-to', 'xlsx:Calc MS Excel 2007 XML', '--outdir', outdir] + part,
                                [_out(f, outdir, '.xlsx') for f in part], 1800)
    if n == 1: return run(files)              # in this thread: an interrupt of the build ends LibreOffice at once
    if not os.path.isdir(_ready_profile()): run(files[:1]); files = files[1:]    # no ready settings yet: one file makes them
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(n) as ex: list(ex.map(run, [files[k::n] for k in range(n)]))


def _soffice_pdf(f, outdir):
    _soffice(['--convert-to', 'pdf', '--outdir', outdir, f], [_out(f, outdir, '.pdf')], 900)


def copies_with_text(src, sheet, ref, copies):
    """the workbook src once per (text, path) of copies, with the text in cell ref of sheet. The parts of the file are
    copied as they are and only that cell is written again (the release check's copy per BOM of the drop-down: no
    workbook read and written again per copy). The cell must hold a text written in place, as openpyxl writes it, and
    every new value must be a text (a number would become one); else ValueError, and nothing is written."""
    if not all(isinstance(text, str) for text, _ in copies): raise ValueError(f'{sheet}!{ref}: not every value is a text')
    main = '{http://schemas.openxmlformats.org/spreadsheetml/2006/main}sheet'
    rid = '{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id'
    with zipfile.ZipFile(src) as z:
        parts = [(i, z.read(i)) for i in z.infolist()]
    data = {i.filename: b for i, b in parts}
    try:
        ids = [s.get(rid) for s in ET.fromstring(data['xl/workbook.xml']).iter(main) if s.get('name') == sheet]
        target = [r.get('Target') for r in ET.fromstring(data['xl/_rels/workbook.xml.rels']) if r.get('Id') in ids]
        name = target[0][1:] if target[0].startswith('/') else 'xl/' + target[0]
        xml = data[name].decode('utf-8')
    except (KeyError, IndexError, ET.ParseError, UnicodeDecodeError) as e:
        raise ValueError(f'sheet {sheet} not found in {os.path.basename(src)} ({e!r})') from e
    cell = list(re.finditer(rf'<c r="{ref}"( [^>]*t="inlineStr"[^>]*)><is><t(?: [^>]*)?>[^<]*</t></is></c>', xml))
    if len(cell) != 1: raise ValueError(f'{sheet}!{ref} of {os.path.basename(src)} is not a text written in place')
    head, tail = xml[:cell[0].start()], xml[cell[0].end():]
    for text, dst in copies:
        new = f'{head}<c r="{ref}"{cell[0][1]}><is><t xml:space="preserve">{escape(text)}</t></is></c>{tail}'.encode('utf-8')
        with zipfile.ZipFile(dst, 'w', zipfile.ZIP_DEFLATED) as out:
            for i, b in parts: out.writestr(i, new if i.filename == name else b)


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
