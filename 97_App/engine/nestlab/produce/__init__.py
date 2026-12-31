"""Stage 5, how an order is made: `Order` and the cutting `programs` (S1), the ways of laying a block (S2, S6), the one choice between
them (S3, S5), the operator's way in straight rows (S7, S8), and pieces of later days
in the free room (S4). `room` (S9): pieces of a smaller sheet in the free room of a larger one."""
from .arrange import arranged, once_more
from .programs import Order, Program, Result, complete_units, limiting, programs
from .pull import Later, fill
from .room import room
from .strategy import WORTH, Offer, pick, produce
from .ways import Block, Search, Way, ways

__all__ = ['Block', 'Later', 'Offer', 'Order', 'Program', 'Result', 'Search', 'WORTH', 'Way', 'arranged', 'complete_units', 'fill', 'limiting', 'once_more', 'pick', 'produce', 'programs', 'room', 'ways']
