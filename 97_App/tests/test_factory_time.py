"""#258, #439 (ADR 0045): the planner's dates are the plant's (Riyadh), not UTC: a build between midnight and 03:00
Riyadh printed the day before. The image sets TZ=Asia/Riyadh with tzdata; every date the planner and its engine print
comes from the local clock (datetime.now / date.today), so the zone of the process decides the day."""
import os, subprocess, sys, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))      # planner/


class FactoryTime(unittest.TestCase):
    def test_the_image_runs_on_riyadh_time(self):
        src = open(os.path.join(ROOT, 'Dockerfile'), encoding='utf-8').read()
        self.assertRegex(src, r'\bTZ=Asia/Riyadh\b')
        self.assertRegex(src, r'apt-get install[^\n]*\btzdata\b')

    @unittest.skipUnless(os.path.exists('/usr/share/zoneinfo/Asia/Riyadh'), 'no tz database here')
    def test_half_past_midnight_in_riyadh_is_already_the_next_day(self):
        code = ('import datetime as dt; u = dt.datetime(2027, 1, 10, 21, 30, tzinfo=dt.timezone.utc); '
                'print(u.astimezone().date())')                                           # 00:30 Riyadh (UTC+3)
        out = subprocess.run([sys.executable, '-c', code], env=dict(os.environ, TZ='Asia/Riyadh'),
                             capture_output=True, text=True, check=True).stdout.strip()
        self.assertEqual(out, '2027-01-11')


if __name__ == '__main__':
    unittest.main()
