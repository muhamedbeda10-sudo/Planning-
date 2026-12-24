"""L005: a change (POST) is taken only from the planner's own pages, and a body has a size limit: a page of another
application on the same domain cannot change or delete with the planner's login, and a huge file is not read into memory."""
import http.client, json, os, sys, threading, unittest
from http.server import ThreadingHTTPServer
from unittest import mock
APP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, APP)
import app  # noqa: E402

HOST = 'planner.example.com'
OWN = ({'Sec-Fetch-Site': 'same-origin', 'Origin': f'https://{HOST}'},
       {'Sec-Fetch-Site': 'same-origin', 'Origin': 'http://localhost:3010'},      # next dev: the proxy's Host is not the page's
       {'Sec-Fetch-Site': 'none'},
       {'Origin': f'http://{HOST}'}, {'Origin': f'http://{HOST.upper()}'},        # http: the browser sends no Sec-Fetch-Site
       {})                                                                         # no browser: a script on the machine
OTHER = ({'Sec-Fetch-Site': 'same-site', 'Origin': 'https://other.example.com'},
         {'Sec-Fetch-Site': 'cross-site', 'Origin': 'https://elsewhere.test'},
         {'Sec-Fetch-Site': 'same-site'}, {'Sec-Fetch-Site': ''},
         {'Sec-Fetch-Site': 'cross-site', 'Origin': f'https://{HOST}'},
         {'Origin': 'https://other.example.com'}, {'Origin': f'https://{HOST}.elsewhere.test'}, {'Origin': f'http://{HOST}:8080'},
         {'Origin': 'null'}, {'Origin': ''}, {'Origin': 'http://[x'})


class OwnPagesOnly(unittest.TestCase):
    def setUp(self):
        self.done = []
        env = {k: v for k, v in os.environ.items() if k != 'PLANNING_SHARED_KEY'}
        for p in (mock.patch.dict(os.environ, env, clear=True),
                  mock.patch.object(app, 'conn', lambda: None),
                  mock.patch.object(app.trash, 'delete_plan', lambda cfg, path, *a: self.done.append(path) or dict(ok=True)),
                  mock.patch.object(app.runner, 'save_upload', lambda name, data: self.done.append((name, len(data))) or 'id')):
            p.start(); self.addCleanup(p.stop)
        self.s = ThreadingHTTPServer(('127.0.0.1', 0), app.H)
        threading.Thread(target=self.s.serve_forever, daemon=True).start()
        self.addCleanup(self.s.server_close); self.addCleanup(self.s.shutdown)

    def ask(self, method, path, headers, body=None):
        """-> (code, answer, the connection was closed); headers as given, so a length without its bytes can be sent"""
        c = http.client.HTTPConnection('127.0.0.1', self.s.server_address[1], timeout=10); self.addCleanup(c.close)
        c.putrequest(method, '/planning' + path, skip_host=True)
        for k, v in {'Host': HOST, **headers}.items(): c.putheader(k, v)
        if body is not None and not {'Content-Length', 'Transfer-Encoding'} & set(headers): c.putheader('Content-Length', str(len(body)))
        c.endheaders(body)
        r = c.getresponse()
        return r.status, json.loads(r.read()), r.getheader('Connection') == 'close'

    def test_a_change_from_the_planners_own_page(self):
        for h in OWN:
            self.done.clear()
            self.assertEqual(self.ask('POST', '/api/plan/delete', h, b'{"path": "p"}')[0], 200, h); self.assertEqual(self.done, ['p'], h)

    def test_a_change_from_another_page_does_nothing(self):
        for h in OTHER:
            for path in ('/api/plan/delete', '/api/demand/upload', '/api/nest_lab/start', '/api/busy'):
                for kind in ('text/plain', 'application/json'):      # text/plain: the one a form may send without asking first
                    code, a, closed = self.ask('POST', path, {**h, 'Content-Type': kind}, b'{"path": "p"}')
                    self.assertEqual((code, closed), (403, True), (h, path)); self.assertIn("own page", a['error'])
        self.assertEqual(self.done, [])

    def test_it_is_refused_before_its_body_is_read(self):
        h = {'Sec-Fetch-Site': 'same-site', 'Content-Length': str(app.H.MAX_BODY)}        # the bytes never come: an answer at once
        self.assertEqual(self.ask('POST', '/api/demand/upload', h)[0], 403)

    def test_a_body_in_chunks(self):
        sent = b''.join(b'%x\r\n%s\r\n' % (len(p), p) for p in (b'ab', b'c' * 5000, b'd')) + b'0\r\n\r\n'
        self.assertEqual(self.ask('POST', '/api/demand/upload', {'X-Filename': 'w.xlsx', 'Transfer-Encoding': 'chunked'}, sent)[0], 200)
        self.assertEqual(self.done, [('w.xlsx', 5003)])

    def test_reading_and_links_from_another_page_still_open(self):
        for h in OWN + OTHER: self.assertEqual(self.ask('GET', '/api/ping', h)[0], 200, h)

    def test_the_largest_file(self):
        n = app.H.MAX_BODY
        self.assertEqual(self.ask('POST', '/api/demand/upload', {'X-Filename': 'w.xlsx'}, b'x' * n)[0], 200); self.assertEqual(self.done, [('w.xlsx', n)])
        code, a, closed = self.ask('POST', '/api/demand/upload', {'Content-Length': str(n + 1)})      # answered without waiting for the bytes
        self.assertEqual((code, closed), (413, True)); self.assertIn('up to 30 MB', a['error'])
        code, _, closed = self.ask('POST', '/api/demand/upload', {'Transfer-Encoding': 'chunked'}, b'%x\r\n' % (n + 1))
        self.assertEqual((code, closed), (413, True))
        self.assertEqual(len(self.done), 1)

    def test_a_chunk_of_a_wrong_size(self):
        self.assertEqual(self.ask('POST', '/api/demand/upload', {'Transfer-Encoding': 'chunked'}, b'-1\r\n')[0], 400); self.assertEqual(self.done, [])

    def test_a_read_carries_nothing_large(self):
        """/api/busy is asked without a login"""
        self.assertEqual(self.ask('GET', '/api/busy', {}, b'{}')[0], 200)
        self.assertEqual(self.ask('GET', '/api/busy', {'Content-Length': str(app.H.MAX_READ_BODY + 1)})[0], 413)


if __name__ == '__main__':
    unittest.main()
