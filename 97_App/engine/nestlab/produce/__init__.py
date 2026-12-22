"""Stage 5, how an order is made: `Order` and the cutting `programs` (S1), a kit of units that is repeated (S2), the rule that
decides between a kit and a free layout (S3), pieces of later days in the free room (S4), and presets side by side (S5)."""
from .programs import Order, Program, Result, complete_units, limiting, programs
from .pull import Later, fill
from .repeat import Search, lay, mixed, repeated, search
from .strategy import AUTO, HYBRID, OPERATOR, PRESETS, REPEAT_FILL, Strategy, choose, compare, produce

__all__ = ['AUTO', 'HYBRID', 'Later', 'OPERATOR', 'Order', 'PRESETS', 'Program', 'REPEAT_FILL', 'Result', 'Search', 'Strategy', 'choose', 'compare', 'complete_units', 'fill', 'lay',
           'limiting', 'mixed', 'produce', 'programs', 'repeated', 'search']
