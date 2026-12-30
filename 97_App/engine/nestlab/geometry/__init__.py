"""Stage 1, geometry. G1: `read_drawing` is the only way a drawing enters the Nesting Lab. G2: `connect` turns its
entities into closed contours and reports what does not close. G3: `recognise` says which contours are parts, holes,
islands and marks, and what is only a guess. G4: `measure` checks each part and gives its numbers. G5: `write_view` writes a page to look
through all of it. G6: `identify` says which outlines are the same part, which are its other hand, and which differ a little.
G7: `propose` says under which material and thickness each outline is drawn; `confirm` makes a list of it that somebody stands for.
`read_project` reads the combined drawing of a
whole model: its parts by thickness, what does not close and what was left out. G8: `outer_bound` gives a polygon that never lies inside the true part, for solvers and collision checks."""
from .grouping import Grouping, Stock, confirm, disagree, draft, propose, save_list, settle
from .identity import Difference, Identity, Kind, Near, Ref, identify
from .measures import Box, Checked, Measures, MeasureSheet, measure
from .model import (Arc, Circle, Drawing, Ellipse, Entity, Line, Meta, Note, Polyline, Spline, Text, Unsupported, bbox,
                    drawing_diff, entity_diff)
from .parts import Finding, Mark, Part, Recognition, recognise
from .project import read_project
from .reader import DrawingError, read_drawing
from .tessellate import Bound, outer_bound
from .topology import Chain, Edge, Issue, Loop, Network, Topology, connect
from .viewer import write_view
from .widths import Place
from .writer import write_dxf

__all__ = ['Arc', 'Bound', 'Box', 'Chain', 'Checked', 'Circle', 'Difference', 'Drawing', 'DrawingError', 'Edge', 'Ellipse', 'Entity', 'Finding', 'Grouping', 'Identity', 'Issue', 'Kind', 'Line', 'Loop', 'Mark', 'Measures', 'MeasureSheet', 'Meta',
           'Near', 'Network', 'Note', 'Part', 'Place', 'Polyline', 'Recognition', 'Ref', 'Spline', 'Stock', 'Text', 'Topology', 'Unsupported', 'bbox', 'confirm', 'connect', 'disagree', 'draft', 'drawing_diff', 'entity_diff', 'identify',
           'measure', 'outer_bound', 'propose', 'read_drawing', 'read_project', 'recognise', 'save_list', 'settle', 'write_dxf', 'write_view']
