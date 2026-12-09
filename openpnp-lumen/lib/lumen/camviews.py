# -*- coding: utf-8 -*-
"""Camera views: named sets of camera settings, switched for a moment and put back.

The cameras are set up for MACHINE vision (top camera: white balance 6500 K manual, gamma 130, saturation 40,
sharpness 0 ...): good for fiducials and tape holes, poor for a person who wants to read the marking on a chip.
A view holds the camera's device settings (OpenPnpCaptureCamera: value + auto of brightness, contrast,
saturation, gamma, gain, sharpness, back light compensation, white balance, exposure ...) and OpenPnP's
software colour balance (red / green / blue balance and gamma of ReferenceCamera).

- "machine view" is the camera as it is configured; it is saved from the camera before any other view is applied
  and is what every switch returns to.
- "human view" starts from the device's own defaults with automatic white balance and exposure (natural
  colours, the camera's sharpening); tune it in OpenPnP's Device Settings and save it with Scripts > Lumen >
  Camera Views.  More views can be saved under any name.

Stored in ~/.openpnp2/lumen/camera-views.json, per camera name.  While a view other than the machine view is
applied the file says so ("active"); Events/Startup.py puts the machine view back if OpenPnP was closed in
that state (OpenPnP writes the camera settings into machine.xml on exit).  Pure parts CPython-testable."""
from __future__ import absolute_import, division, print_function

import json
import os
import time

MACHINE = "machine view"
HUMAN = "human view"
FILE = "camera-views.json"
DEVICE = ("Brightness", "Contrast", "Saturation", "Hue", "Gamma", "Gain", "Sharpness", "BackLightCompensation",
          "WhiteBalance", "Exposure", "Focus", "Zoom", "PowerLineFrequency")
AUTO_FIRST = ("WhiteBalance", "Exposure", "Focus")       # auto flags are set before any value
HUMAN_AUTO = ("WhiteBalance", "Exposure")                # human view: the camera adjusts these itself
KEEP = ("Focus", "Zoom", "PowerLineFrequency")           # optics / mains: the human view keeps the machine's
SOFTWARE = ("RedBalance", "GreenBalance", "BlueBalance", "RedGamma", "GreenGamma", "BlueGamma")
SETTLE_S = 1.5                                           # after a switch: exposure / white balance settle

try:                                    # Jython: Java exceptions are not Python Exceptions
    from java.lang import Exception as _JavaException
    ERRORS = (Exception, _JavaException)
except ImportError:
    ERRORS = (Exception,)


# -- camera access ------------------------------------------------------------------------------------------------
def _holder(cam, prop):
    g = getattr(cam, "get" + prop, None)
    if g is None:
        return None
    try:
        h = g()
        return h if h is not None and h.isSupported() else None
    except ERRORS:
        return None


def has_device_settings(cam):
    return any(_holder(cam, p) is not None for p in DEVICE)


def ready(cam):
    """The camera's settings can be read and set now.  An OpenPnpCaptureCamera reports its device settings only
    while its stream is open (OpenPnP 2.6: all unsupported, value 0, before) - a snapshot then would be empty."""
    if getattr(cam, "getExposure", None) is None:            # no device settings at all (simulated cameras)
        return True
    return has_device_settings(cam)


def snapshot(cam):
    """The camera's settings now -> view dict."""
    dev, soft = {}, {}
    for p in DEVICE:
        h = _holder(cam, p)
        if h is not None:
            dev[p] = {"value": int(h.getValue()), "auto": bool(h.isAutoSupported() and h.isAuto())}
    for p in SOFTWARE:
        g = getattr(cam, "get" + p, None)
        if g is not None:
            soft[p] = float(g())
    return {"device": dev, "software": soft}


def device_defaults(cam):
    """The device's own defaults -> {prop: {value, auto, min, max, auto_ok}}."""
    out = {}
    for p in DEVICE:
        h = _holder(cam, p)
        if h is not None:
            out[p] = {"value": int(h.getDefault()), "min": int(h.getMin()), "max": int(h.getMax()),
                      "auto_ok": bool(h.isAutoSupported())}
    return out


def human_default(defaults, machine):
    """Built-in human view: the device defaults, white balance and exposure automatic, optics / mains as in the
    machine view, OpenPnP's software colour balance neutral."""
    dev = {}
    for p, d in defaults.items():
        if p in KEEP and p in machine.get("device", {}):
            dev[p] = dict(machine["device"][p])
        else:
            dev[p] = {"value": d["value"], "auto": bool(d.get("auto_ok") and p in HUMAN_AUTO)}
    soft = dict((p, 1.0) for p in machine.get("software", {}))
    return {"device": dev, "software": soft}


def apply(cam, view):
    """Set the camera to view (unsupported settings skipped, values clamped).  Auto flags first."""
    dev = view.get("device", {})
    order = [p for p in AUTO_FIRST if p in dev] + [p for p in DEVICE if p in dev and p not in AUTO_FIRST]
    for p in order:
        h = _holder(cam, p)
        if h is None:
            continue
        v = dev[p]
        auto = bool(v.get("auto")) and h.isAutoSupported()
        if h.isAutoSupported():
            h.setAuto(auto)
        if not auto and v.get("value") is not None:
            h.setValue(int(max(h.getMin(), min(h.getMax(), int(v["value"])))))
    for p, val in view.get("software", {}).items():
        s = getattr(cam, "set" + p, None)
        if s is not None:
            s(float(val))


