# Feeders > Unfeed / restore (lib/lumen/unfeedui.py, lib/lumen/unfeed.py) on OpenPnP's SIMULATED machine, headless:
# the real tab, a simulated Photon bus at packet level (hex through lumen.photon.Bus, protocol of firmware v1.0.7).
#   tests/run_unfeed_sim.sh
import os
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(sys.argv[0]))
sys.path.insert(0, os.path.join(HERE, "..", "lib"))
sandbox = sys.argv[1]

from java.io import File
from java.lang import System as _Sys
from org.openpnp.model import Configuration, Part
Configuration.initialize(File(sandbox))
Configuration.get().load()
cfg = Configuration.get()
machine = cfg.getMachine()
results = []


def check(name, cond, detail=""):
    results.append(bool(cond))
    _Sys.out.println("  [%s] %s %s" % ("PASS" if cond else "FAIL", name, detail))


from lumen import oppnp, photon, unfeed, unfeedui


class SimTransport(object):
    """Photon feeders at addresses; hex packets in / out like Marlin's M485 reply."""

    def __init__(self, feeders):
        self.feeders = feeders                  # addr -> dict(uuid=[12 bytes], pos, busy_until, drop_reply)
        self.lock = threading.Lock()

    def transact_hex(self, hexs):
        with self.lock:
            p = photon.from_hex(hexs)
            addr, pid, cmd, pay = p[0], p[2], p[5], p[6:]
            f = self.feeders.get(addr)
            if f is None or time.time() < f.get("busy_until", 0):
                return "TIMEOUT"
            if cmd == 0x01:
                data = [0] + f["uuid"]
            elif cmd == 0x02:
                data = [0] if pay == f["uuid"] else [1]
            elif cmd == 0xBF:
                sub = pay[0]
                ver = [ord(c) for c in "v1.0.7"] + [0]
                data = ([0] + ver + [0] * (20 - len(ver))) if sub == 0 else [1]
            elif cmd in (unfeed.MOVE_FORWARD, unfeed.MOVE_BACKWARD):
                d = pay[0]
                f["pos"] += d if cmd == unfeed.MOVE_FORWARD else -d
                f["moves"].append(d if cmd == unfeed.MOVE_FORWARD else -d)
                ms = 20 + d
                f["busy_until"] = time.time() + ms / 1000.0
                if f.get("drop_reply"):
                    return "TIMEOUT"
                data = [0, ms >> 8, ms & 255]
            elif cmd == unfeed.MOVE_STATUS:
                data = [0]
            else:
                data = [0xFF]
            hdr = [0, addr, pid, len(data)]
            return photon.to_hex(hdr + [photon.crc8(hdr + data)] + data)


UUIDS = {3: [0x00, 0x33, 0x00, 0x1E, 0x41, 0x48, 0x57, 0x19, 0x20, 0x31, 0x37, 0x39],
         7: [0x00, 0x23, 0x00, 0x27, 0x41, 0x48, 0x57, 0x19, 0x20, 0x31, 0x37, 0x39],
         9: [0x00, 0x0F, 0x00, 0x1C, 0x46, 0x48, 0x57, 0x04, 0x20, 0x33, 0x35, 0x35]}
sim = SimTransport(dict((a, {"uuid": u, "pos": 0, "moves": []}) for a, u in UUIDS.items()))

# two of the three are set up in OpenPnP (Photon feeders with the hardware id), enabled
from org.openpnp.machine.photon import PhotonFeeder
part = cfg.getParts()[0]
op = {}
for a in (3, 7):
    f = PhotonFeeder()
    f.setName("Photon %d" % a)
    f.setHardwareId(photon.to_hex(UUIDS[a]).upper())
    f.setSlotAddress(a)
    f.setPart(part)
    f.setEnabled(True)
    machine.addFeeder(f)
    op[a] = f
machine.setEnabled(True)
check("this sim: PhotonFeeder.isEnabled() false (no slot location) although ticked - enabled_flag reads the tick",
      not op[3].isEnabled() and unfeedui.enabled_flag(op[3]))


class Scr(object):
    def getScriptsDirectory(self):
        return File(os.path.join(sandbox, "scripts"))


class Pane(object):
    OK_OPTION, CANCEL_OPTION, YES_OPTION, OK_CANCEL_OPTION, YES_NO_OPTION = 0, 2, 0, 2, 0
    messages = []

    @staticmethod
    def showConfirmDialog(*a):
        Pane.messages.append(a[1])
        return 0

    @staticmethod
    def showMessageDialog(*a):
        Pane.messages.append(a[1])


