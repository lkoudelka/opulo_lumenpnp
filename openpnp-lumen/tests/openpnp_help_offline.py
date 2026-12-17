# -*- coding: utf-8 -*-
# Every Lumen tool opened headless (real OpenPnP classes, copy of the user's configuration, the test
# job, NO machine): every button / checkbox / input / table column must have a description, the
# folding help panel must open; windows rendered to PNG for review.
import os
import sys

HERE = os.path.dirname(os.path.abspath(sys.argv[0]))
ROOT = os.path.join(HERE, "..")
sandbox, jobfile, outdir = sys.argv[1], sys.argv[2], sys.argv[3]
os.makedirs(os.path.join(sandbox, "lumen"))
os.symlink(os.path.join(ROOT, "lib"), os.path.join(sandbox, "lumen", "lib"))
sys.path.insert(0, os.path.join(ROOT, "lib"))
from java.awt.image import BufferedImage
from java.awt import Dimension
from java.io import File
from java.lang import System as S
from javax.imageio import ImageIO
from org.openpnp.model import Configuration
Configuration.initialize(File(sandbox))
Configuration.get().load()
machine = Configuration.get().getMachine()
job = Configuration.get().loadJob(File(jobfile))
from lumen import helptext, uihelp
results = []


def check(name, cond, detail=""):
    results.append(bool(cond))
    S.out.println("  [%s] %s %s" % ("PASS" if cond else "FAIL", name, detail))


class Frame(object):
    instances = []

    def __init__(self, t=""):
        self.title, self.content, self.visible = t, None, False
        Frame.instances.append(self)

    def setContentPane(self, c):
        self.content = c

    def getContentPane(self):
        return self.content

    def setVisible(self, v):
        self.visible = v

    def __getattr__(self, n):
        return lambda *a, **k: None


class Pane(object):
    OK_OPTION = YES_OPTION = 0
    NO_OPTION = 1
    OK_CANCEL_OPTION = YES_NO_OPTION = 2
    PLAIN_MESSAGE = -1

    @classmethod
    def showMessageDialog(cls, *a):
        pass

    @classmethod
    def showConfirmDialog(cls, *a):
        return 1


class Scr(object):
    def getScriptsDirectory(self):
        return File(os.path.join(sandbox, "scripts"))


class Tab(object):
    def getJob(self):
        return job

    def getJobPlacementsPanel(self):
        return None


class G(object):
    def getJobTab(self):
        return Tab()


def _exec(code, g):
    exec code in g


def layout(c):
    c.doLayout()
    for k in c.getComponents():
        layout(k)


def render(panel, name):
    d = panel.getPreferredSize()
    panel.setSize(d)
    layout(panel)
    img = BufferedImage(d.width, d.height, BufferedImage.TYPE_INT_RGB)
    g2 = img.createGraphics()
    panel.paint(g2)
    from java.awt import Graphics2D
    Graphics2D.dispose(g2)
    p = os.path.join(outdir, name)
    ImageIO.write(img, "png", File(p))
    return p


FEEDERS = "Feeders window"          # lib/lumen/feederswin.py, opened by the 4 menu entries in 2 Feeders
TOOLS = [(FEEDERS, "feeders"), ("1 Prepare job/3 Measure board Z.py", "board_z"), ("4 Machine setup/Calibrate nozzle offsets.py", "nozzle_cal"),
         ("3 After job/Inspect placements.py", "inspection"), ("2 Feeders/Update feeder firmware.py", "firmware_update"),
         ("1 Prepare job/1 Check job parts and feeders.py", "job_readiness"), ("3 After job/Last placements.py", "last_placements"), ("1 Prepare job/2 Set pin 1 orientation.py", "orientation"),
         ("3 After job/Learn pick offsets (lumen profile).py", "pick_learning"), ("1 Prepare job/4 Machine checklist before job.py", "preflight"),
         ("4 Machine setup/Calibrate machine (V4.1 guide).py", "machine_cal"), ("4 Machine setup/Camera views.py", "camera_views")]
OBJS = {}
def load_tool(script):
    """(globals, class name) of a menu script's window; the Feeders window is a module (its globals = the module's)."""
    g = {"__name__": "__main__", "scripting": Scr(), "machine": machine, "gui": G()}
    if script == FEEDERS:
        import lumen.feederswin as fw
        reload(fw)
        for k in ("scripting", "machine", "gui"):
            fw.__dict__[k] = g[k]
        return fw.__dict__, "PartCheck"
    src = open(os.path.join(ROOT, "scripts", "Lumen", script)).read().rstrip().split("\n")
    _exec(compile("\n".join(src[:-1]) + "\n", script, "exec"), g)
    return g, src[-1].replace("()", "").strip()


