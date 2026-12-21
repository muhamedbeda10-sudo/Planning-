"""Visual verification for G1: the source drawing as an independent renderer draws it, next to the parsed entities
coloured by type. Curves are sampled here for display only; the model itself keeps them exact."""
from __future__ import annotations
import math
import os
import tempfile
from collections import Counter

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.collections import LineCollection

from . import dwg
from .model import Arc, Circle, Drawing, Ellipse, Line, Polyline, Spline, Text

COLORS = {'LINE': '#1f77b4', 'ARC': '#d62728', 'CIRCLE': '#2ca02c', 'POLYLINE': '#9467bd', 'ELLIPSE': '#ff7f0e',
          'SPLINE': '#8c564b', 'TEXT': '#7f7f7f'}
ARC_STEP_DEG = 2.0


def _arc_points(a: Arc):
    n = max(2, math.ceil(a.sweep / ARC_STEP_DEG) + 1)
    return [a.point(a.start_angle + a.sweep * i / (n - 1)) for i in range(n)]


def _paths(e):
    """Display polylines of one entity."""
    if isinstance(e, Line): return [[e.start, e.end]]
    if isinstance(e, Circle): return [_arc_points(Arc(e.center, e.radius, 0.0, 360.0))]
    if isinstance(e, Arc): return [_arc_points(e)]
    if isinstance(e, Polyline): return [p for s in e.segments() for p in _paths(s)]
    if isinstance(e, Ellipse):
        span = (e.end_param - e.start_param) % math.tau or math.tau
        return [[e.point(e.start_param + span * i / 180) for i in range(181)]]
    if isinstance(e, Spline):
        if e.control_points:
            from ezdxf.math import BSpline
            curve = BSpline(e.control_points, order=e.degree + 1, knots=e.knots or None, weights=e.weights or None)
            return [[(p.x, p.y) for p in curve.approximate(200)]]
        return [list(e.fit_points)]
    return []


def _draw_parsed(ax, drawing: Drawing):
    by_kind: dict[str, list] = {}
    for e in drawing.entities:
        if isinstance(e, Text):
            ax.plot(*e.insert, marker='+', color=COLORS['TEXT'], markersize=3)
            ax.annotate(e.text[:24], e.insert, fontsize=4, color=COLORS['TEXT'], clip_on=True)
        else:
            by_kind.setdefault(e.kind, []).extend(_paths(e))
    counts = drawing.counts()
    for kind, paths in by_kind.items():
        ax.add_collection(LineCollection(paths, colors=COLORS[kind], linewidths=0.6, label=f'{kind} {counts[kind]}'))
    if 'TEXT' in counts: ax.plot([], [], '+', color=COLORS['TEXT'], label=f'TEXT {counts["TEXT"]}')
    ax.autoscale(); ax.set_aspect('equal', adjustable='datalim')
    ax.legend(fontsize=6, loc='upper center', bbox_to_anchor=(0.5, -0.06), ncol=7, frameon=False)
    missing = Counter(u.dxftype for u in drawing.unsupported)
    note = ('not held: ' + ', '.join(f'{k} {n}' for k, n in sorted(missing.items()))) if missing else 'every entity held'
    ax.set_title(f'Parsed, in mm: {len(drawing.entities)} entities; {note}', fontsize=8)


def _draw_source(ax, path: str, converter: str | None):
    import ezdxf
    from ezdxf.addons.drawing import Frontend, RenderContext
    from ezdxf.addons.drawing.config import BackgroundPolicy, ColorPolicy, Configuration
    from ezdxf.addons.drawing.matplotlib import MatplotlibBackend
    with tempfile.TemporaryDirectory(prefix='nestlab_render_') as tmp:
        if path.lower().endswith('.dwg'):
            dxf_path = os.path.join(tmp, 'converted.dxf')
            dwg.convert(path, dxf_path, converter)
        else:
            dxf_path = path
        doc = ezdxf.readfile(dxf_path)
    cfg = Configuration(background_policy=BackgroundPolicy.WHITE, color_policy=ColorPolicy.BLACK)
    Frontend(RenderContext(doc), MatplotlibBackend(ax), config=cfg).draw_layout(doc.modelspace(), finalize=True)
    ax.set_axis_on(); ax.set_aspect('equal', adjustable='datalim')
    ax.set_title('Source model space, in file units (ezdxf renderer)', fontsize=8)


def render(drawing: Drawing, png: str, source_path: str | None = None, dwg_converter: str | None = None) -> str:
    """Write the picture. With source_path the left panel is the source file drawn by ezdxf's own renderer."""
    size = (16 if source_path else 9, 8)
    fig, axes = plt.subplots(1, 2 if source_path else 1, figsize=size, squeeze=False)
    try:
        if source_path: _draw_source(axes[0][0], source_path, dwg_converter)
        _draw_parsed(axes[0][-1], drawing)
        for ax in axes[0]: ax.tick_params(labelsize=6)
        fig.suptitle(f'{drawing.source}   sha256 {drawing.sha256[:12]}', fontsize=9)
        fig.set_size_inches(*size)                                  # the ezdxf backend resizes the figure
        fig.subplots_adjust(left=0.04, right=0.99, top=0.92, bottom=0.08, wspace=0.08)
        fig.savefig(png, dpi=150)
    finally:
        plt.close(fig)
    return png
