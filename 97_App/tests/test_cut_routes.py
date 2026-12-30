"""E5: the actual cuts by a file over the server: the template, the trial and the writing of it (rules: test_cut_import.py)."""
import http.client, io, json, os, sys, tempfile, threading, unittest, zipfile
from http.server import ThreadingHTTPServer
from unittest import mock
APP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, APP)
import openpyxl  # noqa: E402
import app  # noqa: E402
from core import backlog, db  # noqa: E402

XLSX = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'


class CutRoutes(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory(); self.addCleanup(t.cleanup)
        for p in (mock.patch.dict(os.environ, ATC_DB_PATH=os.path.join(t.name, 'atc.db')), mock.patch.object(app, '_TL', threading.local())): p.start(); self.addCleanup(p.stop)
        self.c = db.open_db(); self.addCleanup(self.c.close)
        with open(os.path.join(t.name, 'demand_all.csv'), 'w', encoding='utf-8') as f:
            f.write('model,so,mo,assy,open_units,source,due,kind\nM1,S1,0042,TC,4,weekly plan,2026-12-05,new\nM1,S1,0042,TN,4,weekly plan,2026-12-05,new\n')
        backlog.record_plan(self.c, 'R1', t.name)
        self.s = ThreadingHTTPServer(('127.0.0.1', 0), app.H); threading.Thread(target=self.s.serve_forever, daemon=True).start()
        self.addCleanup(self.s.server_close); self.addCleanup(self.s.shutdown)

    def ask(self, method, path, body=None, **headers):
        c = http.client.HTTPConnection('127.0.0.1', self.s.server_address[1], timeout=20)
        try:
            c.request(method, '/planning/api/plan/cuts' + path, body, headers); r = c.getresponse(); raw = r.read()
            return r.status, raw if r.headers['Content-Type'] == XLSX else json.loads(raw), r.headers
        finally: c.close()

    def filled(self, *cut):
        code, raw, h = self.ask('GET', '/template?plan=R1'); self.assertEqual((code, h['Content-Disposition']), (200, 'attachment; filename="Actual_cuts_R1.xlsx"'))
        wb = openpyxl.load_workbook(io.BytesIO(raw)); ws = wb.active; col = [c.value for c in ws[1]].index('cut') + 1
        for i, n in enumerate(cut, 2): ws.cell(i, col).value = n
        out = io.BytesIO(); wb.save(out)
        return out.getvalue()

    def cuts(self): return [r[0] for r in self.c.execute('SELECT cut_units FROM open_demand WHERE actual_at IS NOT NULL ORDER BY assy')]

    def test_tried_then_written(self):
        f = self.filled(4, 1)
        for q in ('&dry_run=true', ''):
            code, r, _ = self.ask('POST', '?plan=R1' + q, f); self.assertEqual((code, r['ok'], r['applied'], r['units']['cut'], self.cuts()), (200, True, False, 5, []), q)
        code, r, _ = self.ask('POST', '?plan=R1&dry_run=false', f); self.assertEqual((code, r['applied'], r['updated'], self.cuts()), (200, True, 2, [4, 1]))

    def test_a_refused_file(self):
        bad = self.filled(9, None)
        code, r, _ = self.ask('POST', '?plan=R1&dry_run=true', bad); self.assertEqual((code, r['ok'], len(r['errors'])), (200, False, 2))
        code, r, _ = self.ask('POST', '?plan=R1&dry_run=false', bad); self.assertEqual((code, len(r['errors'])), (400, 2)); self.assertRegex(r['error'], r'from 0 to 4.*and 1 more')
        old = self.filled(4, 4); backlog.set_actuals(self.c, 'R1', [dict(model='M1', so='S1', mo='0042', assy=a, cut=2) for a in ('TC', 'TN')])
        code, r, _ = self.ask('POST', '?plan=R1&dry_run=false', old); self.assertEqual((code, r['stale'], self.cuts()), (409, True, [2, 2]))
        code, r, _ = self.ask('POST', '?plan=R1&dry_run=false', b'not a workbook'); self.assertEqual(code, 400); self.assertIn('not an Excel file', r['error'])

    def test_a_file_without_end(self):
        code, r, _ = self.ask('POST', '?plan=R1', b'x' * (1024 * 1024 + 1)); self.assertEqual((code, 'at most 1 MB' in r['error']), (413, True))
        out = io.BytesIO(self.filled(4, 4))
        with zipfile.ZipFile(out, 'a', zipfile.ZIP_DEFLATED) as z: z.writestr('xl/more.xml', b'0' * (21 * 1024 * 1024))
        self.assertLess(len(out.getvalue()), 100000)
        with mock.patch.object(openpyxl, 'load_workbook', side_effect=AssertionError('it was opened')):
            for dry in ('true', 'false'):
                code, r, _ = self.ask('POST', '?plan=R1&dry_run=' + dry, out.getvalue()); self.assertEqual((code, r['ok']), (200 if dry == 'true' else 400, False)); self.assertIn('far larger', r['errors'][0]['error'])
        self.assertEqual(self.cuts(), [])

    def test_what_is_left_out_or_not_known(self):
        f = self.filled(4, 4)
        for m, p, code in (('GET', '/template', 400), ('GET', '/template?plan=R9', 404), ('POST', '?dry_run=true', 400), ('POST', '?plan=R9&dry_run=false', 404),
                           ('POST', '?plan=R1&dry_run=no', 400), ('POST', '?plan=R1&dry_run=', 400), ('POST', '?plan=R1&dry_run=false', 400)):
            self.assertEqual(self.ask(m, p, None if m == 'GET' or p.endswith('=false') and 'R1' in p else f)[0], code, (m, p))
        self.assertEqual(self.ask('POST', '?plan=R1&dry_run=false', f, **{'Sec-Fetch-Site': 'cross-site'})[0], 403)       # another site's page
        self.assertEqual(self.cuts(), [])


if __name__ == '__main__':
    unittest.main()
