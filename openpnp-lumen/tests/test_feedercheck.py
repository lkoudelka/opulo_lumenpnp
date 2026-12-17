#!/usr/bin/env python3
"""lib/lumen/feedercheck.py (CPython, pure parts): where the next part is, counted in pockets behind the pick pocket.
Pocket layout from the bench photo slot25-...-20261216-151918.png (paper tape, 0402, pitch 2 mm, 0.011 mm/px,
behind = down in the picture): pick pocket y 503 empty, 683 empty, 863 and 1043 with parts -> 1 empty pocket before
the next part (the tape was unfed; the pick location was then moved onto the part by hand)."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "lib"))
from lumen import feedercheck as fc  # noqa: E402

results = []


def check(name, cond, detail=""):
    results.append(bool(cond))
    print("  [%s] %s %s" % ("PASS" if cond else "FAIL", name, detail))


U, PITCH = 0.01105, 1.99
def pockets(parts):                                  # x 959, rows every pitch from y 143, part flags
    return [{"x": 959.0, "y": 143.0 + i * PITCH / U, "part": p} for i, p in enumerate(parts)]


pick = (959.6, 503.25)                               # 3rd pocket (index 2)
slot25 = pockets([False, False, False, False, True, True])
check("bench slot 25: 1 empty pocket before the next part -> the next feed brings no part",
      fc.next_part(slot25, pick, +1, U, PITCH) == (2, 1), fc.next_part(slot25, pick, +1, U, PITCH))
normal = pockets([False, False, False, True, True, True])
check("normal after a pick: pick pocket empty, next part 1 pocket behind", fc.next_part(normal, pick, +1, U, PITCH) == (1, 0))
at = pockets([False, False, True, True, True, True])
check("part at the pick pocket -> 0", fc.next_part(at, pick, +1, U, PITCH) == (0, 0))
check("behind = up in the picture (nose to -Y): the parts above count, those below do not",
      fc.next_part(pockets([True, False, False, False, False, False]), pick, -1, U, PITCH) == (2, 1))
check("no part seen behind: None and the empty pockets counted",
      fc.next_part(pockets([True, True, False, False, False, False]), pick, +1, U, PITCH) == (None, 3))
off = [dict(q, x=q["x"] + 200) for q in slot25]     # pockets of a neighbouring tape column (2.2 mm aside)
check("pockets of another column are ignored", fc.next_part(off, pick, +1, U, PITCH) == (None, 0))
gap = [q for i, q in enumerate(slot25) if i != 3]    # a pocket not detected: counted by distance, not by index
check("a pocket missed by the detection: still 2 pockets by distance", fc.next_part(gap, pick, +1, U, PITCH)[0] == 2)

print("\n%d of %d checks passed" % (sum(results), len(results)))
sys.exit(0 if all(results) else 1)
