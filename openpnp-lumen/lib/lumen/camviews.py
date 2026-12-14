# -*- coding: utf-8 -*-
"""Camera views: named sets of camera settings, switched for a moment and put back.

The cameras are set up for MACHINE vision (top camera: white balance 6500 K manual, gamma 130, saturation 40,
sharpness 0 ...): good for fiducials and tape holes, poor for a person who wants to read the marking on a chip.
A view holds the camera's device settings (OpenPnpCaptureCamera: value + auto of brightness, contrast,
saturation, gamma, gain, sharpness, back light compensation, white balance, exposure ...) and OpenPnP's
software colour balance (red / green / blue balance and gamma of ReferenceCamera) and, optionally, the ring
light (M150 brightness / colour, OpenPnP's light automation paused while the view is applied).

- "machine view" is the camera as it is configured; it is saved from the camera before any other view is applied
  and is what every switch returns to.
- "human view" starts from the device's own defaults with automatic white balance and exposure (natural
  colours, the camera's sharpening); tune it in OpenPnP's Device Settings and save it with Scripts > Lumen >
  Camera views.  More views can be saved under any name.
- PRESETS: candidate views added once (more contrast, dimmed / red ring, ring off for a side lamp), to be
  compared on a real part with Camera views > Compare views.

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
SETTLE_LIGHT_S = 4.0                                     # ... after a ring light change (auto exposure follows;
#                                                          ring off: from bright to dark, the slowest)
# The LumenPnP ring lights: a Marlin NeoPixel command (Opulo docs "ring light settings"; machine.xml LED actuator:
# {True:M150 P255 R255 U255 B255}{False:M150 P0}).  P = brightness, R / U / B = red / green / blue, 0..255.
LIGHT_COMMAND = "M150 P%(p)d R%(r)d U%(u)d B%(b)d"
LIGHT_OFF = "M150 P0"

# Candidate views to compare on a real part (Compare views); hypotheses from the Opulo camera guide and machine-
# vision practice for laser marking on mould compound (low-angle light, no glare), to be judged on the bench.
#   device: {prop: value or "auto"}, missing = as the machine view; light: None = OpenPnP's normal light.
PRESETS = [
    ("human: Opulo reference", "Opulo's LumenPnP top-camera values: neutral colours (WB 4000 K), no processing",
     {"Brightness": 0, "Contrast": 30, "Gamma": 100, "Sharpness": 0, "Gain": 0, "WhiteBalance": 4000,
      "Exposure": 100, "Saturation": 64, "BackLightCompensation": 0}, None),
    ("marking: darker + sharper", "shorter exposure keeps the black body dark, more contrast and sharpening",
     {"Contrast": 48, "Gamma": 90, "Sharpness": 5, "WhiteBalance": 4000, "Exposure": 55, "Saturation": 64,
      "BackLightCompensation": 0}, None),
    ("marking: dim ring", "ring light at 1/3: less glare on the body, the camera exposes longer",
     {"Contrast": 40, "Gamma": 100, "Sharpness": 4, "WhiteBalance": 4000, "Exposure": "auto", "Saturation": 64},
     {"p": 80, "r": 255, "u": 255, "b": 255}),
    ("marking: red light", "red ring only, grey picture: the warm-looking laser marking reflects red best",
     {"Contrast": 48, "Gamma": 100, "Sharpness": 4, "WhiteBalance": 4000, "Exposure": "auto", "Saturation": 0},
     {"p": 255, "r": 255, "u": 0, "b": 0}),
    ("marking: ring off (side lamp)", "ring OFF: light the part from the side with a lamp (low angle, dark field: "
     "laser marks show bright on a dark body)",
     {"Contrast": 40, "Gamma": 100, "Sharpness": 4, "WhiteBalance": "auto", "Exposure": "auto", "Saturation": 64},
     {"p": 0, "r": 0, "u": 0, "b": 0}),
    # version 2 - bench 2026-12-09: "ring off" read the marking best (room light only reaches the part at shallow
    # angles: the etch scatters it, the body stays dark).  Variations around it:
    ("marking: ring off, more contrast", "ring OFF, stronger contrast and sharpening, a little darker",
     {"Contrast": 54, "Gamma": 90, "Sharpness": 6, "WhiteBalance": "auto", "Exposure": "auto", "Saturation": 64},
     {"p": 0, "r": 0, "u": 0, "b": 0}),
    ("marking: ring off, grey", "ring OFF, grey picture: no colour noise in the dark, contrast up",
     {"Contrast": 48, "Gamma": 100, "Sharpness": 5, "WhiteBalance": "auto", "Exposure": "auto", "Saturation": 0},
     {"p": 0, "r": 0, "u": 0, "b": 0}),
    ("marking: ring glow", "ring at 6 % white: a little fill light for the board, still little glare on the body",
     {"Contrast": 44, "Gamma": 100, "Sharpness": 4, "WhiteBalance": "auto", "Exposure": "auto", "Saturation": 64},
     {"p": 15, "r": 255, "u": 255, "b": 255}),
]
PRESETS_VERSION = 2
PRESET_SINCE = {"marking: ring off, more contrast": 2, "marking: ring off, grey": 2, "marking: ring glow": 2}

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
    """The camera's settings now -> view dict.  "light_flags": OpenPnP's light automation of the camera (light on
    before capture / on user action) and the state OpenPnP believes its light actuator is in."""
    dev, soft = {}, {}
    for p in DEVICE:
        h = _holder(cam, p)
        if h is not None:
            dev[p] = {"value": int(h.getValue()), "auto": bool(h.isAutoSupported() and h.isAuto())}
    for p in SOFTWARE:
        g = getattr(cam, "get" + p, None)
        if g is not None:
            soft[p] = float(g())
    out = {"device": dev, "software": soft}
    if getattr(cam, "isBeforeCaptureLightOn", None) is not None:
        act = _light_actuator(cam)
        last = act.getLastActuationValue() if act is not None else None
        out["light_flags"] = {"before": bool(cam.isBeforeCaptureLightOn()), "user": bool(cam.isUserActionLightOn()),
                              "on": None if last is None else bool(last)}
    return out


def _light_actuator(cam):
    g = getattr(cam, "getLightActuator", None)
    return g() if g is not None else None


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
    out = {"device": dev, "software": soft}
    if "light_flags" in machine:
        out["light_flags"] = dict(machine["light_flags"])
    return out


def preset_view(machine, device, light, defaults):
    """A PRESETS entry -> view: the machine view with the listed device settings ("auto" = automatic), the given
    ring light (None: OpenPnP's normal light), software balance neutral."""
    dev = dict((k, dict(v)) for k, v in machine.get("device", {}).items())
    for p, v in device.items():
        if p not in dev and p not in defaults:
            continue                                   # the camera does not have it
        if v == "auto":
            if not (defaults.get(p) or {}).get("auto_ok", True):
                continue
            dev[p] = {"value": (dev.get(p) or defaults.get(p) or {}).get("value"), "auto": True}
        else:
            dev[p] = {"value": int(v), "auto": False}
    out = {"device": dev, "software": dict((p, 1.0) for p in machine.get("software", {}))}
    if light is not None:
        out["light"] = dict(light)
    elif "light_flags" in machine:
        out["light_flags"] = dict(machine["light_flags"])
    return out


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
    _apply_light(cam, view)


def light_command(light):
    return LIGHT_OFF if int(light.get("p", 0)) <= 0 else LIGHT_COMMAND % dict(
        (k, max(0, min(255, int(light.get(k, 0))))) for k in ("p", "r", "u", "b"))


def _apply_light(cam, view):
    """A view with "light": OpenPnP's light automation of the camera paused, the ring set directly (M150 through
    the light actuator's driver; needs the machine enabled).  A view with "light_flags": the automation as saved and
    the actuator re-sent to the state OpenPnP believes it is in (undoes a direct M150)."""
    if getattr(cam, "setBeforeCaptureLightOn", None) is None:
        return
    act = _light_actuator(cam)
    if "light" in view:
        drv = act.getDriver() if act is not None else None
        if drv is None or getattr(drv, "sendCommand", None) is None:
            raise RuntimeError("camera %s: no light actuator with a G-code driver - light views not possible"
                               % cam.getName())
        if not _machine_enabled(act):
            raise RuntimeError("enable the machine first: this view switches the ring light")
        cam.setBeforeCaptureLightOn(False)
        cam.setUserActionLightOn(False)
        drv.sendCommand(light_command(view["light"]))
        return
    fl = view.get("light_flags")
    if not fl:
        return
    cam.setBeforeCaptureLightOn(bool(fl.get("before")))
    cam.setUserActionLightOn(bool(fl.get("user")))
    if act is not None and fl.get("on") is not None and _machine_enabled(act):
        act.actuate(bool(fl["on"]))


def _machine_enabled(act):
    try:
        from org.openpnp.model import Configuration
        return bool(Configuration.get().getMachine().isEnabled())
    except ERRORS + (ImportError,):
        return True                                   # outside OpenPnP (tests): the fake decides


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
    if ("light" in a or "light" in b or "light_flags" in b) and light_text(a) != light_text(b):
        out.append("light: %s -> %s" % (light_text(a), light_text(b)))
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
    if MACHINE in views and "light_flags" not in views[MACHINE] and store.active(name) == MACHINE:
        lf = snapshot(cam).get("light_flags")            # views saved before the light was part of a view
        if lf is not None:
            for v in views.values():
                if "light" not in v and "light_flags" not in v:
                    v["light_flags"] = dict(lf)
            changed = True
    if HUMAN not in views and MACHINE in views and has_device_settings(cam):
        views[HUMAN] = human_default(device_defaults(cam), views[MACHINE])
        changed = True
    cam_data = store.cam(name)
    if MACHINE in views and has_device_settings(cam) and cam_data.get("presets", 0) < PRESETS_VERSION:
        add_presets(store, cam, replace=False, log=log,  # added once: deleted presets stay deleted
                    newer_than=cam_data.get("presets", 0))
        changed = True
    if changed:
        store.save()
    return views


def add_presets(store, cam, replace=False, log=print, newer_than=0):
    """The candidate views (PRESETS) and the human view built from the device defaults; replace=True resets
    them (tuned copies lost), False adds only missing ones (newer_than: only presets of a later PRESETS_VERSION,
    so a candidate deleted earlier is not brought back by an update).  Needs the machine view."""
    name = cam.getName()
    views = store.views(name)
    defaults = device_defaults(cam)
    done = []
    if replace or (HUMAN not in views and not newer_than):
        views[HUMAN] = human_default(defaults, views[MACHINE])
        done.append(HUMAN)
    for pname, _, dev, light in PRESETS:
        if PRESET_SINCE.get(pname, 1) <= newer_than and not replace:
            continue
        if replace or pname not in views:
            views[pname] = preset_view(views[MACHINE], dev, light, defaults)
            done.append(pname)
    store.cam(name)["presets"] = PRESETS_VERSION
    store.save()
    if done:
        log("camera %s: built-in views %s: %s" % (name, "reset" if replace else "added", ", ".join(done)))
    return done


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


def settle_for(view):
    return SETTLE_LIGHT_S if "light" in view else SETTLE_S


def light_text(view):
    if "light" in view:
        l = view["light"]
        return "OFF (OpenPnP's light paused)" if int(l.get("p", 0)) <= 0 else \
            "ring %d/255, R %d G %d B %d (OpenPnP's light paused)" % (l["p"], l.get("r", 0), l.get("u", 0), l.get("b", 0))
    fl = view.get("light_flags")
    if fl:
        return "OpenPnP's normal light (%s)" % ("on before capture" if fl.get("before") else "not switched for captures")
    return "not part of this view"


def current_view(store, cam):
    """snapshot(cam) for saving: while a view with its own ring light is applied, that light (the camera's
    paused light automation is not a setting to keep)."""
    snap = snapshot(cam)
    act = store.views(cam.getName()).get(store.active(cam.getName())) or {}
    if "light" in act:
        snap.pop("light_flags", None)
        snap["light"] = dict(act["light"])
    elif "light_flags" in snap and MACHINE in store.views(cam.getName()):
        mf = store.views(cam.getName())[MACHINE].get("light_flags")
        if mf:
            snap["light_flags"]["on"] = mf.get("on", snap["light_flags"]["on"])
    return snap


def with_view(store, cam, view_name, fn, log=print, settle_s=None, sleep=time.sleep):
    """fn() with the camera in view_name, then the settings from before put back exactly (also when fn fails).
    Nothing is switched when the view is unknown or the camera has no device settings: fn() runs as is."""
    views = ensure_views(store, cam, log)
    view = views.get(view_name)
    if view is None or not ready(cam):
        return fn()
    before = current_view(store, cam)                   # with the ring light of a light view the camera is in
    was = store.active(cam.getName())
    try:
        apply(cam, view)
        store.set_active(cam.getName(), view_name)
        sleep(settle_for(view) if settle_s is None else settle_s)
        return fn()
    finally:
        try:
            apply(cam, before)
        finally:
            store.set_active(cam.getName(), was)


def preset_note(name):
    for pname, note, _, _ in PRESETS:
        if pname == name:
            return note
    return ""


def compare(store, cam, names, capture, log=print, settle_s=None, sleep=time.sleep):
    """One photo per view (camera standing still), each with_view: [(name, image or None, error or None)].  The
    camera ends in the settings it had."""
    out = []
    for n in names:
        try:
            out.append((n, with_view(store, cam, n, capture, log, settle_s, sleep), None))
        except ERRORS as e:
            out.append((n, None, str(e)))
            log("compare: view '%s' failed: %s" % (n, e))
    return out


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
        log("camera %s is still in '%s': open Scripts > Lumen > 4 Machine setup > Camera views > Back to machine view"
            % (c.getName(), store.active(c.getName())))
    return [c.getName() for c in left]
