"""#377 a nesting build that looks stopped: the run status says where the build is and how long it has run, and the engine's
long processes run at a lower CPU priority (same results: the nesting budget is work, not time)."""
import datetime as dt, os, subprocess, sys, tempfile, unittest
from unittest import mock
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core import runner

LOG = """  [make_demand.py 3 s] exit 0
step: the workbook and its nesting
nesting: day 1 of 2, Thu 03-Dec: 17 blocks
nesting: Thu 03-Dec: 12 of 30 nests solved
other output
"""


class Progress(unittest.TestCase):
    def test_last_step_or_nesting_line(self):
        self.assertEqual(runner.progress(LOG), 'Thu 03-Dec: 12 of 30 nests solved')
        self.assertEqual(runner.progress(LOG + 'step: release check\n'), 'release check')
        self.assertEqual(runner.progress('  [plan.py 2 s] exit 0\n'), '')

    def test_status_while_running(self):
        d = tempfile.mkdtemp(); log = os.path.join(d, 'app_run.log')
        with open(log, 'w', encoding='utf-8') as f: f.write(LOG)
        started = (dt.datetime.now() - dt.timedelta(seconds=125)).isoformat(timespec='seconds')
        alive = mock.Mock(); alive.poll.return_value = None
        with mock.patch.dict(runner._STATE, proc=alive, log=log, started=started, run_id='r1'):
            s = runner.status()
        self.assertEqual(s['progress'], 'Thu 03-Dec: 12 of 30 nests solved')
        self.assertTrue(125 <= s['elapsed_s'] <= 135, s['elapsed_s'])
        done = mock.Mock(); done.poll.return_value = 0
        with mock.patch.dict(runner._STATE, proc=done, log=log, started=started, run_id='r1'):
            s = runner.status()
        self.assertEqual((s['progress'], s['elapsed_s']), ('', None))

    @unittest.skipIf(os.name == 'nt', 'nice is POSIX')
    def test_simulation_runs_at_low_priority(self):
        d = tempfile.mkdtemp(); seen = {}
        class P:
            def __init__(self, cmd, **kw): seen.update(cmd=cmd, kw=kw)
            def wait(self): return 0
        with mock.patch.object(subprocess, 'Popen', P):
            runner._sim_proc(dict(python=sys.executable, scheduler_dir=d), d)
        self.assertEqual(os.path.basename(seen['cmd'][0]), 'nice')
        self.assertEqual(seen['cmd'][1:4], ['-n', '10', sys.executable])
        self.assertNotIn('creationflags', seen['kw'])


if __name__ == '__main__':
    unittest.main()
