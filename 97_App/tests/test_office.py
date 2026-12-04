"""Laptop test 03-12: Excel COM 'Server execution failed' after a killed build -> retry once, then LibreOffice, else a clear message."""
import filecmp, importlib.util, os, sys, tempfile, time, types, unittest
from unittest import mock

PB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'engine', 'plan_build')
SERVER_FAILED = -2146959355


def _load(path):
    spec = importlib.util.spec_from_file_location('office_' + str(abs(hash(path))), path)
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    return m


class Born(str):
    """a process start time: its text is what the id files hold"""
    def __new__(cls, text, secs):
        b = super().__new__(cls, text); b.secs = secs
        return b

    def timestamp(self): return self.secs


class FakeXl:
    Visible = DisplayAlerts = None

    def Quit(self): pass


class BusyXl:
    """started, but busy on a first-start window: setting a property is rejected"""
    quits = 0

    def __setattr__(self, k, v): raise Exception(-2147418111, 'Call was rejected by callee.', None, None)

    def Quit(self): BusyXl.quits += 1


def _fake_com(fails, code=SERVER_FAILED, busy=False):
    calls = []

    def dispatch(name):
        calls.append(name)
        if busy: return BusyXl()
        if len(calls) <= fails: raise Exception(code, 'Server execution failed', None, None)
        return FakeXl()
    client = types.SimpleNamespace(DispatchEx=dispatch)
    return {'win32com': types.SimpleNamespace(client=client), 'win32com.client': client}, calls


