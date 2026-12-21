"""Drawing file -> canonical entities (capability G1).

Rules of this reader:
  * model space only; paper space (layouts, title blocks, viewports) is never read;
  * nothing is approximated: an arc stays an arc, a spline keeps its control points and knots;
  * nothing is dropped silently: an entity the model cannot hold goes to Drawing.unsupported with the reason;
  * no tolerance, no repair, no opinion about what is a part, a hole or an annotation (that is capability G2);
  * the result is in millimetres whatever unit the file uses, and says whether the file stated its unit."""
from __future__ import annotations
import hashlib
import math
import os
import tempfile
from collections import Counter

import ezdxf
from ezdxf import recover
from ezdxf.math import Vec3
from ezdxf.upright import upright

from . import dwg
from .model import (Arc, Circle, Drawing, Ellipse, Entity, Line, Meta, Polyline, Spline, Text, Unsupported)

# $INSUNITS code -> (name, millimetres per unit). Exact by definition (ezdxf's own table goes through metres and
# returns 25.400000000101603 for the inch).
UNITS = {1: ('in', 25.4), 2: ('ft', 304.8), 4: ('mm', 1.0), 5: ('cm', 10.0), 6: ('m', 1000.0), 9: ('mil', 0.0254),
         10: ('yd', 914.4), 14: ('dm', 100.0)}
UNIT_FACTOR = {name: f for name, f in UNITS.values()}
MAX_BLOCK_DEPTH = 16
DWG_CHECK_TOL = 1e-9                     # file units: the converter may not move a coordinate by more than this
_OCS_TYPES = {'CIRCLE', 'ARC', 'LWPOLYLINE', 'POLYLINE', 'TEXT', 'MTEXT', 'ATTRIB', 'INSERT'}
_NOT_GEOMETRY = 'not a type the geometry model holds'


class DrawingError(ValueError):
    pass


def read_drawing(path: str, unit_if_missing: str = 'mm', dwg_converter: str | None = None) -> Drawing:
    """Read a DXF or DWG file. unit_if_missing is used only when the file names no unit ($INSUNITS = 0), and the
    Drawing then says unit_stated = False."""
    if unit_if_missing not in UNIT_FACTOR:
        raise DrawingError(f'unit_if_missing must be one of {sorted(UNIT_FACTOR)}, not {unit_if_missing!r}')
    ext = os.path.splitext(path)[1].lower()
    if ext not in ('.dxf', '.dwg'):
        raise DrawingError(f'Not a DXF or DWG file: {os.path.basename(path)}')
    with open(path, 'rb') as f:
        data = f.read()
    warnings: list[str] = []
    tools = [f'ezdxf {ezdxf.__version__}']
    if ext == '.dwg':
        with tempfile.TemporaryDirectory(prefix='nestlab_dwg_') as tmp:
            dxf_path = os.path.join(tmp, 'converted.dxf')
            conv_version, conv_warnings = dwg.convert(path, dxf_path, dwg_converter)
            tools.append(conv_version); warnings += conv_warnings
            doc = _load(dxf_path, warnings)
            with open(dxf_path, 'rb') as f: code = _stated_unit(f.read())
    else:
        doc, code = _load(path, warnings), _stated_unit(data)

    if code == 0:
        unit, stated, factor = unit_if_missing, False, UNIT_FACTOR[unit_if_missing]
        warnings.append(f'The file names no unit; read as {unit_if_missing}')
    elif code in UNITS:
        (unit, factor), stated = UNITS[code], True
    else:
        raise DrawingError(f'Unit code $INSUNITS = {code} is not supported')

    layers = {l.dxf.name: (l.dxf.get('linetype', 'CONTINUOUS').upper(), abs(l.dxf.get('color', 7))) for l in doc.layers}
    walk = _Walk(layers, warnings)
    msp = doc.modelspace()
    source_counts = Counter(e.dxftype() for e in msp)
    for e in msp:
        walk.entity(e, None, e.dxf.get('handle') or '', (), 0)
    if walk.nonzero_z:
        warnings.append(f'{walk.nonzero_z} entities have a Z coordinate that is not 0; Z was not kept')
    entities = walk.out if factor == 1.0 else [_scaled(e, factor) for e in walk.out]

    if ext == '.dwg': _cross_check(path, source_counts, walk.out, tools, warnings)
    return Drawing(source=os.path.basename(path), sha256=hashlib.sha256(data).hexdigest(), source_format=ext[1:].upper(), dxf_version=doc.dxfversion,
                   reader='; '.join(tools), unit=unit, unit_stated=stated, unit_factor=factor, entities=tuple(entities),
                   unsupported=tuple(walk.unsupported), source_counts=dict(sorted(source_counts.items())),
                   layers=layers, warnings=tuple(warnings))


