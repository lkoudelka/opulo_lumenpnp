# Scripts > Lumen > 2 Feeders > Assign feeders to new board: which set-up feeder holds each part of a new board / panel.
# Opens the Feeders window on this tab, or brings the open window to the front on it (lib/lumen/feederswin.py).
from __future__ import absolute_import, division, print_function

import os
import sys

_LIB = os.path.join(str(scripting.getScriptsDirectory().getParent()), "lumen", "lib")
if _LIB not in sys.path:
    sys.path.insert(0, _LIB)
import lumen.feederswin
reload(lumen.feederswin)

lumen.feederswin.show(scripting, machine, gui, "assign")
