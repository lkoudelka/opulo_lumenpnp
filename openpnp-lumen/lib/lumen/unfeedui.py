# -*- coding: utf-8 -*-
"""Feeders > Unfeed and restore tapes (lumen.unfeed): every Photon feeder on the bus, driven back slowly so the open parts
go under the cover, and forward again by the same distance.  The tab: self.panel (Jython / Swing)."""
from __future__ import absolute_import, division, print_function

import os

from lumen import feedercheck, oppnp, photon, unfeed, zoomview
from lumen.oppnp import JavaException

from java.awt import BasicStroke, BorderLayout, Color, Dimension, FlowLayout
from javax.swing import (BorderFactory, JButton, JCheckBox, JComboBox, JLabel, JOptionPane, JPanel, JScrollPane,
                         JTable, JTextField)
from javax.swing.table import AbstractTableModel

COLS = ("Move", "Addr", "Feeder", "Part", "Firmware", "State", "Last action", "Camera check")
ERRORS = (Exception, JavaException)


def enabled_flag(feeder):
    """The feeder's own Enabled tick.  PhotonFeeder.isEnabled() is the EFFECTIVE state (also false while its slot
    address / offset is unknown); remembering that could leave a feeder switched off for good."""
    try:
        from org.openpnp.spi.base import AbstractFeeder
        fld = AbstractFeeder.getDeclaredField("enabled")
        fld.setAccessible(True)
        return bool(fld.getBoolean(feeder))
    except ERRORS:
        return bool(feeder.isEnabled())


class Model(AbstractTableModel):
    def __init__(self):
        AbstractTableModel.__init__(self)
        self.rows = []

    def getRowCount(self):
        return len(self.rows)

    def getColumnCount(self):
        return len(COLS)

    def getColumnName(self, c):
        return COLS[c]

    def getColumnClass(self, c):
        from java.lang import Boolean, Object
        return Boolean if c == 0 else Object

    def isCellEditable(self, r, c):
        return c == 0

    def getValueAt(self, r, c):
        x = self.rows[r]
        return (x["sel"], x.get("addr") or "-", x["name"], x.get("part") or "", x.get("fw") or "", x["state"],
                x.get("action", ""), x.get("check", ""))[c]

    def setValueAt(self, v, r, c):
        if c == 0:
            self.rows[r]["sel"] = bool(v)


