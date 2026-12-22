"""Capability P6: the numbers of a run, each with one meaning.

    utilisation    net area of the parts / area of the sheets used; holes are waste unless a part lies in them
    offcut         the largest strip across the whole sheet that no part and no margin of a part reaches into, for each sheet
    material       area of the sheets used less their offcuts
    cut_length     length of all lines to cut, a shared line counted once, a line on the edge of the sheet not at all
    pierces        the fewest starts of the torch that cut all of it"""
from __future__ import annotations
from dataclasses import asdict, dataclass

from .job import Run
from .paths import cut_paths, strokes


@dataclass(frozen=True, slots=True)
class Metrics:
    sheets: int
    pieces: int
    missing: int
    sheet_area: float                    # mm2
    part_area: float                     # mm2, net
    offcut: float                        # mm2
    cut_length: float                    # mm
    drawn_length: float                  # mm: the contours as drawn, a shared line counted for both parts
    pierces: int
    in_holes: int                        # pieces that lie in the hole of another one

    @property
    def utilisation(self) -> float: return self.part_area / self.sheet_area if self.sheet_area else 0.0

    @property
    def material(self) -> float: return self.sheet_area - self.offcut

    @property
    def shared_length(self) -> float: return self.drawn_length - self.cut_length

    def row(self) -> dict: return {**asdict(self), 'utilisation': self.utilisation, 'material': self.material, 'shared_length': self.shared_length}


def metrics(run: Run) -> Metrics:
    net = lambda shape: shape.part.net_area if shape.part else shape.polygon.area
    area = {name: net(s) for name, s in run.job.shapes.items()}
    once = [cut_paths(r) for r in run.reports]
    return Metrics(len(run.reports), sum(len(r.layout.pieces) for r in run.reports), sum(max(n, 0) for n in run.missing.values()), len(run.reports) * run.job.sheet.length * run.job.sheet.width,
                   sum(area[p.shape.name] for r in run.reports for p in r.layout.pieces), sum(_offcut(r) for r in run.reports), sum(p.length for ps in once for p in ps),
                   sum(p.length for r in run.reports for p in cut_paths(r, False)), sum(map(strokes, once)), sum(h is not None for r in run.reports for h in r.hosts))


def _offcut(report) -> float:
    """The strip begins a gap away from the parts, and at a zone; it runs to the edge of the sheet."""
    s, gap = report.layout.sheet, report.profile.gap
    boxes = [p.polygon.bounds for p in report.layout.pieces] + [z.bounds for z in s.zones]
    if not boxes: return s.length * s.width
    x1, y1, x2, y2 = (f(b[i] for b in boxes) for i, f in enumerate((min, min, max, max)))
    return max(0.0, *(w * across for w, across in ((x1 - gap, s.width), (s.length - x2 - gap, s.width), (y1 - gap, s.length), (s.width - y2 - gap, s.length))))
