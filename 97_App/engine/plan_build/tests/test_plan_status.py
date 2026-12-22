# Test of the D073 plan-status fix (release item 7): the Summary 'BOM status' text of every model in the library carries the
# model's gap count (rows of tx_gaps.csv) in the form release_check2.py item 7 reads, also for 'part list missing' models
# (dry-type 64024 / 64025) that before showed no count.
#   python tests/test_plan_status.py          library = CL_ROOT (default: the library this plan_build belongs to)
# Exit code 0 = pass.
import ast, os, re, sys
HERE = os.path.dirname(os.path.abspath(__file__)); PLAN = os.path.join(os.path.dirname(HERE), 'plan'); sys.path.insert(0, PLAN)
import pandas as pd
import clroot as _CLR


def func(path, name):
    """The source of one top-level function of a plan script (the scripts run on import, so they are not imported)."""
    src = open(path, encoding='utf-8').read(); tree = ast.parse(src)
    node = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == name)
    ns = {'re': re}; exec(compile(ast.Module([node], []), path, 'exec'), ns); return ns[name]


def item7_pattern(path):
    src = open(path, encoding='utf-8').read()
    m = re.search(r"mm = re\.search\(r'(.+?)', shown\)", src); assert m, 'item 7 pattern not found in release_check2.py'
    return re.compile(m.group(1))


def test_plan_status():
    status_text = func(os.path.join(PLAN, 'build_xlsx3.py'), 'status_text'); pat = item7_pattern(os.path.join(PLAN, 'release_check2.py'))
    for st, n, want in [('COMPLETE', 0, 'Complete'), ('PARTIAL - 4 item(s) estimated/to confirm', 5, 'Partial - 5 parts estimated'),
                        ('PARTIAL - part list missing for some assemblies', 2, 'Partial - part list missing for some assemblies - 2 gaps'),
                        ('MISSING (no BOM)', 1, 'MISSING (no BOM) - 1 gaps')]:
        assert status_text(st, n) == want, (st, status_text(st, n))
    M = pd.read_csv(_CLR.CL + '/10_TX_Library/tx_models.csv'); G = pd.read_csv(_CLR.CL + '/10_TX_Library/tx_gaps.csv')
    ng = G.groupby(G.columns[0]).size(); bad = []
    for m, st in zip(M.model_id, M.status.astype(str)):
        shown = status_text(st, int(ng.get(m, 0)))
        if st == 'COMPLETE': continue
        x = pat.search(shown)
        if not x or int(x.group(1)) != int(ng.get(m, 0)): bad.append((m, st, shown))
    assert not bad, f'{len(bad)} models not flagged with their gap count: {bad[:5]}'
    print(f'PASS test_plan_status ({len(M)} models, library {_CLR.CL})')


if __name__ == '__main__':
    test_plan_status()