for script, key in TOOLS:
    Frame.instances = []
    try:
        g, cls = load_tool(script)
        g["JFrame"] = Frame
        g["JOptionPane"] = Pane
        g["oppnp"].JOptionPane = Pane
        obj = g[cls]()
        OBJS[script] = (g, obj)
    except Exception as e:
        check("%s opens" % script, False, e)
        continue
    fr = Frame.instances[0]
    content = fr.content
    miss = uihelp.missing(content, key)
    check("%-30s every option / button / input / column described" % script, not miss, miss[:6])
    hp = [c for c in uihelp._walk(content) if hasattr(c, "getClientProperty") and c.getClientProperty("lumen.help.toggle")]
    ok = False
    if hp:
        btn = hp[0].getClientProperty("lumen.help.toggle")
        sp = hp[0].getClientProperty("lumen.help.text")
        btn.doClick()
        ok = sp.isVisible() and btn.getText().startswith(u"▾")
        if script in (FEEDERS, "1 Prepare job/3 Measure board Z.py"):
            render(content, "help-%s-open.png" % key)
        btn.doClick()
        ok = ok and not sp.isVisible()
    check("%-30s help panel opens and closes" % script, ok)
    if script == "4 Machine setup/Calibrate machine (V4.1 guide).py":
        render(content, "machine_cal-steps.png")
        obj.show_question("Change the nozzle tip by hand",
                          "<p>OpenPnP moved N1 to the tip change position.</p><p><b>Please perform a manual nozzle tip N045 "
                          "unload from nozzle N1 and a manual nozzle tip N08 load on nozzle N1 now.</b></p><p>Pull the old "
                          "tip straight down, put it into its holder slot, push the new tip on until it sits straight. "
                          "Then press <i>Done</i>.</p>", ["cal-tip-swap.png"], ["Done", "Cancel"])
        btns = [c.getText() for c in uihelp._walk(obj.right) if c.getClass().getSimpleName() == "JButton"]
        pics = [c for c in uihelp._walk(obj.right) if c.getClass().getSimpleName() == "JLabel" and c.getIcon() is not None]
        check("calibration question shows its picture and buttons", btns == ["Done", "Cancel"] and len(pics) == 1, (btns, len(pics)))
        render(content, "machine_cal-ask.png")
        obj.show_step()
        # a run goes at 50 % machine speed, the previous speed comes back afterwards (worker of the real script)
        speeds = []

        class _Cal(object):
            opt = None

            def run(self, k):
                speeds.append(machine.getSpeed())
                return "ok"
        g_mc = g
        _orig_cr, _orig_rmt = g_mc["oppnp"].confirm_ready, g_mc["oppnp"].run_machine_task
        g_mc["oppnp"].confirm_ready = lambda *a: True
        g_mc["oppnp"].run_machine_task = lambda m, fn: None              # the final safe Z move: no motion offline
        obj.cal = _Cal()
        _homed0, _speed0 = machine.isHomed(), machine.getSpeed()
        machine.setHomed(True)
        machine.setSpeed(0.98)
        last = len(g_mc["machinecal"].STEPS) - 1
        obj.table.setRowSelectionInterval(last, last)
        obj.start(False)
        import time as _t
        _end = _t.time() + 20
        while obj.busy and _t.time() < _end:
            _t.sleep(0.05)
        check("machine calibration: a step runs at 50 % speed, 98 % restored after the run",
              speeds == [0.5] and abs(machine.getSpeed() - 0.98) < 1e-9, (speeds, machine.getSpeed()))
        machine.setHomed(_homed0)
        machine.setSpeed(_speed0)
        obj.cal = None
        g_mc["oppnp"].confirm_ready, g_mc["oppnp"].run_machine_task = _orig_cr, _orig_rmt
    if script == FEEDERS:
        render(content, "help-%s-closed.png" % key)
        tips = [c.getToolTipText() for c in uihelp._walk(content) if hasattr(c, "getText") and unicode(c.getText()).startswith(u"return fails")]
        check("example tooltip (return fails option) is the concrete text", tips and "Off (default)" in tips[0], tips[:1])
        hdr = [c for c in uihelp._walk(content) if c.getClass().getSimpleName() == "JTable"][0].getTableHeader()
        check("table header visible in the scroll pane (column tips)", hdr.isShowing() or hdr.getParent() is not None, hdr.getParent())
    if script == FEEDERS and len(obj.opt_model.rows) >= 2:
        import json as _j
        from java.lang import Integer as _I
        sf = os.path.join(sandbox, "lumen", "settings.json")
        rows = obj.opt_model.rows
        obj.tabs.setSelectedIndex(1)
        obj.opt_table.setRowSelectionInterval(0, 1)
        r0 = obj.opt_table.convertRowIndexToModel(0)
        obj.opt_model.setValueAt(_I(2), r0, 4)
        obj.opt_model.setValueAt("discard + pick again", r0, 10)
        d = _j.load(open(sf))
        hw = [obj.opt_model.rows[obj.opt_table.convertRowIndexToModel(i)]["hwid"] for i in (0, 1)]
        own = [d.get("feeder_options", {}).get(h, {}) for h in hw]
        check("options tab: edit with 2 rows highlighted -> own value for both", all(o.get("every") == 2 and o.get("action") == "discard"
                                                                                   for o in own), own)
        others = [x["hwid"] for x in rows if x["hwid"] not in hw]
        check("other feeders unchanged (defaults)", all(h not in d.get("feeder_options", {}) for h in others), len(others))
        shown = [str(obj.opt_model.getValueAt(r0, c)) for c in (4, 10, 12)]
        check("table shows the own values", shown == ["2", "discard + pick again", "own: action, every"], shown)
        obj.opt_table.setRowSelectionInterval(0, 0)
        obj.opt_model.setValueAt(_I(0), r0, 4)
        check("invalid value (every 0) refused, old value kept", _j.load(open(sf))["feeder_options"][hw[0]]["every"] == 2)
        obj.opt_model.setValueAt(True, r0, 3)
        obj.opt_table.setRowSelectionInterval(0, 1)
        render(content, "help-part_check-options.png")
        obj.reset_highlighted()
        d = _j.load(open(sf))
        check("reset highlighted: back to defaults, 'While feeding' tick kept",
              d.get("feeder_options", {}).get(hw[0]) == {"watch": True} and hw[1] not in d.get("feeder_options", {}),
              d.get("feeder_options"))
        obj.every.setText("4")
        obj.save_defaults()
        d = _j.load(open(sf))
        check("Save defaults: feedwatch / pickvac defaults stored, own values kept", d["feedwatch"]["every"] == 4
              and d["feeder_options"].get(hw[0]) == {"watch": True} and str(obj.opt_model.getValueAt(r0, 4)) == "4",
              (d["feedwatch"], d["feeder_options"].get(hw[0]), str(obj.opt_model.getValueAt(r0, 4))))
    if script == "1 Prepare job/2 Set pin 1 orientation.py" and obj.model.rows:
        obj.table.setRowSelectionInterval(0, 0)
        Frame.instances = []
        dlg = obj.check()
        if Frame.instances:
            m2 = uihelp.missing(Frame.instances[0].content, "orientation_check")
            check("Orientation check dialog described", not m2, m2[:4])
