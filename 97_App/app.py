"""ATC cutting planning - local app (v1). Start: double-click Start_App.bat (or: E:\\CL\\.venv\\Scripts\\python app.py).
Local only (127.0.0.1), offline, stdlib web server. Reads the library; calls the existing build scripts; never edits
library CSVs or scripts."""
import atexit, json, mimetypes, os, sys, threading, traceback, urllib.parse, urllib.request, webbrowser
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from core.common import APP_DIR, load_config, inside
from core import library, plans, runner, nesting, db, nest_settings, trash, main_app, manual_plan, nest_lab

CFG = load_config()
_TL = threading.local()
SYNC = dict(result=None)          # the last sync of the database with its CSVs (D171)


def conn():
    """one SQLite connection per server thread"""
    c = getattr(_TL, 'conn', None)
    if c is None:
        c = _TL.conn = db.connect()
    return c


def db_sync():
    try:
        SYNC['result'] = db.sync_all(conn())
    except Exception as e:      # the app still works on the CSVs if the DB cannot sync
        traceback.print_exc(); SYNC['result'] = dict(errors=[str(e)])
    return SYNC['result']
STATIC = os.path.join(APP_DIR, 'static')
WEB = os.path.join(APP_DIR, 'web', 'out')          # new UI (Next.js static export)
for _e, _m in (('.js', 'text/javascript'), ('.css', 'text/css'), ('.svg', 'image/svg+xml'), ('.ico', 'image/x-icon'),
               ('.woff2', 'font/woff2'), ('.txt', 'text/plain'), ('.json', 'application/json')):
    mimetypes.add_type(_m, _e)
VERSION = '2.0'
# D084 one link: the screens are built under this prefix (web/next.config.ts BASE_PATH). The server's proxy strips it
# (atc.bedaaps.tech/planning -> here, header X-Forwarded-Prefix); on the PC the requests carry it and it is taken off here.
BASE_PATH = (os.environ.get('ATC_BASE_PATH', '/planning') or '').rstrip('/')


class BodyTooLarge(ValueError):
    pass


