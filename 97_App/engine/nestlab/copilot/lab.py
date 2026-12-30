"""Capability A1: experiments. One service for both ways of working: a person who sets everything, and the copilot. Neither can do
anything here the other one cannot, and no rule is decided anywhere else.

    lab = Lab(Library(table, index, shapes), Approved(profiles={'factory': profile}, sheets={'4mm MS': (Sheet(l, w),)}), folder)
    e = lab.configure(Config(model, units=30, strategy='auto'))          # checked and stored, nothing is laid
    lab.run(e['id'], wait=60); lab.results(e['id']); lab.compare([a, b]); lab.recommend([a, b], ['complete', 'sheets'])

An experiment is a trial: nothing of it goes to the plan, to the machines or into a rule. What is approved comes from a person
(`Approved`, `decide`); experiments only choose among it. The same settings on the same data are the same experiment."""
from __future__ import annotations
import contextlib
import errno
import hashlib
import json
import os
import re
import threading
import time
from collections.abc import Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass, field, fields, replace

try: import fcntl
except ImportError: fcntl = None; import msvcrt                          # Windows

from ..demand import Drawn, Links, OpenError, count, jobs
from ..geometry import Stock
from ..place import EngineError, Rectangles
from ..place.job import Engine
from ..produce import PRESETS, Later, Order, Result, Search, Strategy, complete_units, limiting, produce
from ..rules import Profile, Shape, Sheet, render_layout

GOALS = {'complete': -1, 'sheets': 1, 'programs': 1, 'utilisation': -1, 'cut_length': 1, 'pierces': 1, 'pulled': -1}           # -1: more is better
GONE = 'the program ended while it was running'
KINDS = ('preference', 'rule', 'release', 'data')


class LabError(ValueError):
    """What was asked for cannot be done, and why."""


@dataclass(frozen=True)
class Accepted:
    """What a person decided about the open parts of a model (`demand.count`)."""
    accept: frozenset[str] = frozenset()
    given: Mapping[str, int] = field(default_factory=dict)
    leave: frozenset[str] = frozenset()
    stock: Mapping[str, str] = field(default_factory=dict)       # '5mm MS', where neither the drawing nor the table says all of it


@dataclass(frozen=True)
class Approved:
    """What a person approved. An experiment names one of each."""
    profiles: Mapping[str, Profile]
    sheets: Mapping[str, Sequence[Sheet]]                        # by the stock, as it is written: '4mm MS'; the first one is used where none is named
    strategies: Mapping[str, Strategy] = field(default_factory=lambda: {s.name: s for s in PRESETS})
    engines: Mapping[str, Engine] = field(default_factory=lambda: {'rectangles': Rectangles()})
    parts: Mapping[str, Accepted] = field(default_factory=dict)  # by the model
    fillers: Mapping[str, frozenset[str]] = field(default_factory=dict)          # by the model: parts that may lie on a sheet of any model
    least_margin: float | None = None
    most_seconds: float = 60.0           # of search, for one layout
    most_units: int = 1000


LAYING = 'settled'                       # how layouts are made; a new word where that changes, so a trial of before is not taken for one of now


@dataclass(frozen=True)
class Config:
    model: str
    units: int
    strategy: str = 'repeat_fill'
    profile: str | None = None           # None = the only one there is
    engine: str | None = None            # None = all of them, the best result is taken
    assemblies: tuple[str, ...] | None = None    # None = the whole model
    stocks: tuple[str, ...] | None = None        # '4mm MS'; None = all
    sheet: str | None = None             # '2440x1220', one of the approved sizes; None = the first one of each stock
    kit: int | None = None               # units of a kit; None = searched
    later: tuple[tuple[str, int, int], ...] = ()                 # (model, units, day): what may fill the free room, day 1 is the next one
    seconds: float = 10.0                # of search, for one layout
    seed: int = 1

    def __post_init__(self):
        for name in ('assemblies', 'stocks'):
            if (v := getattr(self, name)) is not None: object.__setattr__(self, name, tuple(sorted(set(v))) or None)
        object.__setattr__(self, 'later', tuple(tuple(x) for x in self.later))


