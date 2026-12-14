# -*- coding: utf-8 -*-
"""What the open job needs: parts, quantities, feeders, blocking issues (Jython in OpenPnP)."""
from __future__ import absolute_import, division, print_function

from org.openpnp.model import LengthUnit
from org.openpnp.model import Placement


def _side_ok(bl, pl):
    try:
        return pl.getSide() == bl.getGlobalSide()
    except Exception:
        return True


def job_placements(job):
    """[(boardLocation, placement, placed)] that this job would place (enabled board, enabled
    placement of type Placement on the board's side)."""
    out = []
    for bl in job.getBoardLocations():
        if not bl.isEnabled():
            continue
        for pl in bl.getPlacementsHolder().getPlacements():
            if pl.getType() != Placement.Type.Placement or not pl.isEnabled() or not _side_ok(bl, pl):
                continue
            out.append((bl, pl, bool(job.retrievePlacedStatus(bl, pl.getId()))))
    return out


def part_placements(job, part_id):
    """[(boardLocation, placement, placed)] of one part in the job: not yet placed first, job order otherwise."""
    out = [(bl, pl, placed) for bl, pl, placed in job_placements(job)
           if (pl.getPart().getId() if pl.getPart() else "(no part: %s)" % pl.getId()) == part_id]
    return [x for x in out if not x[2]] + [x for x in out if x[2]]


def feeders_to_look_at(row):
    """The row's feeders for the camera: usable ones first, then the others (may lack a location)."""
    return list(row["enabled_feeders"]) + [f for f in row["feeders"] if f not in row["enabled_feeders"]]


def part_height_mm(part):
    try:
        return part.getHeight().convertToUnits(LengthUnit.Millimeters).getValue()
    except Exception:
        return 0.0


def tip_issue(part, machine):
    """None, or why no nozzle can take this part with the tips loaded now.  OpenPnP's job then plans an automatic
    nozzle tip change; without a tip changer (Lumen) that move goes to the unset changer location and the job stops
    with "Can't move y to -110.698mm, lower than soft limit" - no part, package or tip named (bench 2026-11-26:
    C11, CAPC_2220, only N24 ticked)."""
    pk = part.getPackage() if part is not None else None
    if pk is None:
        return None
    nozzles = [n for n in machine.getDefaultHead().getNozzles()]
    loaded = [(n.getName(), n.getNozzleTip()) for n in nozzles]
    tips = list(pk.getCompatibleNozzleTips())
    if any(t is not None and t in tips for _, t in loaded):
        return None
    now = ", ".join("%s has %s" % (n, t.getName() if t is not None else "no tip") for n, t in loaded)
    if not tips:
        return ("package %s has no compatible nozzle tip (%s): tick one in Packages > %s > Nozzle Tips"
                % (pk.getId(), now, pk.getId()))
    return ("package %s needs nozzle tip %s, not loaded (%s): the job would try an automatic tip change and stop with "
            "\"Can't move ... soft limit\". Tick a loaded tip in Packages > %s > Nozzle Tips, or load %s by hand"
            % (pk.getId(), " / ".join(t.getName() for t in tips), now, pk.getId(),
               " / ".join(t.getName() for t in tips)))


def tip_problems(job, machine):
    """[(part id, references not placed yet, issue)] for the open job's parts no loaded nozzle tip suits."""
    parts = {}
    for bl, pl, placed in job_placements(job):
        part = pl.getPart()
        if placed or part is None:
            continue
        parts.setdefault(part.getId(), (part, []))[1].append(pl.getId())
    out = []
    for pid in sorted(parts):
        part, refs = parts[pid]
        issue = tip_issue(part, machine)
        if issue:
            out.append((pid, refs, issue))
    return out


def stock(f):
    """(left, capacity) of a feeder that counts its parts - tray, rotated tray, strip with a max feed count - else None
    (Photon and other tape feeders: OpenPnP does not know how many parts are left).  OpenPnP switches such a feeder
    off when it runs empty (FeederEmptyException) and the job stops with "No compatible, enabled feeder found"."""
    from org.openpnp.machine.reference.feeder import (ReferenceRotatedTrayFeeder, ReferenceStripFeeder,
                                                      ReferenceTrayFeeder)
    try:
        if isinstance(f, ReferenceTrayFeeder):
            cap = f.getTrayCountX() * f.getTrayCountY()
        elif isinstance(f, ReferenceRotatedTrayFeeder):
            cap = f.getTrayCountCols() * f.getTrayCountRows()
        elif isinstance(f, ReferenceStripFeeder) and f.getMaxFeedCount() > 0:
            cap = f.getMaxFeedCount()
        else:
            return None
    except Exception:
        return None
    if cap <= 0:
        return None
    return max(0, cap - f.getFeedCount()), cap


