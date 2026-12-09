#!/usr/bin/env python3
"""lib/lumen/camviews.py: camera views saved, switched, put back (CPython, fake OpenPnpCaptureCamera)."""
import os
import shutil
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "lib"))
from lumen import camviews as cv  # noqa: E402

results = []


def check(name, cond, detail=""):
    results.append(bool(cond))
    print("  [%s] %s %s" % ("PASS" if cond else "FAIL", name, detail))


# LumenPnP top camera as v4l2 reports it (2026-12-09): (min, max, default, auto supported), configured values
SPEC = {"Brightness": (-64, 64, 0, False), "Contrast": (0, 64, 30, False), "Saturation": (0, 128, 64, False),
        "Hue": (-40, 40, 1, False), "Gamma": (72, 500, 100, False), "Gain": (0, 100, 0, False),
        "Sharpness": (0, 6, 3, False), "BackLightCompensation": (0, 6, 3, False),
        "WhiteBalance": (2800, 6500, 4000, True), "Exposure": (1, 5000, 78, True), "Focus": (0, 0, 0, True),
        "PowerLineFrequency": (0, 2, 1, False)}
MACHINE_NOW = {"Brightness": 0, "Contrast": 30, "Saturation": 40, "Hue": 1, "Gamma": 130, "Gain": 0, "Sharpness": 0,
               "BackLightCompensation": 0, "WhiteBalance": 6500, "Exposure": 100, "Focus": 0, "PowerLineFrequency": 1}


class Holder(object):
    def __init__(self, cam, name):
        self.cam, self.name = cam, name
        self.mn, self.mx, self.df, self.ao = SPEC[name]
        self.v, self.a = MACHINE_NOW[name], name == "Focus"

    def isSupported(self):
        return True

    def isAutoSupported(self):
        return self.ao

    def getMin(self):
        return self.mn

    def getMax(self):
        return self.mx

    def getDefault(self):
        return self.df

    def getValue(self):
        return self.v

    def isAuto(self):
        return self.a

    def setAuto(self, a):
        self.cam.calls.append((self.name, "auto", a))
        self.a = a

    def setValue(self, v):
        self.cam.calls.append((self.name, "value", v))
        self.v = v


class Cam(object):
    def __init__(self, name="Top", device=True):
        self.name, self.calls = name, []
        self.h = dict((p, Holder(self, p)) for p in SPEC) if device else {}
        self.soft = dict((p, 1.0) for p in cv.SOFTWARE)
        for p in cv.DEVICE:
            if device:
                setattr(self, "get" + p, (lambda p=p: (lambda: self.h.get(p)))())
        for p in cv.SOFTWARE:
            setattr(self, "get" + p, (lambda p=p: (lambda: self.soft[p]))())
            setattr(self, "set" + p, (lambda p=p: (lambda v: self.soft.__setitem__(p, v)))())

    def getName(self):
        return self.name


class Driver(object):
    def __init__(self):
        self.sent = []

    def sendCommand(self, c):
        self.sent.append(c)


class Light(object):                                  # the LumenPnP LED actuator (M150 through its driver)
    def __init__(self):
        self.drv, self.last, self.actuated = Driver(), True, []

    def getDriver(self):
        return self.drv

    def getLastActuationValue(self):
        return self.last

    def actuate(self, on):
        self.actuated.append(on)
        self.last = on


class LitCam(Cam):                                    # + OpenPnP's light automation (top camera: on / on)
    def __init__(self, name="Lit"):
        Cam.__init__(self, name)
        self.light, self.before, self.user = Light(), True, True

    def getLightActuator(self):
        return self.light

    def isBeforeCaptureLightOn(self):
        return self.before

    def setBeforeCaptureLightOn(self, v):
        self.before = v

    def isUserActionLightOn(self):
        return self.user

    def setUserActionLightOn(self, v):
        self.user = v


