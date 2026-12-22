"""Stage 1, geometry. G1: `read_drawing` is the only way a drawing enters the Nesting Lab. G2: `connect` turns its
entities into closed contours and reports what does not close."""
from .model import (Arc, Circle, Drawing, Ellipse, Entity, Line, Meta, Note, Polyline, Spline, Text, Unsupported, bbox,
                    drawing_diff, entity_diff)
from .reader import DrawingError, read_drawing
from .topology import Chain, Edge, Issue, Loop, Network, Topology, connect
from .writer import write_dxf

__all__ = ['Arc', 'Chain', 'Circle', 'Drawing', 'DrawingError', 'Edge', 'Ellipse', 'Entity', 'Issue', 'Line', 'Loop', 'Meta', 'Network',
           'Note', 'Polyline', 'Spline', 'Text', 'Topology', 'Unsupported', 'bbox', 'connect', 'drawing_diff', 'entity_diff',
           'read_drawing', 'write_dxf']
