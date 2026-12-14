# -*- coding: utf-8 -*-
"""Measure a package's body size with the bottom camera (Check job parts and feeders: a package without body size).

A package without body size fails OpenPnP's bottom-vision size check on every part ("Part ... width too large:
nominal 0.000, limit 0.000, measured 2.447") as soon as its vision settings check the body size.  Here one part is
fed and picked from its feeder and shown to the bottom camera SHOTS times, the nozzle turned 0 / 90 / 180 / 270 / 0
degrees, with the part's own bottom-vision pipeline - the same rectangle OpenPnP's size check compares with the
footprint (width = footprint X, height = footprint Y at every turn).  The part then goes back into its feeder
(Feeder.takeBackPart, as the test placement does; discarded only if the feeder cannot take it back).  Nothing in
the configuration changes here: the operator sees the shots and confirms, then the caller applies the median
(picksafety.apply_size).

When the shots do not give a size, diagnose() tells why from the shots and the pipeline's own stages (mask circle,
threshold) and where to adjust the bottom-vision pipeline; the pipeline's result image of every shot is kept.

Pure (CPython 3 / Jython): summarize(), diagnose(), where_to_adjust().  OpenPnP side (Jython, inside a machine task):
measure(), pipeline_info().
"""
from __future__ import absolute_import, division, print_function

ANGLES = (0.0, 90.0, 180.0, 270.0, 0.0)
SPREAD = 0.10            # max (max - min) / median of the good shots, per side
MIN_GOOD = 4             # good shots of the 5 needed for a proposal
EMPTY_MM = 0.15          # a side this small: nothing on the nozzle
FILLS_MASK = 0.85        # a side this long compared with the mask circle: the rectangle is the mask, not the part


