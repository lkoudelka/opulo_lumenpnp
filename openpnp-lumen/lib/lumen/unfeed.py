# -*- coding: utf-8 -*-
"""Unfeed Photon feeders: the tape driven back slowly, so the parts lying open in the feeder window go back under the
feeder cover (changing the parts in a feeder, taking feeders out for a firmware change) - and the same distance forward
again afterwards, so every feeder is ready to feed where it was.

Photon protocol (photon firmware, PhotonFeederProtocol.cpp): MOVE_FEED_FORWARD 0x04 / MOVE_FEED_BACKWARD 0x05 with
one byte, the distance in tenths of a mm (max 25.5 mm per command); the reply comes at once (status, expected time in
ms, MSB first) and the feeder does not listen while it moves; MOVE_FEED_STATUS 0x06 then gives the result (0 OK,
2 could not reach).  A backward move of the firmware (v1.0.7) runs the motor at full power: it unspools the film,
drives back the distance + 1 mm, takes the film slack up and comes 1 mm forward again.  "Slow" therefore means short
steps with pauses: a short move never reaches full speed (the drive ramps up over about 50 ms).

Bench 2026-12-15, 24 feeders, 15 mm in 1 mm steps: every feeder stopped after 0-9 mm with status 2 "could not reach".
Firmware v1.0.7 moveBackward(d): unspool film 30 ms per tenth, drive back d + 1 mm (timeout 50 ms per tenth), take
the film slack up for a fixed 350 ms, drive 1 mm forward.  At 1 mm steps the film is taken up longer (350 ms) than
unspooled (300 ms), so every step tightens the film until the tape cannot go back; longer steps unspool more film
per take-up.  A "could not reach" after the move started means the tape stopped part-way: Uncertain, not "not moved".

Safety: a move command is never repeated automatically (a lost reply could mean it moved already); such a feeder is
marked "uncertain" and stopped.  The distance a feeder has been driven back is saved after every step
(lumen/unfeed.json, per feeder UUID), so it can be put back also after OpenPnP was closed, the firmware changed or the
feeder moved to another slot.

How far back: from the pick location to the back edge of the feeder window (where the cover starts) + a margin; the
edge is measured once with the top camera (cover_edge, all Photon feeders have the same window).

Pure (CPython 3 / Jython): plan_steps, Store, Mover, run, find_edge, distance_for.  OpenPnP side: cover_edge_photo.
"""
from __future__ import absolute_import, division, print_function

import json
import os
import time

MOVE_FORWARD, MOVE_BACKWARD, MOVE_STATUS = 0x04, 0x05, 0x06
STATUS = {0x00: "OK", 0x01: "wrong feeder id", 0x02: "could not reach", 0x03: "feeder not initialized",
          0x04: "feeding in progress", 0x05: "fail", 0xFE: "timeout", 0xFF: "unknown error"}
MAX_TENTHS = 255
FILE = "unfeed.json"
DEFAULTS = {"distance_mm": None, "step_mm": 1.0, "pause_s": 0.6, "margin_mm": 2.0, "disable_in_openpnp": True}
STEP_CHOICES_MM = (0.5, 1.0, 2.0, 4.0)
EDGE_DROP = 0.5          # the cover: rows darker than this share of the tape brightness
EDGE_MIN_MM = 0.3        # ... for at least this long


class Uncertain(Exception):
    """A move whose outcome is unknown (no reply to the move command)."""


def plan_steps(total_tenths, step_tenths):
    """[step, step, ..., rest] in tenths of a mm, each 1..255."""
    total, step = int(total_tenths), max(1, min(MAX_TENTHS, int(step_tenths)))
    out = []
    while total > 0:
        out.append(min(step, total))
        total -= out[-1]
    return out


def tenths(mm):
    return int(round(float(mm) * 10.0))


