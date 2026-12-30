"""B4: the clock of a build. <plan folder>/stage_times.json = the seconds of each stage and of the parts of a stage, and how
often the true-shape solver was started and how many nests came from the cache. Information only: nothing reads it to decide
anything, and a clock that cannot write never stops a build.

  total_s, solver_starts, cache_hits, done     the build so far (done: it ran to its end)
  stages [ {stage, seconds, solver_starts, cache_hits, parts [...]} ]    one after the other: their seconds are the total
  a part with "alongside": true ran beside the others (the workbook's recalculation during the release check): not in the sum

solver_starts = nests given to the solver (each starts Nestbolt a few times), the ones that gave no nest too (`failed`:
nothing is kept of those, so whoever asks next starts the solver again). cache_hits = nests that were solved before the
stage began; the build's own total leaves out the nests that the build itself solved in an earlier stage, so it can be less
than its stages together. Both are counted from the lines that nest_sparrow_adapter writes in the file of env NEST_COUNT.

run_thu.py keeps the build's clock; build_xlsx3.py and release_check2.py keep one of their own beside them (PARTS), which
run_thu.py takes in as the parts of their stage."""
import json, os, time

PARTS = 'stage_parts.json'


def counts(path, start=0):
    """(solver starts, how many of them gave no nest, nests taken from the cache, end) of the count file from byte `start` on"""
    try:
        with open(path or '', 'rb') as f:
            f.seek(start); raw = f.read()
    except OSError: return 0, 0, 0, start                        # no nest asked for yet, or not to be read: no build stops for it
    raw = raw[:raw.rfind(b'\n') + 1]                             # whole lines only: a worker may be writing one
    starts = failed = 0; hit, solved = set(), set()
    for ln in raw.decode('utf-8', 'replace').splitlines():
        what, key = (ln.split() + ['', ''])[:2]
        if what == 'hit': hit.add(key)
        elif what in ('solve', 'fail'): starts += 1; failed += what == 'fail'; solved.add(key)
    return starts, failed, len(hit - solved), start + len(raw)


class Clock:
    def __init__(self, out, count=None, key='parts', t0=None):
        """out = the file, written again after every lap (a build that stops leaves what it had); key = its list's name"""
        self.out, self.count, self.key = out, count or os.environ.get('NEST_COUNT'), key
        self.t0 = self.last = time.time() if t0 is None else t0
        self.pos = counts(self.count)[3]; self.first = self.pos; self.laps = []

    def lap(self, name, **more):
        """the stage `name` ends here (it began where the last one ended); more = what else its row says"""
        now = time.time(); s, f, h, self.pos = counts(self.count, self.pos)
        self.laps.append(dict({self.key[:-1]: name, 'seconds': round(now - self.last, 1), 'solver_starts': s, 'cache_hits': h},
                              **({'failed': f} if f else {}), **{k: v for k, v in more.items() if v}))
        self.last = now; self.write()

    def alongside(self, name, seconds):
        """a part that ran beside the laps"""
        self.laps.append({self.key[:-1]: name, 'seconds': round(seconds, 1), 'alongside': True})

    def write(self, **more):
        s, f, h, _ = counts(self.count, self.first)
        d = dict(total_s=round(self.last - self.t0, 1), solver_starts=s, **({'failed': f} if f else {}), cache_hits=h, **more)
        d[self.key] = self.laps
        try:
            with open(self.out + '.tmp', 'w', encoding='utf-8', newline='\n') as fh: json.dump(d, fh, ensure_ascii=False, indent=1)
            os.replace(self.out + '.tmp', self.out)
        except OSError as e: print('stage times not written:', e)


def parts(folder, clear=False):
    """the parts a child program left in `folder` ([] when none); clear = before it starts: never an older run's"""
    p = os.path.join(folder, PARTS)
    try:
        if clear: os.path.exists(p) and os.remove(p); return []
        with open(p, encoding='utf-8') as f: return json.load(f)['parts']
    except (OSError, ValueError, KeyError): return []
