"""One file with everything a person approved, so that both ways of working start from the same.

    {"table": "tx_cut_parts.csv", "index": "...csv", "shapes": "...json", "patterns": "...json.gz", "folder": "experiments",
     "profiles": {"factory": "tx_nest_rules.csv"}, "sheets": {"4mm MS": ["2440x1220"]}, "least_margin": 0.5,
     "parts": {"MODEL": {"accept": [...], "given": {"PART": 2}, "leave": [...], "stock": {"PART": "5mm MS"}}}, "fillers": {"MODEL": ["PART"]}, "units": {"MODEL": {"CF": 12}}}

Paths are taken from the place of the file. A profile is a file of `Profile.to_json`, or the rule file (.csv). The true-shape
engine is there where NESTBOLT is set. A key of the API has no place in it."""
from __future__ import annotations
import json
import os
import re

from ..place import Nestbolt, Rectangles
from ..rules import Profile, Sheet
from .lab import Accepted, Approved, Lab, LabError
from .source import Library

KNOWN = {'table', 'index', 'shapes', 'patterns', 'folder', 'profiles', 'sheets', 'least_margin', 'most_seconds', 'most_units', 'parts', 'fillers', 'units'}


def load(path: str, kind: type[Lab] = Lab) -> Lab:
    with open(path, encoding='utf-8') as f: d = json.load(f)
    if missing := {'table', 'index', 'shapes', 'profiles', 'sheets'} - set(d): raise LabError(f'{path}: no {sorted(missing)}')
    if more := set(d) - KNOWN: raise LabError(f'{path}: unknown {sorted(more)}')
    at = lambda name: os.path.join(os.path.dirname(os.path.abspath(path)), name)
    parts = {}
    for m, x in d.get('parts', {}).items():
        if more := set(x) - {'accept', 'given', 'leave', 'stock'}: raise LabError(f'{path}: {m}: unknown {sorted(more)}')
        parts[m] = Accepted(frozenset(x.get('accept', ())), dict(x.get('given', {})), frozenset(x.get('leave', ())), dict(x.get('stock', {})))
    more = {k: d[k] for k in ('least_margin', 'most_seconds', 'most_units') if k in d}
    engines = {'rectangles': Rectangles(), **({'nestbolt': Nestbolt()} if os.path.isfile(os.environ.get('NESTBOLT', '')) else {})}
    approved = Approved({n: _profile(at(p), n) for n, p in d['profiles'].items()}, {s: tuple(map(_sheet, sizes)) for s, sizes in d['sheets'].items()}, engines=engines, parts=parts,
                        fillers={m: frozenset(x) for m, x in d.get('fillers', {}).items()}, **more)
    source = Library(at(d['table']), at(d['index']), at(d['shapes']), at(d['patterns']) if d.get('patterns') else None, d.get('units'))
    return kind(source, approved, at(d['folder']) if d.get('folder') else None)


def _profile(path: str, name: str) -> Profile:
    if path.endswith('.csv'): return Profile.from_rules(path, name)
    with open(path, encoding='utf-8') as f: return Profile.from_json(f.read())


def _sheet(size: str) -> Sheet:
    m = re.fullmatch(r'(\d+(?:\.\d+)?)x(\d+(?:\.\d+)?)', size)
    if not m: raise LabError(f"a sheet is written '2440x1220', not {size!r}")
    return Sheet(float(m[1]), float(m[2]))
