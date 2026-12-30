"""Read one drawing and print what was found.

    cd 97_App/engine
    python -m nestlab.geometry drawing.dxf [--png out.png] [--json] [--write-dxf copy.dxf] [--unit mm] [--dwg2dxf PATH]
    python -m nestlab.geometry drawing.dxf --contours [--snap 0.01] [--png out.png] [--json]
    python -m nestlab.geometry drawing.dxf --parts [--frames auto|off|all] [--min-area 100] [--mark-linetypes DASHED,CENTER] [--png out.png] [--json]
    python -m nestlab.geometry drawing.dxf --measures [--min-material MM] [--min-opening MM] [options of --parts] [--png out.png] [--json]
    python -m nestlab.geometry drawing.dxf --measures --html check.html      (the same result as a page to look through)
    python -m nestlab.geometry drawing.dxf --same [other.dxf ...] [--match-tol 0.05] [--near 2] [--png out.png] [--json]
    python -m nestlab.geometry drawing.dxf --groups [--set 33=4mm --accept 9 --confirm NAME] [--save-list parts.json] [--png out.png] [--json]
    python -m nestlab.geometry drawing.dwg --project project.json      (a project's combined drawing, as the page Projects reads it)"""
from __future__ import annotations
import argparse
import json
import sys

from . import dwg
from .grouping import OPEN, Stock, confirm, disagree, draft, propose, save_list, settle
from .identity import DIFFERENCES, MATCH_TOL, NEAR, identify
from .measures import DEFECTS, WARNINGS, measure
from .parts import FINDINGS, FRAMES, MIN_PART_AREA, recognise
from .project import as_data, read_project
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
            'parts': [{'number': n, 'x': x1, 'y': y1, 'width_mm': x2 - x1, 'height_mm': y2 - y1, 'holes': len(p.holes), 'islands': len(p.islands),
                       'net_area_mm2': p.net_area, 'findings': list(p.findings)} for n, p in enumerate(r.parts, 1) for x1, y1, x2, y2 in [p.outline.bbox]],
            'findings': [{'code': f.code, 'meaning': FINDINGS[f.code], 'x': f.point[0], 'y': f.point[1], 'size_mm': f.size,
                          'part': None if f.part is None else f.part + 1} for f in r.findings]}


def measures(s) -> dict:
    r, drawing = s.recognition, s.recognition.topology.drawing
    place = lambda p: p and {'size_mm': p.size, 'x1': p.a[0], 'y1': p.a[1], 'x2': p.b[0], 'y2': p.b[1]}
    listed = []
    for n, c in enumerate(s.parts, 1):
        m, row = c.measures, {'number': n, 'valid': c.valid, 'certain': c.part.certain, 'findings': list(c.part.findings)}
        if m: row |= {'length_mm': m.box.length, 'width_mm': m.box.width, 'angle_deg': m.box.angle, 'x_size_mm': m.width, 'y_size_mm': m.height,
                      'outer_area_mm2': m.outer_area, 'net_area_mm2': m.net_area, 'perimeter_mm': m.perimeter, 'holes': m.holes, 'holes_length_mm': m.holes_length,
                      'islands_length_mm': m.islands_length, 'cut_length_mm': m.cut_length, 'narrowest_material': place(m.material), 'narrowest_opening': place(m.opening)}
        listed.append(row)
    return {'source': drawing.source, 'sha256': drawing.sha256, 'outlines_drawn': len(s.parts), 'valid': sum(c.valid for c in s.parts), 'certain': sum(p.certain for p in r.parts),
            'not_read': len(r.topology.not_read), **{f'{k}_mm': v for k, v in s.limits.items()}, 'counts': s.counts(), 'measures': listed,
            'findings': [{'code': f.code, 'meaning': (DEFECTS | WARNINGS)[f.code], 'x': f.point[0], 'y': f.point[1], 'size_mm': f.size, 'part': f.part + 1}
                         for c in s.parts for f in c.defects + c.warnings]}