# ---------------------------------------------------------------- zoom / pan (lumen.zoomview) and its users
from java.awt import Color as _C
from java.awt.image import BufferedImage as _BI
from javax.swing import JPanel as _JP
from lumen import zoomview
p = _JP()
p.setSize(400, 300)
zp = zoomview.ZoomPan(p)
before = zp.to_view(100, 80)
zp.wheel(100, 80, -3)                                    # zoom in 1.25^3 at (100, 80)
after = zp.to_view(100, 80)
check("zoom: wheel zooms in and keeps the point under the pointer", abs(zp.scale() - 1.953125) < 1e-6
      and abs(after[0] - before[0]) < 1e-6 and abs(after[1] - before[1]) < 1e-6, (zp.scale(), after))
x2 = zp.to_view(300, 200)
check("zoom: other points map back through the zoom", abs(x2[0] - (100 + 200 / 1.953125)) < 1e-6, x2)
zp.drag(-5000, -5000)
check("zoom: drag is kept inside the picture", zp.to_view(400, 300)[0] <= 400.0001 and zp.to_view(400, 300)[1] <= 300.0001,
      zp.to_view(400, 300))
zp.reset()
check("zoom: right click (reset) = fit", zp.scale() == 1.0 and zp.to_view(10, 20) == (10.0, 20.0))
img = _BI(200, 100, _BI.TYPE_INT_RGB)
v = zoomview.ImageView(img)
v.setSize(400, 218)                                      # 18 px status line
check("image view: centre of the panel = centre of the image", v.to_image(200, 100) == (100.0, 50.0), v.to_image(200, 100))
v.zp.wheel(300, 150, -2)
ip = v.to_image(300, 150)
check("image view: zoomed click -> the same image pixel as before zooming", abs(ip[0] - 150) < 1e-6 and abs(ip[1] - 75) < 1e-6, ip)

