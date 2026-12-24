"""Visual verification. G1 (`render`): the source drawing as an independent renderer draws it, next to the parsed
entities coloured by type. G2 (`render_topology`): contours, open chains and every reported defect at its place.
G3 (`render_parts`): each part filled with its holes white, marks in their own colour, findings listed beside it.
G4 (`render_measures`): one picture per part with its box and its narrowest places drawn where they are.
G6 (`render_identity`): parts that are nearly the same, laid on each other, with every difference marked.
G7 (`render_groups`): outlines coloured by the material and thickness they are drawn under.
Curves are sampled here for display only; the model itself keeps them exact."""
from __future__ import annotations
import math

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.collections import LineCollection, PathCollection
from matplotlib.patches import Patch
from matplotlib.path import Path

from .curves import BadCurve, at, directed_segments_of
from .model import Arc, Drawing, Line, Text
from .grouping import Grouping, Stock, draft
from .identity import Identity
from .measures import MeasureSheet
from .parts import Part, Recognition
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


FILLS = {'certain': '#9ecae1', 'to be looked at': '#fdd49e', 'island': '#c994c7', 'too small': '#d9d9d9'}
MARK_COLOR, FRAME_COLOR = '#d62728', '#7f7f7f'
MAX_LISTED = 45                          # lines of the list beside the picture


def _outline(loop) -> Path:
    """One closed contour as a display path."""
    pts = [p for e in loop.edges for path in _paths(e.segment) for p in (path[::-1] if e.backwards else path)]
    return Path(pts + pts[:1], closed=True)


def _filled(part: Part) -> Path:
    """The part with its holes left white: an outline runs one way round, its holes the other."""
    return Path.make_compound_path(_outline(part.outline), *(Path(_outline(h).vertices[::-1], closed=True) for h in part.holes))


def render_parts(recognition: Recognition, png: str) -> str:
    r = recognition
    fills = {name: [] for name in FILLS}
    for p in r.parts:
        fills['certain' if p.certain else 'to be looked at'].append(p)
        todo = list(p.islands)
        while todo: i = todo.pop(); fills['island'].append(i); todo += i.islands
    fills['too small'] = list(r.small)
    fig, (ax, side) = plt.subplots(1, 2, figsize=(16, 9), width_ratios=(4, 1))
    try:
        for z, (name, parts) in enumerate(fills.items(), 1):
            if not parts: continue                                  # matplotlib cannot place an empty collection of paths
            shapes = [_filled(p) for p in parts]
            ax.add_collection(PathCollection(shapes, facecolors=FILLS[name], edgecolors='#08306b', linewidths=0.4, zorder=z))
        ax.add_collection(LineCollection([p for l in r.frames for e in l.edges for p in _paths(e.segment)], colors=FRAME_COLOR, linestyles='dashed',
                                         linewidths=0.8, zorder=8, label=f'frame {len(r.frames)}'))
        ax.add_collection(LineCollection([p for m in r.marks for p in _paths(m.edge.segment)], colors=MARK_COLOR, linewidths=0.9, zorder=9,
                                         label=f'not a contour {len(r.marks)}'))
        texts = [e for e in r.topology.drawing.entities if isinstance(e, Text)]
        ax.plot([t.insert[0] for t in texts], [t.insert[1] for t in texts], '+', color=MARK_COLOR, markersize=4, zorder=9, label=f'text {len(texts)}')
        dashed = [f.point for f in r.findings if f.code == 'dashed']
        ax.scatter([p[0] for p in dashed], [p[1] for p in dashed], s=30, facecolors='none', edgecolors=MARK_COLOR, linewidths=0.8, zorder=9,
                   label=f'dashed linetype {len(dashed)}')
        lines = [f'{len(r.parts)} outlines, {sum(len(p.holes) for p in r.parts)} holes', '']
        for n, p in enumerate(r.parts):
            x1, y1, x2, y2 = p.outline.bbox
            if len(r.parts) <= MAX_LABELS: ax.annotate(str(n + 1), ((x1 + x2) / 2, (y1 + y2) / 2), fontsize=6, ha='center', zorder=10, clip_on=True)
            if not p.certain: lines.append(f'{n + 1}: {", ".join(p.findings)}')
        alone = [f.code for f in r.findings if f.part is None]
        lines += [f'no part: {c} {alone.count(c)}' for c in sorted(set(alone))]
        if len(lines) > MAX_LISTED: lines[MAX_LISTED:] = [f'... and {len(lines) - MAX_LISTED} more']
        side.axis('off')
        side.text(0, 1, '\n'.join(lines), fontsize=7, va='top', parse_math=False, wrap=True)
        ax.autoscale(); ax.set_aspect('equal', adjustable='datalim'); ax.tick_params(labelsize=6)
        shown = [Patch(facecolor=FILLS[name], edgecolor='#08306b', label=f'{name} {len(parts)}') for name, parts in fills.items() if parts]
        ax.legend(handles=shown + ax.get_legend_handles_labels()[0], fontsize=7, loc='upper center', bbox_to_anchor=(0.5, -0.04), ncol=9, frameon=False)
        ax.set_title(f'{r.topology.drawing.source}   {"certain" if r.certain else "to be looked at"}   numbers count drawn outlines, not a quantity',
                     fontsize=9, parse_math=False)
        fig.subplots_adjust(left=0.04, right=0.99, top=0.95, bottom=0.1, wspace=0.03)
        fig.savefig(png, dpi=150)
    finally:
        plt.close(fig)
    return png


