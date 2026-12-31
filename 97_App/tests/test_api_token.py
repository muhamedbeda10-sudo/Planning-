"""E1: /api/v1/ answers only a call with a token, and a token opens only what its scope lists: an accept, a delete, actual cuts or
settings only with `all`. The server is asked as a program asks it; what stands behind the door is replaced where a test only looks
at the door."""
import datetime as dt, http.client, io, json, os, re, shutil, socket, subprocess, sys, tempfile, threading, unittest, contextlib
from http.server import ThreadingHTTPServer
from unittest import mock
APP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, APP)
import app  # noqa: E402
from core import api_token, db, nest_settings, runner  # noqa: E402

NEVER = ('plan/accept', 'plan/delete', 'run/delete', 'upload/delete', 'plan/actuals', 'nest_settings', 'plan/replan', 'plan/batch', 'plan/cuts', 'run/cancel',
         'backlog/resolve', 'manual/save', 'nest_lab/start', 'free_nest/start', 'open_folder', 'tracker/upload', 'sim/start', 'compare/start', 'plan/dxf')
NEVER_READ = ('plan/actuals', 'nest_settings', 'plan/replan', 'ping', 'busy', '', 'plans/', '../plans', 'plan/../plan/accept', '%70lans', 'v1/plans', 'library/tables')


