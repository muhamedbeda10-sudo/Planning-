# Where things are (D059 portable build). Every script finds the library from its own location, so the same code
# runs from E:\CL on the factory PC and from any copy of the library. CL_ROOT overrides.
import os
_here = os.path.dirname(os.path.abspath(__file__))
BUILD = _here if os.path.basename(_here) != 'plan' else os.path.dirname(_here)   # 99_Scripts/tx/plan_build
CL = os.path.normpath(os.environ.get('CL_ROOT') or os.path.join(BUILD, '..', '..', '..'))
INPUTS = os.path.join(BUILD, 'inputs')
