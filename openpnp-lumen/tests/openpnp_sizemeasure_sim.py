# Job Readiness > Measure body size (lib/lumen/sizemeasure.py) on OpenPnP's SIMULATED machine (stock config:
# NullDriver, SimulatedUpCamera draws the part on the nozzle), real OpenPnP classes, headless.
# A package without body size: one part fed + picked from a tray, 5 bottom-vision shots (0/90/180/270/0 deg) with
# OpenPnP's own pipeline, the part back into the tray (feed count as before), nothing applied.
#   tests/run_sizemeasure_sim.sh
import os
import sys

HERE = os.path.dirname(os.path.abspath(sys.argv[0]))
sys.path.insert(0, os.path.join(HERE, "..", "lib"))
sandbox = sys.argv[1]

from java.io import File
from java.lang import System as _Sys
from org.openpnp.model import Configuration, Footprint, Length, LengthUnit, Location, Package, Part
from org.openpnp.machine.reference.feeder import ReferenceTrayFeeder
Configuration.initialize(File(sandbox))
Configuration.get().load()
cfg = Configuration.get()
machine = cfg.getMachine()
mm = LengthUnit.Millimeters
results = []


def check(name, cond, detail=""):
    results.append(bool(cond))
    _Sys.out.println("  [%s] %s %s" % ("PASS" if cond else "FAIL", name, detail))


from lumen import jobinfo, oppnp, sizemeasure as sm

# pure part
S = lambda *wh: [{"angle": a, "w": w, "h": h} for a, (w, h) in zip(sm.ANGLES, wh)]
r = sm.summarize(S((2.70, 1.60), (2.72, 1.62), (2.69, 1.59), (2.71, 1.61), (2.70, 1.60)))
check("summarize: 5 agreeing shots -> median, ok", r["ok"] and r["w"] == 2.70 and r["h"] == 1.60, r)
r = sm.summarize(S((2.70, 1.60), (1.60, 2.70), (2.70, 1.60), (1.60, 2.70), (2.70, 1.60)))
check("summarize: width / height swap with the turn -> not proposed", not r["ok"] and "differ" in r["why"], r)
r = sm.summarize(S((2.70, 1.60), (0.05, 0.02), (0.0, 0.0), (2.70, 1.60), (2.70, 1.60)))
check("summarize: 2 empty-nozzle shots -> only 3 good, not proposed", not r["ok"] and "nothing on the nozzle" in r["why"], r)
r = sm.summarize(S((2.70, 1.60), (2.72, 1.62), (2.69, 1.59), (2.71, 1.61)) + [{"angle": 0.0, "w": None, "h": None,
                                                                              "error": "No result found"}])
check("summarize: 4 good + 1 failed shot -> ok", r["ok"] and r["n"] == 4, r)

# diagnose: why no size, what to adjust in the pipeline (LumenPnP default: mask 400 px, threshold 180, 0.0381 mm/px)
INFO = {"name": "- Default Machine Bottom Vision -", "level": "the machine default, used by every package without its own",
        "upp_mm": 0.0381, "stages": [{"type": "MaskCircle", "diameter": 400, "enabled": True},
                                     {"type": "Threshold", "threshold": 180, "auto": False, "invert": False, "enabled": True}]}
sh = S((0.05, 0.02), (0.0, 0.0), (0.04, 0.03), (0.05, 0.02), (0.05, 0.02))
d = sm.diagnose(sh, sm.summarize(sh), INFO)
check("diagnose: part on the nozzle but nothing seen -> lower the threshold (value named)",
      len(d["hints"]) == 1 and "lower Threshold (now 180)" in d["hints"][0] and not d["block"], d)
sh = S(*[(14.9, 14.8)] * 5)
r = sm.summarize(sh)
d = sm.diagnose(sh, r, INFO)
check("diagnose: consistent 14.9 mm = the 15.2 mm mask -> blocked, raise the threshold",
      r["ok"] and d["block"] and "Raise Threshold (now 180)" in d["hints"][0] and "15.2 mm" in d["hints"][0], d)
sh = S((2.70, 1.60), (1.60, 2.70), (2.70, 1.60), (1.60, 2.70), (2.70, 1.60))
d = sm.diagnose(sh, sm.summarize(sh), INFO)
check("diagnose: rectangle changes with the turn -> reflections / nozzle / leads, see the shot images",
      len(d["hints"]) == 1 and "changes with the nozzle turn" in d["hints"][0], d)