class OfficeTest(unittest.TestCase):
    path = os.path.join(PB, 'plan', 'office.py')

    def setUp(self):
        self.o = _load(self.path)
        self.cache = self.enterContext(tempfile.TemporaryDirectory())      # LibreOffice's ready settings: never the user's own
        self.env = mock.patch.dict(os.environ, {'OFFICE': 'excel', 'XDG_CACHE_HOME': self.cache}); self.env.start()
        for k in ('LOCALAPPDATA', 'SOFFICE_PROCS'): os.environ.pop(k, None)

    def tearDown(self):
        self.env.stop()

    def test_busy_excel_is_closed_before_retry(self):
        mods, calls = _fake_com(0, busy=True); BusyXl.quits = 0
        with mock.patch.dict(sys.modules, mods), mock.patch('time.sleep'), self.assertRaises(self.o.ExcelStartError):
            self.o.excel()
        self.assertEqual((len(calls), BusyXl.quits), (2, 2))      # no hidden EXCEL.EXE left behind

    def test_retry_once_then_ok(self):
        mods, calls = _fake_com(1)
        with mock.patch.dict(sys.modules, mods), mock.patch('time.sleep'):
            self.assertIsInstance(self.o.excel(), FakeXl)
        self.assertEqual(len(calls), 2)

    def _windows(self, tasklists, born=None, created=None, starts=()):
        """a fake Windows: 'powershell' starts Excel 4242 (or the next id of starts), 'tasklist' gives the next list of
        Excel ids (None = it fails), 'taskkill' is noted. born = {process id: start time; None = gone}, default 'T<id>'."""
        ran, lists, starts = [], list(tasklists), list(starts)
        def run(cmd, **k):
            ran.append(' '.join(cmd[:3]) if cmd[0] == 'taskkill' else cmd[0])
            out = f'{starts.pop(0) if starts else 4242}\n' if cmd[0] == 'powershell' else ''
            if cmd[0] == 'tasklist':
                ids = lists.pop(0)
                if ids is None: raise OSError('tasklist timed out')
                out = ''.join(f'"EXCEL.EXE","{p}","Console","1","90 K"\n' for p in ids)
            return types.SimpleNamespace(stdout=out, returncode=0)
        self.born = born = {} if born is None else born
        return ran, [mock.patch('time.sleep'), mock.patch.object(self.o.os, 'name', 'nt'),
                     mock.patch.object(self.o.subprocess, 'run', side_effect=run),
                     mock.patch.object(self.o, '_start_time', side_effect=lambda pid: born.get(pid, f'T{pid}')),
                     mock.patch.object(self.o, '_born', side_effect=lambda pid: Born(f'T{pid}', (created or {}).get(pid, time.time()))),
                     mock.patch.object(self.o, '_records', return_value=[])]

    def _run(self, patches):
        from contextlib import ExitStack
        st = ExitStack()
        for p in patches: st.enter_context(p)
        return st

    def test_click_to_run_starts_a_normal_excel_then_closes_it(self):
        """run by hand (no app): the process that started the helper closes it when it ends. The user's own Excel (7, and
        9 opened while the helper started) is never recorded."""
        mods, calls = _fake_com(1)
        ran, patches = self._windows([[7], [7, 9, 4242]])
        with mock.patch.dict(sys.modules, mods), self._run(patches):
            xl = self.o.excel()
            self.assertEqual((len(calls), ran, self.o._helper), (2, ['tasklist', 'powershell'], [(4242, 'T4242')]))
            self.o.quit_excel(xl)
            self.assertNotIn('taskkill /PID 4242', ran)     # kept for the next Excel start of this run
            self.o._quit_all()
        self.assertEqual((ran[2:], self.o._helper), (['taskkill /PID 4242'], []))    # closed when the process ends

    def test_helper_of_an_app_build_is_shared_and_closed_by_the_app(self):
        """laptop 03-12: the helper was still open after the build. Under the app every engine process of the build uses
        ONE helper (recorded next to the Excel id file) and the app closes it when the build ends (end_helpers)."""
        with tempfile.TemporaryDirectory() as tmp:
            pidfile = os.path.join(tmp, 'excel_pids.txt')
            mods, calls = _fake_com(1)
            ran, patches = self._windows([[7]])
            with mock.patch.dict(os.environ, {'OFFICE_PIDFILE': pidfile}), mock.patch.dict(sys.modules, mods), \
                    mock.patch.object(self.o, '_record'), self._run(patches):
                self.o.excel(); self.o._quit_all()
                self.assertEqual(ran, ['tasklist', 'powershell'])                         # not closed by the engine process
                self.assertEqual(self.o.helpers(pidfile), [(4242, 'T4242')])
                other = _load(self.path)                                                  # the next engine process of the build
                with mock.patch.object(other.subprocess, 'run', side_effect=AssertionError('a second helper')), \
                        mock.patch.object(other, '_start_time', side_effect=lambda pid: f'T{pid}'):
                    self.assertFalse(other._start_helper())                               # one runs already
                self.born[4242] = 'T4242'
                def closes(cmd, **k):
                    ran.append(' '.join(cmd[:3])); self.born[4242] = None                 # Excel closes when asked
                with mock.patch.object(self.o.subprocess, 'run', side_effect=closes):
                    self.assertEqual(self.o.end_helpers(pidfile), 1)
                self.assertEqual(ran[2:], ['taskkill /PID 4242'])
                self.assertEqual(os.listdir(tmp), [])

    def test_click_to_run_hand_over_records_only_what_started_after(self):
        """Click-to-Run may end the Excel we started and show the window in another EXCEL.EXE: that one is the helper.
        An Excel that ran before (7), one older than our start (8) and anything when the list cannot be read are not."""
        for lists, want in (([[7], [7, 8, 5000]], [(5000, 'T5000')]), ([None, [7, 8, 5000]], [])):
            with tempfile.TemporaryDirectory() as tmp:
                pidfile = os.path.join(tmp, 'excel_pids.txt')
                ran, patches = self._windows(lists, born={4242: None}, created={8: 1.0})
                with mock.patch.dict(os.environ, {'OFFICE_PIDFILE': pidfile}), self._run(patches):
                    self.assertTrue(self.o._start_helper())
                    self.assertEqual(self.o.helpers(pidfile), want)

    def test_excel_that_ends_by_itself_is_started_again(self):
        """laptop 03-12: the first Excel start after a long idle ends by itself (no Excel after the wait) and the build
        failed. It is started again, up to HELPER_TRIES starts, with a pause between; the one that stays is the helper."""
        with tempfile.TemporaryDirectory() as tmp:
            pidfile = os.path.join(tmp, 'excel_pids.txt')
            ran, patches = self._windows([[7], [7], [7]], born={4242: None}, starts=[4242, 4343])
            with mock.patch.dict(os.environ, {'OFFICE_PIDFILE': pidfile}), self._run(patches) as st:
                self.assertTrue(self.o._start_helper())
                self.assertEqual(ran, ['tasklist', 'powershell', 'tasklist', 'tasklist', 'powershell'])
                self.assertEqual(self.o.helpers(pidfile), [(4343, 'T4343')])
                sleeps = [c.args[0] for c in self.o.time.sleep.call_args_list]
                self.assertEqual(sleeps, [self.o.HELPER_WAIT, self.o.HELPER_RETRY_WAIT, self.o.HELPER_WAIT])

    def test_excel_that_always_ends_by_itself(self):
        """laptop 04-12: with an Office update waiting to be applied every Excel start ended within 2 s for minutes (one 2
        minutes later stayed) and the build failed after 151 s. With LibreOffice there: the quick starts, then Excel is
        given up at once (no second try) and LibreOffice does the work. Without it: two more starts, minutes apart; the
        one that stays is the helper; when none stays the error names the update. The build's next Excel start (this
        process or another) is told at once; the next build tries again."""
        quick = [self.o.HELPER_WAIT] + [self.o.HELPER_RETRY_WAIT, self.o.HELPER_WAIT] * (self.o.HELPER_TRIES - 1)
        slow = [x for w in self.o.HELPER_SLOW for x in (w, self.o.HELPER_WAIT)]
        def case(soffice, pidfile=None, **windows):          # an engine process: its own copy of the module
            o = self.o = _load(self.path)
            pidfile = pidfile or os.path.join(self.enterContext(tempfile.TemporaryDirectory()), 'excel_pids.txt')
            ran, patches = self._windows([[7]] * 12, born={4242: None}, **windows)
            self.enterContext(self._run(patches + [mock.patch.dict(os.environ, {'OFFICE_PIDFILE': pidfile}),
                                                   mock.patch.object(o, 'soffice', return_value=soffice)]))
            return o, ran, pidfile
        sleeps = lambda o: [c.args[0] for c in o.time.sleep.call_args_list]
        o, ran, pidfile = case('/x/soffice')                     # LibreOffice is there
        mods, calls = _fake_com(9)
        with mock.patch.dict(sys.modules, mods), mock.patch.object(o, '_soffice_recalc') as rc:
            o.recalc(['a.xlsx'], self.enterContext(tempfile.TemporaryDirectory()))
        rc.assert_called_once()
        self.assertEqual((len(calls), o.backend()), (1, 'soffice'))      # Excel was not tried a second time
        self.assertEqual((ran.count('powershell'), o.helpers(pidfile), sleeps(o)), (o.HELPER_TRIES, [], quick))
        o, ran, _ = case('/x/soffice', pidfile)                  # the build's next engine process: told at once
        with mock.patch.dict(sys.modules, mods), mock.patch.object(o, '_soffice_pdf') as pdf:
            o.to_pdf('a.xlsx', self.enterContext(tempfile.TemporaryDirectory()))
        pdf.assert_called_once()
        self.assertEqual((ran.count('powershell'), sleeps(o), o._ended), (0, [], o.HELPER_TRIES))
        o.end_helpers(pidfile)                                   # the app, when the build ends: the next build tries again
        self.assertEqual(os.listdir(os.path.dirname(pidfile)), [])
        o, ran, _ = case('/x/soffice', pidfile, starts=[4343])
        self.assertTrue(o._start_helper())
        o, ran, pidfile = case(None, starts=[4242] * 4 + [4343])     # no LibreOffice: the fifth start, minutes later, stays
        self.assertTrue(o._start_helper())
        self.assertEqual((ran.count('powershell'), o.helpers(pidfile), o._ended), (5, [(4343, 'T4343')], 0))
        self.assertEqual(sleeps(o), quick + slow)
        self.assertLessEqual(sum(quick + slow) + 5 * o.START_COST, o.TURN_WAIT)   # a process waiting for its turn outlasts it
        o, ran, pidfile = case(None)                             # and none stays
        mods, calls = _fake_com(9)
        for _ in range(2):                                       # the second Excel start of the process: no start again
            with mock.patch.dict(sys.modules, mods), self.assertRaises(o.ExcelStartError) as c:
                o._excel_or_soffice()
            self.assertIn('an update waits to be applied', str(c.exception)); self.assertIn('5 starts', str(c.exception))
        self.assertEqual((len(calls), ran.count('powershell'), sleeps(o)), (2, 5, quick + slow))
        # an Excel the user opens during a long wait (5000, half a minute after our last start) is not our hand-over
        o, ran, pidfile = case(None, created={5000: time.time() + 30})
        o.subprocess.run.side_effect = None; lists = [[7]] * 7 + [[7, 5000]] * 5
        def run(cmd, **k):
            ran.append(cmd[0])
            ids = lists.pop(0) if cmd[0] == 'tasklist' else ()
            return types.SimpleNamespace(stdout='4242\n' if cmd[0] == 'powershell' else ''.join(f'"EXCEL.EXE","{p}","Console","1","90 K"\n' for p in ids), returncode=0)
        o.subprocess.run.side_effect = run
        self.assertFalse(o._start_helper())
        self.assertEqual((ran.count('powershell'), o.helpers(pidfile)), (5, []))

    def test_app_start_warms_excel_and_the_app_closes_it(self):
        """the app starts Excel once when it starts (the pid file is the app's, not the environment's); it is recorded as
        a helper, so a build that starts meanwhile uses it and end_helpers closes it. Not with LibreOffice."""
        with tempfile.TemporaryDirectory() as tmp:
            pidfile = os.path.join(tmp, 'excel_pids.txt')
            ran, patches = self._windows([[7]])
            with self._run(patches):
                self.assertTrue(self.o.warm(pidfile))
                self.assertEqual((ran, self.o.helpers(pidfile), self.o._helper), (['tasklist', 'powershell'], [(4242, 'T4242')], []))
                self.assertFalse(self.o.warm(pidfile))                  # one runs already
                self.assertEqual(self.o.end_helpers(pidfile), 1)
            ran, patches = self._windows([[7]])
            with self._run(patches), mock.patch.object(self.o, 'backend', return_value='soffice'):
                self.assertFalse(self.o.warm(pidfile))
                self.assertEqual(ran, [])

    def test_warm_up_never_records_an_excel_it_did_not_start(self):
        """review 03-12: the warm-up runs at every app start; when its own Excel is gone and another one appeared, that
        may be the user's (opened meanwhile): not recorded, so never asked to close, and no second start. Where the
        processes cannot be followed nothing is started at all (it could not be closed again)."""
        with tempfile.TemporaryDirectory() as tmp:
            pidfile = os.path.join(tmp, 'excel_pids.txt')
            ran, patches = self._windows([[7], [7, 9]], born={4242: None})
            with self._run(patches):
                self.assertTrue(self.o.warm(pidfile))
                self.assertEqual((ran, self.o.helpers(pidfile), self.o.end_helpers(pidfile)), (['tasklist', 'powershell', 'tasklist'], [], 0))
            ran, patches = self._windows([[7]], born={os.getpid(): None})
            with self._run(patches):
                self.assertFalse(self.o.warm(pidfile))
                self.assertEqual((ran, os.listdir(tmp)), ([], []))

    def test_one_process_starts_the_helper_at_a_time(self):
        """review 03-12: while one process repeats the start (the app's warm-up), a build's engine process waits for it
        instead of opening a second window, and the app does not close what is being started; the marker of a process
        that is gone is taken over. A recorded helper that ended is replaced. The app's own warm-up does not stop the
        app from closing its window (app exit)."""
        with tempfile.TemporaryDirectory() as tmp:
            pidfile = os.path.join(tmp, 'excel_pids.txt'); mark = pidfile + '.helper.starting'
            def marker(owner, age=0):
                with open(mark, 'w') as f: f.write(f'{owner}\tT{owner}\n')
                os.utime(mark, (time.time() - age,) * 2)
            ran, patches = self._windows([[7], [7]], born={555: None}, starts=[4242, 4343])
            with mock.patch.dict(os.environ, {'OFFICE_PIDFILE': pidfile}), self._run(patches):
                marker(77)                                           # process 77 is starting it
                with open(pidfile + '.helper', 'w') as f: f.write('4242\tT4242\n')
                self.assertEqual(self.o.end_helpers(pidfile), 0)     # not closed under its hands
                marker(os.getpid())                                  # this app's own warm-up: the app may close it (exit)
                self.assertEqual(self.o.end_helpers(pidfile), 1)
                marker(77)
                with open(pidfile + '.helper', 'w') as f: f.write('4242\tT4242\n')
                for x in os.listdir(tmp):
                    if x != os.path.basename(mark): os.remove(os.path.join(tmp, x))
                del ran[:]
                self.assertFalse(self.o._start_helper())
                self.assertEqual((ran, os.path.exists(mark)), ([], True))
                marker(77, age=self.o.MARK_MAX + 60)                 # older than any start: no longer counts
                self.assertEqual(self.o._held(mark), [])
                marker(555, age=60)                                  # its process is gone: the turn is free
                self.assertTrue(self.o._start_helper())
                self.assertEqual((ran, self.o.helpers(pidfile), os.path.exists(mark)), (['tasklist', 'powershell'], [(4242, 'T4242')], False))
                self.born[4242] = None; del ran[:]                   # that helper ended: the next process starts its own
                self.assertTrue(self.o._start_helper())
                self.assertEqual((ran, self.o.helpers(pidfile)), (['tasklist', 'powershell'], [(4343, 'T4343')]))
        with tempfile.TemporaryDirectory() as tmp:          # the warm-up: one start, even when it ends by itself
            pidfile = os.path.join(tmp, 'excel_pids.txt')
            ran, patches = self._windows([[7]] * 3, born={4242: None})
            with self._run(patches):
                self.assertFalse(self.o.warm(pidfile))
                self.assertEqual((ran.count('powershell'), os.listdir(tmp)), (1, []))

    def test_helper_not_closed_while_a_build_uses_it_or_when_its_id_is_another_process(self):
        with tempfile.TemporaryDirectory() as tmp:
            pidfile = os.path.join(tmp, 'excel_pids.txt')
            def helper_file(text):
                with open(pidfile + '.helper', 'w') as f: f.write(text)
            ran, patches = self._windows([], born={4242: 'T', 77: 'OWNER', 4343: 'OTHER'})
            with self._run(patches):
                helper_file('4242\tT\n')
                with mock.patch.object(self.o, '_records', return_value=[('l', 1, 'x', 77, 'OWNER')]):   # an orphan build's engine process
                    self.assertEqual(self.o.end_helpers(pidfile), 0)
                self.assertEqual((ran, self.o.helpers(pidfile)), ([], [(4242, 'T')]))
                helper_file('4343\tT\nbad line\n')                 # the id is another process now
                self.assertEqual(self.o.end_helpers(pidfile), 0)
                self.assertEqual((ran, os.listdir(tmp)), ([], []))

    def test_helper_that_stays_open_is_asked_again_and_not_reused(self):
        with tempfile.TemporaryDirectory() as tmp:
            pidfile = os.path.join(tmp, 'excel_pids.txt')
            with open(pidfile + '.helper', 'w') as f: f.write('4242\tT4242\n')
            ran, patches = self._windows([])
            with self._run(patches):
                self.assertEqual(self.o.end_helpers(pidfile), 1)                    # it asks to save: still open
                self.assertEqual((self.o.helpers(pidfile), os.listdir(tmp)), ([], ['excel_pids.txt.helper.closing']))
                self.assertEqual(self.o.end_helpers(pidfile), 1)                    # asked again the next time
                self.born[4242] = None
                self.assertEqual(self.o.end_helpers(pidfile), 0)
                self.assertEqual((ran, os.listdir(tmp)), (['taskkill /PID 4242'] * 2, []))

    def test_not_installed_no_retry(self):
        mods, calls = _fake_com(9, code=self.o._NOT_INSTALLED)
        with mock.patch.dict(sys.modules, mods), mock.patch('time.sleep') as sl, self.assertRaises(self.o.ExcelStartError) as c:
            self.o.excel()
        self.assertEqual(len(calls), 1); sl.assert_not_called()
        self.assertIn('install LibreOffice', str(c.exception))

    def test_falls_back_to_libreoffice_and_says_so(self):
        mods, calls = _fake_com(9)
        with mock.patch.dict(sys.modules, mods), mock.patch('time.sleep'), mock.patch.object(self.o, 'soffice', return_value='/x/soffice'), \
                mock.patch.object(self.o, '_soffice_recalc') as rc, mock.patch.object(self.o, '_soffice_pdf') as pdf:
            self.assertEqual(self.o.backend(), 'excel')
            self.o.recalc(['a.xlsx'], tempfile.mkdtemp())
            self.o.to_pdf('a.xlsx', tempfile.mkdtemp())
            self.assertEqual(self.o.backend(), 'soffice')      # reports name the back end really used
        rc.assert_called_once(); pdf.assert_called_once()
        self.assertEqual(len(calls), 2)                          # the PDF did not try Excel again

    def test_clear_message_without_libreoffice(self):
        mods, _ = _fake_com(9)
        with mock.patch.dict(sys.modules, mods), mock.patch('time.sleep'), mock.patch.object(self.o, 'soffice', return_value=None):
            with self.assertRaises(self.o.ExcelStartError) as c:
                self.o._excel_or_soffice()
        self.assertIn('Open Excel once and close it', str(c.exception))

    def test_no_pywin32_is_a_start_error(self):
        with mock.patch.dict(sys.modules, {'win32com': None, 'win32com.client': None}), self.assertRaises(self.o.ExcelStartError):
            self.o.excel()

    def test_reap_ends_only_orphans_of_a_killed_build(self):
        f = os.path.join(tempfile.mkdtemp(), 'pids.txt')
        with open(f, 'w') as fh:     # excel, its start, the engine that started it, its start
            fh.write('11\tT1\t91\tE1\n22\tT2\t92\tE2\n33\tT3\t93\tE3\n44\tT4\t94\tE4\nbad line\n')
        now = {11: 'T1', 91: None,          # Excel alive, its build gone -> ended
               22: 'OTHER', 92: None,       # the id now belongs to another process -> left alone, dropped
               33: None,                    # Excel gone -> dropped
               44: 'T4', 94: 'E4'}          # its build still runs (an orphan of a closed app window) -> kept
        ended, closed = [], []
        H = lambda pid: types.SimpleNamespace(pid=pid, Close=lambda: closed.append(pid))
        api = types.SimpleNamespace(TerminateProcess=lambda h, c: ended.append(h.pid))
        with mock.patch.object(self.o, '_start_time', side_effect=lambda pid: now.get(pid)), \
                mock.patch.object(self.o, '_open_process', side_effect=lambda pid, terminate=False: (H(pid), now[pid]) if now.get(pid) else (None, None)), \
                mock.patch.dict(sys.modules, {'win32api': api}):
            self.assertEqual(self.o.reap(f), 1)
        self.assertEqual((ended, closed), ([11], [11, 22]))          # every handle opened is closed
        self.assertEqual(open(f).read(), '44\tT4\t94\tE4\n')

    def test_libreoffice_failure_raises(self):
        d = tempfile.mkdtemp()
        with mock.patch.object(self.o, 'soffice', return_value=sys.executable), \
                mock.patch('subprocess.run', return_value=types.SimpleNamespace(returncode=1, stderr=b'profile locked', stdout=b'')):
            with self.assertRaises(RuntimeError) as c:
                self.o._soffice_pdf('a.xlsx', d)
        self.assertIn('profile locked', str(c.exception))

    def test_libreoffice_recalculates_in_several_processes(self):
        """laptop 04-12: the release check's file per BOM, recalculated one after the other, was half its time. The
        files are shared out to LibreOffice processes (half the PC's threads, 3 files or more each, 4 at most); one
        process for a few files or a small PC. Without ready settings the first file is done alone, so the others
        start on the settings it leaves. A failed one fails the call."""
        def run(cpus, n, fail=None, ready=self.cache):
            calls = []; live = []
            def fake(args, outs, timeout):
                live.append(1); calls.append((args[args.index('--outdir') + 2:], [os.path.basename(o) for o in outs], len(live)))
                time.sleep(0.05); live.pop()
                if fail in args: raise RuntimeError('LibreOffice failed')
            with mock.patch.object(self.o, '_soffice', side_effect=fake), mock.patch.object(self.o.os, 'cpu_count', return_value=cpus), \
                    mock.patch.object(self.o, '_ready_profile', return_value=ready):
                self.o._soffice_recalc([f'f{k}.xlsx' for k in range(n)], 'out')
            return calls
        calls = run(8, 13)
        self.assertEqual(len(calls), 4)
        self.assertEqual(sorted(f for c in calls for f in c[0]), sorted(f'f{k}.xlsx' for k in range(13)))   # every file once
        self.assertTrue(all(c[0] == c[1] for c in calls))                                                     # and expected back
        self.assertGreater(max(c[2] for c in calls), 1)                                                       # at the same time
        self.assertEqual(len(run(16, 40)), 4)                                        # a big PC: 4 at most
        calls = run(8, 13, ready=os.path.join(self.cache, 'none yet'))
        self.assertEqual((calls[0][0], [c[2] for c in calls][:2], len(calls)), (['f0.xlsx'], [1, 1], 5))
        self.assertEqual(sorted(f for c in calls for f in c[0]), sorted(f'f{k}.xlsx' for k in range(13)))
        self.assertEqual([len(c[0]) for c in run(8, 5)], [5])                        # few files: one process
        self.assertEqual([len(c[0]) for c in run(2, 13)], [13])                      # a small PC: one process
        with mock.patch.dict(os.environ, {'SOFFICE_PROCS': '2'}): self.assertEqual(len(run(8, 13)), 2)      # or as set
        with mock.patch.dict(os.environ, {'SOFFICE_PROCS': 'many'}): self.assertEqual(len(run(8, 13)), 4)   # not a number: as if not set
        with self.assertRaises(RuntimeError): run(8, 13, fail='f5.xlsx')

    def test_libreoffice_runs_start_from_the_ready_settings(self):
        """laptop 04-12: a new settings folder costs LibreOffice ~11 s. Every run has a folder of its own (removed
        after), started as a copy of the ready one; the first run that ends well leaves its folder as the ready one
        (without a running LibreOffice's lock marks) and another LibreOffice has its own. A run that fails on a copy is
        done once more with new settings, which replace the ready ones when that run ends well."""
        d = self.enterContext(tempfile.TemporaryDirectory()); runs = []; profs = set(); fails = []
        exe = os.path.join(d, 'soffice'); open(exe, 'w').close()
        tmp = os.path.join(d, 'tmp dir'); os.mkdir(tmp)                  # a space in the path, as in C:\Users\First Last
        def sub(cmd, **k):
            prof = os.path.join(tmp, *os.listdir(tmp), 'p'); profs.add(prof)        # the one settings folder there is now
            self.assertEqual(cmd[1:3], ['-env:UserInstallation=' + self.o.pathlib.Path(prof).resolve().as_uri(), '--headless'])
            xcu = os.path.join(prof, 'user', 'registrymodifications.xcu')
            runs.append(open(xcu).read() if os.path.exists(xcu) else None)          # the settings the run starts on
            if not os.path.exists(xcu):                                  # LibreOffice makes what is not there
                os.makedirs(os.path.dirname(xcu)); open(xcu, 'w').write(f'made by run {len(profs)}')
            open(os.path.join(prof, '.lock'), 'w').close()
            code = fails.pop(0) if fails else 0
            if not code: open(os.path.join(d, 'a.xlsx'), 'w').close()
            return types.SimpleNamespace(returncode=code, stderr=b'', stdout=b'')
        def run(n, soffice=exe, fail=()):
            runs.clear(); fails[:] = fail
            with mock.patch.object(self.o, 'soffice', return_value=soffice), mock.patch('subprocess.run', side_effect=sub), \
                    mock.patch.object(tempfile, 'tempdir', tmp):
                for k in range(n): self.o._soffice(['--outdir', d, 'in/a.xlsx'], [os.path.join(d, 'a.xlsx')], 9)
            self.assertEqual(os.listdir(tmp), [])                        # every run's folder is removed after
            return runs
        kept = lambda: sorted(os.listdir(os.path.join(self.cache, 'atc_planner')))
        tree = lambda f: sorted(os.path.relpath(os.path.join(r, x), f) for r, _, fs in os.walk(f) for x in fs)
        self.assertEqual(run(2), [None, 'made by run 1'])                # the second starts from the first's,
        self.assertEqual(len(profs), 2)                                  # in a folder of its own
        self.assertEqual(len(kept()), 1)
        self.assertEqual(tree(os.path.join(self.cache, 'atc_planner', kept()[0])), [os.path.join('user', 'registrymodifications.xcu')])
        self.assertEqual(run(2, fail=[1]), ['made by run 1', None, 'made by run 4'])    # fails on the ready settings: once more
        with self.assertRaises(RuntimeError): run(1, fail=[1, 1])                       # with new ones, the ready ones after
        self.assertEqual(runs, ['made by run 4', None])                  # fails with new settings too: an error,
        self.assertEqual(run(1), ['made by run 4'])                      # and the ready ones stay
        self.assertEqual(run(1, os.path.join(tmp, '..', 'soffice')), ['made by run 4'])     # the same LibreOffice, spelled another way
        if os.name == 'nt': self.assertEqual(run(1, exe.upper()), ['made by run 4'])
        other = os.path.join(d, 'soffice 2'); open(other, 'w').write('another version')
        with self.assertRaises(RuntimeError): run(1, other, fail=[1])
        self.assertEqual((runs, len(kept())), ([None], 1))               # another LibreOffice starts its own; a failed first run keeps none
        self.assertEqual((run(1, other), len(kept())), ([None], 2))
        with mock.patch.dict(os.environ, {'XDG_CACHE_HOME': exe}): self.assertEqual(run(1), [None])     # no place to keep one: the run is as good

    def test_copies_with_text_change_one_cell(self):
        """the release check's copy per BOM of the drop-down: the file's parts as they are, only Summary!C5 written again
        = the same change through openpyxl. A workbook made another way is refused before anything is written."""
        import openpyxl
        cells = lambda w: [(s.title, c.coordinate, c.value, c.number_format, c.font.b) for s in w for r in s.iter_rows() for c in r]
        with tempfile.TemporaryDirectory() as tmp:
            src = os.path.join(tmp, 'raw.xlsx'); wb = openpyxl.Workbook(); ws = wb.active; ws.title = 'Summary'
            ws['B5'] = 'BOM'; ws['C5'] = 'All'; ws['C5'].font = openpyxl.styles.Font(bold=True); ws['C6'] = '=IF(C5="All",1,2)'
            ws['C50'] = 'far'; ws['D1'] = 7.5; ws['D1'].number_format = '0.00'
            day = wb.create_sheet('Day'); day['A1'] = '=Summary!C5'; day['C5'] = 'another sheet'
            wb.save(src)
            copies = [(t, os.path.join(tmp, f'c{k}.xlsx')) for k, t in enumerate(['12007E15M16', 'A & B <1>', ' lead', 'عربي'])]
            self.o.copies_with_text(src, 'Summary', 'C5', copies)
            for text, f in copies:
                ws['C5'] = text
                self.assertEqual(cells(openpyxl.load_workbook(f)), cells(wb), text)
            for sheet, value, text in (('Nope', 'All', 'x'), ('Summary', 5, 'x'), ('Summary', '=B5', 'x'), ('Summary', 'All', 12007)):
                ws['C5'] = value; wb.save(src); f = os.path.join(tmp, 'no.xlsx')      # a number stays a number: openpyxl's job
                with self.assertRaises(ValueError): self.o.copies_with_text(src, sheet, 'C5', [('ok', f), (text, f + '2')])
                self.assertFalse(os.path.exists(f))


class TopCopyTest(OfficeTest):
    path = os.path.join(PB, 'office.py')


class CopiesTest(unittest.TestCase):
    def test_both_copies_identical(self):
        self.assertTrue(filecmp.cmp(os.path.join(PB, 'office.py'), os.path.join(PB, 'plan', 'office.py'), shallow=False))


if __name__ == '__main__':
    unittest.main()
