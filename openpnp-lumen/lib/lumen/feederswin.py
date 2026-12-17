# The Feeders window (Feeder Part Check + Feeder Assistant, merged 2026-11-26), opened from the menu entries in
# Scripts > Lumen > 2 Feeders (one per tab, see TABS) and by Check job parts and feeders > Go to problem.  One window:
# a second menu entry brings the open window to the front on its tab (show()).
#
# Tab "Check pick locations": the feeders of the open job (untick the filter: all Photon feeders), with their references,
# how many are left and the job status.  << Previous / Next >> / double-click: the top camera goes to the feeder.
# Tick feeders and press Check: the top camera visits each pick location (camera only, no feed, no
# nozzle down).  The pocket centre is found from the sprocket holes (EIA tape geometry: paper, clear
# and black tape, any part size); "part at pick" is detected on paper tape (shown "?" otherwise).
# A part already in the pick pocket sets OpenPnP's feed option SkipNext (the next feed is skipped).
# "Apply offset" moves the pick location onto the pocket centre (read back, max 2 mm).
# Tab "Options while feeding": every feeder can have its own while-feeding and pick-vacuum options
# (lumen.feederopts); without an own value the Defaults apply (shown grey).
# "While feeding": the same check runs during the job every N feeds of the ticked feeders
# (Events/Feeder.BeforeFeed): skip the feed if a part is at pick, centre the pick location
# (optionally after confirmation).  Columns sort by clicking the header.
# "Pick vacuum check" (Events/Nozzle.AfterPick): after each pick the vacuum level is compared with the
# feeder's typical good pick; clearly closer to free air (edge pick) -> the next feed of that feeder
# runs the camera re-centring check.  Thresholds per nozzle tip in vacuum counts.
# Tab "Assign feeders to new board": parts of a new board / panel without a feeder -> matching set-up feeders
# (lumen.feederassign).  Tab "Unfeed and restore tapes": lumen.unfeedui.
# "search feeder addresses when the machine is enabled" (default on): OpenPnP's Photon bus search runs at every enable
# (lumen.feedersearch, installed by Events/Startup).
#
# OpenPnP's script globals scripting / machine / gui are module globals here, set by show() (tests set them directly).
from __future__ import absolute_import, division, print_function

import os

scripting = machine = gui = None                                 # OpenPnP's script globals, set by show()

# tab key -> tab title (= the menu entry in Scripts > Lumen > 2 Feeders)
TABS = [("check", "Check pick locations"), ("options", "Options while feeding"),
        ("assign", "Assign feeders to new board"), ("unfeed", "Unfeed and restore tapes")]
TAB_TITLE = dict(TABS)
WINDOW_KEY = "lumen.feeders.window"                              # client property of the open window's root pane
import lumen.oppnp
import lumen.helptext
import lumen.uihelp
import lumen.tapevision
import lumen.feedercheck
import lumen.feedwatch
import lumen.pickvac
import lumen.feederopts
import lumen.jobinfo
import lumen.zoomview
import lumen.partmatch
import lumen.feederassign
import lumen.unfeed
import lumen.unfeedui
reload(lumen.oppnp)
reload(lumen.helptext)
reload(lumen.uihelp)
reload(lumen.tapevision)
reload(lumen.feedercheck)
reload(lumen.feedwatch)
reload(lumen.pickvac)
reload(lumen.feederopts)
reload(lumen.jobinfo)
reload(lumen.zoomview)
reload(lumen.partmatch)
reload(lumen.feederassign)
reload(lumen.unfeed)
reload(lumen.unfeedui)
from lumen import feederassign, feedercheck, feederopts, feedwatch, jobinfo, oppnp, pickvac, zoomview
from lumen.oppnp import JavaException

from java.awt import BorderLayout, Color, Dimension, FlowLayout, Font, GridLayout
from java.awt.event import MouseAdapter
from java.lang import Boolean, Double, Integer, String
from javax.swing import (BorderFactory, DefaultCellEditor, JButton, JCheckBox, JComboBox, JFrame, JLabel, JOptionPane, JPanel,
                         JScrollPane, JTabbedPane, JTable, JTextField, RowFilter, WindowConstants)
from javax.swing.table import AbstractTableModel, DefaultTableCellRenderer, TableCellRenderer

COLS = ["Check", "Feeder", "Slot", "Part", "References", "Left", "Tape", "Part at pick", "Pick vs pocket mm", "Result"]
# options per feeder (lumen.feederopts): column -> option key
OCOLS = ["Feeder", "Slot", "Part", "While feeding", "Every N", "Confirm", "Skip if part", "Max mm", "Vac check",
         "Vac threshold", "Edge pick action", "Return fails: feed next", "Own values"]
OKEY = {3: "watch", 4: "every", 5: "confirm", 6: "skip_if_part", 7: "max_mm", 8: "pickvac", 9: "threshold", 10: "action",
        11: "fallback_feed_next"}
ACTION_LABELS = ["log only", "re-centre at next feed", "return to feeder + pick again", "discard + pick again"]


def slot_of(f, res=None):
    slot = (res or {}).get("slot", f.getSlotAddress() if hasattr(f, "getSlotAddress") else None)
    return None if slot is None else Integer(int(slot))


class Model(AbstractTableModel):
    def __init__(self, owner):
        AbstractTableModel.__init__(self)
        self.owner = owner
        self.rows = []
        self.locked = False

    def getRowCount(self):
        return len(self.rows)

    def getColumnCount(self):
        return len(COLS)

    def getColumnName(self, c):
        return COLS[c]

    def getColumnClass(self, c):
        return Boolean if c == 0 else Integer if c == 2 else String

    def isCellEditable(self, r, c):
        return c == 0 and not self.locked and self.rows[r]["photon"]

    def getValueAt(self, r, c):
        x = self.rows[r]
        res = x.get("res") or {}
        f = x["feeder"]
        if c == 0:
            return Boolean(x["sel"])
        if c == 2:
            return slot_of(f, res)
        part = f.getPart().getId() if f.getPart() is not None else "-"
        at = res.get("part_at_pick")
        at = "-" if "part_at_pick" not in res else "?" if at is None else "YES" if at else "EMPTY"
        pick = "-" if res.get("pocket_dx") is None else "%+.2f / %+.2f" % (res["pocket_dx"], res["pocket_dy"])
        tape = res.get("method") or ("-" if x["photon"] else "(not a Photon feeder: no automatic check, offset by hand)")
        job = x.get("job") or {}
        return {1: f.getName(), 3: unicode(part), 4: feederassign.short(job.get("refs", []), 5),
                5: "" if not job else str(job["remaining"]), 6: tape, 7: at, 8: pick,
                9: x.get("status") or ("job: %s" % job["status"] if job else "")}[c]

    def setValueAt(self, v, r, c):
        if c == 0:
            self.rows[r]["sel"] = bool(v)
        self.fireTableCellUpdated(r, c)


