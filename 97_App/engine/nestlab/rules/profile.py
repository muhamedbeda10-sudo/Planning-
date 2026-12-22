"""Capability R7: one place for the values somebody chose, checked, with a version and a hash.

    profile = Profile.from_rules('tx_nest_rules.csv')        # read, never written
    profile.hash                                             # the same values give the same hash, whatever the profile is called

What is not a choice is not in here: parts never overlap and never leave the sheet under any profile."""
from __future__ import annotations
import csv
import hashlib
import json
import math
from dataclasses import asdict, dataclass, field, fields


class ProfileError(ValueError):
    """A value that cannot be used, or two values that contradict each other."""


def _length(name: str, v) -> None:
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not 0 <= v < math.inf: raise ProfileError(f'{name} must be a number of 0 mm or more, not {v!r}')


def _flag(name: str, v) -> None:
    if not isinstance(v, bool): raise ProfileError(f'{name} must be true or false, not {v!r}')


def _count(name: str, v, least: int) -> None:
    if isinstance(v, bool) or not isinstance(v, int) or v < least: raise ProfileError(f'{name} must be a whole number of {least} or more, not {v!r}')


@dataclass(frozen=True, slots=True)
class Margins:
    """mm that stay free along each side of the sheet."""
    left: float = 0.0
    right: float = 0.0
    bottom: float = 0.0
    top: float = 0.0

    def __post_init__(self):
        for f in fields(self): _length(f'margin {f.name}', getattr(self, f.name))

    @classmethod
    def all(cls, v: float) -> 'Margins': return cls(v, v, v, v)


@dataclass(frozen=True, slots=True)
class Turning:
    """The ways a part may lie, in degrees from the way it is drawn: a list of angles, or every multiple of a step, or any
    angle (step 0). mirror: it may also be turned over."""
    angles: tuple[float, ...] = ()
    step: float | None = None
    mirror: bool = False

    def __post_init__(self):
        _flag('mirror', self.mirror)
        if bool(self.angles) == (self.step is not None): raise ProfileError('turning takes either a list of angles or a step')
        for a in (*self.angles, *(() if self.step is None else (self.step,))):
            if isinstance(a, bool) or not isinstance(a, (int, float)) or not 0 <= a <= 360: raise ProfileError(f'an angle must be from 0 to 360 degrees, not {a!r}')
        if self.step and abs(360 / self.step - round(360 / self.step)) > 1e-9: raise ProfileError(f'a step of {self.step:g} degrees does not divide a full turn')

    @property
    def free(self) -> bool: return self.step == 0

    def listed(self) -> tuple[float, ...]:
        """Every allowed angle, from 0 to below 360."""
        if self.free: raise ProfileError('a part that may be turned freely has no list of angles')
        return tuple(sorted({a % 360.0 for a in self.angles})) if self.angles else tuple(k * self.step for k in range(round(360 / self.step)))


@dataclass(frozen=True, slots=True)
class HoleRule:
    """Parts inside the holes of other parts."""
    allowed: bool = True
    clearance: float | None = None       # mm to the edge of the hole; None = the gap between parts
    min_size: float = 0.0                # mm: the smaller side of the smallest box around the hole
    max_depth: int = 1                   # 1 = a part in a hole holds no further part in its own holes

    def __post_init__(self):
        _flag('holes allowed', self.allowed); _length('smallest hole', self.min_size); _count('depth in holes', self.max_depth, 1)
        if self.clearance is not None: _length('hole clearance', self.clearance)


@dataclass(frozen=True, slots=True)
class LineRule:
    """Parts that share a straight cutting line."""
    allowed: bool = True
    min_length: float = 0.0              # mm: a shorter shared stretch is not allowed
    max_parts: int | None = None         # on one unbroken line; None = no limit
    sheet_edge: bool = False             # a part may use the edge of the sheet as its own edge

    def __post_init__(self):
        _flag('common lines allowed', self.allowed); _length('shortest common line', self.min_length); _flag('sheet edge as common line', self.sheet_edge)
        if self.max_parts is not None: _count('parts on one line', self.max_parts, 2)


