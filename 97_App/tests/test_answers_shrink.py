"""An answer of the app goes gzipped to a caller that takes it, and reads the same as the plain one."""
import gzip, json, os, sys, threading, unittest, urllib.request
from http.server import ThreadingHTTPServer
APP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, APP)
import app  # noqa: E402


class Shrink(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        class H(app.H):
            def do_GET(self):
                if self.path == '/small': return self._send(200, {'a': 1})
                if self.path == '/file': return self._send(200, 'x,y\n' * 2000, 'text/csv', {'Content-Disposition': 'attachment'})
                if self.path == '/picture': return self._send(200, b'\x89PNG' * 2000, 'image/png')
                self._send(200, {'rows': ['Bodor'] * 2000})
        cls.s = ThreadingHTTPServer(('127.0.0.1', 0), H); threading.Thread(target=cls.s.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls): cls.s.shutdown(); cls.s.server_close()

    def get(self, path, accept):
        r = urllib.request.Request(f'http://127.0.0.1:{self.s.server_address[1]}{path}', headers={'Accept-Encoding': accept} if accept else {})
        with urllib.request.urlopen(r) as a: return a.headers, a.read()

    def test_a_large_answer_shrinks_and_reads_the_same(self):
        h, plain = self.get('/large', None); self.assertIsNone(h['Content-Encoding']); self.assertEqual(h['Vary'], 'Accept-Encoding')
        h, small = self.get('/large', 'gzip, deflate, br')
        self.assertEqual(h['Content-Encoding'], 'gzip'); self.assertEqual(int(h['Content-Length']), len(small)); self.assertLess(len(small), len(plain) / 10)
        self.assertEqual(json.loads(gzip.decompress(small)), json.loads(plain))

    def test_what_stays_as_it_is(self):
        for path, accept in (('/small', 'gzip'), ('/file', 'gzip'), ('/picture', 'gzip'), ('/large', 'gzip;q=0'), ('/large', 'br')):
            with self.subTest(path=path, accept=accept): self.assertIsNone(self.get(path, accept)[0]['Content-Encoding'])


if __name__ == '__main__': unittest.main()
