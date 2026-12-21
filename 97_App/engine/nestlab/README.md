# nestlab | Nesting Lab

Nesting capabilities built and validated one at a time. Roadmap and records: `docs/nesting/`.

The package is isolated: nothing in the planner, the app server or the database imports it, and it imports none of
them. It needs only `ezdxf` and `matplotlib`, both already in `requirements.txt`.

| Capability | Module | State |
|---|---|---|
| G1 Geometry extraction | `nestlab.geometry` | done (`docs/nesting/g1_geometry_extraction.md`) |

## Use

```bash
cd 97_App/engine
python -m nestlab.geometry drawing.dxf --png check.png
```

```python
from nestlab.geometry import read_drawing
d = read_drawing('drawing.dxf')          # entities in mm; d.unsupported and d.warnings say what was not held
```

DWG files need LibreDWG's `dwg2dxf` on PATH, or its path in `NESTLAB_DWG2DXF`. DXF files need nothing.

## Tests

```bash
python -m unittest discover -s 97_App/engine/nestlab/tests
```

The synthetic tests write their own drawings. `test_g1_factory.py` reads private drawings and is skipped unless
`NESTLAB_FIXTURES` points at a folder of them; no drawing is kept in the repository.
