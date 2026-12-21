"""DWG -> DXF through an external converter (LibreDWG `dwg2dxf`), and a cross-check of what the converter produced.

The converter is found in this order: the path given by the caller, the environment variable NESTLAB_DWG2DXF, then
`dwg2dxf` on PATH. Nothing is downloaded and nothing is guessed: without a converter a DWG cannot be read and the caller
gets ConverterMissing."""
from __future__ import annotations
import os
import shutil
import subprocess
from collections import Counter
from importlib import metadata

ENV = 'NESTLAB_DWG2DXF'
TIMEOUT_S = 300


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


def version(exe: str) -> str:
    try:
        out = subprocess.run([exe, '--version'], capture_output=True, text=True, timeout=30)
        return (out.stdout or out.stderr).strip().splitlines()[0]
    except (OSError, subprocess.SubprocessError, IndexError):
        return os.path.basename(exe)


def convert(dwg_path: str, out_dxf: str, converter: str | None = None) -> tuple[str, list[str]]:
    """Write out_dxf from dwg_path. Returns (converter version, warnings)."""
    exe = find_converter(converter)
    try:
        run = subprocess.run([exe, '-y', '-o', out_dxf, dwg_path], capture_output=True, text=True, timeout=TIMEOUT_S)
    except subprocess.TimeoutExpired:
        raise ConversionFailed(f'{os.path.basename(exe)} did not finish in {TIMEOUT_S} s') from None
    if not os.path.isfile(out_dxf) or os.path.getsize(out_dxf) == 0:
        tail = (run.stderr or run.stdout).strip().splitlines()[-3:]
        raise ConversionFailed(f'{os.path.basename(exe)} wrote no DXF (exit {run.returncode}): {" | ".join(tail)}')
    warnings = [f'DWG converter exit code {run.returncode}'] if run.returncode else []
    return version(exe), warnings


def second_reading(dwg_path: str) -> tuple[str, dict[str, int], dict[str, tuple[float, ...]]] | None:
    """The model space read straight from the DWG by a second reader (the optional `ezdwg` package), or None when it
    is not installed: (reader name, entity counts by type, numbers of every LINE / CIRCLE / ARC by handle).
    Used to check the converter, never to read geometry."""
    try:
        import ezdwg
    except ImportError:
        return None
    counts: Counter = Counter()
    numbers: dict[str, tuple[float, ...]] = {}
    for e in ezdwg.read(dwg_path).modelspace().query():
        counts[e.dxftype] += 1
        d = e.dxf
        if e.dxftype == 'LINE': numbers[f'{e.handle:X}'] = (*d['start'][:2], *d['end'][:2])
        elif e.dxftype == 'CIRCLE': numbers[f'{e.handle:X}'] = (*d['center'][:2], d['radius'])
        elif e.dxftype == 'ARC': numbers[f'{e.handle:X}'] = (*d['center'][:2], d['radius'], d['start_angle'], d['end_angle'])
    return f'ezdwg {metadata.version("ezdwg")}', dict(sorted(counts.items())), numbers
