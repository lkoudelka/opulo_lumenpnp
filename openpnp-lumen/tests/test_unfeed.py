#!/usr/bin/env python3
"""lib/lumen/unfeed.py: Photon unfeed / restore with a simulated bus (protocol of the photon firmware v1.0.7)."""
import os
import shutil
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "lib"))
from lumen import unfeed as u  # noqa: E402

results = []


def check(name, cond, detail=""):
    results.append(bool(cond))
    print("  [%s] %s %s" % ("PASS" if cond else "FAIL", name, detail))


class SimFeeder(object):
    def __init__(self, uuid):
        self.uuid, self.pos, self.moving_until, self.last, self.moves = uuid, 0, -1.0, 0, []
        self.drop_move_reply = False       # the move happens, its reply is lost
        self.jam_after = None              # tenths back after which it cannot move further


class SimBus(object):
    """Photon feeders by address; the clock advances with sleep(); a moving feeder does not answer."""

    def __init__(self):
        self.t, self.feeders, self.log = 0.0, {}, []

    def sleep(self, s):
        self.t += s

    def clock(self):
        return self.t

    def transact(self, addr, cmd, payload=(), retries=5, retry_delay=0.03):
        self.log.append((addr, cmd, list(payload), retries))
        f = self.feeders.get(addr)
        if f is None or self.t < f.moving_until:
            return None
        if cmd in (u.MOVE_FORWARD, u.MOVE_BACKWARD):
            d = payload[0]
            f.moves.append(d if cmd == u.MOVE_FORWARD else -d)
            if cmd == u.MOVE_BACKWARD and f.jam_after is not None and -f.pos + d > f.jam_after:
                f.last = 2
            else:
                f.pos += d if cmd == u.MOVE_FORWARD else -d
                f.last = 0
            ms = 300 + 30 * d
            f.moving_until = self.t + ms / 1000.0
            return None if f.drop_move_reply else [0, ms >> 8, ms & 255]
        if cmd == u.MOVE_STATUS:
            return [f.last]
        return [0xFF]


