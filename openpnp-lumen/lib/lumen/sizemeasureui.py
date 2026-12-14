# -*- coding: utf-8 -*-
"""Package body size: measure it with the bottom camera (lumen.sizemeasure, 5 shots, median) or type it by hand.
The windows around it, shared by Check job parts and feeders, Machine checklist before job > Pick safety and Set pin 1 orientation (Jython / Swing).
Nothing changes until the person confirms; the size goes into the package footprint (picksafety.apply_size)."""
from __future__ import absolute_import, division, print_function

from lumen import oppnp, picksafety, sizemeasure, testplace
from lumen.oppnp import JavaException

TITLE = "Measure body size"


def body_size(pkg):
    """(w, h) mm of the package footprint body, (0, 0) when none."""
    from org.openpnp.model import LengthUnit
    fp = pkg.getFootprint() if pkg is not None else None
    if fp is None:
        return (0.0, 0.0)
    f = 1.0 if fp.getUnits() == LengthUnit.Millimeters else 25.4
    return (fp.getBodyWidth() * f, fp.getBodyHeight() * f)


def no_size(pkg):
    w, h = body_size(pkg)
    return w <= 0 or h <= 0


def missing_size_blocks(part):
    """True when OpenPnP's bottom vision would reject every part: size check on, package without body size."""
    from lumen import jobinfo
    pkg = part.getPackage() if part is not None else None
    return pkg is not None and no_size(pkg) and jobinfo.size_check_on(part)


def source(machine, parts):
    """First (part, feeder, nozzle) to measure with: an enabled feeder holding the part and an empty nozzle with a
    fitting tip loaded.  -> (part, feeder, nozzle, why_not)"""
    why = "no part"
    for part in parts:
        if part is None:
            continue
        feeders = [f for f in machine.getFeeders() if f.isEnabled() and f.getPart() == part]
        if not feeders:
            why = "%s: no usable (enabled) feeder to pick one from" % part.getId()
            continue
        noz = testplace.compatible_nozzles(machine, part)
        if not noz:
            why = ("%s: no EMPTY nozzle with a nozzle tip of package %s loaded (no automatic tip change)"
                   % (part.getId(), part.getPackage().getId() if part.getPackage() else "?"))
            continue
        return part, feeders[0], noz[0], None
    return None, None, None, why


def measure(machine, gui, parent, part, feeder, nozzle, log, done=None, status=None, allow_paused=False):
    """Confirm, measure in the background, show the 5 shots, apply the median after a second confirmation.
    done(text) runs on the Swing thread at the end (also when nothing was applied).  allow_paused: also with the
    job paused (Check job parts and feeders)."""
    from javax.swing import JOptionPane
    pkg = part.getPackage()
    status = status or (lambda t: None)
    done = done or (lambda t: None)
    if not oppnp.confirm_ready(machine, gui, parent, "Cannot measure", allow_paused=allow_paused):
        return False
    w, h = body_size(pkg)
    if JOptionPane.showConfirmDialog(parent, (
            "Measure the body size of package %s (now %s) with the bottom camera?\n\n"
            "One %s is fed and picked from %s (id %s) with %s, shown to the bottom camera %d times\n"
            "(nozzle turned 0 / 90 / 180 / 270 / 0 deg), then given back: %s.\n"
            "The median of the shots is proposed when they agree within %d %%.\n\n"
            "Nothing is changed until you confirm the measured size." % (
                pkg.getId(), "%.2f x %.2f mm" % (w, h) if w > 0 and h > 0 else "none", part.getId(), feeder.getName(),
                feeder.getId(), nozzle.getName(), len(sizemeasure.ANGLES),
                testplace.recycle_text(feeder.getClass().getSimpleName()), int(100 * sizemeasure.SPREAD))),
            TITLE, JOptionPane.OK_CANCEL_OPTION) != JOptionPane.OK_OPTION:
        return False
    status("measuring %s with the bottom camera ..." % pkg.getId())

    def work():
        try:
            res = oppnp.run_machine_task(machine, lambda: sizemeasure.measure(machine, part, feeder, nozzle, log))
        except (Exception, JavaException) as e:
            where = getattr(e, "where", "")
            text = "size measurement of %s failed: %s%s" % (pkg.getId(), e, (" - " + where) if where else "")
            log(text)

            def failed():
                status(text)
                JOptionPane.showMessageDialog(parent, text, TITLE, JOptionPane.WARNING_MESSAGE)
                done(text)
            oppnp.on_ui(failed)
            return
        res["image_dir"] = save_images(pkg.getId(), res.get("images") or [], log)
        oppnp.on_ui(lambda: done(confirm(parent, part, res, log, status)))
    oppnp.in_background(work)
    return True