def median(v):
    v = sorted(v)
    n = len(v)
    return None if n == 0 else v[n // 2] if n % 2 else (v[n // 2 - 1] + v[n // 2]) / 2.0


def summarize(shots):
    """shots: [{angle, w, h (mm) or error}] -> {w, h (mm, 2 decimals), n, ok, why}."""
    good = [s for s in shots if s.get("w") is not None and min(s["w"], s["h"]) > EMPTY_MM]
    out = {"n": len(good), "w": None, "h": None, "ok": False}
    if len(good) < MIN_GOOD:
        empty = len([s for s in shots if s.get("w") is not None and min(s["w"], s["h"]) <= EMPTY_MM])
        out["why"] = "only %d good shot(s) of %d%s" % (len(good), len(shots),
                                                     " (%d with nothing on the nozzle)" % empty if empty else "")
        return out
    mw, mh = median([s["w"] for s in good]), median([s["h"] for s in good])
    sw = (max(s["w"] for s in good) - min(s["w"] for s in good)) / mw
    sh = (max(s["h"] for s in good) - min(s["h"] for s in good)) / mh
    out.update(w=round(mw, 2), h=round(mh, 2), spread=max(sw, sh))
    if max(sw, sh) > SPREAD:
        out["why"] = ("the shots differ by %.0f %% (more than %.0f %%): width and height swap with the nozzle turn, or "
                      "the part is not seen cleanly - not proposed" % (100 * max(sw, sh), 100 * SPREAD))
        return out
    out["ok"] = True
    out["why"] = "median of %d shots, they agree within %.0f %%" % (len(good), 100 * max(sw, sh))
    return out


def _stage(info, kind):
    for st in (info or {}).get("stages", []):
        if st.get("type") == kind and st.get("enabled", True):
            return st
    return None


def diagnose(shots, summary, info):
    """Why the shots give no (or no believable) size, from the shots and the pipeline (pipeline_info()).
    -> {"hints": [text], "block": True when a consistent but wrong size must not be proposed}."""
    hints, block = [], False
    upp = (info or {}).get("upp_mm") or 0.0
    mask = _stage(info, "MaskCircle")
    thr = _stage(info, "Threshold")
    mask_mm = mask["diameter"] * upp if mask and mask.get("diameter") and upp else None
    thr_text = ("Threshold (now %s%s%s)" % (thr.get("threshold"), ", auto" if thr.get("auto") else "",
                                             ", inverted" if thr.get("invert") else "")) if thr else "the threshold"
    mask_text = ("MaskCircle (diameter %d px = %.1f mm)" % (mask["diameter"], mask_mm)) if mask_mm else "the mask"
    measured = [s for s in shots if s.get("w") is not None]
    failed = [s for s in shots if s.get("w") is None]
    tiny = [s for s in measured if min(s["w"], s["h"]) <= EMPTY_MM]
    big = [s for s in measured if mask_mm and max(s["w"], s["h"]) >= FILLS_MASK * mask_mm]
    if failed:
        err = (failed[0].get("error") or "").split("): ")[-1].strip()[:80]
        hints.append("%d shot(s): the pipeline found no rectangle (%s). Nothing bright enough inside the mask: "
                     "lower %s, or the part lies outside %s." % (len(failed), err, thr_text, mask_text))
    if tiny:
        hints.append("%d shot(s) saw almost nothing (%.2f x %.2f mm) although the part was on the nozzle (vacuum): "
                     "lower %s - a dark body shows only its pads / leads, they must come out white."
                     % (len(tiny), tiny[0]["w"], tiny[0]["h"], thr_text))
    if big:
        block = True
        hints.append("%d shot(s) measured %.1f x %.1f mm, as large as %s: the rectangle is the bright background or "
                     "nozzle tip, not the part. Raise %s; if the part is really that large, make the mask larger than "
                     "its diagonal." % (len(big), big[0]["w"], big[0]["h"], mask_text, thr_text))
    good = [s for s in measured if s not in tiny and s not in big]
    if len(good) >= 2 and summary.get("spread") is not None and summary["spread"] > SPREAD and not big:
        sizes = ", ".join("%.0f deg %.2f x %.2f" % (s["angle"], s["w"], s["h"]) for s in good)
        hints.append("The rectangle changes with the nozzle turn (%s): the pipeline picks up reflections, the nozzle "
                     "tip or only some of the leads. Adjust %s (and the blur) until the part alone is white in every "
                     "shot - see the shot images." % (sizes, thr_text))
    if hints and mask_mm is None and upp and mask is None:
        hints.append("The pipeline has no MaskCircle: anything bright in the camera picture (nozzle, holder) counts.")
    params = [st["name"] for st in (info or {}).get("stages", []) if st.get("type") == "ParameterNumeric"]
    if hints and params:
        hints.append("This pipeline has parameters (%s): they may set the values above - change them with the "
                     "sliders under the pipeline in the Bottom Vision tab, no editing of the stages needed."
                     % ", ".join(params))
    return {"hints": hints, "block": block}


def where_to_adjust(info, package_id):
    """Where the person changes the pipeline the measurement used."""
    if not info:
        return "OpenPnP: Machine Setup > Vision > Bottom Vision."
    name, level = info.get("name", "?"), info.get("level", "?")
    out = ("The measurement used the bottom-vision settings <b>%s</b> (%s). In OpenPnP: <i>Packages</i> tab > %s > "
           "<i>Bottom Vision</i> tab > Pipeline <i>Edit</i> (Pipeline Editor); try it with a part on the nozzle over "
           "the bottom camera, then <i>Measure body size</i> again." % (name, level, package_id))
    if level != "this package":
        out += (" These settings are shared (%s): to change them for this package only, press <i>Specialize for "
                "%s</i> there first (a copy only this package uses)." % (level, package_id))
    return out


# ---------------------------------------------------------------------------------------
# OpenPnP side (Jython, inside a machine task)
# ---------------------------------------------------------------------------------------
def _rect(bv, settings, cam, part, nozzle, angle, images=None):
    """Nozzle over the bottom camera turned to angle; OpenPnP's pipeline result rectangle (px).  The private
    ReferenceBottomVision.processPipelineAndGetResult is what findOffsets runs before its size check (OpenPnP 2.6).
    images: a list that gets the pipeline's final image (the rectangle drawn on the shot), also when it failed."""
    from org.openpnp.machine.reference.vision import ReferenceBottomVision
    from org.openpnp.model import BottomVisionSettings, Location, Part
    from org.openpnp.spi import Camera, Nozzle
    from org.openpnp.vision.pipeline import CvPipeline
    loc = bv.getCameraLocationAtPartHeight(part, cam, nozzle, angle)
    m = ReferenceBottomVision.getDeclaredMethod("processPipelineAndGetResult", [
        CvPipeline, Camera, Part, Nozzle, Location, Location, BottomVisionSettings])
    m.setAccessible(True)
    pipeline = settings.getPipeline()
    try:
        return m.invoke(bv, [pipeline, cam, part, nozzle, loc, loc, settings])
    finally:
        if images is not None:
            images.append(_working_image(pipeline))
        pipeline.close()


def _working_image(pipeline):
    try:
        from org.openpnp.util import OpenCvUtils
        mat = pipeline.getWorkingImage()
        return None if mat is None or mat.empty() else OpenCvUtils.toBufferedImage(mat)
    except Exception:                                 # noqa: BLE001 - an image is a bonus, never an error
        return None


def pipeline_info(bv, settings, part, cam):
    """The bottom-vision settings used, where they are set (part / package / machine default) and the pipeline
    stages that decide what is measured (MaskCircle diameter, Threshold, MinAreaRect)."""
    info = {"name": str(settings.getName()), "id": str(settings.getId()), "stages": []}
    try:
        pkg = part.getPackage()
        if bv.getVisionSettings(part) is not None:
            info["level"] = "set for part %s" % part.getId()
        elif pkg is not None and bv.getVisionSettings(pkg) is not None:
            info["level"] = "this package"
        else:
            info["level"] = "the machine default, used by every package without its own"
    except Exception:                                 # noqa: BLE001
        info["level"] = "?"
    try:
        upp = cam.getUnitsPerPixelAtZ() if hasattr(cam, "getUnitsPerPixelAtZ") else cam.getUnitsPerPixel()
        from org.openpnp.model import LengthUnit
        info["upp_mm"] = upp.getLengthX().convertToUnits(LengthUnit.Millimeters).getValue()
    except Exception:                                 # noqa: BLE001
        info["upp_mm"] = None
    pipeline = settings.getPipeline()
    try:
        for st in pipeline.getStages():
            d = {"type": st.getClass().getSimpleName(), "name": str(st.getName()), "enabled": bool(st.isEnabled())}
            for key, getter in (("diameter", "getDiameter"), ("threshold", "getThreshold"), ("auto", "isAuto"),
                                ("invert", "isInvert"), ("threshold_min", "getThresholdMin")):
                g = getattr(st, getter, None)
                if g is not None:
                    try:
                        d[key] = g()
                    except Exception:                 # noqa: BLE001
                        pass
            info["stages"].append(d)
    finally:
        pipeline.close()
    return info


def measure(machine, part, feeder, nozzle, log=print, angles=ANGLES):
    """Feed + pick one part, the shots, the part back into the feeder.  Returns {shots, back, summary}."""
    from org.openpnp.machine.reference.vision import AbstractPartAlignment
    from org.openpnp.model import LengthUnit
    from org.openpnp.spi.base import AbstractPnpJobProcessor
    from lumen import testplace as tp
    mm = LengthUnit.Millimeters
    bv = AbstractPartAlignment.getPartAlignment(part)
    settings = AbstractPartAlignment.getInheritedVisionSettings(part, True)
    if bv is None or settings is None or not hasattr(bv, "getCameraLocationAtPartHeight"):
        raise tp.TestError("no enabled bottom vision for %s" % part.getId(), "nothing moved")
    cam = None
    for c in machine.getCameras():
        if str(c.getLooking()) == "Up":
            cam = c
    if cam is None:
        raise tp.TestError("no bottom camera", "nothing moved")
    tp._forget_feed(nozzle)
    feeder.feed(nozzle)
    log("size measurement %s: fed %s" % (part.getId(), feeder.getName()))
    try:
        nozzle.prepareForPickAndPlaceArticulation(feeder.getPickLocation(), feeder.getPickLocation())
        nozzle.moveToPickLocation(feeder)
        nozzle.pick(part, feeder)
        nozzle.moveToSafeZ()
        feeder.postPick(nozzle)
    except tp._errors() as e:
        try:
            AbstractPnpJobProcessor.discard(nozzle)
        except tp._errors():
            pass
        raise tp.TestError("pick failed: %s" % e, "nozzle emptied at the discard location (if anything was on it)")
    if not tp._part_on(nozzle):
        AbstractPnpJobProcessor.discard(nozzle)
        raise tp.TestError("no part on the nozzle after the pick (vacuum)", "the part is still in the feeder or lost")
    try:
        info = pipeline_info(bv, settings, part, cam)
    except tp._errors() as e:
        info = {"name": str(settings.getName()), "level": "?", "stages": [], "error": str(e)}
    shots, images = [], []
    try:
        for a in angles:
            try:
                r = _rect(bv, settings, cam, part, nozzle, a, images)
                upp = cam.getUnitsPerPixelAtZ()
                ux, uy = upp.getLengthX().convertToUnits(mm).getValue(), upp.getLengthY().convertToUnits(mm).getValue()
                s = {"angle": a, "w": abs(r.size.width * ux), "h": abs(r.size.height * uy), "rect_angle": r.angle}
            except tp._errors() as e:
                s = {"angle": a, "w": None, "h": None, "error": str(e)}
            shots.append(s)
            log("size measurement %s: %s" % (part.getId(), s))
    finally:
        nozzle.moveToSafeZ()
        back = tp._give_back(feeder, nozzle) if nozzle.getPart() is not None else "not on the nozzle any more: check"
        log("size measurement %s: part %s" % (part.getId(), back))
    summary = summarize(shots)
    diag = diagnose(shots, summary, info)
    if diag["block"] and summary["ok"]:
        summary["ok"] = False
        summary["why"] = "the shots agree, but the rectangle fills the mask circle - not the part; not proposed"
    return {"shots": shots, "back": back, "summary": summary, "pipeline": info, "diagnosis": diag,
            "images": list(zip([s["angle"] for s in shots], images + [None] * (len(shots) - len(images))))}