PLACE_COLORS = {'material': '#d62728', 'opening': '#006d2c'}
MAX_CARDS = 48


def render_measures(sheet: MeasureSheet, png: str) -> str:
    """A card per part, largest first. Where not all fit, parts with a defect or a warning go before the others."""
    chosen = sorted(range(len(sheet.parts)), key=lambda n: not (sheet.parts[n].defects or sheet.parts[n].warnings))[:MAX_CARDS]
    cards = [(n + 1, sheet.parts[n]) for n in sorted(chosen)]
    columns = max(1, min(6, math.ceil(math.sqrt(1.5 * len(cards)))))
    rows = max(1, math.ceil(len(cards) / columns))
    fig, axes = plt.subplots(rows, columns, figsize=(3.6 * columns, 3.5 * rows + 0.8), squeeze=False)
    try:
        for ax in axes.flat: ax.axis('off')
        for ax, (n, c) in zip(axes.flat, cards):
            fill = FILLS['certain' if c.part.certain else 'to be looked at'] if c.valid else '#ffffff'
            ax.add_collection(PathCollection([_filled(c.part)], facecolors=fill, edgecolors='#08306b' if c.valid else MARK_COLOR, linewidths=0.6))
            lines = [f'{n}   NOT VALID', *sorted({f.code for f in c.defects})]
            if (m := c.measures):
                box = [*m.box.corners, m.box.corners[0]]
                ax.plot([p[0] for p in box], [p[1] for p in box], color=FRAME_COLOR, linestyle='dashed', linewidth=0.5)
                lines = [f'{n}   {m.box.length:.2f} x {m.box.width:.2f} mm   holes {m.holes}', f'net {m.net_area / 1e6:.5f} m2   cut {m.cut_length / 1e3:.3f} m']
                for name, place, up in (('material', m.material, -10), ('opening', m.opening, 4)):
                    if place is None: continue
                    ax.plot(*zip(place.a, place.b), color=PLACE_COLORS[name], linewidth=1.6, marker='o', markersize=2.5, zorder=5)
                    ax.annotate(f'{place.size:.2f}', place.b, xytext=(4, up), textcoords='offset points', fontsize=7, color=PLACE_COLORS[name], zorder=6)
                lines.append('narrowest ' + ', '.join(f'{name} {place.size:.2f}' if place else f'{name} -' for name, place in (('material', m.material), ('opening', m.opening))))
                if c.warnings: lines.append('WARNING: ' + ', '.join(f.code for f in c.warnings))
            for f in c.defects: ax.plot(*f.point, 'x', color=MARK_COLOR, markersize=7, zorder=5)
            ax.autoscale(); ax.set_aspect('equal', adjustable='datalim')
            ax.set_title('\n'.join(lines), fontsize=7, color='black' if c.valid and not c.warnings else MARK_COLOR, parse_math=False)
        left = f', {len(cards)} shown (defects and warnings first, then the largest)' if len(cards) < len(sheet.parts) else ''
        fig.suptitle(f'{sheet.recognition.topology.drawing.source}   {len(sheet.parts)} outlines{left}, {sum(c.valid for c in sheet.parts)} valid\n'
                     'red = narrowest material, green = narrowest opening, in mm\norange = to be looked at (G3)\nthe numbers count drawn outlines, not a quantity',
                     fontsize=8, parse_math=False)
        fig.tight_layout(rect=(0, 0, 1, 1 - 0.35 / (3.5 * rows + 0.8)))
        fig.savefig(png, dpi=150)
    finally:
        plt.close(fig)
    return png


