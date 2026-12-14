# -*- coding: utf-8 -*-
"""OpenPnP bindings for the Lumen scripts (Jython 2.7 inside OpenPnP only).

Nothing here changes OpenPnP or machine.xml: feeder packets go through the
existing "PhotonFeederData" actuator (M485 {Value} -> rs485-reply), exactly as
OpenPnP's own PhotonFeeder does; machine work runs as normal machine tasks.
"""
from __future__ import absolute_import, division, print_function

import json
import os
import time

from java.lang import Exception as JavaException
from java.lang import Runnable, Thread
from java.util.concurrent import Callable
from javax.swing import JOptionPane, SwingUtilities
from org.pmw.tinylog import Logger

PHOTON_ACTUATOR = "PhotonFeederData"


def lumen_dir(scripting):
    d = os.path.join(str(scripting.getScriptsDirectory().getParent()), "lumen")
    for sub in ("", "logs"):
        p = os.path.join(d, sub)
        if not os.path.isdir(p):
            os.makedirs(p)
    return d


def _settings_lock():
    """One lock for settings.json in the whole JVM (every script engine loads its own copy of this module)."""
    from java.lang import System
    from java.util.concurrent.locks import ReentrantLock
    props = System.getProperties()
    props.putIfAbsent("lumen.settings.lock", ReentrantLock())
    return props.get("lumen.settings.lock")


class Settings(object):
    """Small JSON settings file in ~/.openpnp2/lumen/settings.json, shared by all Lumen tools and hooks.

    set() re-reads the file and changes only its own key: an instance kept for a long time (the engine pool since
    OpenPnP started, an open tool window) must never write back its old copy over keys others changed meanwhile
    (bench 2026-12-14: every job start / pause wiped the feeders' "While feeding" options)."""

    def __init__(self, scripting):
        self.path = os.path.join(lumen_dir(scripting), "settings.json")
        self.data = self._read()

    def _read(self):
        try:
            f = open(self.path)
            try:
                return json.load(f)
            finally:
                f.close()
        except (IOError, OSError, ValueError):
            return {}

    def reload(self):
        self.data = self._read()
        return self.data

    def get(self, key, default=None):
        return self.data.get(key, default)

    def set(self, key, value):
        def change(data):
            data[key] = value
        self.update(change)

    def update(self, change):
        """Re-read the file, change(data) in place, write - under the JVM-wide lock."""
        lock = _settings_lock()
        lock.lock()
        try:
            data = self._read()
            change(data)
            tmp = self.path + ".tmp"
            f = open(tmp, "w")
            try:
                json.dump(data, f, indent=2, sort_keys=True)
            finally:
                f.close()
            os.rename(tmp, self.path)
            self.data = data
        finally:
            lock.unlock()


class FileLog(object):
    """Log to ~/.openpnp2/lumen/logs/<name>-<time>.log and to OpenPnP.log (INFO)."""

    def __init__(self, scripting, name):
        self.tag = name
        self.path = os.path.join(lumen_dir(scripting), "logs",
                                 "%s-%s.log" % (name, time.strftime("%Y%m%d-%H%M%S")))
        self.f = open(self.path, "a")

    def __call__(self, text):
        line = "%s %s" % (time.strftime("%H:%M:%S"), text)
        out = line + "\n"
        try:
            if isinstance(out, unicode):                    # Jython 2: non-ASCII part names (1\u00b5F)
                out = out.encode("utf-8")
        except NameError:                                   # CPython 3
            pass
        self.f.write(out)
        self.f.flush()
        Logger.info("Lumen %s: %s" % (self.tag, text))
        return line


class ActuatorTransport(object):
    """Photon packets through OpenPnP's PhotonFeederData actuator."""

    def __init__(self, machine):
        self.actuator = machine.getActuatorByName(PHOTON_ACTUATOR)
        if self.actuator is None:
            raise RuntimeError("actuator '%s' not found in the machine configuration" % PHOTON_ACTUATOR)

    def transact_hex(self, hexs):
        try:
            v = self.actuator.read(hexs)
        except (Exception, JavaException):
            return None
        return None if v is None else str(v)