class Door(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory(); self.addCleanup(t.cleanup); self.root = t.name
        os.makedirs(os.path.join(self.root, '90_Plans', 'A')); self.free = os.path.join(self.root, 'free'); os.makedirs(self.free)
        self.put('90_Plans/A/x.txt', 'plan'); self.put('free/y.txt', 'free')
        os.makedirs(os.path.join(self.root, '10_TX_Library', 'nesting')); shutil.copy(os.path.join(APP, '..', nest_settings.RULES), os.path.join(self.root, nest_settings.RULES))
        env = {k: v for k, v in os.environ.items() if k != 'PLANNING_SHARED_KEY'}; env['ATC_DB_PATH'] = os.path.join(self.root, 'atc.db')
        for p in (mock.patch.dict(os.environ, env, clear=True), mock.patch.object(api_token, 'FILE', os.path.join(self.root, 'api_tokens.json')),
                  mock.patch.dict(api_token._HITS, clear=True), mock.patch.dict(api_token._OVER, clear=True),
                  mock.patch.object(app, 'CFG', dict(app.CFG, library_root=self.root)), mock.patch.object(app.free_nest, 'ROOT', self.free),
                  mock.patch.object(app, '_TL', threading.local())):
            p.start(); self.addCleanup(p.stop)
        self.c = db.open_db(); self.addCleanup(self.c.close)
        self.s = ThreadingHTTPServer(('127.0.0.1', 0), app.H); threading.Thread(target=self.s.serve_forever, daemon=True).start()
        self.addCleanup(self.s.server_close); self.addCleanup(self.s.shutdown)
        self.read, self.run_ = api_token.make('reader', 'read'), api_token.make('claude', 'run'); self.all = api_token.make('hand', 'all')

    def put(self, rel, text):
        with open(os.path.join(self.root, rel), 'w', encoding='utf-8') as f: f.write(text)

    def ask(self, method, path, token=None, body=None, **headers):
        """-> (code, answer, headers) of /planning/api/<path>"""
        c = http.client.HTTPConnection('127.0.0.1', self.s.server_address[1], timeout=10)
        try:
            h = {**({'Authorization': f'Bearer {token}'} if token else {}), **headers}
            c.request(method, '/planning/api/' + path, None if body is None else json.dumps(body) if isinstance(body, (dict, list)) else body, h); r = c.getresponse(); raw = r.read()
            try: return r.status, json.loads(raw), r.headers
            except ValueError: return r.status, raw.decode('utf-8', 'replace'), r.headers
        finally: c.close()

    def audit(self): return [(r['actor'], r['row_key'], json.loads(r['after_json'])['taken']) for r in self.c.execute("SELECT * FROM audit_log WHERE table_name='api_calls' ORDER BY id")]

    # ---- who comes in
    def test_no_good_token_no_answer(self):
        for h in ({}, {'Authorization': ''}, {'Authorization': 'Bearer'}, {'Authorization': 'Bearer '}, {'Authorization': 'Bearer wrong'}, {'Authorization': f'Basic {self.run_}'},
                  {'Authorization': self.run_}, {'Authorization': f'Bearer {self.run_}x'}, {'Authorization': 'Bearer ' + api_token.tokens()[1]['sha256']}, {'X-Planning-Key': self.run_}):
            for m, p in (('GET', 'v1/plans'), ('POST', 'v1/run/start'), ('GET', 'v1/none'), ('GET', 'v1'), ('GET', f'v1/plans?token={self.run_}')):
                code, a, hd = self.ask(m, p, **h); self.assertEqual((code, hd['WWW-Authenticate']), (401, 'Bearer'), (h, p)); self.assertIn('token', a['error'])
        self.assertEqual(self.audit(), [])

    def test_refused_before_its_body_is_read(self):
        for tok, code in ((None, 401), (self.read, 403)):        # the bytes never come: an answer at once
            self.assertEqual(self.ask('POST', 'v1/demand/upload', tok, **{'Content-Length': str(app.H.MAX_BODY)})[0], code)

    def test_a_call_in_the_body_of_a_call_is_never_read(self):
        """a refused body stays unread, and one with odd lengths is read short: what is left must not count as the next call, one
        that names no /v1/ and so asks for no token"""
        inner = b'POST /planning/api/plan/accept HTTP/1.1\r\nHost: x\r\nContent-Length: 12\r\n\r\n{"path":"p"}'
        with mock.patch.object(runner, 'accept_plan', return_value={}) as accept, mock.patch.object(runner, 'start', return_value={}):
            for tok, path, lengths, code in ((None, 'plans', f'Content-Length: {len(inner)}', 401), (self.read, 'plan/accept', f'Content-Length: {len(inner)}', 403),
                                             (self.read, 'plans', f'Content-Length: 0\r\nContent-Length: {len(inner)}', 403), (self.run_, 'demand/upload', 'Content-Length: 0', 200),
                                             (self.run_, 'demand/upload', 'Transfer-Encoding: chunked', 400)):
                with mock.patch.object(runner, 'save_upload', return_value='id'), socket.create_connection(('127.0.0.1', self.s.server_address[1]), 10) as k:
                    k.sendall(f'POST /planning/api/v1/{path} HTTP/1.1\r\nHost: x\r\n{lengths}\r\n'.encode() + (f'Authorization: Bearer {tok}\r\n' if tok else '').encode() + b'\r\n' + inner)
                    got = b''
                    try:
                        while more := k.recv(65536): got += more
                    except ConnectionResetError: pass
                self.assertEqual(re.findall(rb'HTTP/1.1 (\d+)', got), [str(code).encode()], (path, lengths)); self.assertIn(b'Connection: close', got)
            accept.assert_not_called()

    def test_closed_and_over_its_last_day(self):
        self.assertEqual(self.ask('GET', 'v1/plans', self.read)[0], 200)
        api_token.close('reader'); self.assertEqual(self.ask('GET', 'v1/plans', self.read)[0], 401); self.assertEqual(self.ask('GET', 'v1/plans', self.run_)[0], 200)
        last = dt.date.today() + dt.timedelta(days=api_token.DAYS)
        for day, code in ((last, 200), (last + dt.timedelta(days=1), 401)):
            with mock.patch.object(api_token, '_today', day.isoformat): self.assertEqual(self.ask('GET', 'v1/plans', self.run_)[0], code, day)

    def test_the_first_token_of_a_new_copy(self):
        with mock.patch.object(api_token, 'FILE', os.path.join(self.root, 'data', 'api_tokens.json')):
            text = api_token.make('first', 'read'); self.assertEqual(self.ask('GET', 'v1/plans', text)[0], 200)

    def test_a_tokens_file_that_cannot_be_read_opens_nothing(self):
        good = api_token.tokens()[1]
        for text in ('{', '[{}]', '[1]', '{"a": 1}', *(json.dumps([{k: v for k, v in good.items() if k != out}]) for out in ('name', 'scope', 'last_day')), *(json.dumps([dict(good, **{k: ['x']})]) for k in ('name', 'scope', 'last_day'))):
            self.put('api_tokens.json', text)
            with contextlib.redirect_stdout(io.StringIO()): self.assertEqual(self.ask('GET', 'v1/plans', self.run_)[0], 401, text)
        self.put('api_tokens.json', '{')
        with self.assertRaises(ValueError): api_token.make('new', 'read')            # and is not written over
        with open(api_token.FILE) as f: self.assertEqual(f.read(), '{')

    # ---- what a token opens
    def test_read_reads(self):
        self.assertEqual(self.ask('GET', 'v1/plans', self.read)[:2], (200, [])); self.assertFalse(self.ask('GET', 'v1/run/status', self.read)[1]['running'])
        self.assertEqual(self.ask('GET', 'v1/backlog', self.read)[0], 200); self.assertEqual(self.ask('HEAD', 'v1/plans', self.read)[0], 200)
        self.assertEqual(self.ask('GET', 'v1/download?path=90_Plans/A/x.txt', self.read)[:2], (200, 'plan'))
        self.assertEqual(self.ask('GET', 'v1/plan', self.read)[0], 400)                                   # the route itself answers: path is required

    def test_a_token_gets_files_of_plans_only(self):
        for p in ('free/y.txt', 'atc.db', 'api_tokens.json', '90_Plans/../api_tokens.json'):
            for way in ('download', 'image'): self.assertEqual(self.ask('GET', f'v1/{way}?path={p}', self.run_)[0], 404, p)
        self.assertEqual(self.ask('GET', 'download?path=free/y.txt')[:2], (200, 'free'))                  # the screens as before
        self.assertEqual(self.ask('GET', 'download?path=api_tokens.json')[0], 404)

    def test_a_read_token_starts_nothing(self):
        with mock.patch.object(runner, 'start') as go, mock.patch.object(runner, 'nest_existing') as nest, mock.patch.object(runner, 'save_upload') as up:
            for p in ('run/start', 'plan/nest', 'demand/upload'):
                code, a, _ = self.ask('POST', 'v1/' + p, self.read, dict(demand_id='d', start_date='2026-12-05', path='p')); self.assertEqual((code, a['error']), (403, 'This token only reads'), p)
            for f in (go, nest, up): f.assert_not_called()

    def test_never_by_a_read_or_run_token(self):
        with mock.patch.object(app.H, '_json', side_effect=AssertionError('it reached the route')):
            for tok in (self.read, self.run_):
                for p in NEVER: self.assertEqual(self.ask('POST', 'v1/' + p, tok, dict(path='p', run_id='r', values={}))[0], 403, p)
                for p in NEVER_READ: self.assertEqual(self.ask('GET', 'v1/' + p, tok)[0], 403, p)
                api_token._HITS.clear()

    def test_every_route_of_the_planner_is_open_or_closed_on_purpose(self):
        """a route that is new, or becomes a write, is not open by itself; every open one is there"""
        with open(app.__file__, encoding='utf-8') as f: src = f.read()
        get, post = src[src.index('def do_GET'):src.index('def do_HEAD')], src[src.index('def do_POST'):src.index('def _err')]
        there = {(m, r) for m, part in (('GET', get), ('POST', post)) for r in re.findall(r"'/api/([a-z_/]+)'", part)}
        for of, module in (('nest_lab', app.nest_lab), ('projects', app.projects)):                                                 # these name their own routes
            self.assertIn(f"startswith('/api/{of}/')", get); self.assertIn(f"startswith('/api/{of}/')", post)
            with open(module.__file__, encoding='utf-8') as f: own = f.read()
            own = own[own.index('def get(cfg, what, q)'):]; cut = own.index('def post(cfg, what, b)')
            there |= {(m, f'{of}/' + r) for m, part in (('GET', own[:cut]), ('POST', own[cut:])) for r in re.findall(r"'([a-z_]+)': lambda", part)}; there -= {('GET', of + '/'), ('POST', of + '/')}
        there -= {('POST', 'hand_nest/')}; there |= {('POST', 'hand_nest/' + r) for r in re.findall(r"what == '([a-z]+)': return self._send\(200, hand_nest\.", post)}
        self.assertEqual(api_token.ALL & api_token.CLOSED, set()); self.assertEqual(api_token.ALL | api_token.CLOSED, there)      # a new route: into one of the two, by a decision
        self.assertLess(api_token.READ, api_token.RUN); self.assertLess(api_token.RUN, api_token.ALL)
        for _, r in api_token.ALL: self.assertRegex(r, r'^[a-z_/]+$')                                           # what the proxy lets through (docs/deploy.md)
        self.assertEqual({p for m, p in api_token.RUN if m == 'POST'}, {'demand/upload', 'run/start', 'plan/nest', 'plan/cuts'}); self.assertEqual({m for m, _ in api_token.READ}, {'GET'})

    def test_a_run_token_builds_and_leaves_the_settings(self):
        with mock.patch.object(runner, 'save_upload', return_value='id') as up, mock.patch.object(runner, 'start', return_value=dict(run_id='R1')) as go, \
                mock.patch.object(runner, 'nest_existing', return_value=dict(run_id='R2')) as nest:
            self.assertEqual(self.ask('POST', 'v1/demand/upload', self.run_, b'PK', **{'X-Filename': 'w.xlsx'})[:2], (200, dict(id='id'))); up.assert_called_once_with('w.xlsx', b'PK')
            b = dict(demand_id='id', start_date='2026-12-05')
            self.assertEqual(self.ask('POST', 'v1/run/start', self.run_, b)[1], dict(run_id='R1')); self.assertEqual(go.call_args.kwargs['by'], 'claude')
            self.assertEqual(self.ask('POST', 'v1/plan/nest', self.run_, dict(path='p'))[1], dict(run_id='R2')); self.assertEqual(nest.call_args.kwargs, dict(by='claude'))
            for p, more in (('run/start', b), ('plan/nest', dict(path='p'))):
                code, a, _ = self.ask('POST', 'v1/' + p, self.run_, dict(more, nest_settings=dict(cut_path='off'))); self.assertEqual(code, 400); self.assertIn('no nesting settings', a['error'])
            self.assertEqual((go.call_count, nest.call_count), (1, 1))
            self.ask('POST', 'run/start', None, dict(b, nest_settings=dict(cut_path='off'))); self.assertNotIn('by', go.call_args.kwargs); self.assertEqual(go.call_args.args[7], dict(cut_path='off'))     # the screen's as before

    def test_a_tokens_nesting_saves_no_settings(self):
        now = nest_settings.read(app.CFG)['values']; other = 'off' if now['cut_path'] != 'off' else 'short'; p = dict(run_id='R1', demand_id='d', start_date='2026-12-05')
        self.put('90_Plans/A/p.xlsx', 'x')
        for own, ok in ((None, True), (dict(cut_path=now['cut_path']), True), (dict(cut_path=other), False)):
            with mock.patch.object(runner, '_built_params', return_value=dict(p, nest_vals=own)), mock.patch.object(runner, 'start', return_value={}) as go:
                if ok: runner.nest_existing(app.CFG, '90_Plans/A/p.xlsx', by='claude'); self.assertEqual((go.call_args.kwargs['nest_vals'], go.call_args.kwargs['by']), (None, 'claude'))
                else:
                    with self.assertRaisesRegex(ValueError, 'settings of its own'): runner.nest_existing(app.CFG, '90_Plans/A/p.xlsx', by='claude')
                    go.assert_not_called(); runner.nest_existing(app.CFG, '90_Plans/A/p.xlsx'); self.assertEqual(go.call_args.kwargs['nest_vals'], own)       # the screen's button as before

    def test_a_token_only_tries_the_cut_file(self):
        with mock.patch.object(app.cut_import, 'apply', return_value=dict(ok=True, dry_run=True)) as apply, mock.patch.object(app.cut_import, 'template', return_value=[]):
            for q in ('', '&dry_run=false', '&dry_run=', '&dry_run=True', '&dry_run=true&dry_run=false', '&dry_run=false&dry_run=true', '&dry_run=1', '&dry_run=true;x', '&dry%5Frun=false'):
                for tok in (self.run_, self.read): self.assertEqual(self.ask('POST', 'v1/plan/cuts?plan=P1' + q, tok, b'PK')[0], 403, q)
                api_token._HITS.clear()
            apply.assert_not_called(); self.assertEqual({x[2] for x in self.audit()}, {False})
            self.assertEqual(self.ask('POST', 'v1/plan/cuts?plan=P1&dry_run=true', self.read, b'PK')[0], 403); apply.assert_not_called()
            self.assertEqual(self.ask('POST', 'v1/plan/cuts?plan=P1&dry_run=true', self.run_, b'PK')[0], 200)
            self.assertEqual((apply.call_args.args[1:], apply.call_args.kwargs), (('P1', b'PK'), dict(dry_run=True, by='claude')))
            self.assertEqual([self.ask('GET', 'v1/plan/cuts/template?plan=P1', t)[0] for t in (self.read, self.run_)], [403, 200])

    # ---- all: what the screens do
    def test_all_reaches_what_the_others_do_not(self):
        with mock.patch.object(app.H, '_json', side_effect=RuntimeError('reached')), mock.patch.object(app.H, '_body', return_value=b''), mock.patch.object(runner, 'save_tracker', return_value='t'):
            for p in NEVER:
                if p in ('open_folder', 'plan/cuts'): continue
                code, a, _ = self.ask('POST', 'v1/' + p, self.all, {}); self.assertNotIn(code, (401, 403, 404), (p, a))
        for m, p in api_token.CLOSED: self.assertEqual(self.ask(m, 'v1/' + p, self.all, {} if m == 'POST' else None)[0], 403, p)
        self.assertEqual(self.ask('GET', 'v1/nest_settings', self.all)[0], 200)
        self.assertEqual([self.ask('POST', 'v1/projects/confirm', t, dict(model='x', version=1, sign='s'))[0] == 403 for t in (self.all, self.run_, self.read)], [False, True, True]); self.assertEqual([self.ask('GET', 'v1/projects/list', t)[0] == 403 for t in (self.all, self.run_, self.read)], [False, True, True])
        self.assertEqual(self.ask('GET', 'v1/download?path=free/y.txt', self.all)[:2], (200, 'free'))
        for p in ('atc.db', 'api_tokens.json', 'free/../api_tokens.json'): self.assertEqual(self.ask('GET', f'v1/download?path={p}', self.all)[0], 404, p)

    def test_all_writes_under_its_own_name(self):
        """never as the owner: the audit of a change, its note, the plan's parameters and the lab's decision"""
        who = lambda table: [r['actor'] for r in self.c.execute('SELECT actor FROM audit_log WHERE table_name=? ORDER BY id', (table,))]
        now = nest_settings.read(app.CFG)['values']['cut_path']; other = 'off' if now != 'off' else 'short'
        self.assertEqual(self.ask('POST', 'v1/nest_settings', self.all, dict(values=dict(cut_path=other)))[0], 200)
        self.assertEqual(self.ask('POST', 'nest_settings', None, dict(values=dict(cut_path=now)))[0], 200)
        self.assertEqual(who('nest_settings'), ['hand (token)', 'Beda (app)'])
        from core import backlog
        with mock.patch.object(backlog, 'resolve', return_value={}) as res, mock.patch.object(runner, 'save_actuals', return_value={}) as cuts, mock.patch.object(app.cut_import, 'apply', return_value=dict(ok=True, dry_run=False)) as apply, \
                mock.patch.object(app.nest_lab, 'post', return_value={}) as lab, mock.patch.object(runner, 'replan_plan', return_value={}) as re_, mock.patch.object(runner, 'rebatch', return_value={}) as batch, \
                mock.patch.object(runner, 'start', return_value={}) as go, mock.patch.object(runner, 'nest_existing', return_value={}) as nest:
            for p, b in (('backlog/resolve', dict(plan_id='P', model='m', assy='CF', keep='backlog')), ('plan/actuals', dict(path='p', seen='s')), ('nest_lab/decide_part', dict(model='m', by='Beda')), ('plan/replan', dict(path='p')), ('plan/batch', dict(path='p')),
                         ('run/start', dict(demand_id='d', start_date='2026-12-05', nest_settings=dict(cut_path=other))), ('plan/nest', dict(path='p', nest_settings=dict(cut_path=other)))):
                self.assertEqual(self.ask('POST', 'v1/' + p, self.all, b)[0], 200, p)
            self.assertEqual(self.ask('POST', 'v1/plan/cuts?plan=P1&dry_run=false', self.all, b'PK')[0], 200)
            self.assertEqual({m.call_args.kwargs['by'] for m in (res, cuts, apply, re_, batch, go, nest)}, {'hand'}); self.assertFalse(apply.call_args.kwargs['dry_run'])
            self.assertEqual(lab.call_args.args[2]['by'], 'hand'); self.assertEqual(go.call_args.args[7], dict(cut_path=other)); self.assertTrue(nest.call_args.kwargs['may_set'])

    def test_a_scope_is_changed_and_the_text_stays(self):
        self.assertEqual(self.ask('GET', 'v1/nest_settings', self.run_)[0], 403)
        with contextlib.redirect_stdout(io.StringIO()): api_token.main(['scope', 'claude', 'all'])
        self.assertEqual(self.ask('GET', 'v1/nest_settings', self.run_)[0], 200); self.assertEqual(self.ask('GET', 'v1/nest_settings', self.read)[0], 403)
        api_token.rescope('claude', 'read'); self.assertEqual(self.ask('POST', 'v1/run/start', self.run_, {})[0], 403)
        api_token.close('claude')
        for a in (('claude', 'all'), ('nobody', 'all'), ('reader', 'admin')):
            with self.assertRaises(ValueError): api_token.rescope(*a)
        self.assertEqual(self.ask('GET', 'v1/plans', self.run_)[0], 401)

    # ---- how often, and what is written
    def test_sixty_calls_a_minute(self):
        with mock.patch.object(api_token.time, 'monotonic', return_value=1000.0) as clock:
            self.assertEqual({self.ask('GET', 'v1/run/status', self.run_)[0] for _ in range(60)}, {200})
            code, _, h = self.ask('GET', 'v1/run/status', self.run_); self.assertEqual((code, h['Retry-After']), (429, '60'))
            for _ in range(3): self.assertEqual(self.ask('POST', 'v1/run/start', self.run_, {})[0], 429)
            self.assertEqual(self.ask('GET', 'v1/run/status', self.read)[0], 200)                                # each token has its own
            clock.return_value = 1060.0; self.assertEqual(self.ask('GET', 'v1/run/status', self.run_)[0], 200)
        self.assertEqual([x for x in self.audit() if not x[2]], [('claude (token)', 'GET run/status', False)])     # the first of the minute

    def test_every_call_is_in_the_audit_under_the_tokens_name(self):
        self.ask('GET', 'v1/plans', self.read); self.ask('POST', 'v1/plan/accept', self.run_, dict(path='p')); self.ask('GET', 'plans')
        self.assertEqual(self.audit(), [('reader (token)', 'GET plans', True), ('claude (token)', 'POST plan/accept', False)])
        with mock.patch.object(app.db, '_audit', side_effect=OSError('no place')), mock.patch.object(runner, 'start') as go, contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(self.ask('POST', 'v1/run/start', self.run_, dict(demand_id='d', start_date='x'))[0], 500); go.assert_not_called()

    def test_the_next_call_on_the_same_connection_has_no_token(self):
        c = http.client.HTTPConnection('127.0.0.1', self.s.server_address[1], timeout=10); self.addCleanup(c.close)
        for path, h, want in (('v1/plans', {'Authorization': f'Bearer {self.run_}'}, 200), ('download?path=free/y.txt', {}, 200), ('v1/plans', {}, 401)):
            c.request('GET', '/planning/api/' + path, headers=h); r = c.getresponse(); r.read(); self.assertEqual(r.status, want, path)

    def test_a_page_of_another_site_and_the_lock_stand_as_before(self):
        self.assertEqual(self.ask('POST', 'v1/run/start', self.run_, {}, **{'Sec-Fetch-Site': 'cross-site'})[0], 403)
        with mock.patch.dict(os.environ, PLANNING_SHARED_KEY='k' * 24):
            self.assertEqual(self.ask('GET', 'v1/plans', self.run_)[0], 401); self.assertEqual(self.ask('GET', 'v1/plans', self.run_, **{'X-Planning-Key': 'k' * 24})[0], 200)

    # ---- made and closed on the server
    def test_the_tokens_stay_out_of_the_repository_and_the_image(self):
        for f in ('.gitignore', '.dockerignore'):
            p = os.path.join(APP, '..', f)
            if os.path.exists(p):               # not in the image
                with open(p, encoding='utf-8') as x: self.assertIn('97_App/data/api_tokens.json*', x.read().split(), f)

    def test_the_command(self):
        def do(*a):
            out = io.StringIO()
            with contextlib.redirect_stdout(out): api_token.main(list(a))
            return out.getvalue()
        text = do('make', 'phone', 'read', '--days', '7').split()[-1]
        self.assertEqual(self.ask('GET', 'v1/plans', text)[0], 200)
        with open(api_token.FILE, encoding='utf-8') as f: kept = f.read()
        for t in (text, self.read, self.run_): self.assertNotIn(t, kept)
        self.assertIn((dt.date.today() + dt.timedelta(days=7)).isoformat(), do('list')); self.assertNotIn(text, do('list'))
        self.assertEqual(os.stat(api_token.FILE).st_mode & 0o777, 0o600 if os.name != 'nt' else os.stat(api_token.FILE).st_mode & 0o777)
        do('close', 'phone'); self.assertIn('closed', do('list')); self.assertEqual(self.ask('GET', 'v1/plans', text)[0], 401)
        for bad in (('make', 'phone', 'read'), ('make', 'Beda', 'read'), ('make', 'a b', 'read'), ('make', 'n', 'read', '--days', '0'), ('make', 'n', 'read', '--days', '366'), ('close', 'nobody')):
            with self.assertRaises(SystemExit) as e: do(*bad)
            self.assertIsInstance(e.exception.code, str, bad)
        with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()): do('make', 'n', 'admin')

    @unittest.skipIf(os.name == 'nt', 'the server is Linux')
    def test_made_and_closed_at_the_same_moment(self):
        """by processes of their own, as on the server: no close is lost, no new token either"""
        for i in range(8): api_token.make(f'old{i}', 'read')
        do = f'import sys; sys.path.insert(0, {APP!r}); from core import api_token; api_token.FILE = {api_token.FILE!r}; api_token.main(sys.argv[1:])'
        ps = [subprocess.Popen([sys.executable, '-c', do, *a], stdout=subprocess.DEVNULL) for i in range(8) for a in (('close', f'old{i}'), ('make', f'new{i}', 'read'))]
        self.assertEqual({p.wait(60) for p in ps}, {0}); now = {t['name']: api_token.closed(t) for t in api_token.tokens()}
        self.assertEqual(now, {'reader': None, 'claude': None, 'hand': None, **{f'old{i}': 'closed' for i in range(8)}, **{f'new{i}': None for i in range(8)}})


if __name__ == '__main__':
    unittest.main()
