# Photon feeder addresses at machine enable (lib/lumen/feedersearch.py) on OpenPnP's SIMULATED machine (stock config,
# NullDriver), headless.   tests/run_feedersearch_sim.sh
# Real: machine enable / disable, machine listener, machine tasks, OpenPnP's PhotonFeeder.findAllFeeders and its
# GetFeederId command.  Faked: the Photon bus (PhotonFeeder.setBus) answering for some slot addresses.
import os
import sys

HERE = os.path.dirname(os.path.abspath(sys.argv[0]))
sys.path.insert(0, os.path.join(HERE, "..", "lib"))
sandbox = sys.argv[1]

from java.io import File
from java.lang import System as _Sys
from java.util import Optional
from org.openpnp.model import Configuration

Configuration.initialize(File(sandbox))
Configuration.get().load()
machine = Configuration.get().getMachine()
results = []


def check(name, cond, detail=""):
    results.append(bool(cond))
    _Sys.out.println("  [%s] %s %s" % ("PASS" if cond else "FAIL", name, detail))


from lumen import feedersearch, oppnp
from org.openpnp.machine.photon import PhotonFeeder
from org.openpnp.machine.photon.protocol import Packet, PhotonBusInterface

# -- pure part --------------------------------------------------------------------------------------------------------
c = feedersearch.changes({"A": 5, "B": 2, "C": 3}, {"A": 7, "B": None, "C": 3, "D": 9})
check("changes: moved / lost / new / found", c["moved"] == [("A", 5, 7)] and c["lost"] == [("B", 2)]
      and c["new"] == [("D", 9)] and c["found"] == 3, c["text"])
check("changes: nothing changed", feedersearch.changes({"A": 1}, {"A": 1})["text"] == "1 feeder(s) answer; no change")

# -- fake bus: who answers at which address ---------------------------------------------------------------------------
HW = {"A": "0000000000000000000000AA", "B": "0000000000000000000000BB", "C": "0000000000000000000000CC",
      "D": "0000000000000000000000DD"}
answers = {7: HW["A"], 3: HW["C"], 9: HW["D"]}
asked = []


class Bus(PhotonBusInterface):
    def send(self, pkt):
        asked.append(pkt.toAddress)
        uuid = answers.get(pkt.toAddress)
        if uuid is None:
            return Optional.empty()
        r = Packet()
        r.toAddress, r.fromAddress, r.packetId = 0, pkt.toAddress, pkt.packetId
        r.payload = [0] + [int(uuid[i:i + 2], 16) for i in range(0, 24, 2)]
        r.payloadLength = len(r.payload)
        r.calculateCRC()
        return Optional.of(r)


PhotonFeeder.setBus(Bus())


def photon(hw, slot):
    f = PhotonFeeder()
    f.setHardwareId(hw)
    f.setName(hw)
    f.setSlotAddress(slot)
    machine.addFeeder(f)
    return f


fa, fb, fc = photon(HW["A"], 5), photon(HW["B"], 2), photon(HW["C"], 3)
logs = []
machine.setEnabled(True)
res = oppnp.run_machine_task(machine, lambda: feedersearch.search(machine, logs.append))
check("search: every address up to the maximum asked", len(asked) >= 9 and 1 in asked and 9 in asked, len(asked))
check("search: A moved 5 -> 7 (the feeder was put into another slot)", fa.getSlotAddress() == 7, fa.getSlotAddress())
check("search: B does not answer -> slot address cleared", fb.getSlotAddress() is None, fb.getSlotAddress())
check("search: C unchanged at 3", fc.getSlotAddress() == 3)
new = [f for f in machine.getFeeders() if isinstance(f, PhotonFeeder) and f.getHardwareId() == HW["D"]]
check("search: unknown D added by OpenPnP at 9", len(new) == 1 and new[0].getSlotAddress() == 9)
check("search: logged what changed", logs and "5 -> 7" in logs[-1] and "NOT answering" in logs[-1]
      and "NEW" in logs[-1], logs[-1:])

# -- at enable ---------------------------------------------------------------------------------------------------------
on = [True]
logs2 = []
feedersearch.install(machine, lambda: on[0], logs2.append)
machine.setEnabled(False)
del asked[:]
answers[5] = answers.pop(7)                      # A back in slot 5
machine.setEnabled(True)
oppnp.run_machine_task(machine, lambda: None)    # tasks run in order: the search is done after this
check("enable: the search ran once by itself", asked.count(1) == 1, len(asked))
check("enable: A's slot address updated to 5", fa.getSlotAddress() == 5, fa.getSlotAddress())
check("enable: logged", any("machine enabled" in t for t in logs2) and any("5" in t for t in logs2), logs2)

feedersearch.install(machine, lambda: on[0], logs2.append)          # installed twice (script reload): still once
machine.setEnabled(False)
del asked[:]
machine.setEnabled(True)
oppnp.run_machine_task(machine, lambda: None)
check("installed twice: one search per enable", asked.count(1) == 1, asked.count(1))

on[0] = False                                    # tick box in Feeders off
machine.setEnabled(False)
del asked[:]
machine.setEnabled(True)
oppnp.run_machine_task(machine, lambda: None)
check("switched off: no search", not asked, len(asked))

on[0] = True
for f in list(machine.getFeeders()):
    if isinstance(f, PhotonFeeder):
        machine.removeFeeder(f)
machine.setEnabled(False)
del asked[:]
machine.setEnabled(True)
oppnp.run_machine_task(machine, lambda: None)
check("machine without Photon feeders: no search (no bus traffic)", not asked, len(asked))

_Sys.out.println("\n%d/%d checks passed" % (sum(results), len(results)))
_Sys.exit(0 if all(results) else 1)