def set_stock(f, left):
    """Tell the feeder it holds `left` parts now (after refilling): feed count = capacity - left, so the next pick
    is the first pocket not yet used.  Returns the old feed count."""
    st = stock(f)
    if st is None:
        raise ValueError("%s does not count its parts" % f.getName())
    left = int(left)
    if not 0 <= left <= st[1]:
        raise ValueError("parts left must be 0..%d" % st[1])
    old = f.getFeedCount()
    f.setFeedCount(st[1] - left)
    return old


def stock_text(f):
    st = stock(f)
    return None if st is None else "%d of %d left" % st


def size_check_on(part):
    """True if the part's bottom vision checks the body size (then a package without body size fails every part:
    "width too large: nominal 0.000, limit 0.000")."""
    try:
        from org.openpnp.machine.reference.vision import AbstractPartAlignment
        s = AbstractPartAlignment.getInheritedVisionSettings(part, True)
        return s is not None and s.isEnabled() and str(s.getCheckPartSizeMethod()) == "BodySize"
    except Exception:
        return False


def readiness(job, machine, lumen_profile=None):
    """One row per part used by the job:
    {part, part_id, package, height, total, remaining, feeders: [feeder], enabled_feeders, left (parts in the
     enabled feeders, None if a feeder does not count them), issues: [str], fixes: [gotofix.fix(): where each issue
     is fixed]}"""
    from lumen.gotofix import fix
    from org.openpnp.machine.photon import PhotonFeeder
    if lumen_profile is None:
        from lumen.oppnp import active_profile
        lumen_profile = active_profile(machine) == "lumen"
    rows = {}
    for bl, pl, placed in job_placements(job):
        part = pl.getPart()
        key = part.getId() if part else "(no part: %s)" % pl.getId()
        r = rows.get(key)
        if r is None:
            r = rows[key] = {"part": part, "part_id": key, "total": 0, "remaining": 0,
                             "package": part.getPackage().getId() if part and part.getPackage() else "",
                             "height": part_height_mm(part) if part else 0.0, "notes": []}
        r["total"] += 1
        if not placed:
            r["remaining"] += 1
    feeders = list(machine.getFeeders())
    for r in rows.values():
        part = r["part"]
        r["feeders"] = [f for f in feeders if part is not None and f.getPart() == part]
        r["enabled_feeders"] = [f for f in r["feeders"] if f.isEnabled()]
        issues, fixes = [], []
        if part is None:
            issues.append("placement has no part")
        elif not r["feeders"]:
            issues.append("no feeder has this part (Scripts > Lumen > 2 Feeders > Assign feeders to new board, finds set-up feeders by name)")
            fixes.append(fix("assign", "no feeder has %s: assign one" % r["part_id"], r["part_id"]))
        elif not r["enabled_feeders"]:
            issues.append("no usable feeder: " + "; ".join(
                "%s: %s" % (f.getName(), unusable_reason(f)) for f in r["feeders"]))
            for f in r["feeders"]:
                st = stock(f)
                if st is not None and st[0] == 0:
                    fixes.append(fix("count", "%s (%s) is empty: refill it, set the count, switch it on"
                                     % (f.getName(), r["part_id"]), f))
                fixes.append(fix("feeder", "%s (%s) not usable: %s" % (f.getName(), r["part_id"], unusable_reason(f)),
                                 f))
        stocks = [stock(f) for f in r["enabled_feeders"]]
        r["left"] = sum(st[0] for st in stocks) if stocks and None not in stocks else None
        if r["left"] is not None and r["left"] < r["remaining"]:
            issues.append("not enough parts: the feeder(s) hold %d, the job needs %d more" % (r["left"], r["remaining"]))
            for f in r["enabled_feeders"]:
                fixes.append(fix("count", "%s (%s): %s, the job needs %d - refill it and set the count"
                                 % (f.getName(), r["part_id"], stock_text(f), r["remaining"]), f))
        tip = tip_issue(part, machine) if part is not None and r["remaining"] > 0 else None
        if tip:
            issues.append(tip)
            if part.getPackage() is not None:
                fixes.append(fix("package", "nozzle tips of package %s (tab Nozzle Tips): %s" % (r["package"], tip),
                                 part.getPackage()))
        if part is not None and r["height"] <= 0:
            if not lumen_profile:
                issues.append("part height unknown")
                fixes.append(fix("part", "height of %s unknown (column Height)" % r["part_id"], part))
            else:
                r["notes"].append("height unknown: probed on first pick (lumen)")
        if part is not None and r["package"] and r["remaining"] > 0 and (lumen_profile or size_check_on(part)):
            try:
                fp = part.getPackage().getFootprint()
                if fp is None or fp.getBodyWidth() <= 0 or fp.getBodyHeight() <= 0:
                    if r["enabled_feeders"]:
                        fixes.append(fix("measure", "measure the body size of package %s with the bottom camera (one "
                                         "%s picked, 5 shots, back into its feeder; you confirm)"
                                         % (r["package"], r["part_id"]), part))
                    issues.append("package %s has no body size: the bottom-vision size check would reject every part "
                                  "(\"width too large: nominal 0.000\")" % r["package"])
                    fixes.append(fix("package", "body size of package %s (tab Footprint, or Machine checklist before job > Pick safety "
                                     "learns it)" % r["package"], part.getPackage()))
            except Exception:
                pass
        r["issues"] = issues
        r["fixes"] = fixes
    return sorted(rows.values(), key=lambda r: (not r["issues"], r["part_id"]))


