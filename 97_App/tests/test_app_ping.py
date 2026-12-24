"""Audit 03-12: Start_App must not open an OTHER copy of the app that holds the port (an old E:\\CL copy did)."""
import contextlib, io, json, os, sys, threading, unittest, unittest.mock
from http.server import BaseHTTPRequestHandler, HTTPServer
APP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, APP)
import app  # noqa: E402


def _serve(body):
    class H(BaseHTTPRequestHandler):
        def do_GET(self):
            b = json.dumps(body).encode(); self.send_response(200); self.send_header('Content-Length', str(len(b))); self.end_headers(); self.wfile.write(b)
        def log_message(self, *a): pass
    s = HTTPServer(('127.0.0.1', 0), H); threading.Thread(target=s.serve_forever, daemon=True).start()
    return s


class PingTest(unittest.TestCase):
    def run_main(self, body):
        s = _serve(body); port0 = app.CFG['port']; opened = []
        app.CFG['port'] = s.server_address[1]; wb = app.webbrowser.open; app.webbrowser.open = opened.append
        try:
            out = io.StringIO()
            # ATC_PORT / ATC_HOST win over CFG['port'] in main(); the server image sets them (8765), so drop them here
            env = {k: v for k, v in os.environ.items() if k not in ('ATC_PORT', 'ATC_HOST')}
            with contextlib.redirect_stdout(out), unittest.mock.patch.dict(os.environ, env, clear=True):
                app.main()
            return out.getvalue(), opened
        finally:
            app.CFG['port'] = port0; app.webbrowser.open = wb; s.shutdown(); s.server_close()

    def test_other_copy_is_not_opened(self):
        out, opened = self.run_main(dict(app='atc-planning', version='2.0'))          # an old copy: no root
        self.assertIn('ANOTHER copy', out); self.assertEqual(opened, [])

    def test_same_copy_is_opened(self):
        out, opened = self.run_main(dict(app='atc-planning', version='2.0', root=os.path.normcase(app.APP_DIR)))
        self.assertIn('already running', out); self.assertEqual(len(opened), 1)


if __name__ == '__main__':
    unittest.main()