def distance_for(edge_mm, pitch_mm, margin_mm=DEFAULTS["margin_mm"]):
    """Unfeed distance (mm, 0.1 steps): the pocket at the pick location moved past the cover edge by half a pocket
    pitch and the margin."""
    return int((edge_mm + 0.5 * max(pitch_mm or 0.0, 2.0) + margin_mm) * 10 + 0.999) / 10.0


# ---------------------------------------------------------------------------------------
# state
# ---------------------------------------------------------------------------------------
class Store(object):
    """lumen/unfeed.json: {"settings": {...}, "feeders": {uuid: {tenths, addr, name, part, since, uncertain,
    was_enabled, history}}}"""

    def __init__(self, lumen_dir):
        self.path = os.path.join(lumen_dir, FILE)
        self.data = {"settings": dict(DEFAULTS), "feeders": {}}
        if os.path.exists(self.path):
            with open(self.path) as f:
                d = json.load(f)
            self.data["settings"].update(d.get("settings", {}))
            self.data["feeders"].update(d.get("feeders", {}))

    def settings(self):
        return self.data["settings"]

    def feeder(self, uuid):
        return self.data["feeders"].get(str(uuid))

    def unfed(self):
        """{uuid: entry} of the feeders driven back and not yet put back."""
        return dict((k, v) for k, v in self.data["feeders"].items() if v.get("tenths", 0) > 0 or v.get("uncertain"))

    def add(self, uuid, d_tenths, **info):
        e = self.data["feeders"].setdefault(str(uuid), {"tenths": 0, "history": []})
        e["tenths"] = int(e.get("tenths", 0)) + int(d_tenths)
        for k, v in info.items():
            if v is not None:
                e[k] = v
        if e["tenths"] > 0 and not e.get("since"):
            e["since"] = time.strftime("%Y-%m-%d %H:%M:%S")
        self.save()
        return e

    def note(self, uuid, text):
        e = self.data["feeders"].setdefault(str(uuid), {"tenths": 0, "history": []})
        e.setdefault("history", []).append("%s %s" % (time.strftime("%Y-%m-%d %H:%M:%S"), text))
        e["history"] = e["history"][-30:]
        self.save()

    def forget(self, uuid):
        self.data["feeders"].pop(str(uuid), None)
        self.save()

    def save(self):
        tmp = self.path + ".tmp"
        with open(tmp, "w") as f:
            json.dump(self.data, f, indent=1, sort_keys=True)
        _replace(tmp, self.path)


def _replace(src, dst):
    if hasattr(os, "replace"):                         # CPython 3
        os.replace(src, dst)
        return
    if os.path.exists(dst):                            # Jython 2.7
        os.remove(dst)
    os.rename(src, dst)


# ---------------------------------------------------------------------------------------
# moves
# ---------------------------------------------------------------------------------------
class Mover(object):
    """MOVE + MOVE_FEED_STATUS on a lumen.photon.Bus.  start() returns the expected time (s); finish() waits for the
    result.  Raises Uncertain when the move command got no reply, RuntimeError on a refused / failed move."""

    def __init__(self, bus, sleep=time.sleep, clock=time.time):
        self.bus, self.sleep, self.clock = bus, sleep, clock

    def start(self, addr, d_tenths, forward):
        r = self.bus.transact(int(addr), MOVE_FORWARD if forward else MOVE_BACKWARD, [int(d_tenths)], retries=0)
        if r is None:
            raise Uncertain("no reply to the move command (it may or may not have moved)")
        if r[0] != 0:
            raise RuntimeError("move refused: %s" % STATUS.get(r[0], "status 0x%02X" % r[0]))
        return ((r[1] << 8) | r[2]) / 1000.0 if len(r) >= 3 else 1.0

    def finish(self, addr, expected_s):
        """Poll MOVE_FEED_STATUS until the feeder answers (it is deaf while moving)."""
        deadline = self.clock() + expected_s * 2.0 + 2.0
        while True:
            r = self.bus.transact(int(addr), MOVE_STATUS, [], retries=1)
            if r is not None:
                if r[0] == 0:
                    return True
                if r[0] == 0x02:                         # the move ran and timed out: the tape stopped part-way
                    raise Uncertain("could not reach: the tape stopped part-way (it may have moved up to the step "
                                    "+ 1 mm; firmware v1.0.7 overshoots backward moves by 1 mm)")
                raise RuntimeError("move failed: %s" % STATUS.get(r[0], "status 0x%02X" % r[0]))
            if self.clock() > deadline:
                raise Uncertain("no answer after the move (%.1f s)" % (expected_s * 2.0 + 2.0))
            self.sleep(0.1)