class OptModel(AbstractTableModel):
    """One row per feeder, its effective options; an edit = own value (all highlighted rows)."""

    def __init__(self, owner):
        AbstractTableModel.__init__(self)
        self.owner = owner
        self.rows = []
        self.locked = False

    def getRowCount(self):
        return len(self.rows)

    def getColumnCount(self):
        return len(OCOLS)

    def getColumnName(self, c):
        return OCOLS[c]

    def getColumnClass(self, c):
        return (Boolean if c in (3, 5, 6, 8, 11) else Integer if c in (1, 4) else Double if c == 7 else String)

    def isCellEditable(self, r, c):
        return c in OKEY and not self.locked

    def getValueAt(self, r, c):
        x = self.rows[r]
        f = x["feeder"]
        data = self.owner.settings.data
        if c == 0:
            return f.getName()
        if c == 1:
            return slot_of(f)
        if c == 2:
            return unicode(f.getPart().getId()) if f.getPart() is not None else "-"
        if c == 12:
            return feederopts.summary(data, x["hwid"])
        e = feederopts.effective(data, x["hwid"])
        v = e[OKEY[c]]
        if c in (3, 5, 6, 8, 11):
            return Boolean(bool(v))
        if c == 4:
            return Integer(int(v))
        if c == 7:
            return Double(float(v))
        if c == 9:
            return "per tip" if v is None else "%.1f" % v
        return ACTION_LABELS[list(feederopts.ACTIONS).index(v)] if v in feederopts.ACTIONS else str(v)

    def setValueAt(self, v, r, c):
        if c not in OKEY:
            return
        key = OKEY[c]
        if key == "action":
            v = feederopts.ACTIONS[ACTION_LABELS.index(v)] if v in ACTION_LABELS else v
        targets = self.owner.highlighted_rows(r)
        self.owner.set_feeder_option([self.rows[i]["hwid"] for i in targets], key, v)
        self.refresh()

    def refresh(self):
        """Repaint all rows, keeping the highlighted rows (fireTableDataChanged would clear them)."""
        if self.rows:
            self.fireTableRowsUpdated(0, len(self.rows) - 1)


class OwnRenderer(DefaultTableCellRenderer):
    """Text / number cells: the feeder's own value in black, a default (inherited) value grey italic."""

    def __init__(self, owner):
        DefaultTableCellRenderer.__init__(self)
        self.owner = owner

    def getTableCellRendererComponent(self, table, value, sel, foc, row, col):
        comp = DefaultTableCellRenderer.getTableCellRendererComponent(self, table, value, sel, foc, row, col)
        mc = table.convertColumnIndexToModel(col)
        if mc in OKEY:
            x = self.owner.opt_model.rows[table.convertRowIndexToModel(row)]
            mine = OKEY[mc] in feederopts.own(self.owner.settings.data, x["hwid"])
            f = comp.getFont()
            comp.setFont(f.deriveFont(Font.PLAIN if mine else Font.ITALIC))
            if not sel:
                comp.setForeground(Color.BLACK if mine else Color.GRAY)
        if mc in (4, 7):
            comp.setHorizontalAlignment(JLabel.RIGHT)
        return comp


class OwnBoolRenderer(TableCellRenderer):
    """Tick cells: a default (inherited) value is drawn greyed out, the feeder's own value normal."""

    def __init__(self, owner, base):
        self.owner = owner
        self.base = base

    def getTableCellRendererComponent(self, table, value, sel, foc, row, col):
        comp = self.base.getTableCellRendererComponent(table, value, sel, foc, row, col)
        mc = table.convertColumnIndexToModel(col)
        x = self.owner.opt_model.rows[table.convertRowIndexToModel(row)]
        comp.setEnabled(OKEY[mc] == "watch" or OKEY[mc] in feederopts.own(self.owner.settings.data, x["hwid"]))
        return comp


class JobFilter(RowFilter):
    """Rows of feeders whose part the open job places (option 'only feeders of the open job')."""

    def __init__(self, owner):
        RowFilter.__init__(self)
        self.owner = owner

    def include(self, entry):
        return self.owner.shown(entry.getModel().rows[entry.getIdentifier()])


def job_part_ids(gui):
    """Part ids the open job still places (enabled boards / placements on the board side), or None (no job)."""
    try:
        job = gui.getJobTab().getJob()
    except (Exception, JavaException):
        return None
    if job is None:
        return None
    return set(unicode(pl.getPart().getId()) for bl, pl, placed in jobinfo.job_placements(job) if pl.getPart() is not None)


def verdict(res, unfed=None):
    """Status text of one check.  unfed: text when the feeder's tape is driven back (Unfeed and restore tapes), e.g.
    "unfed 3.0 mm" - then the tape is not where it feeds from, and the pick location must not be corrected.
    The pocket at the pick location is EMPTY in the normal state: OpenPnP feeds before every pick, so the next
    part waits one pocket behind (bench 2026-12-16: "no part in the pick pocket" read as a fault, the pick location
    was moved onto the parts by hand)."""
    if unfed:
        pre = "TAPE %s - restore it first (Unfeed and restore tapes); do not move the pick location" % unfed.upper()
    else:
        pre = None
    if res.get("error"):
        txt = "NOT FOUND: " + res["error"] + (" - use 'Set offset by hand'" if res.get("image") and res.get("upp") and not unfed else "")
        return pre + "; " + txt if pre else txt
    notes = [pre] if pre else []
    n, empty = res.get("next_part"), res.get("empty_behind") or 0
    if res.get("part_at_pick") is False:
        if n == 1:
            notes.append("ready: next part 1 pocket behind (normal after a pick; the next feed brings it)")
        elif n is not None and n > 1:
            notes.append("TAPE BEHIND: %d empty pocket(s) before the next part - the next %d feed(s) bring no part%s"
                         % (n - 1, n - 1, "" if unfed else " (feed it %d x, or a job pick retry does it)" % (n - 1)))
        elif empty:
            notes.append("pocket at pick empty, no part seen behind it (%d empty pocket(s)): tape end?" % empty)
        else:
            notes.append("pocket at pick empty (normal after a pick)")
    elif res.get("part_at_pick") is None:
        notes.append("part presence not detected on this tape")
    d = (res["pocket_dx"] ** 2 + res["pocket_dy"] ** 2) ** 0.5
    if res.get("ambiguous") and d > 0.15:
        notes.append("pick %.2f mm off the hole-based centre, but on %s mm pitch that may be the web between two "
                     "pockets: look at the photo, Set offset by hand if needed" % (d, res.get("configured_pitch")))
    elif d > 0.15:
        notes.append("pick %.2f mm off the pocket centre%s" % (d, "" if unfed else " (Apply offset)"))
    ok = not unfed and d <= 0.15 and (res.get("part_at_pick") or n == 1)
    return "OK" + ("; " + "; ".join(notes) if notes else "") if ok else "; ".join(notes)


