"""Read one drawing and print what was found.

    cd 97_App/engine
    python -m nestlab.geometry drawing.dxf [--png out.png] [--json] [--write-dxf copy.dxf] [--unit mm] [--dwg2dxf PATH]"""
from __future__ import annotations
import argparse
import json
import sys

from . import dwg
from .reader import UNIT_FACTOR, DrawingError, read_drawing
from .writer import write_dxf


def summary(d) -> dict:
    return {'source': d.source, 'sha256': d.sha256, 'format': d.source_format, 'dxf_version': d.dxf_version,
            'reader': d.reader, 'unit': d.unit, 'unit_stated': d.unit_stated, 'unit_factor_to_mm': d.unit_factor,
            'dwg_check': f'{d.dwg_check}: {d.dwg_check_detail}' if d.dwg_check else '',
            'source_counts': d.source_counts, 'parsed_counts': d.counts(), 'bbox_mm': d.bbox(),
            'unsupported': d.unsupported_counts(), 'layers': sorted({e.meta.layer for e in d.entities}),
            'warnings': [f'{n.code}: {n.text}' for n in d.warnings]}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog='python -m nestlab.geometry', description='G1: read a DXF or DWG drawing')
    ap.add_argument('file')
    ap.add_argument('--unit', default='mm', choices=sorted(UNIT_FACTOR), help='unit when the file names none')
    ap.add_argument('--dwg2dxf', help=f'DWG converter (else ${dwg.ENV}, else dwg2dxf on PATH)')
    ap.add_argument('--png', help='write the visual check: source next to parsed entities')
    ap.add_argument('--write-dxf', help='write the parsed entities back as DXF')
    ap.add_argument('--json', action='store_true')
    a = ap.parse_args(argv)
    try:
        d = read_drawing(a.file, a.unit, a.dwg2dxf)
    except (DrawingError, dwg.ConverterMissing, dwg.ConversionFailed, OSError) as err:
        print(f'ERROR: {err}', file=sys.stderr)
        return 2
    s = summary(d)
    if a.json:
        print(json.dumps(s, indent=1))
    else:
        for k, v in s.items(): print(f'{k:18} {v}')
    if a.write_dxf: write_dxf(d, a.write_dxf)
    if a.png:
        from .render import render
        try:
            render(d, a.png, a.file, a.dwg2dxf)
        except Exception as err:                                    # the report above stands; only the picture failed
            print(f'ERROR: picture not written: {err}', file=sys.stderr)
            return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
