"""Stage 6, the copilot. `Lab` (A1) runs, stores and compares experiments for a person and for the copilot alike; `TOOLS` (A2) is all
the copilot can ask for; `Copilot` (A3) leads the conversation within a budget and checks its numbers; `Claude` (A4) is the
provider. Without the API everything of `Lab` works as before."""
from .chat import Answer, Budget, Call, Copilot, Reply, Unavailable, Usage, unsourced
from .claude import Claude
from .lab import Accepted, Approved, Config, Lab, LabError
from .settings import load
from .source import Library
from .tools import TOOLS, Tool, use

__all__ = ['Accepted', 'Answer', 'Approved', 'Budget', 'Call', 'Claude', 'Config', 'Copilot', 'Lab', 'LabError', 'Library', 'Reply', 'TOOLS', 'Tool', 'Unavailable', 'Usage', 'load', 'unsourced', 'use']