d = tempfile.mkdtemp()
try:
    print("snapshot / human default")
    cam = Cam()
    snap = cv.snapshot(cam)
    check("snapshot: values + auto of every supported setting, software balance",
          snap["device"]["Exposure"] == {"value": 100, "auto": False} and snap["device"]["Focus"]["auto"] is True
          and "Zoom" not in snap["device"] and snap["software"]["RedBalance"] == 1.0)
    hv = cv.human_default(cv.device_defaults(cam), snap)
    check("human view: device defaults, WB + exposure automatic, focus / mains as the machine",
          hv["device"]["Saturation"] == {"value": 64, "auto": False} and hv["device"]["Sharpness"]["value"] == 3
          and hv["device"]["WhiteBalance"]["auto"] and hv["device"]["Exposure"]["auto"]
          and hv["device"]["Focus"] == snap["device"]["Focus"] and hv["device"]["Gamma"]["value"] == 100, hv["device"])
    diff = cv.differences(snap, hv)
    check("differences readable", "Exposure 100 -> auto" in diff and "Saturation 40 -> 64" in diff, diff)

    print("apply")
    cam.calls = []
    cv.apply(cam, hv)
    check("auto flags first (WB, exposure), then values; no value written for an automatic setting",
          cam.calls[0][:2] == ("WhiteBalance", "auto") and cam.calls[1][:2] == ("Exposure", "auto")
          and ("Exposure", "value", 78) not in cam.calls and cam.h["Saturation"].v == 64, cam.calls[:4])
    cv.apply(cam, {"device": {"Gamma": {"value": 9999, "auto": False}}})
    check("values clamped to the device range", cam.h["Gamma"].v == 500)
    cv.apply(cam, snap)
    check("apply(snapshot) puts everything back", cv.snapshot(cam) == snap, cv.differences(cv.snapshot(cam), snap))

    print("store / switch / with_view")
    st = cv.Store(d)
    views = cv.ensure_views(st, cam, lambda t: None)
    check("first use: machine view saved from the camera, human view built in", views[cv.MACHINE] == snap
          and cv.HUMAN in views and os.path.exists(os.path.join(d, cv.FILE)))
    check("photo view default: human view", st.photo_view() == cv.HUMAN)
    cv.switch(st, cam, cv.HUMAN, lambda t: None)
    check("switch: camera in the human view, marked active", cam.h["Exposure"].a and st.active("Top") == cv.HUMAN)
    check("a reloaded store sees it active (what Startup checks)", cv.Store(d).active("Top") == cv.HUMAN)
    cam2 = Cam()                                       # OpenPnP restarted with the human settings in machine.xml
    cv.apply(cam2, hv)
    done = cv.restore_if_left(cv.Store(d), [cam2], lambda t: None)
    check("startup: camera left in the human view -> machine view back, active = machine",
          done == ["Top"] and cv.snapshot(cam2) == snap and cv.Store(d).active("Top") == cv.MACHINE)
    st = cv.Store(d)
    cv.switch(st, cam, cv.MACHINE, lambda t: None)
    seen = []
    out = cv.with_view(st, cam, cv.HUMAN, lambda: (seen.append((cam.h["Exposure"].a, st.active("Top"))), "img")[1],
                       lambda t: None, sleep=lambda s: seen.append(("slept", s)))
    check("with_view: fn runs in the view after settling, returns its result, camera back exactly",
          out == "img" and seen == [("slept", cv.SETTLE_S), (True, cv.HUMAN)] and cv.snapshot(cam) == snap
          and st.active("Top") == cv.MACHINE, seen)

    def boom():
        raise RuntimeError("capture failed")
    try:
        cv.with_view(st, cam, cv.HUMAN, boom, lambda t: None, sleep=lambda s: None)
        raised = False
    except RuntimeError:
        raised = True
    check("with_view: fn fails -> error passed on, camera back, active machine", raised and cv.snapshot(cam) == snap
          and st.active("Top") == cv.MACHINE)
    check("with_view: unknown view -> fn as is, nothing switched", cv.with_view(st, cam, "nope", lambda: 7,
                                                                                lambda t: None) == 7)
    closed = Cam("Closed")                             # OpenPnpCaptureCamera before its stream is open
    for h in closed.h.values():
        h.isSupported = lambda: False
    st2 = cv.Store(tempfile.mkdtemp(dir=d))
    check("stream not open: no (empty) machine view saved, switch refused, with_view runs fn as is",
          cv.MACHINE not in cv.ensure_views(st2, closed, lambda t: None)
          and cv.with_view(st2, closed, cv.HUMAN, lambda: 5, lambda t: None) == 5)
    st.views("Closed")[cv.MACHINE] = snap
    st.cam("Closed")["active"] = cv.HUMAN
    st.save()
    st3 = cv.Store(d)
    slept = []
    left = cv.restore_when_ready(st3, [closed], lambda t: None, tries=3, sleep=slept.append)
    check("startup with the stream not open yet: not marked back, retried, then reported", left == ["Closed"]
          and len(slept) == 3 and st3.active("Closed") == cv.HUMAN, (left, slept))
    for h in closed.h.values():
        h.isSupported = lambda: True
    check("... and done as soon as the settings are available", cv.restore_when_ready(st3, [closed], lambda t: None,
                                                                                       sleep=slept.append) == []
          and st3.active("Closed") == cv.MACHINE and cv.snapshot(closed) == snap)
    soft = Cam("Sim", device=False)
    sv = cv.ensure_views(st, soft, lambda t: None)
    check("camera without device settings: machine view (software balance), no human view", cv.MACHINE in sv
          and cv.HUMAN not in sv)
    print("light, candidate views, compare")
    lit = LitCam()
    stl = cv.Store(tempfile.mkdtemp(dir=d))
    lv = cv.ensure_views(stl, lit, lambda t: None)
    names = [p[0] for p in cv.PRESETS]
    check("machine view keeps OpenPnP's light automation and the light state",
          lv[cv.MACHINE]["light_flags"] == {"before": True, "user": True, "on": True}, lv[cv.MACHINE].get("light_flags"))
    check("candidate views added once (after deleting one it stays deleted)", all(n in lv for n in names)
          and stl.cam("Lit")["presets"] == cv.PRESETS_VERSION
          and lv[names[0]]["device"]["WhiteBalance"] == {"value": 4000, "auto": False}
          and lv[names[0]]["device"]["Focus"] == lv[cv.MACHINE]["device"]["Focus"]
          and lv["marking: dim ring"]["device"]["Exposure"]["auto"] and "light" not in lv[names[1]])
    del lv[names[1]]
    stl.save()
    check("... deleted stays deleted", names[1] not in cv.ensure_views(stl, lit, lambda t: None))
    v2 = [n for n, k in cv.PRESET_SINCE.items() if k == 2]
    for n in v2:
        del lv[n]
    stl.cam("Lit")["presets"] = 1                      # a store from before version 2
    stl.save()
    lv = cv.ensure_views(stl, lit, lambda t: None)
    check("update to version 2: its new candidates added, the one deleted earlier not back",
          all(n in lv for n in v2) and names[1] not in lv and stl.cam("Lit")["presets"] == 2
          and lv["marking: ring off, grey"]["light"]["p"] == 0)
    cv.switch(stl, lit, "marking: red light", lambda t: None)
    check("light view: OpenPnP's light automation paused, ring set by M150 (red only)",
          lit.light.drv.sent == ["M150 P255 R255 U0 B0"] and not lit.before and not lit.user
          and lit.h["Saturation"].v == 0, (lit.light.drv.sent, lit.before))
    saved = cv.current_view(stl, lit)
    check("saving while in a light view keeps that light (not the paused automation)",
          saved.get("light") == {"p": 255, "r": 255, "u": 0, "b": 0} and "light_flags" not in saved)
    cv.switch(stl, lit, cv.MACHINE, lambda t: None)
    check("back to the machine view: automation on again, the light actuator re-sent to on",
          lit.before and lit.user and lit.light.actuated == [True] and lit.h["Saturation"].v == 40)
    lit.light.actuated, lit.light.drv.sent = [], []
    seen, slept = [], []
    out = cv.compare(stl, lit, [cv.MACHINE, "marking: ring off (side lamp)", "nope", cv.HUMAN],
                     lambda: seen.append((lit.light.drv.sent[-1:], lit.before)) or len(seen),
                     lambda t: None, sleep=slept.append)
    check("compare: one photo per view, the ring off for the side-lamp view, unknown view as is, camera back",
          [o[1] for o in out] == [1, 2, 3, 4] and seen[1] == (["M150 P0"], False) and seen[3][1] is True
          and slept == [cv.SETTLE_S, cv.SETTLE_LIGHT_S, cv.SETTLE_S] and lit.before
          and lit.light.actuated[-1] is True and stl.active("Lit") == cv.MACHINE
          and cv.snapshot(lit)["device"] == lv[cv.MACHINE]["device"], (out, seen, slept))
    cv.switch(stl, lit, "marking: ring off (side lamp)", lambda t: None)
    lit.light.drv.sent, lit.light.actuated = [], []
    cv.with_view(stl, lit, cv.HUMAN, lambda: None, lambda t: None, sleep=lambda s: None)
    check("with_view from a light view: that light (ring off) is put back, not OpenPnP's normal light",
          lit.light.drv.sent[-1:] == ["M150 P0"] and not lit.before and stl.active("Lit") == "marking: ring off (side lamp)",
          (lit.light.drv.sent, lit.light.actuated, lit.before))
    cv.switch(stl, lit, cv.MACHINE, lambda t: None)

    def boom():
        raise RuntimeError("capture failed")
    out = cv.compare(stl, lit, [cv.HUMAN], boom, lambda t: None, sleep=lambda s: None)
    check("compare: a failing view reported, the camera back", out == [(cv.HUMAN, None, "capture failed")]
          and stl.active("Lit") == cv.MACHINE and lit.before)
    check("M150 values clamped, brightness 0 = off", cv.light_command({"p": 300, "r": -5, "u": 10, "b": 999})
          == "M150 P255 R0 U10 B255" and cv.light_command({"p": 0}) == "M150 P0")
    dl = cv.differences(cv.snapshot(lit), stl.views("Lit")["marking: dim ring"])
    check("differences name the light", any(x.startswith("light: OpenPnP's normal light") and "ring 80/255" in x
                                            for x in dl), dl)
    st.set_photo_view(None)
    check("photo view switched off is remembered", cv.Store(d).photo_view() is None)
finally:
    shutil.rmtree(d)

print("%d of %d checks passed" % (sum(results), len(results)))
sys.exit(0 if all(results) else 1)
