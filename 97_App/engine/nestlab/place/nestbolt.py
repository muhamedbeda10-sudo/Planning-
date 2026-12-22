"""Capability P3: true shapes, laid by Nestbolt (MIT, a program of its own; only its command line is used).

The program gets the polygons of G8, which hold all of the true part, and is told that they are exact: it adds nothing of its
own. Its work is counted, not timed, so the same job, seed and budget give the same sheets; a run cut off by the clock is an
error, never a result."""
from __future__ import annotations
import json
import math
import os
import subprocess
import tempfile
from collections.abc import Sequence
from dataclasses import replace
from functools import cached_property

import numpy as np
import shapely
from shapely import affinity

from ..rules import Placement, Turning
from .job import EngineError, Job, Proposal, distances

SAFETY = 20.0                            # the clock stops a run after this many times its budget
ROOM = 0.002                             # mm: the sheet is given that much larger on each side, inside the allowance of the validator. The program keeps
                                         # 0.0001 mm between things, and a part as wide as the usable sheet would not go in


class Nestbolt:
    name = 'nestbolt'

    def __init__(self, program: str | None = None, quick: bool = False):
        """program: its path; by default NESTBOLT of the environment. quick: starts from boxes, for very many pieces."""
        self.program, self.quick = program or os.environ.get('NESTBOLT', ''), quick

    @cached_property
    def version(self) -> str: return self._call(['--version'], None).split()[-1]

    def place(self, job: Job, seed: int = 1, budget: float = 30.0) -> Proposal:
        return self.place_shapes(job, {name: opened(job, s) for name, s in job.shapes.items()}, job.wanted, seed, budget)

    def place_shapes(self, job: Job, shapes: dict[str, shapely.Polygon], wanted: dict[str, int], seed: int, budget: float) -> Proposal:
        """The sheets of the job with these polygons for its shapes and these counts."""
        margins, gap, _ = distances(job.profile, job.apart)
        # the program keeps the gap to the edge of the sheet as well: the sheet is given with that much around it
        rim = gap + ROOM
        sheet = {'id': 's', 'width_mm': job.sheet.length + 2 * rim, 'height_mm': job.sheet.width + 2 * rim,
                 'margins_mm': {k: float(getattr(margins, k)) for k in ('left', 'right', 'bottom', 'top')},
                 'defects_mm': [_rings(shapely.transform(z, lambda xy: xy + rim)) for z in job.sheet.zones]}
        if job.sheets is not None: sheet['count'] = job.sheets
        turnings = {n: job.turning(job.shapes[n]) for n in shapes}
        x1, y1 = margins.left, margins.bottom
        usable = x1, y1, job.sheet.length - margins.right, job.sheet.width - margins.top
        need = _spare(sheet['width_mm'], sheet['height_mm'], gap)
        tight = {n: t for n, p in shapes.items() if (t := _tight(p, turnings[n], usable, need))}
        rows, repeatable = self.lay({**shapes, **{n: t[0] for n, t in tight.items()}}, wanted, {**turnings, **{n: t[1] for n, t in tight.items()}}, [sheet], gap,
                                    seed, budget, 'all' if job.sheets is None else 'fill_area')

        def back(n: str, at: Placement) -> Placement:
            at = replace(at, x=at.x - rim, y=at.y - rim)
            return _onto(at, shapes[n], usable, tight[n][2]) if n in tight else at
        return Proposal(tuple(tuple((n, back(n, at)) for n, at in r) for _, r in rows), repeatable)

    def lay(self, shapes: dict, wanted: dict, turnings: dict, sheets: Sequence[dict], gap: float, seed: int, budget: float, mode: str):
        """[(id of the sheet row, [(name, Placement)])] and whether it can be repeated. The gap is kept between parts and to
        the edge of a sheet and its defects."""
        names = sorted(shapes)
        library = {'version': 1, 'tolerance': 0.0, 'warnings': [], 'imports': [], 'parts': [_part(f'p{k}', shapes[n]) for k, n in enumerate(names)]}
        parts = [{'id': f'p{k}', 'quantity': wanted[n], 'allow_mirror': turnings[n].mirror, 'rotations': _rotations(turnings[n])} for k, n in enumerate(names)]
        request = {'parts': parts, 'sheets': list(sheets), 'spacing_mm': float(gap), 'edge_spacing_mm': float(gap), 'mode': mode}
        with tempfile.TemporaryDirectory(prefix='nestbolt_') as d:
            for name, data in (('library.json', library), ('request.json', request)):
                with open(os.path.join(d, name), 'w') as f: json.dump(data, f)
            limit = max(budget * SAFETY, 60.0)
            self._call(['nest', '--library', 'library.json', '--request', 'request.json', '--out-dir', 'out', '--seconds', f'{budget:g}', '--seed', str(seed), '--repeatable',
                        '--time-limit', f'{limit:g}', *(['--quick-start'] if self.quick else [])], d, limit + 60)
            try: report, layout = (_read(os.path.join(d, 'out', name)) for name in ('report.json', 'layout.json'))
            except (OSError, ValueError) as e: raise EngineError(f'the result cannot be read: {e}') from e
        if not report.get('repeatable'): raise EngineError(f'the clock stopped it after {limit:g} s')
        rows = {s['id']: (s['stock_id'], []) for s in layout['sheets']}
        for p in layout['placements']:
            t = p['transform']
            rows[p['sheet_id']][1].append((names[int(p['part_id'][1:])], _placement(t)))
        return [r for r in rows.values() if r[1]], True

    def _call(self, arguments: list[str], folder: str | None, limit: float = 20.0) -> str:
        if not os.path.isfile(self.program): raise EngineError('the program is not there: give its path or set NESTBOLT')
        try: r = subprocess.run([os.path.abspath(self.program), *arguments], cwd=folder, capture_output=True, text=True, timeout=limit)
        except (OSError, subprocess.TimeoutExpired) as e: raise EngineError(f'the program did not run: {e}') from e
        if r.returncode: raise EngineError(r.stderr.strip()[-300:] or f'the program ended with {r.returncode}')
        return r.stdout


