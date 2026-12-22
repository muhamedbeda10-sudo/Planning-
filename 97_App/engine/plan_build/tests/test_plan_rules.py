# Test of the D073 plan-engine rules found by the W49 release check (second round):
#   canon_name   '(1KV_4500A) Non magnetic plate' -> 'Non magnetic plate (1KV_4500A)'; nesting.norm and release_check2.bname agree
#   has_len      bar stock length ('8mm x 6mtr') is not a cut length (D047 note), real lengths still count
#   merge        identical Bodor parts of one model + plan group = one plan row, qty summed (71049E11M11 bracket x 3 cable boxes)
#   outline      a borrowed outline is nested at the plan size (nest_sparrow_adapter._part)
#   python tests/test_plan_rules.py          exit code 0 = pass
import ast, os, re, sys
HERE = os.path.dirname(os.path.abspath(__file__)); PLAN = os.path.join(os.path.dirname(HERE), 'plan'); sys.path.insert(0, PLAN)
import pandas as pd


def funcs(path, names):
    src = open(path, encoding='utf-8').read(); tree = ast.parse(src); ns = {'re': re}
    for n in tree.body:
        if isinstance(n, ast.FunctionDef) and n.name in names: exec(compile(ast.Module([n], []), path, 'exec'), ns)
    return ns


def test_plan_rules():
    pp = os.path.join(PLAN, 'plan.py'); ns = funcs(pp, {'canon_name', 'has_len'})
    cn, hl = ns['canon_name'], ns['has_len']
    assert cn('(1KV_4500A) Non magnetic plate') == 'Non magnetic plate (1KV_4500A)'
    assert cn('(A) Pressing Beam Stiffener') == '(A) Pressing Beam Stiffener' and cn('Bracket') == 'Bracket'
    nz = funcs(os.path.join(PLAN, 'nesting.py'), {'canon_name', 'norm'})
    assert nz['norm']('(1KV_4500A) Non magnetic plate') == nz['norm']('Non magnetic plate (1KV_4500A)')
    bn = funcs(os.path.join(PLAN, 'release_check2.py'), {'bname'} | {'PULLTAG'})
    src = open(os.path.join(PLAN, 'release_check2.py'), encoding='utf-8').read()
    bn['PULLTAG'] = re.search(r"PULLTAG = '([^']+)'", src).group(1) if re.search(r"PULLTAG = '([^']+)'", src) else ' - pull-ahead from '
    assert bn['bname']('(1KV_4500A) Non magnetic plate') == bn['bname']('Non magnetic plate (1KV_4500A) (810×270)')
    assert not hl('Rod/Pipe', 'Fin supporting rod Plain Round Rod 8mm x 6mtr', '')
    assert hl('Rod', 'Ø8 x 120', '') and hl('Rod/Pipe', 'Ø8 x 6000', '') and hl('Flat bar', '5 x 50 x 300', '')
    # merge block of plan.py on a small frame
    L = open(pp, encoding='utf-8').read().split('\n'); i = next(k for k, l in enumerate(L) if l.startswith('_K='))
    code = '\n'.join(L[i:i + 5])
    P = pd.DataFrame(dict(model=['M'] * 4, grp=['CB'] * 4, part=['Bracket', 'Bracket', 'Bracket', 'Body'], L_mm=[90.0] * 3 + [500.0],
                          W_mm=[50.0] * 3 + [300.0], thk_mm=[5.0] * 4, material=['MS HR'] * 4, machine=['Bodor laser'] * 4,
                          kind=['Sheet part'] * 4, qty_per_unit=[6.0, 6.0, 6.0, 1.0], fb=['A', 'B', 'C', 'A']))
    g = {'P': P, 'pd': pd}; exec(code, g); P2 = g['P']
    assert len(P2) == 2 and float(P2[P2.part == 'Bracket'].qty_per_unit.iloc[0]) == 18.0, P2
    # outline scaled to the plan size
    import nest_sparrow_adapter as AD
    o = {'outer': [[0, 0], [688, 0], [688, 1406], [0, 1406]], 'holes': []}
    pt = AD._part(o, 1426.0, 678.0, 'k'); x0, y0, x1, y1 = pt.poly.bounds
    assert abs(max(x1 - x0, y1 - y0) - 1426) < 0.01 and abs(min(x1 - x0, y1 - y0) - 678) < 0.01, pt.poly.bounds
    print('PASS test_plan_rules (canon name, bar stock length, merge of identical parts, outline at plan size)')


if __name__ == '__main__':
    test_plan_rules()