sh = [{"angle": a, "w": None, "h": None, "error": "No result found"} for a in sm.ANGLES]
d = sm.diagnose(sh, sm.summarize(sh), INFO)
check("diagnose: no rectangle at all -> lower the threshold or the part is outside the mask",
      "found no rectangle" in d["hints"][0] and "MaskCircle (diameter 400 px" in d["hints"][0], d)
w = sm.where_to_adjust(INFO, "QFN-X")
check("where to adjust: settings named, Packages > Bottom Vision > Edit, shared -> Specialize for the package",
      "- Default Machine Bottom Vision -" in w and "<i>Bottom Vision</i> tab" in w and "Specialize for QFN-X" in w, w)
w = sm.where_to_adjust(dict(INFO, level="this package"), "QFN-X")
check("where to adjust: the package's own settings -> no Specialize", "Specialize" not in w, w)

# simulated machine: package with pads but NO body size, tray 1 x 5
head = machine.getDefaultHead()
n1 = head.getNozzles()[0]
pk = Package("SOD-NOSIZE")
fp = Footprint()
for name, x in (("1", -1.6), ("2", 1.6)):
    p = Footprint.Pad()
    p.setName(name)
    p.setX(x)
    p.setY(0.0)
    p.setWidth(0.8)
    p.setHeight(1.0)
    fp.addPad(p)
pk.setFootprint(fp)
pk.addCompatibleNozzleTip(n1.getNozzleTip())
cfg.addPackage(pk)
part = Part("D-NOSIZE")
part.setHeight(Length(1.0, mm))
part.setPackage(pk)
cfg.addPart(part)
tray = ReferenceTrayFeeder()
tray.setName("TRAY-N")
tray.setPart(part)
tray.setLocation(Location(mm, 100, 150, -20, 0))
tray.setOffsets(Location(mm, 4, 4, 0, 0))
tray.setTrayCountX(5)
tray.setTrayCountY(1)
tray.setFeedCount(1)
tray.setEnabled(True)
machine.addFeeder(tray)
machine.setEnabled(True)
oppnp.run_machine_task(machine, lambda: machine.home())
check("simulated machine homed", machine.isHomed())
log = []
res = oppnp.run_machine_task(machine, lambda: sm.measure(machine, part, tray, n1, log.append))
shots = res["shots"]
check("5 shots at 0/90/180/270/0 deg", [s["angle"] for s in shots] == list(sm.ANGLES), shots)
check("every shot measured a rectangle", all(s.get("w") for s in shots), shots)
s0 = res["summary"]
check("the shots agree (same width / height at every turn: OpenPnP's orientation)", s0["ok"], s0)
check("measured size plausible for pads 4.0 x 1.0 mm (the simulated camera draws the pads)",
      s0["w"] and 3.0 < s0["w"] < 5.0 and 0.6 < s0["h"] < 1.6, s0)
check("part back into the tray: feed count as before (1), nozzle empty", tray.getFeedCount() == 1
      and n1.getPart() is None and "returned" in res["back"], (tray.getFeedCount(), res["back"]))
check("nothing applied: package still without body size", pk.getFootprint().getBodyWidth() == 0.0)
pi = res["pipeline"]
check("pipeline info: the settings used, where they come from, mask / threshold of the pipeline",
      pi.get("name") and "default" in pi.get("level", "") and pi.get("upp_mm") > 0
      and any(st["type"] == "MinAreaRect" for st in pi["stages"]), pi)
check("a pipeline result image for every shot", len(res["images"]) == 5 and all(i is not None for _, i in res["images"]),
      res["images"])
check("no hints for a good measurement", res["diagnosis"]["hints"] == [] and not res["diagnosis"]["block"], res["diagnosis"])
_Sys.out.println("\n".join("    log: " + l for l in log))

# end to end: OpenPnP's own size check (BodySize) rejects the part without body size, accepts it after applying
from org.openpnp.machine.reference.vision import AbstractPartAlignment, ReferenceBottomVision
from org.openpnp.model import Abstract2DLocatable, Board, BoardLocation, Placement
from lumen import picksafety, testplace
bvs = AbstractPartAlignment.getInheritedVisionSettings(part, True)
bvs.setCheckPartSizeMethod(ReferenceBottomVision.PartSizeCheckMethod.BodySize)
bvs.setCheckSizeTolerancePercent(20)
board = Board()
pl = Placement("D1")
pl.setPart(part)
pl.setLocation(Location(mm, 10, 10, 0, 90.0))
pl.setSide(Abstract2DLocatable.Side.Top)
board.addPlacement(pl)
bl = BoardLocation(board)
bl.setGlobalSide(Abstract2DLocatable.Side.Top)
bl.setLocation(Location(mm, 50.0, 50.0, -10.0, 0.0))