class H(BaseHTTPRequestHandler):
    # keep-alive (PC 03-12: HTTP/1.0 closed every connection and the PC proxy needed workarounds). Every reply goes through
    # _send with a Content-Length, and do_POST reads the whole body first, so the next request on the connection starts clean
    protocol_version = 'HTTP/1.1'
    timeout = 60                        # an idle kept-alive connection is closed after a minute (frees its thread)

    def log_message(self, fmt, *a):
        pass

    def _send(self, code, body, ctype='application/json; charset=utf-8', extra=None):
        if isinstance(body, (dict, list)):
            body = json.dumps(body, ensure_ascii=False, default=str).encode('utf-8')
        elif isinstance(body, str):
            body = body.encode('utf-8')
        self.send_response(code)
        self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(len(body)))
        if 'Cache-Control' not in (extra or {}):
            self.send_header('Cache-Control', 'no-store')
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != 'HEAD':
            self.wfile.write(body)

    def _file(self, path, download_name=None, extra=None):
        with open(path, 'rb') as f:
            data = f.read()
        ctype = mimetypes.guess_type(path)[0] or 'application/octet-stream'
        if ctype.startswith('text/') or ctype in ('application/javascript',):
            ctype += '; charset=utf-8'
        extra = dict(extra or {})
        if download_name:
            q = urllib.parse.quote(download_name)
            extra['Content-Disposition'] = f"attachment; filename*=UTF-8''{q}"
        self._send(200, data, ctype, extra)

    def _web(self, path):
        """the Next.js static export (web/out): file, folder/index.html, 308 to the slash form, .html, else 404.html.
        Without a build the v1 page is served."""
        if not os.path.isdir(WEB):
            p = os.path.join(STATIC, 'index.html') if path in ('/', '') else os.path.normpath(os.path.join(STATIC, path.lstrip('/')))
            if inside(STATIC, p) and os.path.isfile(p):
                return self._file(p)
            return self._send(404, dict(error='not found'))
        p = os.path.normpath(os.path.join(WEB, path.lstrip('/')))
        if not (p == WEB or inside(WEB, p)):
            return self._send(404, dict(error='not found'))
        cache = {'Cache-Control': 'public, max-age=31536000, immutable'} if path.startswith('/_next/static/') else None
        if os.path.isfile(p):
            return self._file(p, extra=cache)
        if os.path.isdir(p):
            if not path.endswith('/'):
                q = urllib.parse.urlparse(self.path).query
                return self._send(308, b'', 'text/plain', {'Location': (self.prefix or BASE_PATH) + path + '/' + ('?' + q if q else '')})
            if os.path.isfile(os.path.join(p, 'index.html')):
                return self._file(os.path.join(p, 'index.html'))
        if os.path.isfile(p + '.html'):
            return self._file(p + '.html')
        base = os.path.basename(p)              # Next prefetch asks __next.A.B.__PAGE__.txt; the export wrote __next.A/B/__PAGE__.txt
        if base.startswith('__next.') and base.endswith('.txt'):
            seg = base[:-4].split('.')
            if len(seg) >= 3:
                alt = os.path.join(os.path.dirname(p), seg[0] + '.' + seg[1], *seg[2:-1], seg[-1] + '.txt')
                if inside(WEB, alt) and os.path.isfile(alt):
                    return self._file(alt, extra=cache)
        nf = os.path.join(WEB, '404.html')
        with open(nf, 'rb') as f:
            return self._send(404, f.read(), 'text/html; charset=utf-8')

    def _lib_file(self, rel):
        p = os.path.normpath(os.path.join(CFG['library_root'], rel))
        if not (inside(os.path.join(CFG['library_root'], '90_Plans'), p) or inside(os.path.join(APP_DIR, 'data'), p)) or not os.path.isfile(p):
            raise FileNotFoundError(rel)
        return p

    MAX_BODY = 200 * 1024 * 1024        # the largest upload (an Excel workbook) is far below this

    def _body(self):
        """the request body: Content-Length, or Transfer-Encoding: chunked (a proxy may stream it, 03-12: the PC proxy
        sent chunked bodies and the planner read 0 bytes). Read once; a second call returns the same bytes."""
        if getattr(self, '_body_cache', None) is not None:
            return self._body_cache
        if 'chunked' in (self.headers.get('Transfer-Encoding') or '').lower():
            parts, size = [], 0
            while True:
                line = self.rfile.readline(1024)
                if not line:
                    raise ValueError('Request body ended inside a chunk')
                n = int(line.split(b';', 1)[0].strip() or b'0', 16)
                if n == 0:
                    while self.rfile.readline(1024) not in (b'\r\n', b'\n', b''):   # trailer headers, if any
                        pass
                    break
                size += n
                if size > self.MAX_BODY:
                    raise BodyTooLarge('Request body too large')
                parts.append(self.rfile.read(n)); self.rfile.readline(1024)          # the CRLF after the chunk
            body = b''.join(parts)
        else:
            n = int(self.headers.get('Content-Length') or 0)
            if n > self.MAX_BODY:
                raise BodyTooLarge('Request body too large')
            body = self.rfile.read(n) if n > 0 else b''
        self._body_cache = body
        return body

    def _unprefix(self):
        """D084: take the /planning prefix off the request path; self.prefix = the prefix the browser sees"""
        u = urllib.parse.urlparse(self.path)
        self.own_prefix = False
        # behind a proxy (Production-Control's Traefik or its local dev proxy): it adds X-Forwarded-* headers
        self.proxied = any(self.headers.get(h) for h in ('X-Forwarded-Prefix', 'X-Forwarded-For', 'X-Forwarded-Host'))
        if BASE_PATH and (u.path == BASE_PATH or u.path.startswith(BASE_PATH + '/')):
            self.prefix = BASE_PATH; self.own_prefix = True
            self.path = (u.path[len(BASE_PATH):] or '/') + ('?' + u.query if u.query else '')
        else:
            self.prefix = (self.headers.get('X-Forwarded-Prefix') or '').rstrip('/')

    def _read_or_close(self):
        """read the request body now (also on a GET that carries one): the next request on the connection starts clean.
        -> False when it cannot be read (the reply is sent and the connection closes)."""
        self._body_cache = None             # one handler serves several requests on a kept-alive connection
        try:
            self._body(); return True
        except (ValueError, OSError) as e:
            self.close_connection = True
            self._send(413 if isinstance(e, BodyTooLarge) else 400, dict(error=str(e)), extra={'Connection': 'close'})
            return False

    OPEN_PATHS = ('/api/ping', '/api/busy')   # the start / stop scripts ask these on the port itself

    def _locked(self):
        """Audit H1: with Production Control connected (PLANNING_SHARED_KEY set) only a call that carries the key is
        answered: Production Control's sign-in stands in front and adds it. Alone (no key) the planner stays open on
        Beda's machine as before. -> True when the reply (401) is sent."""
        if not main_app.configured():
            return False
        u = urllib.parse.urlparse(self.path)
        if u.path in self.OPEN_PATHS or main_app.key_ok(self.headers.get('X-Planning-Key')):
            return False
        if self.command in ('GET', 'HEAD') and not u.path.startswith('/api/'):
            # a screen opened on the planner's own port (Start_App, a bookmark): the same screen through Production Control
            where = main_app.public_url() + (BASE_PATH or '/planning') + u.path + ('?' + u.query if u.query else '')
            self._send(302, b'', 'text/plain', {'Location': where})
            return True
        self._send(401, dict(error='Planning opens through Production Control (sign in there)'))
        return True

    def do_GET(self):
        if not self._read_or_close(): return
        self._unprefix()
        if self._locked(): return
        u = urllib.parse.urlparse(self.path); q = {k: v[-1] for k, v in urllib.parse.parse_qs(u.query).items()}
        if BASE_PATH and not self.prefix and not self.proxied and not u.path.startswith('/api/'):
            # the screens are built for the prefix: the PC's http://127.0.0.1:8765/ opens .../planning/
            return self._send(308, b'', 'text/plain', {'Location': BASE_PATH + u.path + ('?' + u.query if u.query else '')})
        try:
            if u.path == '/api/ping':
                # main_app (D084): the pages are inside Production-Control (a proxy took /planning off, or said so in
                # X-Forwarded-Prefix, or ATC_MAIN_APP=1), so they offer a link back to the site root
                main = bool(os.environ.get('ATC_MAIN_APP')) or self.proxied or not self.own_prefix
                return self._send(200, dict(app='atc-planning', version=VERSION, root=os.path.normcase(APP_DIR), main_app=main,   # root: which copy answers
                                            connected=main_app.configured()))   # D085-D087 machines, actuals, weekly plan from Production Control
            if u.path == '/api/busy':           # the stop / update scripts: end the app only when nothing runs
                b_ = runner.busy(); b_['nest_lab'] = nest_lab.running(); b_['busy'] = b_['busy'] or b_['nest_lab']
                return self._send(200, b_)
            if u.path == '/api/main-app':
                return self._send(200, main_app.status())
            if u.path == '/api/tables':
                return self._send(200, library.list_tables(CFG))
            if u.path == '/api/table':
                return self._send(200, library.get_table(CFG, q['id']))
            if u.path == '/api/plans':
                return self._send(200, plans.list_plans(CFG))
            if u.path == '/api/plan':
                return self._send(200, plans.read_plan(CFG, q['path']))
            if u.path == '/api/demand':
                return self._send(200, runner.list_demand(CFG))
            if u.path == '/api/demand/preview':
                return self._send(200, runner.preview(CFG, q['id'], q.get('sheet')))
            if u.path == '/api/run/status':
                return self._send(200, runner.status())
            if u.path == '/api/db/status':
                # settle: a CSV a git pull changed while the app runs is taken in before the page asks about it (D171)
                return self._send(200, dict(status=db.status(conn(), settle=True), last_sync=SYNC['result'], path=db.db_path()))
            if u.path == '/api/db/audit':
                return self._send(200, db.audit(conn(), q.get('table'), int(q.get('limit') or 200)))
            if u.path == '/api/nest_settings':
                return self._send(200, nest_settings.read(CFG))
            if u.path == '/api/nesting':
                return self._send(200, nesting.read_nesting(CFG, q['path']))
            if u.path == '/api/nest_lab/picture':        # Nesting lab (docs/nesting/a_copilot.md): a drawing of a trial
                return self._file(nest_lab.picture(q.get('id'), q.get('name')))
            if u.path.startswith('/api/nest_lab/'):
                return self._send(200, nest_lab.get(CFG, u.path[len('/api/nest_lab/'):], q))
            if u.path == '/api/image':          # nest drawings shown inline (no download header)
                return self._file(self._lib_file(q['path']))
            if u.path == '/api/trackers':
                return self._send(200, runner.list_trackers(CFG))
            if u.path == '/api/sim/status':
                return self._send(200, runner.sim_status(q.get('id')))
            if u.path == '/api/sims':
                return self._send(200, runner.list_sims())
            if u.path == '/api/manual/status':          # D190 manual plan session: being prepared / ready / failed
                return self._send(200, manual_plan.status(q['id']))
            if u.path == '/api/manual/session':         # D190 the editor's days, lines, the four methods' layouts, the draft
                return self._send(200, manual_plan.session(q['id']))
            if u.path == '/api/compare/status':
                return self._send(200, runner.compare_status(q.get('id')))
            if u.path == '/api/plan/backlog_conflicts':   # engine's backlog_conflicts.csv of one plan
                from core import backlog
                xl = self._lib_file(q['path'])
                return self._send(200, backlog.conflicts(os.path.dirname(xl)))
            if u.path == '/api/plan/balance_trimmed':     # D186: balances cut down to the app's open units
                from core import backlog
                return self._send(200, backlog.balance_trimmed(os.path.dirname(self._lib_file(q['path']))))
            if u.path == '/api/plan/capacity':           # capacity of the plan: machines of the library vs the plan's load
                from core import capacity
                return self._send(200, capacity.plan_capacity(CFG, q['path']))
            if u.path == '/api/plan/actuals':            # actual cut units of an accepted plan (Beda 03-12: backlog = actual)
                # live=1 (the Actual cuts screen) reads the machines first; Production Control's own checks read only
                return self._send(200, runner.plan_actuals(CFG, q['path'], conn(), live=q.get('live') == '1'))
            if u.path == '/api/backlog':                # rolling carry-over: open units of released plans (Beda 03-12)
                from core import backlog
                live_error = runner.pull_actuals_quietly(CFG, conn=conn())     # spec #124: the machines' records, read now
                s_ = backlog.summary(conn()); s_['live_error'] = live_error
                for w_ in s_['pending']: w_['excel'] = runner.excel_of_run(CFG, w_['plan_id'])      # link to the plan's Actual cuts
                return self._send(200, s_)
            if u.path == '/api/plan/nest_preview':       # D081 rough nesting preview of a plan (no drawing)
                return self._send(200, runner.plan_nest_preview(CFG, q['path']))
            if u.path == '/api/compares':
                return self._send(200, runner.list_compares())
            if u.path == '/api/download':
                p = self._lib_file(q['path'])
                return self._file(p, os.path.basename(p))
            if u.path == '/api/day_excel':
                p = runner.day_excel(CFG, q['path'], q['day'])
                return self._file(p, os.path.basename(p))
            if u.path.startswith('/api/'):
                return self._send(404, dict(error='not found'))
            # Beda 03-12 (one app, no duplicate screens): the v1 page is no longer a second UI at /legacy/; it is served
            # only when the new screens were never built (see _web)
            return self._web(urllib.parse.unquote(u.path))
        except Exception as e:
            self._err(e)

    def do_HEAD(self):          # Next.js prefetch checks
        self.do_GET()

    def do_POST(self):
        if not self._read_or_close(): return
        self._unprefix()
        if self._locked(): return
        u = urllib.parse.urlparse(self.path)
        try:
            if u.path == '/api/demand/upload':
                name = urllib.parse.unquote(self.headers.get('X-Filename') or 'demand.xlsx')
                return self._send(200, dict(id=runner.save_upload(name, self._body())))
            if u.path == '/api/run/start':
                b = json.loads(self._body() or b'{}')
                return self._send(200, runner.start(CFG, b['demand_id'], b.get('mode') or 'auto', b.get('per_day'), b['start_date'],
                                                    b.get('first') or [], bool(b.get('nesting')), b.get('weights') or 'balanced',
                                                    b.get('tracker_id'), b.get('scenario'), b.get('nest_settings'), conn(),
                                                    b.get('lead_days', 4), b.get('sheet'), b.get('per_day_units'),
                                                    plan_method=b.get('plan_method'), nest_method=b.get('nest_method'),
                                                    build_days=b.get('build_days'), manual_days=b.get('manual_days')))
            if u.path == '/api/nest_settings':
                b = json.loads(self._body() or b'{}')
                return self._send(200, nest_settings.save(CFG, b.get('values') or {}, busy=runner.status()['running'], conn=conn()))
            if u.path == '/api/db/sync':
                return self._send(200, db_sync())
            if u.path == '/api/db/resolve':        # Beda picks which side wins for a table changed in both places
                b = json.loads(self._body() or b'{}')
                return self._send(200, db.resolve_conflict(conn(), b['table'], b['keep'], 'Beda (app)', b.get('note', '')))
            if u.path == '/api/tracker/upload':
                name = urllib.parse.unquote(self.headers.get('X-Filename') or 'tracker.xlsx')
                return self._send(200, dict(id=runner.save_tracker(CFG, name, self._body())))
            if u.path == '/api/sim/start':
                b = json.loads(self._body() or b'{}')
                return self._send(200, runner.simulate(CFG, b['demand_id'], b['start_date'], b.get('first') or [],
                                                       b.get('weights') or 'balanced', b.get('tracker_id'), b.get('scenario'),
                                                       b.get('lead_days', 4), b.get('sheet'), b.get('per_day_units'),
                                                       b.get('plan_method'), b.get('nest_method')))
            if u.path == '/api/manual/start':           # D190 a manual plan session for the inputs of New plan
                b = json.loads(self._body() or b'{}')
                return self._send(200, manual_plan.start(CFG, b['demand_id'], b['start_date'], b.get('first') or [], b.get('tracker_id'),
                                                         b.get('lead_days', 4), b.get('sheet'), b.get('per_day_units'), b.get('scenario')))
            if u.path == '/api/manual/find':            # D190 the session already made for these inputs (any device)
                b = json.loads(self._body() or b'{}')
                return self._send(200, manual_plan.find(b['demand_id'], b['start_date'], b.get('first') or [], b.get('tracker_id'),
                                                        b.get('lead_days', 4), b.get('sheet'), b.get('per_day_units'), b.get('scenario')))
            if u.path == '/api/manual/check':           # D190 Beda's layout: rules, numbers, comparison with the four methods
                b = json.loads(self._body() or b'{}')
                return self._send(200, manual_plan.check(CFG, b['session_id'], b.get('layout')))
            if u.path == '/api/manual/save':            # D190 the draft layout of a session
                b = json.loads(self._body() or b'{}')
                return self._send(200, manual_plan.save(b['session_id'], b.get('layout'), b.get('note')))
            if u.path == '/api/compare/start':
                b = json.loads(self._body() or b'{}')
                return self._send(200, runner.compare_objectives(CFG, b['demand_id'], b['start_date'], b.get('first') or [],
                                                                 b.get('tracker_id'), b.get('lead_days', 4), b.get('sheet'), b.get('per_day_units'),
                                                                 b.get('nest_method')))
            if u.path == '/api/plan/nest':          # Beda 03-12: plan first, then 'Generate nesting' on it
                b = json.loads(self._body() or b'{}')
                return self._send(200, runner.nest_existing(CFG, b['path'], conn(), b.get('nest_settings'), b.get('nest_method'), b.get('days')))
            if u.path == '/api/backlog/resolve':    # Beda chooses on a workbook-vs-backlog conflict
                from core import backlog
                b = json.loads(self._body() or b'{}')
                return self._send(200, backlog.resolve(conn(), b['plan_id'], b['model'], b.get('so', ''), b.get('mo', ''), b['assy'], b['keep']))
            if u.path == '/api/plan/actuals':       # actual cut units of an accepted plan, typed in: only alone
                # spec #124: with Production Control connected the cuts are recorded on the machines there and read from
                # it live (pull_actuals); nothing posts them. Alone (no key set) Beda enters them here.
                if main_app.configured():
                    return self._send(403, dict(error='Actual cuts are recorded on the machines in Production Control'))
                b = json.loads(self._body() or b'{}')
                return self._send(200, runner.save_actuals(CFG, b['path'], b.get('cuts') or [], conn()))
            if u.path == '/api/plan/nest_preview/draw':   # pictures for a preview made before they existed
                b = json.loads(self._body() or b'{}')
                return self._send(200, runner.redraw_nest_preview(CFG, b['path']))
            if u.path == '/api/demand/main-app':    # D087 the week's plan from Production Control as a demand file
                return self._send(200, runner.demand_from_main_app(CFG))
            if u.path == '/api/plan/accept':        # Beda accepts a nested, released plan: its open units become backlog
                b = json.loads(self._body() or b'{}')
                return self._send(200, runner.accept_plan(CFG, b['path'], conn()))
            if u.path in ('/api/plan/delete', '/api/run/delete', '/api/upload/delete'):     # Beda 03-12: moved to 98_Backup
                b = json.loads(self._body() or b'{}')
                st = runner._STATE; busy = st['proc'] is not None and st['proc'].poll() is None
                if u.path == '/api/plan/delete':
                    return self._send(200, trash.delete_plan(CFG, b['path'], conn(), st['folder'] if busy else None))
                if u.path == '/api/run/delete':
                    return self._send(200, trash.delete_run(CFG, b['run_id'], conn(), st['run_id'] if busy else None))
                return self._send(200, trash.delete_upload(CFG, b['kind'], b['id'], conn()))
            if u.path.startswith('/api/nest_lab/'):      # Nesting lab: trials, a person's decisions, the copilot
                return self._send(200, nest_lab.post(CFG, u.path[len('/api/nest_lab/'):], json.loads(self._body() or b'{}')))
            if u.path == '/api/open_folder':
                b = json.loads(self._body() or b'{}')
                p = self._lib_file(b['path'])
                d = os.path.dirname(p)
                if hasattr(os, 'startfile'): os.startfile(d)          # Windows
                else:                                                  # D078: macOS (open) / Linux (xdg-open)
                    import subprocess
                    subprocess.Popen(['open' if sys.platform == 'darwin' else 'xdg-open', d])
                return self._send(200, dict(ok=True))
            return self._send(404, dict(error='not found'))
        except Exception as e:
            self._err(e)

    def _err(self, e):
        code = 404 if isinstance(e, (FileNotFoundError, KeyError)) else 400 if isinstance(e, ValueError) else 409 if isinstance(e, RuntimeError) else 500
        if code == 500:
            traceback.print_exc()
        try:
            self._send(code, dict(error=str(e) or e.__class__.__name__))
        except Exception:
            self.close_connection = True