def run(store, mover, feeders, total_tenths, forward, step_tenths, pause_s, log=print, cancelled=lambda: False,
        progress=None, sleep=time.sleep, together=True, top_up=False):
    """Drive feeders [{"uuid", "addr", "name", "part"}] by total_tenths (unfeed: back, forward=False) or, for a
    restore, each by its saved distance (total_tenths None).  together: every step on all feeders at once (they move
    in parallel), else feeder by feeder.  top_up (unfeed): a feeder already partly back (a stopped or failed unfeed,
    single steps) goes only the rest of the way to total_tenths.  The store is updated after every confirmed step.  Returns {uuid: "ok" |
    error text}."""
    sign = 1 if forward else -1
    todo = {}
    for f in feeders:
        if total_tenths is None:
            saved = (store.feeder(f["uuid"]) or {}).get("tenths", 0)
            todo[f["uuid"]] = plan_steps(saved, step_tenths)
        elif top_up and not forward:
            saved = (store.feeder(f["uuid"]) or {}).get("tenths", 0)
            todo[f["uuid"]] = plan_steps(max(0, total_tenths - saved), step_tenths)
        else:
            todo[f["uuid"]] = plan_steps(total_tenths, step_tenths)
    result = dict((f["uuid"], "ok") for f in feeders)
    by_uuid = dict((f["uuid"], f) for f in feeders)
    groups = [list(by_uuid)] if together else [[u] for u in by_uuid]
    word = "forward" if forward else "back"
    for group in groups:
        while True:
            active = [u for u in group if todo[u] and result[u] == "ok"]
            if not active or cancelled():
                break
            started = []
            for u in active:
                f, d = by_uuid[u], todo[u][0]
                try:
                    started.append((u, d, mover.start(f["addr"], d, forward)))
                except Uncertain as e:
                    result[u] = "uncertain: %s" % e
                    store.add(u, 0, uncertain="%s %.1f mm step %s" % (word, d / 10.0, e))
                    log("%s (addr %s): %s" % (f["name"], f["addr"], result[u]))
                except RuntimeError as e:
                    result[u] = str(e)
                    log("%s (addr %s): %s" % (f["name"], f["addr"], e))
            for u, d, exp in started:
                f = by_uuid[u]
                try:
                    mover.finish(f["addr"], exp)
                except Uncertain as e:
                    result[u] = "uncertain: %s" % e
                    store.add(u, 0, uncertain="%s %.1f mm step %s" % (word, d / 10.0, e))
                    log("%s (addr %s): %s" % (f["name"], f["addr"], result[u]))
                    continue
                except RuntimeError as e:
                    result[u] = str(e)
                    log("%s (addr %s): %s" % (f["name"], f["addr"], e))
                    continue
                todo[u].pop(0)
                e = store.add(u, -sign * d, addr=f["addr"], name=f.get("name"), part=f.get("part"))
                if progress:
                    progress(u, e["tenths"])
            if any(todo[u] for u in group):
                sleep(pause_s)
        if cancelled():
            break
    for u in by_uuid:
        if cancelled() and todo[u] and result[u] == "ok":
            result[u] = "stopped (%.1f mm still to go)" % (sum(todo[u]) / 10.0)
        e = store.feeder(u) or {}
        store.note(u, "%s %s: %s, now %.1f mm back" % ("restore" if forward else "unfeed", word, result[u],
                                                         e.get("tenths", 0) / 10.0))
        if forward and result[u] == "ok" and e.get("tenths", 0) <= 0 and not e.get("uncertain"):
            e["tenths"] = 0
            e.pop("since", None)
            store.save()
    return result


