"""General tools carried over from the III branch (tools/), as library modules.

They import each other by plain name (`import sebp`), so this package puts its own folder on the path.
Their data paths point at the repository root (reference/, build/). The OFSV builders stay in tools/ as
references; nothing here names a ship.
"""
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)