def tour(job, machine):
    """The job's feeders for a camera round, one row each in slot order (front rail, then rear):
    {feeder, slot, part_id, refs [not placed first], remaining, status ('ready' or why not)}; parts that no feeder
    holds come last with feeder None."""
    rows, lost = [], []
    for r in readiness(job, machine) if job is not None else []:
        refs = [pl.getId() for _, pl, _ in part_placements(job, r["part_id"])]
        fs = feeders_to_look_at(r)
        if not fs:
            lost.append({"feeder": None, "slot": None, "part_id": r["part_id"], "refs": refs,
                         "remaining": r["remaining"], "status": "; ".join(r["issues"]) or "no feeder"})
        for f in fs:
            slot = f.getSlotAddress() if hasattr(f, "getSlotAddress") else None
            status = ("disabled: %s" % unusable_reason(f)) if not f.isEnabled() else ("; ".join(r["issues"]) or "ready")
            rows.append({"feeder": f, "slot": int(slot) if slot is not None else None, "part_id": r["part_id"],
                         "refs": refs, "remaining": r["remaining"], "status": status})
    rows.sort(key=lambda x: (x["slot"] is None, x["slot"] or 0, x["feeder"].getName()))
    return rows + sorted(lost, key=lambda x: x["part_id"])


def unusable_reason(f):
    """Why OpenPnP will not use this feeder.  PhotonFeeder.isEnabled() is true only when it
    is switched on AND has hardware id, part, slot address, pick offset and slot location."""
    from org.openpnp.machine.photon import PhotonFeeder
    if f.isEnabled():
        return "OK"
    st = stock(f)
    if st is not None and st[0] == 0:
        return "switched off, empty (all %d picked: OpenPnP switches an empty feeder off)" % st[1]
    if isinstance(f, PhotonFeeder):
        missing = []
        if f.getHardwareId() is None:
            missing.append("not found on the bus yet (Feeders: Search)")
        if f.getSlotAddress() is None:
            missing.append("no slot address")
        elif f.getSlot() is None or f.getSlot().getLocation() is None:
            missing.append("slot %d has no location" % f.getSlotAddress())
        if f.getOffset() is None:
            missing.append("pick offset not set")
        if missing:
            return ", ".join(missing)
    return "switched off"


def feeder_text(f):
    from org.openpnp.machine.photon import PhotonFeeder
    t = f.getName()
    # PhotonFeeder.getName() already ends with "(Slot: N)" once it has a slot address
    if isinstance(f, PhotonFeeder) and f.getSlotAddress() is not None and "Slot" not in t:
        t += " (Slot: %d)" % f.getSlotAddress()
    st = stock_text(f)
    if st is not None and (f.isEnabled() or stock(f)[0] > 0):
        t += " [%s]" % st
    if not f.isEnabled():
        t += " (not usable: %s)" % unusable_reason(f)
    return t
