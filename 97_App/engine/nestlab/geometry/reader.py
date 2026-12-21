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
from dataclasses import replace

import ezdxf
from ezdxf import recover
from ezdxf.math import Vec3
from ezdxf.upright import upright

from . import dwg
from .model import (Arc, Circle, Drawing, Ellipse, Entity, Line, Meta, Note, Polyline, Spline, Text, Unsupported)

# $INSUNITS code -> (name, millimetres per unit). Exact by definition (ezdxf's own table goes through metres and
# returns 25.400000000101603 for the inch).
UNITS = {1: ('in', 25.4), 2: ('ft', 304.8), 4: ('mm', 1.0), 5: ('cm', 10.0), 6: ('m', 1000.0), 9: ('mil', 0.0254),
         10: ('yd', 914.4), 14: ('dm', 100.0)}
UNIT_FACTOR = {name: f for name, f in UNITS.values()}
MAX_BLOCK_DEPTH = 16
_TEXT_TYPES = {'TEXT', 'MTEXT', 'ATTRIB', 'ATTDEF'}
_OCS_TYPES = {'CIRCLE', 'ARC', 'LWPOLYLINE', 'POLYLINE', 'INSERT', 'ELLIPSE'} | _TEXT_TYPES     # drawn on their own plane


class DrawingError(ValueError):
    pass


def read_drawing(path: str, unit_if_missing: str = 'mm', dwg_converter: str | None = None) -> Drawing:
    """Read a DXF or DWG file. unit_if_missing is used only when the file names no unit ($INSUNITS = 0), and the
    Drawing then says unit_stated = False."""
    if unit_if_missing not in UNIT_FACTOR:
        raise DrawingError(f'unit_if_missing must be one of {sorted(UNIT_FACTOR)}, not {unit_if_missing!r}')
    notes: list[Note] = []
    doc, code, tools = open_source(path, dwg_converter, notes)
    is_dwg = path.lower().endswith('.dwg')
    check = dwg.cross_check(doc, path) if is_dwg else ('', '')       # before the walk: the walk rewrites entities
    if code == 0:
        unit, stated, factor = unit_if_missing, False, UNIT_FACTOR[unit_if_missing]
        notes.append(Note('unit_assumed', f'The file names no unit; read as {unit_if_missing}'))
    elif code in UNITS:
        (unit, factor), stated = UNITS[code], True
    else:
        raise DrawingError(f'Unit code $INSUNITS = {code} is not supported')

    layers = {l.dxf.name: (l.dxf.get('linetype', 'CONTINUOUS').upper(), abs(l.dxf.get('color', 7))) for l in doc.layers}
    walk = _Walk(layers, notes)
    msp = doc.modelspace()
    source_counts = Counter(e.dxftype() for e in msp)
    for e in msp:
        walk.entity(e, None, e.dxf.get('handle') or '', ())
    if walk.nonzero_z:
        notes.append(Note('z_dropped', f'{walk.nonzero_z} entities have a Z coordinate that is not 0; Z was not kept'))
    entities = walk.out if factor == 1.0 else [_scaled(e, factor) for e in walk.out]
    sha = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''): sha.update(chunk)
    return Drawing(source=os.path.basename(path), sha256=sha.hexdigest(), source_format='DWG' if is_dwg else 'DXF',
                   dxf_version=doc.dxfversion, reader='; '.join(tools), unit=unit, unit_stated=stated, unit_factor=factor,
                   entities=tuple(entities), unsupported=tuple(walk.unsupported),
                   source_counts=dict(sorted(source_counts.items())), layers=layers, warnings=tuple(notes),
                   dwg_check=check[0], dwg_check_detail=check[1])