g_o, o_obj = OBJS["1 Prepare job/2 Set pin 1 orientation.py"]
sq = g_o["DotSquare"]("t", "s", None)
sq.setSize(320, 380)
mx, my = sq.mark_xy("TR") if "TR" in g_o["POS"] else sq.mark_xy(list(g_o["POS"])[0])
corner = "TR" if "TR" in g_o["POS"] else list(g_o["POS"])[0]
sq.zp.wheel(mx, my, -6)                                  # zoom in on that corner
sx, sy = mx, my                                          # the corner stays under the pointer
sq.click(*sq.zp.to_view(sx, sy))
check("test placement photo: zoomed in, a click on a corner sets that corner", sq.dot == corner, (sq.dot, corner))
render(sq, "zoom-dotsquare.png")

# test placement photo: whole camera frame behind the square; zoom OUT shows the rest of the frame
from java.awt import Graphics2D as _G2
fr = _BI(1280, 720, _BI.TYPE_INT_RGB)
gg = fr.createGraphics()
_G2.setColor(gg, _C(0, 0, 255)); _G2.fillRect(gg, 0, 0, 1280, 720)             # blue: outside the crop
_G2.setColor(gg, _C(0, 200, 0)); _G2.fillRect(gg, 640 - 150, 360 - 150, 300, 300)  # green: the 300 px crop
_G2.setColor(gg, _C(255, 0, 0)); _G2.fillRect(gg, 630, 350, 20, 20)              # red: the centre
_G2.dispose(gg)
sq2 = g_o["DotSquare"]("t", "s", None)
sq2.setSize(320, 380)
sq2.photo, sq2.photo_px = fr, 300


def _px(panel, x, y):
    im = _BI(320, 380, _BI.TYPE_INT_RGB)
    g2 = im.createGraphics()
    panel.paint(g2)
    _G2.dispose(g2)
    c = _C(im.getRGB(int(x), int(y)))
    return (c.getRed() > 150, c.getGreen() > 150, c.getBlue() > 150)


cx, cy, s = sq2.geometry()
check("photo: the crop fills the square (centre red, inside green)",
      _px(sq2, cx, cy) == (True, False, False) and _px(sq2, cx + s * 0.45, cy) == (False, True, False),
      (_px(sq2, cx, cy), _px(sq2, cx + s * 0.45, cy)))
for _ in range(20):
    sq2.zp.wheel(10, 10, 1)                                   # zoom out (pointer anywhere)
check("photo: zoom out goes below the fit, down to 0.1x", abs(sq2.zp.scale() - 0.1) < 1e-6, sq2.zp.scale())
check("photo: zoomed out around the square centre", max(abs(a - b) for a, b in zip(sq2.zp.to_view(cx, cy), (cx, cy))) < 1e-6)
# at 0.1x: crop half = 150 * s/300 * 0.1 (~12 px), frame half = 640 * s/300 * 0.1 (~53 px)
check("photo: zoomed out, the frame outside the crop is visible", _px(sq2, cx + s * 0.12, cy) == (False, False, True),
      _px(sq2, cx + s * 0.12, cy))
corner2 = list(g_o["POS"])[0]
m2x, m2y = sq2.mark_xy(corner2)
sx2, sy2 = cx + (m2x - cx) * 0.1, cy + (m2y - cy) * 0.1      # where that corner is drawn at 0.1x
sq2.click(*sq2.zp.to_view(sx2, sy2))
check("photo: zoomed out, a click on a corner still sets that corner", sq2.dot == corner2, (sq2.dot, corner2))
sq2.zp.wheel(cx, cy, -1)
check("photo: wheel zooms back in from below the fit", abs(sq2.zp.scale() - 0.125) < 1e-6, sq2.zp.scale())
render(sq2, "zoom-out-dotsquare.png")
sh = zoomview.Shrunk()
big = _BI(1000, 600, _BI.TYPE_INT_RGB)
pic, f = sh.get(big, 0.2)
check("sharp shrink: 0.2x is drawn from a 1/4 copy (step-wise halving, not every 5th pixel)",
      f == 0.25 and pic.getWidth() == 250 and 0.5 <= 0.2 / f <= 1.0, (f, pic.getWidth()))