class Lab:
    def __init__(self, source, approved: Approved, folder: str | None = None):
        """folder: experiments, proposals and preferences are kept there; without one they last as long as the object."""
        self.source, self.approved, self.folder = source, approved, folder
        self._experiments: dict[str, dict] = {}
        self._made: dict[str, dict[str, Result]] = {}              # layouts, for the pictures; not stored
        self._ready: dict[str, dict] = {}
        self._running: dict[str, object] = {}
        self._lock, self._pool = threading.RLock(), ThreadPoolExecutor(1, 'nestlab')
        self._proposals: list[dict] = []
        if folder: os.makedirs(folder, exist_ok=True)
        self._refresh()

    # what there is

    def models(self) -> list[str]: return self.source.models()

    def parts(self, model: str) -> dict:
        links, known = self._links(model), self.approved.parts.get(model, Accepted())
        rows = []
        for k in links.links:
            for p, n in zip(k.parts, k.counts):
                x1, y1, x2, y2 = Shape.of(p.name, p.part).polygon.bounds
                stock = known.stock.get(p.name) or (str(p.stock) if p.stock else None)
                rows.append({'part': p.name, 'assembly': ', '.join(sorted({r.group for r in k.rows if r.group})) or None, 'stock': stock, 'per_unit': known.given.get(p.name, n),
                             'size': [round(x2 - x1, 1), round(y2 - y1, 1)], 'open': list(k.open), 'decided': self._decided(known, p, n)})
        rows += [{'part': r.id, 'assembly': r.group, 'stock': str(r.stock), 'per_unit': r.count, 'size': None, 'open': [links.reasons.get(r.id, 'no drawing')], 'decided': 'left out' if r.id in known.leave else None} for r in links.without_part]
        return {'model': model, 'parts': rows, 'waiting_for_a_person': [r['part'] for r in rows if r['open'] and not r['decided']]}

    def materials(self) -> list[dict]:
        return [{'stock': s, 'sheets': [_size(x) for x in sizes]} for s, sizes in sorted(self.approved.sheets.items())]

    def rules(self) -> dict:
        a = self.approved
        return {'profiles': {n: p.values() for n, p in a.profiles.items()}, 'strategies': {n: asdict(s) for n, s in a.strategies.items()}, 'engines': sorted(a.engines),
                'least_margin': a.least_margin, 'most_seconds': a.most_seconds, 'most_units': a.most_units, 'goals': list(GOALS), 'preferences': self.preferences()}

    def demand(self, model: str | None = None) -> dict:
        units = self.source.demand()
        if units is None: return {'known': False, 'why': 'no plan was read'}
        return {'known': True, 'units': {m: dict(u) for m, u in units.items() if model in (None, m)}}

    def operator(self, model: str) -> dict:
        return {'model': model, 'programs': self.source.operator(model), 'note': 'how many units a program was made for is not known: only its utilisation can be compared'}

    # experiments

    def check(self, config: Config) -> list[str]:
        """What is wrong with it; empty = it can be run."""
        try: self._prepare(config)
        except LabError as e: return [str(e)]
        return []

    def configure(self, config: Config, by: str = 'person') -> dict:
        ready = self._prepare(config)
        with self._alone():
            self._refresh()
            e = self._experiments.get(ready['id'])
            if e is None:
                e = self._experiments[ready['id']] = {'id': ready['id'], 'status': 'configured', 'by': by, 'created': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()), 'config': _plain(asdict(config)),
                                                      'profile_hash': ready['profile'].hash, 'pieces_hash': ready['pieces'], 'units': config.units, 'todo': list(ready['orders']), 'not_laid': ready['not_laid'], 'stocks': {}, 'why': None}
                self._store(e)
            self._ready[e['id']] = ready
            return self._short(e)

    def run(self, id: str, wait: float | None = None) -> dict:
        """Starts it and waits so many seconds; None = until it is done. One that is done or running is not started again."""
        end = None if wait is None else time.monotonic() + wait
        while True:
            with self._lock:
                if id not in self._running and self._get(id)['status'] != 'done': self._start(id)
                e, job = self._get(id), self._running.get(id)
            if job is not None:
                try: job.result(None if end is None else max(end - time.monotonic(), 0))
                except TimeoutError: pass
            if job is not None or e['status'] == 'done' or end is not None and time.monotonic() >= end: return self.results(id)
            time.sleep(0.2)                                                    # another program lays it; if it ends before that is done, it is laid here

    def _start(self, id: str) -> None:
        """Nothing happens where another program lays it."""
        held = self._hold(id, 0 if self._get(id)['status'] == 'running' else 0.5)                 # who only looks holds it for a moment as well
        if held is None: return
        try:
            e = self._get(id)                                                  # it may have been finished before it was held
            if e['status'] == 'done': held.__exit__(None, None, None); return
            ready = self._ready.get(id) or self._prepare(_config(e['config']))
            if ready['id'] != id: raise LabError(f'{id}: the data or the approved rules changed since it was configured: configure it again')
            e.update(status='running', why=None, stocks={}); self._store(e)
            self._running[id] = self._pool.submit(self._work, e, ready, held)
        except BaseException:
            held.__exit__(None, None, None); self._experiments.pop(id, None) if self.folder else None
            raise

    def results(self, id: str) -> dict:
        with self._lock:
            e = self._get(id)
            out = {**self._short(e), 'config': e['config'], 'progress': f'{len(e["stocks"])} of {len(e["todo"])} stocks', 'by_stock': {s: {k: v for k, v in r.items() if k not in ('programs_list', 'violations')} for s, r in e['stocks'].items()}}
        return _copy(out)

    def experiments(self, model: str | None = None) -> list[dict]:
        with self._lock:
            self._refresh()
            return _copy([self._short(e) for e in sorted(self._experiments.values(), key=lambda e: e['created'], reverse=True) if model in (None, e['config']['model'])])

    # what they say

    def compare(self, ids: Sequence[str], operator: bool = False) -> dict:
        """The totals side by side, and how far each one is from the first. Only of orders for the same pieces."""
        es = self._done(ids)
        rows = [{'id': e['id'], 'strategy': e['config']['strategy'], 'not_laid': e['not_laid'], **e['totals']} for e in es]
        first = rows[0]
        out = {'experiments': rows, 'against_the_first': [{'id': r['id'], **{g: round(r[g] - first[g], 4) for g in GOALS}} for r in rows[1:]],
               'best_of_each': {g: [r['id'] for r in rows if r['ok'] and r[g] == best] for g in GOALS if (best := min((r[g] for r in rows if r['ok']), key=lambda v: v * GOALS[g], default=None)) is not None}}
        if operator: out['operator'] = self.operator(es[0]['config']['model'])
        return _copy(out)

    def utilisation(self, id: str) -> dict:
        e, = self._done([id])
        return _copy({'id': id, 'utilisation': e['totals']['utilisation'], 'by_stock': [{'stock': s, 'sheet': r['sheet'], 'sheets': r['sheets'], 'utilisation': r['utilisation'], 'waste_m2': r['waste_m2'], 'offcut_m2': r['offcut_m2'],
                      'programs': [{k: p[k] for k in ('runs', 'part', 'pieces', 'utilisation')} for p in sorted(r['programs_list'], key=lambda p: p['utilisation'])[:5]]} for s, r in e['stocks'].items()],
                      'note': 'programs: the five worst filled; offcut is the part of the waste that is left as one strip'})

    def completeness(self, id: str) -> dict:
        e, = self._done([id])
        return _copy({'id': id, 'units': e['units'], 'complete': e['totals']['complete'], 'kept_back_by': e['totals']['kept_back_by'], 'not_laid': e['not_laid'],
                      'note': 'complete counts what was laid; with something in not_laid the units are not whole yet', 'by_stock': {s: {'complete': r['complete'], 'missing': r['missing']} for s, r in e['stocks'].items()}})

    def validation(self, id: str) -> dict:
        e, = self._done([id])
        return _copy({'id': id, 'ok': e['totals']['ok'], 'profile': e['config']['profile'], 'profile_hash': e['profile_hash'], 'by_stock': {s: {'ok': r['ok'], 'violations': r['violations'], 'engines': r['engines'], 'margins': r['margins'], 'notes': r['notes']} for s, r in e['stocks'].items()}})

    def recommend(self, ids: Sequence[str], goals: Sequence[str] = ('complete', 'sheets', 'programs', 'cut_length')) -> dict:
        """The order of the experiments by these goals, the first goal first. One with a violation or a missing piece is never recommended."""
        if not goals or set(goals) - set(GOALS) or len(set(goals)) < len(goals): raise LabError(f'goals: one or more of {list(GOALS)}, each once')
        es, now = self._done(ids), {p.hash for p in self.approved.profiles.values()}
        wrong = {e['id']: 'it breaks a rule or pieces are missing' if not e['totals']['ok'] else 'its rule profile is not approved any more' for e in es if not e['totals']['ok'] or e['profile_hash'] not in now}
        good = [e for e in es if e['id'] not in wrong]
        key = lambda e: [e['totals'][g] * GOALS[g] for g in goals]
        ranked = sorted(good, key=key)
        beaten = lambda e: next((o['id'] for o in good if o is not e and all(a <= b for a, b in zip(key(o), key(e))) and key(o) != key(e)), None)
        return _copy({'goals': list(goals), 'recommended': ranked[0]['id'] if ranked else None, 'equal': [e['id'] for e in ranked[1:] if key(e) == key(ranked[0])],
                      'ranking': [{'id': e['id'], **{g: e['totals'][g] for g in goals}, 'behind_the_first': {g: round(e['totals'][g] - ranked[0]['totals'][g], 4) for g in goals}, 'no_better_in_anything_than': beaten(e)} for e in ranked],
                      'left_out': [{'id': i, 'why': why} for i, why in wrong.items()], 'note': 'a recommendation; a person decides'})

    def pictures(self, id: str, folder: str) -> list[str]:
        """Every program of an experiment that was run by this object."""
        if id not in self._made: raise LabError(f'{id}: it was laid earlier or by another program: its layouts are not kept')
        os.makedirs(folder, exist_ok=True)
        out = []
        for stock, r in self._made[id].items():
            for k, p in enumerate(r.programs):
                out.append(os.path.join(folder, _picture(id, stock, k, p.runs)))
                render_layout(p.report, out[-1] + '.new.png'); os.replace(out[-1] + '.new.png', out[-1])             # a picture is whole or not there
        return out

    def forget(self, id: str) -> dict:
        """Takes the stored result away and returns it, so that it can be laid again: for one whose pictures were never made."""
        with self._alone():
            held = self._hold(id, 0)
            if held is None or id in self._running: raise LabError(f'{id} is being laid')
            with held:
                old = _copy(self._get(id)); self._experiments.pop(id, None); self._made.pop(id, None)
                if self.folder:
                    with contextlib.suppress(FileNotFoundError): os.remove(os.path.join(self.folder, id + '.json'))
            return old

    def programs(self, id: str) -> dict:
        """Every program by stock, with the name of its picture in the folder that was given to `pictures`."""
        e, = self._done([id])
        return _copy({s: [{**p, 'picture': _picture(id, s, k, p['runs'])} for k, p in enumerate(r['programs_list'])] for s, r in e['stocks'].items()})

    # what only a person decides

    def propose(self, kind: str, text: str, by: str = 'copilot') -> dict:
        """Something for a person to decide. It changes nothing."""
        if kind not in KINDS or not text.strip(): raise LabError(f'a proposal has a text and one of these kinds: {KINDS}')
        with self._alone():
            ps = self.proposals()
            ps.append({'number': len(ps) + 1, 'kind': kind, 'text': text.strip(), 'by': by, 'status': 'waits for a person', 'decided_by': None})
            self._keep(ps)
            return ps[-1]

    def proposals(self) -> list[dict]:
        if not self.folder: return _copy(self._proposals)
        try:
            return _load(os.path.join(self.folder, 'proposals.json'))
        except FileNotFoundError: return []

    def _keep(self, proposals: list[dict]) -> None:
        if self.folder: _write(os.path.join(self.folder, 'proposals.json'), proposals)
        else: self._proposals = _copy(proposals)

    def decide(self, number: int, yes: bool, by: str) -> dict:
        """For the screen of a person: no tool of the copilot comes here. Approved, a preference is used from now on; a rule, a release or
        a correction of data is still carried out by a person."""
        if not by.strip(): raise LabError('who decides?')
        with self._alone():
            ps = self.proposals()
            p = next((p for p in ps if p['number'] == number), None)
            if p is None: raise LabError(f'no proposal {number}')
            if p['decided_by']: raise LabError(f'proposal {number} was decided already, by {p["decided_by"]}')
            p.update(status='approved' if yes else 'refused', decided_by=by.strip()); self._keep(ps)
            return p

    def preferences(self) -> list[str]:
        return [p['text'] for p in self.proposals() if p['kind'] == 'preference' and p['status'] == 'approved']

    # inside

    @staticmethod
    def _decided(known: Accepted, p: Drawn, n: int | None) -> str | None:
        """None where `count` or `jobs` would still refuse."""
        if p.name in known.leave: return 'left out'
        if p.name not in known.stock and (p.stock is None or None in (p.stock.thickness, p.stock.material)): return None
        if p.name in known.given and (not p.doubt or p.name in known.accept): return 'count given'
        return 'accepted' if p.name in known.accept and n is not None else None

    def _jobs(self, todo: list, sheets: dict, profile: Profile) -> dict:
        try: return jobs(todo, sheets, profile)
        except OpenError as e: raise LabError(f'a person has to decide first: {e}') from e

    def _links(self, model: str) -> Links:
        if model not in self.models(): raise LabError(f'no model {model!r}')
        return self.source.links(model)

    def _count(self, model: str, assemblies: tuple[str, ...] | None) -> list:
        known = self.approved.parts.get(model, Accepted())
        try: return [(_stocked(p, known.stock[p.name]) if p.name in known.stock else p, n) for p, n in count(self._links(model), 1 if assemblies is None else {a: 1 for a in assemblies}, known.accept, known.given, known.leave)]
        except OpenError as e: raise LabError(f'{model}: a person has to decide first: {e}') from e
        except ValueError as e: raise LabError(f'{model}: {e}') from e

    def _prepare(self, c: Config) -> dict:
        a = self.approved
        for name, v, most in (('units', c.units, a.most_units), *((f'units of {m}', u, a.most_units) for m, u, _ in c.later), *((f'day of {m}', d, 366) for m, _, d in c.later), *((('kit', c.kit, c.units),) if c.kit is not None else ())):
            if isinstance(v, bool) or not isinstance(v, int) or not 1 <= v <= most: raise LabError(f'{name}: a whole number from 1 to {most}, not {v!r}')
        if isinstance(c.seconds, bool) or not isinstance(c.seconds, (int, float)) or not 0 < c.seconds <= a.most_seconds: raise LabError(f'seconds: above 0 and at most {a.most_seconds:g}, not {c.seconds!r}')
        if isinstance(c.seed, bool) or not isinstance(c.seed, int) or c.seed < 0: raise LabError(f'seed: a whole number, not {c.seed!r}')
        strategy = _one('strategy', a.strategies, c.strategy)
        if c.kit is not None:
            if strategy.rule == 'mixed': raise LabError(f'{c.strategy} lays all units freely: it has no kit')
            strategy = replace(strategy, kit=c.kit)
        if c.profile is None and len(a.profiles) != 1: raise LabError(f'profile: name one of {sorted(a.profiles)}')
        profile = _one('profile', a.profiles, c.profile or next(iter(a.profiles)))
        engines = list(a.engines.values()) if c.engine is None else [_one('engine', a.engines, c.engine)]
        todo = self._count(c.model, c.assemblies)
        there = {str(p.stock): p.stock for p, _ in todo}
        if c.stocks is not None and set(c.stocks) - set(there): raise LabError(f'{c.model} has no parts of {sorted(set(c.stocks) - set(there))}; it has {sorted(there)}')
        chosen = {s: k for s, k in there.items() if c.stocks is None or s in c.stocks}
        if not chosen: raise LabError(f'{c.model}: nothing to lay')
        sheets = {k: replace(self._sheet(s, c.sheet), stock=k) for s, k in chosen.items()}
        orders = {str(k): Order(j.sheet, j.needs, c.units, profile) for k, j in self._jobs([(p, n) for p, n in todo if str(p.stock) in chosen], sheets, profile).items()}
        later: dict[str, list[Later]] = {s: [] for s in orders}
        if c.later and not strategy.pull: raise LabError(f'{c.strategy} takes nothing of later days')
        if len({(m, d) for m, _, d in c.later}) < len(c.later): raise LabError('a model is given twice for one later day')
        for model, units, day in c.later:
            for k, j in self._jobs([(p, n) for p, n in self._count(model, None) if str(p.stock) in chosen], sheets, profile).items():
                later[str(k)] += [Later(day, model, n.shape, n.count * units, n.shape.name in a.fillers.get(model, ())) for n in j.needs]
        links = self._links(c.model)
        pieces = [[s, sorted([n.shape.name, n.count, n.shape.polygon.wkb_hex] for n in o.each)] for s, o in sorted(orders.items())]
        not_laid = {'stocks': sorted(set(there) - set(chosen)), 'parts': sorted(a.parts.get(c.model, Accepted()).leave), 'assemblies': sorted({r.group for r in (*(r for k in links.links for r in k.rows), *links.without_part) if r.group} - set(c.assemblies)) if c.assemblies else []}
        search = Search(c.seed, float(c.seconds), a.least_margin)
        text = json.dumps([LAYING, _plain(asdict(replace(c, seconds=float(c.seconds), profile=None))), profile.hash, asdict(strategy), [[e.name, e.version] for e in engines], a.least_margin, {s: o.job(1).hash for s, o in sorted(orders.items())},
                           [[s, x.day, x.model, x.shape.name, x.count, x.filler, x.shape.polygon.wkb_hex] for s, xs in sorted(later.items()) for x in xs], not_laid], sort_keys=True)
        return {'id': 'E' + hashlib.sha256(text.encode()).hexdigest()[:10], 'pieces': hashlib.sha256(json.dumps(pieces).encode()).hexdigest()[:12], 'not_laid': not_laid, 'orders': orders, 'later': later, 'strategy': strategy, 'engines': engines, 'search': search, 'profile': profile, 'model': c.model}

    def _sheet(self, stock: str, size: str | None) -> Sheet:
        sizes = self.approved.sheets.get(stock)
        if not sizes: raise LabError(f'no sheet size is approved for {stock}')
        if size is None: return sizes[0]
        for s in sizes:
            if _size(s) == size: return s
        raise LabError(f'{stock}: {size!r} is not approved; there is {[_size(s) for s in sizes]}')

    def _work(self, e: dict, ready: dict, held) -> None:
        made: dict[str, Result] = {}
        with held:                                                             # let go of whatever happens, after the last word is stored
            try:
                for stock, order in ready['orders'].items():
                    r, left = produce(order, ready['strategy'], ready['engines'], ready['later'][stock], ready['model'], ready['search'])
                    made[stock] = r
                    with self._lock: e['stocks'][stock] = _row(r, sum(x.count for x in left)); self._store(e)
                with self._lock: e['totals'] = _totals(e, list(made.values())); e['status'] = 'done'; self._store(e)
            except Exception as x:                                             # it must not stay "running"
                with self._lock:
                    e.update(status='failed', why=no_paths(str(x) if isinstance(x, (EngineError, ValueError)) else f'{type(x).__name__}: {x}'))
                    with contextlib.suppress(OSError): self._store(e)
            finally:
                with self._lock: self._made[e['id']] = made; self._running.pop(e['id'], None)

    # several programs may use one folder: a file that is held says who works, and the system lets go of it when that program ends

    def _hold(self, name: str, patience: float) -> object | None:
        return _hold(os.path.join(self.folder, name + '.lock'), patience) if self.folder else contextlib.nullcontext()

    def _look(self, id: str) -> object | None:
        try: return self._hold(id, 0)
        except (LabError, OSError): return None                                # not to be known: it is taken for running

    @contextlib.contextmanager
    def _alone(self):
        """No other program adds an experiment or a proposal meanwhile."""
        with self._lock:
            held = self._hold('lab', 10.0)
            if held is None: raise LabError('another program keeps the folder of the experiments busy: try again')
            with held: yield

    def _read(self, id: str) -> dict | None:
        name = id + '.json'
        try:
            e = _load(os.path.join(self.folder, name))
            if e['id'] != id or not isinstance(e['stocks'], dict) or 'pieces_hash' not in e: raise ValueError('not an experiment')
            return e
        except (OSError, ValueError, KeyError, TypeError): self.damaged.append(name); return None

    def _refresh(self) -> None:
        """What other programs stored. What this one lays, and what is done, does not change any more."""
        self.damaged: list[str] = []
        for name in sorted(os.listdir(self.folder)) if self.folder else ():
            id = name[:-5]
            if not re.fullmatch(r'E[0-9a-f]{10}\.json', name) or id in self._running or self._experiments.get(id, {}).get('status') == 'done': continue
            e = self._read(id)
            if e and e['status'] == 'running' and (held := self._look(id)):
                with held: e = self._read(id)                                  # nobody lays it: it was finished just now, or its program is gone
                if e and e['status'] == 'running': e = mine if (mine := self._experiments.get(id, e))['status'] == 'failed' else e | {'status': 'failed', 'why': GONE}         # its own failure may not have been stored
            if e: self._experiments[id] = e

    def _get(self, id: str) -> dict:
        with self._lock:
            if id not in self._running and self._experiments.get(id, {}).get('status') != 'done': self._refresh()
            if id not in self._experiments: raise LabError(f'no experiment {id!r}')
            return self._experiments[id]

    def _done(self, ids: Sequence[str]) -> list[dict]:
        if not ids or len(set(ids)) < len(ids): raise LabError('name one or more experiments, each once')
        with self._lock:
            es = [_copy(self._get(i)) for i in ids]
        if left := [f'{e["id"]} is {e["status"]}' for e in es if e['status'] != 'done']: raise LabError('not done yet: ' + ', '.join(left))
        if len({(e['config']['model'], e['units'], e['pieces_hash']) for e in es}) > 1: raise LabError('these experiments make different pieces: only the same model, units, stocks and decided parts can be compared')
        return es

    @staticmethod
    def _short(e: dict) -> dict: return {'id': e['id'], 'status': e['status'], 'why': e['why'], 'by': e['by'], 'created': e['created'], 'model': e['config']['model'], 'units': e['units'], 'strategy': e['config']['strategy'], 'not_laid': e['not_laid'], 'totals': e.get('totals')}

    def _store(self, e: dict) -> None:
        if self.folder: _write(os.path.join(self.folder, e['id'] + '.json'), e)