def _measure_line(m: dict) -> str:
    if not m['valid']: return f"  part {m['number']:<4} NOT VALID: no numbers"
    size = lambda p: f"{p['size_mm']:.2f}" if p else '-'
    return (f"  part {m['number']:<4} {m['length_mm']:9.2f} x {m['width_mm']:9.2f} mm  net {m['net_area_mm2']:12.1f} mm2  holes {m['holes']:<4} cut {m['cut_length_mm']:9.1f} mm  "
            f"narrowest material {size(m['narrowest_material'])} opening {size(m['narrowest_opening'])}{'' if m['certain'] else '  look at: ' + ', '.join(m['findings'])}")


def identity(found) -> dict:
    sources = [s.recognition.topology.drawing for s in found.sheets]
    name = lambda r: {'source': sources[r.sheet].source, 'part': r.part + 1}
    rows = []
    for n, k in enumerate(found.kinds, 1):
        box = found.sheets[k.members[0].sheet].parts[k.members[0].part].measures.box
        rows.append({'kind': n, 'length_mm': box.length, 'width_mm': box.width, 'symmetric': k.symmetric, 'other_hand': None if k.twin is None else k.twin + 1,
                     'drawn': [name(r) for r in k.members]})
    lists = [propose(s) for s in found.sheets]
    return {'sources': [d.source for d in sources], 'match_tol_mm': found.tol, 'near_mm': found.near_limit, 'outlines': sum(len(k.members) for k in found.kinds),
            'different_parts': len(found.kinds), 'pairs_of_hands': sum(k.twin is not None for k in found.kinds) // 2, 'nearly_the_same': len(found.near),
            'several_stocks': [{'kind': n + 1, 'drawn_under': [name(r) | {'stock': str(s)} for r, s in said.items()]} for n, said in disagree(found, lists)],
            'settled': [{'use': name(x.use), 'stock': str(x.stock) if x.stock else None, 'complete': [r.part + 1 for r in x.complete], 'how': x.how}
                        for x in settle(found, lists)] if len(sources) > 1 else [],
            'not_compared': [name(r) for r in found.not_compared], 'kinds': rows,
            'near': [{'a': name(x.a), 'b': name(x.b), 'b_flipped': x.mirrored,
                      'differences': [{'code': d.code, 'meaning': DIFFERENCES[d.code], 'x': d.point[0], 'y': d.point[1], 'size_mm': d.size} for d in x.differences]} for x in found.near]}


def _print_identity(s: dict):
    where = lambda r: f"{r['source']} #{r['part']}"
    kinds, near, several = s.pop('kinds'), s.pop('near'), s.pop('several_stocks')
    settled = s.pop('settled')
    for k, v in s.items(): print(f'{k:18} {v}')
    for k in kinds:
        hand = 'symmetric' if k['symmetric'] else f"other hand of {k['other_hand']}" if k['other_hand'] else 'one hand only'
        print(f"  kind {k['kind']:<4} {k['length_mm']:9.2f} x {k['width_mm']:9.2f} mm  drawn {len(k['drawn'])}  {hand:18} {', '.join(map(where, k['drawn']))}")
    for k in several: print(f"  kind {k['kind']} is drawn under several stocks: " + ', '.join(f"{where(r)} {r['stock']}" for r in k['drawn_under']))
    for x in near:
        print(f"  nearly the same: {where(x['a'])} and {where(x['b'])}{' flipped' if x['b_flipped'] else ''}")
        for d in x['differences']: print(f"      {d['size_mm']:.3f} mm at x {d['x']:.2f} y {d['y']:.2f}  {d['meaning']}")
    if settled: _print_settled(settled)


def _print_settled(settled: list[dict]):
    print('  to cut from, if the first file is the complete drawing (where they differ, the drawing per thickness is right):')
    for how in ('same', 'replaced', 'only_complete', 'only_thickness'):
        rows = [x for x in settled if x['how'] == how]
        print(f"    {how:15} {len(rows)}")
        for x in rows if how != 'same' else []: print(f"        {x['use']['source']} #{x['use']['part']}  {x['stock'] or 'no stock'}" + (f"  instead of #{', '.join(map(str, x['complete']))}" if how == 'replaced' else ''))


def _numbers(text: str) -> set[int]: return {int(n) for n in text.split(',') if n.strip()}