check("sharp shrink: 1:1 and larger use the picture itself", sh.get(big, 1.0) == (big, 1.0) and sh.get(big, 3.0)[0] is big)
check("sharp shrink: copies are kept (no work per repaint)", sh.get(big, 0.2)[0] is pic)
sq2.zp.reset()

# Feeder Part Check: only the open job's feeders, offset set by hand in the photo
g_p, pc = OBJS[FEEDERS]
jp = g_p["job_part_ids"](G())
pc.job_only.setSelected(True)
pc.apply_filter()
vis = pc.table.getRowCount()
want = len([x for x in pc.model.rows if x["feeder"].getPart() is not None and str(x["feeder"].getPart().getId()) in jp])
check("part check: 'only feeders of the open job' shows exactly the job's feeders", vis == want and 0 < vis < len(pc.model.rows),
      (vis, want, len(pc.model.rows)))
pc.select(lambda x: True)
shown_photon = len([x for x in pc.model.rows if pc.shown(x) and x["photon"]])
check("part check: Select all with the filter ticks only the shown Photon feeders (others: camera round only)",
      len(pc.selected()) == shown_photon and shown_photon > 0, (len(pc.selected()), shown_photon, vis))
pc.job_only.setSelected(False)
pc.apply_filter()
check("part check: filter off shows all feeders again", pc.table.getRowCount() == len(pc.model.rows))
row = pc.model.rows[0]
f0 = row["feeder"]
f0.setSlotAddress(3)                                     # offline: no bus; slot 3 has a location in this config
shot = _BI(1000, 600, _BI.TYPE_INT_RGB)
from javax.imageio import ImageIO as _IO
from java.io import File as _F
ppath = os.path.join(outdir, "fake-check.png")
_IO.write(shot, "png", _F(ppath))
row["res"] = {"error": "no sprocket holes found", "image": ppath, "upp": (0.01, 0.01), "size": (1000, 600), "slot": 1}
row["status"] = g_p["verdict"](row["res"])
check("part check: NOT FOUND points to 'Set offset by hand'", "Set offset by hand" in row["status"], row["status"])
pc.tabs.setSelectedIndex(0)
pc.table.setRowSelectionInterval(pc.table.convertRowIndexToView(0), pc.table.convertRowIndexToView(0))
created = []
zoomview.JFrame = lambda t: (created.append(Frame(t)) or created[-1])
g_p["JOptionPane"].showConfirmDialog = classmethod(lambda cls, *a: 0)
before = f0.getPickLocation()
pc.hand_offset()
win = created[-1] if created else None
views = [c for c in uihelp._walk(win.content) if isinstance(c, zoomview.ImageView)] if win else []
if views:
    hv = views[0]
    hv.on_click(500 + 30, 300 - 50)                      # 0.30 mm right, 0.50 mm up of the pick location
    apply_btn = [c for c in uihelp._walk(win.content) if hasattr(c, "getText") and c.getText() == "Apply this offset"][0]
    apply_btn.doClick()
after = f0.getPickLocation()
d = (after.getX() - before.getX(), after.getY() - before.getY())
check("part check: click in the photo + Apply moves the pick location by the clicked offset",
      abs(d[0] - 0.30) < 1e-6 and abs(d[1] - 0.50) < 1e-6 and row["status"].startswith("offset set by hand"), (d, row.get("status")))


def _hand_window(click_px):
    created[:] = []
    i0 = pc.table.convertRowIndexToView(0)
    pc.table.setRowSelectionInterval(i0, i0)
    pc.hand_offset()
    w = created[-1]
    v = [c for c in uihelp._walk(w.content) if isinstance(c, zoomview.ImageView)][0]
    if click_px:
        v.on_click(*click_px)
    return w, v


def _press(w, label):
    [c for c in uihelp._walk(w.content) if hasattr(c, "getText") and c.getText() == label][0].doClick()


from javax.swing import SwingUtilities as _SU0
from java.lang import Runnable as _R0
class _Flush(_R0):
    def run(self):
        pass
