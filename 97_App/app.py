"""ATC cutting planning app. Runs on the server in its container (Dockerfile); for development: python app.py.
Stdlib web server (127.0.0.1 by default; ATC_HOST in the container). Reads the library; calls the existing build scripts; never edits
library CSVs or scripts."""
import atexit, gzip, json, mimetypes, os, re, signal, sys, threading, traceback, urllib.parse, urllib.request, webbrowser
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from core.common import APP_DIR, load_config, inside
from core import hand_nest, plans, runner, nesting, db, nest_settings, trash, access_key, api_token, manual_plan, free_nest, nest_lab, library, cut_import, projects, project_counts, today, plan_change

CFG = load_config()
_TL = threading.local()


def conn():
    """one SQLite connection per server thread"""
    c = getattr(_TL, 'conn', None)
    if c is None:
        c = _TL.conn = db.connect()
    return c


WEB = os.path.join(APP_DIR, 'web', 'out')          # the screens (Next.js static export, committed: README_APP.md)
for _e, _m in (('.js', 'text/javascript'), ('.css', 'text/css'), ('.svg', 'image/svg+xml'), ('.ico', 'image/x-icon'),
               ('.woff2', 'font/woff2'), ('.txt', 'text/plain'), ('.json', 'application/json')):
    mimetypes.add_type(_m, _e)
VERSION = '2.0'
# The planner API's version, answered on /api/ping (Production Control no longer calls the planner: ADR 0110).
API_VERSION = 5
# the commit the server image was built from (planner/Dockerfile ARG ATC_BUILD); empty on a PC
BUILD = (os.environ.get('ATC_BUILD') or '').strip()[:40]


class MissingParam(ValueError):
    """a query or body field the call needs is not there: 400, not 404 (audit DEBT-25)"""


class Params(dict):
    """a request's query or JSON body: a missing field is the caller's mistake (MissingParam), not a missing file"""
    def __missing__(self, k):
        raise MissingParam(f'{k} is required')


def open_folder_here():
    """opening a plan's folder in the file manager makes sense only on the computer the planner runs on (the PC, bound to
    127.0.0.1); in the server container (ATC_HOST=0.0.0.0) it would open nothing anyone sees (audit DEBT-25)"""
    return (os.environ.get('ATC_HOST') or '127.0.0.1') in ('127.0.0.1', 'localhost', '::1')
# D084 one link: the screens are built under this prefix (web/next.config.ts BASE_PATH). The server's proxy strips it
# (atc.bedaaps.tech/planning -> here, header X-Forwarded-Prefix); on the PC the requests carry it and it is taken off here.
BASE_PATH = (os.environ.get('ATC_BASE_PATH', '/planning') or '').rstrip('/')


class BodyTooLarge(ValueError):
    pass


SHRINKS = re.compile(r'text/|application/(json|javascript)|image/svg')


def takes_gzip(accept):
    """whether the caller's Accept-Encoding allows gzip (`gzip;q=0` says no)"""
    for one in (accept or '').lower().split(','):
        name, *rest = [x.strip() for x in one.split(';')]
        if name == 'gzip': return not any(re.fullmatch(r'q=0(\.0*)?', x) for x in rest)
    return False


