"""The door for a program (/api/v1/..., E1): a call is answered only with a token, and a token opens only what its scope lists here.
  read  the plans, the state of the builds, a plan's files, the backlog
  run   read, and upload a week's workbook, start a build, generate nesting; the actual cuts' file: its template and its dry run
  all   what the planner's own screens do: accept, delete, actual cuts, settings, re-plan, batch sizes, stop, what-if, manual plan,
        free nesting, a nest changed by hand, Nesting lab, projects, Today, a change of a plan. Not its copilot (each answer is paid) and nothing of CLOSED
A route of tomorrow is closed to every token until it is written here: a test asks for each one. A token has a name (the actor of its calls in the audit), a scope and a last day. Its text is shown once, when it is
made; the file in the data volume keeps its sha256 only. Made and closed on the server, from 97_App:
  python -m core.api_token make <name> read|run|all [--days 90]
  python -m core.api_token scope <name> read|run|all          (a token that is there opens more, or less; its text stays)
  python -m core.api_token close <name>
  python -m core.api_token list"""
import argparse, collections, contextlib, datetime as dt, hashlib, hmac, json, os, re, secrets, sys, threading, time, urllib.parse
from .common import DATA_DIR

FILE = os.path.join(DATA_DIR, 'api_tokens.json')
PREFIX = '/api/v1/'
READ = {('GET', p) for p in ('plans', 'plan', 'run/status', 'backlog', 'nesting', 'image', 'download', 'plan/accept_check', 'plan/backlog_conflicts',
                             'plan/balance_trimmed', 'plan/batch', 'plan/capacity', 'plan/fit', 'plan/nest_preview')}
RUN = READ | {('GET', 'demand'), ('GET', 'demand/preview'), ('GET', 'plan/cuts/template'), ('POST', 'demand/upload'), ('POST', 'run/start'), ('POST', 'plan/nest'),
              ('POST', 'plan/cuts')}
PROJECTS = {('GET', 'projects/' + p) for p in ('list', 'one', 'lines', 'reading', 'file', 'counts')} | {
    ('POST', 'projects/' + p) for p in ('upload', 'keep', 'drop', 'answer', 'counts', 'confirm', 'use', 'change')}
LAB = {('GET', 'nest_lab/' + p) for p in ('overview', 'parts', 'experiments', 'experiment', 'proposals', 'picture')} | {
    ('POST', 'nest_lab/' + p) for p in ('start', 'again', 'stop', 'compare', 'decide_part', 'decide_sheet', 'decide_proposal', 'delete')}
TODAY = {('GET', 'today')} | {('GET', 'today/' + p) for p in ('stock', 'program', 'cuts', 'papers')} | {('POST', 'today/' + p) for p in ('stock', 'done', 'time', 'undo')}
HAND = {('GET', 'hand_nest/' + p) for p in ('list', 'state', 'open')} | {('POST', 'hand_nest/' + p) for p in ('do', 'lay', 'save', 'nest')}      # a nest changed by hand (A044)
CHANGE = {('GET', 'change'), ('GET', 'change/status'), ('POST', 'change/start'), ('POST', 'change/build')}
ALL = RUN | LAB | PROJECTS | TODAY | HAND | CHANGE | {('GET', p) for p in (
    'nest_settings', 'library/tables', 'library/table', 'trackers', 'sims', 'sim/status', 'compares', 'compare/status', 'manual/status', 'manual/session',
    'free_nest/models', 'free_nest/parts', 'free_nest/stock', 'free_nest/jobs', 'free_nest/lines', 'free_nest/operator', 'free_nest/result', 'plan/delete_check', 'run/delete_check', 'plan/actuals',
    'plan/replan', 'day_excel')} | {('POST', p) for p in (
    'plan/accept', 'plan/delete', 'run/delete', 'upload/delete', 'plan/actuals', 'backlog/resolve', 'nest_settings', 'plan/replan', 'plan/batch', 'run/cancel',
    'plan/dxf', 'plan/nest_preview/draw', 'tracker/upload', 'sim/start', 'compare/start', 'manual/start', 'manual/find', 'manual/check', 'manual/save',
    'free_nest/start', 'free_nest/stop', 'free_nest/delete')}
CLOSED = {('GET', 'ping'), ('GET', 'busy'), ('POST', 'open_folder'), ('GET', 'nest_lab/talk'), ('POST', 'nest_lab/ask')}      # to every token, on purpose
SCOPES = dict(read=READ, run=RUN, all=ALL)
ONLY_WITH = {('POST', 'plan/cuts'): ('dry_run', 'true')}         # open to a run token only when its address says this, once: to write the cuts takes `all`
A_MINUTE = 60                   # calls a token may make in any 60 seconds
DAYS, MAX_DAYS = 90, 365
_HITS, _OVER, _LOCK = {}, {}, threading.Lock()


class Refused(Exception):
    """a call the door does not let in: its HTTP code and why; name = the token's, for the audit; None: nothing to write"""
    def __init__(self, code, why, name=None):
        super().__init__(why); self.code, self.name = code, name


def _sha(text): return hashlib.sha256(text.encode('utf-8', 'surrogateescape')).hexdigest()


def tokens():
    """the kept tokens; [] when none was ever made. A file that cannot be read is an error, so nothing writes over it"""
    if not os.path.exists(FILE): return []
    with open(FILE, encoding='utf-8') as f: return json.load(f)


def _today(): return dt.date.today().isoformat()


def closed(t):
    """why a token opens nothing any more, None while it is good (its last day is still a good one)"""
    return 'closed' if t.get('closed') else 'over its last day' if t['last_day'] < _today() else None