def _spare(length: float, width: float, gap: float) -> float:
    """How much smaller than the usable sheet a part must be for the program: it searches in single precision and keeps a
    distance for that, which grows with the sheet (`engine_separation` of its source, for the largest part there can be)."""
    guard = 32 * 2.0 ** -23 * max(length, width, 1.0)
    edge = 1.02e-5 * (math.hypot(length, width) + 2 * (gap + guard))
    return 1.1 * 2 * ((gap + guard + 4 * edge) / math.cos(0.05) - gap)


def _tight(p: shapely.Polygon, turning: Turning, usable: tuple, need: float):
    """For a part that fills the usable sheet from edge to edge, so that the program has no room for it: the polygon made
    narrower in that direction only, the ways it may lie, and the directions. Beside it nothing can lie in that direction;
    where something reaches into its outline all the same, the validator has the last word. None: the part is not like that."""
    room = usable[2] - usable[0], usable[3] - usable[1]
    if turning.free:
        flat = _edge_angles(p)
        angles = np.concatenate([np.arange(0.0, 360.0, 90.0), *(flat + q for q in range(0, 360, 90))]) % 360.0
        other = np.arange(0.0, 180.0, 0.5)                                     # and what lies between them
    else: angles = np.array(turning.listed()); other = -angles if turning.mirror else angles
    if (_sizes(p, np.concatenate([angles, other])) <= np.array(room) - need).all(axis=1).any(): return None
    fits = []
    for a, spare in zip(angles.tolist(), (np.array(room) - _sizes(p, angles)).tolist()):
        if min(spare) < -2 * ROOM: continue
        fits.append((a, tuple(s < need for s in spare)))
    if not fits: return None
    first, across = min(fits, key=lambda f: sum(f[1]))
    ways = tuple(a % 360.0 for a, x in fits if x == across and abs(math.remainder(a - first, 180.0)) < 1e-9)
    turned = affinity.rotate(p, first, origin=(0, 0))
    x1, y1, x2, y2 = turned.bounds
    factor = [1 - need / size if narrow else 1.0 for size, narrow in zip((x2 - x1, y2 - y1), across)]
    if min(factor) <= 0: return None
    return affinity.rotate(affinity.scale(turned, *factor, origin='center'), -first, origin=(0, 0)), Turning(angles=ways), across


