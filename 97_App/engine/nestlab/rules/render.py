"""Visual verification of a layout: the sheet with the region parts may use, each piece with an arrow that shows how it is
turned, parts inside holes in their own colour, shared cutting lines, and every violation at its place."""
from __future__ import annotations
import math

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import shapely
from matplotlib.collections import LineCollection, PathCollection
from matplotlib.lines import Line2D
from matplotlib.patches import Patch
from matplotlib.path import Path

from .validator import VIOLATIONS, Report

PIECE, INSIDE, WRONG, SHARED, LIMIT = '#cfe0f3', '#fbd9a5', '#d7191c', '#0a7d3c', '#6a51a3'
MAX_NOTES = 14                           # lines of text beside the picture


def _path(shape) -> Path:
    return Path.make_compound_path(*(Path(shapely.get_coordinates(r), closed=True) for g in shapely.get_parts(shape) for r in (g.exterior, *g.interiors)))


def render_layout(report: Report, png: str) -> str:
    layout, profile, sheet = report.layout, report.profile, report.layout.sheet
    size = (10, 14) if sheet.width > sheet.length else (16, 9)
    fig, ax = plt.subplots(figsize=size)
    try:
        ax.add_patch(plt.Rectangle((0, 0), sheet.length, sheet.width, facecolor='#f4f4f4', edgecolor='#222222', linewidth=1.2))
        usable = sheet.usable(profile.margins)
        if not usable.is_empty: ax.add_collection(PathCollection([_path(usable)], facecolors='none', edgecolors=LIMIT, linestyles='dashed', linewidths=0.8))
        bad = {n for v in report.violations for n in v.pieces}
        shapes = [p.polygon for p in layout.pieces]
        if shapes:
            ax.add_collection(PathCollection([_path(s) for s in shapes], facecolors=[PIECE if h is None else INSIDE for h in report.hosts],
                                             edgecolors=[WRONG if n in bad else '#222222' for n in range(len(shapes))], linewidths=0.6))
        ax.add_collection(LineCollection([(s.start, s.end) for s in report.shared], colors=SHARED, linewidths=2.2))
        for n, (p, s) in enumerate(zip(layout.pieces, shapes)):
            c, r = s.representative_point(), 0.25 * math.sqrt(s.area)
            a = p.at.motion.angle + (math.pi if p.at.mirrored else 0.0)
            ax.annotate('', (c.x + r * math.cos(a), c.y + r * math.sin(a)), (c.x, c.y), arrowprops=dict(arrowstyle='->', color='#555555', lw=0.8))
            if len(shapes) <= 300: ax.annotate(f'{n + 1}{" M" if p.at.mirrored else ""}', (c.x, c.y), fontsize=6, ha='center', va='top', clip_on=True)
        for v in report.violations: ax.plot(*v.point, 'x', color=WRONG, markersize=9, markeredgewidth=1.8)
        ax.set_aspect('equal'); ax.autoscale_view(); ax.margins(0.03); ax.tick_params(labelsize=6)
        m = profile.margins
        lines = [f'{profile.name}  ({profile.hash})', f'margins {m.left:g} {m.right:g} {m.bottom:g} {m.top:g}   gap {profile.gap:g}', '']
        lines += [f'{", ".join(str(n + 1) for n in v.pieces)}: {VIOLATIONS[v.code]} ({v.size:.3f}, limit {v.limit:g})' for v in report.violations[:MAX_NOTES]]
        if len(report.violations) > MAX_NOTES: lines.append(f'and {len(report.violations) - MAX_NOTES} more')
        if report.valid: lines.append('no violation')
        fig.text(0.01, 0.01, '\n'.join(lines), fontsize=7, va='bottom', parse_math=False)
        ax.legend(handles=[Patch(facecolor=PIECE, edgecolor='#222222', label='part'), Patch(facecolor=INSIDE, edgecolor='#222222', label='part in a hole'),
                           Line2D([], [], color=SHARED, lw=2.2, label='shared cutting line'), Line2D([], [], color=LIMIT, ls='--', label='parts may lie in here'),
                           Line2D([], [], color=WRONG, marker='x', ls='', label='violation')], fontsize=8, ncol=5, loc='lower center', bbox_to_anchor=(0.5, 1.0), frameon=False)
        fig.subplots_adjust(left=0.05, right=0.99, top=0.95, bottom=0.05 + 0.145 * len(lines) / size[1])
        fig.savefig(png, dpi=150)
    finally:
        plt.close(fig)
    return png
