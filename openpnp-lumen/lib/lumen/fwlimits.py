# -*- coding: utf-8 -*-
"""Slow the nozzle turns in the FIRMWARE while a calibration runs (Marlin M201 / M203), then put them back.

Why: the Lumen's Marlin turns A / B as rotational axes (AXIS4/5_ROTATES).  For a move with X/Y and a turn,
Marlin (RS274) applies F to the X/Y distance only, and OpenPnP never sends F below its minimum rate (5 % of
the slowest axis limit, F600 on the Lumen).  A 180 deg turn with a 0.25 mm runout correction therefore runs
in about 0.03 s planned, i.e. at the firmware's own limits (50000 deg/s, 3000 deg/s^2): OpenPnP's speed
setting cannot slow it (bench 2026-12-09, N1 in the nozzle offset calibration).  Marlin's per-axis limits
apply to every move, so lowering them for A / B does.

The limits are read from the firmware first (M201 / M203 without parameters report them); when they cannot
be read nothing is changed.  Only the runtime values change (no M500): a reset of the controller restores
the stored ones as well.  Pure functions plus a thin driver part (Jython), CPython-testable with fakes."""
from __future__ import absolute_import, division, print_function

import re

try:                                    # Jython: Java exceptions are not Python Exceptions
    from java.lang import Exception as _JavaException
    ERRORS = (Exception, _JavaException)
except ImportError:                     # CPython tests
    ERRORS = (Exception,)

CODES = ("M201", "M203")          # max acceleration, max feed rate (units/s^2, units/s)


def parse_report(lines, code):
    """Marlin report lines ('echo:  M203 X500.00 Y500.00 Z500.00 A50000.00 B50000.00 E5000.00') ->
    {letter: value} of the last line with that code, or None."""
    found = None
    for ln in lines:
        m = re.search(r"\b%s((?:\s+[A-Z]-?[0-9.]+)+)" % code, ln)
        if m:
            found = dict((p[0], float(p[1:])) for p in m.group(1).split())
    return found


def targets(current, letters, openpnp_limits, speed):
    """New firmware limits for the rotation axes: what OpenPnP would use for a pure turn at this speed
    (axis feed rate x speed, acceleration x speed^2), never higher than now.
    current: {code: {letter: value}}; openpnp_limits: {letter: (feedrate/s, accel/s^2)} (0 = no limit).
    -> {code: {letter: value}} only for the values that get lower."""
    out = {}
    for letter in letters:
        fr, acc = openpnp_limits.get(letter, (0.0, 0.0))
        for code, lim in (("M203", fr * speed), ("M201", acc * speed * speed)):
            now = (current.get(code) or {}).get(letter)
            if now is None or lim <= 0:
                continue
            new = max(1.0, lim)
            if new < now - 1e-6:
                out.setdefault(code, {})[letter] = round(new, 2)
    return out


def command(code, values):
    return "%s %s" % (code, " ".join("%s%.2f" % (k, values[k]) for k in sorted(values)))


def restore_commands(current, changed):
    """The commands that put the changed values back."""
    return [command(code, dict((k, current[code][k]) for k in changed[code])) for code in sorted(changed)]


def rotation_axes(machine):
    """{driver: {letter: (feedrate, accel)}} of the nozzles' rotation axes (type Rotation, whatever 'Switch Linear
    <-> Rotational' says: the targets are OpenPnP's own limits of the axis, right in either case)."""
    out = {}
    for n in machine.getDefaultHead().getNozzles():
        try:
            a = n.getAxisRotation()
            if a is None or str(a.getType()) != "Rotation":
                continue
            letter = str(a.getLetter() or "").strip().upper()
            drv = a.getDriver()
            if len(letter) != 1 or drv is None:
                continue
            out.setdefault(drv, {})[letter] = (float(a.getMotionLimit(1)), float(a.getMotionLimit(2)))
        except ERRORS:                         # a half-configured axis
            continue
    return out


def _receive(driver, regex, timeout_ms):
    """GcodeDriver.receiveResponses(regex, timeout, action) as OpenPnP's actuator read uses it; on timeout the
    lines so far are returned (no exception)."""
    from org.openpnp.machine.reference.driver.GcodeDriver import TimeoutAction

    class _Keep(TimeoutAction):
        def apply(self, lines):
            return lines
    return [str(l.getLine()) for l in driver.receiveResponses(regex, timeout_ms, _Keep())]


def read(driver, code, receive=_receive, timeout_ms=2000):
    if not hasattr(driver, "receiveResponses"):           # NullDriver etc.: no firmware to ask
        return None
    driver.sendCommand(code)
    return parse_report(receive(driver, r".*\b%s\b.*" % code, timeout_ms), code)


def lower(machine, speed, log=print, receive=_receive):
    """Lower the firmware turn limits of the nozzles' rotation axes for `speed`.  Returns the undo list
    [(driver, [commands])] for restore(); [] when nothing was changed (or the firmware did not report)."""
    undo = []
    if speed >= 1.0:                                     # full speed: the firmware keeps its own limits
        return undo
    for drv, axes in rotation_axes(machine).items():
        try:
            current = dict((c, read(drv, c, receive)) for c in CODES)
        except ERRORS as e:
            log("firmware turn limits not read (%s): turns not slowed" % e)
            continue
        if not all(current.values()) or not all(l in current["M201"] for l in axes):
            if hasattr(drv, "receiveResponses"):
                log("firmware did not report M201 / M203 for %s: turns not slowed" % "/".join(sorted(axes)))
            continue
        new = targets(current, sorted(axes), axes, speed)
        if not new:
            continue
        back = restore_commands(current, new)
        undo.append((drv, back))                         # before sending: a half-done change is still undone
        for code in sorted(new):
            drv.sendCommand(command(code, new[code]))
        log("firmware turn limits for the calibration: %s (back after: %s)" % (
            "; ".join(command(c, new[c]) for c in sorted(new)), "; ".join(back)))
    return undo


def restore(undo, log=print):
    """Send the undo commands; every driver is tried, the first error is raised afterwards."""
    err = None
    for drv, cmds in undo:
        for c in cmds:
            try:
                drv.sendCommand(c)
            except ERRORS as e:
                err = err or e
                log("FIRMWARE TURN LIMIT NOT RESTORED (%s): %s - reset the controller or send it by hand" % (c, e))
    if undo and err is None:
        log("firmware turn limits back: %s" % "; ".join(c for _, cmds in undo for c in cmds))
    if err is not None:
        raise err
