# OpenPnP features added by openpnp-lumen

Reference of everything openpnp-lumen adds to OpenPnP 2.6 on the LumenPnP V4.1: the tools in *Scripts > Lumen*, the behaviour added to OpenPnP itself through event hooks, the optional "lumen" configuration profile, and the files the tools write. For installing and an overview see the [README](../README.md); for working on the code see [DEVELOPMENT.md](DEVELOPMENT.md).

**How the features attach to OpenPnP.** Nothing in OpenPnP is modified and `machine.xml` is not changed by installing. The features are Jython 2.7 scripts that OpenPnP itself runs:

| Kind | Where OpenPnP runs it | Installed as |
|---|---|---|
| Menu tools | *Scripts > Lumen > ...*, on your click | link `~/.openpnp2/scripts/Lumen` -> `scripts/Lumen/` |
| Event hooks | OpenPnP's `Scripting.on(event)`: `Startup`, `Feeder.BeforeFeed`, `Nozzle.AfterPick`, `Job.Error`, optional `Job.Placement.Complete` | links in `~/.openpnp2/scripts/Events/` |
| Profile hooks | `Feeder.AfterFeed`, `Vision.PartAlignment.After` (lumen profile only) | written by `pnp-profile use lumen` |
| Shared library | imported by all of the above | link `~/.openpnp2/lumen/lib` -> `lib/` |

Machine changes happen only through OpenPnP's own objects and routines (feeders, nozzles, cameras, Issues & Solutions, job processor steps), and every change of configuration or position is confirmed by you first. Feeder packets use the same path as OpenPnP's Photon support (`PhotonFeederData` actuator, `M485`).

## Contents

