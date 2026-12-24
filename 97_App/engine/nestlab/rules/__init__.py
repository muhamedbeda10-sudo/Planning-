"""Stage 2, the rules of a layout. `Layout` holds what is laid where, `Profile` (R7) the values somebody chose, and
`validate` (R1) judges the one by the other: the sheet and its margins (R2), the distance between parts (R3), the ways a part
may be turned (R4), parts in the holes of others (R5) and shared cutting lines (R6). It knows nothing of who made the layout."""
from .layout import Layout, Piece, Placement, Shape, Sheet
from .lines import Shared
from .profile import HoleRule, LineRule, Margins, Profile, ProfileError, Turning
from .render import render_layout
from .turning import orientations
from .validator import TOL, VIOLATIONS, Report, Violation, validate

__all__ = ['HoleRule', 'Layout', 'LineRule', 'Margins', 'Piece', 'Placement', 'Profile', 'ProfileError', 'Report', 'Shape', 'Shared', 'Sheet', 'TOL',
           'Turning', 'VIOLATIONS', 'Violation', 'orientations', 'render_layout', 'validate']