def _groups(a, marks) -> int:
    try:
        sheet = measure(recognise(connect(read_drawing(a.file, a.unit, a.dwg2dxf), a.snap), a.min_area, marks, a.frames))
        g = propose(sheet)
        listed = draft(g)
        if a.confirm is not None:
            changes = {n: stock for item in a.set for numbers, _, stock in [item.partition('=')] for n in _numbers(numbers)}
            listed = confirm(listed, sheet, a.confirm, changes, _numbers(a.accept))
        if a.save_list: save_list(listed, a.save_list)
    except (DrawingError, dwg.ConverterMissing, dwg.ConversionFailed, OSError, ValueError) as err:
        print(f'ERROR: {err}', file=sys.stderr)
        return 2
    if a.json: print(json.dumps(listed, indent=1))
    else:
        print(f"{listed['source']}  {listed['status']}{' by ' + listed['confirmed_by'] if listed['confirmed_by'] else ''}  headings {listed['headings']}  other texts {listed['other_texts']}")
        for r in listed['parts']:
            stock = str(Stock(r['thickness_mm'], r['material']))
            print(f"  part {r['part']:<4} {stock:12} {r['basis']:10} {', '.join(OPEN[c] for c in r['open'])}")
    if a.png:
        from .render import render_groups
        try: render_groups(g, a.png, listed)
        except Exception as err:                                    # the report above stands; only the picture failed
            print(f'ERROR: picture not written: {err}', file=sys.stderr)
            return 1
    return 0


def _same(a, marks) -> int:
    try:
        found = identify([measure(recognise(connect(read_drawing(f, a.unit, a.dwg2dxf), a.snap), a.min_area, marks, a.frames)) for f in (a.file, *a.same)], a.match_tol, a.near)
    except (DrawingError, dwg.ConverterMissing, dwg.ConversionFailed, OSError, ValueError) as err:
        print(f'ERROR: {err}', file=sys.stderr)
        return 2
    if a.json: print(json.dumps(identity(found), indent=1))
    else: _print_identity(identity(found))
    if a.png:
        from .render import render_identity
        try: render_identity(found, a.png)
        except Exception as err:                                    # the report above stands; only the picture failed
            print(f'ERROR: picture not written: {err}', file=sys.stderr)
            return 1
    return 0


