"""Visual verification for G1: the source drawing as an independent renderer draws it, next to the parsed entities
coloured by type. Curves are sampled here for display only; the model itself keeps them exact."""
from __future__ import annotations
import math

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.collections import LineCollection

from .model import Arc, Circle, Drawing, Ellipse, Line, Polyline, Spline, Text
from .reader import open_source

COLORS = {'LINE': '#1f77b4', 'ARC': '#d62728', 'CIRCLE': '#2ca02c', 'POLYLINE': '#9467bd', 'ELLIPSE': '#ff7f0e',
          'SPLINE': '#8c564b', 'TEXT': '#7f7f7f'}
ARC_STEP_DEG = 2.0
MAX_LABELS = 300                         # above this the text is marked but not written: it would not be readable
_UNIT_CIRCLE = [(math.cos(math.radians(a)), math.sin(math.radians(a))) for a in range(0, 361, 2)]


def _arc_points(a: Arc):
    n = max(2, math.ceil(a.sweep / ARC_STEP_DEG) + 1)
    return [a.point(a.start_angle + a.sweep * i / (n - 1)) for i in range(n)]


def _paths(e):
    """Display polylines of one entity."""
    if isinstance(e, Line): return [[e.start, e.end]]
    if isinstance(e, Circle): return [[(e.center[0] + e.radius * c, e.center[1] + e.radius * s) for c, s in _UNIT_CIRCLE]]
    if isinstance(e, Arc): return [_arc_points(e)]
    if isinstance(e, Polyline): return [p for s in e.segments() for p in _paths(s)]
    if isinstance(e, Ellipse):
        return [[e.point(e.start_param + e.span * i / 180) for i in range(181)]]
    if isinstance(e, Spline):
        if e.control_points:
            from ezdxf.math import BSpline
            curve = BSpline(e.control_points, order=e.degree + 1, knots=e.knots or None, weights=e.weights or None)
            return [[(p.x, p.y) for p in curve.approximate(200)]]
        return [list(e.fit_points)]
    return []


def _draw_parsed(ax, drawing: Drawing):
    by_kind: dict[str, list] = {}
    texts = [e for e in drawing.entities if isinstance(e, Text)]
    for e in drawing.entities:
        if not isinstance(e, Text): by_kind.setdefault(e.kind, []).extend(_paths(e))
    counts = drawing.counts()
    for kind, paths in by_kind.items():
        ax.add_collection(LineCollection(paths, colors=COLORS[kind], linewidths=0.6, label=f'{kind} {counts[kind]}'))
    if texts:
        ax.plot([t.insert[0] for t in texts], [t.insert[1] for t in texts], '+', color=COLORS['TEXT'], markersize=3,
                label=f'TEXT {len(texts)}')
        for t in texts if len(texts) <= MAX_LABELS else []:
            ax.annotate(t.text[:24], t.insert, fontsize=4, color=COLORS['TEXT'], clip_on=True, parse_math=False)
    ax.autoscale(); ax.set_aspect('equal', adjustable='datalim')
    ax.legend(fontsize=6, loc='upper center', bbox_to_anchor=(0.5, -0.06), ncol=7, frameon=False)
    missing = drawing.unsupported_counts()
    note = ('not held: ' + ', '.join(f'{k} {n}' for k, n in missing.items())) if missing else 'every entity held'
    ax.set_title(f'Parsed, in mm: {len(drawing.entities)} entities; {note}', fontsize=8)


def _draw_source(ax, path: str, converter: str | None):
    from ezdxf.addons.drawing import Frontend, RenderContext
    from ezdxf.addons.drawing.config import BackgroundPolicy, ColorPolicy, Configuration
    from ezdxf.addons.drawing.matplotlib import MatplotlibBackend
    doc = open_source(path, converter, [])[0]            # a fresh document: the reader rewrites the one it walks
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
