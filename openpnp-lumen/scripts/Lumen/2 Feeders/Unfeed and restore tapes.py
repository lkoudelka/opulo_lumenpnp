# Scripts > Lumen > 2 Feeders > Unfeed and restore tapes: all Photon feeders: tape back under the cover before a change, forward again after.
# Opens the Feeders window on this tab, or brings the open window to the front on it (lib/lumen/feederswin.py).
from __future__ import absolute_import, division, print_function

import os
import sys

_LIB = os.path.join(str(scripting.getScriptsDirectory().getParent()), "lumen", "lib")
if _LIB not in sys.path:
    sys.path.insert(0, _LIB)
import lumen.feederswin
reload(lumen.feederswin)

lumen.feederswin.show(scripting, machine, gui, "unfeed")