def _write(path: str, data) -> None:
    new = f'{path}.{os.getpid()}.{threading.get_ident()}.new'
    try:
        with open(new, 'w', encoding='utf-8') as f: json.dump(data, f, ensure_ascii=False, indent=1)
        _patient(lambda: os.replace(new, path))
    except BaseException:
        with contextlib.suppress(OSError): os.remove(new)
        raise


def _load(path: str):
    def read():
        with open(path, encoding='utf-8') as f: return json.load(f)
    return _patient(read)


def _patient(do):
    """Windows refuses to replace a file that is read, and to read one that is replaced: that lasts a moment."""
    for _ in range(9):
        try: return do()
        except PermissionError: time.sleep(0.05)
    return do()


def _hold(path: str, patience: float):
    """The open file, held until it is closed or the program ends; None if another one holds it so long."""
    try: f = open(path, 'a+b')
    except PermissionError: f = open(path, 'rb')                               # another user made it: to hold it, reading is enough
    end = time.monotonic() + patience
    while True:
        try:
            if fcntl: fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
            else: f.seek(0); msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
            return f
        except OSError as e:
            if e.errno not in (errno.EACCES, errno.EAGAIN, errno.EDEADLK): f.close(); raise LabError(f'files cannot be held in the folder of the experiments ({e.strerror}): use a folder on a disk of this computer') from e
            if time.monotonic() >= end: f.close(); return None
            time.sleep(0.02)


