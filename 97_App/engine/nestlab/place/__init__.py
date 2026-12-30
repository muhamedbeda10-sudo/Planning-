"""Stage 3, laying parts on sheets. `Job` says what is wanted, an engine lays it, and `run` (P1) judges the result with the
validator of stage 2 and writes down how it came about. Engines: `Rectangles` (P2) and `Nestbolt` (P3); parts inside the holes of
others (P4), pieces pushed together (P5), the numbers of a run (P6), which run is the better one (P7) and the file for the
machine (P8), no two cuts a hair apart (P9)."""
from .export import ExportError, write_sheet
from .holes import InHoles
from .job import EngineError, Job, Need, OutOfTime, Run, run, run_first, with_room
from .metrics import Metrics, metrics
from .nestbolt import Nestbolt
from .ranking import Objective, better, rank
from .rects import Rectangles
from .settle import settle
from .strips import close, strips

__all__ = ['EngineError', 'ExportError', 'InHoles', 'Job', 'Metrics', 'Need', 'Nestbolt', 'Objective', 'OutOfTime', 'Rectangles', 'Run', 'better', 'close', 'metrics', 'rank', 'run', 'run_first', 'settle', 'with_room', 'write_sheet']
