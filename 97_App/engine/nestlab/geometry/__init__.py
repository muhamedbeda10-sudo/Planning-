"""Stage 1, geometry. G1: `read_drawing` is the only way a drawing enters the Nesting Lab. G2: `connect` turns its
entities into closed contours and reports what does not close. G3: `recognise` says which contours are parts, holes,
islands and marks, and what is only a guess. G4: `measure` checks each part and gives its numbers. G5: `write_view` writes a page to look
through all of it."""
from .measures import Box, Checked, Measures, MeasureSheet, measure
from .model import (Arc, Circle, Drawing, Ellipse, Entity, Line, Meta, Note, Polyline, Spline, Text, Unsupported, bbox,
                    drawing_diff, entity_diff)
from .parts import Finding, Mark, Part, Recognition, recognise
from .reader import DrawingError, read_drawing
from .topology import Chain, Edge, Issue, Loop, Network, Topology, connect
from .viewer import write_view
from .widths import Place
from .writer import write_dxf

__all__ = ['Arc', 'Box', 'Chain', 'Checked', 'Circle', 'Drawing', 'DrawingError', 'Edge', 'Ellipse', 'Entity', 'Finding', 'Issue', 'Line', 'Loop', 'Mark', 'Measures', 'MeasureSheet', 'Meta',
           'Network', 'Note', 'Part', 'Place', 'Polyline', 'Recognition', 'Spline', 'Text', 'Topology', 'Unsupported', 'bbox', 'connect', 'drawing_diff', 'entity_diff',
           'measure', 'read_drawing', 'recognise', 'write_dxf', 'write_view']