def save_images(package_id, images, log):
    """The pipeline result image of every shot -> lumen/size-measure/<package>-<time>/NN-<angle>deg.png."""
    import os
    import time
    from java.io import File
    from javax.imageio import ImageIO
    from org.openpnp.model import Configuration
    if not [i for _, i in images if i is not None]:
        return None
    safe = "".join(c if c.isalnum() or c in "-_." else "_" for c in str(package_id))[:40]
    d = os.path.join(str(Configuration.get().getConfigurationDirectory()), "lumen", "size-measure",
                     "%s-%s" % (safe, time.strftime("%Y%m%d-%H%M%S")))
    try:
        os.makedirs(d)
        for i, (a, img) in enumerate(images):
            if img is not None:
                ImageIO.write(img, "png", File(os.path.join(d, "%02d-%03ddeg.png" % (i + 1, int(a)))))
        return d
    except (Exception, JavaException) as e:
        log("size measurement images not saved: %s" % e)
        return None


def show_images(parent, part, res):
    """The shots side by side (pipeline result: the rectangle the measurement used, drawn on the shot)."""
    from lumen import zoomview
    items = [("%d. %.0f deg: %s" % (i + 1, s["angle"], "%.2f x %.2f mm" % (s["w"], s["h"]) if s.get("w") is not None
                                    else "no rectangle"), img)
             for i, (s, (_, img)) in enumerate(zip(res["shots"], res.get("images") or [])) if img is not None]
    if not items:
        return
    zoomview.image_grid("Size measurement - %s" % part.getPackage().getId(), items,
                        "Bottom vision pipeline result of each shot (the rectangle it found). Click a shot for the whole "
                        "picture.%s" % ((" Saved in %s." % res["image_dir"]) if res.get("image_dir") else ""),
                        parent=parent, crop=0.6)


def failure_html(part, res):
    """Why nothing is proposed and how to adjust the bottom-vision pipeline."""
    d = res.get("diagnosis") or {}
    hints = d.get("hints") or []
    out = "<b>Adjust the bottom-vision pipeline</b>, then measure again:<ul>%s</ul>%s" % (
        "".join("<li>%s</li>" % h for h in hints) or "<li>Look at the shot images: the part (body or all pads / "
        "leads) must come out as one white area inside the mask, nothing else.</li>",
        sizemeasure.where_to_adjust(res.get("pipeline"), part.getPackage().getId()))
    return out


