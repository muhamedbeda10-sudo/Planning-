"""Where the lab gets its data: the part table, the shapes, the units of the plan and the programs of the operator. All of it is
read, once, and nothing is written: a file that changed needs a new `Library`. Anything with these four methods can take the place of `Library`."""
from __future__ import annotations
import gzip
import json
import os
from collections.abc import Mapping
from dataclasses import dataclass, field
from functools import cached_property

from ..demand import Links, from_library, read_parts, read_table


@dataclass(frozen=True)
class Library:
    table: str                           # the part table
    index: str                           # which shape is whose
    shapes: str
    patterns: str | None = None          # cutting programs of the operator
    units: Mapping[str, Mapping[str, int]] | None = None         # model -> assembly -> units, from `Plan.units`
    _links: dict = field(default_factory=dict, repr=False, compare=False)
    _programs: dict = field(default_factory=dict, repr=False, compare=False)

    def models(self) -> list[str]: return list(self._models)

    @cached_property
    def _models(self) -> list[str]: return sorted(read_table(self.table))

    def links(self, model: str) -> Links:
        if model not in self._links: self._links[model] = from_library(read_parts(self.table, model), self.index, self.shapes)
        return self._links[model]

    def demand(self) -> Mapping[str, Mapping[str, int]] | None: return self.units

    def operator(self, model: str) -> list[dict]:
        """One row for each program. For how many units it was made is not in the file."""
        if self.patterns is None: return []
        if model not in self._programs: self._programs[model] = self._cut(model)
        return [dict(r) for r in self._programs[model]]

    def _cut(self, model: str) -> list[dict]:
        opened = gzip.open if self.patterns.endswith('.gz') else open
        with opened(self.patterns, 'rt', encoding='utf-8') as f: programs = json.load(f)['programs']
        return [{'file': os.path.basename(p['file']), 'thickness': p['thk'], 'material': p.get('mat'), 'sheet': f'{max(p["W"], p["H"]):g}x{min(p["W"], p["H"]):g}', 'runs': p['plan'],
                 'pieces': len(p['pieces']), 'utilisation': round(sum(q['area'] for q in p['pieces']) / (p['W'] * p['H']), 4)}
                for p in programs if model in p.get('models', ())]
