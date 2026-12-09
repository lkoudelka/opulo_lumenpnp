# Scripts > Lumen > Camera Views
#
# Named camera settings per camera (lib/lumen/camviews.py, ~/.openpnp2/lumen/camera-views.json):
# - "machine view": the camera as configured for machine vision (saved from the camera the first time);
# - "human view": natural colours for a person (device defaults, automatic white balance / exposure), used for the
#   test-placement photo shown to you; tune it in OpenPnP's Device Settings and save it here;
# - more views under any name.
# Apply / Back to machine view / Save camera settings as... / Delete / Test photo.  The camera itself does not move.
# Leave the camera in the machine view: OpenPnP stores the camera settings in machine.xml on exit (a camera left
# in another view is put back at the next start, Events/Startup.py).
from __future__ import absolute_import, division, print_function

import os
import sys

_LIB = os.path.join(str(scripting.getScriptsDirectory().getParent()), "lumen", "lib")
if _LIB not in sys.path:
    sys.path.insert(0, _LIB)
import lumen.oppnp
import lumen.helptext
import lumen.uihelp
import lumen.camviews
import lumen.zoomview
reload(lumen.oppnp)
reload(lumen.helptext)
reload(lumen.uihelp)
reload(lumen.camviews)
reload(lumen.zoomview)
from lumen import camviews as cv, oppnp, zoomview
from lumen.oppnp import JavaException

from java.awt import BorderLayout, Dimension, FlowLayout, Font
from java.awt.event import WindowAdapter
from javax.swing import (BorderFactory, DefaultListModel, JButton, JComboBox, JFrame, JLabel, JList, JOptionPane,
                         JPanel, JScrollPane, JTextArea, ListSelectionModel, WindowConstants)

OFF = "(off: the machine view photo only)"


def _cameras():
    out = list(machine.getCameras())
    for h in machine.getHeads():
        out += [c for c in h.getCameras() if c not in out]
    return out


class _Closing(WindowAdapter):
    def __init__(self, owner):
        WindowAdapter.__init__(self)
        self.owner = owner

    def windowClosing(self, e):
        self.owner.close()