def job_state(gui):
    """'Stopped', 'Running', 'Paused', ... of the job panel ('Unknown' if not readable)."""
    try:
        jp = gui.getJobTab()
        f = jp.getClass().getDeclaredField("state")
        f.setAccessible(True)
        return str(f.get(jp))
    except (Exception, JavaException):
        return "Unknown"


UNKNOWN_JOB_STATE = "the job state could not be read"


def machine_ready(machine, gui, allow_paused=False):
    """None if machine work may start, otherwise the reason why not.  Returns
    UNKNOWN_JOB_STATE if only the job state is unknown (caller asks the user).  allow_paused: a paused job is no
    obstacle (camera moves only - OpenPnP lets you jog while paused)."""
    if not machine.isEnabled():
        return "the machine is not enabled (connect first)"
    if machine.isBusy():
        return "the machine is busy with another task"
    state = job_state(gui)
    if state == "Unknown":
        return UNKNOWN_JOB_STATE
    if state != "Stopped" and not (allow_paused and state == "Paused"):
        return "a job is %s - stop it first" % state.lower()
    return None


def confirm_ready(machine, gui, parent, action, allow_paused=False):
    """machine_ready() with UI: shows the reason, or asks when the job state is unknown.
    Returns True if the action may proceed."""
    why = machine_ready(machine, gui, allow_paused)
    if why is None:
        return True
    if why == UNKNOWN_JOB_STATE:
        return JOptionPane.showConfirmDialog(
            parent, "Could not determine whether a job is running.\nMake sure no job is running. Continue?",
            action, JOptionPane.YES_NO_OPTION) == JOptionPane.YES_OPTION
    JOptionPane.showMessageDialog(parent, "%s: %s" % (action, why))
    return False


class _Call(Callable):
    def __init__(self, fn):
        self.fn = fn

    def call(self):
        return self.fn()


_LIB = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def lib_on_path():
    """Lumen's lib on the CURRENT thread's sys.path.  Jython threads can have their own sys (path, modules):
    OpenPnP's machine thread may carry the state of another script engine, and a `from lumen import ...` inside
    a task then fails with "No module named lumen".  (sys imported here: the module-level one is the sys of the
    thread that first imported this module.)"""
    import sys as thread_sys
    if _LIB not in thread_sys.path:
        thread_sys.path.insert(0, _LIB)


def run_machine_task(machine, fn):
    """Run fn() as a machine task (serialised with all other machine activity); blocks the
    calling thread - call from a background thread, never from the Swing thread.
    Results and exceptions are carried back explicitly, so Python exceptions raised in fn
    arrive unchanged (machine.execute would wrap them in Java exceptions)."""
    box = {}

    def wrapped():
        try:
            lib_on_path()
            box["result"] = fn()
        except (Exception, JavaException) as e:
            box["error"] = e
        return None
    machine.execute(_Call(wrapped))
    if "error" in box:
        raise box["error"]
    return box.get("result")


CAL_SPEED = 0.5             # OpenPnP machine speed for the calibration tools (restored afterwards)


def at_speed(machine, speed, fn, log=print):
    """Run fn() with OpenPnP's machine speed at most `speed` (0..1), then put the previous speed back (also when
    fn fails).  Never faster than the person had set.  Any thread: moves that start after it use the speed.
    The nozzles' turns are also slowed in the firmware (lumen.fwlimits, Marlin M201 / M203) and restored: OpenPnP's
    speed alone does not slow a turn made together with an X/Y move on the Lumen."""
    from lumen import fwlimits
    old = machine.getSpeed()
    new = min(old, speed)
    if new != old:
        machine.setSpeed(new)
        log("machine speed %d %% -> %d %% for the calibration" % (round(old * 100), round(new * 100)))
    undo = []
    try:
        if new < 1.0:                   # turns with an X/Y part ignore F on the Lumen: slow them in the firmware
            try:
                undo = fwlimits.lower(machine, new, log)
            except (Exception, JavaException) as e:
                log("firmware turn limits not changed: %s" % e)
        return fn()
    finally:
        try:
            fwlimits.restore(undo, log)
        finally:
            if machine.getSpeed() != old:
                machine.setSpeed(old)
                log("machine speed back to %d %%" % round(old * 100))


