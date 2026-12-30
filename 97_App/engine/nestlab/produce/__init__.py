"""Stage 5, how an order is made: `Order` and the cutting `programs` (S1), a kit of units that is repeated (S2), the rule that
decides between a kit and a free layout (S3), pieces of later days in the free room (S4), presets side by side (S5), and the
ways of a block of several models with the one choice between them (S6)."""
from .programs import Order, Program, Result, complete_units, limiting, programs
from .pull import Later, fill
from .repeat import Search, lay, mixed, repeated, search
from .strategy import AUTO, HYBRID, OPERATOR, PRESETS, REPEAT_FILL, Offer, Strategy, choose, compare, pick, produce
from .ways import Way, ways

__all__ = ['AUTO', 'HYBRID', 'Later', 'OPERATOR', 'Offer', 'Order', 'PRESETS', 'Program', 'REPEAT_FILL', 'Result', 'Search', 'Strategy', 'Way', 'choose', 'compare', 'complete_units', 'fill', 'lay',
           'limiting', 'mixed', 'pick', 'produce', 'programs', 'repeated', 'search', 'ways']