class PartCheck(object):
    def __init__(self, tab=None, part=None):
        from org.openpnp.machine.photon import PhotonFeeder
        self.settings = oppnp.Settings(scripting)
        self.log = oppnp.FileLog(scripting, "feeder-part-check")
        self.save_dir = os.path.join(oppnp.lumen_dir(scripting), "feeder-check")
        self.model = Model(self)
        self.opt_model = OptModel(self)
        feeders = [f for f in machine.getFeeders() if isinstance(f, PhotonFeeder)]
        feeders.sort(key=lambda f: (f.getSlotAddress() is None, f.getSlotAddress() or 0, f.getName()))
        self.model.rows = [{"feeder": f, "sel": False, "hwid": str(f.getHardwareId()).upper(), "photon": True}
                           for f in feeders]
        self.opt_model.rows = list(self.model.rows)                 # options: Photon feeders only
        self.add_job_info()
        self.busy = False
        dflt = feederopts.defaults(self.settings.data)
        pv = dict(pickvac.DEFAULTS)
        pv.update(self.settings.get("pickvac", {}) or {})
        fr = self.frame = JFrame("Feeders")
        fr.setDefaultCloseOperation(WindowConstants.DISPOSE_ON_CLOSE)
        root = JPanel(BorderLayout(6, 6))
        root.setBorder(BorderFactory.createEmptyBorder(8, 8, 8, 8))
        self.info = JLabel("Next >> walks the camera over the job's feeders; tick feeders and press Check selected (camera "
                           "only). Help above explains every option.")
        root.add(self.info, BorderLayout.NORTH)
        self.tabs = JTabbedPane()
        # -- tab 1: check now ------------------------------------------------------------------
        t1 = JPanel(BorderLayout(6, 6))
        self.table = JTable(self.model)
        self.table.setAutoCreateRowSorter(True)
        for i, w in enumerate((45, 210, 40, 190, 170, 40, 150, 80, 110, 330)):
            self.table.getColumnModel().getColumn(i).setPreferredWidth(w)
        owner = self

        class _Dbl(MouseAdapter):
            def mouseClicked(self, e):
                if e.getClickCount() == 2:
                    owner.camera_row(owner.table.getSelectedRow())
        self.table.addMouseListener(_Dbl())
        sp = JScrollPane(self.table)
        sp.setPreferredSize(Dimension(1380, 360))
        t1.add(sp, BorderLayout.CENTER)
        b = JPanel(FlowLayout(FlowLayout.RIGHT))
        self.check_btn = JButton("Check selected", actionPerformed=lambda e: self.check())
        b.add(JButton("Select all", actionPerformed=lambda e: self.select(lambda x: True)))
        b.add(JButton("Select none", actionPerformed=lambda e: self.select(lambda x: False)))
        b.add(self.check_btn)
        b.add(JButton("Apply offset to selected", actionPerformed=lambda e: self.apply()))
        b.add(JButton("Set offset by hand (photo)...", actionPerformed=lambda e: self.hand_offset()))
        t1.add(b, BorderLayout.SOUTH)
        self.tabs.addTab(TAB_TITLE["check"], None, t1, lumen.helptext.HELP["feeders"]["tabs"][TAB_TITLE["check"]])
        # -- tab 2: options per feeder ---------------------------------------------------------------
        t2 = JPanel(BorderLayout(6, 6))
        defs = JPanel(GridLayout(0, 1))
        defs.setBorder(BorderFactory.createTitledBorder(
            "Defaults - used by every feeder without its own value (grey / italic in the table)"))
        opts = JPanel(FlowLayout(FlowLayout.LEFT))
        opts.add(JLabel("While feeding: check every"))
        self.every = JTextField(str(dflt["every"]), 3)
        opts.add(self.every)
        opts.add(JLabel("feeds;"))
        self.confirm = JCheckBox("confirm moves", bool(dflt["confirm"]))
        opts.add(self.confirm)
        self.skip = JCheckBox("skip feed if part at pick", bool(dflt["skip_if_part"]))
        opts.add(self.skip)
        opts.add(JLabel("max correction mm"))
        self.maxmm = JTextField("%.2f" % dflt["max_mm"], 4)
        opts.add(self.maxmm)
        defs.add(opts)
        vrow = JPanel(FlowLayout(FlowLayout.LEFT))
        self.pv_on = JCheckBox("Pick vacuum check, threshold (counts):", bool(dflt["pickvac"]))
        vrow.add(self.pv_on)
        self.pv_fields = {}
        tips = sorted(set([str(t.getName()) for t in machine.getNozzleTips()] + [k for k in pv["threshold"] if k != "*"]))
        for t in tips + ["*"]:
            vrow.add(JLabel(t if t != "*" else "other tips"))
            fld = JTextField("%.1f" % pickvac.threshold_for(pv, t), 3)
            self.pv_fields[t] = fld
            vrow.add(fld)
        defs.add(vrow)
        arow = JPanel(FlowLayout(FlowLayout.LEFT))
        arow.add(JLabel("action:"))
        self.pv_action = JComboBox(ACTION_LABELS)
        self.pv_action.setSelectedIndex(list(feederopts.ACTIONS).index(dflt["action"]) if dflt["action"] in feederopts.ACTIONS else 1)
        arow.add(self.pv_action)
        self.pv_feed_next = JCheckBox("return fails: feed next part", bool(dflt["fallback_feed_next"]))
        arow.add(self.pv_feed_next)
        arow.add(JButton("Save defaults", actionPerformed=lambda e: self.save_defaults()))
        arow.add(JButton("Pick retries...", actionPerformed=lambda e: self.pick_retries()))
        defs.add(arow)
        t2.add(defs, BorderLayout.NORTH)
        self.opt_table = JTable(self.opt_model)
        self.opt_table.setAutoCreateRowSorter(True)
        for i, w in enumerate((200, 45, 160, 90, 65, 65, 85, 65, 75, 95, 190, 150, 170)):
            self.opt_table.getColumnModel().getColumn(i).setPreferredWidth(w)
        txt = OwnRenderer(self)
        boolr = OwnBoolRenderer(self, self.opt_table.getDefaultRenderer(Boolean))
        for c in OKEY:
            col = self.opt_table.getColumnModel().getColumn(c)
            col.setCellRenderer(boolr if self.opt_model.getColumnClass(c) == Boolean else txt)
        self.opt_table.getColumnModel().getColumn(10).setCellEditor(DefaultCellEditor(JComboBox(ACTION_LABELS)))
        sp2 = JScrollPane(self.opt_table)
        sp2.setPreferredSize(Dimension(1380, 280))
        t2.add(sp2, BorderLayout.CENTER)
        ob = JPanel(FlowLayout(FlowLayout.LEFT))
        ob.add(JLabel("Edit a cell = own value for that feeder. Several rows highlighted (Shift / Ctrl + click): "
                      "the edit applies to all of them."))
        ob.add(JButton("Reset highlighted to defaults", actionPerformed=lambda e: self.reset_highlighted()))
        t2.add(ob, BorderLayout.SOUTH)
        self.tabs.addTab(TAB_TITLE["options"], None, t2, lumen.helptext.HELP["feeders"]["tabs"][TAB_TITLE["options"]])
        # -- tab 3: assign feeders to a new board / panel (was Feeder Assistant) -----------------------
        self.assign = feederassign.FeederAssign(machine, gui, scripting, fr)
        self.tabs.addTab(TAB_TITLE["assign"], None, self.assign.panel, lumen.helptext.HELP["feeders"]["tabs"][TAB_TITLE["assign"]])
        # -- tab 4: unfeed / restore all Photon feeders (changing parts, taking feeders out) --------------------
        self.unfeed = lumen.unfeedui.Unfeed(machine, gui, scripting, fr)
        self.tabs.addTab(TAB_TITLE["unfeed"], None, self.unfeed.panel, lumen.helptext.HELP["feeders"]["tabs"][TAB_TITLE["unfeed"]])
        root.add(self.tabs, BorderLayout.CENTER)
        b2 = JPanel(FlowLayout(FlowLayout.RIGHT))
        self.search_on_enable = JCheckBox("search feeder addresses when the machine is enabled",
                                          bool(self.settings.get("feeder_search_on_enable", True)))
        self.search_on_enable.addActionListener(
            lambda e: self.settings.set("feeder_search_on_enable", bool(self.search_on_enable.isSelected())))
        b2.add(self.search_on_enable)
        self.job_only = JCheckBox("only feeders of the open job", bool(self.settings.get("part_check_job_only", True)))
        self.job_only.addActionListener(lambda e: self.apply_filter())
        b2.add(self.job_only)
        b2.add(JButton("<< Previous", actionPerformed=lambda e: self.camera_step(-1)))
        b2.add(JButton("Camera to feeder", actionPerformed=lambda e: self.go_to()))
        b2.add(JButton("Next >>", actionPerformed=lambda e: self.camera_step(1)))
        b2.add(JButton("Identify (blink LED)", actionPerformed=lambda e: self.identify()))
        b2.add(JButton("Close", actionPerformed=lambda e: fr.dispose()))
        root.add(b2, BorderLayout.SOUTH)
        fr.setContentPane(lumen.uihelp.wrap(root, "feeders"))
        fr.pack()
        fr.setLocationRelativeTo(gui)
        self.job_parts = None
        self.apply_filter()
        rp = fr.getRootPane()
        if rp is not None:                                      # (None only for the tests' stand-in window)
            rp.putClientProperty(WINDOW_KEY, self)
        fr.setVisible(True)
        self.focus(tab, part)

    def focus(self, tab=None, part=None):
        """Show the tab with key tab (TABS; None: leave it); part: select it in the Assign tab (Go to problem)."""
        if tab in TAB_TITLE:
            i = self.tabs.indexOfTab(TAB_TITLE[tab])
            if i >= 0:
                self.tabs.setSelectedIndex(i)
        if tab == "assign" and part:
            self.assign.select_part(part)

    # -- filter: only the open job's feeders ------------------------------------------------
    def shown(self, x):
        if not self.job_only.isSelected():
            return True
        part = x["feeder"].getPart()
        return part is not None and self.job_parts is not None and unicode(part.getId()) in self.job_parts

    def add_job_info(self):
        """References / left / status of the open job per feeder (jobinfo.tour); the job's feeders that are not
        Photon feeders (tray, strip, ...) get a row too: camera round only."""
        try:
            tour = jobinfo.tour(gui.getJobTab().getJob(), machine)
        except (Exception, JavaException):
            tour = []
        by = dict((x["feeder"], x) for x in tour if x["feeder"] is not None)
        have = set(x["feeder"] for x in self.model.rows)
        for x in self.model.rows:
            x["job"] = by.get(x["feeder"])
        for f, t in sorted(by.items(), key=lambda kv: kv[0].getName()):
            if f not in have:
                self.model.rows.append({"feeder": f, "sel": False, "hwid": str(f.getId()), "photon": False, "job": t})

    def apply_filter(self):
        self.add_job_info()
        on = self.job_only.isSelected()
        self.settings.set("part_check_job_only", on)
        self.job_parts = job_part_ids(gui) if on else None
        for t in (self.table, self.opt_table):
            t.getRowSorter().setRowFilter(JobFilter(self) if on else None)
        n = len([x for x in self.model.rows if self.shown(x)])
        if on and self.job_parts is None:
            self.info.setText("No job open: nothing to show with 'only feeders of the open job'.")
        elif on:
            self.info.setText("%d feeder(s) of the open job shown (%d part types in the job); untick to see all %d."
                              % (n, len(self.job_parts), len(self.model.rows)))
        else:
            self.info.setText("All %d feeders shown (every Photon feeder, and the job's other feeders)." % len(self.model.rows))
        # hidden rows are not ticked: Check / Apply only act on what you see
        for x in self.model.rows:
            if not self.shown(x):
                x["sel"] = False
        self.model.fireTableDataChanged()
        self.opt_model.fireTableDataChanged()

    # -- options ------------------------------------------------------------------------
    def _write(self, change):
        """Re-read settings.json (the feed hook may have changed it during a job), change, write."""
        self.settings.update(change)

    def highlighted_rows(self, r):
        """Model rows an edit of row r applies to: all highlighted rows if r is one of them."""
        sel = [self.opt_table.convertRowIndexToModel(i) for i in self.opt_table.getSelectedRows()]
        return sel if r in sel else [r]

    def set_feeder_option(self, hwids, key, value):
        try:
            feederopts.validate(key, value)
        except (ValueError, TypeError) as e:
            JOptionPane.showMessageDialog(self.frame, "Not changed: %s" % e)
            return

        def change(data):
            for h in hwids:
                feederopts.set_own(data, h, key, value)
        self._write(change)
        names = [x["feeder"].getName() for x in self.model.rows if x["hwid"] in hwids]
        self.log("own option %s = %s for %s" % (key, value, ", ".join(names)))
        label = dict((k, OCOLS[c]) for c, k in OKEY.items())[key]
        shown = (ACTION_LABELS[list(feederopts.ACTIONS).index(value)] if key == "action" else
                 ("on" if value else "off") if isinstance(value, bool) else value if value not in (None, "") else "per tip")
        self.info.setText("%s = %s for %d feeder(s): %s" % (label, shown, len(names), ", ".join(names)[:160]))
        if key == "action" and value in ("return", "discard"):
            self.warn_retries()

    def reset_highlighted(self):
        rows = [self.opt_model.rows[self.opt_table.convertRowIndexToModel(i)] for i in self.opt_table.getSelectedRows()]
        if not rows:
            JOptionPane.showMessageDialog(self.frame, "Highlight (click) the feeder rows to reset.")
            return

        def change(data):
            for x in rows:
                feederopts.clear_own(data, x["hwid"])
        self._write(change)
        self.opt_model.refresh()
        self.log("own options reset to defaults: %s" % [x["feeder"].getName() for x in rows])
        self.info.setText("%d feeder(s) use the defaults again ('While feeding' tick kept)" % len(rows))

    def save_defaults(self):
        try:
            every = feederopts.validate("every", self.every.getText().strip())
            maxmm = feederopts.validate("max_mm", self.maxmm.getText().strip())
            thr = dict((t, float(f.getText())) for t, f in self.pv_fields.items())
        except ValueError as e:
            JOptionPane.showMessageDialog(self.frame, "Not saved: %s\n('every' whole number >= 1, max correction "
                                          "0.05 ... 2 mm, thresholds numbers in vacuum counts)." % e)
            return
        if any(v <= 0 for v in thr.values()):
            JOptionPane.showMessageDialog(self.frame, "Thresholds must be above 0.")
            return
        action = feederopts.ACTIONS[self.pv_action.getSelectedIndex()]

        def change(data):
            fw = data.setdefault("feedwatch", {})
            fw.update(every=every, max_mm=maxmm, confirm=bool(self.confirm.isSelected()),
                      skip_if_part=bool(self.skip.isSelected()))
            pvd = data.setdefault("pickvac", {})
            pvd.update(enabled=bool(self.pv_on.isSelected()), threshold=thr, action=action,
                       fallback_feed_next=bool(self.pv_feed_next.isSelected()))
        self._write(change)
        self.opt_model.refresh()
        self.log("defaults: feedwatch %s | pickvac %s" % (self.settings.data["feedwatch"], self.settings.data["pickvac"]))
        self.info.setText("defaults saved: every %d feeds, max %.2f mm, pick vacuum %s (%s) - feeders with own values unchanged"
                          % (every, maxmm, "ON" if self.pv_on.isSelected() else "off", action))
        if self.pv_on.isSelected() and action in ("return", "discard"):
            self.warn_retries()

    def warn_retries(self):
        zero = self.job_parts_without_retry()
        if zero:
            JOptionPane.showMessageDialog(self.frame, "'Pick again' needs the part's pick retry count >= 1.\n"
                                          "%d part(s) of the open job have 0 (then only re-centring is done):\n%s\n\n"
                                          "Use 'Pick retries...' to set them."
                                          % (len(zero), ", ".join(sorted(str(p.getId()) for p in zero)[:12])))

    def job_parts_without_retry(self):
        from lumen import jobinfo
        job = gui.getJobTab().getJob() if gui is not None and gui.getJobTab() is not None else None
        parts = {}
        if job is not None:
            for bl, pl, placed in jobinfo.job_placements(job):
                if pl.getPart() is not None:
                    parts[unicode(pl.getPart().getId())] = pl.getPart()
        return [p for p in parts.values() if p.getPickRetryCount() < 1]

    def pick_retries(self):
        zero = self.job_parts_without_retry()
        if not zero:
            JOptionPane.showMessageDialog(self.frame, "All parts of the open job have a pick retry count >= 1 (or no job is open).")
            return
        if JOptionPane.showConfirmDialog(self.frame, "Set the pick retry count to 2 for %d part(s) of the open job?\n%s\n\n"
                                         "OpenPnP then discards a failed pick and picks again (also its own vacuum check).\n"
                                         "This changes parts.xml when the configuration is saved." % (
                                             len(zero), ", ".join(sorted(str(p.getId()) for p in zero)[:20])),
                                         "Pick retries", JOptionPane.OK_CANCEL_OPTION) != JOptionPane.OK_OPTION:
            return
        for p in zero:
            p.setPickRetryCount(2)
        self.log("pick retry count set to 2 for: %s" % sorted(str(p.getId()) for p in zero))
        self.info.setText("pick retry count 2 set for %d part(s) - save the configuration to keep it" % len(zero))

    # -- one feeder: go to / identify -----------------------------------------------------
    def tab_key(self):
        """Key (TABS) of the tab shown."""
        title = str(self.tabs.getTitleAt(self.tabs.getSelectedIndex()))
        return dict((t, k) for k, t in TABS).get(title)

    def clicked(self):
        """The row clicked in the tab shown, for Camera to feeder / Identify: {feeder, photon, job} (+ uuid, addr on
        the Unfeed tab, where a feeder on the bus may not be set up in OpenPnP: feeder None)."""
        tab = self.tab_key()
        if tab == "assign":
            f = self.assign.selected_feeder()
            if f is None:
                JOptionPane.showMessageDialog(self.frame, "Select a feeder in the lower list first.")
                return None
            return {"feeder": f, "photon": hasattr(f, "getHardwareId"), "job": None}
        if tab == "unfeed":                               # bench 2026-12-16: this tab's own table, not the first tab's
            t = self.unfeed.table
            i = t.getSelectedRow()
            if i < 0:
                JOptionPane.showMessageDialog(self.frame, "Click a feeder row first.")
                return None
            r = t.getModel().rows[t.convertRowIndexToModel(i)]
            if str(r.get("uuid", "")).startswith("pbl-"):
                JOptionPane.showMessageDialog(self.frame, "%s: in the bus loader - no LED, no pick location." % r["name"])
                return None
            return {"feeder": r.get("feeder"), "photon": True, "job": None, "uuid": r.get("uuid"), "addr": r.get("addr"),
                    "name": r.get("name")}
        t = self.opt_table if tab == "options" else self.table
        i = t.getSelectedRow()
        if i < 0:
            JOptionPane.showMessageDialog(self.frame, "Click a feeder row first.")
            return None
        return t.getModel().rows[t.convertRowIndexToModel(i)]

    def go_to(self):
        if self.tab_key() == "check":
            self.camera_row(self.table.getSelectedRow())
            return
        x = self.clicked()
        if x is None:
            return
        if x["feeder"] is None:
            JOptionPane.showMessageDialog(self.frame, "%s is not set up in OpenPnP: no pick location to go to "
                                          "(Identify blinks its LED)." % x.get("name"))
            return
        self.camera_to(x, "")

    def camera_step(self, d):
        """<< Previous / Next >>: the camera round over the rows shown in 'Check pick locations' (wraps round)."""
        self.tabs.setSelectedIndex(0)
        n = self.table.getRowCount()
        if n == 0:
            JOptionPane.showMessageDialog(self.frame, "No feeder shown (no job open? untick 'only feeders of the open job').")
            return
        cur = self.table.getSelectedRow()
        self.camera_row((0 if d > 0 else n - 1) if cur < 0 else (cur + d) % n)

    def camera_row(self, vi):
        if vi < 0 or vi >= self.table.getRowCount():
            JOptionPane.showMessageDialog(self.frame, "Click a feeder row (or press Next >>).")
            return
        self.table.setRowSelectionInterval(vi, vi)
        self.table.scrollRectToVisible(self.table.getCellRect(vi, 0, True))
        x = self.model.rows[self.table.convertRowIndexToModel(vi)]
        self.camera_to(x, "%d / %d: " % (vi + 1, self.table.getRowCount()))

    def camera_to(self, x, pos):
        f = x["feeder"]
        if self.busy or not oppnp.confirm_ready(machine, gui, self.frame, "Cannot move the camera"):
            return
        if not machine.isHomed():
            JOptionPane.showMessageDialog(self.frame, "Cannot move the camera: the machine is not homed.")
            return
        self.busy = True
        self.info.setText("camera to %s ..." % f.getName())
        job = x.get("job") or {}

        def work():
            try:
                pick = oppnp.run_machine_task(machine, lambda: feedercheck.go_to(machine, f))
                slot = slot_of(f, x.get("res"))
                text = "%scamera at slot %s, %s - %s%s (X %.3f Y %.3f)" % (
                    pos, "?" if slot is None else slot, f.getName(), f.getPart().getId() if f.getPart() else "-",
                    " (%s), %s left, %s" % (feederassign.short(job["refs"], 4), job["remaining"], job["status"])
                    if job else "", pick.getX(), pick.getY())
                self.log(text)
            except (Exception, JavaException) as e:
                text = "camera not moved to %s: %s" % (f.getName(), e)
            finally:
                self.busy = False
            oppnp.on_ui(lambda: self.info.setText(text))
        oppnp.in_background(work)

    def identify(self):
        x = self.clicked()
        if x is None:
            return
        if not x["photon"]:
            JOptionPane.showMessageDialog(self.frame, "%s is not a Photon feeder: no LED." % x["feeder"].getName())
            return
        if x["feeder"] is None and x.get("addr") is None:
            JOptionPane.showMessageDialog(self.frame, "%s is not on the bus now: scan first." % x.get("name"))
            return
        if not oppnp.confirm_ready(machine, gui, self.frame, "Cannot identify"):
            return
        name = x["feeder"].getName() if x["feeder"] is not None else x.get("name")

        def blink():
            if x["feeder"] is not None:
                return feedercheck.identify(machine, x["feeder"])
            return feedercheck.identify_uuid(machine, x["uuid"], x["addr"])   # on the bus, not set up in OpenPnP

        def work():
            try:
                addr = oppnp.run_machine_task(machine, blink)
                oppnp.on_ui(lambda: self.info.setText("%s (address %d) is blinking" % (name, addr)))
            except (Exception, JavaException) as e:
                oppnp.on_ui(lambda: self.info.setText("identify failed: %s" % e))
        oppnp.in_background(work)

    # -- check --------------------------------------------------------------------------
    def select(self, pred):
        for x in self.model.rows:
            x["sel"] = pred(x) and self.shown(x) and x["photon"]
        self.model.fireTableDataChanged()

    def selected(self):
        return [x for x in self.model.rows if x["sel"]]

    def check(self):
        rows = self.selected()
        if not rows:
            JOptionPane.showMessageDialog(self.frame, "Tick at least one feeder.")
            return
        if not oppnp.confirm_ready(machine, gui, self.frame, "Cannot check"):
            return
        self.busy = True
        self.model.locked = True
        self.check_btn.setEnabled(False)

        def work():
            from org.openpnp.machine.reference import ReferenceFeeder
            try:
                for i, x in enumerate(rows):
                    oppnp.on_ui(lambda i=i: self.info.setText("checking %d of %d: %s" % (i + 1, len(rows), x["feeder"].getName())))
                    try:
                        res = oppnp.run_machine_task(machine, lambda f=x["feeder"]: feedercheck.check_feeder(machine, f, self.save_dir))
                    except (Exception, JavaException) as e:
                        res = {"error": str(e)}
                    x["res"] = res
                    x["status"] = verdict(res, self.unfed_text(x["feeder"]))
                    if res.get("part_at_pick"):
                        x["feeder"].setFeedOptions(ReferenceFeeder.FeedOptions.SkipNext)
                        x["status"] += "; next feed SKIPPED (part already at pick)"
                    self.log("%s slot %s: %s | %s" % (x["feeder"].getName(), res.get("slot"), x["status"],
                                                       dict((k, v) for k, v in res.items() if k != "holes")))
                    oppnp.on_ui(self.model.fireTableDataChanged)
                n_ok = len([x for x in rows if x.get("status", "").startswith("OK")])
                oppnp.on_ui(lambda: self.info.setText("%d checked, %d OK. Images: %s" % (len(rows), n_ok, self.save_dir)))
            finally:
                self.busy = False
                self.model.locked = False
                oppnp.on_ui(lambda: self.check_btn.setEnabled(True))
        oppnp.in_background(work)

    # -- pick location set by hand: click the pocket centre in the check photo ----------------
    def hand_offset(self):
        """Photo of the pick location, click the pocket, apply.  Any feeder whose pick location this tool can move
        (Photon, tray, strip): the photo of the last check, or - not checked / not a Photon feeder - a new photo
        taken now with the top camera at the pick location (camera only, no feed, no pick)."""
        x = self.clicked()
        if x is None:
            return
        f = x["feeder"]
        if feedercheck.offset_kind(f) is None:
            JOptionPane.showMessageDialog(self.frame, "%s (%s): this tool cannot move its pick location; set it in "
                                                      "the OpenPnP feeder editor." % (f.getName(), f.__class__.__name__))
            return
        from org.openpnp.model import LengthUnit
        mm = LengthUnit.Millimeters
        res = x.get("res") or {}
        if res.get("image") and res.get("upp") and os.path.isfile(res["image"]):
            from java.io import File
            from javax.imageio import ImageIO
            self.hand_window(x, f, res, ImageIO.read(File(res["image"])), res["size"], res["upp"], res.get("pick"))
            return
        # no check photo: one now, at the pick location
        if not oppnp.confirm_ready(machine, gui, self.frame, "Cannot move the camera"):
            return
        if not machine.isHomed():
            JOptionPane.showMessageDialog(self.frame, "Cannot move the camera: the machine is not homed.")
            return
        try:
            p = f.getPickLocation().convertToUnits(mm)
        except (Exception, JavaException) as e:
            JOptionPane.showMessageDialog(self.frame, "%s has no pick location: %s" % (f.getName(), e))
            return
        p0 = (p.getX(), p.getY(), p.getZ())
        self.info.setText("%s: camera to the pick location (photo for the hand offset) ..." % f.getName())

        def work():
            try:
                im, u = oppnp.run_machine_task(machine, lambda: feedercheck.photo_at(machine, p0[0], p0[1], p0[2]))
                self.log("%s: hand offset photo at the pick location X %.3f Y %.3f" % (f.getName(), p0[0], p0[1]))

                def show():
                    self.info.setText("")
                    x.setdefault("res", res)
                    self.hand_window(x, f, res, im, (im.getWidth(), im.getHeight()), u, p0)
                oppnp.on_ui(show)
            except (Exception, JavaException) as e:
                oppnp.on_ui(lambda: self.info.setText("%s: camera not moved: %s" % (f.getName(), e)))
        oppnp.in_background(work)

    def hand_window(self, x, f, res, img, size, upp, p0):
        from org.openpnp.model import LengthUnit
        mm = LengthUnit.Millimeters
        photon = feedercheck.offset_kind(f) == "photon"

        def pick_now():
            p = f.getPickLocation().convertToUnits(mm)
            return p.getX(), p.getY(), p.getZ()
        # where the shown photo was taken (absolute, mm): centred on the pick location of that time.  Offsets count
        # from the pick location NOW, so an Apply followed by another click on the same photo does not move twice.
        p0 = p0 or pick_now()
        state = {"click": None, "size": size, "upp": upp, "at": (p0[0], p0[1]), "z": p0[2], "busy": False,
                 "fid": None}                        # the nose fiducial run: feedercheck.go_to_fiducial() minus the image

        def centre():
            """Photo centre - pick location now (mm)."""
            px, py, _ = pick_now()
            return state["at"][0] - px, state["at"][1] - py

        def pick_px():
            (w, h), (ux, uy), (cx, cy) = state["size"], state["upp"], centre()
            return w / 2.0 - cx / ux, h / 2.0 + cy / uy

        def offset():
            """Offset to apply = clicked point - pick location now (mm, machine frame), or None."""
            if not state["click"]:
                return None
            dx, dy = feedercheck.click_offset(state["click"][0], state["click"][1], state["size"], state["upp"])
            cx, cy = centre()
            return cx + dx, cy + dy

        def to_px(ax, ay):
            (w, h), (ux, uy) = state["size"], state["upp"]
            return w / 2.0 + (ax - state["at"][0]) / ux, h / 2.0 - (ay - state["at"][1]) / uy

        def overlay(g, k):
            px, py = pick_px()
            zoomview.cross(g, px, py, 22, Color.RED, k, 2.5)                                 # pick location now
            fid = state["fid"]
            if fid and fid["found"]:
                fx, fy = to_px(fid["found"]["x"], fid["found"]["y"])
                r = 0.5 / state["upp"][0]
                g.setColor(Color(0, 200, 0))
                g.drawOval(int(fx - r), int(fy - r), int(2 * r), int(2 * r))
            if state["click"]:
                zoomview.cross(g, state["click"][0], state["click"][1], 22, Color(30, 144, 255), k, 3.0)

        def text():
            c = centre()
            moved = abs(c[0]) > 0.005 or abs(c[1]) > 0.005
            base = ("<b>%s</b> (slot %s, part %s): %s<br>Zoom in (mouse wheel), then <b>click the centre of the pick "
                    "pocket</b>. Red cross = pick location now%s, blue = your click. Pocket not in the photo: click "
                    "towards it and <i>Camera here</i> (new photo there), or <i>Camera to slot location</i>."
                    % (f.getName(), res.get("slot") or slot_of(f, res) or "-", f.getPart().getId() if f.getPart() else "-",
                       x.get("status", ""), " (outside this photo when not shown)" if moved else " (photo centre)"))
            if moved:
                base += "<br>Photo taken %+.2f / %+.2f mm from the pick location now." % c
            fid = state["fid"]
            if fid:
                px, py, _ = pick_now()
                if fid["found"]:
                    m = fid["found"]
                    base += ("<br><b>Feeder fiducial</b> (green): X %.3f / Y %.3f, %d side mark(s)%s. The pick location "
                             "now is <b>%+.2f / %+.2f mm</b> from it (feeder CAD: %+.2f / %+.2f, +-2 mm along the tape)."
                             % (m["x"], m["y"], m["sides"],
                                " at %s mm" % " / ".join("%.2f" % d for d in m["side_mm"]) if m["side_mm"] else "",
                                px - m["x"], py - m["y"], px - fid["nominal"][0], py - fid["nominal"][1]))
                    far = ((m["x"] - fid["nominal"][0]) ** 2 + (m["y"] - fid["nominal"][1]) ** 2) ** 0.5
                    if far > 3.0:
                        base += ("<br><font color='#c00000'>%.1f mm from where the feeder CAD puts it: check that the "
                                 "green circle is on this feeder's centre mark.</font>" % far)
                else:
                    base += ("<br><b>Feeder fiducial not recognised</b> in this photo (taken where the feeder CAD puts "
                             "it, %+.2f / %+.2f mm from the pick location). Click on it and <i>Camera here</i> to look "
                             "closer." % (fid["nominal"][0] - px, fid["nominal"][1] - py))
            o = offset()
            if o:
                base += "<br><b>Offset to apply: %+.2f / %+.2f mm</b> (%.2f mm)." % (o[0], o[1], (o[0] ** 2 + o[1] ** 2) ** 0.5)
            return "<html><body style='font-family:sans-serif;font-size:11pt'>%s</body></html>" % base

        def click(ix, iy):
            state["click"] = (ix, iy)
            view.info.setText(text())
            view.repaint()

        def photo_to(w, ax, ay, what, job=None):
            """New photo with the camera at (ax, ay) mm; clicks then count from there.  job: instead, a machine task
            returning feedercheck.go_to_fiducial()'s dict (camera to the nose fiducial)."""
            if state["busy"]:
                return
            if not oppnp.confirm_ready(machine, gui, w, "Cannot move the camera"):
                return
            if not machine.isHomed():
                JOptionPane.showMessageDialog(w, "Cannot move the camera: the machine is not homed.")
                return
            state["busy"] = True
            view.info.setText("<html>camera to %s ...</html>" % what)

            def work():
                try:
                    if job is None:
                        im, u = oppnp.run_machine_task(machine, lambda: feedercheck.photo_at(machine, ax, ay, state["z"]))
                        r = {"img": im, "upp": u, "at": (ax, ay)}
                    else:
                        r = oppnp.run_machine_task(machine, job)
                    im = r["img"]
                    fid = dict((k, v) for k, v in r.items() if k != "img") if job is not None else None

                    def show():
                        state.update({"size": (im.getWidth(), im.getHeight()), "upp": r["upp"], "at": r["at"],
                                      "click": None, "fid": fid})
                        view.set_image(im)
                        view.info.setText(text())
                    oppnp.on_ui(show)
                    self.log("%s: hand offset photo at %s X %.3f Y %.3f%s" % (
                        f.getName(), what, r["at"][0], r["at"][1], "" if fid is None else
                        ": fiducial %s" % ("X %.3f Y %.3f, %d side mark(s)" % (fid["found"]["x"], fid["found"]["y"],
                                                                             fid["found"]["sides"])
                                           if fid["found"] else "not recognised")))
                except (Exception, JavaException) as e:
                    oppnp.on_ui(lambda: view.info.setText("<html>camera not moved: %s</html>" % e))
                finally:
                    state["busy"] = False
            oppnp.in_background(work)

        def camera_here(w):
            o = offset()
            if o is None:
                JOptionPane.showMessageDialog(w, "Click in the photo where the camera shall go (towards the pocket).")
                return
            px, py, _ = pick_now()
            photo_to(w, px + o[0], py + o[1], "the clicked point")

        def camera_slot(w):
            s = feedercheck.slot_xy(f)
            if s is None:
                JOptionPane.showMessageDialog(w, "%s has no slot location." % f.getName())
                return
            photo_to(w, s[0], s[1], "the slot location")

        def camera_fiducial(w):
            photo_to(w, None, None, "the feeder fiducial", lambda: feedercheck.go_to_fiducial(machine, f, res))

        def apply_click(w):
            o = offset()
            if o is None:
                JOptionPane.showMessageDialog(w, "Click the centre of the pick pocket in the photo first.")
                return
            dx, dy = o
            d = (dx * dx + dy * dy) ** 0.5
            warn = ("\n\nLarge move (%.1f mm): make sure the blue cross is on the pocket of THIS feeder, not of a "
                    "neighbouring tape. The pocket at the pick location is EMPTY after a pick (OpenPnP feeds before each "
                    "pick): do not move the pick location onto the next part." % d) if d > 1.2 else ""
            uf = self.unfed_text(f)
            if uf:
                warn = ("\n\nWARNING: the tape is %s (Unfeed and restore tapes). A pick location set now is wrong "
                        "after the restore. Restore first, then set it." % uf) + warn
            if JOptionPane.showConfirmDialog(w, "Move the pick location of %s by %+.2f / %+.2f mm?%s" % (f.getName(), dx, dy, warn),
                                             "Set offset by hand", JOptionPane.OK_CANCEL_OPTION) != JOptionPane.OK_OPTION:
                return
            try:
                before, after = feedercheck.apply_pocket_offset(f, dx, dy, limit_mm=None)
                x["status"] = "offset set by hand: pick %.3f/%.3f -> %.3f/%.3f (check again)" % (
                    before.getX(), before.getY(), after.getX(), after.getY())
                res["pocket_dx"] = None
                self.log("%s: %s (clicked %+.3f / %+.3f mm)" % (f.getName(), x["status"], dx, dy))
                self.model.fireTableDataChanged()
                w.dispose()
            except (Exception, JavaException) as e:
                JOptionPane.showMessageDialog(w, "Not applied: %s" % e)

        buttons = [("Camera here (new photo)", camera_here, "Move the camera to the point you clicked and take a new "
                    "photo there (to find a pocket outside this photo).")]
        if photon:
            buttons += [("Camera to slot location", camera_slot, "Move the camera to the feeder's slot location (its "
                         "rough position captured at set-up) and take a new photo."),
                        ("Camera to feeder fiducial", camera_fiducial, "Move the camera to the round marks on the feeder "
                         "nose (about 13 mm from the pick location towards the nose), find the centre mark and show how "
                         "far the pick location is from it.")]
        buttons.append(("Apply this offset", apply_click, "Move the pick location onto the point you clicked (any "
                        "distance, after a confirmation). " + {
                            "photon": "Photon feeder: its offset changes.",
                            "strip": "Strip feeder: both reference holes move (the whole strip).",
                            "location": "Tray / other feeder: its location moves, every tray position with it."}[
                            feedercheck.offset_kind(f)]))
        fr, view = zoomview.image_window("Set offset by hand: %s" % f.getName(), img, "", overlay, click, buttons,
                                         self.frame)
        view.info.setText(text())

    def unfed_text(self, f):
        """'unfed 3.0 mm' / 'unfed, position uncertain' when Unfeed and restore tapes has this feeder's tape driven
        back (lumen/unfeed.json), else None."""
        try:
            hw = f.getHardwareId() if hasattr(f, "getHardwareId") else None
            e = self.unfeed.store.feeder(str(hw).upper()) if hw else None
        except (Exception, JavaException):
            return None
        if not e:
            return None
        if e.get("uncertain"):
            return "unfed, position uncertain"
        return "unfed %.1f mm" % (e["tenths"] / 10.0) if e.get("tenths", 0) > 0 else None

    def apply(self):
        rows = [x for x in self.selected() if (x.get("res") or {}).get("pocket_dx") is not None]
        unfed = [x for x in rows if self.unfed_text(x["feeder"])]
        amb = [x for x in rows if x not in unfed and x["res"].get("ambiguous")]
        rows = [x for x in rows if x not in unfed and x not in amb]
        if amb:
            JOptionPane.showMessageDialog(self.frame, "Not changed - pitch 8 mm or more and no pocket seen: the hole-based "
                                          "centre may be the web between two pockets. Look at the photo and use Set offset "
                                          "by hand:\n\n" + "\n".join(x["feeder"].getName() for x in amb))
        if unfed:
            JOptionPane.showMessageDialog(self.frame, "Not changed - the tape of these feeders is driven back (Unfeed and "
                                          "restore tapes); restore them first, then check again:\n\n" + "\n".join(
                                              "%s: %s" % (x["feeder"].getName(), self.unfed_text(x["feeder"])) for x in unfed))
        if not rows:
            if not unfed:
                JOptionPane.showMessageDialog(self.frame, "Check the feeders first (rows with a measured pocket offset).")
            return
        txt = "\n".join("%s: move pick %+.2f / %+.2f mm" % (x["feeder"].getName(), x["res"]["pocket_dx"], x["res"]["pocket_dy"])
                        for x in rows)
        if JOptionPane.showConfirmDialog(self.frame, "Move the pick location onto the pocket centre?\n\n" + txt,
                                         "Apply offset", JOptionPane.OK_CANCEL_OPTION) != JOptionPane.OK_OPTION:
            return
        for x in rows:
            try:
                before, after = feedercheck.apply_pocket_offset(x["feeder"], x["res"]["pocket_dx"], x["res"]["pocket_dy"])
                x["status"] = "offset applied: pick %.3f/%.3f -> %.3f/%.3f (check again)" % (
                    before.getX(), before.getY(), after.getX(), after.getY())
                self.log("%s: %s" % (x["feeder"].getName(), x["status"]))
            except (Exception, JavaException) as e:
                x["status"] = "not applied: %s" % e
            x["res"]["pocket_dx"] = None
        self.model.fireTableDataChanged()


def open_window():
    """The Feeders window that is open (its PartCheck), or None.  Found through the Swing windows, so it works from
    any script engine (each menu script runs in its own Python interpreter)."""
    from java.awt import Window
    for w in Window.getWindows():
        try:
            if isinstance(w, JFrame) and w.isDisplayable():
                pc = w.getRootPane().getClientProperty(WINDOW_KEY)
                if pc is not None and hasattr(pc, "focus"):
                    return pc
        except (Exception, JavaException):
            pass
    return None


def show(scripting_, machine_, gui_, tab=None, part=None):
    """Open the Feeders window on tab (key of TABS), or bring the open one to the front on that tab."""
    global scripting, machine, gui
    pc = open_window()
    if pc is not None:
        pc.focus(tab, part)
        from java.awt import Frame
        pc.frame.setState(Frame.NORMAL)
        pc.frame.toFront()
        return pc
    scripting, machine, gui = scripting_, machine_, gui_
    return PartCheck(tab, part)
