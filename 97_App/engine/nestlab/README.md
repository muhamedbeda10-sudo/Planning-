# nestlab | Nesting Lab

Nesting capabilities built and validated one at a time. Roadmap and records: `docs/nesting/`.

The package is isolated: nothing in the planner, the app server or the database imports it, and it imports none of
them. It needs only `ezdxf`, `numpy`, `shapely` and `matplotlib`, all already in `requirements.txt`.

| Capability | Module | State |
|---|---|---|
| G1 Geometry extraction | `nestlab.geometry` | done (`docs/nesting/g1_geometry_extraction.md`) |
| G2 Topology: contours and defects | `nestlab.geometry` (`connect`) | done (`docs/nesting/g2_topology.md`) |

## Use

```bash
cd 97_App/engine
python -m nestlab.geometry drawing.dxf --png check.png
python -m nestlab.geometry drawing.dxf --contours --png contours.png
```

```python
from nestlab.geometry import connect, read_drawing
d = read_drawing('drawing.dxf')          # entities in mm; d.unsupported and d.warnings say what was not held
t = connect(d)                           # t.loops, t.chains, t.networks, t.set_aside; t.issues says what does not close
```

DWG files need LibreDWG's `dwg2dxf` on PATH, or its path in `NESTLAB_DWG2DXF`. DXF files need nothing.

## Tests

```bash
python -m unittest discover -s 97_App/engine/nestlab/tests
```

The synthetic tests write their own drawings. `test_g1_factory.py` and `test_g2_factory.py` read private drawings and are
skipped unless `NESTLAB_FIXTURES` points at a folder of them; no drawing is kept in the repository.
