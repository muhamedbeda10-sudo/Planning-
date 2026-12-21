"""Capability G1: geometry extraction. `read_drawing` is the only way a drawing enters the Nesting Lab."""
from .model import (Arc, Circle, Drawing, Ellipse, Entity, Line, Meta, Note, Polyline, Spline, Text, Unsupported, bbox,
                    drawing_diff, entity_diff)
from .reader import DrawingError, read_drawing
from .writer import write_dxf

__all__ = ['Arc', 'Circle', 'Drawing', 'DrawingError', 'Ellipse', 'Entity', 'Line', 'Meta', 'Note', 'Polyline', 'Spline', 'Text',
           'Unsupported', 'bbox', 'drawing_diff', 'entity_diff', 'read_drawing', 'write_dxf']