1. [Overview](#overview)
2. [Menu tools](#menu-tools-scripts--lumen): [1 Prepare job](#1-prepare-job), [2 Feeders](#2-feeders), [3 After job](#3-after-job), [4 Machine setup](#4-machine-setup)
3. [Behaviour added to OpenPnP itself](#behaviour-added-to-openpnp-itself)
4. [Configuration profiles](#configuration-profiles-original-and-lumen)
5. [Files written](#files-written-openpnp2lumen)
6. [Verification status](#verification-status)
7. [Planned and not covered](#planned-and-not-covered)

## Overview

| Tool / behaviour | Moves the machine? | Status on the machine |
|---|---|---|
| [Check job parts and feeders](#check-job-parts-and-feeders) | LEDs (on request); top camera at safe Z on *Camera to ...* (homed machine only); feeder count / package body size only on your confirmation; Measure body size: feed, pick, bottom camera, part back into its feeder | *Measure body size* on the machine on 9 Dec (via Pick safety: SOT-23-5, 5 shots within 2 %) |
| [Set pin 1 orientation](#set-pin-1-orientation) | Feeder rotation on *Apply*; test placement: feed / pick / place / pick up / take back, each after confirmation | Test placement on the PCB on 25 Nov and 9 Dec (photo in *ring off*, marking readable, part returned) |
| [Measure board Z](#measure-board-z) | **Moves**: nozzle down slowly onto the fiducials | WBA panel on 6 Nov (4 fiducials, repeatable within one step) |
| [Machine checklist before job](#machine-checklist-before-job) | Homing (if enabled and needed), lights | Checklist on 6 Nov; Pick safety *Measure body size* on 9 Dec |
| [Feeders window](#feeders-window) | Camera only; LED blink on *Identify*; pick location on *Apply offset* / while feeding; board file / feeder part on *Apply choices* | *Check selected* / *Apply offset* / *Identify* / *Go to* on all 48 feeders (Nov) |
| [Update feeder firmware](#update-feeder-firmware) | Feeder bus only | Bus scan and firmware update through OpenPnP on 6 Nov |
| [Inspect placements](#inspect-placements) | Camera only | 7 runs of the GAN board on 26 Nov (the test set); *Limits...* and drawn sizes used on the machine on 14 Dec |
| [Last placements](#last-placements) | Camera move on *Go to* | Not recorded in the bench notes |
| [Learn pick offsets](#learn-pick-offsets) | Feeder offset on *Apply* | Needs the lumen profile, which is not switched on this machine: not yet on the machine |
| [Calibrate machine](#calibrate-machine) | **Moves**: homing, nozzles down slowly onto the fiducials, N1 over the bottom camera, **picks** the target; changes calibration settings | Not yet run on the real machine (simulated machine: all 15 steps) |
| [Calibrate nozzle offsets](#calibrate-nozzle-offsets) | **Moves and picks** the target; sets nozzle head offsets | On 6 Nov (offsets within 0.02 mm, target returned 0.08 mm from its spot) |
| [Camera views](#camera-views) | No motion: camera settings, the ring light (M150) for views with their own light; always back to the machine view | Views, *Compare views* and the ring-off marking view on 9 Dec; settings restored after a restart (25 Nov) |
| [Safe homing](#safe-homing) | Homing only after the guard | 25 Nov |
| [Photon feeder addresses at enable](#photon-feeder-addresses-at-enable) | No motion (bus only) | 9 Dec (48 feeders) |
| [Board positions live in the job](#board-positions-live-in-the-job) | No | in use |
| [Camera left in another view](#camera-left-in-another-view) | No | 25 Nov |
| [Scripting engines pooled while a job runs](#scripting-engines-pooled-while-a-job-runs) | No | in use (14 Dec: its settings write wiped feeder options - fixed) |
| [Job errors in words](#job-errors-in-words) | No | 26 Nov case reproduced in simulation |

**Help inside every tool:**

- **"▸ Help" at the top of each window** unfolds a short description: what the tool does, the steps, what moves the machine, and every option and column.
- **Tooltips:** every option, button and input field has one (one or two concrete sentences, with defaults and units); table column headers have tooltips too.
- **Source:** all texts are in `lib/lumen/helptext.py` (one place, easy to correct).
- **Test:** `tests/run_help_offline.sh` opens every tool and fails if any control or column has no description.

## Menu tools (Scripts > Lumen)

OpenPnP builds *Scripts > Lumen* from the folders and files in `scripts/Lumen/`: each folder is a submenu, each file an entry (shown with its `.py`), sorted by name, so the numbers set the order. Groups follow a working day: prepare the job, feeders, after the job, machine setup.

```
Scripts > Lumen >
  1 Prepare job >
      1 Check job parts and feeders.py
      2 Set pin 1 orientation.py
      3 Measure board Z.py
      4 Machine checklist before job.py
  2 Feeders >
      Assign feeders to new board.py
      Check pick locations.py
      Options while feeding.py
      Unfeed and restore tapes.py
      Update feeder firmware.py
  3 After job >
      Inspect placements.py
      Last placements.py
      Learn pick offsets (lumen profile).py
  4 Machine setup >
      Calibrate machine (V4.1 guide).py
      Calibrate nozzle offsets.py
      Camera views.py
```

Log files and settings keep the tools' earlier ids (`job-readiness-*`, `preflight-*`, `board-z-probe-*`, ...), so older logs and settings stay valid.

Each tool below: what it does, its menu entry and code, how it uses OpenPnP, what it writes, its status on the machine, then the details.

## 1 Prepare job

Before a job, in this order: what the job needs, pin 1, board height, the machine.

### Check job parts and feeders

View limited to the open job: only its parts and feeders, quantity / remaining, part height, and precisely why a feeder is not usable. Optional: job feeders shown on their LEDs (green = ready, red = issue, off = not used). *Camera to feeder* (or double-click a line) / *Camera to next placement*: the top camera goes over the selected part's feeder or its placements on the board (not yet placed first; each press: the next one; also with the job paused). *Go to problem* / *Next problem*: the OpenPnP tab or Lumen window where the problem is fixed, row selected. Tray / strip feeders show *[n of m left]*; too few parts for the job is an issue, *Refill / set count* sets the count and switches an emptied feeder on again. *Measure body size*: a package without body size (OpenPnP's size check would reject every part) is measured with the bottom camera, 5 shots of one picked part that then goes back into its feeder; applied only after you confirm. *Copy part ID* for the Feeders tab search. Details: [Check job parts and feeders](#check-job-parts-and-feeders-details).

- **Machine:** LEDs (on request); top camera at safe Z on *Camera to ...* (homed machine only); feeder count / package body size only on your confirmation; Measure body size: feed, pick, bottom camera, part back into its feeder
- **Study reference:** §5 of the automation study
- **Menu:** *Scripts > Lumen > 1 Prepare job > 1 Check job parts and feeders*
- **Code:** `scripts/Lumen/1 Prepare job/1 Check job parts and feeders.py`; `lib/lumen/` jobinfo.py, gotofix.py, sizemeasure.py, sizemeasureui.py
- **Uses in OpenPnP:** job / parts / feeders model; feeder LEDs over the Photon bus; OpenPnP tabs (Feeders / Packages / Parts) selected by *Go to problem* (the Feeders tab search field by reflection); bottom vision `ReferenceBottomVision.processPipelineAndGetResult` (private, by reflection) for *Measure body size*; package footprint body on your Yes
- **Writes (in `~/.openpnp2/lumen/`):** logs `job-readiness-*`, `size-measure/<package>-<time>/`
- **Status on the machine:** *Measure body size* on the machine on 9 Dec (via Pick safety: SOT-23-5, 5 shots within 2 %). *Go to problem*, *Refill / set count* and the pipeline hints: simulated machine only.

#### Check job parts and feeders details
- **Parts left:** tray (`ReferenceTrayFeeder`: columns × rows), rotated tray and strip feeders (max feed count) count their picks: left = capacity − feed count. Photon feeders report no count. A part whose enabled feeders hold fewer than its remaining placements is an issue.
- **Empty tray:** OpenPnP switches the feeder off ("disabled due to being empty") and the job stops with "No compatible, enabled feeder found". *Refill / set count* sets the feed count to capacity − parts now in it, and can switch the feeder on again (logged as "picked old -> new of cap"). Works with the job stopped or paused.
- **Package without body size** (only when the part's bottom vision checks the body size, or in the lumen profile): OpenPnP's size check rejects every part ("width too large: nominal 0.000"). *Measure body size*:
  - asks first, naming the feeder and the nozzle (empty, with a compatible tip loaded);
  - feeds and picks one part, shows it to the bottom camera at 0 / 90 / 180 / 270 / 0° with the part's own bottom-vision pipeline, which gives the rectangle OpenPnP's size check compares, then gives the part back with `Feeder.takeBackPart()`;
  - shows the 5 shots. Only when at least 4 good shots agree within 10 % is the median proposed, and it is applied to the package footprint body only after your Yes (`lib/lumen/sizemeasure.py`, windows in `lib/lumen/sizemeasureui.py`).
  - **No size from the shots: adjust the bottom-vision pipeline.** The window says why, from the shots and the pipeline's own stages (MaskCircle diameter in px and mm, Threshold value, pipeline parameters such as `pThreshold`): *nothing seen although the part is on the nozzle* (lower the threshold; a dark body shows only its pads / leads), *no rectangle found* (threshold, or the part is outside the mask), *the rectangle fills the mask circle* (it measured the background or nozzle tip: raise the threshold; this is also refused when all 5 shots agree), *the rectangle changes with the turn* (reflections, nozzle tip, only some leads). It names the bottom-vision settings used and where they come from (part, package or the machine default, shared by every package without its own), and where to change them: *Packages* tab > package > *Bottom Vision* tab > Pipeline *Edit*, after *Specialize for <package>* when the settings are shared. *Show shot images*: the pipeline's result of every shot (the rectangle drawn), also saved in `lumen/size-measure/<package>-<time>/`.
  - The same measurement, plus *Set size by hand...*, is in *Machine checklist before job > Pick safety*.
  - **Set pin 1 orientation** marks such parts *NO BODY SIZE*. *Start test placement* (with bottom vision alignment) then opens Pick safety on that package and asks to measure it or set it by hand. Before, the test stopped before the place with "width too large: nominal 0.000" (bench 2026-12-08: LED_0603_G, SOT-23-5, SGT65R65ALB).
- **Go to problem / Next problem >>** (`lib/lumen/gotofix.py`): the OpenPnP tab (Feeders / Packages / Parts) or the Lumen Feeders window (*Assign feeders to new board*) where the problem is fixed, with the row selected; for an empty feeder, the refill dialog; for a missing body size, the measurement. *Copy part ID*: tray feeders are all named `ReferenceTrayFeeder`, but the search field of the Feeders tab finds them by part id.
- **Camera to feeder / next placement** also work while the job is paused (OpenPnP allows jogging when paused).

### Set pin 1 orientation

For the job's parts where orientation matters, two squares: **PIN 1 of the part in the feeder** (as seen from above / in the top camera, which can be shown) and **PIN 1 in the CAD footprint at 0 deg**. Click the pin-1 corner (4 corners = the 4 possible rotations) in each and the rotation in the feeder is calculated; *Confirm*, or *Confirm and apply* to set the feeder rotation. Pin 1 in CAD is detected automatically from **one** of: the **KiCad `.kicad_pcb`**, the **top copper Gerber X2** (netlist attributes), or a footprint library, all via one *Load CAD data* button (file, folder or .zip), and still confirmed in the squares. **What to load, which Gerber, what is checked: [docs/orientation-inputs.md](orientation-inputs.md).** Parts whose CAD pin 1 cannot be detected show "NOT DETECTED" with the reason; *Detection report* lists every part. **With only a `.pos` file**, it is found by footprint name: footprint libraries (`.pretty`), the OpenPnP package footprint, or the **footprint table**, which every import and confirmation fills, so each footprint is confirmed once for all boards. The list shows per part/feeder: auto / confirmed, CORRECT / MISMATCH / to check. Per-type hints (electrolytic: pin 1 = plus, the stripe marks minus; diode: cathode bar; IC: dot or notch). **Still in doubt: *Test placement on the PCB*** places one part on its real pads (board without paste), you mark pin 1 in the photo (zoom in / out to the whole camera frame / pan like OpenPnP's camera view: wheel, drag, right click = fit), and the part is picked up again and recycled into its feeder (Photon: SkipNext; strip / tray: feed count - 1). Meant for bigger, polarised parts; rows marked 'not relevant' are skipped: [docs/test-placement.md](test-placement.md). A part whose package has no body size (while its bottom vision checks the size) is marked *NO BODY SIZE*; the test opens *Pick safety* on that package first (measure or set by hand).

- **Machine:** Feeder rotation on *Apply*; test placement: feed / pick / place / pick up / take back, each after confirmation
- **Study reference:** §2 of the automation study
- **Menu:** *Scripts > Lumen > 1 Prepare job > 2 Set pin 1 orientation*
- **Code:** `scripts/Lumen/1 Prepare job/2 Set pin 1 orientation.py`; `lib/lumen/` orientation.py, testplace.py, zoomview.py; desk check `tools/orientation_check.py`
- **Uses in OpenPnP:** job placements and packages; KiCad importer package names; feeder rotation on *Confirm and apply*; the test placement runs the job processor's steps (feed, pick, bottom vision, place) and `Feeder.takeBackPart()`
- **Writes (in `~/.openpnp2/lumen/`):** `orientation.json` (sources per board, footprint table, confirmations), `testplace/` (photos), logs `orientation-*`
- **Status on the machine:** Test placement on the PCB on 25 Nov and 9 Dec (photo in *ring off*, marking readable, part returned).

#### Orientation detection details
- **Verified import (`.kicad_pcb` or top copper Gerber):** a file is used for a placement only when it is proven to belong to the job. Nothing is guessed; every refusal says why (load dialog, list status `NOT VERIFIED ...` / `CAD pin 1 NOT DETECTED: ...`, *Detection report*, `orientation-check.sh`). Operator summary: [docs/orientation-inputs.md](orientation-inputs.md).

  | | `.kicad_pcb` | top copper Gerber (`F_Cu`, KiCad X2) |
  |---|---|---|
  | Needs | the board file | *Use extended X2 format* + *Include netlist attributes* (both on in your files). Silkscreen, paste and mask have no pin data and are refused. |
  | Pin 1 from | footprint-local pads (exact) | pads of the part on the board, turned back by the job's rotation |
  | Proof it is the same board as the job | per placement: same reference, footprint name, side, rotation (0.01°), position within 0.01 mm at one common origin offset | per placement: same reference, exactly one copy of the part at the position (one common origin offset), and every part of a footprint shows the same pad pattern (catches a single wrong rotation in the job) |
  | Whole file refused when | fewer than half of the placements are found (other design / revision) | same, or not KiCad top copper with pin attributes |
  | Panels with repeated references | matched by position | the copies are split only if all references give the same copy count AND the split is unchanged with twice the link distance (clear gap); else that reference is refused |

  - **Pin-1 corner rule:** pin 1 relative to the pads' bounding box, normalised per axis. At least 0.6 of the half size on both axes gives a corner. At least 0.6 on one axis and no more than 0.25 on the other gives an end (the corner clockwise of it). Anything in between, no pad "1"/"A1", or pin 1 in the centre is refused, and you set it in *Check*. Pin headers and connectors give the corner a person sees.
  - **Validated on real KiCad 9.0.0 files** (`~/claude/opulo/_testdata/wba65-panel`, outside the repo):
    - `.kicad_pcb`: 108/108 placements verified; a 180° rotation or a 0.02 mm shift of one placement is refused.
    - The 21-up panel Gerber splits into 21 copies of 37 references; only J1 is refused (copies 2.3 mm apart).
    - Gerber pin 1 = `.kicad_pcb` pin 1 for 35/35 parts, including the custom ST footprints.
    - The antenna (origin off its pads) is refused.
    - A `.pos` of another revision is refused by both files.
  - **Before the job, at the desk:** `~/claude/opulo/_tools/orientation-check.sh BOARD-top.pos --cad BOARD.kicad_pcb` (`--cad` also takes the top copper Gerber, a Gerber folder / .zip, a `.pretty`; `--lib DIR`; `--pcb` / `--gerber` still work). Exit 0 = every relevant part verified, 3 = all detected but some only by footprint name (confirm once), 1 = some NOT detected (reason per part), 2 = no usable input.
  - KiCad's library draws some packages rotated compared with datasheets (SOT-23: pins 1/2 on the left). That is why the helper always shows the CAD footprint.
  - A `.kicad_pcb` also fills the footprint table with all its footprints (exact footprint-local data, marked auto), even when the board is another revision. Gerber data is learned only where verified.
- **Position file only (`.pos`, also what assembly partners get with the BOM):**
  - The `.pos` file has no pad data, only footprint name + rotation, and the BOM / CPL add nothing about pin 1 (LCSC numbers point to EasyEDA footprints, whose 0° differs from KiCad's).
  - Pin 1 in the footprint's 0° frame is a property of the **footprint**, the same on every board, so it is looked up by the name OpenPnP's KiCad importer gives the package (= `Package` column). Order: confirmed footprint-table entry, OpenPnP package footprint (pads named, e.g. from *Import KiCad .kicad_mod*), footprint library, auto entry learned from an earlier board/Gerber.
  - Sources that disagree are shown in the list; a confirmed entry is never overwritten automatically.
  - Library dirs: added with *Load CAD data* (a `.pretty` folder or a folder of them), plus the KiCad stock library if installed (`/usr/share/kicad/footprints`, `KICADn_FOOTPRINT_DIR`). Checked: library pin 1 = placed footprint for all 84 uses on the Opulo boards.
  - Without pad data, R/C/L/fiducials are "not relevant" and U/Q/D/LED/CR/J "matter" by reference prefix.
- **Board binding:** a `.kicad_pcb` / Gerber is bound to the OpenPnP board it was imported for, so U1 of another board never takes its pin 1. Older global entries still apply.
- **Schematic:** a KiCad *schematic* (`.kicad_sch`) contains no pad geometry. Pin 1 position needs the board file or the copper Gerber.
- **Marks:** **4 corner marks**, one per possible rotation (0/90/180/270).
  - For 2-terminal polarized parts, pin 1 is an end. Click the corner on the clockwise side of that end (pin 1 left → top-left, bottom → bottom-left).
  - The feeder square draws the footprint's pads (light) as they would sit in the feeder for the chosen corner, to compare with the real part or the camera image.
  - 2-pin parts with R/C/L/FB designators are "not relevant", except electrolytic/tantalum footprints.
- **Overrides:** "Toggle orientation matters" overrides the classification.
- **Storage:** `~/.openpnp2/lumen/orientation.json` holds the sources per board, the footprint table, confirmations and applied rotations. Copy it to another machine to take the confirmed footprints along.
- **Machine checklist before job:** the `orientation` step warns about mismatches and unconfirmed parts; it is skipped if the helper was never used.
- **Test placement on the PCB** (rows you select, one window each; [docs/test-placement.md](test-placement.md)):
  - feed, pick, bottom vision and place exactly like the job (`ReferencePnpJobProcessor` steps, OpenPnP 2.6), on a board **without solder paste**; top-camera photo with the CAD pads at true scale;
  - the photo is the average of 6 camera frames (`testplace.capture_average`: less noise and MJPEG blocking); the square shows 2.2 x the body and is sized to the screen; *Photo view* (display only): *more contrast* (CLAHE on the lightness) or *marking (colour)* (red − blue, smoothed, stretched over the body: a laser-etched pin-1 dot that is invisible as taken shows bright; `testplace.marking_view`). The top camera is 1920 x 1080 MJPEG, its largest mode, about 94 px/mm;
  - you click pin 1 of the part (red dot) and, if CAD does not know it, of the board (green ring); a golden sample of the package presets the part mark when it clearly recognises the turn;
  - *Finish* picks the part up in the same grip (corrected by the body found in the photo) and recycles it with OpenPnP's `takeBackPart()`; a corrected feeder rotation is applied only afterwards, and the marks are stored as confirmed;
  - the Lumen pick vacuum hook and the while-feeding check are not used for test picks; the job's placed status is not touched.

### Measure board Z

Board surface Z on the job's board fiducials by gentle vacuum contact. Shows Z per fiducial, the mean and the tilt (warning above 0.2 mm); *Apply* sets the board location Z.

- **Machine:** **Moves**: nozzle down slowly onto the fiducials
- **Study reference:** §1 of the automation study
- **Menu:** *Scripts > Lumen > 1 Prepare job > 3 Measure board Z*
- **Code:** `scripts/Lumen/1 Prepare job/3 Measure board Z.py`; `lib/lumen/` zprobe.py
- **Uses in OpenPnP:** nozzle motion at reduced speed, the vacuum actuator (`read`), board location Z on *Apply*
- **Writes (in `~/.openpnp2/lumen/`):** `settings.json` (`probe_start_z`), logs `board-z-probe-*`
- **Status on the machine:** WBA panel on 6 Nov (4 fiducials, repeatable within one step).

#### Measure board Z details (vacuum contact, safety rules)
- **Principle:** with the vacuum on, the open nozzle reads about 233 (N045); when the tip touches a flat surface the opening closes and the level drops (about 223 when covered). The first step with a drop of more than 5 counts (or 6 × noise) is the surface.
- **Rules:**
  - The free-air level is read at **safe Z** (a baseline taken near the board was already "covered" on the bench and the nozzle was driven into the board; that version is gone).
  - The probe aborts if the start height is already covered.
  - 0.05 mm steps at 5 % speed; never more than 2 mm below the start.
  - Vacuum off and safe Z on every exit.
- **Start height:** board Z + 1.5 mm, or `probe_start_z` (default 6.0) while the board Z is 0.
- **Not for light objects:** the calibration target disc moves with the nozzle, so it is handled by OpenPnP's pick/place at the configured calibration Z instead.
- **Bench 2026-11-06 (WBA panel):** REF_1..4 at 4.45–4.50 / 4.25 / 4.10 / 4.40 → mean 4.31, tilt 0.35–0.40 mm, repeatable within one step.

### Machine checklist before job

One-click checklist from `~/.openpnp2/lumen/preflight.json`: machine enabled, job open, home (if needed), lights, nozzle tips, vacuum sensors, job readiness, job feeders answer on the bus (and minimum firmware). PASS / WARN / FAIL. **Pick safety...**: learns from the machine's own measurements and proposes, you tick: package body sizes from bottom vision (median of the good picks in OpenPnP's log, e.g. RES_0603 1.45 x 0.80 mm) plus OpenPnP's size check (BodySize, 40 %) so an empty nozzle fails bottom vision; vacuum part-on high limit between good picks and free air (*Measure free air*: pump and valve on, no motion); part-off check after place where empty and part-on build-ups are clearly apart (adds its probing time per placement, not ticked by default). A package with no body size and no good picks yet: *Measure body size...* (bottom camera, 5 shots, median, you confirm) or *Set size by hand...* (width x height in mm).

- **Machine:** Homing (if enabled and needed), lights
- **Study reference:** §4 of the automation study
- **Menu:** *Scripts > Lumen > 1 Prepare job > 4 Machine checklist before job*
- **Code:** `scripts/Lumen/1 Prepare job/4 Machine checklist before job.py`; `lib/lumen/` picksafety.py, picksafetyui.py, sizemeasure.py, sizemeasureui.py
- **Uses in OpenPnP:** machine / job state, homing, lights and vacuum actuators, nozzle tips, Photon bus; *Pick safety*: OpenPnP's log (bottom-vision results, vacuum reads), package body size and the bottom-vision size check, vacuum limits of the nozzle tips
- **Writes (in `~/.openpnp2/lumen/`):** `preflight.json` (the checklist), logs `preflight-*`
- **Status on the machine:** Checklist on 6 Nov; Pick safety *Measure body size* on 9 Dec. *Measure free air* with the pump and *Set size by hand*: not yet.

## 2 Feeders

The Feeders window (one entry per tab) and the feeder firmware.

### Feeders window

One window, four tabs, in this order; each tab is also its own menu entry in *Scripts > Lumen > 2 Feeders*.

- **Check pick locations**: the open job's feeders (untick the filter for every Photon feeder; the job's tray / strip feeders are listed too: camera and *Set offset by hand*, no automatic check) with references, how many are left and the job status; **Next >>** / *<< Previous* / double-click: the top camera goes to that feeder's pick location; *Identify* blinks its LED. Tick feeders and *Check selected*: pocket centre from the sprocket holes (any tape), part at pick (paper tape), *Apply offset*; a part at pick sets OpenPnP's `SkipNext`. When the pocket is NOT FOUND (or looks wrong): *Set offset by hand* opens the check photo (zoomable), you click the pocket centre, *Apply* moves the pick location there (any distance, after a confirmation); a pocket outside the photo is found with *Camera here* / *Camera to slot location* (new photo there); *Camera to feeder fiducial* looks at the round marks on the feeder nose (position from the Photon feeder CAD, ~13 mm past the pick location), finds the centre mark (only with its two side marks) and shows the pick location relative to it.
- **Options while feeding**: "While feeding" centring and pick vacuum check during the job (`Feeder.BeforeFeed`, `Nozzle.AfterPick`).
- **Assign feeders to new board**: which **already set-up feeder** holds each part, although the project names it differently. Reads kind, value (100n = 0.1uF, 4k7, 0R1), size (0402 / 1005Metric), voltage / dielectric / tolerance, LED colour, part number; per part the **matching feeders on top** (why, warnings), then all others. **You choose**, *Apply* after a confirmation: the job uses the feeder's part (board file saved), or the feeder gets the job's part. Choices are remembered for later projects. *Look at this feeder (camera)* shows a zoomable picture of the feeder's pick pocket next to the job part. Details: [matching rules](#assign-feeders-to-new-board-matching-rules).
- **Unfeed and restore tapes**: every Photon feeder on the bus driven back slowly (short steps, pauses) so the open parts go under the cover - before changing parts or taking feeders out - and forward again by the saved distance; camera to measure the distance and to check; details: [Unfeed and restore tapes](#unfeed-and-restore-tapes-details).

- **Machine:** Camera only; LED blink on *Identify*; pick location on *Apply offset* / while feeding; board file / feeder part on *Apply choices*
- **Study reference:** §2/§3/§5 of the automation study
- **Menu:** *Scripts > Lumen > 2 Feeders >* *Check pick locations*, *Options while feeding*, *Assign feeders to new board*, *Unfeed and restore tapes*: each opens the one Feeders window on that tab (or brings the open one to the front on it); also opened by *Check job parts and feeders > Go to problem*
- **Code:** `lib/lumen/feederswin.py` (the window), `scripts/Lumen/2 Feeders/` (one launcher per tab); `lib/lumen/` feedercheck.py, feedwatch.py, feederopts.py, tapevision.py, pickvac.py, unfeed.py, unfeedui.py, feederassign.py, partmatch.py
- **Uses in OpenPnP:** `PhotonFeeder` (pick location, `SkipNext` feed option, enabled flag, hardware id / slot address); Photon bus packets through the `PhotonFeederData` actuator (`M485`); event hooks `Feeder.BeforeFeed` and `Nozzle.AfterPick`; `Feeder.takeBackPart()`; board / panel files and feeder parts on *Apply choices*
- **Writes (in `~/.openpnp2/lumen/`):** `settings.json` (`feedwatch`, `pickvac`, `feeder_options`, `feeder_search_on_enable`, `part_check_job_only`), `unfeed.json`, `partmatch.json`, `feeder-check/`, logs `feeder-part-check-*`, `feeder-assistant-*`, `feedwatch-<date>`, `unfeed-*`
- **Status on the machine:** *Check selected* / *Apply offset* / *Identify* / *Go to* on all 48 feeders (Nov). "While feeding" ran in a real job on 14 Dec; the per-feeder options were being wiped by a settings bug (fixed 14 Dec, `run_settings_sim.sh`), to be re-checked. Pick vacuum check: not yet on the machine. Unfeed and restore tapes: run on 24 feeders on 15 Dec (15 mm in 1 mm steps): every feeder stopped after 0-9 mm with "could not reach" (firmware v1.0.7 tightens the cover film at short steps, see the details); a longer step is to be tested on one feeder. Bus scan, *Detect with camera* and the camera check afterwards worked. Check pick locations ran on the unfed tapes on 16 Dec and pick locations were corrected onto the parts: since then the check says *TAPE UNFED* / *TAPE BEHIND* and *Apply offset* skips unfed feeders.

#### Check pick locations and centring while feeding (tabs *Check pick locations*, *Options while feeding*; `Events/Feeder.BeforeFeed.py`)
- **Pocket centre from the sprocket holes**, using the EIA-481 tape geometry: holes 1.5 mm every 4 mm; pocket centre F from the hole line (3.5 / 5.5 / 7.5 / 11.5 mm for 8 / 12 / 16 / 24 mm tape, recognised automatically); 2.0 mm along the tape from a hole. Candidate pockets are spaced min(pitch, 4) mm, and the one nearest the current pick location is used.
  - It works on paper, clear and black tape, and for any part size.
  - Checked: it matches the directly detected pocket within 0.08 mm on 5 calibrated feeders.
- **Part at pick** is detected on paper tape only (bright band); on clear or black tape it shows "?".
- **Part already at pick** sets OpenPnP's feed option `SkipNext`, so the next feed is skipped (also in the menu Check).
- **Columns sort** by clicking the header. *Apply offset* moves the pick location onto the pocket centre (read back, max 2 mm).
- **Go to pick location / Identify (blink LED):** for the clicked row, the top camera moves over the feeder's pick location, or the feeder blinks its LED white 3 times (Photon `IDENTIFY_FEEDER` 0xC1 + UUID, every firmware, no motion).
- **Pick vacuum check** (`Events/Nozzle.AfterPick.py`, off by default):
  - Right after each pick the vacuum level is read with the part held. An edge pick seals worse, so the level is closer to free air.
  - Each feeder is compared with **its own typical good pick** (median of the last 10 good picks, after 3 learning picks).
  - A level more than the threshold above it is logged (`PICKVAC` in the feedwatch log). Then, depending on the **action**:
    - **log only**;
    - **re-centre at the next feed** (default): the next feed of that feeder runs the camera re-centring check (also for feeders not ticked "While feeding"; with confirmation if set);
    - **return to feeder, synchronise and pick again (recycle, nothing wasted):**
      1. OpenPnP's `Feeder.takeBackPart()` puts the part back into its pocket. For Photon: nozzle back to the pick location, place, part-off check, and the feeder is set to `SkipNext`.
      2. Re-centring is requested and the hook makes the pick fail on purpose.
      3. OpenPnP's job processor then "discards" an empty nozzle (does nothing), feeds again (the feed hook re-centres = synchronise; the Photon feed is skipped, the tape does not move) and picks **the same part** again at the corrected location.
      4. If the feeder cannot take the part back, or the put-back fails, the part is discarded (logged). Then the checkbox **"if the return fails: discard and feed the next part"** decides:
         - **off (default):** the next feed of that feeder is refused. OpenPnP makes its 1 + feed-retry-count attempts (all refused, no tape movement), then disables the feeder and stops the job with the Lumen message. The part may lie loose on the feeder: check it, re-enable the feeder, continue. The refusal covers exactly those attempts and expires after 60 s, so it never refuses a feed after you continue.
         - **on:** the next part is fed, re-centred and picked.
    - **discard, synchronise and pick again (part wasted):** the part goes to the discard location, OpenPnP feeds the next part, re-centres and picks.
  - "Return" and "discard" use OpenPnP's retry loop, so they need the **part's pick retry count ≥ 1**. With 0, OpenPnP would stop the job instead, so then only re-centring is done and the log says why.
  - *Pick retries for the job's parts...* sets the retry count to 2 for the open job's parts that have 0, after confirmation (`parts.xml` on save).
  - On/off, threshold, action and the return-fails choice can be set per feeder (see Options while feeding).
  - Thresholds are in vacuum counts per nozzle tip. Default about 30 % of the free-air / covered span measured on the bench: **N045 3** (233 / 223), **N08 7** (247 / 224), other tips 3.
  - The feed hook remembers which feeder supplied each nozzle; picks without a feed on that nozzle within 60 s (manual picks) are not judged.
  - Offline-tested through OpenPnP's `Scripting.on()`; **not yet on the machine**.
- **Options while feeding** (tab *Options while feeding*): feeders behave differently with different parts and tapes, so every option for the job can be set **per feeder**:
  - While feeding (on/off), Every N feeds, Confirm, Skip if part, Max mm, Vac check (on/off), Vac threshold (counts, any tip; "per tip" = the tip thresholds), Edge pick action, Return fails: feed next.
  - **Defaults** on top (*Save defaults*, `settings.json` → `feedwatch`, `pickvac`) are used by every feeder without its own value.
  - The table shows each feeder's effective values: **grey / italic = default**, black = the feeder's own value (`settings.json` → `feeder_options`, keyed by the feeder's hardware id). Edit a cell to set an own value. With several rows highlighted (Shift / Ctrl + click), the edit applies to all of them. *Reset highlighted to defaults* removes the own values; the While feeding tick stays.
  - Options follow the physical feeder (hardware id), not the slot or the part. After loading another reel, check that feeder's row.
  - The older single list `feedwatch.feeders` still works: a feeder in it counts as "While feeding" on until it gets an own value.
  - Code: `lib/lumen/feederopts.py` (pure Python; `tests/test_feederopts.py`).
- **While feeding:** tick the feeder's "While feeding" cell. The `Feeder.BeforeFeed` hook (linked by `install.sh`, inert for unticked feeders) then checks every N-th feed of that feeder, with that feeder's options.
  - It moves only the camera. It sets `SkipNext` if a part is at pick, and centres the pick location for offsets between 0.05 mm and the feeder's max (with a dialog Apply / Skip / Stop for this feeder if Confirm is set; Stop = the feeder's own While feeding off). Larger offsets are only logged.
  - Log: `~/.openpnp2/lumen/logs/feedwatch-<date>.log`. The hook never raises into the job.

#### Assign feeders to new board: matching rules
- **Reading a part name** (`lib/lumen/partmatch.py`, part id + name + package id, plus the job's references):
  - **Kind:** C, R, L, FB (ferrite; also `100R@100MHz`), LED, D, Y, other. Taken from the references (C12 → C; D1 with "LED" in the name → LED), else from the name (`C_`, `CAPC_0402`, `RES_`, `R0603`, `L_`, `COIL`, `FB_`, `LED`, `DIODE`, `Crystal`). A single letter counts only at the start of a name part, so `QFN6L_…` and `L7983` are not inductors.
  - **Size:** 01005 … 2818, also from `1005Metric` → 0402. A name that contradicts its package (named 1210, package 1206) gives "size unknown" plus a warning.
  - **Value:**
    - capacitors: 100n = 100nF = 0.1uF = 0.1µF, 4n7, 1n0;
    - resistors: 4k7 = 4.7k = 4K7, 7k5, 100R = 100 = 100Ω, 0R1 = 0.1R, 1M65, 10m = 10 mΩ;
    - inductors: 2.2_uH = 2u2, 2.5n.
  - **Ratings:** voltage (25V, 1kV; `10u25V` is split), tolerance, dielectric (C0G = NP0 = COG).
  - **Ignored when reading the value:** current (0A5, 5A), frequency, dimensions.
- **Proposals:**
  - **Passives** need the same kind, value and size; a different value or size is never proposed.
    - Score 85 base, +5 voltage ≥ needed, +4 same dielectric, +3 tolerance as good.
    - Lower voltage −30, other dielectric −15, worse tolerance −15, each with a warning. A needed voltage the feeder part does not state gives −10 and a warning.
    - A size missing from one name gives 50 and a warning. An unreadable value with the same kind and size gives 20, "check by hand".
  - **LEDs:** same colour (or the same part number). Never a colour versus no colour.
  - **Other parts:** the same part number gives 95, also with an order-code suffix (`STM32WBA65CI` ~ `STM32WBA65CIx`, ≥ 7 characters). Otherwise shared keywords give 40–90, "keywords only", plus a warning.
    - Package names (QFN, SOT, DFN …) never count as a part number or as the only common keyword.
  - **Never proposed:** fiducials.
  - **Remembered choices:** a confirmed choice (`~/.openpnp2/lumen/partmatch.json`) gives 99, "confirmed by you before".
- **Checked against the real configuration:** 98 feeder parts read correctly, including `CAPC_1206-10u25V`, `RES_0603-100R@100MHz, 0,5A` (ferrite), `RES_2818_Sense-10m` (10 mΩ). Of the 58 parts without a feeder, the proposals were sensible: `RES_0402-100` → `RES_0402-100R`, `CAPC_0805_4u7_16` → `CAPC_0805_4u7_25V`, and no fiducials.
- **Apply:**
  - The window shows every change with its warnings first.
  - *The job uses the feeder's part* (recommended): the board's / panel's placements take the feeder's part, so the tuned height, package, vision and nozzle tips are kept. The board / panel file is saved, and the file names are in the confirmation.
  - *The feeder gets the job's part*: changes the machine configuration (OpenPnP saves it).
  - An IC whose package name differs from the feeder part's warns "check the orientation (Set pin 1 orientation)".
  - *Pre-select strong matches* fills only proposals with score ≥ 85 that have no warning, no equal second, and no package-name difference on an IC. A disabled feeder is allowed and shown as a warning.

#### Unfeed and restore tapes details
- **Why:** changing the parts in feeders, or taking feeders out (a firmware change by hand before the bus-update firmware is on them): the parts lying open in the feeder window jump or fall out (bench 2026-12-08, slot 10: a 0402 askew across the window).
- **Unfeed** (Feeders > *Unfeed and restore tapes*, `lib/lumen/unfeed.py`, `unfeedui.py`): *Scan bus* (addresses 1..50 and the configured ones; UUID, firmware, saved state), tick, *Unfeed selected*: the tape goes BACK by the unfeed distance in steps (0.5 / **1** / 2 / 4 mm) with a pause (0.6 s): Photon `MOVE_FEED_BACKWARD` (0x05, tenths of a mm), then `MOVE_FEED_STATUS` (0x06) once the feeder listens again. The firmware (v1.0.7) drives every move at full power (it unspools the film, goes 1 mm further back, takes the film up, comes 1 mm forward); a short step never gets fast - that is the slowness available without a firmware change. All ticked feeders step together, or one at a time with the top camera over its window (watch OpenPnP's camera view).
- **Distance:** from the pick location back past the window edge where the cover starts. *Measure with camera...* on one paper-tape feeder: photo 5 mm behind the pick location (12 mm if needed), the brightness along the tape band finds the edge (rows darker than half the tape for 0.3 mm; a sprocket hole or a part is not an edge), proposed: edge + half the pocket pitch (min 1 mm) + 2 mm. Tried on the saved feeder-check photos: the window FRONT edge found at 3.85 mm (slot 13) and 2.46 mm (slot 10) as seen by eye; the back edge is more than 6 mm behind the pick location (outside those photos).
- **Saved:** after every confirmed step, per feeder UUID, in `lumen/unfeed.json` (distance, address, name, part, time, history) - so **Restore** works after OpenPnP was closed, after a firmware change and in another slot (found by UUID). Restore drives each feeder FORWARD by its saved distance in the same steps; *Restore* is for the same tape (a new tape: *Mark as ready*).
- **Safety:** a move command is never repeated (a lost reply could mean it moved): the feeder is UNCERTAIN, stopped, the step not counted; check with the camera, correct with *Back / Forward 0.5 mm*, then *Restore* or *Mark as ready*. A feeder that cannot move further ("could not reach") stops, the others go on. Unfed feeders are disabled in OpenPnP (tick box) and enabled again after the restore - only if their *Enabled* tick was on (read from the tick itself: PhotonFeeder's `isEnabled()` is the effective state, false while the slot address is unknown). *Stop* ends after the step in progress.
- **Bench 15 Dec, why the 1 mm steps failed:** firmware v1.0.7 `moveBackward(d)` unspools cover film for 30 ms per tenth of a mm, drives the tape back d + 1 mm (timeout 50 ms per tenth), takes the film slack up for a fixed 350 ms and drives 1 mm forward. At a 1 mm step it takes up longer (350 ms) than it unspools (300 ms): every step tightens the film until the tape cannot go back, and the feeder reports *could not reach* after the move ran. Such a step may have moved the tape part of the way, so the feeder is now marked UNCERTAIN (before: "move failed", as if it had not moved).
- **Detect with camera** (which feeders need the unfeed): for each feeder set up in OpenPnP (the ticked ones, or all scanned), two photos: the *Check selected* photo at the pick location and one 5 mm behind it, up to the cover edge (the window reaches further back than the first photo). Pockets with a part (paper tape analysis) -> the feeder is ticked for Unfeed; none -> unticked; clear / black tape or no tape found -> "cannot tell", ticked, look at the photos (`lumen/feeder-check`, `…-behind.png`). Tried on saved check photos: slots 13 and 32 "parts open in the window", slot 26 "no tape band found" (cannot tell). Feeders not set up in OpenPnP have no pick location: not looked at.
- **Camera check afterwards** (tick box): after an unfeed the same two photos must show no part open in the window - and "no part" counts only when each photo analysed at least 2 pockets (on an annotated saved photo the analysis found 2 of 5 pockets: a missed part must never confirm an unfeed; otherwise LOOK). After a restore: a part at the pick location with the pocket within 0.4 mm.
- **Not yet on the machine.** Firmware option for later (bus-update firmware): a slow backward move without the 1 mm overshoot (drive power limited) as a vendor command.

### Update feeder firmware

Update Photon feeder firmware over the bus, feeders mounted, OpenPnP connected. Pick the binary, scan the bus, tick feeders (all / some / outdated), update with progress, log and result per feeder.

- **Machine:** Feeder bus only
- **Study reference:** §7 of the automation study
- **Menu:** *Scripts > Lumen > 2 Feeders > Update feeder firmware*
- **Code:** `scripts/Lumen/2 Feeders/Update feeder firmware.py`; `lib/lumen/` photon.py, oppnp.py (`ActuatorTransport`)
- **Uses in OpenPnP:** Photon bus through the `PhotonFeederData` actuator (`M485`), job state guard
- **Writes (in `~/.openpnp2/lumen/`):** `settings.json` (`image_dir`, `last_image`, `scan_last`), logs `feeder-update-*`
- **Status on the machine:** Bus scan and firmware update through OpenPnP on 6 Nov.

#### Update feeder firmware details
- **Guards:**
  - The machine must be enabled.
  - No job may be running; if the job state cannot be read, you are asked.
  - The binary is checked: size ≤ 31,744 B, vectors, version and bus-update entry.
  - The confirmation lists every selected feeder.
- **Feeder states:**
  - Feeders without the bus loader (old firmware) are listed but cannot be ticked. They need the one-time dongle flash of the `*-factory.bin`.
  - A feeder that was interrupted (magenta LED) is listed as "in bus loader" and can be ticked to finish the update.
- **Cancel** skips the remaining feeders. A feeder that has already been erased is always completed.
- **Logs:** `~/.openpnp2/lumen/logs/feeder-update-*.log`, plus INFO lines in `OpenPnP.log`.

## 3 After job

Checking and learning from what was placed.

### Inspect placements

Top camera over the job's placed parts. Chip parts (R / C / L 0201..2512, size from the EIA code) by their two terminations along the expected axis, light ceramic bodies as the whole part, missing = solder mask between the pads; SMA/SMB/SMC diodes by their lead tabs; other parts by the dark body; golden samples (up to 6 per package, the best match counts) incl. 180° polarity check. Offset limits per part (along 15 % of the length, across 30 % of the width, min 0.15 mm). Images per run with the result drawn in + `<ref>.json`, CSV report. *Show image*: zoomed on the part, *<< Previous / Next >>* (arrow keys, "only not OK"), *Camera to part*, *Set as OK* (adds golden samples: learning) / *Set as NOT OK...*, **Draw where the part is** when the detection was wrong: verdict from the drawn box, case saved for learning (`inspection/learning/`), optional golden sample. Tuned on a test set of 7 bench runs: `tests/run_inspection_eval.sh` (95 % of present parts OK, missing and shifted parts all caught). *Limits...*: the offset (along / across in % of the part, minimum mm) and rotation limits between OK and CHECK, with the allowed values for 0402..SOT-223 shown live; saved (inspection/limits.json), applied at once to the shown results (drawn parts judged again, *Set as OK / NOT OK* kept). *Draw where the part is* can keep the drawn rectangle as the package's top-view size for the next inspections (*Drawn sizes...*), independent of the footprint body that bottom vision uses (diodes: the bottom camera sees only the contacts). Details: [Inspect placements](#inspect-placements-details).

- **Machine:** Camera only
- **Study reference:** §2 of the automation study
- **Menu:** *Scripts > Lumen > 3 After job > Inspect placements*
- **Code:** `scripts/Lumen/3 After job/Inspect placements.py`; `lib/lumen/` inspect.py, inspectview.py, zoomview.py
- **Uses in OpenPnP:** job, boards and placements (`Utils2D` for the location), top camera capture, OpenPnP's OpenCV
- **Writes (in `~/.openpnp2/lumen/`):** `inspection/<job>-<time>/` (`<ref>.png`, `<ref>-raw.png`, `<ref>.json`), `inspection/golden/`, `inspection/learning/`, `inspection/limits.json`, `inspection/sizes.json`, logs `placement-inspection-*`
- **Status on the machine:** 7 runs of the GAN board on 26 Nov (the test set); *Limits...* and drawn sizes used on the machine on 14 Dec. The red-channel "missing" rule of 14 Dec is checked on the saved photos of 3 runs, not yet in a new run.

#### Inspect placements details
- **Location:** board location + placement (`Utils2D`), camera view plane = board Z + part height.
- **Expected top-view size** (column *Body size from*), the first one known:
  1. a size you drew and kept (*Draw where the part is* > *keep the drawn size*; `inspection/sizes.json`, listed and forgotten in *Drawn sizes...*). Stored in footprint X / Y, used only by the inspection: the package footprint and bottom vision are not changed;
  2. chip parts R / C / L 0201 .. 2512: the EIA code (the bottom camera's body size is shorter);
  3. the package footprint body, else the footprint pads;
  4. the package name (`…_1005Metric`, `0402`; SOD-523 / 323 / 123 typical bodies).
- **Detection:**
  - chip parts: the two terminations along the expected axis (±12°) inside a corridor; a light ceramic body as bright as its tin is found as the whole part; missing = solder mask between the pads → FAIL;
  - SMA / SMB / SMC diodes: the two lead tabs with a black body between them;
  - other parts: the dark body of the expected size nearest the location (blue channel).
- **Golden samples** (`inspection/golden/`, up to 6 per package, the best match counts): rotated to the placement and matched (normalised correlation) in a ±0.6 mm window: score, offset, and whether the part matches better turned by 180° (polarity). *Make golden from selected*, *Set as OK* and *Draw where the part is* add samples.
- **Limits:** offset along the part 15 % of its length, across 30 % of its width, never below 0.15 mm; rotation 8° (nearly square parts 15°); golden score OK ≥ 0.70, FAIL < 0.45 (`lib/lumen/inspect.py` `LIMITS`). *Limits...* changes the offset and rotation limits: only values that differ from the defaults are stored, in `inspection/limits.json`. They are applied to the results already shown: detected and drawn positions are judged again; *Set as OK / NOT OK* stays.
- **Verdict:** OK / CHECK / FAIL is an aid, not a sign-off. Each run folder `inspection/<job>-<time>/` keeps `<ref>.png` (result drawn in), `<ref>-raw.png`, `<ref>.json` (what was used and found); *Export CSV* writes the report.
- **Learning:** *Draw where the part is* saves the case to `inspection/learning/<run>/` in the test-set format (`tests/inspection_dataset.py`), so the detection can be measured and tuned on it (`tests/run_inspection_eval.sh`).
- **Missing chip part (bench 14 Dec, learned from the operator's checks):** "bare pads" only when the grey test AND the red-channel test agree that solder mask lies between the ends. Grey alone gave 31 false "missing" on 10 / 14 Dec (black resistors where the mask over copper is as bright as the body; every one drawn by hand as OK, positions within 0.07 mm of the detection now). In red the blue mask is nearly black, a black body is not: (middle - darkest) / (brightest - darkest) bare pads 0.005..0.015, resistors >= 0.10, caps >= 0.32 over 272 saved parts. Photos without red information (26 Nov camera colour) use grey alone. A light 0402 cap whose body merges with its ends into one blob of the part's size on the axis is the whole part (were CHECK "terminations not found"). Replay of 3 runs (272 chip parts): FAIL 41 -> 3 (all really missing: R38, R2_3, 27 Nov R7), CHECK 28 -> 12, no verdict worse.
- **Status:** tuned on 7 bench runs of the GAN board (26 Nov: 155 present, 2 missing, 4 shifted placements). 95 % of present parts are OK (with learning), missing 2/2 and shifted 4/4 are caught, and no present part FAILs. *Limits...* and drawn sizes (27 Nov) are tested offline only.

### Last placements

Newest placements first (placement journal). *Mark selected / last NOT placed* (the next run places it again), *Go to* (top camera over the part).

- **Machine:** Camera move on *Go to*
- **Study reference:** §6 of the automation study
- **Menu:** *Scripts > Lumen > 3 After job > Last placements*
- **Code:** `scripts/Lumen/3 After job/Last placements.py`; `lib/lumen/` journal.py; hook `events/Job.Placement.Complete.py` (`./install.sh --journal`)
- **Uses in OpenPnP:** placement journal from the `Job.Placement.Complete` event, placed status of the job's placements, top camera *Go to*
- **Writes (in `~/.openpnp2/lumen/`):** `placement-journal.jsonl`, logs `last-placements-*`
- **Status on the machine:** Not recorded in the bench notes.

#### Placement journal
- It is an event hook, installed only with `--journal`.
- It writes `~/.openpnp2/lumen/placement-journal.jsonl`, one line per placement.
- It never raises into the job.
- Without it, *Last placements* lists the job's placed placements without order.

### Learn pick offsets

Per feeder: systematic pick error learned from the bottom-vision offsets, damped suggestion, *Apply* / *Undo* for Photon feeders, "made it worse" detection, orientation hint (vision corrects ~90°). Data is recorded in the lumen profile only.

- **Machine:** Feeder offset on *Apply*
- **Study reference:** §3, §2 of the automation study
- **Menu:** *Scripts > Lumen > 3 After job > Learn pick offsets (lumen profile)*
- **Code:** `scripts/Lumen/3 After job/Learn pick offsets (lumen profile).py`; `lib/lumen/` learning.py; hooks `events/lumen-profile/` (lumen profile only)
- **Uses in OpenPnP:** feeder and bottom-vision offsets recorded by the lumen profile's `Feeder.AfterFeed` and `Vision.PartAlignment.After` hooks; Photon feeder offset on *Apply* / *Undo*
- **Writes (in `~/.openpnp2/lumen/`):** learning records of the lumen profile, logs `pick-offset-learning-*`
- **Status on the machine:** Needs the lumen profile, which is not switched on this machine: not yet on the machine.

## 4 Machine setup

Occasional: calibration and camera settings.

### Calibrate machine

The **Opulo LumenPnP V4.1 calibration guide, automated**: all fundamental and optional Issues & Solutions steps in the guide's order (fiducials, nozzle offsets, bottom camera, precise offsets, camera settling, backlash X/Y, homing preparation), each done by **OpenPnP's own routine**. The tool positions camera / nozzles, measures the touching Z by vacuum contact, changes tips with you only if you choose to, carries the calibration target, checks every result, then homes, verifies and saves. Manual actions are shown with pictures. Details: [Calibrate machine](#calibrate-machine-details).

- **Machine:** **Moves**: homing, nozzles down slowly onto the fiducials, N1 over the bottom camera, **picks** the target; changes calibration settings
- **Menu:** *Scripts > Lumen > 4 Machine setup > Calibrate machine (V4.1 guide)*
- **Code:** `scripts/Lumen/4 Machine setup/Calibrate machine (V4.1 guide).py`; `lib/lumen/` machinecal.py, fwlimits.py, zprobe.py, homeguard.py
- **Uses in OpenPnP:** OpenPnP's Issues & Solutions (found by their exact texts, checked against the installed jar), homing, nozzle tip changes (`ManualLoadException`), calibration target pick / place, *File > Save Configuration* after your OK
- **Writes (in `~/.openpnp2/lumen/`):** `settings.json` (`machine_cal_*`, `target_park`), `calibration/machine-before-*.xml`, logs `machine-calibration-*`
- **Status on the machine:** Not yet run on the real machine (simulated machine: all 15 steps).

#### Calibrate machine details
- **Source:** the Opulo V4.1 guide, from https://docs.opulo.io/openpnp/v4-1/issues-solutions/fundamental/primary-cal-fid-pos/ to *Prepare for homing*. Each row in the window links its Opulo page (photos).
- **Steps** (`lib/lumen/machinecal.py`, one engine method per step; the status is kept between runs):

  | # | Step | Opulo | What the tool does instead of your hands | Your hands |
  |---|---|---|---|---|
  | 1 | Safety check, backup, homing | preflight | backup `~/.openpnp2/lumen/calibration/machine-before-*.xml`; nozzles to safe Z; camera checks the visual home is free of the target; homes if needed | not homed: confirm nozzles up / target parked (pictures) |
  | 2-3 | Primary / secondary fiducial | fundamental | camera over the stored fiducial, feature diameter from the known size, checked with OpenPnP's own detection (±30 %, near the centre), Accept | detection off: adjust the diameter while watching the camera view |
  | 4-6 | Nozzle N1 primary / secondary, N2 primary | fundamental | touching Z by **vacuum contact** (start stored Z + 1.5 mm, 0.05 mm steps, slow, max 2.5 mm), nozzle to that Z (last 0.5 mm slow), Accept (OpenPnP keeps good X/Y offsets and takes the Z); a Z change > 1 mm is asked | option *jog by hand*: you jog down until it touches (Opulo way) |
  | 7 | Bottom camera | fundamental | N1 **with the tip it has** (default; option *swap*: N08 first, as in the Opulo guide, by OpenPnP's manual tip change), over the bottom camera at the primary fiducial Z, choice **"use nozzle Z" (never auto focus)**, tip opening checked against the tip's vision diameter, Accept; then homing method ResetToFiducialLocation, homing fiducial = primary X/Y | only with *swap*: swap the tip (picture) |
  | 8 | Tips back | setup | loads the tips that were on the nozzles before (runout calibration if set); nothing to do without *swap* | only with *swap* |
  | 9 | Precise offsets N1 + N2 | fundamental (2 pages) | target from its park spot onto the primary fiducial, OpenPnP's precise routine per nozzle, target back and checked | only if the target is not at its park spot |
  | 10-11 | Camera settling top / bottom | fundamental | Accept if OpenPnP offers it (only for *FixedTime*), else nothing to do | — |
  | 12-13 | Backlash X / Y | optional | Accept (up to 15 min each); option to skip | — |
  | 14 | Prepare for homing | setup | homing method / fiducial, runout calibration *NozzleTipChange* for every tip with calibration enabled | — |
  | 15 | Home, verify, save | setup | safe Z, visual home free, homing, primary fiducial within 0.1 mm of the camera centre, before / after table, save after your OK | confirm saving |
- **Safety rules:** every move at safe Z; Z goes down only by the contact probe, to a measured contact (last 0.5 mm slow), over the bottom camera to the fiducial Z, or inside OpenPnP's routines; before **every** homing all nozzles go to safe Z and the camera checks the visual home for the target (not homed: you confirm with pictures); the target is never probed by vacuum (OpenPnP's calibration Z only) and never left on the visual home; *Cancel* stops with nothing else moving; afterwards all nozzles go to safe Z.
- **Why the issue texts:** the steps find OpenPnP's issues by their exact texts; checked against the installed OpenPnP jar's constant pool. A missing issue stops the step and lists the issues OpenPnP offers.
- **Pictures:** `lib/lumen/pictures/cal-*.png` (`tools/make_cal_pictures.py`; camera pictures from the bench, 2026-11-06).
- **Tests:** `tests/test_machinecal.py` (order, checks, probe window, OpenPnP texts), `tests/run_machinecal_sim.sh` (OpenPnP's simulated machine: all 15 steps, Accept/wait like OpenPnP, manual tip change via `ManualLoadException`, homing safety, motion limits, cancel, override), window + tooltips in `run_help_offline.sh`. **Not yet run on the real machine.**

### Calibrate nozzle offsets

Carries the calibration target from its park spot onto the visual home (OpenPnP pick/place), runs **OpenPnP's own** nozzle offset calibration for the ticked nozzles, carries the target back and checks it. GUI only.

- **Machine:** **Moves and picks** the target; sets nozzle head offsets
- **Menu:** *Scripts > Lumen > 4 Machine setup > Calibrate nozzle offsets*
- **Code:** `scripts/Lumen/4 Machine setup/Calibrate nozzle offsets.py`; `lib/lumen/` nozzlecal.py, fwlimits.py
- **Uses in OpenPnP:** `CalibrationSolutions.calibrateNozzleOffsets` (private, by reflection), calibration target pick / place, Marlin `M201` / `M203` turn limits during the run
- **Writes (in `~/.openpnp2/lumen/`):** `settings.json` (`target_park`), logs `nozzle-offset-calibration-*`
- **Status on the machine:** On 6 Nov (offsets within 0.02 mm, target returned 0.08 mm from its spot). The firmware turn limits (N1 turning as slowly as N2) are not yet verified.

#### Calibrate nozzle offsets details
- **Sequence:**
  1. Camera finds the target (head setting *calibration test object diameter*) at its park spot (saved in `settings.json` → `target_park`).
  2. OpenPnP pick/place moves it onto the *calibration primary fiducial* (visual home).
  3. `CalibrationSolutions.calibrateNozzleOffsets` (the Issues & Solutions routine) runs for each ticked nozzle.
  4. The target goes back, and the camera checks it.
- **Needs the GUI:** OpenPnP's vision centring draws into the camera view.
- **Never home while the target lies on the visual home:** visual homing then locks onto the target and the coordinates are off by about 2 mm (seen on the bench).
- **Bench 2026-11-06:** N1 offsets −0.019 / −0.012 mm, N2 −0.004 / +0.011 mm; the target was returned 0.08 mm from its park spot. *File > Save Configuration* keeps the offsets.
- **Speed 50 %, but N1 turned at full speed (bench 2026-12-08), configuration finding:** the speed is set to 50 % before the first move, and the G-code is the same for N1 and N2 (rotation F 9000–9631, M204 S125–146). The difference is the kind of move:
  - N1's turns were all combined with a 0.25 mm X/Y correction (`G1 X.. Y.. A67.5 F9000`);
  - most of N2's turns were pure rotations (`G1 B67.5 F9000`).
- The Lumen Marlin (Opulo `Lumen_REV4` configuration) defines A and B as rotary axes (`AXIS4_ROTATES`, `AXIS5_ROTATES`). Following RS274, Marlin then applies F to the X/Y distance only when X/Y also moves, so the 180° turn runs at the firmware's own limit.
- The V4.1 `machine.xml` has *Switch Linear ↔ Rotational* ticked on axes A and B (`invert-linear-rotational="true"`). OpenPnP therefore counts the degrees as millimetres when it computes F and the acceleration.
- **Fix (applied on this machine 2026-12-09, owner's request, OpenPnP closed):** untick it on A and B (`invert-linear-rotational="false"`; backup `_config-backups/machine.xml.2026-12-09-before-rotational-axes`). OpenPnP then uses the RS274 rule as Marlin does (`AxesLocation.getRS274NGCMetric`: F over the X/Y distance, the move time from all axes' limits), and every rotation follows the speed and acceleration limits, in jobs too. Pure rotations are unchanged.
- **Not enough on its own (bench 2026-12-09, after the restart):** N1's turn became `G1 X.. Y.. A67.5 F600` with `M204 S1`. OpenPnP never sends less than its minimum rate: 5 % of the slowest axis limit, rounded down to a power of ten (`AbstractDriver.getMinimumRate`, `NullMotionPlanner.getMinimumSpeed` = 0.05, fixed in 2.6): 200 mm/s × 0.05 = F600. 0.25 mm at 10 mm/s plans the 180° turn in 0.03 s, so Marlin still turns at its own A limits (`DEFAULT_MAX_FEEDRATE` 50000 deg/s, `DEFAULT_MAX_ACCELERATION` 3000 deg/s²).
- **Fix in the tools (`lib/lumen/fwlimits.py`, used by `oppnp.at_speed`, i.e. Calibrate nozzle offsets and Calibrate machine):** Marlin's per-axis limits apply to every move whatever F is. While the calibration runs, the tool reads `M201` / `M203` (Marlin reports them without parameters), lowers them for the nozzles' rotation axes to what OpenPnP plans for a pure turn at this speed (axis feed rate × speed, acceleration × speed²: 125 deg/s² at 50 %, as N2's pure turns), and sends the old values back afterwards, also when the calibration stops. Runtime values only (no `M500`); when the firmware does not report them nothing is changed and the log says so. Jobs are not affected.
- The tool shows a NOTE when a nozzle's rotation axis still has the box ticked (`oppnp.rotation_axes_linear_on_controller`), for other Lumen configurations; it changes nothing itself.
- To verify on the bench: the nozzle offset calibration at 50 %, where N1 should now turn as slowly as N2; the log shows `firmware turn limits for the calibration: M201 A125.00 B125.00 …` and `… back: M201 A3000.00 …`.

### Camera views

Named camera settings per camera: **machine view** (the camera as configured for vision, saved from the camera), **human view** (natural colours: device defaults, automatic white balance / exposure), candidate views for reading laser marking (more contrast, dimmed / red ring light, ring off for a side lamp), more under any name. *Apply view*, *Back to machine view*, *Test photo* (switch, photo, switch back), *Compare views...* (one photo per view, side by side, saved), *Save camera settings as...* (after tuning in OpenPnP's Device Settings), *Reset built-in views*, *Delete view*; which view the test-placement photo uses. Details: [Camera views](#camera-views-details).

- **Machine:** No motion: camera settings, the ring light (M150) for views with their own light; always back to the machine view
- **Menu:** *Scripts > Lumen > 4 Machine setup > Camera views*
- **Code:** `scripts/Lumen/4 Machine setup/Camera views.py`; `lib/lumen/` camviews.py, zoomview.py
- **Uses in OpenPnP:** `OpenPnpCaptureCamera` device settings (value + auto), `ReferenceCamera` software colour balance, the camera's light flags (*before capture*, *user action*), the light actuator's driver for `M150`; start-up check in `Events/Startup.py`
- **Writes (in `~/.openpnp2/lumen/`):** `camera-views.json`, `camera-views/compare-<time>/`, logs `camera-views-*`
- **Status on the machine:** Views, *Compare views* and the ring-off marking view on 9 Dec; settings restored after a restart (25 Nov).

#### Camera views details
- **Why:** the top camera is set up for machine vision (2026-11-26: white balance 6500 K manual, gamma 130, saturation 40, sharpness 0, back light compensation 0, exposure 100 manual). That suits fiducials and holes, but the marking on a chip is hard to read for a person (bench 2026-12-09).
- **A view** = the device settings of an `OpenPnpCaptureCamera` (value + auto for brightness, contrast, saturation, hue, gamma, gain, sharpness, back light compensation, white balance, exposure, focus, zoom, mains frequency; unsupported ones skipped, values clamped to the device range, auto flags set first) plus OpenPnP's software colour balance (`ReferenceCamera` red / green / blue balance and gamma). Stored per camera name in `lumen/camera-views.json`.
- **machine view:** saved from the camera the first time a view is used (only while the camera stream is open: before that OpenPnP 2.6 reports every device setting as unsupported, value 0). Every switch returns to it; *Save camera settings as...* "machine view" replaces it (asks).
- **human view:** built from the device defaults (v4l2, LumenPnP top camera: contrast 30, saturation 64, gamma 100, sharpness 3, back light 3) with white balance and exposure automatic; focus, zoom and mains frequency as in the machine view; software balance neutral. Tune: *Apply view*, change it in *Machine Setup > Cameras > Top > Device Settings* with a part under the camera, *Save camera settings as...* "human view", *Back to machine view*.
- **Bench 2026-12-09, first human view:** the photo did change (mean RGB 92 / 144 / 153 -> 165 / 188 / 202: brighter, less cyan), but the Q2 marking stayed faint. The marking is a laser etch on the mould compound: its contrast depends on the light direction more than on the camera (a matte etch scatters light, the body reflects the ring light straight back). Machine-vision practice reads laser marks with low-angle (dark-field) light or with the glare taken down.
- **Candidate views** (`camviews.PRESETS`, added once per camera; deleted ones stay deleted, *Reset built-in views* brings them back): *human: Opulo reference* (Opulo's documented top-camera values: brightness 0, contrast 30, gamma 100, sharpness 0, gain 0, WB 4000 K, exposure 100), *marking: darker + sharper* (exposure 55, contrast 48, gamma 90, sharpness 5), *marking: dim ring* (ring 80 / 255, auto exposure), *marking: red light* (red ring only, saturation 0), *marking: ring off (side lamp)* (ring off: light the part from the side with a lamp). Hypotheses, to be judged with *Compare views*. **Bench 2026-12-09: *ring off* read the marking best** (applied by hand, no side lamp): with the ring off, only room light reaches the part, at shallow angles - the etch scatters it, the body stays dark. Version 2 adds variations around it: *marking: ring off, more contrast*, *marking: ring off, grey*, *marking: ring glow* (ring at 15 / 255). An update adds only the candidates of the newer version (one deleted earlier stays deleted). Settling after a light change: 4 s (auto exposure from bright to dark). **Confirmed** by the test placement at 14:32:55 (camera left in *ring off*): the whole Q2 marking reads clearly (ST logo, G, e3, D8DR70I, GU 005 610, pin-1 dot); the ring-off variants were not better (you, 9 Dec). Test placement with the photo in *ring off*: OK on the machine, marking readable, camera back in the machine view and the ring white again afterwards (9 Dec 14:49).
- **Ring light in a view:** `M150 P<brightness> R U B` (Marlin NeoPixel; the LED actuator's own command is `M150 P255 R255 U255 B255` / `M150 P0`; without an `S` index it sets both rings) through the light actuator's driver, only with the machine enabled. While such a view is on, the camera's *light on before capture* and *on user action* are switched off, so OpenPnP does not turn the white light back on for the photo. Every other view puts those two back as saved and re-sends the actuator to the state OpenPnP believes it is in (undoes the direct `M150`).
- **Compare views:** one photo per selected view (1.5 s settling, 4 s after a light change), camera back in the view it had; a grid of the centre squares, click = whole photo; saved in `lumen/camera-views/compare-<time>/NN-<view>.png` with `views.txt` (settings per view).
- **Test placement:** the analysis photo (body search, golden sample, pick-back correction) is taken in the machine view, also when the camera was left in another view (switched for the photo and back); then the camera switches to the chosen view (*Test placement photo for you*, default human view), waits 1.5 s for exposure / white balance, takes the photo for you (6 frames averaged, saved as `…-human.png`), and puts the settings from before back, also on an error. *Photo view* starts on *your view (Camera views)*.
- **Safety:** `camera-views.json` marks the view a camera is in; *Close* offers to go back; the start-up check puts the machine view back. Vision expects the machine view, and *File > Save Configuration* saves what the camera has at that moment.

## Behaviour added to OpenPnP itself

These act inside OpenPnP's own controls and job, through the event hooks `Events/Startup.py`, `Events/Job.Error.py`, `Events/Feeder.BeforeFeed.py`, `Events/Nozzle.AfterPick.py` (and the opt-in `Events/Job.Placement.Complete.py`). Each part of `Startup.py` is installed separately and logs a WARN line instead of stopping OpenPnP if it cannot be installed. Remove a link (or `./uninstall.sh`) to go back to plain OpenPnP; `Startup` changes take effect at the next OpenPnP start.

### Safe homing

*Code:* `Events/Startup.py`, installed by `./install.sh`.
- OpenPnP's *Home* (Machine Controls button, *Machine > Home*, hotkey) sends G28 at once, also with a nozzle down. On the bench, N1 was left at Z 3.2 and Marlin stopped with "Homing Failed" and a kill.
- With the hook, *Home* first checks:
  - **homed** (heights known): every nozzle goes to safe Z, and the visual home is checked free of the calibration target. Then it homes. The log names any nozzle that was lowered.
  - **not homed** (heights unknown: power-up, after a kill or E-stop): a dialog with pictures asks you to confirm by eye that both nozzles are up and level and the target is parked.
- OpenPnP's button, menu item and hotkey keep their look and enabled state; only what a press does changes. `machine.xml` is not changed. Remove the `Events/Startup.py` link (or `./uninstall.sh`) to go back to plain *Home*. Takes effect at the next OpenPnP start.
- Why not in G-code: OpenPnP only fills home coordinates into the home command. A `G1 Z..` before `G28` is wrong after a controller reset, when Marlin takes the current position as 0.

### Photon feeder addresses at enable

*Code:* `Events/Startup.py`, `lib/lumen/feedersearch.py`.
- Each time the machine is enabled, OpenPnP's own bus search runs, the same as *Machines > Feeders > Photon global config > Search* (`PhotonFeeder.findAllFeeders`). On the bench it took about 3 s for 48 feeders. No motion.
- What OpenPnP's search does, and so this too: every slot address up to the configured maximum is asked for its feeder id. A known feeder gets its slot address, a feeder that does not answer loses it, and an unknown feeder id is added as a new Photon feeder.
- The OpenPnP log line `Lumen feeder-search` lists what changed: moved, not answering, new.
- Only on a machine with Photon feeders. Switch: tick box *search feeder addresses when the machine is enabled* in *Scripts > Lumen > 2 Feeders* (default on, `settings.json` → `feeder_search_on_enable`).

### Board positions live in the job

*Code:* `Events/Startup.py`, `lib/lumen/lastjob.py`.
- OpenPnP starts with an empty job. Adding the board file again (*Add Board*) creates a new board at X 0 / Y 0 / Z 0 / 0 deg. The position set before is in the saved `.job.xml`.
- At start-up, if the job is empty and the last job file (*File > Open Recent*) exists, a question offers to reopen it. *Yes* opens it as *File > Open Job* would.
- Machine checklist before job (*job open*) fails, and Check job parts and feeders shows a red line, when an enabled board is still at X 0 / Y 0.

### Camera left in another view

*Code:* `Events/Startup.py`, `lib/lumen/camviews.py`.

OpenPnP writes the camera settings into `machine.xml` on exit. If a camera was still in another view than its machine view (camera-views.json says so), the machine view is put back at the start, as soon as the camera stream is open (retried for up to a minute; a WARN line in the log says so).

### Scripting engines pooled while a job runs

*Code:* `Events/Startup.py`, `lib/lumen/enginepool.py`.
- Without pooling OpenPnP loads a new Python engine for every event script: ~0.6 s per Lumen hook call, ~1.9 s per part with the three job hooks (bench 2026-11-26). With pooling, changed Lumen code reaches the hooks only after a restart.
- So, when *Pool scripting engines?* is off in the configuration, a 1 s timer follows the job: **Running** (also Pausing / Stopping) -> pooled; **Paused / Stopped** -> not pooled and the pool emptied, the next run loads the current code. With the setting on, OpenPnP pools permanently and the automatic mode stays out of the way. A configuration saved during a job (pooling on) is put back at the next start. Machine checklist before job *script_engines* says which mode is active.

### Job errors in words

*Code:* `Events/Job.Error.py`, `lib/lumen/joberror.py`.
- OpenPnP reports only the low-level failure. Example (bench 2026-11-26): "Can't move y to -110.698mm, lower than soft limit". The cause was part C11 (package CAPC_2220), whose only compatible nozzle tip N24 was not loaded. The job tried an automatic tip change, and the changer location is not set on a Lumen.
- On a job error, a second message names the parts and references, the package, the tips needed and the fix (tick a loaded tip in *Packages > Nozzle Tips*, or load the tip by hand). It is shown once per distinct text, because OpenPnP repeats the error on every retry. Other soft-limit errors point to the board position and the pick location.
- Before the run: Check job parts and feeders and Machine checklist before job (*job readiness*) show the same nozzle-tip issue for every part still to place.

### While feeding and the pick vacuum check

Per-feeder checks inside the job (`Feeder.BeforeFeed`, `Nozzle.AfterPick`), set in *Feeders > Options while feeding*: see [Check pick locations and centring while feeding](#check-pick-locations-and-centring-while-feeding-tabs-check-pick-locations-options-while-feeding-eventsfeederbeforefeedpy). The hooks are inert for feeders without these options and never raise into the job, except the deliberate refusal of a feed after a failed return to the feeder.

## Configuration profiles: "original" and "lumen"

*Code:* `profile/pnp_profile.py`, spec `profile/lumen-profile.json`. **Not switched on this machine** (the original profile is active).

§1–§3 need configuration changes, so they live in a second profile you can switch to and back. Close OpenPnP first.

```
pnp-profile status
pnp-profile diff            # show what the switch would change, nothing written
pnp-profile use lumen
pnp-profile use original
```

| | original (Opulo V4.1, as delivered) | lumen |
|---|---|---|
| Nozzles N1/N2 | `ReferenceNozzle` | `ContactProbeNozzle`, VacuumSense with the existing VAC1/VAC2 sensors; feeder Z probed `AfterHoming`, unknown part heights probed `Once` (§1) |
| Bottom vision `BVS_Default` | size check `Disabled`, 300 % | size check `BodySize`, 25 %: catches 90° errors of non-square parts (§2) |
| Event hooks | none | `Feeder.AfterFeed` + `Vision.PartAlignment.After` record the feeder and vision offset of each pick for Learn pick offsets (§3, §2 hints) |
| Machine checklist before job `board_z` (§1) | skipped | contact-probes configured bare points on each board: Z, tilt |
| Check job parts and feeders | unknown height = issue; package without body size = issue when its bottom vision checks the body size | unknown height = probed; package without body size = issue (size check) |

What the switch changes is defined in `profile/lumen-profile.json`.

**How the switch behaves:**
- It is a minimal text edit of exactly these elements.
- **Switching back gives a `machine.xml` byte-identical to making the same changes in the original profile.** Calibration done in either profile is kept in both.
- Lumen tuning (probe depth, size tolerance, probed heights) is stored when you switch to original and restored on the next switch to lumen.
- Each switch backs up both files to `~/.openpnp2/lumen/profile-backups/`.
- It never replaces an event script it did not create.

**To set on day 1** (in the lumen profile, using OpenPnP's normal settings; they are kept across switches):
- probe start offset, depth, speed, sniffle step;
- the vacuum levels for VacuumSense;
- the size-check tolerance;
- board-Z probe points in `preflight.json`;
- the first learning correction, to confirm the correction direction: the residual must shrink, otherwise the dialog says "undo".

## Files written (`~/.openpnp2/lumen/`)

Everything the tools keep is in this folder; `./uninstall.sh` leaves it in place. Copy it with `machine.xml` when moving to another computer.

| Path | Written by | Content |
|---|---|---|
| `lib/` | install.sh | link to the code (`lib/` of this checkout) |
| `settings.json` | all tools and hooks (`oppnp.Settings`) | small settings: feeder options and defaults (`feeder_options`, `feedwatch`, `pickvac`), switches, last folders, calibration choices, `target_park`, `engine_pool_auto_on`. Every writer re-reads the file and changes only its own keys, under one lock |
| `preflight.json` | you (template on first run) | the Machine checklist before job checklist and board-Z probe points |
| `orientation.json` | Set pin 1 orientation | CAD sources per board, footprint table, confirmations, applied rotations |
| `partmatch.json` | Feeders > Assign feeders to new board | your confirmed part-to-feeder choices |
| `unfeed.json` | Feeders > Unfeed and restore tapes | per feeder UUID: distance unfed, address, name, part, time, history |
| `camera-views.json`, `camera-views/` | Camera views | views per camera, the view each camera is in, *Compare views* photos |
| `feeder-check/` | Feeders, Unfeed | check photos with the analysis drawn in |
| `inspection/` | Inspect placements | runs, golden samples, learning cases, limits, drawn sizes |
| `testplace/` | Set pin 1 orientation | test placement photos |
| `size-measure/` | Measure body size | shot images of failed / done measurements |
| `calibration/` | Calibrate machine | `machine.xml` backups before a calibration |
| `placement-journal.jsonl` | journal hook (`--journal`) | one JSON line per completed placement |
| `profile-backups/` | pnp-profile | both files before each profile switch |
| `logs/` | every tool and hook | `<tool>-<time>.log`, `feedwatch-<date>.log`, `feeder-update-*`; the same lines go to `OpenPnP.log` at INFO with the prefix `Lumen <tool>:` |

## Verification status

Status per tool is in each section above. The test suites run without a machine ([DEVELOPMENT.md](DEVELOPMENT.md#tests)); "on the machine" means run on the bench LumenPnP V4.1.

**Verified on the machine:**
- 6 Nov: bus scan and firmware update through OpenPnP; Machine checklist before job; feeder 50 setup; Feeder Part Check (now *Feeders > Check selected*) on 7 feeders; `Feeder.BeforeFeed` via `Scripting.on()`; Measure board Z; target carry and the OpenPnP nozzle calibration (GUI).
- Later bench runs: *Check selected* on all 48 feeders, *Apply offset* and check again (residual ≤ 0.06 mm); Identify and Go to (camera within 0.05 mm of the pick location).
- 25 Nov: safe homing; test placement on the PCB; camera settings restored after a restart.
- 26 Nov: Inspect placements on real placed parts (7 runs of the GAN board, the test set above).
- 9 Dec: Photon search at enable (48 feeders answer); Set pin 1 orientation test placement on parts without body size, opening Pick safety, *Measure body size* (SOT-23-5: 5 shots within 2 %, 2.66 x 2.26 mm) and the test placement afterwards (CORRECT, part returned).
- 14 Dec: "While feeding" in a real job (centring applied with the confirmation dialog); Inspect placements *Limits...* and drawn sizes; Unfeed and restore tapes bus scan.

**Not yet on the machine:** Calibrate machine; pick vacuum check; Pick safety proposals and *Measure free air* with the pump; Pick safety *Set size by hand*; the A / B rotation-axis fix in the nozzle offset calibration and in a job; the averaged test-placement photo and its *Photo view*; offset by hand on tray feeders; Check job parts and feeders *Go to problem*, *Refill / set count*; feeder fiducial detection; Unfeed and restore tapes and *Detect with camera*; the 14 Dec inspection rule in a new run; "While feeding" with the settings fix of 14 Dec.

## Planned and not covered

- **Laser Z measurement** without contact: board Z map, pick Z of every feeder, part presence on clear and black tape, placed part height. Proposal: a line laser + the existing top camera, ≈ €10–25, used as OpenPnP's Z probe through a `ScriptActuator`.
  - [docs/laser-z-proposal.md](laser-z-proposal.md): bill of materials, wiring to the AUX header, software, calibration, limits.
  - [docs/z-measurement-options.md](z-measurement-options.md): market check, needle tip vs switch probe vs laser.

| Study item | Status |
|---|---|
| §2 polarity (180°) by top-camera template match | Post-placement: Inspect placements golden sample (offline-tested). Before picking: not yet. |
| §3 layer B sprocket-hole vision for Photon feeders | Done as a script (*Feeders > Check selected* / "While feeding"), no Java change; Check verified on the machine, "While feeding" not yet run in a real job. |
| Part presence on clear / black tape | Not detected ("?"): only paper tape. |