def _project(a) -> int:
    try: found = as_data(read_project(read_drawing(a.file, a.unit, a.dwg2dxf)))
    except (DrawingError, dwg.ConverterMissing, dwg.ConversionFailed, OSError, ValueError) as err:
        print(f'ERROR: {type(err).__name__}: {err}', file=sys.stderr)
        return 2
    with open(a.project, 'w', encoding='utf-8') as f: json.dump(found, f, ensure_ascii=False)
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog='python -m nestlab.geometry', description='Read a DXF or DWG drawing; --contours connects it, --parts finds parts and holes, --measures checks and measures them')
    ap.add_argument('file')
    ap.add_argument('--unit', default='mm', choices=sorted(UNIT_FACTOR), help='unit when the file names none')
    ap.add_argument('--dwg2dxf', help=f'DWG converter (else ${dwg.ENV}, else dwg2dxf on PATH)')
    ap.add_argument('--png', help='write the visual check: source next to parsed entities')
    ap.add_argument('--html', help='with --measures: write one page to look through the drawing and everything found in it')
    ap.add_argument('--write-dxf', help='write the parsed entities back as DXF')
    what = ap.add_mutually_exclusive_group()
    what.add_argument('--contours', action='store_true', help='connect the entities into contours and report what does not close')
    what.add_argument('--parts', action='store_true', help='find parts, holes, islands and marks, and report every guess')
    what.add_argument('--measures', action='store_true', help='check every part and give its sizes, areas, cut length and narrowest places')
    what.add_argument('--same', nargs='*', metavar='OTHER', help='say which outlines are the same part, here and in the other drawings, and which only look the same')
    what.add_argument('--groups', action='store_true', help='propose the material and thickness of every outline, from the headings of the drawing')
    what.add_argument('--project', metavar='JSON', help='read a combined drawing of a whole model: its parts by thickness, what does not close, what was left out')
    ap.add_argument('--save-list', help='with --groups: write the part list as JSON; it is a draft unless --confirm is given')
    ap.add_argument('--confirm', metavar='NAME', help='with --groups: put a name under the list; refused while anything is open')
    ap.add_argument('--set', action='append', default=[], metavar='NUMBERS=STOCK', help='with --confirm: e.g. 8,22=2mm')
    ap.add_argument('--accept', default='', metavar='NUMBERS', help='with --confirm: the proposal is right although something was open')
    ap.add_argument('--match-tol', type=float, default=MATCH_TOL, help='with --same: contours this close (mm) are the same')
    ap.add_argument('--near', type=float, default=NEAR, help='with --same: list parts whose outlines agree within this (mm)')
    ap.add_argument('--min-material', type=float, help='with --measures: warn where the material is narrower (mm); no limit unless given')
    ap.add_argument('--min-opening', type=float, help='with --measures: warn where a hole, slot or notch is narrower (mm); no limit unless given')
    ap.add_argument('--frames', choices=FRAMES, default='auto', help='with --parts or --measures: auto = labelled tables, all = also every outer rectangle, for files with a sheet outline')
    ap.add_argument('--min-area', type=float, default=MIN_PART_AREA, help='with --parts or --measures: a smaller outline standing alone (mm2) is not a part')
    ap.add_argument('--mark-linetypes', help='with --parts or --measures: linetypes that suggest a mark, separated by commas (default: all but CONTINUOUS)')
    ap.add_argument('--snap', type=float, default=SNAP_TOL, help='with --contours, --parts or --measures: ends this close (mm) are the same point')
    ap.add_argument('--json', action='store_true')
    a = ap.parse_args(argv)
    if not a.measures and (a.min_material, a.min_opening) != (None, None): ap.error('--min-material and --min-opening need --measures')
    if a.html and not a.measures: ap.error('--html needs --measures')
    marks = frozenset(n.strip() for n in a.mark_linetypes.split(',') if n.strip()) if a.mark_linetypes is not None else None
    if a.confirm is None and (a.set or a.accept): ap.error('--set and --accept need --confirm')
    if a.same is not None: return _same(a, marks)
    if a.groups: return _groups(a, marks)
    if a.project: return _project(a)
    try:
        d = read_drawing(a.file, a.unit, a.dwg2dxf)
        t = connect(d, a.snap) if a.contours or a.parts or a.measures else None
        r = recognise(t, a.min_area, marks, a.frames) if a.parts or a.measures else None
        m = measure(r, a.min_material, a.min_opening) if a.measures else None
    except (DrawingError, dwg.ConverterMissing, dwg.ConversionFailed, OSError, ValueError) as err:
        print(f'ERROR: {err}', file=sys.stderr)
        return 2
    s = measures(m) if m else parts(r) if r else contours(t) if t else summary(d)
    if a.json:
        print(json.dumps(s, indent=1))
    else:
        issues, found, listed, measured = (s.pop(k, []) for k in ('issues', 'findings', 'parts', 'measures'))
        for k, v in s.items(): print(f'{k:18} {v}')
        for i in issues: print(f"  {i['code']:18} x {i['x']:.3f}  y {i['y']:.3f}  size {i['size_mm']:.4g} mm  {i['meaning']}  {i['handles']}")
        for p in listed: print(f"  part {p['number']:<4} {p['width_mm']:9.2f} x {p['height_mm']:9.2f} mm  holes {p['holes']:<4} net {p['net_area_mm2']:12.1f} mm2  {', '.join(p['findings'])}")
        for row in measured: print(_measure_line(row))
        for f in found: print(f"  {f['code']:18} x {f['x']:.3f}  y {f['y']:.3f}  size {f['size_mm']:.4g} mm  part {f['part'] or '-'}  {f['meaning']}")
    if a.write_dxf: write_dxf(d, a.write_dxf)
    if a.html:
        from .viewer import write_view
        try: write_view(m, a.html)
        except (OSError, ValueError) as err:                        # the report above stands; only the page failed
            print(f'ERROR: page not written: {err}', file=sys.stderr)
            return 1
    if a.png:
        from .render import render, render_measures, render_parts, render_topology
        try:
            if m: render_measures(m, a.png)
            elif r: render_parts(r, a.png)
            elif t: render_topology(t, a.png)
            else: render(d, a.png, a.file, a.dwg2dxf)
        except Exception as err:                                    # the report above stands; only the picture failed
            print(f'ERROR: picture not written: {err}', file=sys.stderr)
            return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