class H(BaseHTTPRequestHandler):
    # keep-alive (PC 03-12: HTTP/1.0 closed every connection and the PC proxy needed workarounds). Every reply goes through
    # _send with a Content-Length, and do_POST reads the whole body first, so the next request on the connection starts clean
    protocol_version = 'HTTP/1.1'
    timeout = 60                        # an idle kept-alive connection is closed after a minute (frees its thread)

    def log_message(self, fmt, *a):
        pass

    last = False                        # the answer ends the connection (_door)

    def end_headers(self):
        if self.last: self.send_header('Connection', 'close')
        super().end_headers()

    def _send(self, code, body, ctype='application/json; charset=utf-8', extra=None):
        if isinstance(body, (dict, list)):
            body = json.dumps(body, ensure_ascii=False, default=str).encode('utf-8')
        elif isinstance(body, str):
            body = body.encode('utf-8')
        extra = dict(extra or {})
        if len(body) > 1400 and SHRINKS.match(ctype):       # a plan's answer is 0.4 MB and shrinks to a tenth on the way to the browser
            extra['Vary'] = 'Accept-Encoding'
            if takes_gzip(self.headers.get('Accept-Encoding')) and 'Content-Disposition' not in extra:
                body = gzip.compress(body, 5, mtime=0)
                extra['Content-Encoding'] = 'gzip'
        self.send_response(code)
        self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(len(body)))
        if 'Cache-Control' not in extra:
            self.send_header('Cache-Control', 'no-store')
        for k, v in extra.items():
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
        """the Next.js static export (web/out): file, folder/index.html, 308 to the slash form, .html, else 404.html"""
        if not os.path.isdir(WEB):
            return self._send(404, dict(error='the planning screens are not built (planner/97_App/web/out is missing)'))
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
        """a file in the folders of the plans or the free nestings, where all the screens offer is. Nothing else of the
        app's data (L004): the database, the uploads and the lists stand beside them"""
        p = os.path.normpath(os.path.join(CFG['library_root'], rel))
        if not (inside(os.path.join(CFG['library_root'], '90_Plans'), p) or self._may_set() and inside(free_nest.ROOT, p)) or not os.path.isfile(p):
            raise FileNotFoundError(rel)
        return p

    MAX_BODY = 30 * 1024 * 1024         # L005: a weekly workbook is about 0.3 MB; the same limit in web/lib/upload.ts, which says so before it sends
    MAX_READ_BODY = 64 * 1024           # a GET carries no body; /api/busy is asked without a login, so nothing large is read for it

    def _limit(self, size):
        most = self.MAX_BODY if self.command == 'POST' else self.MAX_READ_BODY
        if size > most:
            raise BodyTooLarge(f'Too large: the planner takes files up to {most // (1024 * 1024)} MB' if self.command == 'POST' else 'Request body too large')

    def _body(self):
        """the request body: Content-Length, or Transfer-Encoding: chunked (a proxy may stream it, 03-12: the PC proxy
        sent chunked bodies and the planner read 0 bytes). Read once; a second call returns the same bytes."""
        if getattr(self, '_body_cache', None) is not None:
            return self._body_cache
        if 'chunked' in (self.headers.get('Transfer-Encoding') or '').lower():
            body = bytearray()                  # one piece: a body in very many small chunks costs no more than its size
            while True:
                line = self.rfile.readline(1024)
                if not line:
                    raise ValueError('Request body ended inside a chunk')
                n = int(line.split(b';', 1)[0].strip() or b'0', 16)
                if n < 0:                       # read(-1) would read without an end
                    raise ValueError('Request body with a wrong chunk size')
                if n == 0:
                    while self.rfile.readline(1024) not in (b'\r\n', b'\n', b''):   # trailer headers, if any
                        pass
                    break
                self._limit(len(body) + n)
                body += self.rfile.read(n); self.rfile.readline(1024)          # the CRLF after the chunk
            body = bytes(body)
        else:
            n = int(self.headers.get('Content-Length') or 0)
            self._limit(n)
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

    def _json(self):
        """the request's JSON body (an object), its missing fields a 400 (Params)"""
        b = json.loads(self._body() or b'{}')
        if not isinstance(b, dict):
            raise ValueError('the request body must be a JSON object')
        return Params(b)

    def _nest_body(self, key='nest_method'):
        """the JSON body of a call that starts a build, a nesting or a comparison: a removed nesting method is refused by
        name (ADR 0073)"""
        b = self._json(); runner.refuse_removed_nest_method(b.get(key))
        return b

    OPEN_PATHS = ('/api/ping', '/api/busy')   # the start / stop scripts ask these on the port itself

    def _locked(self):
        """Audit H1 (core/access_key): with PLANNING_SHARED_KEY set only a call that carries the key is answered, until
        the planner's own sign-in in front of it is verified (ADR 0110). No key: every call. -> True when the 401 is sent."""
        if not access_key.locked():
            return False
        u = urllib.parse.urlparse(self.path)
        if u.path in self.OPEN_PATHS or access_key.key_ok(self.headers.get('X-Planning-Key')):
            return False
        self._send(401, dict(error='The planner is locked: PLANNING_SHARED_KEY is set'))
        return True

    def _foreign(self):
        """L005: a change (POST) is taken only from the planner's own pages. The login in front lets a browser through whatever
        page sends the call, so a page of another application on the same domain could change or delete with the planner's
        login. The browser says itself where a call comes from and a page cannot alter it: Sec-Fetch-Site (https, localhost),
        else Origin against Host (http). Neither one: no browser page (a script on the machine). -> True when the 403 is
        sent; the body is not read, so the connection closes."""
        site, origin = self.headers.get('Sec-Fetch-Site'), self.headers.get('Origin')
        if site is not None:
            own = site in ('same-origin', 'none')
        else:
            try: own = origin is None or urllib.parse.urlparse(origin).netloc.lower() == (self.headers.get('Host') or 'no host').lower()
            except ValueError: own = False          # an Origin that is no address
        if own:
            return False
        self.close_connection = True
        self._send(403, dict(error="Refused: this change did not come from the planner's own page. Open the planner and do it there"), extra={'Connection': 'close'})
        return True

    token = None            # the token this request came with (/api/v1/, core/api_token); None on every other call

    def _door(self):
        """/api/v1/...: let in by its token alone, before its body is read, then answered by the same route without /v1. Its call
        is written to the audit first, under the token's name, and its connection serves nothing after it: what a body leaves
        behind is never read as a next call, one without a token. -> True when it is refused (answered here, the connection closes)."""
        self.token, self.last = None, False; db.acting(None)
        u = urllib.parse.urlparse(self.path)
        if not (u.path + '/').startswith(api_token.PREFIX): return False
        route = u.path[len(api_token.PREFIX):]; no = None
        try: t = api_token.enter(self.headers.get('Authorization'), self.command, route, u.query); name = t['name']
        except api_token.Refused as e: no, name = e, e.name
        try:
            if name:
                db._audit(conn(), f'{name} (token)', 'api_calls', f'{self.command} {route}'[:200], 'insert', None, dict(taken=not no), 'app', str(no or ''))
        except Exception as e:
            traceback.print_exc(); no = api_token.Refused(500, f'The call could not be written to the audit, so it was not done ({type(e).__name__})')
        self.last = self.close_connection = True
        if no:
            self._send(no.code, dict(error=str(no)), extra={**({'WWW-Authenticate': 'Bearer'} if no.code == 401 else {}), **({'Retry-After': '60'} if no.code == 429 else {})})
            return True
        self.token = t; db.acting(f'{name} (token)'); self.path = '/api/' + route + ('?' + u.query if u.query else '')
        return False

    def _by(self): return dict(by=self.token['name']) if self.token else {}

    def _said(self, what, model, version, more):
        """what was changed of which project, in the audit: by the token's name where one asked, by the owner's else"""
        db._audit(conn(), 'Beda (app)', 'projects', f'{model}/{version}' if version is not None else str(model), 'delete' if what == 'drop' else 'update', None, more or None, 'app', what)

    def _may_set(self): return not self.token or self.token['scope'] == 'all'

    def _token_build(self, b):
        """what the build of a token under `all` may not bring: nesting settings, which the screen's build saves for every plan after it"""
        if b.get('nest_settings') and not self._may_set(): raise ValueError('A token brings no nesting settings: they are changed on the planner\'s own page')
        return self._by()

    def do_GET(self):
        self._unprefix()
        if self._door() or not self._read_or_close(): return
        if self._locked(): return
        u = urllib.parse.urlparse(self.path); q = Params({k: v[-1] for k, v in urllib.parse.parse_qs(u.query).items()})
        if BASE_PATH and not self.prefix and not self.proxied and not u.path.startswith('/api/'):
            # the screens are built for the prefix: the PC's http://127.0.0.1:8765/ opens .../planning/
            return self._send(308, b'', 'text/plain', {'Location': BASE_PATH + u.path + ('?' + u.query if u.query else '')})
        try:
            if u.path == '/api/ping':
                # main_app (D084): the pages are inside Production-Control (a proxy took /planning off, or said so in
                # X-Forwarded-Prefix, or ATC_MAIN_APP=1), so they offer a link back to the site root
                main = bool(os.environ.get('ATC_MAIN_APP')) or self.proxied or not self.own_prefix
                return self._send(200, dict(app='atc-planning', version=VERSION, root=os.path.normcase(APP_DIR), main_app=main,   # root: which copy answers
                                            api=API_VERSION, build=BUILD or None, open_folder=open_folder_here()))
            if u.path == '/api/busy':           # the stop / update scripts: end the app only when nothing runs
                return self._send(200, runner.busy())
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
            if u.path == '/api/nest_settings':
                return self._send(200, nest_settings.read(CFG))
            if u.path == '/api/nesting':
                return self._send(200, nesting.read_nesting(CFG, q['path']))
            if u.path == '/api/nest_lab/picture':        # Nesting lab (docs/nesting/a_copilot.md): a drawing of a trial
                return self._file(nest_lab.picture(q.get('id'), q.get('name')))
            if u.path.startswith('/api/nest_lab/'):
                return self._send(200, nest_lab.get(CFG, u.path[len('/api/nest_lab/'):], q))
            if u.path == '/api/today':                   # what each laser cuts next, and the plate for it
                return self._send(200, today.view(CFG, conn(), q.get('plan'), q.get('day'), q.get('order')))
            if u.path == '/api/today/stock':
                return self._send(200, today.stock_list(CFG, conn()))
            if u.path == '/api/today/program':           # one program by the name on its paper
                return self._send(200, today.program(CFG, conn(), q['name'], q.get('plan')))
            if u.path == '/api/today/cuts':
                return self._send(200, dict(cuts=today.cuts(conn(), q.get('plan'))))
            if u.path == '/api/today/papers':            # shown in the browser, to print; names = the programs, with commas between
                data, name = today.papers(CFG, conn(), q['names'], q.get('plan'), q.get('order'))
                return self._send(200, data, 'application/pdf', {'Content-Disposition': f'inline; filename="{name}"'})
            if u.path == '/api/change':                  # D253 a plan that something changes in: its orders, the first day that can change
                return self._send(200, plan_change.view(CFG, conn(), q['path']))
            if u.path == '/api/change/status':
                return self._send(200, plan_change.status(CFG, conn(), q['id']))
            if u.path == '/api/projects/file':           # a project's drawing as it was uploaded
                p, name = projects.file(q['model'], q['version'])
                return self._file(p, name)
            if u.path == '/api/projects/counts':         # the parts of the projects that wait, to fill their counts in (model = one of them)
                return self._send(200, project_counts.workbook(project_counts.template(CFG, q.get('model'))), 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
                                  {'Content-Disposition': 'attachment; filename="Project_counts.xlsx"'})
            if u.path.startswith('/api/projects/'):
                return self._send(200, projects.get(CFG, u.path[len('/api/projects/'):], q))
            if u.path == '/api/free_nest/models':   # #378 free nesting: the models to pick from
                return self._send(200, free_nest.models(CFG))
            if u.path == '/api/free_nest/parts':    # #378 a model's Bodor parts of one unit, as a plan makes them
                return self._send(200, free_nest.parts(CFG, q.get('model'), q.get('draft') == '1'))
            if u.path == '/api/free_nest/stock':    # D261 the counted sheets, less what the accepted plans still cut
                sheets, unread = today.free(CFG, conn()); return self._send(200, dict(sheets=sheets, unread=unread))
            if u.path == '/api/free_nest/jobs':
                return self._send(200, free_nest.jobs())
            if u.path == '/api/free_nest/lines':
                return self._send(200, free_nest.lines(q.get('id')))
            if u.path == '/api/free_nest/operator': # the operator's own programs of a trial's models
                return self._send(200, free_nest.operator(CFG, q.get('id')))
            if u.path == '/api/free_nest/result':
                return self._send(200, free_nest.result(CFG, q.get('id')))
            if u.path == '/api/hand_nest/list':     # A044 a nest changed by hand: the blocks of a nesting
                return self._send(200, hand_nest.overview(CFG, q['nest'], conn()))
            if u.path == '/api/hand_nest/state':
                return self._send(200, hand_nest.state(CFG, q['nest'], conn()))
            if u.path == '/api/hand_nest/open':
                return self._send(200, hand_nest.opened(CFG, q['nest'], q['block'], conn()))
            if u.path == '/api/image':          # nest drawings shown inline (no download header)
                return self._file(self._lib_file(q['path']))
            if u.path == '/api/library/tables':         # the library's tables, read only
                return self._send(200, library.list_tables(CFG))
            if u.path == '/api/library/table':
                return self._send(200, library.get_table(CFG, q['name']))
            if u.path == '/api/trackers':
                return self._send(200, runner.list_trackers(CFG))
            if u.path == '/api/sim/status':
                return self._send(200, runner.sim_status(q.get('id')))
            if u.path == '/api/sims':
                return self._send(200, runner.list_sims())
            if u.path == '/api/manual/status':          # D190 manual plan session: being prepared / ready / failed
                return self._send(200, manual_plan.status(q['id']))
            if u.path == '/api/manual/session':         # D190 the editor's days, lines, the automatic plan's layout, the draft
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
            if u.path == '/api/plan/batch':              # D211 batch per model: the options of K per model of a plan
                return self._send(200, runner.plan_batch(CFG, q['path']))
            if u.path == '/api/plan/capacity':           # capacity of the plan: machines of the library vs the plan's load
                from core import capacity
                return self._send(200, capacity.plan_capacity(CFG, q['path']))
            if u.path in ('/api/plan/delete_check', '/api/run/delete_check'):     # D223: an accepted plan is not deleted; the dialog says so first
                return self._send(200, trash.delete_check(CFG, conn(), **({'rel': q['path']} if u.path == '/api/plan/delete_check' else {'run_id': q['run_id']})))
            if u.path == '/api/plan/accept_check':       # PLN-1: would an accept go through now (Production Control's card asks first)
                return self._send(200, runner.accept_check(CFG, q['path'], conn()))
            if u.path == '/api/plan/actuals':            # actual cut units of an accepted plan (Beda 03-12: backlog = actual)
                return self._send(200, runner.plan_actuals(CFG, q['path'], conn()))
            if u.path == '/api/plan/cuts/template':     # the actual cuts by a file: the plan's open rows to fill in (plan = its plan_id)
                name = re.sub(r'[^A-Za-z0-9_-]', '_', q['plan'])
                return self._send(200, cut_import.workbook(cut_import.template(conn(), q['plan'])), 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
                                  {'Content-Disposition': f'attachment; filename="Actual_cuts_{name}.xlsx"'})
            if u.path == '/api/backlog':                # rolling carry-over: open units of released plans (Beda 03-12)
                from core import backlog
                live_error = None
                try:        # ADR 0032: a plan still running keeps its days to come
                    fut = runner.futures(CFG, conn())
                except (OSError, ValueError) as e_:
                    fut, live_error = None, f'The plans still running could not be read ({e_}); their days to come show as open'
                s_ = backlog.summary(conn(), fut); s_['live_error'] = live_error
                for w_ in s_['pending']:
                    w_['excel'] = runner.excel_of_run(CFG, w_['plan_id'])      # link to the plan's Actual cuts
                    if not w_['excel']: w_['deleted_to'] = trash.deleted_to(CFG, conn(), w_['plan_id'])      # deleted before D223 refused it
                return self._send(200, s_)
            if u.path == '/api/plan/fit':                # ADR 0067 a Fit-the-nesting plan's days for the operator + its warnings
                return self._send(200, runner.plan_fit(CFG, q['path']))
            if u.path == '/api/plan/replan':             # ADR 0072 a plan's re-plan side: can it be planned again / what its re-plan moved
                return self._send(200, runner.plan_replan(CFG, q['path'], conn()))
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
        if self._foreign(): return
        self._unprefix()
        if self._door() or not self._read_or_close(): return
        if self._locked(): return
        u = urllib.parse.urlparse(self.path)
        try:
            if u.path == '/api/demand/upload':
                name = urllib.parse.unquote(self.headers.get('X-Filename') or 'demand.xlsx')
                return self._send(200, dict(id=runner.save_upload(name, self._body())))
            if u.path == '/api/run/start':
                b = self._nest_body()
                return self._send(200, runner.start(CFG, b['demand_id'], b['start_date'],
                                                    b.get('first') or [], bool(b.get('nesting')),
                                                    b.get('tracker_id'), b.get('scenario'), b.get('nest_settings'), conn(),
                                                    b.get('lead_days', 4), b.get('sheet'), b.get('per_day_units'),
                                                    plan_method=b.get('plan_method'),
                                                    build_days=b.get('build_days'), manual_days=b.get('manual_days'), fit=b.get('fit'),
                                                    then_nest=bool(b.get('then_nest')), **self._token_build(b)))
            if u.path == '/api/run/cancel':         # stop the build that runs now (run_id: the one meant, never the next one)
                return self._send(200, runner.cancel(CFG, self._json()['run_id'], conn()))
            if u.path == '/api/nest_settings':
                b = self._json()
                return self._send(200, nest_settings.save(CFG, b.get('values') or {}, busy=runner.status()['running'], conn=conn()))
            if u.path == '/api/tracker/upload':
                name = urllib.parse.unquote(self.headers.get('X-Filename') or 'tracker.xlsx')
                return self._send(200, dict(id=runner.save_tracker(CFG, name, self._body())))
            if u.path == '/api/sim/start':
                b = self._nest_body()
                return self._send(200, runner.simulate(CFG, b['demand_id'], b['start_date'], b.get('first') or [],
                                                       b.get('tracker_id'), b.get('scenario'),
                                                       b.get('lead_days', 4), b.get('sheet'), b.get('per_day_units'),
                                                       b.get('plan_method'), bool(b.get('nest')), fit=b.get('fit')))
            if u.path == '/api/manual/start':           # D190 a manual plan session for the inputs of New plan
                b = self._json()
                return self._send(200, manual_plan.start(CFG, b['demand_id'], b['start_date'], b.get('first') or [], b.get('tracker_id'),
                                                         b.get('lead_days', 4), b.get('sheet'), b.get('per_day_units'), b.get('scenario')))
            if u.path == '/api/manual/find':            # D190 the session already made for these inputs (any device)
                b = self._json()
                return self._send(200, manual_plan.find(b['demand_id'], b['start_date'], b.get('first') or [], b.get('tracker_id'),
                                                        b.get('lead_days', 4), b.get('sheet'), b.get('per_day_units'), b.get('scenario')))
            if u.path == '/api/manual/check':           # D190 Beda's layout: rules, numbers, comparison with the automatic plan
                b = self._json()
                return self._send(200, manual_plan.check(CFG, b['session_id'], b.get('layout')))
            if u.path == '/api/manual/save':            # D190 the draft layout of a session
                b = self._json()
                return self._send(200, manual_plan.save(b['session_id'], b.get('layout'), b.get('note'),
                                                        **({'if_saved': b['if_saved']} if 'if_saved' in b else {})))
            if u.path == '/api/compare/start':
                b = self._nest_body()
                return self._send(200, runner.compare_objectives(CFG, b['demand_id'], b['start_date'], b.get('first') or [],
                                                                 b.get('tracker_id'), b.get('lead_days', 4), b.get('sheet'), b.get('per_day_units'),
                                                                 fit=b.get('fit')))
            if u.path == '/api/plan/batch':         # D211 Beda's batch sizes -> the plan built again with them
                b = self._json()
                return self._send(200, runner.rebatch(CFG, b['path'], b.get('picks') or {}, **self._by()))
            if u.path == '/api/plan/nest':          # Beda 03-12: plan first, then 'Generate nesting' on it
                b = self._nest_body()
                return self._send(200, runner.nest_existing(CFG, b['path'], conn(), b.get('nest_settings'), b.get('days'),
                                                            **self._token_build(b), **(dict(cut_ok=True) if b.get('cut_ok') is True else {}), **(dict(may_set=True) if self.token and self._may_set() else {})))
            if u.path == '/api/plan/replan':        # ADR 0072 "Re-plan from recorded production" on an accepted Fit-the-nesting plan
                return self._send(200, runner.replan_plan(CFG, (b := self._json())['path'], conn(), cut_ok=b.get('cut_ok') is True, **self._by()))
            if u.path == '/api/change/start':       # D253 a laser down, an urgent order: worked out on the side
                return self._send(200, plan_change.start(CFG, conn(), self._json(), **self._by()))
            if u.path == '/api/change/build':       # ... and the way picked becomes a plan, which still waits to be accepted
                b = self._json()
                return self._send(200, plan_change.build(CFG, conn(), b['id'], b.get('way'), then_nest=b.get('then_nest') is True, **self._by()))
            if u.path == '/api/today/stock':        # sheets counted, or come in
                return self._send(200, today.set_stock(conn(), self._json(), **self._by()))
            if u.path == '/api/today/done':         # sheets of a program are cut: they come off the plate
                b = self._json()
                return self._send(200, today.set_done(CFG, conn(), b['program'], b.get('sheets'), b.get('minutes'), b.get('plan'), b.get('cut_before'), **self._by()))
            if u.path == '/api/today/time':         # what a recorded cut took, said later
                b = self._json()
                return self._send(200, today.set_time(conn(), b['id'], b['minutes'], **self._by()))
            if u.path == '/api/today/undo':
                return self._send(200, today.undo(conn(), self._json()['id'], **self._by()))
            if u.path == '/api/free_nest/start':    # #378 nest a free list of parts (one at a time, in the background)
                b = self._nest_body('method')
                return self._send(200, free_nest.start(CFG, b))
            if u.path == '/api/free_nest/stop':
                return self._send(200, free_nest.stop(self._json()['id']))
            if u.path.startswith('/api/hand_nest/'):       # A044
                b = self._json(); what = u.path[len('/api/hand_nest/'):]
                if what == 'do': return self._send(200, hand_nest.do(CFG, b, conn()))
                if what == 'lay': return self._send(200, hand_nest.lay(CFG, b))
                if what == 'save': return self._send(200, hand_nest.save(CFG, b, conn()))
                if what == 'nest': return self._send(200, hand_nest.nest_again(CFG, b['nest'], conn(), cut_ok=b.get('cut_ok') is True, **self._by()))
            if u.path == '/api/free_nest/delete':
                return self._send(200, trash.delete_free_nest(CFG, self._json()['id'], conn()))
            if u.path == '/api/nest_lab/delete':
                return self._send(200, trash.delete_trial(CFG, str(self._json()['id']), conn()))
            if u.path == '/api/plan/dxf':           # #376 the DXF files of a plan nested before the export, from its nesting files
                return self._send(200, nesting.make_dxf(CFG, self._json()['path']))
            if u.path == '/api/backlog/resolve':    # Beda chooses on a workbook-vs-backlog conflict
                from core import backlog
                b = self._json()
                return self._send(200, backlog.resolve(conn(), b['plan_id'], b['model'], b.get('so', ''), b.get('mo', ''), b['assy'], b['keep'], **self._by()))
            if u.path == '/api/plan/actuals':       # actual cut units of an accepted plan, typed in (ADR 0110: the planner's own)
                b = self._json()
                if 'seen' not in b:                 # a page opened before the planner was updated
                    raise RuntimeError('This page is older than the planner, so nothing was saved: note what you typed and load the page again')
                return self._send(200, runner.save_actuals(CFG, b['path'], b.get('cuts') or [], conn(), b['seen'], **self._by()))
            if u.path == '/api/plan/cuts':          # the filled file is the body; only dry_run=false writes. A refused file: its report, each reason named
                q = Params({k: v[-1] for k, v in urllib.parse.parse_qs(u.query, keep_blank_values=True).items()}); dry = q.get('dry_run', 'true')
                if dry not in ('true', 'false'): raise ValueError('dry_run is true or false')
                if len(self._body() or b'') > cut_import.MAX_FILE: return self._send(413, dict(error=f'Too large: the file of the actual cuts is at most {cut_import.MAX_FILE // (1024 * 1024)} MB'))
                r = cut_import.apply(conn(), q['plan'], self._body(), dry_run=dry == 'true', **self._by())
                if r['ok'] or r['dry_run']: return self._send(200, r)
                return self._send(409 if r['stale'] else 400, dict(r, error=r['errors'][0]['error'] + (f" (and {len(r['errors']) - 1} more)" if len(r['errors']) > 1 else '')))
            if u.path == '/api/plan/nest_preview/draw':   # pictures for a preview made before they existed
                b = self._json()
                return self._send(200, runner.redraw_nest_preview(CFG, b['path']))
            if u.path == '/api/plan/accept':        # Beda accepts a released plan (nested or not, #429): its open units become backlog
                # Idempotency-Key (Production Control, DEBT-22): the same call sent again after its answer was lost gets the
                # first answer back (already=True) instead of 'already accepted'
                b = self._json()
                return self._send(200, runner.accept_plan(CFG, b['path'], conn(), request_id=self.headers.get('Idempotency-Key')))
            if u.path in ('/api/plan/delete', '/api/run/delete', '/api/upload/delete'):     # Beda 03-12: moved to 98_Backup
                b = self._json()
                st = runner._STATE; busy = st['proc'] is not None and st['proc'].poll() is None
                if u.path == '/api/plan/delete':
                    return self._send(200, trash.delete_plan(CFG, b['path'], conn(), st['folder'] if busy else None))
                if u.path == '/api/run/delete':
                    return self._send(200, trash.delete_run(CFG, b['run_id'], conn(), st['run_id'] if busy else None))
                return self._send(200, trash.delete_upload(CFG, b['kind'], b['id'], conn()))
            if u.path.startswith('/api/nest_lab/'):      # Nesting lab: trials, a person's decisions, the copilot
                return self._send(200, nest_lab.post(CFG, u.path[len('/api/nest_lab/'):], Params({**self._json(), **self._by()})))
            if u.path == '/api/projects/upload':         # a model's combined drawing: read in a program of its own, kept when a person names its model
                return self._send(200, projects.upload(CFG, urllib.parse.unquote(self.headers.get('X-Filename') or ''), self._body()))
            if u.path == '/api/projects/counts':         # the filled file is the body; only dry_run=false writes. A refused file: its report, each reason named
                dry = urllib.parse.parse_qs(u.query).get('dry_run', ['true'])[-1]
                if dry not in ('true', 'false'): raise ValueError('dry_run is true or false')
                r = project_counts.apply(CFG, self._body(), dry_run=dry == 'true')
                for x in r.get('projects', []) if r.get('applied') else []: self._said('counts', x['model'], x['version'], dict(parts=x['parts']))
                if r['ok'] or r['dry_run']: return self._send(200, r)
                return self._send(400, dict(r, error=r['errors'][0]['error'] + (f" (and {len(r['errors']) - 1} more)" if len(r['errors']) > 1 else '')))
            if u.path.startswith('/api/projects/'):
                what, b = u.path[len('/api/projects/'):], self._json(); gone = projects.named(b['id']) if what == 'drop' else None
                r = projects.post(CFG, what, b)
                if what != 'drop' or gone: self._said(what, gone or r.get('model') or b.get('model') or '', (r if what in ('keep', 'change') else b).get('version'), {k: v for k, v in b.items() if k in ('id', 'answers')} | ({'lines taken off': off} if what == 'confirm' and (off := {p['label']: {e['id']: e['how'] for e in p['erased']} for p in r['parts'] if p.get('erased')}) else {}))
                return self._send(200, r)
            if u.path == '/api/open_folder':
                if not open_folder_here():
                    return self._send(403, dict(error='Open the folder on the planning computer: the server has no screen to open it on'))
                b = self._json()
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
        # MissingParam is a ValueError: 400 with 'path is required' (a KeyError from inside a call stays a 404)
        code = 404 if isinstance(e, (FileNotFoundError, KeyError)) else 400 if isinstance(e, ValueError) else 409 if isinstance(e, RuntimeError) else 500
        if code == 500:
            traceback.print_exc()
        try:
            self._send(code, dict(error=str(e) or e.__class__.__name__, **({'cut_already': True} if isinstance(e, today.CutAlready) else {})))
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
        cut = runner.close_cut_builds(CFG)
        if cut: print('Closed builds the last stop of the app cut:', ', '.join(cut))
    except Exception as e:              # the app opens all the same
        print('Builds cut by the last stop could not be closed:', e)
    try:
        n = runner.reap_excel(CFG)          # hidden EXCEL.EXE a killed build of the last session left (Windows)
        if n: print(f'Closed {n} hidden Excel left by a stopped build')
        # Excel started once and closed again, so its slow first start is not in the first build; this also closes the
        # minimized Excel a build opened for Microsoft 365, if the app was killed (the start does not wait for it)
        threading.Thread(target=runner.warm_excel, args=(CFG,), daemon=True).start()
        atexit.register(runner.end_excel_helper, CFG)
    except Exception as e:
        print('Excel cleanup failed:', e)
    print(f'ATC planning app v{VERSION} -> {url}   (keep this window open while you work)')
    if '--no-browser' not in sys.argv:
        threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))       # docker stop / a redeploy: the app ends the way it does on Ctrl+C
    try: srv.serve_forever()
    finally: runner.close(); nest_lab.close(); projects.close()


if __name__ == '__main__':
    main()
