"""D085-D087 Production-Control as the one source of machines, actual cuts and the weekly plan (a fake main app here)."""
import json, os, sys, tempfile, threading, unittest, urllib.error, urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
APP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, APP)
import app  # noqa: E402
from core import capacity, library, main_app as M, runner as R  # noqa: E402

KEY = 'test-key-123'
MACHINES = [dict(planCode='BOD1', name='Bodor 3K (B4-10)', dept='Cut', center='Cutting', thkMinMm=1, thkMaxMm=16, lines=['TR', 'LV'], active=True),
            dict(planCode='BOD2', name='Bodor 6K', dept='Cut', center='Cutting', thkMinMm=1, thkMaxMm=20, lines=['TR'], active=False),
            dict(planCode='NEW1', name='New laser', dept='Cut', center='Cutting', thkMinMm=None, thkMaxMm=None, lines=['LV'], active=True),
            dict(planCode=None, name='Welding robot', dept='Welding', center='Line', lines=['TR'], active=True)]


def _models(n):
    import csv
    return [r['model_id'] for r in csv.DictReader(open(os.path.join(app.CFG['library_root'], '10_TX_Library', 'tx_models.csv'), encoding='utf-8-sig'))][:n]


def _week():
    m = _models(2)
    return {'week': 49, 'start': '2026-11-29', 'end': '2026-12-05', 'ovenDays': ['2026-11-30', '2026-12-01'],
            'rows': [{'model': m[0], 'so': 'SO1', 'mo': 'MO1', 'total': 15, 'days': {'2026-11-30': {'CF': 10, 'TC': 10, 'TN': 10, 'CB': 10},
                                                                                     '2026-12-01': {'CF': 5, 'TC': 5, 'TN': 5}}},
                     {'model': m[1], 'so': 'SO2', 'mo': 'MO2', 'total': 30, 'days': {}, 'balance': {'CF': 26, 'TN': 7, 'TC': 7, 'fromWeek': 48}}]}


