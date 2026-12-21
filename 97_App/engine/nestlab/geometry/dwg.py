"""DWG -> DXF through an external converter (LibreDWG `dwg2dxf`), and a cross-check of what the converter produced.

The converter is found in this order: the path given by the caller, the environment variable NESTLAB_DWG2DXF, then
`dwg2dxf` on PATH. Nothing is downloaded and nothing is guessed: without a converter a DWG cannot be read and the caller
gets ConverterMissing."""
from __future__ import annotations
import os
import shutil
import subprocess
from collections import Counter
from functools import lru_cache
from importlib import metadata

ENV = 'NESTLAB_DWG2DXF'
TIMEOUT_S = 300
CHECK_TOL = 1e-9                         # file units: the converter may not move a coordinate by more than this
# The numbers compared entity by entity, in this order. Points count as x, y.
_CHECKED = {'LINE': ('start', 'end'), 'CIRCLE': ('center', 'radius'), 'ARC': ('center', 'radius', 'start_angle', 'end_angle')}


class ConverterMissing(RuntimeError):
    pass


class ConversionFailed(RuntimeError):
    pass


def find_converter(explicit: str | None = None) -> str:
    for cand in (explicit, os.environ.get(ENV)):
        if cand:
            if os.path.isfile(cand) and os.access(cand, os.X_OK): return cand
            raise ConverterMissing(f'DWG converter not found or not executable: {cand}')
    found = shutil.which('dwg2dxf')
    if found: return found
    raise ConverterMissing(f'No DWG converter. Install LibreDWG (dwg2dxf) or set {ENV} to its path; DXF files need none.')


@lru_cache(maxsize=None)
def version(exe: str) -> str:
    try:
        out = subprocess.run([exe, '--version'], capture_output=True, text=True, timeout=30)
        return (out.stdout or out.stderr).strip().splitlines()[0]
    except (OSError, subprocess.SubprocessError, IndexError):
        return os.path.basename(exe)


def convert(dwg_path: str, out_dxf: str, converter: str | None = None) -> tuple[str, int]:
    """Write out_dxf from dwg_path. Returns (converter version, its exit code: not 0 means it complained)."""
    exe = find_converter(converter)
    try:
        run = subprocess.run([exe, '-y', '-o', out_dxf, dwg_path], capture_output=True, text=True, timeout=TIMEOUT_S)
    except subprocess.TimeoutExpired:
        raise ConversionFailed(f'{os.path.basename(exe)} did not finish in {TIMEOUT_S} s') from None
    if not os.path.isfile(out_dxf) or os.path.getsize(out_dxf) == 0:
        tail = (run.stderr or run.stdout).strip().splitlines()[-3:]
        raise ConversionFailed(f'{os.path.basename(exe)} wrote no DXF (exit {run.returncode}): {" | ".join(tail)}')
    return version(exe), run.returncode


# ---------------------------------------------------------------------- cross-check with a second DWG reader
def _flat(get, kind: str) -> tuple[float, ...]:
    out: list[float] = []
    for name in _CHECKED[kind]:
        v = get(name)
        out += [float(v)] if isinstance(v, (int, float)) else [float(v[0]), float(v[1])]
    return tuple(out)


def second_reading(dwg_path: str) -> tuple[str, dict[str, int], dict[str, tuple[float, ...]]] | None:
    """The model space read straight from the DWG by a second reader (the optional `ezdwg` package), or None when it
    is not installed: (reader name, entity counts by type, the checked numbers of every LINE / CIRCLE / ARC by handle)."""
    try:
        import ezdwg
    except ImportError:
        return None
    counts: Counter = Counter()
    numbers: dict[str, tuple[float, ...]] = {}
    for e in ezdwg.read(dwg_path).modelspace().query():
        counts[e.dxftype] += 1
        if e.dxftype in _CHECKED: numbers[f'{e.handle:X}'] = _flat(e.dxf.__getitem__, e.dxftype)
    return f'ezdwg {metadata.version("ezdwg")}', dict(counts), numbers


def count_diff(ours: dict[str, int], theirs: dict[str, int]) -> str:
    """'' when two entity-count tables agree, else the types that differ. Readers name the same thing differently:
    every kind of polyline is compared as POLYLINE and a grid reference as INSERT; attributes and polyline vertices
    belong to their owner and are not counted."""
    def fold(c):
        out: Counter = Counter()
        for kind, n in c.items():
            if kind in ('ATTRIB', 'SEQEND') or kind.startswith('VERTEX'): continue
            out['POLYLINE' if 'POLYLINE' in kind else 'INSERT' if kind == 'MINSERT' else kind] += n
        return out
    a, b = fold(ours), fold(theirs)
    return ', '.join(f'{k} {a.get(k, 0)} vs {b.get(k, 0)}' for k in sorted(set(a) | set(b)) if a.get(k, 0) != b.get(k, 0))


def cross_check(doc, dwg_path: str) -> tuple[str, str]:
    """Compare the converted document with a second DWG reader, before anything else touches it: entity counts per
    type, then every model-space LINE, CIRCLE and ARC matched by handle, number by number.
    Returns ('equal' | 'differs' | 'not_checked', the detail in words). The second reader is a check, never a blocker.
    Entities on a plane seen from below are counted but their numbers are not compared: the two readers are not known
    to describe such a plane the same way."""
    try:
        second = second_reading(dwg_path)
    except Exception as err:
        return 'not_checked', f'the second DWG reader failed: {err}'
    if second is None:
        return 'not_checked', 'no second DWG reader installed'
    name, counts, numbers = second
    msp = doc.modelspace()
    diff = count_diff(Counter(e.dxftype() for e in msp), counts)
    if diff: return 'differs', f'entity counts differ from {name}: {diff}'
    compared, unmatched, worst = 0, 0, 0.0
    for e in msp:
        kind = e.dxftype()
        if kind not in _CHECKED or e.dxf.extrusion.z < 0: continue
        ours, theirs = _flat(e.dxf.get, kind), numbers.get(e.dxf.handle)
        if theirs is None:
            unmatched += 1
            continue
        compared += 1
        gaps = [abs(a - b) for a, b in zip(ours, theirs)]
        if kind == 'ARC': gaps[3:] = [min(g % 360.0, 360.0 - g % 360.0) for g in gaps[3:]]     # the two angles: 360 is 0
        worst = max(worst, *gaps)
    if unmatched: return 'differs', f'{unmatched} entities have no match by handle in {name}'
    if worst > CHECK_TOL: return 'differs', f'coordinates differ from {name} by up to {worst:.3g}'
    return 'equal', f'entity counts and {compared} LINE / CIRCLE / ARC coordinates equal {name} within {CHECK_TOL:g}'