def _cross_check(path: str, source_counts, entities, tools: list[str], warnings: list[str]) -> None:
    """Compare what the converter produced with a second DWG reader: entity counts per type, then every top-level
    LINE, CIRCLE and ARC by handle, number by number (in file units). The outcome goes to tools or to warnings."""
    try:
        second = dwg.second_reading(path)
    except Exception as err:                                        # the second reader is a check, never a blocker
        warnings.append(f'DWG conversion not cross-checked (the second DWG reader failed: {err})')
        return
    if second is None:
        warnings.append('DWG conversion not cross-checked (no second DWG reader installed)')
        return
    name, counts, numbers = second
    diff = count_diff(dict(source_counts), counts)
    if diff:
        warnings.append(f'DWG conversion differs from {name}: {diff}')
        return
    compared, missing, worst = 0, 0, 0.0
    for e in entities:
        if e.meta.block_path or e.kind not in ('LINE', 'CIRCLE', 'ARC'): continue
        ours = ((*e.start, *e.end) if e.kind == 'LINE' else (*e.center, e.radius) if e.kind == 'CIRCLE'
                else (*e.center, e.radius, e.start_angle, e.end_angle))
        theirs = numbers.get(e.meta.handle)
        if theirs is None or len(theirs) != len(ours):
            missing += 1
            continue
        compared += 1
        gaps = [abs(a - b) for a, b in zip(ours, theirs)]
        if e.kind == 'ARC': gaps[3:] = [min(g % 360.0, 360.0 - g % 360.0) for g in gaps[3:]]      # 360 is 0
        worst = max(worst, *gaps)
    if missing:
        warnings.append(f'DWG conversion: {missing} entities could not be matched by handle in {name}')
    if worst > DWG_CHECK_TOL:
        warnings.append(f'DWG conversion moves coordinates by up to {worst:.3g} compared with {name}')
    elif not missing:
        tools.append(f'entity counts and {compared} LINE / CIRCLE / ARC coordinates equal {name} within {DWG_CHECK_TOL:g}')


def count_diff(ours: dict[str, int], theirs: dict[str, int]) -> str:
    """'' when two entity-count tables agree, else the types that differ. An old-style POLYLINE and an LWPOLYLINE are
    the same thing to a DWG reader, so the two are compared together."""
    def fold(c):
        c = Counter(c)
        c['POLYLINE'] += c.pop('LWPOLYLINE', 0) + c.pop('POLYLINE_2D', 0)
        return +c
    a, b = fold(ours), fold(theirs)
    return ', '.join(f'{k} {a.get(k, 0)} vs {b.get(k, 0)}' for k in sorted(set(a) | set(b)) if a.get(k, 0) != b.get(k, 0))


def _stated_unit(data: bytes) -> int:
    """$INSUNITS as written in the header of a DXF file, 0 when the file does not carry it. Read from the file itself:
    for a file without a header ezdxf fills in its own default (metres), which would scale the drawing by 1000."""
    if data.startswith(b'AutoCAD Binary DXF'):
        at = data.find(b'$INSUNITS\x00')                  # then group code 70 and the value, two bytes each
        if at < 0 or data[at + 10:at + 12] != b'\x46\x00': return 0
        return int.from_bytes(data[at + 12:at + 14], 'little', signed=True)
    lines = [l.strip() for l in data.split(b'ENDSEC', 1)[0].splitlines()]
    for i, line in enumerate(lines):
        if line == b'$INSUNITS' and i and lines[i - 1] == b'9' and i + 2 < len(lines) and lines[i + 1] == b'70':
            try: return int(lines[i + 2])
            except ValueError: return 0
        if line in (b'ENTITIES', b'BLOCKS', b'TABLES', b'CLASSES', b'OBJECTS') and i and lines[i - 1] == b'2': break
    return 0