def render_identity(found: Identity, png: str) -> str:
    """A card per pair that is nearly the same: the first part in blue, the second laid on it in red, circles at the differences."""
    shown = found.near[:MAX_CARDS]
    columns = max(1, min(3, len(shown)))
    rows = max(1, math.ceil(len(shown) / columns))
    fig, axes = plt.subplots(rows, columns, figsize=(6 * columns, 4 * rows + 0.6), squeeze=False)
    name = lambda r: f'{found.sheets[r.sheet].recognition.topology.drawing.source} #{r.part + 1}'
    try:
        for ax in axes.flat: ax.axis('off')
        for ax, x in zip(axes.flat, shown):
            for ref, lay, color, width in ((x.a, None, '#1f77b4', 2.2), (x.b, x.motion, '#d62728', 0.8)):
                lines = [np.array(p) for l in found.part(ref).loops() for e in l.edges for p in _paths(e.segment)]
                ax.add_collection(LineCollection([lay(p) if lay else p for p in lines], colors=color, linewidths=width))
            ax.scatter([d.point[0] for d in x.differences], [d.point[1] for d in x.differences], s=90, facecolors='none', edgecolors='#ff7f0e', linewidths=1.2, zorder=5)
            ax.autoscale(); ax.set_aspect('equal', adjustable='datalim')
            said = ', '.join(f'{d.code} {d.size:.2f}' for d in x.differences[:4]) + (f' and {len(x.differences) - 4} more' if len(x.differences) > 4 else '')
            ax.set_title(f'{name(x.a)} (blue), {name(x.b)}{" flipped" if x.mirrored else ""} (red)\n{said} mm', fontsize=7, parse_math=False)
        fig.suptitle(f'{len(found.near)} pairs nearly the same' + (f', {len(shown)} shown' if len(shown) < len(found.near) else ''), fontsize=9)
        fig.tight_layout()
        fig.savefig(png, dpi=150)
    finally:
        plt.close(fig)
    return png


STOCK_COLORS = ('#4e79a7', '#f28e2b', '#59a14f', '#b07aa1', '#edc948', '#76b7b2', '#9c755f', '#ff9da7', '#bab0ac', '#86bcb6', '#d37295', '#a0cbe8')


def render_groups(grouping: Grouping, png: str, listed: dict | None = None) -> str:
    """listed: the part list as it stands (of draft or confirm); by default the proposal."""
    r, listed = grouping.sheet.recognition, listed or draft(grouping)
    rows = listed['parts']
    stock_of = [Stock(x['thickness_mm'], x['material']) for x in rows]
    groups = {s: [n for n, t in enumerate(stock_of) if t == s] for s in sorted(set(stock_of), key=lambda s: (s.thickness is None and not s.material, s.material or '', s.thickness or 0))}
    status = f"confirmed by {listed['confirmed_by']}" if listed['status'] == 'confirmed' else 'proposal, not confirmed'
    fig, ax = plt.subplots(figsize=(16, 9))
    try:
        shown = []
        for k, (stock, members) in enumerate(groups.items()):
            none = stock == Stock(None, None)
            color = '#ffffff' if none else STOCK_COLORS[k % len(STOCK_COLORS)]
            edge = MARK_COLOR if none else '#222222'
            ax.add_collection(PathCollection([_filled(grouping.sheet.parts[n].part) for n in members], facecolors=color, edgecolors=edge, linewidths=0.6))
            shown.append(Patch(facecolor=color, edgecolor=edge, label=f'{stock} {len(members)}'))
            for n in members:
                x1, y1, x2, y2 = grouping.sheet.parts[n].part.outline.bbox
                doubt = '?' if rows[n]['open'] else ''
                if len(rows) <= MAX_LABELS: ax.annotate(f'{n + 1}{doubt}', ((x1 + x2) / 2, (y1 + y2) / 2), fontsize=6, ha='center', clip_on=True)
        ax.add_collection(LineCollection([p for l in r.frames for e in l.edges for p in _paths(e.segment)], colors=FRAME_COLOR, linestyles='dashed', linewidths=0.8))
        for h in grouping.headings: ax.annotate(h.text, h.point, fontsize=11, fontweight='bold', color=MARK_COLOR, parse_math=False)
        ax.autoscale(); ax.set_aspect('equal', adjustable='datalim'); ax.tick_params(labelsize=6)
        ax.legend(handles=shown, fontsize=8, loc='upper center', bbox_to_anchor=(0.5, -0.04), ncol=9, frameon=False)
        ax.set_title(f'{r.topology.drawing.source}   {status}   ? = to be decided   the numbers count drawn outlines, not a quantity', fontsize=9, parse_math=False)
        fig.subplots_adjust(left=0.04, right=0.99, top=0.95, bottom=0.1)
        fig.savefig(png, dpi=150)
    finally:
        plt.close(fig)
    return png
