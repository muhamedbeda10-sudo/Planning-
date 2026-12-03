# Regression test for the cf_pdf.py title-block fix (D073): a 058 core-assembly table row that shares its text line with the
# drawing title block ("... 10x50x175   0.09   0.28        Rev     Changes ...") must still be read, and the 13 rows the
# old extractor skipped must be in cf_pdf.json.  Usage: python tests/test_cf_pdf.py (exit code 0 = pass)
import os, sys, json
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path[:0] = [ROOT, os.path.dirname(ROOT)]   # cf_pdf.py + bom.py live in 99_Scripts/tx, the texts and cf_pdf.json in plan_build
os.chdir(ROOT)
try:
    import cf_pdf
except ImportError:     # audit 03-12: cf_pdf.py (the PDF extractor) is not shipped with the app, only its cf_pdf.json
    MSG = 'SKIP test_cf_pdf: cf_pdf.py is not in this app (only cf_pdf.json is)'
    if __name__ == '__main__':
        print(MSG); sys.exit(0)
    import pytest
    pytest.skip(MSG, allow_module_level=True)

LINE = ('  3     24   058-40020E11D11 Busbar Clamping Piece                     M.S           10x50x175        0.09      0.28'
        '                                         Rev                                          Changes          ')
MUST = {   # key -> (drawing, item, desc, size, qty)  rows the extractor skipped before the fix
    '058-40020E11M11': [('058-40020E11D11', '24', 'Busbar Clamping Piece', '10x50x175', 3.0)],
    '058-40015E11M11': [('058-40015E11D11', '2', 'Core clamp bridge', '6thx50x100xL450', 2.0)],
    '058-40019E11M11': [('058-40019E11D11', '3', 'HV Pressing beam upper', '5x350x1370', 1.0)],
    '058-60002E13M13': [('058-60002E13D13', '2', 'HV/LV-pressing beam upper assembly', '5thx170x950', 2.0), ('058-60002E13D13', '3', 'Base boot', '5thx80x350', 2.0)],
    '058-60009E12M12': [('058-60009E12D12', '2', 'HV/LV-pressing beam upper assembly', '5thx160x850', 2.0), ('058-60009E12D12', '3', 'Base boot', '5thx80x350', 2.0)],
    '058-60024E11M11': [('058-60024E11D11', '2', 'HV/LV-pressing beam upper assembly', '5thx170x950', 2.0), ('058-60024E11D11', '3', 'Base boot', '5thx80x350', 2.0)],
    '058-60025E11M11': [('058-60025E11D11', '2', 'HV/LV-pressing beam upper assembly', '5thx160x850', 2.0), ('058-60025E11D11', '3', 'Base boot', '5thx80x350', 2.0)],
    '058-60026E11M11': [('058-60026E11D11', '2', 'HV/LV-pressing beam upper assembly', '5thx160x850', 2.0), ('058-60026E11D11', '3', 'Base boot', '5thx80x350', 2.0)],
}


def test_title_block_line():
    assert cf_pdf.RX.search(LINE) is None                     # the old single regex misses it
    r = cf_pdf.rows_of(LINE, '058-40020E11D11')
    assert list(r.values()) == [dict(qty=3.0, item='24', drawing='058-40020E11D11', desc='Busbar Clamping Piece', material='M.S', size='10x50x175')], r


def test_rows_in_json():
    J = json.load(open('cf_pdf.json'))
    n = 0
    for k, rows in MUST.items():
        have = {(r['drawing'], r['item']): r for r in J[k]}
        for drw, item, desc, size, qty in rows:
            r = have[(drw, item)]; n += 1
            assert (r['desc'], r['size'], r['qty']) == (desc, size, qty), (k, r)
    assert n == 13


def test_model_rows_live():   # the same rows straight from the texts (txtp = pypdf text), so a stale json cannot hide a regression
    for k, rows in MUST.items():
        got = {(r['drawing'], r['item']) for r in cf_pdf.model_rows(k[4:])}
        assert all((d, i) in got for d, i, *_ in rows), k


if __name__ == '__main__':
    for n, f in list(globals().items()):
        if n.startswith('test_'): f()
    print('PASS test_cf_pdf')
