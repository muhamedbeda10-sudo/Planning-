"""P1 to P8 on the pieces of the programs really cut. They are private and are not in the repository: this file names none of
them. Runs only with NESTLAB_FIXTURES (see test_g1_factory.py); with NESTBOLT the true-shape engine lays them too."""
import glob
import math
import os
import sys
import tempfile
import unittest
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from functools import reduce

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(os.path.dirname(HERE)))
sys.path.insert(0, HERE)

from cypnest import programs                                           # noqa: E402
from nestlab.place import InHoles, Job, Need, Nestbolt, Rectangles, Run, metrics, run, settle, write_sheet        # noqa: E402
from nestlab.rules import Layout, Margins, Profile, validate           # noqa: E402
from test_g1_factory import FIXTURES                                   # noqa: E402

ENGINE = os.path.isfile(os.environ.get('NESTBOLT', ''))


def task(path):
    """The job a program was made for, with the margin it was cut with, and the program itself as a run."""
    sheets = list(programs(path))
    often = reduce(math.gcd, (n for _, n, _ in sheets))
    shapes, count, margin = {}, Counter(), 3.0
    for _, n, l in sheets:
        for p in l.pieces:
            shapes.setdefault(p.shape.name, p.shape); count[p.shape.name] += n // often
            x1, y1, x2, y2 = p.polygon.bounds
            margin = min(margin, x1, y1, l.sheet.length - x2, l.sheet.width - y2)
    profile = Profile('as cut', Margins.all(math.floor(margin * 100) / 100))
    job = Job(sheets[0][2].sheet, [Need(shapes[n], count[n]) for n in sorted(count)], profile)
    reports = tuple(validate(Layout(l.sheet, l.pieces), profile) for _, n, l in sheets for _ in range(n // often))
    return job, Run(job, 'operator', '', 0, 0.0, 0.0, True, reports, {})


def judge(path):
    """What is wrong with any engine on this job, as text; and the number of sheets of each."""
    job, cut = task(path)
    engines = [Rectangles(), *([Nestbolt(), InHoles(Nestbolt())] if ENGINE else [])]
    bad, count = [], [len(cut.reports)]
    drawn = metrics(cut).drawn_length
    with tempfile.TemporaryDirectory() as d:
        for r in [cut, *(run(job, e, budget=5.0) for e in engines)]:
            if r is not cut: count.append(len(r.reports))
            for s in (r, settle(r)):
                m = metrics(s)
                if not s.ok: bad.append(f'{r.engine}: {s.record()}')
                if abs(m.drawn_length - drawn) > 1e-6 * drawn: bad.append(f'{r.engine}: the contours are not as long as before')
                if not 0 < m.cut_length <= m.drawn_length: bad.append(f'{r.engine}: {m.row()}')
            for k, x in enumerate(s.reports[:3]):
                for once in (False, True): write_sheet(x, os.path.join(d, f'{k}.dxf'), once)
    return bad, count


@unittest.skipUnless(FIXTURES and os.path.isdir(FIXTURES), 'NESTLAB_FIXTURES is not set: no private drawings to read')
class FactoryJobs(unittest.TestCase):
    def test_every_job(self):
        paths = sorted(glob.glob(os.path.join(glob.escape(FIXTURES), '**', '*.nsds'), recursive=True))
        self.assertTrue(paths)
        with ProcessPoolExecutor(min(4, os.cpu_count() or 1)) as pool:
            for path, (bad, count) in zip(paths, pool.map(judge, paths)):
                with self.subTest(file=os.path.basename(path)):
                    self.assertEqual(bad, [])
                    self.assertLessEqual(min(count[1:]), count[0] + 1)                    # never far from what was cut


if __name__ == '__main__':
    unittest.main()
