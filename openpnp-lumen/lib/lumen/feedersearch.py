# -*- coding: utf-8 -*-
"""Photon feeder addresses when the machine is enabled: OpenPnP's own bus search (Feeders > Photon global config >
Search, PhotonFeeder.findAllFeeders) runs once per enable, so every feeder has its slot address before the first
feed, the Lumen Feeders window and Machine checklist before job.

What OpenPnP's search does (and therefore this too): every slot address up to the configured maximum is asked for
its feeder id (~0.06 s per answering slot, 48 feeders ~3 s, no motion); a known feeder gets its slot address, a
feeder that does not answer loses it, an unknown feeder id is added as a new Photon feeder (OpenPnP's behaviour).
Lumen only compares before / after and logs what changed.

Switch: settings.json "feeder_search_on_enable" (default on; Scripts > Lumen > 2 Feeders has the tick box).
Installed by events/Startup.py.  Pure part (CPython 3 / Jython): changes().
"""
from __future__ import absolute_import, division, print_function

SETTING = "feeder_search_on_enable"


def _log(text):
    try:
        from org.pmw.tinylog import Logger
        Logger.info("Lumen feeder-search: %s" % text)
    except Exception:
        print("Lumen feeder-search: %s" % text)


def changes(before, after):
    """before / after: {feeder_key: slot or None} (after may have new keys = feeders OpenPnP added).
    -> {found, moved: [(key, old, new)], lost: [(key, old)], new: [(key, slot)], text}"""
    moved, lost, new = [], [], []
    for k in sorted(after):
        a = after[k]
        if k not in before:
            new.append((k, a))
        elif before[k] != a:
            if a is None:
                lost.append((k, before[k]))
            else:
                moved.append((k, before[k], a))
    found = len([k for k in after if after[k] is not None])
    parts = ["%d feeder(s) answer" % found]
    if moved:
        parts.append("slot changed: " + ", ".join("%s %s -> %s" % (k, "-" if o is None else o, n) for k, o, n in moved))
    if lost:
        parts.append("NOT answering (slot address cleared): " + ", ".join("%s (was %s)" % (k, o) for k, o in lost))
    if new:
        parts.append("NEW feeder(s) added by OpenPnP: " + ", ".join("%s at %s" % (k, s) for k, s in new))
    if not (moved or lost or new):
        parts.append("no change")
    return {"found": found, "moved": moved, "lost": lost, "new": new, "text": "; ".join(parts)}


# ---------------------------------------------------------------------------------------
# OpenPnP side (Jython)
# ---------------------------------------------------------------------------------------
def _snapshot(machine):
    from org.openpnp.machine.photon import PhotonFeeder
    out = {}
    for f in machine.getFeeders():
        if isinstance(f, PhotonFeeder):
            s = f.getSlotAddress()
            out[str(f.getHardwareId() or f.getId())] = None if s is None else int(s)
    return out


def has_photon(machine):
    from org.openpnp.machine.photon import PhotonFeeder
    return any(isinstance(f, PhotonFeeder) for f in machine.getFeeders())


def search(machine, log=_log):
    """OpenPnP's bus search; call inside a machine task.  Returns changes()."""
    from org.openpnp.machine.photon import PhotonFeeder
    before = _snapshot(machine)
    PhotonFeeder.getBus()                           # make sure the bus exists (OpenPnP creates it lazily)
    PhotonFeeder.findAllFeeders(None)
    res = changes(before, _snapshot(machine))
    log(res["text"])
    return res


_listener = [None]


def install(machine, enabled=lambda: True, log=_log):
    """Run search() once each time the machine is enabled (if enabled() and the machine has Photon feeders).
    Safe to call twice: the previous listener is replaced."""
    from java.util.concurrent import Callable
    from org.openpnp.spi import MachineListener

    class _Search(Callable):
        def call(self):
            try:
                if machine.isEnabled():
                    search(machine, log)
            except Exception as e:
                log("search failed: %s" % e)
            except:                                    # Java errors (Jython): never break the machine thread
                import sys
                log("search failed: %s" % (sys.exc_info()[1],))
            return None

    class _L(MachineListener.Adapter):
        def machineEnabled(self, m):
            try:
                if enabled() and has_photon(machine):
                    log("machine enabled: searching the Photon bus for feeder addresses")
                    machine.submit(_Search())
            except Exception as e:
                log("not started: %s" % e)

    if _listener[0] is not None:
        machine.removeListener(_listener[0])
    _listener[0] = _L()
    machine.addListener(_listener[0])
    return _listener[0]