def main():
    port = int(os.environ.get('ATC_PORT') or CFG['port']); url = f'http://127.0.0.1:{port}{BASE_PATH}/'
    # the PC: 127.0.0.1 only. The server container (Dockerfile) sets ATC_HOST=0.0.0.0 and sits behind the login proxy
    host = os.environ.get('ATC_HOST') or '127.0.0.1'
    try:
        class Srv(ThreadingHTTPServer):    # Windows: SO_REUSEADDR lets a 2nd copy bind the same port and serve old code
            allow_reuse_address = False

            def handle_error(self, request, client_address):   # a browser that closed its tab is not an error
                e = sys.exc_info()[1]
                if isinstance(e, (ConnectionResetError, BrokenPipeError, ConnectionAbortedError)):
                    print(f'{client_address[0]} closed the connection ({type(e).__name__})'); return
                super().handle_error(request, client_address)
        srv = Srv((host, port), H)
    except OSError:
        try:   # already running -> open it, but only if it is THIS copy (audit 03-12: an old copy from E:\CL held the port)
            ping = json.loads(urllib.request.urlopen(url + 'api/ping', timeout=2).read() or b'{}')
        except Exception:
            ping = None
        if ping is not None:
            if ping.get('root') == os.path.normcase(APP_DIR):
                webbrowser.open(url); print('App is already running:', url); return
            print(f'Port {port} is used by ANOTHER copy of the planning app ({ping.get("root") or "an older version"}), not {APP_DIR}.')
            print('Close that copy (its black window, or Task Manager -> python), then start this app again.'); return
        print(f'Port {port} is used by another program. Change "port" in config.json'); return
    o = db.open_db(); o.close()
    try:
        n = runner.reap_excel(CFG)          # hidden EXCEL.EXE a killed build of the last session left (Windows)
        if n: print(f'Closed {n} hidden Excel left by a stopped build')
        # Excel started once and closed again, so its slow first start is not in the first build; this also closes the
        # minimized Excel a build opened for Microsoft 365, if the app was killed (the start does not wait for it)
        threading.Thread(target=runner.warm_excel, args=(CFG,), daemon=True).start()
        atexit.register(runner.end_excel_helper, CFG)
    except Exception as e:
        print('Excel cleanup failed:', e)
    r = db_sync()
    if main_app.configured() and len(main_app.key()) < 20:     # Production Control ignores a key this short and sends none
        print('PLANNING_SHARED_KEY is under 20 characters: Production Control will not send it, so every call is refused. Use a longer key on both.')
    print(f'Database: {db.db_path()}  sync: ' + ', '.join(f'{k} {len(v)}' for k, v in r.items() if isinstance(v, (list, dict))))
    names = lambda xs: ', '.join(str(x.get('table', x)) if isinstance(x, dict) else str(x) for x in xs)
    pulled = [x for x in r.get('imported') or [] if not x['first'] and x['table'] not in db.CSV_OWNED]
    if pulled:
        print('  Library CSVs taken into the database (git pull):', names(pulled))
    older = [x for x in r.get('exported') or [] if x.get('csv_older')]
    if older:
        print('  CSV went back to an older content; the database kept its rows and wrote the file again:', names(older))
    if r.get('conflicts'):
        print('  BOTH THE DATABASE AND THE CSV CHANGED (nothing taken in; choose in the Database page):', names(r['conflicts']))
    if r.get('errors'):
        print('  DATABASE SYNC ERRORS:', '; '.join(f"{x.get('table')}: {x.get('error')}" if isinstance(x, dict) else str(x) for x in r['errors']))
    print(f'ATC planning app v{VERSION} -> {url}   (keep this window open while you work)')
    if '--no-browser' not in sys.argv:
        threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    try: srv.serve_forever()
    finally: nest_lab.close()


if __name__ == '__main__':
    main()