row["res"]["pick"] = [before.getX(), before.getY(), before.getZ(), 0.0]   # the check photo was taken at the old pick
p1 = f0.getPickLocation()
w, v = _hand_window((500 + 30, 300 - 50))                 # the SAME pocket again, on the same (old) photo
_press(w, "Apply this offset")
p2 = f0.getPickLocation()
check("hand offset: the same click on the same photo after Apply does not move again (absolute, not +0.3/+0.5 twice)",
      abs(p2.getX() - p1.getX()) < 1e-6 and abs(p2.getY() - p1.getY()) < 1e-6, (p2.getX() - p1.getX(), p2.getY() - p1.getY()))
w, v = _hand_window((500 + 800, 300))                      # 8 mm right: was refused (max 2 mm)
_press(w, "Apply this offset")
p3 = f0.getPickLocation()
check("hand offset: no 2 mm limit (8 mm applied after the confirmation)", abs(p3.getX() - (before.getX() + 8.0)) < 1e-6,
      p3.getX() - before.getX())
shots = []
newshot = _BI(800, 400, _BI.TYPE_INT_RGB)
g_p["feedercheck"].photo_at = lambda m, x, y, z: (shots.append((x, y, z)) or (newshot, (0.02, 0.02)))
g_p["oppnp"].run_machine_task = lambda m, fn: fn()
g_p["oppnp"].confirm_ready = lambda *a: True
g_p["oppnp"].in_background = lambda fn: fn()
_homed = machine.isHomed()
machine.setHomed(True)
w, v = _hand_window((500 - 200, 300 + 100))                # 2 mm left, 1 mm down of the photo centre (old pick)
_press(w, "Camera here (new photo)")
_SU0.invokeAndWait(_Flush())
check("hand offset: Camera here takes the new photo at the clicked point (absolute)",
      len(shots) == 1 and abs(shots[0][0] - (before.getX() - 2.0)) < 1e-6 and abs(shots[0][1] - (before.getY() - 1.0)) < 1e-6
      and v.image is newshot, shots)
v.on_click(400 + 25, 200)                                 # 0.5 mm right of the NEW photo centre (upp 0.02)
_press(w, "Apply this offset")
p4 = f0.getPickLocation()
check("hand offset: a click in the new photo sets the pick location there",
      abs(p4.getX() - (before.getX() - 1.5)) < 1e-6 and abs(p4.getY() - (before.getY() - 1.0)) < 1e-6,
      (p4.getX() - before.getX(), p4.getY() - before.getY()))
w, v = _hand_window(None)
_press(w, "Camera to slot location")
_SU0.invokeAndWait(_Flush())
sx = g_p["feedercheck"].slot_xy(f0)
check("hand offset: Camera to slot location photographs the feeder's slot location",
      sx is not None and len(shots) == 2 and abs(shots[1][0] - sx[0]) < 1e-6 and abs(shots[1][1] - sx[1]) < 1e-6, (sx, shots))
_fc = g_p["feedercheck"]
_hits = [{"x": 400 + 50, "y": 200 - 25, "r": 25, "sides": 2, "side_mm": [2.0, 2.0]},     # 1.0 mm right, 0.5 mm up
         {"x": 400, "y": 200, "r": 25, "sides": 2, "side_mm": [2.0, 2.0]}]              # recentred: in the middle
_orig_fid = _fc.tapevision.fiducial_java
_fc.tapevision.fiducial_java = lambda img, upp: _hits.pop(0) if _hits else None
pk = f0.getPickLocation()
nom = _fc.fiducial_nominal((pk.getX(), pk.getY()), _fc.nose_sign(pk.getY(), row["res"], _fc.all_slot_ys(machine)))
w, v = _hand_window(None)
_press(w, "Camera to feeder fiducial")
_SU0.invokeAndWait(_Flush())
txt = " ".join(v.info.getText().split())                 # (an HTML pane: wrapped lines)
check("hand offset: Camera to feeder fiducial goes to the CAD position (13 mm towards the nose), then centres on the mark",
      len(shots) == 4 and abs(shots[2][0] - nom[0]) < 1e-6 and abs(shots[2][1] - nom[1]) < 1e-6
      and abs(shots[3][0] - (nom[0] + 1.0)) < 1e-6 and abs(shots[3][1] - (nom[1] + 0.5)) < 1e-6
      and abs(abs(nom[1] - pk.getY()) - 13.15) < 1e-6, (nom, shots[2:]))
check("hand offset: the found fiducial and the pick location's distance from it are shown",
      "Feeder fiducial" in txt and "%+.2f / %+.2f" % (pk.getX() - nom[0] - 1.0, pk.getY() - nom[1] - 0.5) in txt, txt)
