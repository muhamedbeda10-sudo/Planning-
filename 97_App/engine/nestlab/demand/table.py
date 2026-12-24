"""Capability D1: the rows of a part table, one model at a time.

    rows = read_parts('tx_cut_parts.csv', model)

Two layouts of the table are known: the component library (`part_id`, `model_id`, ...) and the older list of parts found in
drawings and nests (`model`, `rev`, ...). The table is read, never written. A row the table itself is not sure of says so in
`doubt`: its count has to be accepted by somebody."""
from __future__ import annotations
import csv
import math
import re
from collections import Counter
from collections.abc import Set
from dataclasses import dataclass

from ..geometry import Stock


class TableError(ValueError):
    """The table cannot be read, or does not hold the model."""


@dataclass(frozen=True, slots=True)
class Row:
    id: str
    name: str
    stock: Stock
    length: float | None                 # mm, the longer side of the flat size
    width: float | None
    area: float | None                   # mm2
    count: int | None                    # for one unit; None = the table does not say
    cut: bool                            # cut from sheet; False = saw, purchased, ...
    doubt: str | None                    # derived (worked out from a nest), similar (from another model), unsure (the table says so)
    source: str
    group: str | None = None             # the assembly the plan counts it with (CF, TC, TN, CB); None = the table does not say
    design: str | None = None            # number of the drawing it stands on


# what the tables write for a material -> the material; the first that fits
MATERIALS = ((r'^s\.?\s?s\b|stainless', 'SS'), (r'^g\.?\s?i\b|gal+v|glav', 'GI'), (r'^alu?\W?zinc', 'ALUZINC'), (r'^alu?\b|^alumin', 'AL'),
             (r'^c\.?\s?r\.?c?\b|cold rolled', 'CR'),
             (r'^m\.?\s?s\b|^hr\b|hot rolled|^st\s?37', 'MS'))


def material(text: str | None) -> str | None:
    """The material a text names, in the words of the drawings (SS, MS, GI, AL, CR); None = it names none that is known."""
    t = (text or '').strip().lower()
    return next((m for pattern, m in MATERIALS if re.search(pattern, t)), None)


def family(model: str) -> str:
    """What the revisions of one model have in common: 12345E11M11 and 12345E12M11 are both 12345."""
    m = re.fullmatch(r'(\w+?)E\d+M\d+', model)
    return m[1] if m else model


def read_parts(path: str, model: str) -> list[Row]:
    """All rows of the model. A model the table does not hold is an error, not an empty list, and another revision of it is
    never taken instead."""
    rows = read_table(path, {model})
    if model in rows: return rows[model]
    others = sorted(m for m in read_table(path) if family(m) == family(model))
    raise TableError(f'{model} is not in the part table' + (f'; it holds other revisions of it: {", ".join(others)}' if others else ''))


def read_table(path: str, models: Set[str] | None = None) -> dict[str, list[Row]]:
    """model -> its rows, for the models asked for (None = all) that the table holds."""
    out: dict[str, list[Row]] = {}
    with open(path, newline='', encoding='utf-8-sig') as f:
        reader = csv.DictReader(f)
        names = set(reader.fieldnames or ())
        if {'part_id', 'model_id', 'in_cut_set'} <= names: this, make = (lambda r: r['model_id']), _library
        elif {'model', 'rev', 'qty_source', 'cut_machine'} <= names: this, make = (lambda r: f"{r['model']}{r['rev']}"), _older
        else: raise TableError(f'{path}: not a part table that is known')
        for line, r in enumerate(reader, 2):
            if models is None or this(r) in models: out.setdefault(this(r), []).append(make(r, line))
    twice = sorted(i for rows in out.values() for i, n in Counter(r.id for r in rows).items() if n > 1)
    if twice: raise TableError(f'more than one row has the same id: {twice}')
    return out


def _text(r: dict, name: str) -> str | None: return (r.get(name) or '').strip() or None


def _number(r: dict, name: str) -> float | None:
    text = (r.get(name) or '').strip()
    if not text or text.lower() == 'nan': return None
    try: v = float(text)
    except ValueError: raise TableError(f'{name} is not a number: {text!r}') from None
    if not math.isfinite(v) or v < 0: raise TableError(f'{name} must be 0 or more, not {text}')
    return v or None


def _count(r: dict, cut: bool) -> int | None:
    v = _number(r, 'qty_per_unit')
    if v is None or (not cut and v != round(v)): return None                  # metres of rod, kilograms of coil
    if v != round(v): raise TableError(f'{v:g} pieces for one unit')
    return round(v)


def _sides(r: dict) -> tuple[float | None, float | None]:
    a, b = _number(r, 'L_mm'), _number(r, 'W_mm')
    return (max(a, b), min(a, b)) if a and b else (a or b, None)


def _library(r: dict, line: int) -> Row:
    cut = r['in_cut_set'].strip() == 'Yes'
    said = (r.get('confidence') or '').lower()
    doubt = 'unsure' if said.startswith('low') or 'inferred' in said or 'verify' in said else None
    return Row(r['part_id'], r['part_name'], Stock(_number(r, 'thk_mm'), material(r['material'])), *_sides(r), _number(r, 'area_mm2'), _count(r, cut), cut, doubt, r['source'], _text(r, 'plan_group'), _text(r, 'design_code'))


def _older(r: dict, line: int) -> Row:
    """Its rows have no id: the line in the file names them."""
    said = r['qty_source'] or ''
    doubt = 'derived' if 'نست' in said else 'similar' if 'مشابه' in said else 'unsure' if (r.get('confidence') or '').strip().lower() in ('low', 'none') else None
    return Row(f'line {line}', r['part_name'], Stock(_number(r, 'thk_mm'), material(r['material'])), *_sides(r), None, _count(r, True), True, doubt, said)