def _onto(at: Placement, p: shapely.Polygon, usable: tuple, across: tuple[bool, bool]) -> Placement:
    """The true part of a narrowed one, moved onto the usable sheet."""
    b = affinity.translate(affinity.rotate(p, at.angle, origin=(0, 0)), at.x, at.y).bounds
    move = [0.0, 0.0]
    for k in (0, 1):
        if across[k]:
            low, high = usable[k] - b[k], usable[k + 2] - b[k + 2]              # moves that bring one side exactly to its edge
            move[k] = (low + high) / 2 if low > high else min(max(0.0, low), high)
    return replace(at, x=at.x + move[0], y=at.y + move[1])


def opened(job: Job, shape) -> shapely.Polygon:
    """The polygon for the engine, with only those holes parts may go into, smaller by what the clearance of a hole is above the
    gap (a clearance below the gap is not used: the engine knows one distance)."""
    b, rule = shape.bound, job.profile.holes
    if not b.interiors: return b
    if job.flat and any(o is not shape and size >= least_width(shape.polygon) for o in job.shapes.values() for size in o.hole_sizes): return shapely.Polygon(b.exterior)
    inner = shapely.get_parts(shapely.multipolygons([shapely.Polygon(h) for h in b.interiors]))
    if not rule.allowed: return shapely.Polygon(b.exterior)
    # the holes of the polygon come in the order of the drawing, but one flatter than the tolerance is missing: found by place
    own = [shapely.Polygon(h) for h in shape.polygon.interiors]
    ok = [k for k, size in enumerate(shape.hole_sizes) if size >= rule.min_size and k not in shape.closed_holes]
    keep = [h for h in inner if any(own[k].intersects(h.representative_point()) for k in ok)]
    _, gap, clearance = distances(job.profile, job.apart)
    more = max(clearance - gap, 0.0)
    if more: keep = [g for h in keep for g in shapely.get_parts(shapely.buffer(h, -more, quad_segs=16)) if g.area > 0]
    return shapely.Polygon(b.exterior, [h.exterior for h in keep])


def least_width(p: shapely.Polygon) -> float:
    """Between two parallel lines, over all directions: what is narrower lets it through in no way."""
    return float(min(_sizes(p, _edge_angles(p))[:, 1], default=0.0))


def _edge_angles(p: shapely.Polygon) -> np.ndarray:
    """The turns, in degrees, that lay an edge of its hull flat."""
    d = np.diff(shapely.get_coordinates(shapely.convex_hull(p)), axis=0)
    return -np.degrees(np.arctan2(d[:, 1], d[:, 0]))


def _sizes(p: shapely.Polygon, angles) -> np.ndarray:
    """The box around it at each of these angles: (n, 2)."""
    c, a = shapely.get_coordinates(shapely.convex_hull(p)), np.radians(np.asarray(angles, dtype=float))[:, None]
    x, y = c[:, 0] * np.cos(a) - c[:, 1] * np.sin(a), c[:, 0] * np.sin(a) + c[:, 1] * np.cos(a)
    return np.stack([np.ptp(x, axis=1), np.ptp(y, axis=1)], axis=1)


def _read(path: str) -> dict:
    with open(path, encoding='utf-8') as f: return json.load(f)


def _rings(p: shapely.Polygon) -> dict:
    ring = lambda r: [[float(x), float(y)] for x, y in r.coords[:-1]]
    return {'outer': ring(p.exterior), 'holes': [ring(h) for h in p.interiors]}


def _part(name: str, p: shapely.Polygon) -> dict:
    p = shapely.orient_polygons(p)
    rings = _rings(p)
    contour = lambda points: {'start': points[0], 'segments': [{'kind': 'line', 'to': q} for q in (*points[1:], points[0])]}
    return {'id': name, 'source': name, 'outer': contour(rings['outer']), 'holes': [contour(h) for h in rings['holes']], 'polygon': rings, 'area_mm2': p.area, 'bounds_mm': list(p.bounds)}


def _rotations(t) -> dict:
    return {'kind': 'free'} if t.free else {'kind': 'list', 'degrees': [float(a) for a in t.listed()]}


def _placement(t: dict) -> Placement:
    angle = math.degrees(t['rotation_radians'])
    whole = round(angle * 1e6) / 1e6                                          # 270.00000000000006
    return Placement(*map(float, t['translation']), whole if abs(whole - angle) < 1e-7 else angle, bool(t['mirrored']))