def _load(dxf_path: str, warnings: list[str]):
    try:
        return ezdxf.readfile(dxf_path)
    except IOError as err:
        raise DrawingError(f'Cannot read {os.path.basename(dxf_path)}: {err}') from None
    except ezdxf.DXFStructureError as first:
        try:
            doc, auditor = recover.readfile(dxf_path)
        except (IOError, ezdxf.DXFStructureError):
            raise DrawingError(f'Damaged DXF: {first}') from None
        warnings.append(f'Damaged DXF read in recovery mode ({len(auditor.errors)} errors, {len(auditor.fixes)} fixes)')
        return doc


class _Walk:
    """Turns ezdxf entities into canonical ones, expanding block references."""

    def __init__(self, layers, warnings):
        self.layers, self.warnings = layers, warnings
        self.out: list[Entity] = []
        self.unsupported: list[Unsupported] = []
        self.nonzero_z = 0                       # entities with a Z that is not 0
        self._z = False

    # -------------------------------------------------------------- style
    def meta(self, e, parent: Meta | None, handle: str, path: tuple[str, ...]) -> Meta:
        """Effective layer, linetype and colour: layer 0 and BYBLOCK inside a block take the block reference's values."""
        layer = e.dxf.get('layer', '0')
        if parent is not None and layer == '0': layer = parent.layer
        layer_lt, layer_color = self.layers.get(layer, ('CONTINUOUS', 7))
        color = e.dxf.get('color', 256)
        if color == 256: color = layer_color
        elif color == 0: color = parent.color if parent is not None else 7
        lt = e.dxf.get('linetype', 'BYLAYER').upper()
        if lt == 'BYLAYER': lt = layer_lt
        elif lt == 'BYBLOCK': lt = parent.linetype if parent is not None else 'CONTINUOUS'
        return Meta(layer, lt, color, handle, path)

    def skip(self, e, reason: str, meta: Meta):
        self.unsupported.append(Unsupported(e.dxftype(), reason, meta))

    # -------------------------------------------------------------- one entity
    def entity(self, e, parent: Meta | None, handle: str, path: tuple[str, ...], depth: int):
        kind = e.dxftype()
        meta = self.meta(e, parent, handle, path)
        if kind in _OCS_TYPES or kind == 'ELLIPSE':
            if kind not in ('TEXT', 'MTEXT', 'ATTRIB'): upright(e)       # extrusion (0, 0, -1) -> (0, 0, 1), exact
            ext = Vec3(e.dxf.get('extrusion', (0, 0, 1)))
            flat = ext.isclose((0, 0, 1)) or (kind in ('TEXT', 'MTEXT', 'ATTRIB') and ext.isclose((0, 0, -1)))
            if not flat:
                return self.skip(e, f'not in the XY plane (extrusion {tuple(round(v, 6) for v in ext)})', meta)
        if kind == 'INSERT': return self.insert(e, meta, depth)
        self._z = False
        made = self.convert(e, kind, meta)
        self.nonzero_z += self._z
        if made is None: self.skip(e, _NOT_GEOMETRY, meta)
        elif isinstance(made, str): self.skip(e, made, meta)
        else: self.out.append(made)

    def xy(self, v) -> tuple[float, float]:
        v = Vec3(v)
        if v.z != 0.0: self._z = True
        return (v.x, v.y)

    def convert(self, e, kind: str, meta: Meta) -> Entity | str | None:
        d = e.dxf
        if kind == 'LINE': return Line(self.xy(d.start), self.xy(d.end), meta)
        if kind == 'CIRCLE': return Circle(self.xy(d.center), d.radius, meta)
        if kind == 'ARC': return Arc(self.xy(d.center), d.radius, d.start_angle, d.end_angle, meta)
        if kind == 'LWPOLYLINE':
            if d.get('elevation', 0.0) != 0.0: self._z = True
            return Polyline(tuple((float(x), float(y), float(b)) for x, y, b in e.get_points('xyb')), bool(e.closed), meta)
        if kind == 'POLYLINE':
            if not e.is_2d_polyline: return f'{e.get_mode()} is not a 2D polyline'
            if d.get('flags', 0) & 6:
                self.warnings.append(f'Curve-fitted polyline {meta.handle}: read as the vertices the file stores')
            vs = [v for v in e.vertices if not v.dxf.get('flags', 0) & 16]          # 16 = spline frame control point
            return Polyline(tuple((*self.xy(v.dxf.location), v.dxf.get('bulge', 0.0)) for v in vs), bool(e.is_closed), meta)
        if kind == 'ELLIPSE':
            return Ellipse(self.xy(d.center), self.xy(d.major_axis), d.ratio, d.start_param, d.end_param, meta)
        if kind == 'SPLINE':
            return Spline(d.degree, tuple(self.xy(p) for p in e.control_points), tuple(map(float, e.knots)),
                          tuple(map(float, e.weights)),
                          tuple(self.xy(p) for p in e.fit_points), bool(e.closed), meta)
        if kind in ('TEXT', 'ATTRIB', 'MTEXT'):
            ocs = e.ocs()
            rotation = e.get_rotation() if kind == 'MTEXT' else d.get('rotation', 0.0)
            direction = ocs.to_wcs(Vec3.from_deg_angle(rotation))
            height = d.get('char_height', 0.0) if kind == 'MTEXT' else d.get('height', 0.0)
            text = e.plain_text() if kind != 'ATTRIB' else d.get('text', '')
            return Text(self.xy(ocs.to_wcs(Vec3(d.insert))), height, direction.angle_deg % 360.0, text, meta)
        return None

    # -------------------------------------------------------------- block references
    def insert(self, ins, meta: Meta, depth: int):
        name = ins.dxf.name
        if depth >= MAX_BLOCK_DEPTH:
            return self.skip(ins, f'blocks nested deeper than {MAX_BLOCK_DEPTH}', meta)
        if ins.block() is None:
            return self.skip(ins, f'block {name!r} is not in the file', meta)
        path = meta.block_path + (name,)
        if ins.mcount > 1:                                         # MINSERT: a grid of the same reference
            for single in ins.multi_insert():
                self.insert(single, meta, depth)
            return
        if not math.isclose(abs(ins.dxf.get('xscale', 1.0)), abs(ins.dxf.get('yscale', 1.0)), rel_tol=1e-12):
            self.warnings.append(f'Block {name!r} is inserted with different X and Y scale ({meta.handle}): '
                                 'its arcs are ellipses and its polylines are separate segments')
        before = len(self.out) + len(self.unsupported)
        lost = []
        for child in ins.virtual_entities(skipped_entity_callback=lambda ent, why: lost.append((ent, why))):
            if child.dxftype() == 'ATTDEF': continue               # the template; the reference's own ATTRIBs follow
            self.entity(child, meta, meta.handle, path, depth + 1)
        for ent, why in lost:
            self.unsupported.append(Unsupported(ent.dxftype(), f'in block {name!r}: {why}', self.meta(ent, meta, meta.handle, path)))
        for attrib in ins.attribs:
            self.entity(attrib, meta, meta.handle, path, depth + 1)
        if len(self.out) + len(self.unsupported) == before:
            self.warnings.append(f'Block {name!r} is empty ({meta.handle})')


def _scaled(e: Entity, f: float) -> Entity:
    """The entity in millimetres (f = millimetres per file unit)."""
    def p(pt): return (pt[0] * f, pt[1] * f)
    m = e.meta
    if isinstance(e, Line): return Line(p(e.start), p(e.end), m)
    if isinstance(e, Circle): return Circle(p(e.center), e.radius * f, m)
    if isinstance(e, Arc): return Arc(p(e.center), e.radius * f, e.start_angle, e.end_angle, m)
    if isinstance(e, Polyline): return Polyline(tuple((x * f, y * f, b) for x, y, b in e.vertices), e.closed, m)
    if isinstance(e, Ellipse): return Ellipse(p(e.center), p(e.major), e.ratio, e.start_param, e.end_param, m)
    if isinstance(e, Spline):
        return Spline(e.degree, tuple(map(p, e.control_points)), e.knots, e.weights, tuple(map(p, e.fit_points)), e.closed, m)
    return Text(p(e.insert), e.height * f, e.rotation, e.text, m)
