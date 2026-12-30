"""B5: the release check names the blocks that were nested as rectangles (nest_blocks.csv, column `fallback`) under item 11, and
its verdict stays what it was. Usage: python -m pytest 97_App/engine/plan_build/tests/test_fallback_warning.py"""
import ast, collections, contextlib, io, os, sys, tempfile, unittest
import pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); PLAN = os.path.join(HERE, '..', 'plan'); APP = os.path.join(HERE, '..', '..', '..')
sys.path.insert(0, APP)
from core.plans import parse_check
SRC = open(os.path.join(PLAN, 'release_check2.py'), encoding='utf-8').read()


def warnings(nbk):
    fn = next(n for n in ast.parse(SRC).body if isinstance(n, ast.FunctionDef) and n.name == 'fallback_warnings')
    g = {}; exec(compile(ast.Module([fn], []), 'release_check2', 'exec'), g); return g['fallback_warnings'](nbk)


def verdict(warn, **bad):
    """the check's own printed verdict for these warnings -> (the text, as the app reads it)"""
    g = dict(res=collections.OrderedDict((k, bad.get(f'i{k}', [])) for k in range(1, 14)), NAMES=dict.fromkeys(range(1, 14), 'x'), warn=warn)
    lines = SRC.split('\n'); i = lines.index('ok = True'); j = next(k for k in range(i, len(lines)) if lines[k].startswith('for t, x in info'))
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        exec('\n'.join(lines[i:j]), g); print('RELEASE', 'OK' if g['ok'] else 'BLOCKED')
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, 'c.txt'); open(p, 'w').write(out.getvalue()); return out.getvalue(), parse_check(p)


BLOCKS = pd.DataFrame(dict(day=['01-Dec Tue', '01-Dec Tue', '02-Dec Wed'], block=['A', 'B', 'C'], fallback=['', 'true-shape nest timed out', float('nan')]))


class Fallback(unittest.TestCase):
    def test_the_block_is_named_and_the_verdict_unchanged(self):
        w = warnings(BLOCKS); self.assertEqual(len(w), 2)
        self.assertIn('1 of 3 blocks', w[0]); self.assertEqual(w[1], 'WARNING 01-Dec Tue, block B: true-shape nest timed out')
        text, said = verdict({11: w}); plain = verdict({})[1]
        self.assertEqual((said['verdict'], said['passed'], said['total']), ('RELEASE OK', 13, 13)); self.assertEqual(plain['verdict'], said['verdict'])
        self.assertEqual(said['items'][10], dict(n=11, status='PASS', text='x', detail=w))      # the plan's release check shows them under item 11

    def test_the_check_reads_the_blocks_it_checked(self): self.assertIn('    warn[11] = fallback_warnings(NBk)\n', SRC)      # the function is of no use when the check does not ask it

    def test_a_failure_stays_a_failure_and_comes_first(self):
        said = verdict({11: warnings(BLOCKS)}, i11=[('B', 'overlap')])[1]
        self.assertEqual(said['verdict'], 'RELEASE BLOCKED'); self.assertIn('overlap', said['items'][10]['detail'][0])

    def test_nothing_to_say(self):
        self.assertEqual(warnings(BLOCKS.assign(fallback='')), []); self.assertEqual(warnings(BLOCKS.drop(columns='fallback')), [])


if __name__ == '__main__':
    unittest.main()
