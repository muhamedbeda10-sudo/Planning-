"""L004: /api/download, /api/image and the other calls that take a file's path reach the plans and the free nestings, whose
files the screens offer, and nothing else of the app's data: the database, the uploads, the lists and the logs stay in."""
import os, sys, tempfile, threading, unittest, urllib.error, urllib.parse, urllib.request
from http.server import ThreadingHTTPServer
from unittest import mock
APP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, APP)
import app  # noqa: E402

OFFERED = ('90_Plans/TX_W1/Cutting_Plan_TX_W1.xlsx', '90_Plans/TX_W1/nest/sheet_1.png',
           '97_App/data/free_nest/F1/out/nest_dxf/ALL_DXF.zip', '97_App/data/free_nest/F1/out/sheet_1.png')
KEPT = ('97_App/data/atc.db', '97_App/data/atc.db-wal', '97_App/data/app_runs.csv', '97_App/data/demand_inbox/week.xlsx',
        '97_App/data/nest_lab/decisions.json', '97_App/data/free_nest_old/x.txt', '97_App/config.json', '98_Backup/atc.db')


class DownloadPaths(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        for f in OFFERED + KEPT:
            p = os.path.join(self.root, *f.split('/'))
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, 'w') as h: h.write(f)
        data = os.path.join(self.root, '97_App', 'data')
        env = {k: v for k, v in os.environ.items() if k != 'PLANNING_SHARED_KEY'}
        for p in (mock.patch.dict(os.environ, env, clear=True), mock.patch.dict(app.CFG, library_root=self.root),
                  mock.patch.object(app, 'APP_DIR', os.path.dirname(data)), mock.patch.object(app.free_nest, 'ROOT', os.path.join(data, 'free_nest'))):
            p.start(); self.addCleanup(p.stop)
        self.s = ThreadingHTTPServer(('127.0.0.1', 0), app.H)
        threading.Thread(target=self.s.serve_forever, daemon=True).start()
        self.addCleanup(self.s.server_close); self.addCleanup(self.s.shutdown)

    def get(self, call, path):
        url = f'http://127.0.0.1:{self.s.server_address[1]}/planning/api/{call}?path=' + urllib.parse.quote(path, safe='')
        try:
            with urllib.request.urlopen(url, timeout=10) as r: return r.status, r.read().decode()
        except urllib.error.HTTPError as e: return e.code, e.read().decode()

    def test_the_files_the_screens_offer(self):
        for call in ('download', 'image'):
            for f in OFFERED: self.assertEqual(self.get(call, f), (200, f))

    def test_nothing_else_of_the_data(self):
        for call in ('download', 'image'):
            for f in KEPT:
                for way in (f, os.path.join(self.root, *f.split('/')), '90_Plans/../' + f, '97_App/data/free_nest/../../../' + f):
                    code, body = self.get(call, way)
                    self.assertEqual(code, 404, (call, way)); self.assertNotEqual(body, f)


if __name__ == '__main__':
    unittest.main()
