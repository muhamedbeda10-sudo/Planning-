"""G1 geometry extraction: synthetic drawings written by the test itself. No factory file is needed or referenced.

    python -m unittest discover -s 97_App/engine/nestlab/tests        (or pytest 97_App/engine/nestlab/tests)"""
import hashlib
import math
import os
import stat
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(os.path.dirname(HERE)))          # 97_App/engine
sys.path.insert(0, HERE)

import ezdxf                                                          # noqa: E402
from nestlab.geometry import (Arc, Circle, DrawingError, Ellipse, Line, Polyline, Spline, Text, bbox, drawing_diff,  # noqa: E402
                              entity_diff, read_drawing, write_dxf)
from nestlab.geometry import dwg                                      # noqa: E402
from nestlab.geometry.__main__ import main as cli                     # noqa: E402
from nestlab.geometry.model import bulge_arc                          # noqa: E402
import rawdxf                                                         # noqa: E402

TOL = 1e-9


class Base(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = self._tmp.name
        self.addCleanup(self._tmp.cleanup)

    def make(self, build, name='t.dxf', units=4):
        doc = ezdxf.new('R2010', setup=['linetypes'])
        doc.units = units
        build(doc, doc.modelspace())
        path = os.path.join(self.tmp, name)
        doc.saveas(path)
        return path

    def read(self, path, **kw):
        """Read, and check on every file that the entity counts equal the independent raw reader and that every
        model-space entity is accounted for."""
        d = read_drawing(path, **kw)
        self.assertEqual(d.source_counts, rawdxf.model_space_counts(path))
        if 'INSERT' not in d.source_counts:
            self.assertEqual(len(d.entities) + len(d.unsupported), sum(d.source_counts.values()))
        return d

    def raw(self, text, name='raw.dxf'):
        """A DXF typed out tag by tag."""
        path = os.path.join(self.tmp, name)
        with open(path, 'w') as f: f.write(text)
        return path

    def round_trip(self, d):
        """Writing the entities back and reading them again changes nothing."""
        copy = os.path.join(self.tmp, 'copy.dxf')
        write_dxf(d, copy)
        again = self.read(copy)
        self.assertEqual(drawing_diff(d, again, TOL), [])
        return again

    def fake_dwg(self, dxf, content=b'AC1032 not a real dwg'):
        """(a file named .dwg, a stand-in for LibreDWG: "-y -o OUT IN" copies dxf to OUT)."""
        fake = os.path.join(self.tmp, 'fake_dwg2dxf')
        with open(fake, 'w') as f: f.write(f'#!/bin/sh\n[ "$1" = "--version" ] && echo "fake 1.0" && exit 0\ncp "{dxf}" "$3"\n')
        os.chmod(fake, os.stat(fake).st_mode | stat.S_IEXEC)
        path = os.path.join(self.tmp, 'a.dwg')
        with open(path, 'wb') as f: f.write(content)
        return path, fake

    def near(self, a, b, tol=TOL):
        self.assertEqual(len(a), len(b))
        for x, y in zip(a, b): self.assertAlmostEqual(x, y, delta=tol)


def all_types(doc, msp):
    doc.layers.add('CUT', color=3, linetype='DASHED')
    msp.add_line((0, 0), (100, 0), dxfattribs={'layer': 'CUT'})
    msp.add_arc((50, 50), 20, 30, 120, dxfattribs={'color': 1})
    msp.add_circle((10, 20), 7.5, dxfattribs={'linetype': 'CENTER'})
    msp.add_lwpolyline([(0, 0, 0.5), (40, 0, 0), (40, 30, -1), (0, 30, 0)], format='xyb', close=True)
    msp.add_ellipse((200, 100), (30, 10), 0.4, 0.25, 4.0)
    s = msp.add_spline()
    s.dxf.degree = 3
    s.control_points = [(0, 0), (10, 30), (30, 30), (40, 0), (60, -10)]
    s.knots = [0, 0, 0, 0, 0.5, 1, 1, 1, 1]
    s.weights = [1, 2, 1, 0.5, 1]
    msp.add_spline([(0, 100), (10, 120), (30, 90)])
    msp.add_text('PART-A', height=5, rotation=30, dxfattribs={'insert': (1 / 3, math.pi)})
    msp.add_mtext('line one\\Pline two', dxfattribs={'insert': (5, 6), 'char_height': 2.5, 'rotation': 15})
    msp.add_polyline2d([(0, 0, 0), (5, 0, 1), (5, 5, 0)], format='xyb', close=True)


class EveryType(Base):
    def test_values_are_kept_exactly(self):
        d = self.read(self.make(all_types))
        self.assertEqual([e.kind for e in d.entities],
                         ['LINE', 'ARC', 'CIRCLE', 'POLYLINE', 'ELLIPSE', 'SPLINE', 'SPLINE', 'TEXT', 'TEXT', 'POLYLINE'])
        line, arc, circle, pl, ell, sp, sp_fit, text, mtext, old_pl = d.entities
        self.assertEqual((line.start, line.end), ((0.0, 0.0), (100.0, 0.0)))
        self.assertEqual((arc.center, arc.radius, arc.start_angle, arc.end_angle), ((50.0, 50.0), 20.0, 30.0, 120.0))
        self.assertEqual((circle.center, circle.radius), ((10.0, 20.0), 7.5))
        self.assertEqual(pl.vertices, ((0.0, 0.0, 0.5), (40.0, 0.0, 0.0), (40.0, 30.0, -1.0), (0.0, 30.0, 0.0)))
        self.assertTrue(pl.closed)
        self.assertEqual((ell.center, ell.major, ell.ratio, ell.start_param, ell.end_param),
                         ((200.0, 100.0), (30.0, 10.0), 0.4, 0.25, 4.0))
        self.assertEqual((sp.degree, sp.control_points, sp.knots, sp.weights),
                         (3, ((0.0, 0.0), (10.0, 30.0), (30.0, 30.0), (40.0, 0.0), (60.0, -10.0)),
                          (0.0, 0.0, 0.0, 0.0, 0.5, 1.0, 1.0, 1.0, 1.0), (1.0, 2.0, 1.0, 0.5, 1.0)))
        self.assertEqual(sp_fit.fit_points, ((0.0, 100.0), (10.0, 120.0), (30.0, 90.0)))
        self.assertEqual((text.insert, text.height, text.text), ((1 / 3, math.pi), 5.0, 'PART-A'))
        self.assertAlmostEqual(text.rotation, 30.0, delta=TOL)
        self.assertEqual((mtext.insert, mtext.height, mtext.text), ((5.0, 6.0), 2.5, 'line one\nline two'))
        self.assertAlmostEqual(mtext.rotation, 15.0, delta=TOL)
        self.assertEqual((old_pl.vertices, old_pl.closed), (((0.0, 0.0, 0.0), (5.0, 0.0, 1.0), (5.0, 5.0, 0.0)), True))
        self.assertEqual(d.unsupported, ())
        self.assertEqual((d.unit, d.unit_stated, d.unit_factor), ('mm', True, 1.0))
        self.assertEqual(d.warnings, ())

    def test_layer_names_ignore_case_and_unknown_layers_are_reported(self):
        def build(doc, msp):
            doc.layers.add('Cut', color=1, linetype='DASHED')
            msp.add_line((0, 0), (1, 0), dxfattribs={'layer': 'CUT'})
            msp.add_line((0, 0), (2, 0), dxfattribs={'layer': 'NOWHERE'})
        d = self.read(self.make(build))
        a, b = d.entities
        self.assertEqual((a.meta.layer, a.meta.linetype, a.meta.color), ('Cut', 'DASHED', 1))
        self.assertEqual((b.meta.layer, b.meta.linetype, b.meta.color), ('NOWHERE', 'CONTINUOUS', 7))
        self.assertEqual([n.text for n in d.warnings if n.code == 'unknown_layer'],
                         ["Layer 'NOWHERE' is not in the layer table; continuous linetype and colour 7 assumed"])

    def test_fit_point_spline_keeps_its_end_tangents(self):
        def build(doc, msp):
            s = msp.add_spline([(0, 0), (5, 5), (10, 0)])
            s.dxf.start_tangent = (0, 1, 0); s.dxf.end_tangent = (0, -1, 0)
        d = self.read(self.make(build))
        (sp,) = d.entities
        self.assertEqual((sp.start_tangent, sp.end_tangent), ((0.0, 1.0), (0.0, -1.0)))
        self.round_trip(d)
        other = Spline(3, fit_points=sp.fit_points, start_tangent=(1.0, 0.0), end_tangent=sp.end_tangent)
        self.assertIn('start_tangent', entity_diff(sp, other))
        self.assertIn('start_tangent', entity_diff(sp, Spline(3, fit_points=sp.fit_points, end_tangent=sp.end_tangent)))

    def test_text_with_formatting_characters_survives_write_back(self):
        d = self.read(self.make(lambda doc, msp: (
            msp.add_mtext(r'a\\b \{x\} 2^ 3\Pline2', dxfattribs={'insert': (0, 0), 'char_height': 2}),
            msp.add_text('cost $5 and $6 {x}', height=2, dxfattribs={'insert': (0, 9)}))))
        self.assertEqual(d.entities[0].text, 'a\\b {x} 2^3\nline2'.replace('\\\\', '\\'))
        self.round_trip(d)
        from nestlab.geometry.render import render
        self.assertTrue(os.path.getsize(render(d, os.path.join(self.tmp, 'dollar.png'))) > 0)     # "$" is not math

    def test_layer_linetype_colour_and_handle(self):
        d = self.read(self.make(all_types))
        line, arc, circle = d.entities[:3]
        self.assertEqual((line.meta.layer, line.meta.linetype, line.meta.color), ('CUT', 'DASHED', 3))    # BYLAYER resolved
        self.assertEqual((arc.meta.layer, arc.meta.linetype, arc.meta.color), ('0', 'CONTINUOUS', 1))
        self.assertEqual(circle.meta.linetype, 'CENTER')
        self.assertEqual(d.layers['CUT'], ('DASHED', 3))
        handles = [e.meta.handle for e in d.entities]
        self.assertTrue(all(handles)); self.assertEqual(len(set(handles)), len(handles))

    def test_same_file_same_result(self):
        path = self.make(all_types)
        a, b = self.read(path), self.read(path)
        self.assertEqual(a, b)
        with open(path, 'rb') as f: self.assertEqual(a.sha256, hashlib.sha256(f.read()).hexdigest())

    def test_write_back_and_read_again_is_the_same(self):
        d = self.read(self.make(all_types))
        self.assertEqual(self.round_trip(d).counts(), d.counts())


class Blocks(Base):
    def test_rotated_scaled_block_is_expanded(self):
        def build(doc, msp):
            doc.layers.add('PARTS', color=5)
            b = doc.blocks.new('BRACKET')
            b.add_line((0, 0), (10, 0))                                        # layer 0 -> takes the reference's layer
            b.add_arc((0, 0), 5, 0, 90, dxfattribs={'color': 0})               # BYBLOCK -> takes the reference's colour
            b.add_circle((3, 0), 1, dxfattribs={'layer': 'PARTS', 'color': 2})
            msp.add_blockref('BRACKET', (100, 50), dxfattribs={'rotation': 90, 'xscale': 2, 'yscale': 2, 'layer': 'PARTS', 'color': 6})
        d = self.read(self.make(build))
        line, arc, circle = d.entities
        self.near(line.start + line.end, (100, 50, 100, 70))
        self.near(arc.center + (arc.radius, arc.start_angle, arc.end_angle), (100, 50, 10, 90, 180))
        self.near(circle.center + (circle.radius,), (100, 56, 2))
        self.assertEqual((line.meta.layer, line.meta.color), ('PARTS', 5))
        self.assertEqual(arc.meta.color, 6)
        self.assertEqual(circle.meta.color, 2)
        self.assertEqual({e.meta.block_path for e in d.entities}, {('BRACKET',)})
        self.assertEqual(len({e.meta.handle for e in d.entities}), 1)           # the handle of the block reference
        self.assertEqual(d.source_counts, {'INSERT': 1})

    def test_nested_blocks(self):
        def build(doc, msp):
            doc.blocks.new('HOLE').add_circle((0, 0), 2)
            plate = doc.blocks.new('PLATE')
            plate.add_blockref('HOLE', (10, 0))
            plate.add_blockref('HOLE', (0, 10))
            msp.add_blockref('PLATE', (100, 100), dxfattribs={'rotation': 180})
        d = self.read(self.make(build))
        self.assertEqual([e.kind for e in d.entities], ['CIRCLE', 'CIRCLE'])
        self.near(d.entities[0].center, (90, 100)); self.near(d.entities[1].center, (100, 90))
        self.assertEqual(d.entities[0].meta.block_path, ('PLATE', 'HOLE'))

    def test_mirrored_block_keeps_the_arc_counter_clockwise(self):
        def build(doc, msp):
            doc.blocks.new('B').add_arc((10, 0), 5, 0, 90)
            msp.add_blockref('B', (0, 0), dxfattribs={'xscale': -1})
        (arc,) = self.read(self.make(build)).entities
        self.assertIsInstance(arc, Arc)
        self.near(arc.center + (arc.radius, arc.start_angle, arc.end_angle), (-10, 0, 5, 90, 180))
        self.near(arc.start + arc.end, (-10, 5, -15, 0))

    def test_different_x_and_y_scale_gives_an_ellipse_and_a_warning(self):
        def build(doc, msp):
            doc.blocks.new('B').add_circle((0, 0), 5)
            msp.add_blockref('B', (0, 0), dxfattribs={'xscale': 2, 'yscale': 1})
        d = self.read(self.make(build))
        (e,) = d.entities
        self.assertIsInstance(e, Ellipse)
        self.near(bbox(e), (-10, -5, 10, 5))
        self.assertTrue(d.has('unequal_scale'))

    def test_grid_reference_and_attribute(self):
        def build(doc, msp):
            doc.blocks.new('H').add_circle((0, 0), 1)
            msp.add_blockref('H', (0, 0), dxfattribs={'column_count': 3, 'row_count': 2, 'column_spacing': 10, 'row_spacing': 20})
            ref = msp.add_blockref('H', (500, 500))
            ref.add_attrib('MARK', 'P-7', (501, 502), dxfattribs={'height': 3})
        d = self.read(self.make(build))
        circles = sorted(e.center for e in d.entities if isinstance(e, Circle))
        self.assertEqual(circles, [(0.0, 0.0), (0.0, 20.0), (10.0, 0.0), (10.0, 20.0), (20.0, 0.0), (20.0, 20.0), (500.0, 500.0)])
        (text,) = [e for e in d.entities if isinstance(e, Text)]
        self.assertEqual((text.text, text.insert, text.height), ('P-7', (501.0, 502.0), 3.0))

    def test_constant_attribute_of_a_block_is_text(self):
        def build(doc, msp):
            b = doc.blocks.new('TAG')
            b.add_attdef('CONST', (0, 1), 'FIXED-TEXT', dxfattribs={'flags': 2, 'height': 2})     # 2 = constant
            b.add_attdef('ASKED', (0, 5), 'prompt default', dxfattribs={'height': 2})               # filled per reference
            b.add_circle((0, 0), 1)
            msp.add_blockref('TAG', (10, 10), dxfattribs={'rotation': 90})
        d = self.read(self.make(build))
        (text,) = [e for e in d.entities if isinstance(e, Text)]
        self.assertEqual(text.text, 'FIXED-TEXT')
        self.near(text.insert + (text.rotation,), (9, 10, 90))
        self.assertEqual(d.counts(), {'CIRCLE': 1, 'TEXT': 1})

    def test_empty_block_is_reported(self):
        def build(doc, msp):
            doc.blocks.new('EMPTY')
            msp.add_blockref('EMPTY', (0, 0))
        d = self.read(self.make(build))
        self.assertEqual(d.entities, ())
        self.assertTrue(d.has('empty_block'))


class ScopeAndUnits(Base):
    def test_paper_space_never_appears(self):
        def build(doc, msp):
            msp.add_circle((0, 0), 10)
            paper = doc.layout('Layout1')
            paper.add_line((0, 0), (297, 210))
            paper.add_text('TITLE BLOCK', dxfattribs={'insert': (5000, 5000)})
            doc.layouts.new('Second').add_circle((9000, 9000), 500)
        d = self.read(self.make(build))
        self.assertEqual(d.counts(), {'CIRCLE': 1})
        self.assertEqual(d.source_counts, {'CIRCLE': 1})
        self.assertEqual(d.bbox(), (-10.0, -10.0, 10.0, 10.0))

    def test_inch_file_comes_out_in_millimetres(self):
        def build(doc, msp):
            msp.add_line((0, 0), (1, 0))
            msp.add_circle((2, 2), 0.5)
            msp.add_lwpolyline([(0, 0, 1), (4, 0, 0)], format='xyb')
            msp.add_text('X', height=0.25, dxfattribs={'insert': (1, 1)})
        d = self.read(self.make(build, units=1))
        line, circle, pl, text = d.entities
        self.assertEqual((d.unit, d.unit_stated, d.unit_factor), ('in', True, 25.4))
        self.assertEqual(line.end, (25.4, 0.0))
        self.assertEqual((circle.center, circle.radius), ((50.8, 50.8), 12.7))
        self.assertEqual(pl.vertices, ((0.0, 0.0, 1.0), (101.6, 0.0, 0.0)))               # the bulge is a ratio: not scaled
        self.assertEqual((text.insert, text.height), ((25.4, 25.4), 6.35))

    def test_file_without_a_unit_says_so(self):
        path = self.make(lambda doc, msp: msp.add_line((0, 0), (1, 0)), units=0)
        d = self.read(path)
        self.assertEqual((d.unit, d.unit_stated), ('mm', False))
        self.assertTrue(d.has('unit_assumed'))
        self.assertEqual(d.entities[0].end, (1.0, 0.0))
        self.assertEqual(self.read(path, unit_if_missing='in').entities[0].end, (25.4, 0.0))
        with self.assertRaises(DrawingError): read_drawing(path, unit_if_missing='furlong')

    def test_file_without_a_header_is_not_given_a_unit(self):
        # ezdxf fills in "metres" for a file with no header; the reader must not take that as the file's statement.
        d = self.read(self.raw('0\nSECTION\n2\nENTITIES\n0\nLINE\n8\n0\n10\n0.0\n20\n0.0\n11\n7.0\n21\n0.0\n0\nENDSEC\n0\nEOF\n'))
        self.assertEqual((d.unit_stated, d.unit_factor, d.entities[0].end), (False, 1.0, (7.0, 0.0)))

    def test_binary_dxf(self):
        doc = ezdxf.new('R2010'); doc.units = 1
        doc.modelspace().add_line((0, 0), (2, 0))
        path = os.path.join(self.tmp, 'bin.dxf')
        doc.saveas(path, fmt='bin')
        d = read_drawing(path)
        self.assertEqual((d.unit, d.unit_stated, d.entities[0].end), ('in', True, (50.8, 0.0)))

    def test_unknown_unit_code_is_refused(self):
        path = self.make(lambda doc, msp: msp.add_line((0, 0), (1, 0)), units=21)          # 21 = US survey foot
        with self.assertRaises(DrawingError): read_drawing(path)


class NothingDroppedSilently(Base):
    def test_types_the_model_does_not_hold_are_listed(self):
        def build(doc, msp):
            msp.add_line((0, 0), (10, 0))
            msp.add_point((1, 1))
            msp.add_solid([(0, 0), (1, 0), (0, 1), (1, 1)])
            msp.add_3dface([(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0)])
            msp.add_hatch().paths.add_polyline_path([(0, 0), (5, 0), (5, 5)])
            msp.add_linear_dim(base=(0, 5), p1=(0, 0), p2=(10, 0)).render()
            msp.add_polyline3d([(0, 0, 0), (1, 1, 1)])
        d = self.read(self.make(build))
        self.assertEqual(d.counts(), {'LINE': 1})
        self.assertEqual(sorted((u.dxftype, u.code) for u in d.unsupported),
                         [('3DFACE', 'not_held'), ('DIMENSION', 'not_held'), ('HATCH', 'not_held'), ('POINT', 'not_held'),
                          ('POLYLINE', 'not_2d'), ('SOLID', 'not_held')])
        self.assertTrue(all(u.reason and u.meta.handle for u in d.unsupported))
        self.assertEqual(d.unsupported_counts()['HATCH (not_held)'], 1)

    def test_entities_without_points_are_listed(self):
        d = self.read(self.make(lambda doc, msp: (msp.add_polyline2d([]), msp.add_spline(), msp.add_lwpolyline([(1, 1)]),
                                                  msp.add_line((0, 0), (3, 4)))))
        self.assertEqual(d.counts(), {'LINE': 1})
        self.assertEqual(sorted((u.code, u.reason) for u in d.unsupported),
                         [('no_points', 'polyline with 0 vertices'), ('no_points', 'polyline with 1 vertices'),
                          ('no_points', 'spline without points')])
        self.assertEqual(d.bbox(), (0.0, 0.0, 3.0, 4.0))

    def test_unsupported_inside_a_block_is_listed_too(self):
        def build(doc, msp):
            b = doc.blocks.new('B')
            b.add_point((0, 0)); b.add_circle((0, 0), 1)
            msp.add_blockref('B', (0, 0))
        d = self.read(self.make(build))
        self.assertEqual(d.counts(), {'CIRCLE': 1})
        self.assertEqual([(u.dxftype, u.code, u.meta.block_path) for u in d.unsupported], [('POINT', 'not_held', ('B',))])

    def test_z_that_is_not_zero_is_reported(self):
        d = self.read(self.make(lambda doc, msp: (msp.add_line((0, 0, 5), (10, 0, 5)), msp.add_line((0, 0), (1, 1)))))
        self.assertEqual([n.text[:19] for n in d.warnings if n.code == 'z_dropped'], ['1 entities have a Z'])

    def test_missing_block_definition(self):
        d = self.read(self.raw('0\nSECTION\n2\nENTITIES\n0\nINSERT\n8\n0\n2\nGHOST\n10\n0.0\n20\n0.0\n0\nENDSEC\n0\nEOF\n'))
        self.assertEqual([(u.dxftype, u.code, 'GHOST' in u.reason) for u in d.unsupported], [('INSERT', 'missing_block', True)])

    def test_not_a_drawing(self):
        with self.assertRaises(DrawingError): read_drawing(self.raw('this is not a drawing\n', 'junk.dxf'))
        with self.assertRaises(DrawingError): read_drawing(os.path.join(self.tmp, 'notes.txt'))
        with self.assertRaises(FileNotFoundError): read_drawing(os.path.join(self.tmp, 'missing.dxf'))


class HandWrittenFile(Base):
    """A DXF typed out tag by tag, so the reader is checked against the file format and not against ezdxf's writer."""
    RAW = ('0\nSECTION\n2\nENTITIES\n'
           '0\nARC\n8\n0\n10\n10.0\n20\n0.0\n30\n0.0\n40\n5.0\n50\n0.0\n51\n90.0\n210\n0.0\n220\n0.0\n230\n-1.0\n'
           '0\nCIRCLE\n8\n0\n10\n1.0\n20\n2.0\n30\n0.0\n40\n3.0\n210\n0.0\n220\n0.7071067811865476\n230\n0.7071067811865476\n'
           '0\nLINE\n8\nEDGE\n10\n1.5\n20\n2.5\n30\n0.0\n11\n-3.25\n21\n4.125\n31\n0.0\n'
           '0\nENDSEC\n0\nEOF\n')

    def test_inverted_and_tilted_planes(self):
        d = self.read(self.raw(self.RAW))
        arc, line = d.entities
        # An arc drawn on the plane seen from below: x is mirrored and the arc still runs counter-clockwise.
        self.near(arc.center + (arc.radius, arc.start_angle, arc.end_angle), (-10, 0, 5, 90, 180))
        self.assertEqual((line.start, line.end, line.meta.layer), ((1.5, 2.5), (-3.25, 4.125), 'EDGE'))
        self.assertEqual([(u.dxftype, u.code) for u in d.unsupported], [('CIRCLE', 'tilted_plane')])
        self.assertFalse(d.unit_stated)


class ExactCurves(unittest.TestCase):
    def test_bulge_is_an_exact_arc(self):
        up = bulge_arc((0, 0), (10, 0), 1.0)                # half circle, counter-clockwise from the first point
        self.assertEqual((up.center, up.radius, up.start_angle, up.end_angle), ((5.0, 0.0), 5.0, 180.0, 0.0))
        self.assertEqual(bbox(Polyline(((0, 0, 1), (10, 0, 0)))), (0.0, -5.0, 10.0, 0.0))
        down = bulge_arc((0, 0), (10, 0), -1.0)             # clockwise from the first point: stored from the far end
        self.assertEqual((down.start_angle, down.end_angle), (0.0, 180.0))
        self.assertEqual(bbox(Polyline(((0, 0, -1), (10, 0, 0)))), (0.0, 0.0, 10.0, 5.0))
        for b in (0.1, -0.3, math.tan(math.radians(22.5)), 2.5, -7.0):
            a = bulge_arc((3, 4), (-8, 15), b)
            first, last = (a.start, a.end) if b > 0 else (a.end, a.start)
            self.assertAlmostEqual(math.dist(first, (3, 4)), 0, delta=1e-9)
            self.assertAlmostEqual(math.dist(last, (-8, 15)), 0, delta=1e-9)
            self.assertAlmostEqual(a.sweep, math.degrees(4 * math.atan(abs(b))), delta=1e-9)     # the definition of a bulge
            sagitta = a.radius * (1 - math.cos(math.radians(a.sweep) / 2))
            self.assertAlmostEqual(sagitta, abs(b) * math.dist((3, 4), (-8, 15)) / 2, delta=1e-9)

    def test_polyline_segments(self):
        pl = Polyline(((0, 0, 0), (10, 0, 1), (10, 10, 0), (0, 10, 0)), closed=True)
        kinds = [type(s) for s in pl.segments()]
        self.assertEqual(kinds, [Line, Arc, Line, Line])
        self.assertEqual(bbox(pl), (0.0, 0.0, 15.0, 10.0))
        self.assertEqual(len(Polyline(((0, 0, 0), (10, 0, 0), (10, 10, 0))).segments()), 2)

    def test_arc_and_ellipse_boxes_are_exact(self):
        box = bbox(Arc((0, 0), 10, 45, 135))
        r = 10 * math.sqrt(0.5)
        for got, want in zip(box, (-r, r, r, 10)): self.assertAlmostEqual(got, want, delta=1e-12)
        self.assertEqual(bbox(Arc((0, 0), 10, 350, 10))[2], 10.0)             # crosses 0 degrees
        for e in (Ellipse((5, 5), (30, 10), 0.4), Ellipse((0, 0), (3, -7), 0.9, 1.0, 2.5), Ellipse((0, 0), (10, 0), 0.5, 5.0, 1.0)):
            pts = [e.point(e.start_param + e.span * i / 20000) for i in range(20001)]
            dense = (min(p[0] for p in pts), min(p[1] for p in pts), max(p[0] for p in pts), max(p[1] for p in pts))
            for got, want in zip(bbox(e), dense): self.assertAlmostEqual(got, want, delta=1e-6)
            self.assertTrue(bbox(e)[0] <= dense[0] and bbox(e)[1] <= dense[1] and bbox(e)[2] >= dense[2] and bbox(e)[3] >= dense[3])


class DwgConverter(Base):
    def test_no_converter_is_a_clear_error(self):
        path = os.path.join(self.tmp, 'a.dwg')
        with open(path, 'wb') as f: f.write(b'AC1032')
        with mock.patch.dict(os.environ, {'PATH': self.tmp}, clear=True):
            with self.assertRaises(dwg.ConverterMissing): read_drawing(path)
            with self.assertRaises(dwg.ConverterMissing): read_drawing(path, dwg_converter=os.path.join(self.tmp, 'nope'))

    @unittest.skipIf(os.name == 'nt', 'the stand-in converter is a shell script')
    def test_converter_is_called_and_its_output_read(self):
        content = b'AC1032 not a real dwg'
        path, fake = self.fake_dwg(self.make(lambda doc, msp: msp.add_circle((0, 0), 4), name='inside.dxf'), content)
        d = read_drawing(path, dwg_converter=fake)
        self.assertEqual((d.source_format, d.counts()), ('DWG', {'CIRCLE': 1}))
        self.assertIn('fake 1.0', d.reader)
        self.assertEqual(d.sha256, hashlib.sha256(content).hexdigest())            # of the DWG, not of the converted copy
        self.assertEqual(d.dwg_check, 'not_checked')                               # no second reader can read a fake DWG
        self.assertEqual(self.read(self.make(all_types)).dwg_check, '')            # a DXF has nothing to cross-check

    def test_count_tables(self):
        count_diff = dwg.count_diff
        self.assertEqual(count_diff({'LWPOLYLINE': 3, 'LINE': 2}, {'POLYLINE': 3, 'LINE': 2}), '')
        self.assertEqual(count_diff({'LINE': 2}, {'LINE': 1, 'ARC': 4}), 'ARC 0 vs 4, LINE 2 vs 1')
        self.assertEqual(count_diff({'INSERT': 2, 'POLYLINE': 2}, {'INSERT': 1, 'MINSERT': 1, 'POLYLINE_3D': 1,
                                                                   'POLYLINE_2D': 1, 'ATTRIB': 3, 'VERTEX_2D': 9, 'SEQEND': 2}), '')

    @unittest.skipIf(os.name == 'nt', 'the stand-in converter is a shell script')
    def test_conversion_is_compared_with_a_second_reader(self):
        def build(doc, msp):
            msp.add_line((1, 2), (30, 40))
            msp.add_circle((5, 5), 2)
            msp.add_arc((7, 7), 3, 350, 360)
            msp.add_arc((10, 0), 5, 0, 90, dxfattribs={'extrusion': (0, 0, -1)})       # seen from below: not compared
        dxf = self.make(build, name='inside.dxf')
        path, fake = self.fake_dwg(dxf)
        line, circle, arc, below = ezdxf.readfile(dxf).modelspace()
        raw = {line.dxf.handle: (1.0, 2.0, 30.0, 40.0), circle.dxf.handle: (5.0, 5.0, 2.0),
               arc.dxf.handle: (7.0, 7.0, 3.0, 350.0, 0.0)}                            # the second reader says 0 for 360
        counts = {'LINE': 1, 'CIRCLE': 1, 'ARC': 2}

        def check(numbers=raw, counts=counts):
            with mock.patch.object(dwg, 'second_reading', return_value=('second 1.0', counts, numbers)):
                d = read_drawing(path, dwg_converter=fake)
            return d.dwg_check, d.dwg_check_detail
        self.assertEqual(check(), ('equal', 'entity counts and 3 LINE / CIRCLE / ARC coordinates equal second 1.0 within 1e-09'))
        status, detail = check({**raw, line.dxf.handle: (1.0, 2.0, 30.0, 40.001)})
        self.assertEqual((status, detail[:52]), ('differs', 'coordinates differ from second 1.0 by up to 0.001'))
        self.assertEqual(check(counts={'LINE': 2})[0], 'differs')
        self.assertEqual(check({circle.dxf.handle: raw[circle.dxf.handle]})[1], '2 entities have no match by handle in second 1.0')
        with mock.patch.object(dwg, 'second_reading', return_value=None):
            self.assertEqual(read_drawing(path, dwg_converter=fake).dwg_check_detail, 'no second DWG reader installed')


class Tools(Base):
    def test_command_line(self):
        path = self.make(all_types)
        out = os.path.join(self.tmp, 'copy.dxf')
        with mock.patch('sys.stdout'): self.assertEqual(cli([path, '--json', '--write-dxf', out]), 0)
        self.assertTrue(os.path.getsize(out) > 0)
        with mock.patch('sys.stderr'): self.assertEqual(cli([os.path.join(self.tmp, 'missing.dxf')]), 2)

    def test_picture_is_written(self):
        from nestlab.geometry.render import render
        path = self.make(all_types)
        png = render(self.read(path), os.path.join(self.tmp, 'check.png'), path)
        self.assertTrue(os.path.getsize(png) > 10000)


if __name__ == '__main__':
    unittest.main()
