"""Stage 5, how an order is made: `Order` and the cutting `programs` (S1), the ways of laying a block (S2, S6), the one choice between
them (S3, S5), and pieces of later days in the free room (S4)."""
from .programs import Order, Program, Result, complete_units, limiting, programs
from .pull import Later, fill
from .strategy import WORTH, Offer, pick, produce
from .ways import Block, Search, Way, ways

__all__ = ['Block', 'Later', 'Offer', 'Order', 'Program', 'Result', 'Search', 'WORTH', 'Way', 'complete_units', 'fill', 'limiting', 'pick', 'produce', 'programs', 'ways']
