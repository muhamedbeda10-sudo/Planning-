"""Stage 4, how many of each part. `read_parts` (D1) reads the part table of a model, `link` (D2) says which row each drawn part
is, `differences` (D3) lists what does not agree, and `jobs` (D4) makes the jobs of an order from what is settled."""
from .link import Drawn, Link, Links, differences, drawn, link, write_differences
from .order import OpenError, count, jobs
from .table import Row, TableError, material, read_parts

__all__ = ['Drawn', 'Link', 'Links', 'OpenError', 'Row', 'TableError', 'count', 'differences', 'drawn', 'jobs', 'link', 'material', 'read_parts', 'write_differences']