def enter(authorization, method, route, query=''):
    """a call to /api/v1/<route>?<query> -> its token's record, else Refused: 401 no good token, 429 too many calls, 403 not open to it"""
    kind, _, text = (authorization or '').partition(' '); sha = _sha(text.strip())
    try:
        t = next((t for t in tokens() if hmac.compare_digest(t['sha256'], sha)), None) if kind.lower() == 'bearer' else None
        if t and (closed(t) or not all(t[k] and isinstance(t[k], str) for k in ('name', 'scope'))): t = None
    except (OSError, ValueError, KeyError, TypeError) as e:
        print('The tokens cannot be read, so none is taken:', type(e).__name__); t = None
    if t is None: raise Refused(401, 'This address needs a token that is good: Authorization: Bearer <token>')
    with _LOCK:
        now = time.monotonic(); hits = _HITS.setdefault(t['name'], collections.deque())
        while hits and now - hits[0] >= 60: hits.popleft()
        if len(hits) >= A_MINUTE:           # the audit gets the first of a minute: a program that calls on and on does not fill it
            told = now - _OVER.get(t['name'], -60) < 60
            if not told: _OVER[t['name']] = now
            raise Refused(429, f'More than {A_MINUTE} calls in a minute: wait a little', None if told else t['name'])
        hits.append(now)
    if (('GET' if method == 'HEAD' else method), route) not in SCOPES.get(t['scope'], ()):
        raise Refused(403, 'This token only reads' if (method, route) in RUN else 'This is not open to a token: it is done on the planner\'s own page', t['name'])
    k, v = ONLY_WITH.get((method, route), (None, None)) if t['scope'] != 'all' else (None, None)
    if k and urllib.parse.parse_qs(query, keep_blank_values=True).get(k) != [v]:
        raise Refused(403, f'A token only tries this out ({k}={v}): the rest is done on the planner\'s own page', t['name'])
    return t


@contextlib.contextmanager
def _alone():
    """one make or close at a time, whatever process it runs in: each writes the whole file, so the second would undo the first"""
    os.makedirs(os.path.dirname(FILE), exist_ok=True)
    with open(FILE + '.lock', 'w') as f:
        try: import fcntl
        except ImportError: fcntl = None        # Windows: a PC, one person
        if fcntl: fcntl.flock(f, fcntl.LOCK_EX)
        yield


def _save(rows):
    from .db import _atomic_write
    _atomic_write(FILE, json.dumps(rows, indent=1).encode('utf-8')); os.chmod(FILE, 0o600)


def make(name, scope, days=DAYS):
    """a new token -> its text, which nothing keeps"""
    if not re.fullmatch(r'[A-Za-z0-9_-]{1,40}', name or ''): raise ValueError('A name is 1 to 40 letters, digits, - or _')
    if name.lower() == 'beda': raise ValueError('That is the owner\'s name: what a token does is told apart from it by its own')
    if scope not in SCOPES: raise ValueError(f'The scope is one of {", ".join(SCOPES)}')
    if not 1 <= days <= MAX_DAYS: raise ValueError(f'A token is good for 1 to {MAX_DAYS} days')
    with _alone():
        rows = tokens()
        if any(t['name'] == name for t in rows): raise ValueError(f'There is or was a token {name!r}: take another name, the audit tells them apart by it')
        text = 'atcp_' + secrets.token_urlsafe(32)
        _save(rows + [dict(name=name, scope=scope, sha256=_sha(text), made=_today(), last_day=(dt.date.today() + dt.timedelta(days=days)).isoformat(), closed=None)])
    return text


def close(name):
    with _alone():
        rows = tokens(); t = next((t for t in rows if t['name'] == name), None)
        if t is None: raise ValueError(f'No token is named {name!r}')
        t['closed'] = t.get('closed') or _today(); _save(rows)


def rescope(name, scope):
    """what a token opens from its next call on; its text and its last day stay"""
    if scope not in SCOPES: raise ValueError(f'The scope is one of {", ".join(SCOPES)}')
    with _alone():
        rows = tokens(); t = next((t for t in rows if t['name'] == name), None)
        if t is None: raise ValueError(f'No token is named {name!r}')
        if closed(t): raise ValueError(f'Token {name!r} is {closed(t)}: make a new one')
        t['scope'] = scope; _save(rows)


def main(argv=None):
    p = argparse.ArgumentParser(prog='python -m core.api_token', description='The tokens of /api/v1/'); s = p.add_subparsers(dest='do', required=True)
    m = s.add_parser('make'); m.add_argument('name'); m.add_argument('scope', choices=list(SCOPES)); m.add_argument('--days', type=int, default=DAYS)
    r = s.add_parser('scope'); r.add_argument('name'); r.add_argument('scope', choices=list(SCOPES))
    s.add_parser('close').add_argument('name'); s.add_parser('list'); a = p.parse_args(argv)
    try:
        if a.do == 'make':
            text = make(a.name, a.scope, a.days)
            print(f'Token {a.name} ({a.scope}, {a.days} days). It is shown this once, keep it now:\n{text}')
        elif a.do == 'scope': rescope(a.name, a.scope); print(f'Token {a.name} is {a.scope} now')
        elif a.do == 'close': close(a.name); print(f'Token {a.name} is closed')
        else:
            for t in tokens(): print(f"{t['name']}  {t['scope']}  made {t['made']}  last day {t['last_day']}  {closed(t) or 'good'}")
    except ValueError as e: sys.exit(str(e))


if __name__ == '__main__':
    main()