def _fake_pc():
    class H(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.headers.get('X-Planning-Key') != KEY:
                return self._out(403, {'error': 'key'})
            if self.path == '/api/planning/machines':
                return self._out(200, MACHINES)
            if self.path == '/api/planning/weekly-plan':
                return self._out(200, _week())
            self._out(404, {})

        def _out(self, code, body):
            b = json.dumps(body).encode(); self.send_response(code); self.send_header('Content-Length', str(len(b))); self.end_headers(); self.wfile.write(b)

        def log_message(self, *a): pass
    s = ThreadingHTTPServer(('127.0.0.1', 0), H); threading.Thread(target=s.serve_forever, daemon=True).start()
    return s


class MainAppTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pc = _fake_pc()

    @classmethod
    def tearDownClass(cls):
        cls.pc.shutdown(); cls.pc.server_close()

    def setUp(self):
        self.env = {k: os.environ.get(k) for k in ('ATC_APP_URL', 'PLANNING_SHARED_KEY')}
        os.environ['ATC_APP_URL'] = f'http://127.0.0.1:{self.pc.server_address[1]}'
        os.environ['PLANNING_SHARED_KEY'] = KEY
        M._CACHE.clear()

    def tearDown(self):
        for k, v in self.env.items():
            if v is None: os.environ.pop(k, None)
            else: os.environ[k] = v
        M._CACHE.clear()

    def test_not_connected_keeps_library(self):
        os.environ.pop('PLANNING_SHARED_KEY')
        t = library.get_table(app.CFG, 'machines')
        self.assertEqual(t['source'], 'library'); self.assertEqual(t['readonly_columns'], [])
        self.assertIn('BOD1', [r['machine_id'] for r in t['rows']])

    def test_machines_from_plant_setup(self):
        t = library.get_table(app.CFG, 'machines')
        self.assertEqual(t['source'], 'Production Control')
        by = {r['machine_id']: r for r in t['rows']}
        self.assertEqual(sorted(by), ['BOD1', 'BOD2', 'NEW1'])            # no planning code -> not a planning machine
        self.assertEqual(by['BOD1']['machine_name'], 'Bodor 3K (B4-10)')
        self.assertEqual(by['BOD1']['thickness_range_mm'], '1-16')
        self.assertEqual(by['BOD1']['hours_per_day'], '22')                # capacity stays the library's
        self.assertEqual(by['BOD2']['active'], 'no')
        self.assertIn('machine_name', t['readonly_columns'])
        self.assertTrue(any('NEW1' in n for n in t['notes']))               # no capacity in the library
        self.assertTrue(any('left out' in n and 'HEG' in n for n in t['notes']))

    def test_capacity_inactive_machine_has_no_hours(self):
        lib = capacity.library(app.CFG)
        plan = dict(days=['30-Nov Mon'], issue={}, fins=[], profiles=[], finished=[])
        out = capacity.compute(plan, lib, {'30-Nov Mon': {a: 30 for a in capacity.ASSY}}, {'30-Nov Mon': {'Bodor 2': 5}})
        cell = next(c for c in out['cells'] if c['resource'] == 'BOD2')
        self.assertEqual(cell['capacity'], 0.0)
        self.assertTrue(any('Not active' in n for n in out['notes']))

    def test_wrong_key_falls_back_with_reason(self):
        os.environ['PLANNING_SHARED_KEY'] = 'wrong'
        rows, src, notes = M.merge_machines([{'machine_id': 'BOD1'}])
        self.assertEqual(src, 'library'); self.assertIn('403', notes[0])

    def test_weekly_plan_as_demand_file(self):
        d = tempfile.mkdtemp(); inbox = R.inbox; R.inbox = lambda: d
        try:
            a = R.demand_from_main_app(app.CFG)
            self.assertTrue(a['new']); self.assertEqual(a['rows'], 2)
            b = R.demand_from_main_app(app.CFG)
            self.assertEqual(b['id'], a['id']); self.assertFalse(b['new'])        # same plan again: no second copy
            pv = R.preview(app.CFG, a['id'])
            self.assertTrue(pv['ok'], pv)
            self.assertEqual(pv['weekly']['week'], 49); self.assertEqual(pv['weekly']['balances'], 1)
            self.assertEqual(pv['totals']['CF'], 10 + 5 + 26)
        finally:
            R.inbox = inbox

    def test_actuals_only_from_production_control(self):
        s = ThreadingHTTPServer(('127.0.0.1', 0), app.H); threading.Thread(target=s.serve_forever, daemon=True).start()
        url = f'http://127.0.0.1:{s.server_address[1]}/api/plan/actuals'

        def post(headers):
            req = urllib.request.Request(url, data=json.dumps({'path': '90_Plans/none/x.xlsx', 'cuts': []}).encode(),
                                         headers=dict({'Content-Type': 'application/json'}, **headers), method='POST')
            try:
                return urllib.request.urlopen(req, timeout=10).status
            except urllib.error.HTTPError as e:
                return e.code
        try:
            self.assertEqual(post({'X-Forwarded-Prefix': '/planning'}), 401)          # no key: refused at the door (H1)
            # a browser through Production Control's proxy: the proxy adds the key and the person's id -> read-only here
            self.assertEqual(post({'X-Forwarded-Prefix': '/planning', 'X-Planning-Key': KEY, 'X-Atc-User-Id': '7'}), 403)
            # spec #124: nothing posts them, Production Control neither -- the planner reads them live (pull_actuals)
            self.assertEqual(post({'X-Planning-Key': KEY}), 403)
            os.environ.pop('PLANNING_SHARED_KEY')
            self.assertNotEqual(post({}), 403)                                       # planner alone: Beda enters them
        finally:
            s.shutdown(); s.server_close()


class ChunkedBodyTest(unittest.TestCase):
    """03-12: a proxy may send the body chunked (no Content-Length); the planner must read it"""
    def test_chunked_post(self):
        import http.client
        s = ThreadingHTTPServer(('127.0.0.1', 0), app.H); threading.Thread(target=s.serve_forever, daemon=True).start()
        env = os.environ.pop('PLANNING_SHARED_KEY', None)
        try:
            body = json.dumps({'path': '90_Plans/none/x.xlsx', 'cuts': []}).encode()
            c = http.client.HTTPConnection('127.0.0.1', s.server_address[1], timeout=10)
            c.putrequest('POST', '/api/plan/actuals'); c.putheader('Transfer-Encoding', 'chunked'); c.putheader('Content-Type', 'application/json')
            c.endheaders()
            for i in range(0, len(body), 7):
                part = body[i:i + 7]; c.send(b'%x\r\n%s\r\n' % (len(part), part))
            c.send(b'0\r\n\r\n')
            r = c.getresponse(); out = json.loads(r.read())
            self.assertEqual(r.status, 404, out)      # the body was read: the unknown plan path, not a missing 'path' key
            self.assertNotIn("'path'", out.get('error', ''))
        finally:
            if env is not None: os.environ['PLANNING_SHARED_KEY'] = env
            s.shutdown(); s.server_close()


class KeepAliveTest(unittest.TestCase):
    """PC 03-12: HTTP/1.1 keep-alive; a body the route does not read never spoils the next request; /api/busy"""
    def test_one_connection_many_requests(self):
        import http.client
        s = ThreadingHTTPServer(('127.0.0.1', 0), app.H); threading.Thread(target=s.serve_forever, daemon=True).start()
        try:
            c = http.client.HTTPConnection('127.0.0.1', s.server_address[1], timeout=10)
            got = []
            socks = []
            for m, p, b in (('GET', '/api/busy', None), ('POST', '/api/nope', b'x' * 5000), ('POST', '/api/run/start', b'{bad'),
                            ('GET', '/api/busy', b'a GET with a body')):
                c.request(m, p, body=b); r = c.getresponse(); got.append((r.status, r.version, r.read()))
                socks.append(c.sock)
            self.assertEqual([g[:2] for g in got], [(200, 11), (404, 11), (400, 11), (200, 11)])
            self.assertTrue(all(x is socks[0] for x in socks))     # the same connection served all four
            self.assertEqual(json.loads(got[0][2])['busy'], False)
        finally:
            s.shutdown(); s.server_close()


if __name__ == '__main__':
    unittest.main()
