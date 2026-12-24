"""Audit DEBT-23 / DEBT-25 (10-12): /api/ping tells Production Control the API contract it speaks; a call without a field
it needs is a 400 that names the field (not a 404); the open-folder call works only on the planning computer."""
import json, os, sys, threading, unittest, unittest.mock, urllib.error, urllib.request
from http.server import ThreadingHTTPServer
APP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, APP)
import app  # noqa: E402


class ApiTest(unittest.TestCase):
    def setUp(self):
        env = {k: v for k, v in os.environ.items() if k not in ('PLANNING_SHARED_KEY', 'ATC_HOST')}
        p = unittest.mock.patch.dict(os.environ, env, clear=True); p.start(); self.addCleanup(p.stop)
        self.s = ThreadingHTTPServer(('127.0.0.1', 0), app.H)
        threading.Thread(target=self.s.serve_forever, daemon=True).start()
        self.addCleanup(self.s.server_close); self.addCleanup(self.s.shutdown)
        self.base = f'http://127.0.0.1:{self.s.server_address[1]}'

    def call(self, path, method='GET', body=None):
        req = urllib.request.Request(self.base + '/planning' + path, headers={'X-Forwarded-Prefix': '/planning'}, method=method,
                                     data=None if body is None else json.dumps(body).encode())
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                return r.status, json.loads(r.read() or b'null')
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read() or b'null')

    def test_ping_names_the_contract(self):
        code, b = self.call('/api/ping')
        self.assertEqual(code, 200)
        self.assertEqual(b['api'], app.API_VERSION); self.assertIsInstance(b['api'], int)
        self.assertIn('build', b); self.assertTrue(b['open_folder'])

    def test_build_from_the_image(self):
        self.assertEqual(app.BUILD, (os.environ.get('ATC_BUILD') or '').strip()[:40])

    def test_missing_query_field_is_400(self):
        code, b = self.call('/api/plan')
        self.assertEqual(code, 400); self.assertEqual(b['error'], 'path is required')

    def test_missing_body_field_is_400(self):
        code, b = self.call('/api/plan/accept', 'POST', {})
        self.assertEqual(code, 400); self.assertEqual(b['error'], 'path is required')
        code, b = self.call('/api/plan/accept', 'POST', [1])
        self.assertEqual(code, 400)

    def test_actual_cuts_of_a_page_from_before_the_update_are_not_saved(self):
        with unittest.mock.patch.object(app.runner, 'save_actuals') as save:        # it says nothing of the records it was typed on
            code, b = self.call('/api/plan/actuals', 'POST', {'path': '90_Plans/x/y.xlsx', 'cuts': []})
            self.assertEqual(code, 409); self.assertIn('load the page again', b['error']); save.assert_not_called()
            save.return_value = {}
            self.call('/api/plan/actuals', 'POST', {'path': '90_Plans/x/y.xlsx', 'cuts': [], 'seen': 'abc'})
        self.assertEqual(save.call_args.args[-1], 'abc')                            # the mark reaches the check

    def test_open_folder_only_on_the_planning_computer(self):
        with unittest.mock.patch.dict(os.environ, {'ATC_HOST': '0.0.0.0'}):
            code, b = self.call('/api/open_folder', 'POST', {'path': '90_Plans/x/y.xlsx'})
            self.assertEqual(code, 403); self.assertIn('planning computer', b['error'])
            self.assertFalse(self.call('/api/ping')[1]['open_folder'])
        code, _ = self.call('/api/open_folder', 'POST', {})              # on the PC: its input is checked first
        self.assertEqual(code, 400)


if __name__ == '__main__':
    unittest.main()
