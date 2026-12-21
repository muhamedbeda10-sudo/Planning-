"""Canonical entities -> DXF. Used to prove that reading loses nothing (read, write, read again, compare) and to hand
parsed geometry to any CAD viewer. Always millimetres, model space, one DXF entity per canonical entity."""
from __future__ import annotations
import ezdxf

from .model import Arc, Circle, Drawing, Ellipse, Line, Polyline, Spline

DXF_VERSION = 'R2010'


def _mtext(text: str) -> str:
    """Plain text as MTEXT content: the characters MTEXT reads as formatting are escaped, then the line breaks set."""
    for ch in '\\{}': text = text.replace(ch, '\\' + ch)
    return text.replace('^', '^ ').replace('\n', '\\P')


def write_dxf(drawing: Drawing, path: str) -> None:
    doc = ezdxf.new(DXF_VERSION, setup=['linetypes'])
    doc.units = 4                                                   # millimetres
    linetypes = {lt for lt, _ in drawing.layers.values()} | {e.meta.linetype for e in drawing.entities}
    for lt in sorted(linetypes):
        if lt not in doc.linetypes:                                 # the model keeps the name, not the dash pattern
            doc.linetypes.add(lt, pattern=[0.0], description='name kept from the source drawing')
    names = dict(drawing.layers)
    for e in drawing.entities:
        names.setdefault(e.meta.layer, ('CONTINUOUS', 7))
    for name, (lt, color) in sorted(names.items()):
        if name not in doc.layers: doc.layers.add(name, color=color, linetype=lt)
    msp = doc.modelspace()
    for e in drawing.entities:
        at = {'layer': e.meta.layer, 'linetype': e.meta.linetype, 'color': e.meta.color}
        if isinstance(e, Line): msp.add_line(e.start, e.end, dxfattribs=at)
        elif isinstance(e, Circle): msp.add_circle(e.center, e.radius, dxfattribs=at)
        elif isinstance(e, Arc): msp.add_arc(e.center, e.radius, e.start_angle, e.end_angle, dxfattribs=at)
        elif isinstance(e, Polyline): msp.add_lwpolyline(e.vertices, format='xyb', close=e.closed, dxfattribs=at)
        elif isinstance(e, Ellipse): msp.add_ellipse(e.center, e.major, e.ratio, e.start_param, e.end_param, dxfattribs=at)
        elif isinstance(e, Spline):
            s = msp.add_spline(dxfattribs=at)
            s.dxf.degree = e.degree
            s.control_points, s.knots, s.weights, s.fit_points = e.control_points, e.knots, e.weights, e.fit_points
            s.closed = e.closed
            if e.start_tangent is not None: s.dxf.start_tangent = (*e.start_tangent, 0.0)
            if e.end_tangent is not None: s.dxf.end_tangent = (*e.end_tangent, 0.0)
        elif '\n' in e.text:                                        # a single-line TEXT cannot hold a line break
            msp.add_mtext(_mtext(e.text), dxfattribs={**at, 'insert': e.insert, 'char_height': e.height, 'rotation': e.rotation})
        else:
            msp.add_text(e.text, height=e.height, rotation=e.rotation, dxfattribs={**at, 'insert': e.insert})
    doc.saveas(path)