def no_paths(text: str) -> str:
    """An error without the folders of this computer: it may be sent to the provider of the model."""
    return re.sub(r'(?:^|(?<=[\s\'"(]))(?:[A-Za-z]:)?[\\/]+(?! )(?:[^\\/:\'"]+[\\/]+)+', '', text)


def _stocked(p: Drawn, text: str) -> Drawn:
    """The part with the stock a person said. It fills what is open and does not change what is known."""
    m = re.fullmatch(r'(\d+(?:\.\d+)?)mm (\w+)', text)
    if not m: raise ValueError(f"a stock is written '5mm MS', not {text!r}")
    said, known = Stock(float(m[1]), m[2]), p.stock or Stock(None, None)
    if known.thickness not in (None, said.thickness) or known.material not in (None, said.material): raise ValueError(f'{p.name} is {known}, not {said}')
    return replace(p, stock=said)


def _copy(data): return json.loads(json.dumps(data))


_plain = _copy


def _config(d: dict) -> Config: return Config(**{f.name: d[f.name] for f in fields(Config)})


def _picture(id: str, stock: str, k: int, runs: int) -> str: return f'{id}_{re.sub(r"[^0-9A-Za-z.]+", "_", stock)}_{k + 1}_x{runs}.png'


def _size(s: Sheet) -> str: return f'{s.length:g}x{s.width:g}'


