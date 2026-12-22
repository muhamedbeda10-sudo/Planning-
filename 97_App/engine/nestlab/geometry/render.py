"""Visual verification. G1 (`render`): the source drawing as an independent renderer draws it, next to the parsed
entities coloured by type. G2 (`render_topology`): contours, open chains and every reported defect at its place.
Curves are sampled here for display only; the model itself keeps them exact."""
from __future__ import annotations
import math

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.collections import LineCollection

from .curves import BadCurve, at, directed_segments_of
from .model import Arc, Drawing, Line, Text
from .reader import open_source
from .topology import Topology

COLORS = {'LINE': '#1f77b4', 'ARC': '#d62728', 'CIRCLE': '#2ca02c', 'POLYLINE': '#9467bd', 'ELLIPSE': '#ff7f0e',
          'SPLINE': '#8c564b', 'TEXT': '#7f7f7f'}
MAX_LABELS = 300                         # above this the text is marked but not written: it would not be readable


def _paths(e):
    """Display polylines of one entity or segment."""
    out = []
    for s, _ in directed_segments_of(e):
        n = 1 if isinstance(s, Line) else max(2, math.ceil(s.sweep / 2)) if isinstance(s, Arc) else 180
        try: out.append([at(s, i / n) for i in range(n + 1)])
        except BadCurve: out.append(list(s.control_points or s.fit_points))      # it defines no curve: show its points
    return out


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
        fig.suptitle(f'{drawing.source}   sha256 {drawing.sha256[:12]}', fontsize=9, parse_math=False)
        fig.set_size_inches(*size)                                  # the ezdxf backend resizes the figure
        fig.subplots_adjust(left=0.04, right=0.99, top=0.92, bottom=0.08, wspace=0.08)
        fig.savefig(png, dpi=150)
    finally:
        plt.close(fig)
    return png


GROUP_COLORS = {'closed contour': '#1f77b4', 'crosses itself': '#9467bd', 'open chain': '#d62728', 'branching': '#ff7f0e',
                'set aside': '#bbbbbb'}
MARKERS = {'open_end': ('o', '#d62728'), 't_junction': ('^', '#ff7f0e'), 'branch': ('s', '#e377c2'), 'self_intersection': ('x', '#9467bd'),
           'duplicate': ('D', '#2ca02c'), 'overlap': ('d', '#17becf'), 'zero_length': ('.', '#8c564b'), 'snap_chained': ('*', '#d62728'),
           'bad_curve': ('X', '#d62728'), 'curve_interpolated': ('p', '#8c564b'), 'snapped': ('+', '#2ca02c')}


def render_topology(topology: Topology, png: str) -> str:
    groups = {'closed contour': [l for l in topology.loops if l.simple], 'crosses itself': [l for l in topology.loops if not l.simple],
              'open chain': topology.chains, 'branching': topology.networks}
    fig, ax = plt.subplots(figsize=(14, 9))
    try:
        ax.add_collection(LineCollection([p for e in topology.set_aside for p in _paths(e.segment)], colors=GROUP_COLORS['set aside'],
                                         linewidths=2.5, label=f'set aside {len(topology.set_aside)}'))
        for name, items in groups.items():
            paths = [p for item in items for e in item.edges for p in _paths(e.segment)]
            ax.add_collection(LineCollection(paths, colors=GROUP_COLORS[name], linewidths=0.7, label=f'{name} {len(items)}'))
        for code, n in topology.issue_counts().items():
            at = [i.point for i in topology.issues if i.code == code]
            shape, color = MARKERS[code]
            face = {} if shape in 'x+' else {'facecolors': 'none'}
            ax.scatter([p[0] for p in at], [p[1] for p in at], marker=shape, s=45, color=color, linewidths=1.0, label=f'{code} {n}', zorder=3, **face)
        ax.autoscale(); ax.set_aspect('equal', adjustable='datalim'); ax.tick_params(labelsize=6)
        ax.legend(fontsize=7, loc='upper center', bbox_to_anchor=(0.5, -0.04), ncol=8, frameon=False)
        ax.set_title(f'{topology.drawing.source}   {"clean" if topology.clean else "needs attention"}   snap {topology.snap_tol:g} mm, '
                     f'widest join {topology.largest_snap:.2g} mm' + (f', {len(topology.not_read)} entities not read' if topology.not_read else ''),
                     fontsize=9, parse_math=False)
        fig.subplots_adjust(left=0.05, right=0.99, top=0.95, bottom=0.1)
        fig.savefig(png, dpi=150)
    finally:
        plt.close(fig)
    return png
