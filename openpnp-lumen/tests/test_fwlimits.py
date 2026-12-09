#!/usr/bin/env python3
"""lib/lumen/fwlimits.py: firmware turn limits lowered for a calibration and put back (CPython, fake Marlin)."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "lib"))
from lumen import fwlimits as fw  # noqa: E402

results = []


def check(name, cond, detail=""):
    results.append(bool(cond))
    print("  [%s] %s %s" % ("PASS" if cond else "FAIL", name, detail))


# Marlin 2.1 report lines (Lumen_REV4 defaults)
REPORT = {"M201": ["echo:; Max Acceleration (units/s2):", "echo:  M201 X2000.00 Y2000.00 Z2000.00 A3000.00 B3000.00 E3000.00"],
          "M203": ["echo:; Max feedrates (units/s):", "echo:  M203 X500.00 Y500.00 Z500.00 A50000.00 B50000.00 E5000.00"]}


class Driver(object):
    def __init__(self, answers=True, fail_on=None):
        self.sent, self.answers, self.fail_on = [], answers, fail_on

    def sendCommand(self, c):
        if self.fail_on and c.startswith(self.fail_on):
            raise RuntimeError("serial gone")
        self.sent.append(c)

    def receiveResponses(self, *a):
        raise AssertionError("tests pass their own receive")


def receive(drv, regex, timeout):
    code = drv.sent[-1]
    return list(REPORT[code]) if drv.answers else ["ok"]


class Axis(object):
    def __init__(self, letter, drv, rot=True, fr=50000.0, acc=500.0):
        self.letter, self.drv, self.rot, self.lim = letter, drv, rot, {1: fr, 2: acc}

    def getType(self):
        return "Rotation" if self.rot else "Z"

    def getLetter(self):
        return self.letter

    def getDriver(self):
        return self.drv

    def getMotionLimit(self, order):
        return self.lim[order]


class Nozzle(object):
    def __init__(self, axis):
        self.axis = axis

    def getAxisRotation(self):
        return self.axis


class Machine(object):
    def __init__(self, axes):
        self.nozzles = [Nozzle(a) for a in axes]

    def getDefaultHead(self):
        return self

    def getNozzles(self):
        return self.nozzles


print("report parsing")
check("M203 report -> per-axis values", fw.parse_report(REPORT["M203"], "M203")["A"] == 50000.0
      and fw.parse_report(REPORT["M203"], "M203")["X"] == 500.0)
check("no report line -> None", fw.parse_report(["ok", "echo:busy: processing"], "M201") is None)
check("command text", fw.command("M201", {"B": 125.0, "A": 125.0}) == "M201 A125.00 B125.00")

print("targets (Lumen: OpenPnP A/B 50000 deg/s, 500 deg/s^2; Marlin 50000, 3000)")
cur = {"M201": fw.parse_report(REPORT["M201"], "M201"), "M203": fw.parse_report(REPORT["M203"], "M203")}
t = fw.targets(cur, ["A", "B"], {"A": (50000.0, 500.0), "B": (50000.0, 500.0)}, 0.5)
check("50 %: max acceleration 500 x 0.25 = 125 deg/s^2 (a pure turn at 50 %), feed rate 25000", t ==
      {"M201": {"A": 125.0, "B": 125.0}, "M203": {"A": 25000.0, "B": 25000.0}}, t)
check("never raised above the firmware's value", fw.targets(cur, ["A"], {"A": (90000.0, 9000.0)}, 1.0) == {})
check("axis without an OpenPnP limit (0) is left alone", fw.targets(cur, ["A"], {"A": (0.0, 0.0)}, 0.5) == {})
check("restore commands give the old values", fw.restore_commands(cur, t) == ["M201 A3000.00 B3000.00",
                                                                             "M203 A50000.00 B50000.00"])

print("on a fake Marlin")
d = Driver()
m = Machine([Axis("A", d), Axis("B", d), Axis("Z", d, rot=False)])
logs = []
undo = fw.lower(m, 0.5, logs.append, receive=receive)
check("asks M201 and M203, then sets only A / B", d.sent == ["M201", "M203", "M201 A125.00 B125.00",
                                                             "M203 A25000.00 B25000.00"], d.sent)
check("logged with the values to come back", logs and "M201 A125.00" in logs[-1] and "M201 A3000.00" in logs[-1], logs)
fw.restore(undo, logs.append)
check("restore sends the old values", d.sent[-2:] == ["M201 A3000.00 B3000.00", "M203 A50000.00 B50000.00"], d.sent[-2:])

d2 = Driver(answers=False)
logs = []
undo = fw.lower(Machine([Axis("A", d2)]), 0.5, logs.append, receive=receive)
check("firmware does not report -> nothing set, said so", undo == [] and d2.sent == ["M201", "M203"]
      and "not slowed" in logs[-1], (d2.sent, logs))


class NullDriver(object):
    def sendCommand(self, c):
        raise AssertionError("must not be called")


check("driver without replies (NullDriver) -> nothing sent", fw.lower(Machine([Axis("A", NullDriver())]), 0.5,
                                                                      receive=receive) == [])
check("speed 100 %: nothing lowered", fw.lower(Machine([Axis("A", Driver())]), 1.0, receive=receive) == [])

d3 = Driver(fail_on="M201 A3000")
undo = fw.lower(Machine([Axis("A", d3)]), 0.5, receive=receive)
logs = []
try:
    fw.restore(undo, logs.append)
    raised = False
except RuntimeError:
    raised = True
check("restore error: the other commands still sent, loud log, error raised", raised and "M203 A50000.00" in d3.sent
      and "NOT RESTORED" in logs[0], (d3.sent, logs))

print("%d of %d checks passed" % (sum(results), len(results)))
sys.exit(0 if all(results) else 1)
