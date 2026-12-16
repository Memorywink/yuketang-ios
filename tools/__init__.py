import os
import sys

# Briefcase puts Resources/app (the parent of this package) on sys.path. The
# upstream yuketang modules (yuketang.py, util.py, ...) and the freetype shim
# live next to this file, so make that directory importable too.
_here = os.path.dirname(os.path.abspath(__file__))
if _here not in sys.path:
    sys.path.insert(0, _here)
