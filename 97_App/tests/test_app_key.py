"""Audit H1 (03-12): with Production Control connected (PLANNING_SHARED_KEY set) the planner answers only calls that
carry the key; Production Control's sign-in in front adds it. /api/ping and /api/busy stay open (start/stop scripts)."""
import json, os, sys, threading, unittest, unittest.mock, urllib.error, urllib.request
from http.server import ThreadingHTTPServer
APP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, APP)
import app  # noqa: E402


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


class KeyTest(unittest.TestCase):
    def setUp(self):
        self.old = os.environ.get('PLANNING_SHARED_KEY')
        self.s = ThreadingHTTPServer(('127.0.0.1', 0), app.H)
        threading.Thread(target=self.s.serve_forever, daemon=True).start()
        self.base = f'http://127.0.0.1:{self.s.server_address[1]}'

    def tearDown(self):
        self.s.shutdown(); self.s.server_close()
        if self.old is None:
            os.environ.pop('PLANNING_SHARED_KEY', None)
        else:
            os.environ['PLANNING_SHARED_KEY'] = self.old

    def call(self, path, key=None, method='GET', body=None, redirect=True):
        h = {'X-Forwarded-Prefix': '/planning'}
        if key:
            h['X-Planning-Key'] = key
        req = urllib.request.Request(self.base + '/planning' + path, headers=h, method=method, data=body)
        opener = urllib.request.build_opener(*([] if redirect else [NoRedirect()]))
        try:
            with opener.open(req, timeout=10) as r:
                return r.status
        except urllib.error.HTTPError as e:
            self.location = e.headers.get('Location')
            return e.code

    def test_locked_without_key(self):
        os.environ['PLANNING_SHARED_KEY'] = 'k' * 24
        self.assertEqual(self.call('/api/plans'), 401)
        self.assertEqual(self.call('/api/plans', key='wrong-key-wrong-key-x'), 401)
        self.assertEqual(self.call('/api/plan/delete', method='POST', body=b'{}'), 401)
        self.assertEqual(self.call('/plans/', redirect=False), 302)   # a screen: sent to the same screen through PC

    def test_open_with_key(self):
        os.environ['PLANNING_SHARED_KEY'] = 'k' * 24 + '\n'          # an env file's newline: read trimmed, as PC does
        self.assertNotEqual(self.call('/api/plans', key='k' * 24), 401)
        self.assertEqual(self.call('/api/plans', key='k' * 23 + 'é'), 401)  # not ASCII: refused, not a dropped call

    def test_screen_goes_to_the_public_address(self):
        os.environ['PLANNING_SHARED_KEY'] = 'k' * 24
        with unittest.mock.patch.dict(os.environ, {'ATC_PUBLIC_URL': 'https://atc.example.test', 'ATC_APP_URL': 'http://pc:3000'}):
            self.assertEqual(self.call('/plans/?x=1', redirect=False), 302)
        self.assertEqual(self.location, 'https://atc.example.test/planning/plans/?x=1')

    def test_ping_and_busy_open(self):
        os.environ['PLANNING_SHARED_KEY'] = 'k' * 24
        self.assertEqual(self.call('/api/ping'), 200)
        self.assertEqual(self.call('/api/busy'), 200)

    def test_alone_no_key_open(self):
        os.environ.pop('PLANNING_SHARED_KEY', None)
        self.assertNotEqual(self.call('/api/plans'), 401)


if __name__ == '__main__':
    unittest.main()