w, v = _hand_window(None)
_press(w, "Camera to feeder fiducial")                     # nothing recognised
_SU0.invokeAndWait(_Flush())
check("hand offset: fiducial not recognised -> says so, photo at the CAD position (click + Camera here)",
      "not recognised" in v.info.getText() and len(shots) == 5, v.info.getText())
_fc.tapevision.fiducial_java = _orig_fid
machine.setHomed(_homed)

# Feeder Assistant: Look at this feeder (camera) - synthetic camera picture
fa = pc.assign                                            # Feeders, tab 'Assign feeders'
g_a = type(fa).__init__.im_func.func_globals
fa.ptable.setRowSelectionInterval(0, 0)
fa.show_feeders()
fr_i = [i for i, r in enumerate(fa.fmodel.rows) if not r.get("sep")][0]
fa.ftable.setRowSelectionInterval(fr_i, fr_i)
cam = _BI(800, 500, _BI.TYPE_INT_RGB)
g_a["feedercheck"].look = lambda m, f: (cam, (0.0108, 0.0108), f.getPickLocation())
g_a["oppnp"].run_machine_task = lambda m, fn: fn()
g_a["oppnp"].confirm_ready = lambda *a: True
g_a["oppnp"].in_background = lambda fn: fn()
from javax.swing import SwingUtilities as _SU
from java.lang import Runnable as _R
class _Now(_R):
    def run(self):
        pass
created[:] = []
fa.look()
_SU.invokeAndWait(_Now())
_SU.invokeAndWait(_Now())
lw = [w for w in created if "intended component" in w.title]
check("feeder assistant: 'Look at this feeder' opens the zoomable camera picture with the job part", len(lw) == 1 and
      any(isinstance(c, zoomview.ImageView) for c in uihelp._walk(lw[0].content)), [w.title for w in created])
if lw:
    lw[0].content.setPreferredSize(Dimension(1000, 700))
    render(lw[0].content, "feeder-assist-look.png")

# The scripts' module level through OpenPnP's own script engine (JSR-223, like Scripts > Lumen > ...):
# there globals() is a Java scope object, not a dict (Preflight crashed on globals().items(), 2026-11-25).
from javax.script import ScriptEngineManager, SimpleBindings
eng = ScriptEngineManager().getEngineByExtension("py")
LAUNCHERS = sorted(os.listdir(os.path.join(ROOT, "scripts", "Lumen", "2 Feeders")))
ENGINE_SCRIPTS = [s_ for s_, k_ in TOOLS if s_ != FEEDERS] + ["2 Feeders/" + n for n in LAUNCHERS if n != "Update feeder firmware.py"]
for script in ENGINE_SCRIPTS:
    src = open(os.path.join(ROOT, "scripts", "Lumen", script)).read().rstrip().split("\n")
    b = SimpleBindings()
    b.put("scripting", Scr())
    b.put("machine", machine)
    b.put("gui", G())
    try:
        eng.eval("\n".join(src[:-1]) + "\n", b)
        check("%-30s module level runs in OpenPnP's script engine" % script, True)
    except Exception as e:
        check("%-30s module level runs in OpenPnP's script engine" % script, False, str(e)[:200])

# Scripts > Lumen > 2 Feeders: one menu entry per tab of the one Feeders window
g_f, fw_obj = OBJS[FEEDERS]
titles = [str(fw_obj.tabs.getTitleAt(i)) for i in range(fw_obj.tabs.getTabCount())]
check("Feeders tabs = the menu entries in 2 Feeders", sorted(t + ".py" for t in titles) == sorted(
    n for n in LAUNCHERS if n != "Update feeder firmware.py"), (titles, LAUNCHERS))
launch = {}
for n in LAUNCHERS:
    last = open(os.path.join(ROOT, "scripts", "Lumen", "2 Feeders", n)).read().rstrip().split("\n")[-1]
    if "feederswin.show" in last:
        launch[n[:-3]] = last.split('"')[1]
check("each menu entry opens its own tab", all(g_f["TAB_TITLE"].get(k) == t for t, k in launch.items()) and len(launch) == 4,
      launch)
sel = []
for t, k in sorted(launch.items()):
    fw_obj.focus(k)
    sel.append(str(fw_obj.tabs.getTitleAt(fw_obj.tabs.getSelectedIndex())) == t)
