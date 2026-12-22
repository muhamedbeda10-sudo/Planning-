"""Capability D6: how many units of each model the plan asks for, and the pieces that makes.

    plan = asked(read_weekly_plan('WEEK - 49 PLAN.xlsx'))                 # the planner reads the workbook, nobody else
    for model, units in plan.units(until=day).items(): count(from_library(read_parts(table, model), ...), units)
    pieces, open = needed(plan.units(), 'tx_cut_parts.csv')

The rules of the plan (when an order is due, what a balance is) are those of the planner's reader and are not repeated here: this
takes the lines it returns. Assemblies of one model can be asked for in different numbers and on different days."""
from __future__ import annotations
import datetime as dt
from collections.abc import Mapping
from dataclasses import dataclass

from .link import WHY
from .table import Row, family, read_table


@dataclass(frozen=True, slots=True)
class Asked:
    model: str
    group: str                           # assembly of the plan: CF, TC, TN, CB
    units: int
    due: dt.date                         # the day its cutting is due
    order: str                           # number of the order
    line: int                            # of the plan


@dataclass(frozen=True, slots=True)
class Plan:
    asked: tuple[Asked, ...]
    undated: tuple[tuple[str, str, int], ...]              # (model, order, line): in the plan, but no day and no balance
    notes: tuple[str, ...]                                 # what the reader of the plan was not sure of

    def units(self, until: dt.date | None = None) -> dict[str, dict[str, int]]:
        """model -> assembly -> units. until: only what is due on that day or before."""
        out: dict[str, dict[str, int]] = {}
        for a in self.asked:
            if until is None or a.due <= until:
                of = out.setdefault(a.model, {})
                of[a.group] = of.get(a.group, 0) + a.units
        return out


@dataclass(frozen=True, slots=True)
class Pieces:
    model: str
    row: Row
    units: int
    pieces: int


def asked(read: Mapping) -> Plan:
    """read: the result of the planner's `read_weekly_plan`, called without a list of models so that it leaves none out."""
    if missing := {'orders', 'undated', 'not_in_library', 'warnings'} - set(read): raise ValueError(f'not a plan as the planner reads it: no {sorted(missing)}')
    if read['not_in_library']: raise ValueError(f'the plan was read with a list of models and {len(read["not_in_library"])} lines were left out: read it without one')
    out = []
    for o in read['orders']:
        for group, n in o['open'].items():
            if isinstance(n, bool) or not isinstance(n, int) or n < 0: raise ValueError(f'line {o["row"]}: {n!r} units of {group}')
            if n: out.append(Asked(o['model'], group, n, o['due_given'], o['mo'], o['row']))
    return Plan(tuple(out), tuple((o['model'], o['mo'], o['row']) for o in read['undated']), tuple(read['warnings']))


def needed(units: Mapping[str, Mapping[str, int]], path: str) -> tuple[list[Pieces], list[tuple[str, str]]]:
    """The pieces of every row that is cut, and what is open: (model or id of a row, why). It cannot be counted, or it is
    counted and the table is not sure of it. A model is never taken
    from another revision of it; the revisions the table holds are named."""
    table = read_table(path)
    out, open_ = [], []
    for model, by_group in units.items():
        if model not in table:
            others = sorted(m for m in table if family(m) == family(model))
            open_.append((model, 'not in the part table' + (f'; other revisions are: {", ".join(others)}' if others else '')))
            continue
        cut = [r for r in table[model] if r.cut]
        for group, n in by_group.items():
            of = [r for r in cut if r.group == group]
            if not of: open_.append((model, f'the table has no parts to cut for {group}'))
            for r in of:
                if r.count is None: open_.append((r.id, 'the table has no count'))
                else:
                    out.append(Pieces(model, r, n, n * r.count))
                    if r.doubt: open_.append((r.id, WHY[r.doubt]))
        open_ += [(r.id, 'the table does not say its assembly') for r in cut if r.group is None]
    return out, open_
