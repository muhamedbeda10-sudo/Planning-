"""The app closes the helper Excel of a build (office.py) only when no build and no one-day sheet runs (review 03-12)."""
import os, sys, unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core import runner     # noqa: E402


class HelperTest(unittest.TestCase):
    def test_closed_only_when_no_build_and_no_day_sheet_runs(self):
        office = mock.Mock(); office.end_helpers.return_value = 1
        state = dict(run=True, day_sheet=False, sim=True, busy=True); build = mock.Mock(); build.poll.return_value = None
        with mock.patch.object(runner.os, 'name', 'nt'), mock.patch.object(runner, 'busy', side_effect=lambda: dict(state)), \
                mock.patch.object(runner, '_engine_module', return_value=office), mock.patch.dict(runner._STATE, proc=build):
            self.assertEqual(runner.end_excel_helper({'engine_dir': 'x'}), 0)      # the build still runs
            build.poll.return_value = 0; state.update(day_sheet=True)              # it ended; `run` stays true while its own thread, which calls this, closes it up
            self.assertEqual(runner.end_excel_helper({'engine_dir': 'x'}), 0)      # a one-day sheet uses Excel
            office.end_helpers.assert_not_called()
            state.update(day_sheet=False)                                           # a simulation never uses Excel
            self.assertEqual(runner.end_excel_helper({'engine_dir': 'x'}), 1)
            office.end_helpers.assert_called_once_with(runner.EXCEL_PIDS)

    def test_app_start_warms_excel_then_closes_it(self):
        office = mock.Mock(); office.end_helpers.return_value = 1
        idle = dict(run=False, day_sheet=False, sim=False, busy=False)
        with mock.patch.object(runner.os, 'name', 'nt'), mock.patch.object(runner, 'busy', return_value=idle), \
                mock.patch.object(runner, '_engine_module', return_value=office):
            self.assertEqual(runner.warm_excel({'engine_dir': 'x'}), 1)
            self.assertEqual([c[0] for c in office.method_calls], ['end_helpers', 'warm', 'end_helpers'])   # a leftover first
            office.warm.side_effect = OSError('no Excel')                      # never stops the app's start
            self.assertEqual(runner.warm_excel({'engine_dir': 'x'}), 1)
        with mock.patch.object(runner.os, 'name', 'posix'), mock.patch.object(runner, '_engine_module', return_value=office):
            office.reset_mock(); self.assertEqual(runner.warm_excel({'engine_dir': 'x'}), 0)
            office.warm.assert_not_called()

    def test_never_raises(self):
        with mock.patch.object(runner.os, 'name', 'nt'), mock.patch.object(runner, 'busy', side_effect=OSError('x')):
            self.assertEqual(runner.end_excel_helper({'engine_dir': 'x'}), 0)


if __name__ == '__main__':
    unittest.main()
