# Test of the D073 erp.py fix: an FB whose BOM is printed on its own (before the FA tree) AND again inside the FA tree is read once.
#   python tests/test_erp_parse.py            synthetic BOM text + the real txt_14006E16M16.txt (when present next to the scripts)
# Exit code 0 = pass.
import os, sys, tempfile, collections
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE); sys.path.insert(0, ROOT)
from erp import parse

TXT = """\
[FB-052-00003D15] LV Link Box (4500A Monoblock) With Gasket-365x820         1.0000 PC
  [108-00018D11] LINK BOX CAUTION PLATE                                     1.0000 PC
  [FB-052-00003S14] LV Link Box (4500A Monoblock) With Gasket-462x926_SM    1.0000 PC
    [C-SHR-003] HR Sheet 1220x2440x3mm                                      0.5509 PC
[FB-052-00009D11] Spare box printed only on its own                         1.0000 PC
  [C-SHR-002] HR Sheet 1220x2440x2mm                                        0.1000 PC
  [FA-11111E11M11] FA_XMR_TEST                                              1.0000 PC
    [FB-022-11111E11M11] TN_XMR_TEST                                        1.0000 PC
       [C-SHR-005] HR Sheet 5mm- 1220x2440mm                                1.2000 PC
    [FB-052-00003D15] LV Link Box (4500A Monoblock) With Gasket-365x820     1.0000 PC
       [108-00018D11] LINK BOX CAUTION PLATE                                1.0000 PC
       [FB-052-00003S14] LV Link Box (4500A Monoblock) With Gasket-462x926_SM 1.0000 PC
         [C-SHR-003] HR Sheet 1220x2440x3mm                                 0.5509 PC
"""


def codes(fn):
    return collections.Counter(n['code'] for n in parse(fn))


def test_erp_parse():
    with tempfile.TemporaryDirectory() as d:
        f = os.path.join(d, 'txt_11111E11M11.txt'); open(f, 'w').write(TXT)
        c = codes(f); out = parse(f)
        assert c['FB-052-00003D15'] == 1 and c['FB-052-00003S14'] == 1, c                    # printed twice -> read once (FA copy)
        assert c['FB-052-00009D11'] == 1, c                                                  # printed only outside the FA tree -> kept
        assert c['FB-022-11111E11M11'] == 1, c
        s14 = [n for n in out if n['code'] == 'FB-052-00003S14'][0]
        assert s14['in_fa'] and s14['mat'] == [('C-SHR-003', 'HR Sheet 1220x2440x3mm', 0.5509, 'PC')], s14  # its sheet once
    real = os.path.join(ROOT, 'txt_14006E16M16.txt')
    if os.path.exists(real):
        c = codes(real); dup = {k: v for k, v in c.items() if v > 1}
        assert not dup, f'14006E16M16 FBs read more than once: {dup}'
        assert c['FB-052-00003D15'] == 1, c
    print('PASS test_erp_parse' + (' (+ txt_14006E16M16)' if os.path.exists(real) else ''))


if __name__ == '__main__':
    test_erp_parse()
