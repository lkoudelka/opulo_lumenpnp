# openpnp-lumen: LumenPnP tools inside OpenPnP

OpenPnP **scripts** (Jython 2.7, the interpreter bundled with OpenPnP 2.6), in the menu *Scripts > Lumen*. **OpenPnP itself and `machine.xml` are not modified**: the scripts use OpenPnP's public API, and feeder packets go through the existing `PhotonFeederData` actuator (`M485`), the same path OpenPnP's own Photon feeder support uses. Removing them (`./uninstall.sh`) restores the previous state exactly.

## Menu: Scripts > Lumen

| Tool | What it is for | Moves the machine? |
|---|---|---|
| [**Feeders**](docs/FEATURES.md#feeders) | Job feeders: camera check of the pick pocket (sprocket holes), *Apply offset*, offset by hand, Identify; options per feeder for the checks during the job; Unfeed / restore of all Photon feeders; Assign feeders of a new board to already set-up feeders | Camera; pick location / feeder part on your *Apply*; tape back / forward (Unfeed) |
| [**Placement Inspection**](docs/FEATURES.md#placement-inspection) | Top camera over the placed parts: OK / CHECK / FAIL per part (terminations, body, golden samples), draw by hand when the detection was wrong, limits, CSV | Camera only |
| [**Job Readiness**](docs/FEATURES.md#job-readiness) | What the open job needs: parts, quantities, feeders, why a feeder is not usable, go to the problem, refill, measure a missing body size | Camera on request; measure body size feeds / picks / returns one part |
| [**Preflight**](docs/FEATURES.md#preflight) | One-click checklist before a job; *Pick safety*: body sizes and vacuum limits learned from the machine's own measurements | Homing if needed, lights |
| [**Orientation Setup**](docs/FEATURES.md#orientation-setup) | Pin 1 in the feeder vs. pin 1 in CAD (KiCad board / Gerber / footprint library), feeder rotation; test placement on the PCB when in doubt | Feeder rotation on *Apply*; test placement after confirmation |
| [**Camera Views**](docs/FEATURES.md#camera-views) | Named camera settings (machine view, human view, marking views with the ring light), compare views side by side | No motion: camera settings, ring light |
| [**Feeder Firmware Update**](docs/FEATURES.md#feeder-firmware-update) | Photon feeder firmware over the bus, feeders mounted | Feeder bus only |
| [**Board Z Probe**](docs/FEATURES.md#board-z-probe) | Board surface Z on the fiducials by gentle vacuum contact, tilt | **Moves** the nozzle down slowly |
| [**Machine Calibration**](docs/FEATURES.md#machine-calibration) | The Opulo V4.1 calibration guide automated with OpenPnP's own routines | **Moves**, picks the target, changes calibration |
| [**Nozzle Offset Calibration**](docs/FEATURES.md#nozzle-offset-calibration) | Target onto the visual home, OpenPnP's nozzle offset calibration, target back | **Moves and picks** the target |
| [**Last Placements**](docs/FEATURES.md#last-placements) | Newest placements first, mark NOT placed, go to | Camera on *Go to* |
| [**Pick Offset Learning**](docs/FEATURES.md#pick-offset-learning) | Systematic pick error per feeder from bottom vision (lumen profile) | Feeder offset on *Apply* |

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
| [docs/orientation-inputs.md](docs/orientation-inputs.md) | operators: which CAD files Orientation Setup needs |
| [docs/test-placement.md](docs/test-placement.md) | operators: the test placement on the PCB |
| [docs/laser-z-proposal.md](docs/laser-z-proposal.md), [docs/z-measurement-options.md](docs/z-measurement-options.md) | proposal (not implemented): laser Z measurement |

## Tests

```
tests/run_all.sh photon-lumenpnp-v1.0.7.bin     # all suites; no machine needed
```

CPython unit tests, Jython suites against OpenPnP's classes and its simulated machine, a Photon bus simulator, an install test on a copy of the real configuration, and saved bench photos. What each suite checks and how to write one: [DEVELOPMENT.md > Tests](docs/DEVELOPMENT.md#tests).
