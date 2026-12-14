# openpnp-lumen development guide

How the code is built, how it plugs into OpenPnP, how to add a tool or a hook, how to test without and with the machine, and the rules every change follows. The features themselves are described in [FEATURES.md](FEATURES.md); installing and the overview are in the [README](../README.md).

## Contents

1. [Runtime environment](#runtime-environment)
2. [Architecture](#architecture)
3. [Repository layout](#repository-layout)
4. [Development loop](#development-loop)
5. [Coding rules](#coding-rules)
6. [Library reference: `oppnp`, help, pictures](#library-reference-oppnp-help-pictures)
7. [OpenPnP integration notes and pitfalls](#openpnp-integration-notes-and-pitfalls)
8. [Photon feeder bus](#photon-feeder-bus)
9. [Adding a menu tool](#adding-a-menu-tool)
10. [Adding or changing an event hook](#adding-or-changing-an-event-hook)
11. [Tests](#tests)
12. [Working on the machine](#working-on-the-machine)
13. [Branches, commits, compatibility](#branches-commits-compatibility)
14. [Troubleshooting](#troubleshooting)

## Runtime environment

| Piece | Version / place | Notes |
|---|---|---|
| OpenPnP | 2.6, `/opt/openpnp` (`openpnp-gui-*.jar` + `lib/*`) | pinned on this machine; private members used by reflection are listed in [Reflection](#reflection-private-openpnp-members) and must be re-checked on an upgrade |
| Java | 17 (`/usr/lib/jvm/java-17-openjdk-amd64`) | module access: tests start Java with `--add-opens=java.base/java.lang=ALL-UNNAMED` (and `java.desktop/java.awt`, `java.awt.color`) |
| Jython | 2.7.1, bundled in the OpenPnP jar | all OpenPnP-side code is Python **2.7** |
| CPython | 3 (`PY=python3`), with pyserial | pure modules are tested here too; OpenCV (`cv2`) is optional (tests skip without it) |
| OpenCV | the one bundled with OpenPnP (`org.opencv.*`, 4.5.5) | call `tapevision._ensure_opencv()` (in `inspect.py`: `_cv()`) before the first OpenCV use |
| Configuration | `~/.openpnp2` (`OPENPNP_CONFIG` for the installer) | `machine.xml` is rewritten by OpenPnP on exit: never edit it while OpenPnP runs |
| Controller | Marlin (Opulo `Lumen_REV4`) | Photon bus through `M485`, ring light `M150`, limits `M201` / `M203` |

## Architecture

```
 OpenPnP 2.6 (Java)                                     ~/.openpnp2
 ├── Scripts menu ──> scripts/Lumen/<Tool>.py ──┐       ├── scripts/Lumen  -> checkout/scripts/Lumen
 ├── Scripting.on(event) ─> events/<Event>.py ──┤       ├── scripts/Events/<Event>.py -> checkout/events/...
 │                                              ▼       ├── lumen/lib      -> checkout/lib
 │                                   lib/lumen/*.py  (shared library)      └── lumen/ (settings, logs, data)
 │                                     │
 ├── Machine, Feeders, Nozzles, Cameras, Job processor, Issues & Solutions  <- public API (+ a few private, by reflection)
 └── PhotonFeederData actuator ── M485 ──> Marlin ──> RS-485 ──> Photon feeders   (lib/lumen/photon.py)
```

**Layers inside `lib/lumen/`:**

| Layer | Modules | Rule |
|---|---|---|
| Pure logic | `photon.py`, `partmatch.py`, `feederopts.py`, `learning.py`, parts of `tapevision.py`, `unfeed.py` (planning, store, mover), `picksafety.py` (log parsing), `fwlimits.py` (parsing) | no Java imports at module level; runs in CPython 3 and Jython 2.7; unit-tested in CPython |
| OpenPnP glue | `oppnp.py` | the only place for transports, machine tasks, threads, settings, logs, job-state guard |
| Engines | `inspect.py`, `feedercheck.py`, `feedwatch.py`, `pickvac.py`, `camviews.py`, `machinecal.py`, `nozzlecal.py`, `zprobe.py`, `testplace.py`, `sizemeasure.py`, `jobinfo.py`, `homeguard.py`, `enginepool.py`, `feedersearch.py`, `lastjob.py`, `joberror.py`, `journal.py`, `orientation.py` | use OpenPnP objects; no Swing windows; callable from a hook or a headless test |
| Windows | `feederswin.py`, `*ui.py` (`unfeedui`, `sizemeasureui`, `picksafetyui`), `inspectview.py`, `zoomview.py`, `uihelp.py`, and the menu scripts | Swing; every long action leaves the Swing thread |
| Texts | `helptext.py` | every visible description, tooltip and column text |

A menu script is thin: it builds the window, wires buttons to engine functions and runs them through `oppnp`. Logic that a hook or a test needs lives in an engine module, never in the script.

## Repository layout

```
lib/lumen/photon.py     Photon bus + firmware update (CPython 3 and Jython 2.7)
lib/lumen/oppnp.py      OpenPnP glue: actuator transport, job-state guard, machine tasks, settings, logs
lib/lumen/jobinfo.py    what the open job needs, why a feeder is not usable, parts left / set count
lib/lumen/gotofix.py    Check job parts and feeders: Go to problem / Next problem, refill dialog
lib/lumen/sizemeasure.py  Measure body size (5 bottom-camera shots of one part, median, part back)
lib/lumen/sizemeasureui.py  its windows + Set size by hand (Check job parts and feeders, Pick safety, Set pin 1 orientation)
lib/lumen/feedersearch.py  Photon bus search at every machine enable (events/Startup.py)
lib/lumen/journal.py    placement journal
lib/lumen/orientation.py  pin-1 marks, verified .kicad_pcb / Gerber import, footprint table
lib/lumen/testplace.py  test placement: marks vs. board, place / photo / pick up / take back
lib/lumen/fwlimits.py   calibration: Marlin A / B turn limits (M201 / M203) lowered for the run, restored
lib/lumen/camviews.py   camera views (machine / human / more): saved settings, switched and put back
lib/lumen/tapevision.py tape analysis: sprocket holes, EIA pocket centre, pockets / parts (paper)
lib/lumen/feederswin.py the Feeders window (4 tabs), opened by the 4 launchers in scripts/Lumen/2 Feeders and by Go to problem
lib/lumen/feedercheck.py, feedwatch.py   Feeders (pick location check, offset by hand) and the Feeder.BeforeFeed centring
lib/lumen/feederopts.py options per feeder (defaults + own values)
lib/lumen/unfeed.py, unfeedui.py   Feeders, tab Unfeed and restore tapes: Photon tape back / forward in slow steps, saved per UUID, camera edge + check
lib/lumen/feederassign.py, partmatch.py   Feeders, tab Assign feeders to new board: part name reading and matching
lib/lumen/helptext.py, uihelp.py   in-tool help texts, folding help panel, tooltips
lib/lumen/pickvac.py    pick vacuum check (edge pick -> re-centre), Nozzle.AfterPick
lib/lumen/learning.py   Learn pick offsets statistics
lib/lumen/zprobe.py     vacuum contact probing (Measure board Z)
lib/lumen/nozzlecal.py  target carry + OpenPnP nozzle offset calibration
lib/lumen/zoomview.py   zoom in / out / pan for pictures (wheel, drag, right click = fit), like OpenPnP's camera view
lib/lumen/homeguard.py  safe homing: guard in front of OpenPnP's Home (events/Startup.py)
lib/lumen/lastjob.py    start-up offer to reopen the last job; boards still at X 0 / Y 0
lib/lumen/picksafety.py, picksafetyui.py   Machine checklist before job > Pick safety: learned body sizes / vacuum limits
lib/lumen/enginepool.py scripting engines pooled only while a job runs (events/Startup.py)
lib/lumen/joberror.py   job errors in words (events/Job.Error.py): e.g. no loaded nozzle tip for a part
lib/lumen/machinecal.py Calibrate machine: Opulo V4.1 steps via OpenPnP's Issues & Solutions, safety rules
lib/lumen/pictures/     pictures for the manual calibration steps (tools/make_cal_pictures.py)
lib/lumen/inspect.py    placement inspection: detection, limits, golden samples, drawn sizes
lib/lumen/inspectview.py  inspection image viewer, Draw where the part is, Limits dialog
tools/orientation_check.py  desk check of a .pos: pin 1 from board / Gerber / folder / zip / library, reason when not
profile/                pnp-profile (original / lumen) and its spec lumen-profile.json
scripts/Lumen/<n group>/*.py   menu scripts: folder = submenu, file name = menu entry (see Adding a menu tool)
events/                 event hooks (Startup, Job.Error, Feeder.BeforeFeed, Nozzle.AfterPick; journal opt-in)
docs/                   operator notes (orientation inputs, test placement) and the laser Z proposal
tests/                  see below
```

Other folders: `docs/` (this guide, [FEATURES.md](FEATURES.md), operator notes, proposals), `tests/bench/` (snippets for the real-machine runner, see [Working on the machine](#working-on-the-machine)).

## Development loop

1. Work in the feature worktree (`feature/openpnp-lumen`); the live OpenPnP install links to the **dev** worktree (`./install.sh` run there), so OpenPnP runs what is merged into `dev`.
2. Edit, run the fast tests (CPython `tests/test_*.py`, then the suite that covers the module, e.g. `sh tests/run_unfeed_sim.sh`).
3. Commit, merge into `dev`, push both ([Branches](#branches-commits-compatibility)).
4. In OpenPnP:
   - **menu scripts**: each script `reload()`s the library modules it imports at the top, so closing and reopening the tool picks up their new code; a module used only indirectly (imported by another module) is reloaded only if the script lists it too, so list every module a tool depends on. *Scripts > Refresh Scripts* is needed only for a new or renamed script file;
   - **event hooks** load the library at each event while scripting engines are not pooled; during a job the engines are pooled (`enginepool.py`), so hook code changes reach a running job only after it is paused or stopped;
   - **`Events/Startup.py`** and everything it installs (safe homing, engine pool, feeder search, camera restore, last job) run once at the start: **restart OpenPnP** after changing them. An object created there keeps its state until the restart (that is how the 14 Dec settings wipe happened).
5. Look at the result in the tool's log (`~/.openpnp2/lumen/logs/<tool>-<time>.log`) and in `OpenPnP.log` (lines `Lumen <tool>:`).

**Installing / removing:** `./install.sh` links, never copies, and refuses to replace a file it did not create; `./uninstall.sh` removes exactly those links. `OPENPNP_CONFIG=/path` installs into another configuration (used by `run_config_compat.sh` on a copy of the real one).

## Coding rules

**Python 2.7 / Jython:**
- Start every module with `from __future__ import absolute_import, division, print_function` (tests too: `print` must be a function in both interpreters).
- No f-strings, no `nonlocal` (use a dict or list cell), no keyword-only arguments, no `pathlib`, no type hints. `unicode` exists in Jython: names with `µ` / `Ω` must be encoded before writing bytes (`FileLog` does it).
- Catch Java exceptions too: `except (Exception, JavaException)` where `JavaException` is `java.lang.Exception` (exported by `oppnp`). Hooks use a bare `except:` (Java `Error`s as well) because they must never stop OpenPnP.
- Java 17 refuses reflective calls into JDK internals from Jython: call AWT drawing through the public interface, e.g. `Graphics2D.drawImage(g, img, x, y, None)` instead of `g.drawImage(...)` on a `SunGraphics2D` (see `zoomview._G`).
- `jarray.array(values, "i")` / `jarray.array(points, Point)` for Java arrays; Java `Mat` pixel access `m.get(y, x)[0]`.

**Threads** (OpenPnP has three that matter):
- the **Swing thread**: windows only; never sleep, move or wait for the bus there;
- **machine tasks**: every motion, actuator, camera capture and bus packet runs as `oppnp.run_machine_task(machine, fn)` (OpenPnP's `machine.execute`, serialised with the job and the GUI's own moves);
- **background**: `oppnp.in_background(fn)` for a long sequence of machine tasks; UI updates from there go through `oppnp.on_ui(fn)`.
- A tool sets `self.busy` while it works and refuses a second start; *Stop* sets a flag checked between steps (never kills a task).

**Safety (machine motion):**
- Before motion: `oppnp.confirm_ready(machine, gui, parent, action)` (machine enabled, homed, no job running; `allow_paused` for camera moves during a paused job).
- Every move at safe Z; Z goes down only by vacuum contact probing (`zprobe.py`), inside OpenPnP's own routines, or to a measured height (last 0.5 mm slow).
- A command that moves something is **never retried blindly** (Photon moves: a lost reply means "may have moved", see `unfeed.Uncertain`).
- Configuration and positions change only after the person confirmed the shown change; the old value is logged (`old -> new`).
- Parts picked for a test go back (`Feeder.takeBackPart()`), never into the discard bin silently.

**Settings and data:**
- Small settings: `oppnp.Settings(scripting)`; write with `set(key, value)` or `update(change_fn)`. Both re-read the file and write under one JVM-wide lock: a long-lived instance must never write back an old copy (bench 2026-12-14: the engine pool, created at start, wiped the feeder options on every job start). Read live values with `reload()` when the file may have changed.
- Bigger data: its own JSON file in `lumen_dir(scripting)`, written atomically (`.tmp` + `os.rename`), keyed by something physical (feeder hardware UUID, package id), never by a slot number.
- Logs: `log = oppnp.FileLog(scripting, "<tool-name>")`, `log("text")` -> the tool's own file + `OpenPnP.log` INFO. Log every machine change as `what: old -> new`.

**Texts:** user-visible words say what happens and what to do, with units and the default; every control, tab and column has an entry in `helptext.py` (the help test fails otherwise). No jargon in dialogs that an operator cannot act on.

## Library reference: `oppnp`, help, pictures

**`lib/lumen/oppnp.py`** (Jython only):

| Name | Use |
|---|---|
| `lumen_dir(scripting)` | `~/.openpnp2/lumen` (created with `logs/`) |
| `Settings(scripting)` | `.get(key, default)`, `.set(key, value)`, `.update(fn)`, `.reload()`; shared `settings.json`, re-read + lock on every write |
| `FileLog(scripting, name)` | callable logger, file + `OpenPnP.log` |
| `ActuatorTransport(machine)` | Photon packets through the `PhotonFeederData` actuator (`transact_hex`), for `photon.Bus` |
| `job_state(gui)`, `machine_ready(...)`, `confirm_ready(...)` | job-state guard before any machine action |
| `run_machine_task(machine, fn)` | run `fn` as an OpenPnP machine task and return its result / raise its error |
| `at_speed(machine, speed, fn, log)` | run `fn` at a reduced speed factor, with the firmware turn limits lowered (`fwlimits.py`) and restored |
| `in_background(fn)`, `on_ui(fn)` | thread helpers |
| `photon_feeders(machine)`, `active_profile(machine)` | lookups |
| `feeder_rotation(feeder)`, `set_feeder_rotation(feeder, deg)` | feeder rotation for any feeder type |
| `rotation_axes_linear_on_controller(machine)` | the *Switch Linear <-> Rotational* note of the calibrations |

**Help (`helptext.py` + `uihelp.py`):**
- `HELP[key] = {"title", "html", "tabs": {tab: tip}, "tips": {control text or its beginning: tooltip}, "columns": {column: description}}`; `MOVES % "..."` adds the *Machine motion* line.
- `uihelp.wrap(root_panel, key)` adds the folding *▸ Help* panel and sets every tooltip; `uihelp.column_tips(table, cols)` for table headers; `uihelp.missing(root, key)` lists controls without a text (what `tests/run_help_offline.sh` checks for every tool, including every tab).

**Pictures:** `zoomview.py` (`ImageView` + `ZoomPan`, `image_window`, `image_grid`, `thumbnail`, `copy_image`, `_G` for Java 17 drawing) for zoom / pan / fit like OpenPnP's camera view; calibration pictures in `lib/lumen/pictures/` are made by `tools/make_cal_pictures.py`.

## OpenPnP integration notes and pitfalls

Things learned on the bench; each one cost a run.

- **`machine.xml` is OpenPnP's, at exit.** OpenPnP writes it on exit and on *File > Save Configuration*, including the camera settings it has at that moment. Change it only with OpenPnP closed (and a backup), or through OpenPnP objects while it runs. Check with `ps -eo pid,comm,args | awk '$2=="java"'`.
- **Effective vs. configured values.** `PhotonFeeder.isEnabled()` is false while the slot address or the slot location is unknown, even when *Enabled* is ticked; to remember the tick, read the `enabled` field (`unfeedui.enabled_flag`).
- **Camera device settings** report "unsupported, value 0" until the camera stream is open: save or apply views only with the stream running (`camviews` retries at start-up for up to a minute).
- **`ReferenceActuator.actuate` always resends** the command (no "unchanged" skip): fine for re-asserting the ring light after a direct `M150`.
- **Light flags:** a camera's *light on before capture / on user action* turn the white ring back on for every photo; a view with its own light switches them off and puts them back afterwards.
- **Issues & Solutions** are found by their exact title texts; `machinecal.py` keeps them in one table and `tests/test_machinecal.py` checks them against the installed jar's constant pool. A missing text stops the step and lists what OpenPnP offers.
- **Minimum motion rate:** OpenPnP never sends less than 5 % of the slowest axis limit (rounded down to a power of ten), so slow turns need the firmware's own limits (`fwlimits.py`, `M201` / `M203`, runtime only, restored).
- **Scripting engines:** without pooling every event script loads a new engine (~0.6 s per call); with pooling, changed code reaches hooks only after a restart. `enginepool.py` pools only while a job runs.
- **Job processor retry loop:** "return the part and pick again" works by making the pick fail on purpose; OpenPnP then discards an empty nozzle (nothing), feeds (the hook re-centres; the Photon feed is skipped by `SkipNext`) and picks again. It needs the part's pick retry count >= 1.
- **Logs as data:** Pick safety and the size learning parse `OpenPnP.log` lines (`Bottom vision part ... result rect`, `VAC1.read(): 223`); the log level must stay at DEBUG or finer for them, TRACE for G-code.

### Reflection: private OpenPnP members

Re-check these on any OpenPnP upgrade (they are not public API):

| Module | Member | Why |
|---|---|---|
| `nozzlecal.py` | `CalibrationSolutions.calibrateNozzleOffsets` (method) | run OpenPnP's own nozzle offset routine without its wizard |
| `sizemeasure.py` | `ReferenceBottomVision.processPipelineAndGetResult` (method) | one bottom-vision shot with the part's pipeline, its rectangle and stages |
| `gotofix.py` | Feeders tab `searchTextField` (field), `search` (method) | *Go to problem*: select the feeder row by part id |
| `oppnp.py` | Job tab `state` (field of the job panel) | the job state (Running / Paused / Stopped) for the guard before machine actions |
| `unfeedui.py` | `AbstractFeeder.enabled` (field) | the *Enabled* tick, not the effective state |

## Photon feeder bus

`lib/lumen/photon.py` (CPython and Jython): packets `[to, from, packet id, length, crc8, command, payload...]`, hex through the transport (`M485 <hex>` in OpenPnP, a serial port or the simulator in tests). `Bus(transport).transact(addr, cmd, payload, retries)`; `scan(bus, addrs)` -> `{addr: FeederInfo(mode app/pbl, uuid_hex, version)}`; firmware update through the bus loader (PBL) with progress and recovery.

| Command | Code | Used by |
|---|---|---|
| GET_FEEDER_ID | 0x01 | scan, unfeed |
| INITIALIZE | 0x02 | OpenPnP's own feed |
| MOVE_FEED_FORWARD / BACKWARD | 0x04 / 0x05 (payload: tenths of a mm, max 25.5 mm) | OpenPnP feed; Unfeed and restore tapes |
| MOVE_FEED_STATUS | 0x06 | Unfeed (poll after a move) |
| VENDOR | 0xBF (sub 0: version) | firmware version, bus loader entry |
| IDENTIFY | 0xC1 | *Identify* (LED blink) |

Replies: status 0 OK, 1 wrong id, 2 could not reach, 3 uninitialized, 4 in progress, 5 fail, 0xFE timeout. A feeder answers a move at once (`[status, expected ms]`), is deaf while it moves and drops packets that arrived meanwhile: poll the status only after the expected time. **Never retry a move command**: a lost reply may mean it moved.

The feeder firmware lives in the photon fork (`_dev/photon/dev`); its bus simulator and the real PBL core are used by `tests/test_photon_sim.py` and the headless suites (`PHOTON_BUSFLASH`).

## Adding a menu tool

1. **Engine first:** `lib/lumen/<topic>.py` with the logic, callable without Swing (OpenPnP objects in, results out); pure parts testable in CPython.
2. **Window:** `scripts/Lumen/<n group>/<Entry name>.py`. OpenPnP shows the file name as it is (with `.py`; spaces allowed, no underscores needed) and sorts files and folders by name, ignoring case:
   - put the tool in the group where it is used: `1 Prepare job` (numbered: the order of the steps), `2 Feeders`, `3 After job`, `4 Machine setup`; a new group gets the next number;
   - name it by what it does, verb first (*Measure board Z*, *Inspect placements*), the same text as the window title and the help title; add `(lumen profile)` or similar when it works only under a condition;
   - keep the log name (`FileLog`), settings keys and help key when renaming a tool, so older logs and settings stay valid;
   - a window with several tabs that are separate tasks lives in `lib/lumen/` with a `show(..., tab)` and one small launcher script per tab (`feederswin.py`, `scripts/Lumen/2 Feeders/`); `show` brings an open window to the front instead of opening a second one;
   - copy the header of an existing script: path setup from `scripting`, `import` + `reload()` of every `lumen` module it uses, then the window class; the last line creates the window (the tests run the script without it). Long actions: a `busy` flag (e.g. `start_work` in `unfeedui.py`), `in_background` + `run_machine_task`, results through `on_ui`.
3. **Texts:** `HELP["<key>"]` in `helptext.py` with `html`, `tips` for every button / field / tick box, `columns`, `tabs`; `uihelp.wrap(panel, "<key>")` on the content pane.
4. **Log and data:** `FileLog(scripting, "<tool-name>")`; settings through `Settings`; own files in `lumen_dir`.
5. **Tests:** a CPython `tests/test_<topic>.py` for the pure part; a Jython suite `tests/openpnp_<topic>_sim.py` + `tests/run_<topic>_sim.sh` on OpenPnP's simulated machine (copy `run_unfeed_sim.sh`); add the tool to `tests/run_help_offline.sh` / `openpnp_help_offline.py` and to the menu list in `openpnp_config_compat.py`; add the runner to `tests/run_all.sh`.
6. **Docs:** a section in [FEATURES.md](FEATURES.md) (summary, code, OpenPnP use, files, status, details), a row in the README menu table, the module in the layout above, the suite in the test table below.

## Adding or changing an event hook

- The hook file in `events/` is a few lines: put `lumen/lib` on `sys.path`, import, call **one** library function with OpenPnP's variables (`feeder`, `nozzle`, `part`, `machine`, `scripting`, ...), and catch everything with a bare `except:` that logs a WARN. A hook may raise into the job only on purpose and marked (`lumen_block` in `Feeder.BeforeFeed`).
- Inert by default: a hook does nothing unless its option is on (per feeder, in `settings.json`), so installing it changes no job.
- Fast: hooks run in the job's thread on every feed / pick; no camera or bus work unless the option asks for it; never a dialog without the option *Confirm*.
- New hook file: add it to `install.sh` / `uninstall.sh`, to the install / uninstall checks in `tests/openpnp_config_compat.py`, and to the hook table in [FEATURES.md](FEATURES.md#behaviour-added-to-openpnp-itself). Test it through OpenPnP's real `Scripting.on()` (see `openpnp_pickvac_offline.py`, `openpnp_settings_sim.py`).
- `Startup.py`: each feature in its own `try` block, so one failing part never stops the others or OpenPnP.

## Tests

`tests/run_all.sh photon-lumenpnp-v1.0.7.bin` runs everything; each suite prints `N/M checks passed` and `[FAIL] ...` lines.

**Kinds of tests:**

| Kind | Files | Runs on |
|---|---|---|
| CPython unit tests | `test_*.py` | `python3`, no OpenPnP |
| Jython against OpenPnP classes, no machine | `openpnp_*_offline.py` via `run_*_offline.sh` | OpenPnP's jar, headless (`-Djava.awt.headless=true`) |
| Simulated machine | `openpnp_*_sim.py` via `run_*_sim.sh` | OpenPnP's own simulated machine from the stock configuration (`OPENPNP_STOCK_CONFIG`) in a temporary sandbox; Photon bus simulated at packet level where needed |
| Bus simulator | `test_photon_sim.py`, `run_jython_smoke.sh`, `run_openpnp_*headless.sh` | the photon fork's Marlin + feeder simulator with the real bus loader |
| Real configuration, copied | `run_config_compat.sh` | a copy of `~/.openpnp2`: install, load, hooks, uninstall; nothing in the real one changes |
| Data sets | `run_inspection_eval.sh`, `run_inspect_offline.sh` | saved bench photos with truth files in `~/claude/opulo/_testdata/` (outside the repo) |
| Real machine | `run_bench_real_ui.sh` | the bench, see below |

**Environment variables:** `PY` (CPython), `PHOTON_BUSFLASH` (photon fork `busflash/`, with `bootloader/build/pbl.bin` and `sim/pbl_sim` built), `OPENPNP_HOME` (`/opt/openpnp`), `JAVA`, `OPENPNP_STOCK_CONFIG` (stock `*.xml`), `SIM_WORKDIR` (temporary folders), `INSPECT_IMAGES`, `CHIP_IMAGES`, `CHIP_IMAGES_1214`, `INSPECTION_RUNS` (data sets).

**Known, not regressions:** `test_profiles.py` fails while OpenPnP is running (it reads the live `machine.xml`); `run_feeder_assist_offline.sh` reads the live configuration and changes with it.

**Writing a simulated-machine test:** start from `tests/openpnp_unfeed_sim.py`: `Configuration.initialize(sandbox)` + `load()`, add the OpenPnP objects you need (feeders, parts), replace dialogs (`JOptionPane`) and transports with fakes, drive the real window class, wait for `busy` to clear, check results with `check(name, condition, detail)`, exit with the result. A test for a bug first reproduces it on the old code (e.g. `LUMEN_LIB=<dev>/lib` in `openpnp_settings_sim.py`).

**Suites:**

| Suite | What |
|---|---|
| `test_photon_sim.py` | Library in CPython against the Marlin + feeder-bus simulator with the **real PBL core**: scan, update, progress, cancel, old firmware refused, 10 % lost replies, power cut → recovery |
| `run_jython_smoke.sh` | The same library in **OpenPnP's own Jython 2.7.1** against the simulator |
| `run_openpnp_headless.sh` | Library against the **real OpenPnP 2.6 classes** (stock simulated config): job analysis, Photon "not usable" reasons, journal, placed flags, go-to coordinates, machine tasks, exception carry-back |
| `run_openpnp_ui_headless.sh` | The **menu scripts' own code** (Swing models, buttons' handlers), with only the window and message boxes faked: update dialog end to end via machine tasks and the simulator; Check job parts and feeders + LEDs; Last placements + mark not placed; Machine checklist before job |
| `test_learning.py` | Learning statistics: systematic vs scatter, frame transform, step limit, epochs after correction / undo, "worse" detection, orientation hint |
| `test_orientation.py` | Real Opulo boards: LQFP-48, SOIC-8, SOT-23 (KiCad orientation), diodes/LEDs, passives not relevant (145 footprint types); Gerber X2 detection == KiCad on all 81 parts of the ftp board; rotation arithmetic over all marks and rotations; inputs: old Gerber without X2, X2 without netlist attributes, bottom copper, silkscreen, drill, .pos refused with the reason; Gerber folder / .zip picks the top copper; desk checker exit codes on the real files |
| `run_orientation_headless.sh` | Set pin 1 orientation with real OpenPnP classes and the real feeder mainboard: import, auto marks, two-square check by clicking, apply sets the Photon pick rotation, CORRECT status, store and reopen; **renders the dialogs to PNG** for review; NOT DETECTED reasons, Load CAD data (.pos refused, project folder), detection report with refused files |
| `test_profiles.py` | `pnp-profile` on a **copy of the real `~/.openpnp2`**, judged by the real OpenPnP 2.6: byte-exact round trip; the lumen profile loads with the intended settings and nothing else changed; tuning in lumen + calibration edit → back to original equals the same edit in the original profile **byte for byte**; lumen tuning restored; hooks follow the profile; foreign hooks protected |
| `test_tapevision.py` | Real top-camera images (white, clear, black tape): hole-geometry pocket within 0.08 mm of the detected pocket, 12 mm tape recognised, 8 mm pitch parity, presence "?" without paper; hole lines: the tape's own line chosen when a neighbouring tape is in view, circles on the ribbed feeder housing (no tape loaded) rejected by hole contrast; raw bench images 2026-11-09 |
| `run_tapevision_offline.sh` | The same hole geometry through OpenPnP's OpenCV (the Java path *Feeders > Check selected* runs on the machine) on the raw bench images: empty feeders → "no tape", own hole line, pocket offsets as measured on the machine |
| `run_inspect_offline.sh` | Placement inspection with OpenPnP's OpenCV on semi-synthetic images (offset, rotation, missing, golden, polarity) + the menu script on the real job with the camera replaced (table, sort, golden, CSV, viewer, Set as OK / NOT OK, Draw where the part is, *Limits...* re-judging the shown results, drawn sizes kept / used / forgotten) |
| `run_inspection_eval.sh` | The detection over the test set of 7 bench runs (`~/claude/opulo/_testdata/inspection-runs`, outside the repo; `inspection_dataset.py` builds it): every placement analysed as the tool does and compared with the truth; `run_all` fails below 93 % present parts OK, on a FAIL of a present part, or a missing part not FAILed |
| `test_partmatch.py` | Part name reading on real feeder names; other projects' names → feeders (0.1uF → 100n, 7.5k → 7k5, 0.1R → 0R1, ferrite, LED colours, part-number suffix, alias); never a different value / size; voltage / dielectric warnings; µ / Ω |
| `run_feeder_assist_offline.sh` | Feeders, tab Assign feeders to new board, on copies of the real configuration, test job and board file (no machine): renamed parts get the right feeder on top, all other feeders below, nothing changes before Apply / on Cancel, pre-select only strong warning-free proposals, Apply saves the board COPY (real file untouched), aliases remembered (99 next time), "feeder gets the job's part" mode, non-ASCII part names |
| `test_unfeed.py` | Unfeed and restore tapes with a simulated Photon bus: steps and rest, max 25.5 mm per command, distance from the window edge, feeders stepping together, move commands never retried, saved per UUID, restore by the saved distance in another slot, lost reply -> uncertain, could not reach -> the others go on, Stop keeps the done distance, window edge in a brightness profile (short dark marks ignored, both directions); window verdict (a part -> needs unfeed; no part only with pockets analysed in both photos, else cannot tell), parts between the pick location and the cover edge |
| `test_camviews.py` | Camera views with a fake capture camera (LumenPnP top camera ranges) and a fake LED actuator: snapshot, built-in human view (defaults, WB + exposure auto, optics kept), auto flags first, clamping, exact put-back, switch / with_view (settle, error, unknown view), start-up put-back, stream not open yet (no empty machine view, retry), photo view setting; candidate views added once, light views (M150, OpenPnP's light automation paused / restored, actuator re-sent), saving in a light view, compare (per-view settle, failing view, camera back) |
| `test_fwlimits.py` | Firmware turn limits for a calibration (fake Marlin): M201 / M203 reports parsed, A / B lowered to OpenPnP's pure-turn values at the speed (125 deg/s² at 50 %), never raised, nothing at 100 % or without a report or on a driver without replies, restored afterwards, a failed restore is loud and still sends the rest. Also checked once against OpenPnP's own `GcodeDriver` + `GcodeServer` over TCP |
| `test_testplace.py` | Test placement arithmetic: board mark from CAD at every placement rotation, part turn, corrected feeder rotation for every CAD mark x true x set x placement rotation (and Set pin 1 orientation reads it back), golden-score proposal, pick-back correction orbiting the part centre, recycling per feeder type, rows marked 'not relevant' skipped, camera-view warning for parts as big as the photo, photo crop size (2.2 x body, limits, corner marks clear of the body) |
| `run_testplace_sim.sh` | Test placement on **OpenPnP's simulated machine** (stock config, NullDriver, simulated cameras): refusals (no paste ticked, cancel = nothing moves, row marked 'not relevant' skipped), Photon feeder: feed consumes SkipNext, placed at the board placement, photo, marks by clicking, WRONG 180 → part taken back (SkipNext) and only then the rotation set, store + list CORRECT; again: same part picked, CORRECT, golden saved; tray feeder: feed count 1 → back to 0 on close, discard keeps it used; with simulated bottom vision; photo averaged over 6 frames and every *Photo view* (real OpenCV); human-view photo with a saved view on the simulated camera (red balance 2.0: the photo is warmer, the camera back at 1.0, `-human.png` saved); every control described |
| `test_feederopts.py` | Options while feeding: defaults, own values, older feeders list, validation, reset |
| `test_pickvac.py`, `run_pickvac_offline.sh` | Pick vacuum decision (learning, edge pick, per-tip thresholds, own typical per feeder); the hooks through OpenPnP's `Scripting.on()` on a copy of the real config without a machine (re-centre request, forced check once, disabled, manual picks ignored; return to feeder with Photon SkipNext, fallbacks to discard when the take-back is impossible or fails, "feed the next part" off = exactly 1 + feed-retry-count refused feeds (also through `Scripting.on`), then clear, stale block ignored, discard, retry count 0 = re-centre only; the exception reaches OpenPnP as `ScriptException`); per-feeder options (own on/off, threshold, action, return-fails, Every N, While feeding vs the older list, Stop for this feeder); identify packet byte by byte |
| `run_help_offline.sh` | Every tool opened on a copy of the real config with the test job, no machine: every button / checkbox / input / column has a description, the help panel opens and closes, windows rendered to PNG; Feeders, tab Options while feeding: edit with several rows highlighted, invalid value refused, reset, Save defaults; the Feeders tabs are the menu entries of `2 Feeders`, each entry opens its tab, a second entry reuses the open window |
| `test_machinecal.py`, `run_machinecal_sim.sh` | Calibrate machine: see [its details](FEATURES.md#calibrate-machine-details) |
| `run_homeguard_sim.sh` | Safe homing on OpenPnP's simulated machine: the guard sits in front of the Home button, menu item and hotkey; homed -> nozzles to safe Z first; not homed -> asks, No = nothing moves |
| `run_lastjob_sim.sh` | Start-up offer to reopen the last job (real job loading); boards still at X 0 / Y 0 flagged |
| `run_joberror_sim.sh` | Job errors in words: a part whose package has no loaded compatible nozzle tip is named with the fix, once per distinct text |
| `run_enginepool_sim.sh` | Scripting engines pooled only while the job runs, with OpenPnP's real `Scripting` object |
| `test_picksafety.py`, `run_picksafety_sim.sh` | Pick safety: body sizes / vacuum proposals from OpenPnP log lines (a real bench excerpt, if present), free air with pump + valve; Apply (body size, size check, part-on high, part-off) on real OpenPnP objects |
| `run_feederoffset_sim.sh` | Offset by hand on real OpenPnP feeder classes: tray (location), strip (both reference holes), Photon (offset) move by exactly the given offset; other kinds refused |
| `run_gotofix_sim.sh` | Check job parts and feeders: every problem points to where it is fixed (tab and row); parts left, an empty tray (disabled by OpenPnP), not enough parts, refill / switch on; body-size issue only when the size check is on |
| `run_settings_sim.sh` | settings.json shared by tools and hooks: a Settings object kept since OpenPnP started (engine pool) writing on job start / pause keeps the feeders' options ticked meanwhile (bench 2026-12-14: they were wiped, the While-feeding check never ran), Save defaults (several keys), 'Stop for this feeder' from the hook, 8 writers at once |
| `run_unfeed_sim.sh` | Feeders > Unfeed and restore tapes on the simulated machine with a simulated Photon bus at packet level: scan (names, firmware, not in OpenPnP), no distance -> refused, 3 feeders 3 mm back in 1 mm steps, disabled in OpenPnP, OpenPnP restarted -> NOT ON THE BUS until a scan, a feeder moved to another slot restored by UUID, enabled again, lost reply -> UNCERTAIN, Mark as ready, Detect with camera ticks the feeder with parts open and unticks the empty one, unfeed + camera check OK, too few pockets -> LOOK, camera check texts |
| `run_sizemeasure_sim.sh` | Measure body size on the simulated machine (pipeline hints: nothing seen, mask filled, turn-dependent, no rectangle; where to adjust; a pipeline that cannot see the part -> hints, shot images saved, part back): one part fed and picked from a tray, 5 shots with OpenPnP's own pipeline (4.02 x 1.01 for 4.0 x 1.0 pads at every turn), the part back in the tray; OpenPnP refuses the part before the size is applied and aligns it after; size typed by hand, "no body size blocks" detection, which part / feeder / nozzle to measure with |
| `run_feedersearch_sim.sh` | Photon addresses at enable: OpenPnP's real `findAllFeeders` against a fake bus (feeder moved, not answering, new); once per enable, also when installed twice; off switch; no bus traffic without Photon feeders |
| `run_config_compat.sh` | Install into a **copy of the real `~/.openpnp2`**: no config file changed, OpenPnP loads it the same, the journal hook runs via OpenPnP's `Scripting.on()` and never raises, uninstall is clean |

## Working on the machine

**Rules for every bench session** (the machine is shared with real work):
- Ask before anything that feeds, picks or places; camera-only moves are fine once agreed.
- A part picked or placed for a test goes back into its feeder (recycled), or is reported if it cannot.
- Before calibration-like work the nozzles are parked at safe Z, and nothing is lowered close to the bench without a measured contact.
- Configuration changes (profile switch, `machine.xml`, installer options) only with the owner's explicit OK, OpenPnP closed, backup first.
- The person drives the GUI; checks are made from the logs (`OpenPnP.log` at TRACE, the tools' logs), `v4l2` and screenshots.

**Session recordings:** `_tools/pnp-session.sh start "title" | mark "text" | stop` collects the TRACE log, marks, tool logs and the configuration diff of a session into `~/claude/opulo/_sessions/<time>-<title>/`; read those before changing code for a reported problem.

### Real machine (manual, `tests/run_bench_real_ui.sh`)
Runs on a **copy** of `~/.openpnp2` (the real configuration is never written), with a TRACE log of every serial line in `~/claude/opulo/_logs/`. OpenPnP must be closed.

| Mode | Motion |
|---|---|
| `scan [LAST]`, `update IMAGE ADDR` | none: HOME and MOVE replaced by an `M118` echo |
| `preflight ADDR UUID` | homing only |
| `verify ADDR` | homing, camera images, one 4 mm feed |
| `exec SNIPPET.py` | homing + the reviewed snippet (`tests/bench/*.py`) |

`BENCH_HOME_FID=x,y` homes on another fiducial, used when the target covers the visual home.


## Branches, commits, compatibility

- **Repositories:** this folder is `openpnp-lumen/` in the fork `lkoudelka/opulo_lumenpnp` (`origin`); `upstream` is `opulo-inc/lumenpnp`. Nothing is proposed upstream for now: push only to `origin`.
- **Branches:** `feature/<topic>` -> `dev` (merged when its tests pass; the live install runs `dev`) -> `main` (only verified work, on the owner's OK). Worktrees: `main` stays clean in the main checkout, work happens in `_dev/lumenpnp/<topic>` worktrees.
- **Commits:** small, the message says the measured or tested effect (`FAIL 41 -> 3 on 272 saved parts`), and the bench date when it came from the machine.
- **Compatibility:** no silent compatibility break. A change that alters OpenPnP's behaviour for an existing configuration, a stored file format or a default needs the owner's confirmation; stored files get new keys, old keys keep working (example: `feedwatch.feeders` still read next to `feeder_options`).
- **Clean, upstreamable design:** no change to OpenPnP's code or `machine.xml` by installing; everything removable with `./uninstall.sh`.

## Troubleshooting

| Symptom | Look at |
|---|---|
| A tool does not appear in *Scripts > Lumen* | `ls -l ~/.openpnp2/scripts/Lumen` (link to the checkout); *Scripts > Refresh Scripts* |
| A hook "does nothing" | `OpenPnP.log`: `Scripting.on <Event>` then `Script <Event>.py executed in N ms`; a few ms = it returned early (option off?); `Lumen ... NOT installed` lines at start |
| Options seem forgotten | `~/.openpnp2/lumen/settings.json`; any writer that does not use `Settings.set` / `update` |
| New code not used | a running job (pooled engines), or `Startup.py` code (restart OpenPnP) |
| Camera looks wrong after a tool | `camera-views.json` `active`; *Camera views > Back to machine view* |
| Feeder bus errors | `OpenPnP.log` `PhotonFeederData.readWithParameter(...)`: `TIMEOUT` while a feeder moves is normal; status codes above |
