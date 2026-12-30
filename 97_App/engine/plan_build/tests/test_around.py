# The outline a drawn part is nested by (nest_sparrow.around): simpler, and it holds the whole drawing, so two parts laid edge to edge
# by it never enter each other in the cutting file. `simplify` cuts into round corners.
import math, os, sys
from shapely.geometry import Point, Polygon
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'plan'))
import nest_sparrow as N


def arc(x, y, r, a, b, n=12): return [(x + r * math.cos(math.radians(a + (b - a) * i / n)), y + r * math.sin(math.radians(a + (b - a) * i / n))) for i in range(n + 1)]


ROUND = arc(5, 5, 5, 180, 270) + arc(395, 5, 5, 270, 360) + arc(395, 95, 5, 0, 90) + arc(5, 95, 5, 90, 180)
NOTCHED = [(0, 0), (150, 0)] + arc(200, 0, 50, 180, 0, 40) + [(400, 0), (400, 100), (0, 100)]
DISC = arc(0, 0, 60, 0, 360, 90)[:-1]


def test_holds_the_drawing():
    for pts in (ROUND, ROUND[::-1], NOTCHED, DISC):
        p, a = Polygon(pts), N.around(pts)
        assert p.difference(a).area <= N.PLACE_TOL and max(Point(c).distance(p) for c in a.exterior.coords) <= 0.2 + 1e-9
        assert all(abs(x - y) < 1e-9 for x, y in zip(a.bounds, p.bounds)) and len(a.exterior.coords) < len(pts) * 0.7
    assert Polygon(ROUND).difference(Polygon(ROUND).simplify(0.2)).area > N.OVERLAP_TOL          # what it is for


def test_a_plain_shape_stays():
    for pts in ([(0, 0), (9, 0), (9, 4), (0, 4)], [(0, 0), (9, 0), (3, 7)]): assert N.around(pts).equals(Polygon(pts))


def test_only_a_drawn_part_is_nested_by_it():
    assert N.make_part('a', ROUND).poly.equals(N.make_part('a', ROUND, whole=False).poly) and N.make_part('a', ROUND, whole=True).poly.area > Polygon(ROUND).area > N.make_part('a', ROUND).poly.area