check("focus(tab) shows that tab", all(sel) and len(sel) == 4, sel)
_ow = g_f["open_window"]
g_f["open_window"] = lambda: fw_obj
Frame.instances = []
again = g_f["show"](Scr(), machine, G(), "unfeed")
check("a second menu entry reuses the open window (no new window, its tab shown)",
      again is fw_obj and not Frame.instances and fw_obj.tabs.getSelectedIndex() == titles.index(g_f["TAB_TITLE"]["unfeed"]))
g_f["open_window"] = _ow

# bench 2026-12-16: on the Unfeed tab, Camera to feeder / Identify asked for a row although one was clicked
msgs = []
_smd = Pane.showMessageDialog
Pane.showMessageDialog = classmethod(lambda cls, *a: msgs.append(unicode(a[1]) if len(a) > 1 else u""))
pfs = [x["feeder"] for x in fw_obj.model.rows if x.get("photon")]
uf = fw_obj.unfeed
uf.model.rows = [{"uuid": "AA" * 12, "addr": 7, "feeder": pfs[0] if pfs else None, "name": "row with feeder", "sel": False,
                  "movable": True, "state": "", "action": ""},
                 {"uuid": "BB" * 12, "addr": 9, "feeder": None, "name": "slot 9 (not in OpenPnP)", "sel": False,
                  "movable": True, "state": "", "action": ""}]
uf.model.fireTableDataChanged()
fw_obj.focus("unfeed")
fw_obj.table.clearSelection()
uf.table.setRowSelectionInterval(1, 1)
del msgs[:]
c = fw_obj.clicked()
check("Unfeed tab: the clicked row of THIS tab is used (no 'click a row' message)",
      c is not None and c["uuid"] == "BB" * 12 and c["addr"] == 9 and c["feeder"] is None and not msgs, (c, msgs))
fw_obj.go_to()
check("Unfeed tab: Camera to feeder on a feeder not set up in OpenPnP says why (no pick location)",
      msgs and "not set up in OpenPnP" in msgs[-1], msgs[-1:])
uf.table.clearSelection()
del msgs[:]
check("Unfeed tab, nothing clicked: asks for a row", fw_obj.clicked() is None and msgs and "Click a feeder row" in msgs[-1])
fw_obj.focus("check")

# bench 2026-12-16: the check's words and the unfed guard
V = g_f["verdict"]
base = {"pocket_dx": 0.02, "pocket_dy": 0.03, "part_at_pick": False}
v1 = V(dict(base, next_part=1, empty_behind=0))
v2 = V(dict(base, next_part=2, empty_behind=1))
v3 = V(dict(base, next_part=2, empty_behind=1, pocket_dx=0.8), "unfed 3.0 mm")
check("empty pick pocket + next part 1 pocket behind = OK (normal after a pick), not a fault", v1.startswith("OK") and "ready" in v1, v1)
check("1 empty pocket before the next part: TAPE BEHIND, the next feed brings no part", v2.startswith("TAPE BEHIND") and "1 feed" in v2, v2)
check("unfed tape: restore first, no 'Apply offset' offered", "RESTORE IT FIRST" in v3.upper() and "(Apply offset)" not in v3, v3)
v4 = V(dict(base, part_at_pick=None, pocket_dy=1.12, ambiguous=True, configured_pitch=8))
check("8 mm pitch, no pocket seen (bench slot 2): no 'Apply offset', look at the photo",
      "web between two pockets" in v4 and "(Apply offset)" not in v4, v4)
if pfs:
    f0 = pfs[0]
    hw = str(f0.getHardwareId()).upper()
    uf.store.add(hw, 30, addr=7, name="test")
    row0 = [x for x in fw_obj.model.rows if x["feeder"] is f0][0]
    row0["res"] = {"pocket_dx": 0.5, "pocket_dy": 0.0}
    for x in fw_obj.model.rows:
        x["sel"] = x is row0
    before = f0.getPickLocation()
    del msgs[:]
    _scd = Pane.showConfirmDialog
    Pane.showConfirmDialog = classmethod(lambda cls, *a: 0)
    fw_obj.apply()
    Pane.showConfirmDialog = _scd
    check("Apply offset refuses a feeder whose tape is unfed (pick location unchanged, says restore first)",
          f0.getPickLocation().equals(before) and msgs and "restore them first" in msgs[-1], (fw_obj.unfed_text(f0), msgs[-1:]))
    uf.store.forget(hw)
    row0["sel"] = False
Pane.showMessageDialog = _smd
S.out.println("\n%d/%d checks passed" % (sum(results), len(results)))
S.exit(0 if all(results) else 1)