def rotation_axes_linear_on_controller(machine, nozzles=None):
    """Names of the nozzles' rotation axes with 'Switch Linear <-> Rotational' ticked (OpenPnP then counts their
    degrees in the feed rate of a move).  The Lumen's Marlin turns A / B as rotational axes (AXIS4/5_ROTATES):
    there F applies to the XY distance only, so a turn combined with an XY move ignores the speed setting."""
    out = []
    for n in nozzles if nozzles is not None else machine.getDefaultHead().getNozzles():
        try:
            a = n.getAxisRotation()
            if a is not None and a.isInvertLinearRotational() and a.getName() not in out:
                out.append(a.getName())
        except (Exception, JavaException):
            pass
    return out


def in_background(fn):
    class _R(Runnable):
        def run(self):
            fn()
    t = Thread(_R())
    t.setDaemon(True)
    t.start()
    return t


def on_ui(fn):
    class _R(Runnable):
        def run(self):
            fn()
    SwingUtilities.invokeLater(_R())


def photon_feeders(machine):
    """OpenPnP Photon feeders: {slot_address: feeder} (feeders without a slot are skipped)."""
    from org.openpnp.machine.photon import PhotonFeeder
    out = {}
    for f in machine.getFeeders():
        if isinstance(f, PhotonFeeder) and f.getSlotAddress() is not None:
            out[int(f.getSlotAddress())] = f
    return out


def active_profile(machine):
    """'lumen' if the lumen profile is active (ContactProbeNozzle present), else 'original'."""
    try:
        for n in machine.getDefaultHead().getNozzles():
            if n.getClass().getSimpleName() == "ContactProbeNozzle":
                return "lumen"
    except (Exception, JavaException):
        pass
    return "original"


def feeder_rotation(feeder):
    """Current rotation of the part in the feeder (pick location rotation) or None."""
    try:
        return float(feeder.getPickLocation().getRotation())
    except (Exception, JavaException):
        return None


def set_feeder_rotation(feeder, deg):
    """Set the part rotation in the feeder to deg.  Photon feeders: only the rotation of the
    offset changes (pick = slot location + offset); other feeders: the location rotation.
    Verified by reading the pick location back; reverted if it does not match."""
    from lumen.orientation import norm
    cur = feeder_rotation(feeder)
    if cur is None:
        raise RuntimeError("feeder %s: pick location not fully configured" % feeder.getName())
    if hasattr(feeder, "getOffset") and hasattr(feeder, "setOffset") and feeder.getOffset() is not None:
        old = feeder.getOffset()
        feeder.setOffset(old.derive(None, None, None, old.getRotation() + norm(deg - cur)))
        restore = lambda: feeder.setOffset(old)
    elif hasattr(feeder, "getLocation") and hasattr(feeder, "setLocation"):
        old = feeder.getLocation()
        feeder.setLocation(old.derive(None, None, None, old.getRotation() + norm(deg - cur)))
        restore = lambda: feeder.setLocation(old)
    else:
        raise RuntimeError("feeder %s: rotation cannot be set by script" % feeder.getName())
    now = feeder_rotation(feeder)
    if now is None or abs(norm(now - deg)) > 0.01:
        restore()
        raise RuntimeError("feeder %s: rotation did not take effect (%s), reverted" % (feeder.getName(), now))
    return now