class Unfeed(object):
    def __init__(self, machine_, gui_, scripting_, frame):
        global machine, gui, scripting
        machine, gui, scripting = machine_, gui_, scripting_
        self.frame = frame
        self.log = oppnp.FileLog(scripting, "unfeed")
        self.store = unfeed.Store(oppnp.lumen_dir(scripting))
        self.save_dir = os.path.join(oppnp.lumen_dir(scripting), "feeder-check")
        self.model = Model()
        self.busy = False
        self.cancel = False
        st = self.store.settings()
        root = self.panel = JPanel(BorderLayout(6, 6))
        north = JPanel(BorderLayout(4, 4))
        self.info = JLabel("<html>Scan the bus. <b>Unfeed</b> drives the tape back slowly so the open parts go under the "
                           "feeder cover (before changing parts or taking feeders out); <b>Restore</b> drives it forward "
                           "by the same distance, ready to feed. The distance each feeder went back is saved.</html>")
        north.add(self.info, BorderLayout.NORTH)
        s1 = JPanel(FlowLayout(FlowLayout.LEFT))
        s1.add(JLabel("Unfeed distance [mm]:"))
        self.dist = JTextField("" if st.get("distance_mm") is None else "%.1f" % st["distance_mm"], 5)
        s1.add(self.dist)
        s1.add(JButton("Measure with camera...", actionPerformed=lambda e: self.measure()))
        s1.add(JLabel("   Step:"))
        self.step = JComboBox(["%.1f mm" % v for v in unfeed.STEP_CHOICES_MM])
        sm = float(st.get("step_mm", 1.0))
        self.step.setSelectedItem("%.1f mm" % sm if sm in unfeed.STEP_CHOICES_MM else "1.0 mm")
        s1.add(self.step)
        s1.add(JLabel("   Pause [s]:"))
        self.pause = JTextField("%.1f" % float(st.get("pause_s", 0.6)), 4)
        s1.add(self.pause)
        north.add(s1, BorderLayout.CENTER)
        s2 = JPanel(FlowLayout(FlowLayout.LEFT))
        self.one_by_one = JCheckBox("one feeder at a time, top camera over its window (watch OpenPnP's camera view)",
                                    bool(st.get("one_by_one", False)))
        s2.add(self.one_by_one)
        self.cam_check = JCheckBox("check with the camera afterwards", bool(st.get("camera_check", True)))
        s2.add(self.cam_check)
        self.disable = JCheckBox("disable the feeders in OpenPnP while unfed", bool(st.get("disable_in_openpnp", True)))
        s2.add(self.disable)
        north.add(s2, BorderLayout.SOUTH)
        root.add(north, BorderLayout.NORTH)
        self.table = JTable(self.model)
        self.table.setAutoCreateRowSorter(True)
        for i, w in enumerate((45, 45, 230, 190, 120, 260, 260, 260)):
            self.table.getColumnModel().getColumn(i).setPreferredWidth(w)
        sp = JScrollPane(self.table)
        sp.setPreferredSize(Dimension(1380, 330))
        root.add(sp, BorderLayout.CENTER)
        b = JPanel(FlowLayout(FlowLayout.RIGHT))
        for label, fn in (("Scan bus", self.scan), ("Detect with camera", self.detect),
                          ("Select all", lambda: self.select(True)),
                          ("Select none", lambda: self.select(False)), ("Unfeed selected", lambda: self.go(False)),
                          ("Restore selected", lambda: self.go(True)), ("Back 0.5 mm", lambda: self.nudge(False)),
                          ("Forward 0.5 mm", lambda: self.nudge(True)), ("Check with camera", self.check),
                          ("Mark as ready", self.mark_ready), ("Stop", self.stop)):
            b.add(JButton(label, actionPerformed=lambda e, fn=fn: fn()))
        root.add(b, BorderLayout.SOUTH)
        self.rows_from_store()

    # -- table ---------------------------------------------------------------------------------------------------
    def openpnp_feeders(self):
        from org.openpnp.machine.photon import PhotonFeeder
        return dict((str(f.getHardwareId()).upper(), f) for f in machine.getFeeders()
                    if isinstance(f, PhotonFeeder) and f.getHardwareId())

    def state_text(self, uuid):
        e = self.store.feeder(uuid) or {}
        if e.get("uncertain"):
            return "UNCERTAIN (%.1f mm back saved): %s - check with camera" % (e.get("tenths", 0) / 10.0, e["uncertain"])
        if e.get("tenths", 0) > 0:
            return "%.1f mm back since %s" % (e["tenths"] / 10.0, e.get("since", "?"))
        return "ready (not unfed)"

    def rows_from_store(self, found=None):
        """Rows: the feeders found on the bus (found {addr: FeederInfo}), plus unfed ones not on the bus."""
        op = self.openpnp_feeders()
        old = dict((x["uuid"], x) for x in self.model.rows)
        rows = []
        for addr, info in sorted((found or {}).items()):
            if info.mode != "app":
                rows.append({"uuid": "pbl-%d" % addr, "addr": addr, "name": "address %d (in the bus loader)" % addr,
                             "fw": "bus loader", "state": "cannot move: update its firmware first", "sel": False,
                             "movable": False})
                continue
            uid = info.uuid_hex.upper()
            f = op.get(uid)
            rows.append({"uuid": uid, "addr": addr, "feeder": f, "fw": info.version or "?", "movable": True,
                         "name": f.getName() if f is not None else "slot %d (not in OpenPnP: %s)" % (addr, uid),
                         "part": f.getPart().getId() if f is not None and f.getPart() is not None else None,
                         "sel": old.get(uid, {}).get("sel", False), "action": old.get(uid, {}).get("action", ""),
                         "check": old.get(uid, {}).get("check", "")})
        seen = set(x["uuid"] for x in rows)
        for uid, e in sorted(self.store.unfed().items()):
            if uid not in seen:
                f = op.get(uid)
                rows.append({"uuid": uid, "addr": None, "feeder": f, "movable": False, "sel": False,
                             "name": (f.getName() if f is not None else e.get("name") or uid)
                             + (" - NOT ON THE BUS" if found is not None else " - bus not scanned yet"),
                             "part": e.get("part"),
                             "action": "scan the bus after putting it back" if found is not None else "press Scan"})
        for x in rows:
            if not x["uuid"].startswith("pbl-"):
                x["state"] = self.state_text(x["uuid"])
        self.model.rows = rows
        self.model.fireTableDataChanged()

    def select(self, on):
        for x in self.model.rows:
            x["sel"] = bool(on) and x.get("movable", False)
        self.model.fireTableDataChanged()

    def selected(self):
        return [x for x in self.model.rows if x["sel"]]

    def say(self, text):
        self.log(text)
        oppnp.on_ui(lambda: self.info.setText("<html>%s</html>" % text))

    def settings_from_ui(self):
        st = self.store.settings()
        t = self.dist.getText().strip().replace(",", ".")
        try:
            st["distance_mm"] = float(t) if t else None
        except ValueError:
            raise ValueError("unfeed distance '%s' is not a number" % t)
        st["step_mm"] = float(str(self.step.getSelectedItem()).split()[0])
        try:
            st["pause_s"] = max(0.0, min(10.0, float(self.pause.getText().strip().replace(",", "."))))
        except ValueError:
            raise ValueError("pause '%s' is not a number" % self.pause.getText())
        st["one_by_one"] = bool(self.one_by_one.isSelected())
        st["camera_check"] = bool(self.cam_check.isSelected())
        st["disable_in_openpnp"] = bool(self.disable.isSelected())
        self.store.save()
        return st

    def start_work(self, action):
        if self.busy:
            JOptionPane.showMessageDialog(self.frame, "Busy - wait, or press Stop.")
            return False
        if not oppnp.confirm_ready(machine, gui, self.frame, action):
            return False
        self.busy, self.cancel = True, False
        return True

    def stop(self):
        if self.busy:
            self.cancel = True
            self.say("stopping after the step in progress ...")

    def bus(self):
        return photon.Bus(oppnp.ActuatorTransport(machine))

    # -- scan ----------------------------------------------------------------------------------------------------
    def scan(self):
        if not self.start_work("Cannot scan"):
            return
        last = int(self.store.settings().get("scan_last", 50))

        def work():
            try:
                configured = [f.getSlotAddress() for f in self.openpnp_feeders().values() if f.getSlotAddress()]
                addrs = sorted(set(range(1, last + 1)) | set(int(a) for a in configured))
                self.say("scanning the bus, addresses %d..%d ..." % (addrs[0], addrs[-1]))
                found = oppnp.run_machine_task(machine, lambda: photon.scan(self.bus(), addrs))
                oppnp.on_ui(lambda: self.rows_from_store(found))
                self.say("%d feeder(s) on the bus, %d unfed (saved)" % (len(found), len(self.store.unfed())))
            except ERRORS as e:
                self.say("scan FAILED: %s" % e)
            self.busy = False
        oppnp.in_background(work)

    # -- unfeed / restore ----------------------------------------------------------------------------------------
    def go(self, forward):
        try:
            st = self.settings_from_ui()
        except ValueError as e:
            JOptionPane.showMessageDialog(self.frame, str(e))
            return
        rows = [x for x in self.selected() if x.get("movable")]
        if not rows:
            JOptionPane.showMessageDialog(self.frame, "Scan the bus and tick feeders first.")
            return
        unfed = self.store.unfed()
        if forward:
            todo = [x for x in rows if x["uuid"] in unfed]
            skip = [x for x in rows if x["uuid"] not in unfed]
            if not todo:
                JOptionPane.showMessageDialog(self.frame, "None of the ticked feeders is unfed.")
                return
            unsure = [x["name"] for x in todo if (unfed[x["uuid"]] or {}).get("uncertain")]
            msg = ("Restore %d feeder(s): each driven FORWARD by the distance it went back (steps of %.1f mm, %.1f s "
                   "pause), then ready to feed.%s%s" % (
                       len(todo), st["step_mm"], st["pause_s"],
                       "\n\nUNCERTAIN (a step may or may not have happened - check with the camera after): %s"
                       % ", ".join(unsure) if unsure else "",
                       "\n\nNot unfed, left as they are: %d" % len(skip) if skip else ""))
        else:
            if not st.get("distance_mm") or st["distance_mm"] <= 0:
                JOptionPane.showMessageDialog(self.frame, "Set the unfeed distance first (Measure with camera...).")
                return
            goal = unfeed.tenths(st["distance_mm"])
            # partly back (a stopped / could-not-reach unfeed, single steps): the rest of the way (bench 2026-12-17:
            # parts still open in the window, Unfeed refused "unfed already")
            todo = [x for x in rows if (unfed.get(x["uuid"]) or {}).get("tenths", 0) < goal]
            skip = [x for x in rows if x not in todo]
            part = [x for x in todo if x["uuid"] in unfed]
            if not todo:
                JOptionPane.showMessageDialog(self.frame, "The ticked feeders are back %.1f mm or more already. Use "
                                              "Step back for more, or Restore." % st["distance_mm"])
                return
            msg = ("Unfeed %d feeder(s): tape driven BACK %.1f mm in steps of %.1f mm with %.1f s pause%s.\n"
                   "The parts in the window go under the cover; Restore brings them back.%s%s%s" % (
                       len(todo), st["distance_mm"], st["step_mm"], st["pause_s"],
                       ", one feeder at a time with the camera over it" if st["one_by_one"] else ", all together",
                       "\nThe feeders are disabled in OpenPnP until restored." if st["disable_in_openpnp"] else "",
                       "\n\nPartly back already, only the rest of the way: %s" % ", ".join(
                           "%s (%.1f mm back%s)" % (x["name"], unfed[x["uuid"]].get("tenths", 0) / 10.0,
                                                    ", uncertain" if unfed[x["uuid"]].get("uncertain") else "")
                           for x in part) if part else "",
                       "\n\nBack %.1f mm or more already, left as they are: %d" % (st["distance_mm"], len(skip))
                       if skip else ""))
        if JOptionPane.showConfirmDialog(self.frame, msg, "Restore" if forward else "Unfeed",
                                         JOptionPane.OK_CANCEL_OPTION) != JOptionPane.OK_OPTION:
            return
        if not self.start_work("Cannot move the feeders"):
            return
        self.work(todo, forward, st)

    def work(self, todo, forward, st, total_tenths=None, word=None):
        word = word or ("restore" if forward else "unfeed")
        step = unfeed.tenths(st["step_mm"])
        if total_tenths is None and not forward:
            total_tenths = unfeed.tenths(st["distance_mm"])
        feeders = [{"uuid": x["uuid"], "addr": x["addr"], "name": x["name"], "part": x.get("part")} for x in todo]
        rows = dict((x["uuid"], x) for x in todo)

        def progress(uid, t):
            rows[uid]["state"] = self.state_text(uid)
            oppnp.on_ui(self.model.fireTableDataChanged)

        def one(group):
            def task():
                mover = unfeed.Mover(self.bus())
                if st.get("one_by_one") and rows[group[0]["uuid"]].get("feeder") is not None:
                    feedercheck.go_to(machine, rows[group[0]["uuid"]]["feeder"])
                return unfeed.run(self.store, mover, group, total_tenths, forward, step, st["pause_s"], self.log,
                                  cancelled=lambda: self.cancel, progress=progress, top_up=(word == "unfeed"))
            return oppnp.run_machine_task(machine, task)

        def work():
            results = {}
            try:
                if not forward and st.get("disable_in_openpnp"):
                    for x in todo:
                        f = x.get("feeder")
                        if f is not None:
                            # a partly unfed feeder is disabled already: keep what it was before the first unfeed
                            was = (self.store.feeder(x["uuid"]) or {}).get("was_enabled")
                            self.store.add(x["uuid"], 0, was_enabled=enabled_flag(f) if was is None else was,
                                           name=x["name"], part=x.get("part"), addr=x["addr"])
                            f.setEnabled(False)
                self.say("%s: %d feeder(s) ..." % (word, len(feeders)))
                groups = [[f] for f in feeders] if st.get("one_by_one") else [feeders]
                for g in groups:
                    if self.cancel:
                        break
                    if len(g) == 1:
                        self.say("%s: %s ..." % (word, g[0]["name"]))
                    results.update(one(g))
                for uid, r in results.items():
                    rows[uid]["action"] = "%s: %s" % (word, r)
                    rows[uid]["state"] = self.state_text(uid)
                    e = self.store.feeder(uid) or {}
                    f = rows[uid].get("feeder")
                    back_to_ready = (forward and r == "ok") or (not forward and e.get("tenths", 0) <= 0
                                                                 and not e.get("uncertain"))
                    if back_to_ready and f is not None and e.get("was_enabled"):
                        f.setEnabled(True)                # restored, or the unfeed never moved it
                        e.pop("was_enabled", None)
                        self.store.save()
                if st.get("camera_check") and not self.cancel:
                    self.camera_checks([rows[u] for u in results if rows[u].get("feeder") is not None], forward)
                bad = [u for u, r in results.items() if r != "ok"]
                part = [u for u in bad if (self.store.feeder(u) or {}).get("tenths", 0) > 0
                        or (self.store.feeder(u) or {}).get("uncertain")]
                self.say("%s done: %d ok%s%s" % (
                    word, len(results) - len(bad),
                    (", %d NOT complete: %s" % (len(bad), "; ".join("%s: %s" % (rows[u]["name"], results[u]) for u in bad)))
                    if bad else "",
                    (". %d of them moved part of the way (saved; see the State column) and stay disabled until "
                     "restored or marked as ready" % len(part)) if part and not forward else ""))
            except ERRORS as e:
                self.say("%s FAILED: %s" % (word, e))
            finally:
                self.busy = False
                oppnp.on_ui(self.model.fireTableDataChanged)
        oppnp.in_background(work)

    def nudge(self, forward):
        """Selected feeders 0.5 mm forward / back (correction after looking with the camera); saved like a step."""
        try:
            st = dict(self.settings_from_ui())
        except ValueError as e:
            JOptionPane.showMessageDialog(self.frame, str(e))
            return
        todo = [x for x in self.selected() if x.get("movable")]
        if not todo:
            JOptionPane.showMessageDialog(self.frame, "Tick the feeder(s) to move first.")
            return
        if JOptionPane.showConfirmDialog(self.frame, "%s 0.5 mm: %s?" % ("Forward" if forward else "Back",
                                                                         ", ".join(x["name"] for x in todo)),
                                         "Move the tape", JOptionPane.OK_CANCEL_OPTION) != JOptionPane.OK_OPTION:
            return
        if not self.start_work("Cannot move the feeders"):
            return
        st.update(one_by_one=False, camera_check=False, disable_in_openpnp=False, step_mm=0.5, pause_s=0.0)
        self.work(todo, forward, st, total_tenths=5, word="%s 0.5 mm" % ("forward" if forward else "back"))

    def mark_ready(self):
        todo = [x for x in self.selected() if x["uuid"] in self.store.data["feeders"]]
        if not todo:
            JOptionPane.showMessageDialog(self.frame, "Tick unfed feeders first.")
            return
        if JOptionPane.showConfirmDialog(
                self.frame, "Forget the saved unfeed of %s?\nOnly when the camera shows the feeder ready to feed (part "
                "at the pick location): Restore will not move them any more." % ", ".join(x["name"] for x in todo),
                "Mark as ready", JOptionPane.OK_CANCEL_OPTION) != JOptionPane.OK_OPTION:
            return
        for x in todo:
            e = self.store.feeder(x["uuid"]) or {}
            if x.get("feeder") is not None and e.get("was_enabled"):
                x["feeder"].setEnabled(True)
            self.store.forget(x["uuid"])
            self.log("%s: marked as ready by hand (saved unfeed forgotten)" % x["name"])
            x["state"], x["action"] = self.state_text(x["uuid"]), "marked as ready"
        self.model.fireTableDataChanged()

    # -- camera --------------------------------------------------------------------------------------------------
    def camera_checks(self, rows, forward):
        """After unfeed (and Detect): no part may be open in the window (photo at the pick location + behind it).
        After restore: a part at the pick location.  Returns {uuid: window_check result} for the window checks."""
        out = {}
        for x in rows:
            if self.cancel:
                break
            f = x["feeder"]
            try:
                if forward is True:
                    r = oppnp.run_machine_task(machine, lambda f=f: feedercheck.check_feeder(machine, f, self.save_dir))
                    x["check"] = check_text(r, True)
                else:
                    r = oppnp.run_machine_task(machine, lambda f=f: unfeed.window_check(machine, f, self.save_dir))
                    out[x["uuid"]] = r
                    x["check"] = window_text(r, forward)
            except ERRORS as e:
                x["check"] = "camera check failed: %s" % e
                continue
            self.log("%s: camera check: %s" % (x["name"], x["check"]))
            oppnp.on_ui(self.model.fireTableDataChanged)
        return out

    def detect(self):
        """Camera over every feeder set up in OpenPnP (the ticked ones, or all on the bus): which have parts open in
        the window - those are ticked for Unfeed."""
        cand = [x for x in self.model.rows if x.get("movable") and x.get("feeder") is not None]
        ticked = [x for x in cand if x["sel"]]
        rows = ticked or cand
        if not rows:
            JOptionPane.showMessageDialog(self.frame, "Scan the bus first (feeders set up in OpenPnP are looked at).")
            return
        if JOptionPane.showConfirmDialog(
                self.frame, "Look at %d feeder window(s) with the top camera (2 photos each, camera motion only)?\n"
                "Feeders with parts open in the window are ticked for Unfeed; the others unticked." % len(rows),
                "Detect with camera", JOptionPane.OK_CANCEL_OPTION) != JOptionPane.OK_OPTION:
            return
        if not self.start_work("Cannot look"):
            return

        def work():
            try:
                res = self.camera_checks(rows, None)
                need = unsure = 0
                for x in rows:
                    r = res.get(x["uuid"])
                    if r is None:
                        continue
                    x["sel"] = r["needs"] is not False          # cannot tell: ticked, look at the photo
                    need += 1 if r["needs"] else 0
                    unsure += 1 if r["needs"] is None else 0
                other = [x for x in self.model.rows if x.get("movable") and x.get("feeder") is None]
                self.say("camera: %d of %d feeder(s) have parts open in the window%s - ticked for Unfeed.%s"
                         % (need, len(rows), (", %d cannot tell (ticked, look at the photos)" % unsure) if unsure else "",
                            (" %d feeder(s) not set up in OpenPnP could not be looked at." % len(other)) if other else ""))
            finally:
                self.busy = False
                oppnp.on_ui(self.model.fireTableDataChanged)
        oppnp.in_background(work)

    def check(self):
        rows = [x for x in self.selected() if x.get("feeder") is not None]
        if not rows:
            JOptionPane.showMessageDialog(self.frame, "Tick feeders that are set up in OpenPnP (pick location) first.")
            return
        if not self.start_work("Cannot check"):
            return

        def work():
            try:
                self.camera_checks(rows, None)
                self.say("camera check done (photos in %s)" % self.save_dir)
            finally:
                self.busy = False
        oppnp.in_background(work)

    def measure(self):
        rows = [x for x in self.selected() if x.get("feeder") is not None]
        if len(rows) != 1:
            JOptionPane.showMessageDialog(self.frame, "Tick ONE feeder that is set up in OpenPnP and has paper tape "
                                          "(the window edge is found against the light tape).")
            return
        x = rows[0]
        if not self.start_work("Cannot measure"):
            return
        f = x["feeder"]

        def task():
            pick = f.getPickLocation()
            sign = feedercheck.nose_sign(pick.getY(), None, feedercheck.all_slot_ys(machine))
            r = unfeed.cover_edge_photo(machine, f, sign)
            if r["edge_mm"] is None:
                r = unfeed.cover_edge_photo(machine, f, sign, behind_mm=12.0)
            r["sign"] = sign
            return r

        def work():
            try:
                r = oppnp.run_machine_task(machine, task)
            except ERRORS as e:
                self.say("measuring the window FAILED: %s" % e)
                return
            finally:
                self.busy = False
            pitch = float(f.getPartPitch()) if hasattr(f, "getPartPitch") else 4.0
            self.log("window edge %s: %s mm behind the pick location (pitch %.0f)" % (x["name"], r["edge_mm"], pitch))
            oppnp.on_ui(lambda: self.show_edge(x, r, pitch))
        oppnp.in_background(work)

    def show_edge(self, x, r, pitch):
        img, pr, er, col = r["image"], r["pick_row"], r["edge_row"], r["col"]

        def overlay(g, k):
            g.setStroke(BasicStroke(max(1.0, 2.0 / k)))
            g.setColor(Color.GREEN)
            g.drawLine(col[0], pr, col[1], pr)
            if er is not None:
                g.setColor(Color.RED)
                g.drawLine(0, er, img.getWidth(), er)
            g.setColor(Color.YELLOW)
            g.drawLine(col[0], 0, col[0], img.getHeight())
            g.drawLine(col[1], 0, col[1], img.getHeight())

        if r["edge_mm"] is None:
            zoomview.image_window("Window edge - %s" % x["name"], img, "The back edge of the feeder window was not "
                                  "found (yellow: the tape band searched, green: the pick location). Use a feeder with "
                                  "paper tape, or type the distance by hand.", overlay, parent=self.frame)
            return
        d = unfeed.distance_for(r["edge_mm"], pitch, self.store.settings().get("margin_mm", 2.0))

        def use(w):
            self.dist.setText("%.1f" % d)
            try:
                self.settings_from_ui()
            except ValueError:
                pass
            self.say("unfeed distance %.1f mm (window edge %.2f mm behind the pick location, measured on %s)"
                     % (d, r["edge_mm"], x["name"]))
            w.dispose()

        zoomview.image_window(
            "Window edge - %s" % x["name"], img,
            "Green: the pick location, <b>red: the back edge of the window</b> (where the cover starts), "
            "<b>%.2f mm</b> behind it. Unfeed distance = edge + half a pocket pitch + %.1f mm margin = <b>%.1f mm</b>. "
            "Check that the red line lies on the cover edge, then <i>Use %.1f mm</i>." % (
                r["edge_mm"], self.store.settings().get("margin_mm", 2.0), d, d),
            overlay, buttons=[("Use %.1f mm" % d, use, "Take this as the unfeed distance for all feeders.")],
            parent=self.frame)


