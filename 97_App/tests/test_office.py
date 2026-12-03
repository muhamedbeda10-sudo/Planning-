"""Laptop test 03-12: Excel COM 'Server execution failed' after a killed build -> retry once, then LibreOffice, else a clear message."""
import filecmp, importlib.util, os, sys, tempfile, types, unittest
from unittest import mock

PB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'engine', 'plan_build')
SERVER_FAILED = -2146959355


def _load(path):
    spec = importlib.util.spec_from_file_location('office_' + str(abs(hash(path))), path)
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    return m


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

    def test_click_to_run_starts_a_normal_excel_then_closes_it(self):
        mods, calls = _fake_com(1)
        ran = []
        def run(cmd, **k):
            ran.append(cmd[0]); return types.SimpleNamespace(stdout='4242\n', returncode=0)
        with mock.patch.dict(sys.modules, mods), mock.patch('time.sleep'), mock.patch.object(self.o.os, 'name', 'nt'), \
                mock.patch.object(self.o.subprocess, 'run', side_effect=run), mock.patch.object(self.o, '_start_time', return_value='T'):
            xl = self.o.excel()
            self.assertEqual((len(calls), ran, self.o._helper), (2, ['powershell'], [(4242, 'T')]))
            self.o.quit_excel(xl)
            self.assertEqual(ran, ['powershell'])           # kept for the next Excel start of this run
            self.o._quit_all()
        self.assertEqual((ran, self.o._helper), (['powershell', 'taskkill'], []))    # closed when the process ends

    def test_helper_not_closed_when_its_id_is_another_process_now(self):
        ran = []
        self.o._helper.append((4242, 'T'))
        with mock.patch.object(self.o.subprocess, 'run', side_effect=lambda cmd, **k: ran.append(cmd)), \
                mock.patch.object(self.o, '_start_time', return_value='OTHER'):
            self.o._end_helper()
        self.assertEqual((ran, self.o._helper), ([], []))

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
