# ImageView.paintComponent with a Jython overlay on a real SunGraphics2D (BufferedImage), Java 17:
# the overlay must get the public-interface wrapper (bench 2026-12-17: "Measure with camera..." window edge
# picture -> IllegalAccessException: ... cannot access class sun.java2d.SunGraphics2D).
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(sys.argv[0])), "..", "lib"))
from java.awt import BasicStroke, Color
from java.awt.image import BufferedImage
from lumen import zoomview

ok = [0, 0]
def check(name, cond, info=""):
    ok[1] += 1
    if cond:
        ok[0] += 1; print("[ OK ] " + name)
    else:
        print("[FAIL] " + name + " " + str(info))

img = BufferedImage(200, 120, BufferedImage.TYPE_INT_RGB)
calls = []
def overlay(g, k):
    g.setStroke(BasicStroke(max(1.0, 2.0 / k)))          # the unfeed window-edge overlay calls, as written
    g.setColor(Color.RED)
    g.drawLine(0, 60, 200, 60)
    zoomview.cross(g, 100, 60, 10, Color.GREEN, k)       # helper on an already wrapped object
    calls.append(k)

view = zoomview.ImageView(img, overlay) if hasattr(zoomview, "ImageView") else None
check("ImageView class present", view is not None)
if view is not None:
    view.setSize(400, 260)
    out = BufferedImage(400, 260, BufferedImage.TYPE_INT_RGB)
    g = out.createGraphics()
    check("test graphics is the internal class", "SunGraphics2D" in g.getClass().getName(), g.getClass().getName())
    err = None
    try:
        view.paintComponent(g)
    except Exception as e:
        err = e
    check("paint with a Jython overlay: no IllegalAccessException", err is None and calls, err)
    raw = BufferedImage(10, 10, BufferedImage.TYPE_INT_RGB).createGraphics()
    check("_G unwraps a wrapped graphics", zoomview._G(zoomview._G(raw))._g is raw)
print("%d/%d checks passed" % tuple(ok))
sys.exit(0 if ok[0] == ok[1] else 1)