def confirm(parent, part, res, log, status=None):
    """The shots and the proposal; applies after Yes.  Returns the status text."""
    from javax.swing import JOptionPane
    status = status or (lambda t: None)
    pkg = part.getPackage()
    sm = res["summary"]
    rows = "".join("<tr><td>%.0f&deg;</td><td>%s</td></tr>" % (s["angle"], "%.2f x %.2f mm" % (s["w"], s["h"])
                   if s.get("w") is not None else "failed: %s" % s.get("error", "")[:120]) for s in res["shots"])
    html = ("<html><b>%s</b> (%s): bottom camera, %d shots<br><table>%s</table><br>%s<br>Part: %s<br><br>"
            % (pkg.getId(), part.getId(), len(res["shots"]), rows, sm["why"], res["back"]))
    log("size measurement %s: %s -> %s" % (pkg.getId(), [(s["angle"], s.get("w"), s.get("h")) for s in res["shots"]],
                                           sm))
    if not sm["ok"]:
        hints = (res.get("diagnosis") or {}).get("hints") or []
        log("size measurement %s: pipeline hints: %s" % (pkg.getId(), hints))
        has_img = [i for _, i in (res.get("images") or []) if i is not None]
        opts = (["Show shot images", "OK"] if has_img else ["OK"])
        r = JOptionPane.showOptionDialog(
            parent, _scroll(html + failure_html(part, res) + "<br><br>Nothing applied. <i>Set size by hand</i> takes "
                            "the size from the datasheet.</html>"), TITLE, JOptionPane.DEFAULT_OPTION,
            JOptionPane.WARNING_MESSAGE, None, opts, opts[0])
        if has_img and r == 0:
            show_images(parent, part, res)
        text = "size of %s not applied: %s - adjust the bottom-vision pipeline (%s)" % (
            pkg.getId(), sm["why"], (res.get("pipeline") or {}).get("name", "?"))
    elif JOptionPane.showConfirmDialog(parent, html + "Apply <b>%.2f x %.2f mm</b> (width x height) as the body size "
                                       "of package %s?</html>" % (sm["w"], sm["h"], pkg.getId()),
                                       TITLE, JOptionPane.YES_NO_OPTION) != JOptionPane.YES_OPTION:
        text = "size of %s measured (%.2f x %.2f mm), not applied" % (pkg.getId(), sm["w"], sm["h"])
    else:
        old = picksafety.apply_size(pkg, sm["w"], sm["h"])
        text = "body size of package %s: %.2f x %.2f -> %.2f x %.2f mm (measured, confirmed)" % (
            pkg.getId(), old[0], old[1], sm["w"], sm["h"])
        log(text)
    status(text)
    return text


def _scroll(html):
    """A long html message in a scroll pane of a sensible width."""
    from java.awt import Dimension
    from javax.swing import JEditorPane, JScrollPane
    t = JEditorPane("text/html", html)
    t.setEditable(False)
    sp = JScrollPane(t)
    sp.setPreferredSize(Dimension(720, 420))
    return sp


def parse_size(text):
    """'1.6 x 0.8' / '1.6x0.8' / '1.6 0.8' / '1,6 x 0,8' -> (w, h) mm, or None."""
    import re
    t = text.strip().lower().replace(",", ".")
    m = re.match(r"^([0-9]*\.?[0-9]+)\s*(?:x|\*|\s)\s*([0-9]*\.?[0-9]+)\s*(?:mm)?$", t)
    if not m:
        return None
    w, h = float(m.group(1)), float(m.group(2))
    return (w, h) if 0 < w <= 200 and 0 < h <= 200 else None


def set_by_hand(parent, pkg, log, status=None):
    """Type width x height (mm, as the bottom camera sees the part at 0 deg: width = footprint X).  Returns the
    status text, or None when cancelled."""
    from javax.swing import JOptionPane
    status = status or (lambda t: None)
    w, h = body_size(pkg)
    prompt = ("Body size of package %s in mm, width x height (now %s).\n\n"
              "Width along the footprint X, height along Y - as the part lies at 0 deg.\n"
              "Use what the BOTTOM camera sees (leads included for SOT / QFP; for a SOD-323 only the leads).\n"
              "Example: 1.6 x 0.8" % (pkg.getId(), "%.2f x %.2f" % (w, h) if w > 0 and h > 0 else "none"))
    first = "%.2f x %.2f" % (w, h) if w > 0 and h > 0 else ""
    while True:
        text = JOptionPane.showInputDialog(parent, prompt, first)
        if text is None:
            return None
        wh = parse_size(text)
        if wh is not None:
            break
        JOptionPane.showMessageDialog(parent, "Not understood: '%s'. Two numbers in mm, e.g. 1.6 x 0.8" % text)
        first = text
    old = picksafety.apply_size(pkg, wh[0], wh[1])
    out = "body size of package %s: %.2f x %.2f -> %.2f x %.2f mm (set by hand)" % (pkg.getId(), old[0], old[1],
                                                                                 wh[0], wh[1])
    log(out)
    status(out)
    return out