class CameraViews(object):
    def __init__(self):
        self.log = oppnp.FileLog(scripting, "camera-views")
        self.store = cv.Store(oppnp.lumen_dir(scripting))
        self.cams = _cameras()
        f = self.frame = JFrame("Camera views")
        f.setDefaultCloseOperation(WindowConstants.DO_NOTHING_ON_CLOSE)
        f.addWindowListener(_Closing(self))
        root = JPanel(BorderLayout(6, 6))
        root.setBorder(BorderFactory.createEmptyBorder(8, 8, 8, 8))
        top = JPanel(FlowLayout(FlowLayout.LEFT))
        top.add(JLabel("Camera:"))
        self.cam = JComboBox([c.getName() for c in self.cams])
        top.add(self.cam)
        self.active = JLabel(" ")
        self.active.setFont(Font(Font.SANS_SERIF, Font.BOLD, 13))
        top.add(self.active)
        root.add(top, BorderLayout.NORTH)
        mid = JPanel(BorderLayout(6, 6))
        self.lm = DefaultListModel()
        self.list = JList(self.lm)
        self.list.setSelectionMode(ListSelectionModel.SINGLE_SELECTION)
        self.list.addListSelectionListener(lambda e: None if e.getValueIsAdjusting() else self.show())
        sp = JScrollPane(self.list)
        sp.setPreferredSize(Dimension(200, 300))
        mid.add(sp, BorderLayout.WEST)
        self.text = JTextArea(18, 70)
        self.text.setEditable(False)
        self.text.setFont(Font(Font.MONOSPACED, Font.PLAIN, 12))
        mid.add(JScrollPane(self.text), BorderLayout.CENTER)
        root.add(mid, BorderLayout.CENTER)
        south = JPanel(BorderLayout(4, 4))
        pv = JPanel(FlowLayout(FlowLayout.LEFT))
        pv.add(JLabel("Test placement photo for you:"))
        self.photo = JComboBox()
        pv.add(self.photo)
        south.add(pv, BorderLayout.NORTH)
        b = JPanel(FlowLayout(FlowLayout.RIGHT))
        for label, fn in (("Apply view", self.apply), ("Back to machine view", self.back),
                          ("Test photo", self.test_photo), ("Save camera settings as...", self.save_as),
                          ("Reset human view to defaults", self.reset_human), ("Delete view", self.delete),
                          ("Close", self.close)):
            b.add(JButton(label, actionPerformed=lambda e, fn=fn: fn()))
        south.add(b, BorderLayout.SOUTH)
        root.add(south, BorderLayout.SOUTH)
        self.cam.addActionListener(lambda e: self.refresh())
        self.photo.addActionListener(lambda e: self.photo_changed())
        f.setContentPane(lumen.uihelp.wrap(root, "camera_views"))
        top_cam = [i for i, c in enumerate(self.cams) if str(c.getLooking()) == "Down"]
        if top_cam:
            self.cam.setSelectedIndex(top_cam[0])
        self.refresh()
        f.pack()
        f.setLocationRelativeTo(gui)
        f.setVisible(True)

    # -- state -----------------------------------------------------------------------------------------------------
    def camera(self):
        i = self.cam.getSelectedIndex()
        return self.cams[i] if 0 <= i < len(self.cams) else None

    def refresh(self):
        c = self.camera()
        if c is None:
            return
        views = cv.ensure_views(self.store, c, self.log)
        keep = self.list.getSelectedValue()
        self.lm.clear()
        for n in [cv.MACHINE, cv.HUMAN] + sorted(v for v in views if v not in (cv.MACHINE, cv.HUMAN)):
            if n in views:
                self.lm.addElement(n)
        names = [self.lm.get(i) for i in range(self.lm.size())]
        self.list.setSelectedIndex(names.index(keep) if keep in names else 0)
        act = self.store.active(c.getName())
        self.active.setText("   now: %s%s" % (act, "" if act == cv.MACHINE else "  - go back to the machine view before work"))
        self._photo_busy = True
        try:
            self.photo.removeAllItems()
            all_views = set()
            for k in self.cams:
                all_views.update(self.store.views(k.getName()).keys())
            for n in [v for v in [cv.HUMAN] + sorted(all_views) if v != cv.MACHINE]:
                if n not in [self.photo.getItemAt(i) for i in range(self.photo.getItemCount())]:
                    self.photo.addItem(n)
            self.photo.addItem(OFF)
            self.photo.setSelectedItem(self.store.photo_view() or OFF)
        finally:
            self._photo_busy = False
        self.show()

    def show(self):
        c, n = self.camera(), self.list.getSelectedValue()
        if c is None or n is None:
            return
        views = self.store.views(c.getName())
        v = views.get(n, {})
        now = cv.snapshot(c)
        lines = ["%s - %s" % (c.getName(), n), ""]
        if not v.get("device"):
            lines.append("(this camera has no device settings: only OpenPnP's software colour balance)")
        for p in cv.DEVICE:
            if p in v.get("device", {}):
                lines.append("  %-22s %-8s camera now: %s" % (p, cv._text(v["device"][p]), cv._text(now["device"].get(p))))
        for p in cv.SOFTWARE:
            if p in v.get("software", {}):
                lines.append("  %-22s %-8.3g camera now: %.3g" % (p, v["software"][p], now["software"].get(p, 1.0)))
        diff = cv.differences(now, v)
        lines += ["", "Applying it changes: " + ("; ".join(diff) if diff else "nothing (the camera is in this view)")]
        self.text.setText("\n".join(lines))
        self.text.setCaretPosition(0)

    def photo_changed(self):
        if getattr(self, "_photo_busy", False):
            return
        v = self.photo.getSelectedItem()
        if v is None:
            return
        self.store.set_photo_view(None if v == OFF else str(v))
        self.log("test placement photo for the person: %s" % v)

    # -- actions ---------------------------------------------------------------------------------------------------
    def _switch(self, name):
        c = self.camera()
        try:
            cv.switch(self.store, c, name, self.log)
        except (Exception, JavaException) as e:
            JOptionPane.showMessageDialog(self.frame, "Not applied: %s" % e)
        self.refresh()

    def apply(self):
        n = self.list.getSelectedValue()
        if n:
            self._switch(n)

    def back(self):
        self._switch(cv.MACHINE)

    def save_as(self):
        c = self.camera()
        n = JOptionPane.showInputDialog(self.frame, "Save the settings the camera %s has NOW (e.g. tuned in Machine Setup > "
                                        "Cameras > %s > Device Settings) as view:" % (c.getName(), c.getName()),
                                        self.list.getSelectedValue() or cv.HUMAN)
        if not n or not n.strip():
            return
        n = n.strip()
        views = self.store.views(c.getName())
        if n in views and JOptionPane.showConfirmDialog(
                self.frame, "Replace the saved '%s'%s?" % (n, " - the camera settings every switch returns to" if n == cv.MACHINE
                                                         else ""), "Camera views", JOptionPane.YES_NO_OPTION) != JOptionPane.YES_OPTION:
            return
        views[n] = cv.snapshot(c)
        if n == cv.MACHINE or self.store.active(c.getName()) == n:
            self.store.cam(c.getName())["active"] = n
        self.store.save()
        self.log("camera %s: view '%s' saved from the camera" % (c.getName(), n))
        self.refresh()
        self.list.setSelectedValue(n, True)

    def reset_human(self):
        c = self.camera()
        views = self.store.views(c.getName())
        if cv.MACHINE not in views or not cv.has_device_settings(c):
            JOptionPane.showMessageDialog(self.frame, "This camera has no device settings.")
            return
        views[cv.HUMAN] = cv.human_default(cv.device_defaults(c), views[cv.MACHINE])
        self.store.save()
        self.log("camera %s: human view reset to the device defaults" % c.getName())
        self.refresh()

    def delete(self):
        c, n = self.camera(), self.list.getSelectedValue()
        if n in (None, cv.MACHINE):
            JOptionPane.showMessageDialog(self.frame, "The machine view is kept (Save camera settings as... replaces it).")
            return
        if self.store.active(c.getName()) == n:
            JOptionPane.showMessageDialog(self.frame, "Go back to the machine view first.")
            return
        del self.store.views(c.getName())[n]
        self.store.save()
        self.refresh()

    def test_photo(self):
        c, n = self.camera(), self.list.getSelectedValue()
        if n is None:
            return

        def work():
            try:
                img = oppnp.run_machine_task(machine, lambda: cv.with_view(self.store, c, n, c.settleAndCapture, self.log))
                img = zoomview.copy_image(img)
            except (Exception, JavaException) as e:
                oppnp.on_ui(lambda: JOptionPane.showMessageDialog(self.frame, "Test photo failed: %s" % e))
                return
            oppnp.on_ui(lambda: zoomview.image_window(
                "%s - %s" % (c.getName(), n), img, "Camera <b>%s</b> in <b>%s</b> (the camera is back in the view it "
                "had). Wheel = zoom, drag = pan, right click = fit." % (c.getName(), n), parent=self.frame))
        oppnp.in_background(work)

    def close(self):
        c = [k for k in self.cams if self.store.active(k.getName()) != cv.MACHINE]
        if c and JOptionPane.showConfirmDialog(
                self.frame, "%s not in the machine view. Go back to the machine view now?\n(Recommended: vision and the "
                "configuration saved on exit use the camera settings.)" % ", ".join(k.getName() for k in c),
                "Camera views", JOptionPane.YES_NO_OPTION) == JOptionPane.YES_OPTION:
            for k in c:
                try:
                    cv.switch(self.store, k, cv.MACHINE, self.log)
                except (Exception, JavaException) as e:
                    self.log("camera %s: machine view NOT put back: %s" % (k.getName(), e))
        self.frame.dispose()


CameraViews()
