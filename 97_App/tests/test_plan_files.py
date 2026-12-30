"""The plan page's files beside its Excel (the workbook's PDF, the stage times, the late list, the lines counted once) and the
read-only tables of the library."""
import json, os, sys, tempfile, threading, unittest, urllib.error, urllib.parse, urllib.request
from http.server import ThreadingHTTPServer
from unittest import mock
import openpyxl
APP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, APP)
import app  # noqa: E402

FILES = {'pdf': '_run/plan/ftest/pdf/Cutting_Plan_TX_A_v1.pdf', 'stage_times': 'stage_times.json', 'late': 'late.csv', 'backlog_same': 'backlog_same.csv'}


class PlanFiles(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory(); self.addCleanup(t.cleanup); self.root = t.name
        self.folder = os.path.join(self.root, '90_Plans', 'A [1]'); self.rel = '90_Plans/A [1]/Cutting_Plan_TX_A_v1.xlsx'
        os.makedirs(self.folder); wb = openpyxl.Workbook()
        for n in ('Data_Bodor', 'Data_Units', 'Data_Sets'): wb.create_sheet(n).append(['Day', 'Model (BOM)'])
        wb.save(os.path.join(self.root, self.rel))
        env = {k: v for k, v in os.environ.items() if k != 'PLANNING_SHARED_KEY'}
        for p in (mock.patch.dict(os.environ, env, clear=True), mock.patch.object(app, 'CFG', dict(app.CFG, library_root=self.root))): p.start(); self.addCleanup(p.stop)
        s = ThreadingHTTPServer(('127.0.0.1', 0), app.H); threading.Thread(target=s.serve_forever, daemon=True).start()
        self.addCleanup(s.server_close); self.addCleanup(s.shutdown); self.base = f'http://127.0.0.1:{s.server_address[1]}/planning'

    def get(self, at, **q):
        try:
            with urllib.request.urlopen(f'{self.base}{at}?{urllib.parse.urlencode(q)}', timeout=10) as r: return r.status, r.read()
        except urllib.error.HTTPError as e: return e.code, e.read()

    def files(self):
        code, b = self.get('/api/plan', path=self.rel); self.assertEqual(code, 200, b)
        return json.loads(b)['files']

    def test_each_is_listed_when_it_is_there_and_downloads(self):
        self.assertEqual(self.files(), [])
        for n, (fid, rel) in enumerate(FILES.items(), 1):          # one after the other: the Excel does not change, so an answer kept from before must not hide them
            p = os.path.join(self.folder, rel); os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, 'wb') as f: f.write(fid.encode())
            fs = self.files(); self.assertEqual(len(fs), n)
            x = next(x for x in fs if x['id'] == fid)
            self.assertEqual((x['name'], x['size'], x['path']), (os.path.basename(rel), len(fid), f'90_Plans/A [1]/{rel}'))
            self.assertEqual(self.get('/api/download', path=x['path']), (200, fid.encode()))

    def test_the_library_tables(self):
        os.makedirs(os.path.join(self.root, '02_Machines')); os.makedirs(os.path.join(self.root, '10_TX_Library'))
        for rel, text in (('02_Machines/machines.csv', 'machine_id,active\nBodor 1,yes\n'), ('10_TX_Library/tx_models.csv', 'model_id,status\nM1,COMPLETE\n')):
            with open(os.path.join(self.root, rel), 'w', encoding='utf-8') as f: f.write(text)
        code, b = self.get('/api/library/tables'); self.assertEqual((code, [t['id'] for t in json.loads(b)]), (200, ['models', 'machines']))
        code, b = self.get('/api/library/table', name='models'); t = json.loads(b)
        self.assertEqual((code, t['columns'], t['rows']), (200, ['model_id', 'status'], [dict(model_id='M1', status='COMPLETE')]))
        self.assertEqual(self.get('/api/library/table', name='machines')[0], 200)
        for name in ('none', '../config', 'tx_models.csv'): self.assertEqual(self.get('/api/library/table', name=name)[0], 404, name)
        self.assertEqual(self.get('/api/library/table')[0], 400)


if __name__ == '__main__':
    unittest.main()
