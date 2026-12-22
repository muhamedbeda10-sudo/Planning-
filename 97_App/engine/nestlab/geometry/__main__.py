"""Read one drawing and print what was found.

    cd 97_App/engine
    python -m nestlab.geometry drawing.dxf [--png out.png] [--json] [--write-dxf copy.dxf] [--unit mm] [--dwg2dxf PATH]
    python -m nestlab.geometry drawing.dxf --contours [--snap 0.01] [--png out.png] [--json]
    python -m nestlab.geometry drawing.dxf --parts [--frames auto|off|all] [--min-area 100] [--mark-linetypes DASHED,CENTER] [--png out.png] [--json]"""
from __future__ import annotations
import argparse
import json
import sys

from . import dwg
from .parts import FINDINGS, FRAMES, MIN_PART_AREA, recognise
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


def parts(r) -> dict:
    drawing = r.topology.drawing
    return {'source': drawing.source, 'sha256': drawing.sha256, 'certain': r.certain, 'outlines_drawn': len(r.parts), 'outlines_certain': sum(p.certain for p in r.parts),
            'holes': sum(len(p.holes) for p in r.parts), 'frames': len(r.frames), 'too_small': len(r.small), 'not_a_contour': len(r.marks),
            'not_read': len(r.topology.not_read), 'finding_counts': r.finding_counts(),
            'parts': [{'number': n, 'x': p.outline.bbox[0], 'y': p.outline.bbox[1], 'width_mm': p.outline.bbox[2] - p.outline.bbox[0],
                       'height_mm': p.outline.bbox[3] - p.outline.bbox[1], 'holes': len(p.holes), 'islands': len(p.islands),
                       'net_area_mm2': p.net_area, 'findings': list(p.findings)} for n, p in enumerate(r.parts, 1)],
            'findings': [{'code': f.code, 'meaning': FINDINGS[f.code], 'x': f.point[0], 'y': f.point[1], 'size_mm': f.size,
                          'part': None if f.part is None else f.part + 1} for f in r.findings]}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog='python -m nestlab.geometry', description='Read a DXF or DWG drawing; --contours connects it, --parts finds parts and holes')
    ap.add_argument('file')
    ap.add_argument('--unit', default='mm', choices=sorted(UNIT_FACTOR), help='unit when the file names none')
    ap.add_argument('--dwg2dxf', help=f'DWG converter (else ${dwg.ENV}, else dwg2dxf on PATH)')
    ap.add_argument('--png', help='write the visual check: source next to parsed entities')
    ap.add_argument('--write-dxf', help='write the parsed entities back as DXF')
    what = ap.add_mutually_exclusive_group()
    what.add_argument('--contours', action='store_true', help='connect the entities into contours and report what does not close')
    what.add_argument('--parts', action='store_true', help='find parts, holes, islands and marks, and report every guess')
    ap.add_argument('--frames', choices=FRAMES, default='auto', help='with --parts: auto = labelled tables, all = also every outer rectangle, for files with a sheet outline')
    ap.add_argument('--min-area', type=float, default=MIN_PART_AREA, help='with --parts: a smaller outline standing alone (mm2) is not a part')
    ap.add_argument('--mark-linetypes', help='with --parts: linetypes that suggest a mark, separated by commas (default: all but CONTINUOUS)')
    ap.add_argument('--snap', type=float, default=SNAP_TOL, help='with --contours or --parts: ends this close (mm) are the same point')
    ap.add_argument('--json', action='store_true')
    a = ap.parse_args(argv)
    try:
        d = read_drawing(a.file, a.unit, a.dwg2dxf)
        t = connect(d, a.snap) if a.contours or a.parts else None
        marks = frozenset(n.strip() for n in a.mark_linetypes.split(',') if n.strip()) if a.mark_linetypes is not None else None
        r = recognise(t, a.min_area, marks, a.frames) if a.parts else None
    except (DrawingError, dwg.ConverterMissing, dwg.ConversionFailed, OSError, ValueError) as err:
        print(f'ERROR: {err}', file=sys.stderr)
        return 2
    s = parts(r) if r else contours(t) if t else summary(d)
    if a.json:
        print(json.dumps(s, indent=1))
    else:
        issues, found, listed = (s.pop(k, []) for k in ('issues', 'findings', 'parts'))
        for k, v in s.items(): print(f'{k:18} {v}')
        for i in issues: print(f"  {i['code']:18} x {i['x']:.3f}  y {i['y']:.3f}  size {i['size_mm']:.4g} mm  {i['meaning']}  {i['handles']}")
        for p in listed: print(f"  part {p['number']:<4} {p['width_mm']:9.2f} x {p['height_mm']:9.2f} mm  holes {p['holes']:<4} net {p['net_area_mm2']:12.1f} mm2  {', '.join(p['findings'])}")
        for f in found: print(f"  {f['code']:18} x {f['x']:.3f}  y {f['y']:.3f}  size {f['size_mm']:.4g} mm  part {f['part'] or '-'}  {f['meaning']}")
    if a.write_dxf: write_dxf(d, a.write_dxf)
    if a.png:
        from .render import render, render_parts, render_topology
        try:
            if r: render_parts(r, a.png)
            elif t: render_topology(t, a.png)
            else: render(d, a.png, a.file, a.dwg2dxf)
        except Exception as err:                                    # the report above stands; only the picture failed
            print(f'ERROR: picture not written: {err}', file=sys.stderr)
            return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