def differences(a, b):
    """Readable differences between two views: ['Exposure 100 -> auto', ...]."""
    out = []
    da, db = a.get("device", {}), b.get("device", {})
    for p in DEVICE:
        if p in da or p in db:
            fa, fb = _text(da.get(p)), _text(db.get(p))
            if fa != fb:
                out.append("%s %s -> %s" % (p, fa, fb))
    sa, sb = a.get("software", {}), b.get("software", {})
    for p in SOFTWARE:
        if p in sa or p in sb:
            if abs(float(sa.get(p, 1.0)) - float(sb.get(p, 1.0))) > 1e-9:
                out.append("%s %.3g -> %.3g" % (p, sa.get(p, 1.0), sb.get(p, 1.0)))
    return out


def _text(v):
    if v is None:
        return "-"
    return "auto" if v.get("auto") else str(v.get("value"))


# -- storage ------------------------------------------------------------------------------------------------------
class Store(object):
    """camera-views.json: {"cameras": {name: {"views": {view: {...}}, "active": view}}, "photo_view": view}"""

    def __init__(self, lumen_dir):
        self.path = os.path.join(lumen_dir, FILE)
        try:
            self.data = json.load(open(self.path))
        except (IOError, ValueError):
            self.data = {}
        self.data.setdefault("cameras", {})

    def save(self):
        tmp = self.path + ".tmp"
        f = open(tmp, "w")
        json.dump(self.data, f, indent=2, sort_keys=True)
        f.close()
        os.rename(tmp, self.path)

    def cam(self, name):
        return self.data["cameras"].setdefault(str(name), {"views": {}, "active": MACHINE})

    def views(self, name):
        return self.cam(name)["views"]

    def active(self, name):
        return self.cam(name).get("active", MACHINE)

    def set_active(self, name, view):
        self.cam(name)["active"] = view
        self.save()

    def photo_view(self):
        """View used for the test-placement photo shown to the person (None = off)."""
        return self.data.get("photo_view", HUMAN)

    def set_photo_view(self, view):
        self.data["photo_view"] = view
        self.save()


def ensure_views(store, cam, log=print):
    """Make sure the camera has a saved machine view (from the camera, only while the machine view is active) and
    a human view (built-in).  Returns the views dict."""
    name = cam.getName()
    views = store.views(name)
    changed = False
    if not ready(cam):
        log("camera %s: device settings not available (stream not open?) - views not changed" % name)
        return views
    if MACHINE not in views and store.active(name) == MACHINE:
        views[MACHINE] = snapshot(cam)
        log("camera %s: machine view saved from the camera settings" % name)
        changed = True
    if HUMAN not in views and MACHINE in views and has_device_settings(cam):
        views[HUMAN] = human_default(device_defaults(cam), views[MACHINE])
        changed = True
    if changed:
        store.save()
    return views


def switch(store, cam, view_name, log=print):
    """Apply a saved view (the machine view is saved first if it is not yet).  Returns the differences applied."""
    views = ensure_views(store, cam, log)
    if not ready(cam):
        raise RuntimeError("camera %s: device settings not available now (is its picture shown?)" % cam.getName())
    if view_name not in views:
        raise KeyError("camera %s has no view '%s'" % (cam.getName(), view_name))
    before = snapshot(cam)
    apply(cam, views[view_name])
    store.set_active(cam.getName(), view_name)
    diff = differences(before, views[view_name])
    log("camera %s: %s applied%s" % (cam.getName(), view_name, (": " + "; ".join(diff)) if diff else " (no change)"))
    return diff


def with_view(store, cam, view_name, fn, log=print, settle_s=SETTLE_S, sleep=time.sleep):
    """fn() with the camera in view_name, then the settings from before put back exactly (also when fn fails).
    Nothing is switched when the view is unknown or the camera has no device settings: fn() runs as is."""
    views = ensure_views(store, cam, log)
    view = views.get(view_name)
    if view is None or not ready(cam):
        return fn()
    before = snapshot(cam)
    was = store.active(cam.getName())
    try:
        apply(cam, view)
        store.set_active(cam.getName(), view_name)
        sleep(settle_s)
        return fn()
    finally:
        try:
            apply(cam, before)
        finally:
            store.set_active(cam.getName(), was)


def restore_if_left(store, cameras, log=print):
    """Startup: a camera left in another view (OpenPnP closed meanwhile) gets its machine view back.  Returns the
    cameras done; a camera whose settings are not available yet is left for a later call (pending())."""
    done = []
    for cam in cameras:
        name = cam.getName()
        if store.data["cameras"].get(str(name)) is None:
            continue
        act = store.active(name)
        if act != MACHINE and MACHINE in store.views(name) and ready(cam):
            apply(cam, store.views(name)[MACHINE])
            store.set_active(name, MACHINE)
            log("camera %s was left in '%s': machine view put back" % (name, act))
            done.append(name)
    return done


def pending(store, cameras):
    """Cameras still marked in another view than the machine view."""
    return [c for c in cameras if store.data["cameras"].get(str(c.getName())) is not None
            and store.active(c.getName()) != MACHINE and MACHINE in store.views(c.getName())]


def restore_when_ready(store, cameras, log=print, tries=30, wait_s=2.0, sleep=time.sleep):
    """restore_if_left until every camera is back (streams open some time after the start) or tries run out."""
    for _ in range(tries):
        restore_if_left(store, cameras, log)
        left = pending(store, cameras)
        if not left:
            return []
        sleep(wait_s)
    for c in left:
        log("camera %s is still in '%s': open Scripts > Lumen > Camera Views > Back to machine view"
            % (c.getName(), store.active(c.getName())))
    return [c.getName() for c in left]