def open_source(path: str, dwg_converter: str | None, notes: list[Note]):
    """The drawing as an ezdxf document, a DWG through the converter: (document, $INSUNITS as the file states it,
    the tools used). Shared by the reader and by the picture of the source."""
    ext = os.path.splitext(path)[1].lower()
    tools = [f'ezdxf {ezdxf.__version__}']
    if ext == '.dxf':
        return _load(path, notes), _stated_unit(path), tools
    if ext != '.dwg':
        raise DrawingError(f'Not a DXF or DWG file: {os.path.basename(path)}')
    if not os.path.isfile(path): raise FileNotFoundError(path)
    with tempfile.TemporaryDirectory(prefix='nestlab_dwg_') as tmp:
        dxf_path = os.path.join(tmp, 'converted.dxf')
        version, exit_code = dwg.convert(path, dxf_path, dwg_converter)
        if exit_code: notes.append(Note('converter_exit', f'The DWG converter ended with exit code {exit_code}'))
        return _load(dxf_path, notes), _stated_unit(dxf_path), tools + [version]


def _stated_unit(dxf_path: str) -> int:
    """$INSUNITS as written in the header of a DXF file, 0 when the file does not carry it. Read from the file itself:
    for a file without a header ezdxf fills in its own default (metres), which would scale the drawing by 1000.
    Only the header is read, not the entities behind it."""
    with open(dxf_path, 'rb') as f:
        if f.read(18) == b'AutoCAD Binary DXF':
            head = f.read(1 << 20)
            at = head.find(b'$INSUNITS\x00')              # then group code 70 and the value, two bytes each
            if at < 0 or head[at + 10:at + 12] != b'\x46\x00': return 0
            return int.from_bytes(head[at + 12:at + 14], 'little', signed=True)
        f.seek(0)
        before = [b'', b'']                                # the two lines before the current one
        for raw in f:
            line = raw.strip()
            if before == [b'$INSUNITS', b'70']:
                try: return int(line)
                except ValueError: return 0
            if line == b'ENDSEC' or (before[1] == b'2' and line in (b'ENTITIES', b'BLOCKS', b'TABLES', b'CLASSES', b'OBJECTS')):
                return 0
            before = [before[1], line]
    return 0


def _load(dxf_path: str, notes: list[Note]):
    try:
        return ezdxf.readfile(dxf_path)
    except FileNotFoundError:
        raise
    except IOError as err:                                          # ezdxf: "is not a DXF file"
        raise DrawingError(f'Cannot read {os.path.basename(dxf_path)}: {err}') from None
    except ezdxf.DXFStructureError as first:
        try:
            doc, auditor = recover.readfile(dxf_path)
        except (IOError, ezdxf.DXFStructureError):
            raise DrawingError(f'Damaged DXF: {first}') from None
        notes.append(Note('recovered', f'Damaged DXF read in recovery mode ({len(auditor.errors)} errors, {len(auditor.fixes)} fixes)'))
        return doc