def align():
    tray.feed(n1)
    n1.moveToPickLocation(tray)
    n1.pick(part, tray)
    n1.moveToSafeZ()
    try:
        AbstractPartAlignment.getPartAlignment(part).findOffsets(part, bl, pl, n1)
        return "aligned"
    except testplace._errors() as e:                 # Java exceptions too
        return "refused: %s" % e
    finally:
        testplace._give_back(tray, n1)


before = oppnp.run_machine_task(machine, align)
check("OpenPnP size check without body size: refused (width too large ... nominal 0)", "too large" in before, before)
picksafety.apply_size(pk, s0["w"], s0["h"])
after = oppnp.run_machine_task(machine, align)
check("... after applying the measured %.2f x %.2f mm: OpenPnP aligns the part (placement at 90 deg)" % (s0["w"], s0["h"]),
      after == "aligned", after)
check("tray count unchanged after both trials", tray.getFeedCount() == 1, tray.getFeedCount())

# -- shared windows (lumen.sizemeasureui, Job Readiness / Pick safety / Orientation Setup): the parts without Swing
from lumen import sizemeasureui
for text, want in (("1.6 x 0.8", (1.6, 0.8)), ("1.6x0.8", (1.6, 0.8)), ("1,6 X 0,8 mm", (1.6, 0.8)), ("2 1.25", (2.0, 1.25)),
                   (".8 * .5", (0.8, 0.5)), ("1.6", None), ("0 x 1", None), ("abc", None), ("300 x 1", None)):
    got = sizemeasureui.parse_size(text)
    check("size typed by hand %r -> %s" % (text, want), got == want, got)
check("body_size of the measured package", abs(sizemeasureui.body_size(pk)[0] - s0["w"]) < 1e-6, sizemeasureui.body_size(pk))
check("missing_size_blocks: size known -> False", not sizemeasureui.missing_size_blocks(part))
picksafety.apply_size(pk, 0.0, 0.0)
check("missing_size_blocks: no size + BodySize check -> True (Orientation Setup offers Pick safety)",
      sizemeasureui.missing_size_blocks(part))
src = sizemeasureui.source(machine, [None, part])
check("source: the part's enabled feeder and an empty compatible nozzle", src[1] == tray and src[2] is not None, src)
tray.setEnabled(False)
src = sizemeasureui.source(machine, [part])
check("source: no enabled feeder -> reason, nothing to measure with", src[0] is None and "feeder" in src[3], src[3])
tray.setEnabled(True)

# failed measurement: a pipeline that cannot see the part -> hints + where to adjust + the shot images saved
from org.openpnp.vision.pipeline.stages import MaskCircle, Threshold
bvs0 = AbstractPartAlignment.getInheritedVisionSettings(part, True)
pl0 = bvs0.getPipeline()
xml0 = pl0.toXmlString()
for st in pl0.getStages():
    if isinstance(st, MaskCircle):
        st.setDiameter(4)                             # sees almost nothing of the part
bvs0.setPipeline(pl0)
bad = oppnp.run_machine_task(machine, lambda: sm.measure(machine, part, tray, n1, log.append))
check("pipeline that cannot see the part: not proposed, hints name the pipeline problem",
      not bad["summary"]["ok"] and bad["diagnosis"]["hints"], (bad["summary"], bad["diagnosis"]))
html = sizemeasureui.failure_html(part, bad)
check("failure text: 'Adjust the bottom-vision pipeline', the settings name, where to edit",
      "Adjust the bottom-vision pipeline" in html and bad["pipeline"]["name"] in html and "Pipeline <i>Edit</i>" in html
      and "(No result found.)" in html and "parameters (pThreshold, pDetail)" in html, html)
dirn = sizemeasureui.save_images(pk.getId(), bad["images"], log.append)
check("shot images saved (lumen/size-measure/<package>-<time>/NN-<angle>deg.png)",
      dirn and sorted(os.listdir(dirn)) == ["01-000deg.png", "02-090deg.png", "03-180deg.png", "04-270deg.png",
                                            "05-000deg.png"], (dirn, dirn and os.listdir(dirn)))
check("part back into the tray after the failed measurement too", tray.getFeedCount() == 1 and n1.getPart() is None,
      (tray.getFeedCount(), bad["back"]))
pl0.fromXmlString(xml0)
bvs0.setPipeline(pl0)
_Sys.out.println("\n".join("    log: " + l for l in log[-8:]))
_Sys.out.println("\n%d/%d checks passed" % (sum(results), len(results)))
_Sys.exit(0 if all(results) else 1)
