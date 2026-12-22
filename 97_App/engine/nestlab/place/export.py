"""Capability P8: a sheet as a file for the cutting software, with the lines and arcs of the drawings.

    write_sheet(report, 'sheet.dxf')                     # every part whole and closed: the software finds the shared lines
    write_sheet(report, 'sheet.dxf', once=True)          # every line once: nothing more needs to be decided

Only a sheet without a violation is written. The file is then read again like any drawing: its parts are recognised anew and
judged by the same validator, or, with every line once, it is compared line by line with the parts. A file that does not
hold what it should is deleted."""
from __future__ import annotations
import math
import os
from collections.abc import Iterable
from dataclasses import replace

import numpy as np
import shapely

from ..geometry.curves import ends
from ..geometry.model import Arc, Circle, Drawing, Line, Meta, Polyline
from ..geometry.parts import recognise
from ..geometry.reader import read_drawing
from ..geometry.topology import connect
from ..geometry.writer import write_dxf
from ..rules import TOL, Layout, Piece, Placement, Report, Shape, validate
from .paths import Path, cut_paths

CUT, SHEET = 'CUT', 'SHEET'


class ExportError(RuntimeError):
    """The file does not hold the sheet; it was not kept."""


def write_sheet(report: Report, path: str, once: bool = False, outline: bool = False) -> str:
    """outline: the edge of the sheet on a layer of its own, for looking at; it is no line to cut."""
    if not report.valid: raise ExportError(f'the sheet has violations: {report.counts()}')
    paths = cut_paths(report, once)
    entities = [_joined(p) for p in paths]
    flat = [replace(e, meta=Meta(CUT)) for es in entities for e in es]
    if outline:
        x, y = report.layout.sheet.length, report.layout.sheet.width
        flat.append(Polyline(((0.0, 0.0, 0.0), (x, 0.0, 0.0), (x, y, 0.0), (0.0, y, 0.0)), True, Meta(SHEET)))
    temporary = path + '.part.dxf'
    drawing = Drawing(os.path.basename(path), '', 'DXF', 'R2010', '', 'mm', True, 1.0, tuple(flat), (), {}, {CUT: ('CONTINUOUS', 7), SHEET: ('CONTINUOUS', 8)})
    try:
        write_dxf(drawing, temporary)
        again = [e for e in read_drawing(temporary).entities if e.meta.layer == CUT]
        if len(again) != sum(map(len, entities)): raise ExportError(f'{len(again)} lines in the file, {sum(map(len, entities))} on the sheet')
        (_check_once if once else _check_parts)(report, drawing, paths, entities, again)
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary): os.remove(temporary)
    return path


def _joined(path: Path) -> list:
    """The path as one polyline where it is made of lines and arcs, else as its curves."""
    if any(not isinstance(s, (Line, Arc)) for s, _ in path.edges): return [s for s, _ in path.edges]
    vertices = []
    for s, back in path.edges:
        bulge = math.tan(math.radians(s.sweep) / 4) * (-1 if back else 1) if isinstance(s, Arc) else 0.0
        if isinstance(s, Arc) and s.sweep > 180.0:                             # a bulge says more in two halves
            middle = s.point(s.start_angle + s.sweep / 2); half = math.tan(math.radians(s.sweep) / 8) * (-1 if back else 1)
            vertices += [(*ends(s)[back], half), (*middle, half)]
        else: vertices.append((*ends(s)[back], bulge))
    if path.closed and len(vertices) > 1: return [Polyline(tuple(vertices), True)]
    s, back = path.edges[-1]
    return [Polyline((*vertices, (*ends(s)[not back], 0.0)), False)]


def _check_parts(report: Report, drawing: Drawing, paths: list[Path], entities: list[list], again: list) -> None:
    """Every piece is recognised anew from its own lines in the file, and the sheet is judged again."""
    lines: dict[int, list] = {}
    at = 0
    for p, es in zip(paths, entities): lines.setdefault(p.piece, []).extend(again[at:at + len(es)]); at += len(es)
    pieces = []
    for n, piece in enumerate(report.layout.pieces):
        parts = recognise(connect(replace(drawing, entities=tuple(lines[n]))), min_part_area=0.0, frames='off', mark_linetypes=frozenset()).parts
        if len(parts) != 1: raise ExportError(f'{piece.name}: {len(parts)} parts in the file')
        shape = Shape.of(piece.name, parts[0])
        if _off(shape.polygon, piece.polygon) > 4 * TOL: raise ExportError(f'{piece.name}: not the same part in the file')
        pieces.append(Piece(piece.name, shape, Placement(0.0, 0.0)))
    judged = validate(Layout(report.layout.sheet, pieces), report.profile)
    if not judged.possible: raise ExportError(f'the sheet in the file is not possible: {judged.counts()}')


def _check_once(report: Report, drawing: Drawing, paths: list[Path], entities: list[list], again: list) -> None:
    """Every contour of every piece is there, and nothing twice."""
    written = [shapely.linestrings(np.array(p.points())) for p in _read(again)]
    x, y = report.layout.sheet.length, report.layout.sheet.width
    if report.profile.lines.sheet_edge: written.append(shapely.linestrings([(0, 0), (x, 0), (x, y), (0, y), (0, 0)]))
    whole = shapely.multilinestrings(written)
    shapely.prepare(whole)
    for p in cut_paths(report, False):
        points = shapely.points(shapely.get_coordinates(shapely.segmentize(shapely.linestrings(np.array(p.points())), 2.0)))
        if shapely.distance(points, whole).max() > 4 * TOL: raise ExportError(f'{report.layout.pieces[p.piece].name}: a part of its contour is not in the file')
    told, found = math.fsum(p.length for p in paths), math.fsum(p.length for p in _read(again))
    if abs(told - found) > 2 * TOL * max(len(paths), 1) + 1e-6 * told: raise ExportError(f'{found:.2f} mm to cut in the file, {told:.2f} on the sheet')


def _read(entities: Iterable) -> list[Path]:
    return [Path(0, tuple(e.directed_segments()) if isinstance(e, Polyline) else ((e, False),), isinstance(e, Circle)) for e in entities]


def _off(a: shapely.Polygon, b: shapely.Polygon) -> float:
    far = lambda p, q: float(shapely.distance(shapely.points(shapely.get_coordinates(p)), q.boundary).max())
    return max(far(a, b), far(b, a))