@dataclass(frozen=True, slots=True)
class Profile:
    name: str
    margins: Margins = Margins()
    gap: float = 0.0                     # mm between two parts; 0 = they may touch
    turning: Turning = Turning(step=90.0)            # for a part that says nothing of its own
    holes: HoleRule = HoleRule()
    lines: LineRule = LineRule()
    source: str = field(default='', compare=False)   # where the values come from

    def __post_init__(self):
        _length('gap', self.gap)
        if self.lines.sheet_edge and not self.lines.allowed: raise ProfileError('the edge of the sheet cannot be shared where common lines are not allowed')
        if self.lines.sheet_edge and all(getattr(self.margins, f.name) for f in fields(Margins)): raise ProfileError('the edge of the sheet cannot be shared behind a margin')

    @property
    def hole_clearance(self) -> float: return self.gap if self.holes.clearance is None else self.holes.clearance

    def values(self) -> dict:
        """The values alone, as plain data."""
        return {k: v for k, v in asdict(self).items() if k not in ('name', 'source')}

    @property
    def hash(self) -> str:
        plain = lambda v: {k: plain(x) for k, x in v.items()} if isinstance(v, dict) else [plain(x) for x in v] if isinstance(v, (list, tuple)) else \
            float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else v
        return hashlib.sha256(json.dumps(plain(self.values()), sort_keys=True).encode()).hexdigest()[:12]

    def differences(self, other: 'Profile') -> dict[str, tuple]:
        """Every value that is not the same: name -> (here, there)."""
        flat = lambda d, at='': {k2: v2 for k, v in d.items() for k2, v2 in (flat(v, f'{at}{k}.').items() if isinstance(v, dict) else ((at + k, v),))}
        a, b = flat(self.values()), flat(other.values())
        return {k: (a[k], b[k]) for k in a if a[k] != b[k]}

    def to_json(self) -> str:
        return json.dumps({'format': FORMAT, 'name': self.name, 'source': self.source, 'hash': self.hash, **self.values()}, indent=1)

    @classmethod
    def from_json(cls, text: str) -> 'Profile':
        d = json.loads(text)
        if not isinstance(d, dict) or d.pop('format', None) != FORMAT: raise ProfileError(f'not a rule profile of format {FORMAT}')
        told = d.pop('hash', None)
        try:
            turning = dict(d.pop('turning')); turning['angles'] = tuple(turning['angles'])
            p = cls(margins=Margins(**d.pop('margins')), turning=Turning(**turning), holes=HoleRule(**d.pop('holes')), lines=LineRule(**d.pop('lines')), **d)
        except (KeyError, TypeError) as e: raise ProfileError(f'the profile is not complete: {e}') from e
        if told != p.hash: raise ProfileError('the values do not belong to the hash: the profile was changed by hand')
        return p

    @classmethod
    def from_rules(cls, path: str, name: str = 'factory rules', **own) -> 'Profile':
        """The gap (NR01), the edge (NR02) and the turning step (NR03) of the rule file in use, which holds nothing else of
        R2 to R6. own: values the file does not hold (holes, lines, ...)."""
        with open(path, newline='', encoding='utf-8-sig') as f: rows = {r['rule_id']: r for r in csv.DictReader(f)}
        def value(rule, parameter):
            r = rows.get(rule)
            if r is None or r['parameter'] != parameter: raise ProfileError(f'{rule} ({parameter}) is not in the rule file')
            try: return float(r['value'])
            except ValueError: raise ProfileError(f'{rule} ({parameter}) is not a number: {r["value"]!r}') from None
        given = {'margins': Margins.all(value('NR02', 'sheet_edge')), 'gap': value('NR01', 'part_gap'), 'turning': Turning(step=value('NR03', 'rotation')),
                 'source': 'NR01, NR02, NR03'}
        return cls(name, **(given | own))


FORMAT = 1
