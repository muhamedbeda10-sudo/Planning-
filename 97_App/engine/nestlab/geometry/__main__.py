"""Read one drawing and print what was found.

    cd 97_App/engine
    python -m nestlab.geometry drawing.dxf [--png out.png] [--json] [--write-dxf copy.dxf] [--unit mm] [--dwg2dxf PATH]
    python -m nestlab.geometry drawing.dxf --contours [--snap 0.01] [--png out.png] [--json]"""
from __future__ import annotations
import argparse
import json
import sys

from . import dwg
from .reader import UNIT_FACTOR, DrawingError, read_drawing
from .topology import CODES, SNAP_TOL, connect
from .writer import write_dxf


def summary(d) -> dict:
    return {'source': d.source, 'sha256': d.sha256, 'format': d.source_format, 'dxf_version': d.dxf_version,
            'reader': d.reader, 'unit': d.unit, 'unit_stated': d.unit_stated, 'unit_factor_to_mm': d.unit_factor,
            'dwg_check': f'{d.dwg_check}: {d.dwg_check_detail}' if d.dwg_check else '',
            'source_counts': d.source_counts, 'parsed_counts': d.counts(), 'bbox_mm': d.bbox(),
            'unsupported': d.unsupported_counts(), 'layers': sorted({e.meta.layer for e in d.entities}),
            'warnings': [f'{n.code}: {n.text}' for n in d.warnings]}


def contours(t) -> dict:
    drawing = t.drawing
    return {'source': drawing.source, 'sha256': drawing.sha256, 'snap_tol_mm': t.snap_tol, 'widest_join_mm': t.largest_snap, 'clean': t.clean,
            'closed_contours': len(t.loops), 'open_chains': len(t.chains), 'branching_groups': len(t.networks),
            'set_aside': len(t.set_aside), 'not_read': len(t.not_read), 'issue_counts': t.issue_counts(),
            'unsupported': drawing.unsupported_counts(), 'warnings': [f'{n.code}: {n.text}' for n in drawing.warnings],
            'issues': [{'code': i.code, 'meaning': CODES[i.code], 'x': i.point[0], 'y': i.point[1], 'size_mm': i.size, 'blocks': i.blocks,
                        'handles': [drawing.entities[k].meta.handle for k in i.entities]} for i in t.issues]}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog='python -m nestlab.geometry', description='Read a DXF or DWG drawing; with --contours connect it')
    ap.add_argument('file')
    ap.add_argument('--unit', default='mm', choices=sorted(UNIT_FACTOR), help='unit when the file names none')
    ap.add_argument('--dwg2dxf', help=f'DWG converter (else ${dwg.ENV}, else dwg2dxf on PATH)')
    ap.add_argument('--png', help='write the visual check: source next to parsed entities')
    ap.add_argument('--write-dxf', help='write the parsed entities back as DXF')
    ap.add_argument('--contours', action='store_true', help='connect the entities into contours and report what does not close')
    ap.add_argument('--snap', type=float, default=SNAP_TOL, help='with --contours: ends this close (mm) are the same point')
    ap.add_argument('--json', action='store_true')
    a = ap.parse_args(argv)
    try:
        d = read_drawing(a.file, a.unit, a.dwg2dxf)
        t = connect(d, a.snap) if a.contours else None
    except (DrawingError, dwg.ConverterMissing, dwg.ConversionFailed, OSError, ValueError) as err:
        print(f'ERROR: {err}', file=sys.stderr)
        return 2
    s = contours(t) if t else summary(d)
    if a.json:
        print(json.dumps(s, indent=1))
    else:
        issues = s.pop('issues', [])
        for k, v in s.items(): print(f'{k:18} {v}')
        for i in issues: print(f"  {i['code']:18} x {i['x']:.3f}  y {i['y']:.3f}  size {i['size_mm']:.4g} mm  {i['meaning']}  {i['handles']}")
    if a.write_dxf: write_dxf(d, a.write_dxf)
    if a.png:
        from .render import render, render_topology
        try:
            if t: render_topology(t, a.png)
            else: render(d, a.png, a.file, a.dwg2dxf)
        except Exception as err:                                    # the report above stands; only the picture failed
            print(f'ERROR: picture not written: {err}', file=sys.stderr)
            return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