def _one(what: str, there: Mapping, name: str):
    if name not in there: raise LabError(f'{what}: {name!r} is not approved; there is {sorted(there)}')
    return there[name]


def _row(r: Result, left: int) -> dict:
    """What is stored of one stock: numbers and names, no geometry."""
    s, n = r.order.sheet, r.numbers()
    area = s.length * s.width
    codes: dict[str, int] = {}
    for p in r.programs:
        for c, k in p.report.counts().items(): codes[c] = codes.get(c, 0) + k
    margins = sorted({tuple(getattr(p.report.profile.margins, k) for k in ('left', 'right', 'bottom', 'top')) for p in r.programs})
    return {'sheet': _size(s), 'sheet_m2': area / 1e6, 'sheets': n['sheets'], 'programs': n['programs'], 'kit': n['kit'], 'rest': n['rest'], 'complete': n['complete'], 'utilisation': round(n['utilisation'], 4),
            'waste_m2': round(area * n['sheets'] * (1 - n['utilisation']) / 1e6, 3), 'offcut_m2': round(n['offcut'] / 1e6, 3), 'cut_length': round(n['cut_length'] / 1000, 1), 'pierces': n['pierces'], 'pulled': n['pulled'],
            'later_left': left, 'ok': n['ok'], 'missing': r.missing, 'kept_back_by': limiting([r]), 'violations': codes, 'engines': sorted({f'{p.run.engine} {p.run.version}' for p in r.programs}), 'margins': [list(m) for m in margins], 'notes': list(r.notes),
            'programs_list': [{'runs': p.runs, 'part': p.part, 'pieces': sum(p.pieces.values()), 'utilisation': round(sum(q.shape.polygon.area for q in p.report.layout.pieces) / area, 4)} for p in r.programs]}


def _totals(e: dict, results: list[Result]) -> dict:
    """cut_length is in metres."""
    rows = list(e['stocks'].values())
    total = lambda k: sum(r[k] for r in rows)
    area = sum(r['sheet_m2'] * r['sheets'] for r in rows)
    return {'complete': complete_units(results), 'kept_back_by': limiting(results), 'sheets': total('sheets'), 'programs': total('programs'), 'utilisation': round(sum(r['utilisation'] * r['sheet_m2'] * r['sheets'] for r in rows) / area, 4),
            'cut_length': round(total('cut_length'), 1), 'pierces': total('pierces'), 'pulled': total('pulled'), 'ok': all(r['ok'] for r in rows)}
