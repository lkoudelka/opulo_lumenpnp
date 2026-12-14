# openpnp-lumen: LumenPnP tools inside OpenPnP

OpenPnP **scripts** (Jython 2.7, the interpreter bundled with OpenPnP 2.6), in the menu *Scripts > Lumen*. **OpenPnP itself and `machine.xml` are not modified**: the scripts use OpenPnP's public API, and feeder packets go through the existing `PhotonFeederData` actuator (`M485`), the same path OpenPnP's own Photon feeder support uses. Removing them (`./uninstall.sh`) restores the previous state exactly.

## Menu: Scripts > Lumen

Four submenus in the order of a working day. The four entries for feeders (except the firmware update) open one *Feeders* window on their tab.

| Menu entry | What it is for | Moves the machine? |
|---|---|---|
| **1 Prepare job >** | | |
| [1 Check job parts and feeders](docs/FEATURES.md#check-job-parts-and-feeders) | What the open job needs: parts, quantities, feeders, why a feeder is not usable, go to the problem, refill, measure a missing body size | Camera on request; measuring a body size feeds / picks / returns one part |
| [2 Set pin 1 orientation](docs/FEATURES.md#set-pin-1-orientation) | Pin 1 in the feeder vs. pin 1 in CAD (KiCad board / Gerber / footprint library), feeder rotation; test placement on the PCB when in doubt | Feeder rotation on *Apply*; test placement after confirmation |
| [3 Measure board Z](docs/FEATURES.md#measure-board-z) | Board surface Z on the fiducials by gentle vacuum contact, tilt | **Moves** the nozzle down slowly |
| [4 Machine checklist before job](docs/FEATURES.md#machine-checklist-before-job) | One-click checklist of machine, feeders and job; *Pick safety*: body sizes and vacuum limits learned from the machine's own measurements | Homing if needed, lights |
| **2 Feeders >** | | |
| [Assign feeders to new board](docs/FEATURES.md#feeders-window) | Which already set-up feeder holds each part of a new board / panel (name matching), applied after your OK | Board file / feeder part on *Apply choices* |
| [Check pick locations](docs/FEATURES.md#feeders-window) | The job's feeders with the camera: pick pocket from the sprocket holes, *Apply offset*, offset by hand, Identify | Camera; pick location on *Apply offset* |
| [Options while feeding](docs/FEATURES.md#feeders-window) | Per feeder: centring while feeding and the pick vacuum check during the job (off unless ticked) | Pick location during the job, if ticked |
| [Unfeed and restore tapes](docs/FEATURES.md#feeders-window) | All Photon feeders: tape back under the cover before changing parts, forward again by the same distance; camera detect / verify | Feeder tapes; camera |
| [Update feeder firmware](docs/FEATURES.md#update-feeder-firmware) | Photon feeder firmware over the bus, feeders mounted | Feeder bus only |
| **3 After job >** | | |
| [Inspect placements](docs/FEATURES.md#inspect-placements) | Top camera over the placed parts: OK / CHECK / FAIL per part (terminations, body, golden samples), draw by hand when the detection was wrong, limits, CSV | Camera only |
| [Last placements](docs/FEATURES.md#last-placements) | Newest placements first, mark NOT placed, go to | Camera on *Go to* |
| [Learn pick offsets (lumen profile)](docs/FEATURES.md#learn-pick-offsets) | Systematic pick error per feeder from bottom vision | Feeder offset on *Apply* |
| **4 Machine setup >** | | |
| [Calibrate machine (V4.1 guide)](docs/FEATURES.md#calibrate-machine) | The Opulo V4.1 calibration guide automated with OpenPnP's own routines | **Moves**, picks the target, changes calibration |
| [Calibrate nozzle offsets](docs/FEATURES.md#calibrate-nozzle-offsets) | Target onto the visual home, OpenPnP's nozzle offset calibration, target back | **Moves and picks** the target |
| [Camera views](docs/FEATURES.md#camera-views) | Named camera settings (machine view, human view, marking views with the ring light), compare views side by side | No motion: camera settings, ring light |

Every window has a folding **▸ Help** at the top and a tooltip on every control and column (texts in `lib/lumen/helptext.py`).

## Added to OpenPnP itself (event hooks)

- [**Safe homing**](docs/FEATURES.md#safe-homing): *Home* first sends the nozzles to safe Z and checks the visual home is free (or asks you when not homed).
- [**Photon feeder addresses at enable**](docs/FEATURES.md#photon-feeder-addresses-at-enable): OpenPnP's own Photon bus search at every machine enable.
- [**Board positions live in the job**](docs/FEATURES.md#board-positions-live-in-the-job): offer to reopen the last job at start; warning for boards at X 0 / Y 0.
- [**Camera left in another view**](docs/FEATURES.md#camera-left-in-another-view): the machine view is put back at start.
- [**Scripting engines pooled while a job runs**](docs/FEATURES.md#scripting-engines-pooled-while-a-job-runs): fast hooks in the job, fresh code between runs.
- [**Job errors in words**](docs/FEATURES.md#job-errors-in-words): the cause of a job error and the fix (e.g. no loaded nozzle tip).
- [**While feeding / pick vacuum check**](docs/FEATURES.md#while-feeding-and-the-pick-vacuum-check): per-feeder checks during the job, off unless ticked.

Optional: the **placement journal** (`./install.sh --journal`) and the **lumen configuration profile** (`pnp-profile use lumen`, [details](docs/FEATURES.md#configuration-profiles-original-and-lumen)).

## Install / uninstall

```
./install.sh              # links: menu scripts, library, hooks Startup, Job.Error, Feeder.BeforeFeed, Nozzle.AfterPick (inert until ticked)
./install.sh --journal    # + placement journal hook (Events/Job.Placement.Complete.py)
./uninstall.sh            # removes exactly these links (settings/logs in ~/.openpnp2/lumen stay)
```

Then use *Scripts > Refresh Scripts* in OpenPnP, or restart it. The installer never replaces a file it did not create.

## Documentation

| Document | For |
|---|---|
| [docs/FEATURES.md](docs/FEATURES.md) | every tool and behaviour in detail: how it works, what it uses in OpenPnP, files written, status on the machine |
| [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md) | developers: architecture, coding rules, OpenPnP pitfalls, adding a tool or hook, tests, bench rules, branches |
| [docs/orientation-inputs.md](docs/orientation-inputs.md) | operators: which CAD files Set pin 1 orientation needs |
| [docs/test-placement.md](docs/test-placement.md) | operators: the test placement on the PCB |
| [docs/laser-z-proposal.md](docs/laser-z-proposal.md), [docs/z-measurement-options.md](docs/z-measurement-options.md) | proposal (not implemented): laser Z measurement |

## Tests

```
tests/run_all.sh photon-lumenpnp-v1.0.7.bin     # all suites; no machine needed
```

CPython unit tests, Jython suites against OpenPnP's classes and its simulated machine, a Photon bus simulator, an install test on a copy of the real configuration, and saved bench photos. What each suite checks and how to write one: [DEVELOPMENT.md > Tests](docs/DEVELOPMENT.md#tests).
