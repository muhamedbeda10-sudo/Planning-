"""The programs really cut, as layouts: each nested piece of a CypNest file, read with the reader of the pattern library
and passed through G1 to G3 like any drawing. Test help only: the package itself does not read these files."""
import os
import sys
import xml.etree.ElementTree as ET
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(os.path.dirname(HERE)))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, *['..'] * 3, 'tools', 'nest_patterns'))

from nestlab.geometry import Circle, Line, Polyline, Spline, connect, recognise            # noqa: E402
from test_g2_topology import drawing                                   # noqa: E402
from nestlab.rules import Layout, Piece, Placement, Shape, Sheet       # noqa: E402
from nsds import Nsds                                                  # noqa: E402


def entities(g):
    if g[0] == 'C': return [Circle((g[1], g[2]), g[3])]
    if g[0] == 'P': return [Polyline(tuple(g[2]), bool(g[1]))]
    if g[0] == 'L': return [Line(*map(tuple, g[1]))]
    if g[0] == 'B': return [Spline(3, tuple(tuple(p) for p in s), (0.0,) * 4 + (1.0,) * 4) for s in g[1]]
    raise ValueError(f'a contour that is not read: {g[1]}')


def programs(path):
    """(name, times cut, layout) of every sheet; the pieces as they lie on it, so every placement is the zero one."""
    n = Nsds(path)
    with zipfile.ZipFile(path) as z:
        for r in n.results:
            pieces = []
            for k, s in enumerate(ET.fromstring(z.read(f"Nest2D/Results/{r['index']}/content.xml")).find('Shapes').findall('Shape')):
                if s.get('Class') != 'NestedPart': continue
                drawn = [e for q in s.find('Shapes').findall('Shape') for e in entities(n.geom(q.get('Handle'))[0])]
                parts = recognise(connect(drawing(*drawn)), min_part_area=0.0, frames='off').parts
                pieces += [Piece(f'{k}.{i}', Shape.of(s.get('PartHandle'), p), Placement(0.0, 0.0)) for i, p in enumerate(parts)]
            yield f"{os.path.basename(path)} {r['index']}", r['plan'], Layout(Sheet(r['sx'], r['sy']), pieces)