unfeedui.JOptionPane = Pane
oppnp.confirm_ready = lambda *a, **k: True


def make():
    t = unfeedui.Unfeed(machine, None, Scr(), None)
    t.bus = lambda: photon.Bus(sim)
    t.store.settings()["scan_last"] = 10
    return t


def wait(t, s=30):
    end = time.time() + s
    time.sleep(0.2)
    while t.busy and time.time() < end:
        time.sleep(0.05)
    time.sleep(0.3)                                     # on_ui updates


ui = make()
ui.scan()
wait(ui)
names = [x["name"] for x in ui.model.rows]
check("scan: 3 feeders on the bus, OpenPnP names, the third 'not in OpenPnP', firmware read",
      len(ui.model.rows) == 3 and names[0].startswith("Photon 3") and "not in OpenPnP" in names[2]
      and all(x["fw"] == "v1.0.7" for x in ui.model.rows), [(x["name"], x["fw"], x["state"]) for x in ui.model.rows])
ui.select(True)
ui.go(False)
check("unfeed without a distance refused", "Set the unfeed distance first" in Pane.messages[-1], Pane.messages[-1:])
ui.dist.setText("3.0")
ui.step.setSelectedItem("1.0 mm")
ui.pause.setText("0.0")
ui.cam_check.setSelected(False)
ui.select(True)
ui.go(False)
wait(ui)
pos = dict((a, sim.feeders[a]["pos"]) for a in UUIDS)
check("unfeed: all 3 feeders 3.0 mm back in 1 mm steps", pos == {3: -30, 7: -30, 9: -30}
      and sim.feeders[3]["moves"] == [-10, -10, -10], (pos, sim.feeders[3]["moves"]))
flag = unfeedui.enabled_flag
check("unfeed: the OpenPnP feeders disabled while unfed", not flag(op[3]) and not flag(op[7]))
check("state shown: '3.0 mm back since ...'", all(x["state"].startswith("3.0 mm back since") for x in ui.model.rows),
      [x["state"] for x in ui.model.rows])
ui.go(False)
check("unfeed again at the same distance: nothing to do (back 3.0 mm already)",
      "3.0 mm or more already" in Pane.messages[-1], Pane.messages[-1:])
ui.dist.setText("4.0")
n0 = len(Pane.messages)
ui.go(False)
wait(ui)
key = lambda a: [k for k in ui.store.data["feeders"] if k.lower() == photon.to_hex(UUIDS[a]).lower()][0]
pos = dict((a, sim.feeders[a]["pos"]) for a in UUIDS)
check("unfeed partly unfed feeders (bench 2026-12-17): only the rest, 1.0 mm, to 4.0 mm; still disabled, "
      "'enabled before' kept", pos == {3: -40, 7: -40, 9: -40} and sim.feeders[3]["moves"][-1:] == [-10]
      and len(sim.feeders[3]["moves"]) == 4 and not flag(op[3]) and ui.store.feeder(key(3)).get("was_enabled"),
      (pos, sim.feeders[3]["moves"], ui.store.feeder(key(3))))
check("confirmation lists the partly unfed feeders", any("only the rest of the way" in m for m in Pane.messages[n0:]),
      Pane.messages[n0:])
ui.dist.setText("3.0")
for a in UUIDS:                                     # back to 3.0 mm, as the restart part below expects
    ui.store.add(key(a), -10)
    sim.feeders[a]["pos"] += 10

# OpenPnP closed and opened again, feeder 7 moved to slot 12 meanwhile
ui2 = make()
check("after a restart, before a scan: the unfed feeders listed as 'bus not scanned yet' (not 'NOT ON THE BUS')",
      len(ui2.model.rows) == 3 and all("bus not scanned yet" in x["name"] for x in ui2.model.rows), [x["name"] for x in ui2.model.rows])
sim.feeders[12] = sim.feeders.pop(7)
ui2.store.settings()["scan_last"] = 15
ui2.scan()
wait(ui2)
r12 = [x for x in ui2.model.rows if x["addr"] == 12]
check("scan: feeder 7 found at address 12, its saved unfeed kept (same UUID)",
      r12 and r12[0]["name"].startswith("Photon 7") and r12[0]["state"].startswith("3.0 mm back"), [(x["addr"], x["name"]) for x in ui2.model.rows])
