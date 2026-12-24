"""The true-shape engine for the tests: the Nestbolt shipped with the app where NESTBOLT does not name another.
Without it a run that does not set NESTBOLT skips them without a word (D223)."""
import os
from pathlib import Path

SHIPPED = Path(__file__).resolve().parents[2] / 'nestbolt' / ('nestbolt.exe' if os.name == 'nt' else 'nestbolt')
if not os.environ.get('NESTBOLT') and SHIPPED.is_file():
    os.environ['NESTBOLT'] = str(SHIPPED)