class _Walk:
    """Turns ezdxf entities into canonical ones, expanding block references."""

    def __init__(self, layers, notes: list[Note]):
        self.notes = notes
        self.layers = {name.casefold(): (name, lt, color) for name, (lt, color) in layers.items()}   # names ignore case
        self.unknown_layers: set[str] = set()
        self.const_text: dict[str, list] = {}    # block name -> its constant attribute definitions
        self.out: list[Entity] = []
        self.unsupported: list[Unsupported] = []
        self.nonzero_z = 0                       # entities with a Z that is not 0
        self._z = False

    # -------------------------------------------------------------- style
    def meta(self, e, parent: Meta | None, handle: str, path: tuple[str, ...]) -> Meta:
        """Effective layer, linetype and colour: layer 0 and BYBLOCK inside a block take the block reference's values."""
        layer = e.dxf.get('layer', '0')
        if parent is not None and layer == '0': layer = parent.layer
        known = self.layers.get(layer.casefold())
        if known is None and layer.casefold() not in self.unknown_layers:
            self.unknown_layers.add(layer.casefold())
            self.notes.append(Note('unknown_layer', f'Layer {layer!r} is not in the layer table; continuous linetype and colour 7 assumed'))
        layer, layer_lt, layer_color = known or (layer, 'CONTINUOUS', 7)
        color = e.dxf.get('color', 256)
        if color == 256: color = layer_color
        elif color == 0: color = parent.color if parent is not None else 7
        lt = e.dxf.get('linetype', 'BYLAYER').upper()
        if lt == 'BYLAYER': lt = layer_lt
        elif lt == 'BYBLOCK': lt = parent.linetype if parent is not None else 'CONTINUOUS'
        return Meta(layer, lt, color, handle, path)

    def skip(self, e, code: str, reason: str, meta: Meta):
        self.unsupported.append(Unsupported(e.dxftype(), code, reason, meta))

    # -------------------------------------------------------------- one entity
    def entity(self, e, parent: Meta | None, handle: str, path: tuple[str, ...]):
        kind = e.dxftype()
        meta = self.meta(e, parent, handle, path)
        if kind in _OCS_TYPES:
            if kind not in _TEXT_TYPES: upright(e)                       # extrusion (0, 0, -1) -> (0, 0, 1), exact
            ext = Vec3(e.dxf.get('extrusion', (0, 0, 1)))                # text is turned over in convert()
            if not (ext.isclose((0, 0, 1)) or (kind in _TEXT_TYPES and ext.isclose((0, 0, -1)))):
                return self.skip(e, 'tilted_plane', f'not in the XY plane (extrusion {tuple(round(v, 6) for v in ext)})', meta)
        if kind == 'INSERT': return self.insert(e, meta)
        self._z = False
        made = self.convert(e, kind, meta)
        self.nonzero_z += self._z
        if isinstance(made, tuple): self.skip(e, *made, meta)
        else: self.out.append(made)

    def xy(self, v) -> tuple[float, float]:
        v = Vec3(v)
        if v.z != 0.0: self._z = True
        return (v.x, v.y)

    def convert(self, e, kind: str, meta: Meta) -> Entity | tuple[str, str]:
        """The canonical entity, or (code, reason) when the model does not hold it."""
        d = e.dxf
        if kind == 'LINE': return Line(self.xy(d.start), self.xy(d.end), meta)
        if kind == 'CIRCLE': return Circle(self.xy(d.center), d.radius, meta)
        if kind == 'ARC': return Arc(self.xy(d.center), d.radius, d.start_angle, d.end_angle, meta)
        if kind == 'LWPOLYLINE':
            if d.get('elevation', 0.0) != 0.0: self._z = True
            pts = tuple((float(x), float(y), float(b)) for x, y, b in e.get_points('xyb'))
            return Polyline(pts, bool(e.closed), meta) if len(pts) > 1 else ('no_points', f'polyline with {len(pts)} vertices')
        if kind == 'POLYLINE':
            if not e.is_2d_polyline: return 'not_2d', f'{e.get_mode()} is not a 2D polyline'
            if d.get('flags', 0) & 6:                                                # curve-fit or spline-fit vertices added
                self.notes.append(Note('curve_fit_polyline', f'Curve-fitted polyline {meta.handle}: read as the vertices the file stores'))
            vs = [v for v in e.vertices if not v.dxf.get('flags', 0) & 16]          # 16 = spline frame control point
            if len(vs) < 2: return 'no_points', f'polyline with {len(vs)} vertices'
            return Polyline(tuple((*self.xy(v.dxf.location), v.dxf.get('bulge', 0.0)) for v in vs), bool(e.is_closed), meta)
        if kind == 'ELLIPSE':
            return Ellipse(self.xy(d.center), self.xy(d.major_axis), d.ratio, d.start_param, d.end_param, meta)
        if kind == 'SPLINE':
            if not len(e.control_points) and not len(e.fit_points): return 'no_points', 'spline without points'
            tangents = [self.xy(d.get(name)) if d.hasattr(name) else None for name in ('start_tangent', 'end_tangent')]
            return Spline(d.degree, tuple(self.xy(p) for p in e.control_points), tuple(map(float, e.knots)),
                          tuple(map(float, e.weights)), tuple(self.xy(p) for p in e.fit_points), bool(e.closed),
                          *tangents, meta)
        if kind in ('TEXT', 'ATTRIB', 'MTEXT') or (kind == 'ATTDEF' and e.is_const):
            ocs = e.ocs()
            rotation = e.get_rotation() if kind == 'MTEXT' else d.get('rotation', 0.0)
            direction = ocs.to_wcs(Vec3.from_deg_angle(rotation))
            height = d.get('char_height', 0.0) if kind == 'MTEXT' else d.get('height', 0.0)
            text = e.plain_text() if kind in ('TEXT', 'MTEXT') else d.get('text', '')
            return Text(self.xy(ocs.to_wcs(Vec3(d.insert))), height, direction.angle_deg % 360.0, text, meta)
        return 'not_held', 'not a type the geometry model holds'

    # -------------------------------------------------------------- block references
    def insert(self, ins, meta: Meta):
        name = ins.dxf.name
        if len(meta.block_path) >= MAX_BLOCK_DEPTH:
            return self.skip(ins, 'too_deep', f'blocks nested deeper than {MAX_BLOCK_DEPTH}', meta)
        block = ins.block()
        if block is None:
            return self.skip(ins, 'missing_block', f'block {name!r} is not in the file', meta)
        if ins.mcount > 1:                                         # MINSERT: a grid of the same reference
            for single in ins.multi_insert():
                self.insert(single, meta)
            return
        path = meta.block_path + (name,)
        if not math.isclose(abs(ins.dxf.get('xscale', 1.0)), abs(ins.dxf.get('yscale', 1.0)), rel_tol=1e-12):
            self.notes.append(Note('unequal_scale', f'Block {name!r} is inserted with different X and Y scale ({meta.handle}): '
                                                    'its arcs are ellipses and its polylines are separate segments'))
        before = len(self.out) + len(self.unsupported)
        lost = []
        for child in ins.virtual_entities(skipped_entity_callback=lambda ent, why: lost.append((ent, why))):
            self.entity(child, meta, meta.handle, path)
        for ent, why in lost:
            self.skip(ent, 'not_expanded', f'in block {name!r}: {why}', self.meta(ent, meta, meta.handle, path))
        # ezdxf leaves attribute definitions out of the expansion. A constant one is drawn as text with every
        # reference; the others are templates, filled in by the reference's own ATTRIBs.
        if name not in self.const_text:
            self.const_text[name] = [a for a in block.query('ATTDEF') if a.is_const]
        for attdef in self.const_text[name]:
            self.entity(attdef.copy().transform(ins.matrix44()), meta, meta.handle, path)
        for attrib in ins.attribs:
            self.entity(attrib, meta, meta.handle, path)
        if len(self.out) + len(self.unsupported) == before:
            self.notes.append(Note('empty_block', f'Block {name!r} is empty ({meta.handle})'))


def _scaled(e: Entity, f: float) -> Entity:
    """The entity in millimetres (f = millimetres per file unit). Angles, ratios, bulges and directions do not scale."""
    def p(pt): return (pt[0] * f, pt[1] * f)
    if isinstance(e, Line): return replace(e, start=p(e.start), end=p(e.end))
    if isinstance(e, (Circle, Arc)): return replace(e, center=p(e.center), radius=e.radius * f)
    if isinstance(e, Polyline): return replace(e, vertices=tuple((x * f, y * f, b) for x, y, b in e.vertices))
    if isinstance(e, Ellipse): return replace(e, center=p(e.center), major=p(e.major))
    if isinstance(e, Spline):
        return replace(e, control_points=tuple(map(p, e.control_points)), fit_points=tuple(map(p, e.fit_points)))
    return replace(e, insert=p(e.insert), height=e.height * f)