ui2.select(True)
ui2.cam_check.setSelected(False)
ui2.pause.setText("0.0")
ui2.go(True)
wait(ui2)
pos = dict((a, sim.feeders[a]["pos"]) for a in sim.feeders)
check("restore: every feeder forward by its saved distance (back at 0), feeder 7 at its new address",
      pos == {3: 0, 12: 0, 9: 0}, pos)
check("restore: OpenPnP feeders enabled again, nothing unfed", flag(op[3]) and flag(op[7])
      and ui2.store.unfed() == {}, ui2.store.unfed())

# a lost reply: the feeder is UNCERTAIN, stays disabled, restore warns
sim.feeders[3]["drop_reply"] = True
for x in ui2.model.rows:
    x["sel"] = x["addr"] == 3
ui2.go(False)
wait(ui2)
r3 = [x for x in ui2.model.rows if x["addr"] == 3][0]
check("lost move reply: UNCERTAIN shown, stopped after one step, still disabled in OpenPnP",
      r3["state"].startswith("UNCERTAIN") and sim.feeders[3]["moves"][-1:] == [-10] and not flag(op[3]),
      (r3["state"], sim.feeders[3]["moves"][-3:]))
sim.feeders[3]["drop_reply"] = False
time.sleep(0.2)
ui2.go(True)
check("restore of an UNCERTAIN feeder names it in the question", "UNCERTAIN" in Pane.messages[-1], Pane.messages[-1:])
wait(ui2)
ui2.mark_ready()
wait(ui2)
check("Mark as ready: forgotten, enabled again", ui2.store.feeder(r3["uuid"]) is None and flag(op[3]))
# Detect with camera: the simulated camera shows no tape, so the analysis is stubbed per feeder
seen = {3: (True, 3, 2, 4, 3), 12: (False, 0, 0, 4, 3)}       # part_at_pick, visible, behind, pockets, behind pockets


def fake_window(machine_, f, save_dir=None):
    a = f.getSlotAddress()
    pa, vis, beh, pp, bp = seen[int(a)]
    n, t = unfeed.window_verdict(pa, vis, beh, "paper", pp, bp)
    return {"needs": n, "text": t, "pick": {}, "behind_parts": beh, "edge_mm": 7.2, "images": []}


_orig_wc = unfeed.window_check
unfeed.window_check = fake_window
op[7].setSlotAddress(12)
ui3 = make()
ui3.scan()
wait(ui3)
ui3.select(False)
ui3.detect()
wait(ui3)
sel = dict((x["addr"], x["sel"]) for x in ui3.model.rows)
chk = dict((x["addr"], x.get("check", "")) for x in ui3.model.rows)
check("Detect: the feeder with parts open in the window ticked, the empty one not, the one not in OpenPnP untouched",
      sel.get(3) is True and sel.get(12) is False and sel.get(9) is False
      and chk[3].startswith("NEEDS UNFEED") and chk[12].startswith("nothing to unfeed"), (sel, chk))
# unfeed with the camera check afterwards: the window must be empty now
seen[3] = (False, 0, 0, 4, 3)
ui3.cam_check.setSelected(True)
ui3.pause.setText("0.0")
ui3.dist.setText("1.0")
ui3.go(False)
wait(ui3)
r3 = [x for x in ui3.model.rows if x["addr"] == 3][0]
check("unfeed + camera check: 'OK - no part open in the window'", r3["check"].startswith("OK - no part open"), r3["check"])
seen[3] = (False, 0, 0, 1, 3)
ui3.camera_checks([r3], False)
check("too few pockets analysed after an unfeed -> LOOK, never a false OK", r3["check"].startswith("LOOK"), r3["check"])
unfeed.window_check = _orig_wc
check("camera check text: after unfeed / restore",
      unfeedui.check_text({"part_at_pick": False, "parts_visible": 0, "pockets": 3}, False).startswith("OK")
      and unfeedui.check_text({"part_at_pick": True, "parts_visible": 2, "pocket_dx": 0.1, "pocket_dy": 0.05},
                              True).startswith("OK - ready to feed")
      and unfeedui.check_text({"part_at_pick": True, "parts_visible": 3, "pocket_dx": 0.9, "pocket_dy": 0.0},
                              True).startswith("LOOK"))
_Sys.out.println("\n%d/%d checks passed" % (sum(results), len(results)))
_Sys.exit(0 if all(results) else 1)
