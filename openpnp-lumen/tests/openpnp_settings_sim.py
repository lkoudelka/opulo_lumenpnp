# settings.json shared by the Lumen tools and hooks (lumen.oppnp.Settings), Jython inside OpenPnP's jar, headless.
# Bench 2026-12-14: the engine pool's Settings (created at OpenPnP start) wrote its old copy back on every job
# start / pause, wiping the feeders' "While feeding" options set in the Feeders window meanwhile.
#   tests/run_settings_sim.sh
from __future__ import print_function
import json
import os
import sys
import threading

HERE = os.path.dirname(os.path.abspath(sys.argv[0]))
sys.path.insert(0, os.environ.get('LUMEN_LIB', os.path.join(HERE, '..', 'lib')))
sandbox = sys.argv[1]
from java.io import File
from java.lang import System as _Sys
from org.openpnp.model import Configuration
Configuration.initialize(File(sandbox))
Configuration.get().load()
from lumen import feederopts, feedwatch, oppnp
results = []


def check(name, cond, detail=""):
    results.append(bool(cond))
    _Sys.out.println("  [%s] %s %s" % ("PASS" if cond else "FAIL", name, detail))


class Scr(object):
    def getScriptsDirectory(self):
        return File(os.path.join(sandbox, "scripts"))


path = os.path.join(sandbox, "lumen", "settings.json")
_f = open(path, "w")
json.dump({"feeder_options": {"OLD": {"watch": False}}}, _f)
_f.close()
pool = oppnp.Settings(Scr())                      # the engine pool: created when OpenPnP starts
win = oppnp.Settings(Scr())                       # the Feeders window


def tick(data):
    for h in ("AAA", "BBB"):
        feederopts.set_own(data, h, "watch", True)
        feederopts.set_own(data, h, "every", 4)
if hasattr(win, "update"):
    win.update(tick)
else:                                             # the code before the fix (Feeders._write of that time)
    win.__init__(Scr())
    tick(win.data)
    win.set("feeder_options", win.data.get("feeder_options", {}))
pool.set("engine_pool_auto_on", True)             # job Running
pool.set("engine_pool_auto_on", False)            # job Paused
d = json.load(open(path))
check("job start / pause after options were ticked: the options stay",
      d["feeder_options"].get("AAA") == {"watch": True, "every": 4} and "BBB" in d["feeder_options"]
      and "OLD" in d["feeder_options"] and d["engine_pool_auto_on"] is False, d)
if not hasattr(win, "update"):
    _Sys.exit(0 if all(results) else 1)
check("what the feed hook reads: While feeding on, every 4", feedwatch.feeder_settings("AAA", d).get("watch") is True
      and feedwatch.feeder_settings("AAA", d).get("every") == 4)


def defaults(data):
    data.setdefault("feedwatch", {}).update(every=7)
    data.setdefault("pickvac", {}).update(enabled=True)
win.update(defaults)
d = json.load(open(path))
check("Save defaults (several keys in one change) written, the rest kept",
      d["feedwatch"]["every"] == 7 and d["pickvac"]["enabled"] is True and "AAA" in d["feeder_options"]
      and "engine_pool_auto_on" in d, sorted(d))
feedwatch._disable("BBB")                         # "Stop for this feeder" in the hook
pool.set("engine_pool_auto_on", True)
d = json.load(open(path))
check("'Stop for this feeder' from the hook kept by a later pool write",
      d["feeder_options"]["BBB"].get("watch") is False and d["feeder_options"]["AAA"]["watch"] is True, d["feeder_options"])

# many writers at once (engine copies of the module, threads): every key written survives
others = [oppnp.Settings(Scr()) for _ in range(8)]


def writer(i):
    for k in range(25):
        others[i].set("k%d_%d" % (i, k), k)
ts = [threading.Thread(target=writer, args=(i,)) for i in range(8)]
for t in ts:
    t.start()
for t in ts:
    t.join()
d = json.load(open(path))
missing = [(i, k) for i in range(8) for k in range(25) if d.get("k%d_%d" % (i, k)) != k]
check("8 writers x 25 keys at once: nothing lost (one lock in the JVM)", not missing and "AAA" in d["feeder_options"],
      missing[:5])
_Sys.out.println("\n%d/%d checks passed" % (sum(results), len(results)))
_Sys.exit(0 if all(results) else 1)