d = tempfile.mkdtemp()
try:
    print("plan / distance")
    check("steps of 1 mm, the rest last", u.plan_steps(95, 10) == [10] * 9 + [5])
    check("step size capped at 25.5 mm per command", u.plan_steps(600, 400) == [255, 255, 90])
    check("distance: edge + half the pitch (min 2) + margin, up to 0.1", u.distance_for(7.33, 4.0) == 11.4
          and u.distance_for(7.33, 2.0, 2.0) == 10.4, (u.distance_for(7.33, 4.0), u.distance_for(7.33, 2.0, 2.0)))

    print("unfeed together, slow steps")
    bus = SimBus()
    for a, uid in ((3, "AA"), (7, "BB")):
        bus.feeders[a] = SimFeeder(uid)
    st = u.Store(d)
    mv = u.Mover(bus, bus.sleep, bus.clock)
    fl = [{"uuid": "AA", "addr": 3, "name": "slot3", "part": "R1"}, {"uuid": "BB", "addr": 7, "name": "slot7", "part": "C1"}]
    pauses = []
    res = u.run(st, mv, fl, 35, False, 10, 0.6, lambda t: None, sleep=lambda s: (pauses.append(s), bus.sleep(s)))
    check("both feeders 3.5 mm back in steps 1 / 1 / 1 / 0.5 mm, pauses between steps", res == {"AA": "ok", "BB": "ok"}
          and bus.feeders[3].moves == [-10, -10, -10, -5] and bus.feeders[7].pos == -35 and pauses == [0.6] * 3,
          (res, bus.feeders[3].moves, pauses))
    check("move commands never retried (a lost reply may mean it moved)",
          all(r == 0 for a, c, p, r in bus.log if c in (u.MOVE_FORWARD, u.MOVE_BACKWARD)))
    check("together: the second feeder gets its step before the first finished (they move in parallel)",
          [c for a, c, p, r in bus.log[:2]] == [u.MOVE_BACKWARD, u.MOVE_BACKWARD])
    st2 = u.Store(d)
    check("saved: 3.5 mm back per UUID with address, name, part, time", st2.feeder("AA")["tenths"] == 35
          and st2.feeder("AA")["addr"] == 3 and st2.feeder("BB")["part"] == "C1" and st2.feeder("AA").get("since")
          and sorted(st2.unfed()) == ["AA", "BB"])

    print("restore, feeder in another slot")
    bus.feeders[12] = bus.feeders.pop(7)            # BB was taken out and put into slot 12
    fl2 = [{"uuid": "AA", "addr": 3, "name": "slot3"}, {"uuid": "BB", "addr": 12, "name": "slot12"}]
    res = u.run(st2, u.Mover(bus, bus.sleep, bus.clock), fl2, None, True, 20, 0.0, lambda t: None, sleep=bus.sleep)
    check("restore: each by its saved distance, forward, both back at 0", res == {"AA": "ok", "BB": "ok"}
          and bus.feeders[3].pos == 0 and bus.feeders[12].pos == 0 and bus.feeders[12].moves[-2:] == [20, 15],
          (res, bus.feeders[12].moves))
    check("restore done: nothing unfed any more", u.Store(d).unfed() == {}, u.Store(d).unfed())

    print("problems")
    bus.feeders[3].drop_move_reply = True
    bus.feeders[3].moves = []
    st3 = u.Store(d)
    res = u.run(st3, u.Mover(bus, bus.sleep, bus.clock), fl2[:1], 30, False, 10, 0.0, lambda t: None, sleep=bus.sleep)
    check("lost reply to a move: 'uncertain', stopped after that step, marked in the file",
          res["AA"].startswith("uncertain") and len(bus.feeders[3].moves) == 1 and u.Store(d).feeder("AA").get("uncertain")
          and "AA" in u.Store(d).unfed(), (res, bus.feeders[3].moves))
    bus.feeders[3].drop_move_reply = False
    bus.sleep(5.0)                                  # the lost-reply move has ended
    st3.forget("AA")
    bus.feeders[3].pos, bus.feeders[3].moves = 0, []
    bus.feeders[12].jam_after = 15
    res = u.run(u.Store(d), u.Mover(bus, bus.sleep, bus.clock), fl2, 30, False, 10, 0.0, lambda t: None, sleep=bus.sleep)
    st = u.Store(d).feeder("BB")
    check("a feeder that cannot go further: 'could not reach' = UNCERTAIN (stopped part-way, bench 2026-12-15), "
          "the other one goes on, the done distance saved and the feeder marked uncertain",
          res["BB"].startswith("uncertain: could not reach") and res["AA"] == "ok" and st["tenths"] == 10
          and st.get("uncertain")
          and u.Store(d).feeder("AA")["tenths"] == 30, (res, u.Store(d).feeder("BB")))
    calls = [0]

    def stop_after_two():
        calls[0] += 1
        return calls[0] > 2
    st4 = u.Store(tempfile.mkdtemp(dir=d))
    bus.feeders[3].pos = 0
    res = u.run(st4, u.Mover(bus, bus.sleep, bus.clock), fl2[:1], 40, False, 10, 0.0, lambda t: None,
                cancelled=stop_after_two, sleep=bus.sleep, together=False)
    check("Stop: ends after the step in progress, the rest reported, the done distance saved",
          res["AA"].startswith("stopped (2.0 mm") and st4.feeder("AA")["tenths"] == 20, (res, st4.feeder("AA")))

    print("unfeed again after a partial one (bench 2026-12-17, slot 15)")
    st5 = u.Store(tempfile.mkdtemp(dir=d))
    bus.feeders[3].pos, bus.feeders[3].moves = 0, []
    st5.add("AA", 25, uncertain="back 0.5 mm step could not reach")
    res = u.run(st5, u.Mover(bus, bus.sleep, bus.clock), fl2[:1], 40, False, 10, 0.0, lambda t: None,
                sleep=bus.sleep, top_up=True)
    check("top_up: a feeder 2.5 mm back goes only the rest (1.5 mm) to 4.0 mm, stays marked uncertain",
          res["AA"] == "ok" and bus.feeders[3].moves == [-10, -5] and st5.feeder("AA")["tenths"] == 40
          and st5.feeder("AA").get("uncertain"), (res, bus.feeders[3].moves, st5.feeder("AA")))
    bus.feeders[3].moves = []
    res = u.run(st5, u.Mover(bus, bus.sleep, bus.clock), fl2[:1], 40, False, 10, 0.0, lambda t: None,
                sleep=bus.sleep, top_up=True)
    check("top_up: already at the distance -> no move", res["AA"] == "ok" and bus.feeders[3].moves == [],
          bus.feeders[3].moves)
    res = u.run(st5, u.Mover(bus, bus.sleep, bus.clock), fl2[:1], 5, False, 5, 0.0, lambda t: None, sleep=bus.sleep)
    check("without top_up (Step back): the full 0.5 mm, whatever is saved", bus.feeders[3].moves == [-5]
          and st5.feeder("AA")["tenths"] == 45, bus.feeders[3].moves)

    print("cover edge in the picture")
    rows = [200.0] * 400 + [40.0] * 100
    check("edge: first dark rows after the tape, going down", u.find_edge(rows, 100, 1, 94.0) == 400)
    check("edge: none in the picture", u.find_edge([200.0] * 500, 100, 1, 94.0) is None)
    rows2 = [200.0] * 300 + [60.0] * 10 + [200.0] * 90 + [30.0] * 100
    check("a short dark mark (a hole, a part) is not the edge", u.find_edge(rows2, 100, 1, 94.0) == 400)
    check("edge going up (rear-rail feeder)", u.find_edge(list(reversed(rows)), 399, -1, 94.0) == 99)

    print("window: which feeders need an unfeed, was it successful")
    V = u.window_verdict
    check("a part at the pick location -> needs unfeed", V(True, 3, 2, "paper", 4, 3)[0] is True)
    check("a part only further back -> needs unfeed", V(False, 0, 1, "paper", 4, 3)[0] is True)
    check("no part, both photos with pockets analysed -> nothing to unfeed / unfeed OK",
          V(False, 0, 0, "paper", 4, 3) == (False, "no part open in the window (4 + 3 empty pockets seen)"))
    v = V(False, 0, 0, "paper", 1, 3)
    check("no part seen but only 1 pocket analysed at the pick location -> cannot tell (never a false OK)",
          v[0] is None and "too little analysed" in v[1], v)
    v = V(False, 0, None, "paper", 4, None)
    check("the photo behind not analysed -> cannot tell", v[0] is None and "further back: not analysed" in v[1], v)
    v = V(None, None, None, "clear/black tape (part presence not detected)")
    check("clear / black tape -> cannot tell, look at the photos", v[0] is None and "clear/black" in v[1], v)
    pk = [{"y": 100, "part": True}, {"y": 300, "part": False}, {"y": 500, "part": True}, {"y": 900, "part": True}]
    check("behind photo: pockets between the pick row and the cover edge (the one under the cover not counted)",
          u.parts_before_edge(pk, 120, 700, 1) == (1, 2) and u.parts_before_edge(pk, 120, None, 1) == (2, 3)
          and u.parts_before_edge(pk, 600, 200, -1) == (1, 2))
finally:
    shutil.rmtree(d)

print("%d of %d checks passed" % (sum(results), len(results)))
sys.exit(0 if all(results) else 1)
