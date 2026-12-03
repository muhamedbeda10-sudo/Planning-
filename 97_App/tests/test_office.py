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
        self.env = mock.patch.dict(os.environ, {'OFFICE': 'excel'}); self.env.start()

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
                     mock.patch.object(self.o, '_born', side_effect=lambda pid: Born(f'T{pid}', (created or {}).get(pid, 2e9))),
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
        with tempfile.TemporaryDirectory() as tmp:          # it never stays: three starts, then the caller is told
            pidfile = os.path.join(tmp, 'excel_pids.txt')
            ran, patches = self._windows([[7]] * 6, born={4242: None})
            with mock.patch.dict(os.environ, {'OFFICE_PIDFILE': pidfile}), self._run(patches):
                self.assertFalse(self.o._start_helper())
                self.assertEqual((ran.count('powershell'), self.o.helpers(pidfile)), (self.o.HELPER_TRIES, []))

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
        with mock.patch.object(self.o, 'soffice', return_value='/x/soffice'), \
                mock.patch('subprocess.run', return_value=types.SimpleNamespace(returncode=1, stderr=b'profile locked', stdout=b'')):
            with self.assertRaises(RuntimeError) as c:
                self.o._soffice_pdf('a.xlsx', d)
        self.assertIn('profile locked', str(c.exception))


class TopCopyTest(OfficeTest):
    path = os.path.join(PB, 'office.py')


class CopiesTest(unittest.TestCase):
    def test_both_copies_identical(self):
        self.assertTrue(filecmp.cmp(os.path.join(PB, 'office.py'), os.path.join(PB, 'plan', 'office.py'), shallow=False))


if __name__ == '__main__':
    unittest.main()
