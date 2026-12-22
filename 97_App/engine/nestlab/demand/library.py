"""Capability D5: a model whose shapes the component library already holds.

    rows = read_parts('tx_cut_parts.csv', model)
    links = from_library(rows, 'geometry/tx_part_geometry_index.csv', 'geometry/tx_geometry.json')

The library keeps every shape once and says by the id of a row which shape is its own, so nothing has to be linked by size. The
result is that of `link`: what is open stays open until somebody accepts it, and orders are made of it the same way. A material the
table does not say is given with the row: replace(row, stock=Stock(5.0, 'MS'))."""
from __future__ import annotations
import csv
import hashlib
import json
from collections.abc import Sequence
from dataclasses import replace

from ..geometry import Checked, Circle, Drawing, Meta, Polyline, connect, measure, recognise
from .link import AREA, SAME, Drawn, Link, Links
from .table import Row, TableError, material

INDEX = {'part_id', 'geom_id', 'geometry_confidence', 'net_area_mm2'}


def from_library(rows: Sequence[Row], index: str, shapes: str) -> Links:
    """Every row that is cut, with the shape the index gives it. A row without a sound shape is in `without_part`, and
    `reasons` says why."""
    said = _index(index, {r.id for r in rows})
    with open(shapes, 'rb') as f: data = f.read()
    held, mark = json.loads(data), hashlib.sha256(data).hexdigest()
    done: dict[str, Checked | str] = {}
    links, without, reasons = [], [], {}
    for row in (r for r in rows if r.cut):
        s = said.get(row.id)
        name = s['geom_id'].strip() if s else ''
        if name and name not in done: done[name] = _shape(name, held[name], mark) if name in held else 'the library names a shape it does not hold'
        shape = done.get(name, 'the library has no shape for it')
        if isinstance(shape, str): without.append(row); reasons[row.id] = shape
        else: links.append(_link(row, shape, s))
    return Links(tuple(links), (), tuple(without), reasons)


def _index(path: str, ids: set[str]) -> dict[str, dict]:
    out = {}
    with open(path, newline='', encoding='utf-8-sig') as f:
        reader = csv.DictReader(f)
        if not INDEX <= set(reader.fieldnames or ()): raise TableError(f'{path}: not an index of shapes that is known')
        for r in reader:
            if r['part_id'] not in ids: continue
            if r['part_id'] in out: raise TableError(f'{path}: two shapes for {r["part_id"]}')
            out[r['part_id']] = r
    return out


def _shape(name: str, g: dict, mark: str) -> Checked | str:
    """The shape after the checks of stage 1, or what is wrong with it."""
    contours = [Polyline(tuple((float(x), float(y), 0.0) for x, y in _open(c)), True) for c in (g['outer'], *g['holes'])]
    circles = [Circle((float(x), float(y)), float(r)) for x, y, r in g['circles']]
    entities = tuple(replace(e, meta=Meta(handle=f'{n:X}')) for n, e in enumerate(contours + circles, 16))
    sheet = measure(recognise(connect(Drawing(name, mark, 'library', '', '', 'mm', True, 1.0, entities, (), {}, {})), min_part_area=0.0, frames='off'))
    if len(sheet.parts) != 1: return f'its shape in the library is {len(sheet.parts)} outlines, not one'
    c = sheet.parts[0]
    if c.measures is None: return 'its shape in the library is not sound: ' + ', '.join(sorted({d.code for d in c.defects}))
    if c.measures.holes != len(contours) + len(circles) - 1: return 'its shape in the library is not sound: not every contour is a hole'
    return c


def _open(points: list) -> list:
    """Without the last point where it repeats the first one."""
    return points[:-1] if len(points) > 1 and points[0] == points[-1] else points


def _other_stock(row: Row, said: dict) -> bool:
    """Whether the index holds the shape for another thickness or material than the table."""
    thick, made_of = (said.get('thk_mm') or '').strip(), material(said.get('material'))
    return bool(thick and row.stock.thickness is not None and float(thick) != row.stock.thickness) or bool(made_of and row.stock.material and made_of != row.stock.material)


def _link(row: Row, c: Checked, said: dict) -> Link:
    m = c.measures
    # a table gives the sides as drawn; the smallest rectangle around a part with cut corners can lie another way
    boxes = [(m.box.length, m.box.width), (max(m.width, m.height), min(m.width, m.height))]
    off = lambda b: max(abs(b[0] - row.length), abs(b[1] - row.width))
    if row.length and row.width: boxes.sort(key=off)
    p = Drawn(row.id, c.part, row.stock, *boxes[0], m.net_area, 'library')
    why = []
    if row.count is None: why.append('no_count')
    if said['geometry_confidence'].strip() != 'High': why.append('shape')
    if 'differ' in (said.get('nest_check') or ''): why.append('cut_differs')
    if _other_stock(row, said): why.append('other_stock')
    if row.length and row.width: why += ['size'] if off(boxes[0]) > SAME else []
    elif row.area is None: why.append('no_size')
    areas = [float(said['net_area_mm2'])] if said['net_area_mm2'].strip() else []
    if any(abs(p.area - a) > AREA * a for a in areas + ([row.area] if row.area else [])): why.append('area')
    if row.doubt: why.append(row.doubt)
    if row.stock.material is None: why.append('row_material')
    if row.stock.thickness is None: why.append('no_stock')
    return Link((p,), (row,), 'library', (row.count,), tuple(why))