# ---------------------------------------------------------------------------------------
# camera: where the feeder window ends (the cover starts)
# ---------------------------------------------------------------------------------------
def find_edge(row_means, start_row, direction, px_per_mm, drop=EDGE_DROP, min_mm=EDGE_MIN_MM):
    """row_means: mean brightness of each image row across the tape (a band around the pocket column).  From the pick
    row, walk in direction (+1 / -1 rows) until the rows are darker than drop x the tape brightness for min_mm.
    Returns the edge row or None (no cover in the picture)."""
    n = len(row_means)
    start_row = max(0, min(n - 1, int(start_row)))
    ref_rows = [row_means[i] for i in range(start_row, max(-1, min(n, start_row + direction * int(px_per_mm))),
                                            direction)] or [row_means[start_row]]
    tape = sorted(ref_rows)[len(ref_rows) // 2]
    need = max(1, int(min_mm * px_per_mm))
    run_len, first = 0, None
    i = start_row
    while 0 <= i < n:
        if row_means[i] < drop * tape:
            if run_len == 0:
                first = i
            run_len += 1
            if run_len >= need:
                return first
        else:
            run_len = 0
        i += direction
    return None


def cover_edge_photo(machine, feeder, sign, behind_mm=5.0):
    """Top camera behind the pick location (along the tape, away from the feeder nose), one picture; the distance
    from the pick location to the back edge of the feeder window.  Camera motion only.  Call inside a machine task.
    Returns {edge_mm, image, pick_row, edge_row, col, upp} (edge_mm None when the edge is not in the picture)."""
    from org.openpnp.model import Length, LengthUnit, Location
    from org.openpnp.util import MovableUtils
    from lumen import zoomview
    mm = LengthUnit.Millimeters
    pick = feeder.getPickLocation().convertToUnits(mm)
    cam = machine.getDefaultHead().getDefaultCamera()
    MovableUtils.moveToLocationAtSafeZ(cam, Location(mm, pick.getX(), pick.getY() - sign * behind_mm,
                                                     pick.getZ(), 0.0))
    img = zoomview.copy_image(cam.settleAndCapture())
    upp = cam.getUnitsPerPixel(Length(pick.getZ(), mm)).convertToUnits(mm)
    ux, uy = upp.getX(), upp.getY()
    w, h = img.getWidth(), img.getHeight()
    pick_row = int(round(h / 2.0 - sign * behind_mm / uy))      # +Y machine = up in the picture
    half = max(3, int(1.2 / ux))                                 # 2.4 mm band around the pocket column
    cx = w // 2
    rows = []
    for y in range(h):
        s = 0
        for x in range(cx - half, cx + half, 2):
            p = img.getRGB(x, y)
            s += ((p >> 16) & 255) + ((p >> 8) & 255) + (p & 255)
        rows.append(s / (3.0 * len(range(cx - half, cx + half, 2))))
    edge = find_edge(rows, pick_row, sign, 1.0 / uy)
    return {"edge_mm": None if edge is None else abs(edge - pick_row) * uy, "image": img, "pick_row": pick_row,
            "edge_row": edge, "col": (cx - half, cx + half), "upp": (ux, uy)}


# ---------------------------------------------------------------------------------------
# camera: parts lying open in the window (which feeders need an unfeed; was it successful)
# ---------------------------------------------------------------------------------------
MIN_POCKETS = 2          # "no part left" only when a photo really analysed this many pockets


def window_verdict(part_at_pick, parts_visible, behind_parts, tape="", pick_pockets=None, behind_pockets=None):
    """-> (needs_unfeed True / False / None (cannot tell), text).  part_at_pick / parts_visible / pick_pockets: the
    check photo at the pick location; behind_parts / behind_pockets: the photo behind it, up to the cover edge (None:
    not analysed).  A part is enough for True; "no part" (False) needs both photos with MIN_POCKETS pockets analysed -
    a missed part would wrongly confirm an unfeed."""
    n_pick = int(parts_visible or 0) + (1 if part_at_pick and not parts_visible else 0)
    n_back = int(behind_parts or 0)
    if n_pick or n_back:
        return True, "parts open in the window: %d at / around the pick location, %d further back" % (n_pick, n_back)
    if part_at_pick is None and behind_parts is None:
        return None, "cannot tell (%s) - look at the photos" % (tape or "no tape analysis")
    thin = []
    if (pick_pockets or 0) < MIN_POCKETS:
        thin.append("pick location: %d pocket(s) analysed" % (pick_pockets or 0))
    if (behind_pockets or 0) < MIN_POCKETS:
        thin.append("further back: %s" % ("not analysed" if behind_parts is None
                                           else "%d pocket(s) analysed" % (behind_pockets or 0)))
    if thin:
        return None, "no part seen, but too little analysed (%s) - look at the photos" % ", ".join(thin)
    return False, "no part open in the window (%d + %d empty pockets seen)" % (pick_pockets, behind_pockets)


def parts_before_edge(pockets, pick_row, edge_row, sign):
    """(parts, pockets) between the pick location and the cover edge (rows; sign: +1 = behind is down)."""
    parts = n = 0
    for q in pockets or []:
        y = q.get("y", 0)
        if (y - pick_row) * sign < -5:              # in front of the pick location: the pick photo saw it
            continue
        if edge_row is not None and (y - edge_row) * sign > 0:
            continue
        n += 1
        if q.get("part"):
            parts += 1
    return parts, n


def window_check(machine, feeder, save_dir=None, behind_mm=5.0):
    """Check photo at the pick location (feedercheck.check_feeder) + one photo behind it (up to the cover edge).
    Camera motion only.  Call inside a machine task.  Returns {needs, text, pick (check result), behind_parts,
    edge_mm, images}."""
    from lumen import feedercheck, tapevision
    r1 = feedercheck.check_feeder(machine, feeder, save_dir)
    out = {"pick": r1, "behind_parts": None, "edge_mm": None, "images": [r1.get("image")]}
    try:
        pick = feeder.getPickLocation()
        sign = feedercheck.nose_sign(pick.getY(), r1, feedercheck.all_slot_ys(machine))
        rb = cover_edge_photo(machine, feeder, sign, behind_mm)
        out["edge_mm"] = None if rb["edge_mm"] is None else rb["edge_mm"]
        a = tapevision.analyse_java(rb["image"], rb["upp"][0])
        if not a.get("error"):
            out["behind_parts"], out["behind_pockets"] = parts_before_edge(a.get("pockets"), rb["pick_row"],
                                                                           rb["edge_row"], sign)
        if save_dir:
            tag = "".join(c for c in str(feeder.getHardwareId() or feeder.getName()) if c.isalnum())
            out["images"].append(feedercheck._save(rb["image"], a, save_dir, "slot%s-%s-behind" % (
                r1.get("slot", "x"), tag)))
    except Exception as e:                            # noqa: BLE001 - the pick photo still counts
        out["behind_error"] = str(e)
    out["needs"], out["text"] = window_verdict(r1.get("part_at_pick"), r1.get("parts_visible"), out["behind_parts"],
                                               r1.get("tape", ""), r1.get("pockets"), out.get("behind_pockets"))
    if out["edge_mm"] is not None:
        out["text"] += "; window edge %.1f mm behind the pick location" % out["edge_mm"]
    return out