def window_text(r, forward):
    """window_check result -> table text.  forward False: after an unfeed (none may be left)."""
    if forward is False:
        if r["needs"] is False:
            return "OK - " + r["text"]
        return "LOOK: " + r["text"]
    return ("NEEDS UNFEED - " if r["needs"] else "nothing to unfeed - " if r["needs"] is False else "LOOK: ") + r["text"]


def check_text(r, forward):
    """Camera check result -> text for the unfeed table.  forward None: plain check."""
    if r.get("error") and r.get("part_at_pick") is None and not r.get("pockets"):
        base = "no tape analysis (%s)" % r["error"]
    elif r.get("part_at_pick") is None:
        base = "tape %s: parts not detectable - look at the photo" % r.get("tape", "?")
    else:
        base = "part at the pick location: %s, parts in the window: %s" % (
            "YES" if r["part_at_pick"] else "no", r.get("parts_visible", "?"))
    if forward is False:
        ok = r.get("part_at_pick") is False and not r.get("parts_visible")
        return ("OK - no part left in the window; " if ok else "LOOK: ") + base
    if forward is True:
        off = (abs(r.get("pocket_dx") or 0.0) ** 2 + abs(r.get("pocket_dy") or 0.0) ** 2) ** 0.5
        ok = r.get("part_at_pick") is True and off < 0.4
        return ("OK - ready to feed; " if ok else "LOOK: ") + base + (", pocket off by %.2f mm" % off
                                                                    if r.get("pocket_dx") is not None else "")
    return base
