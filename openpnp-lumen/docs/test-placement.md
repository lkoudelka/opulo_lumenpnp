# Test placement: settle an orientation doubt on the real board

*Set pin 1 orientation > select the row(s) > Test placement on the PCB...*

When you are not sure whether a part will be placed the right way round, for example:
- a custom footprint;
- a pin-1 mark that is hard to see in the tape;
- a CAD pin 1 detected only by footprint name.

Place **one** part on its real pads, look at the photo, and get the part back into its feeder.

It is meant mainly for the **bigger, polarised parts**, where the orientation matters and a wasted part costs something: ICs, diodes, LEDs, electrolytic capacitors.
- Rows marked *orientation not relevant* (for example R / C / L) are skipped, with a note. If the orientation does matter, use *Toggle 'orientation matters'* first.
- The photo comes from the top camera, whose short side is about 11.9 mm on the LumenPnP. A part about that size or bigger gets a warning that pin 1 may be outside the photo: check it in OpenPnP's camera view.

## What happens

| Step | Machine | Notes |
|---|---|---|
| Start | feed 1 part, pick, bottom vision (optional, as in the job), place on the chosen placement, top-camera photo | asks first; the job must be stopped and the machine homed; no automatic nozzle tip change |
| You decide | none | the part lies on the board while you look; *Retake photo* moves the camera only |
| Finish | pick the part up from the board, give it back to the feeder (or discard / leave it, as chosen) | a corrected feeder rotation is set **after** the part is back, if you agree |

**Nozzle tip calibration:** at the first trial with a nozzle / tip after OpenPnP started, OpenPnP's own nozzle tip calibration (runout and rotation offset, over the bottom camera) runs for that nozzle, also N2, even if an older result is stored. Later trials in the same session use it. If calibration is switched off for the tip, the photo panel says so in red.

**Package without body size:** if the part's bottom vision checks the size, OpenPnP stops the test before the place with "width too large: nominal 0.000". The list marks such a part *NO BODY SIZE*. *Start* then opens *Machine checklist before job > Pick safety* on that package: measure it with the bottom camera (one part, 5 shots, median, you confirm), or set it by hand from the datasheet. Then start again. Without *Bottom vision alignment* the size is not needed.

**The board must have no solder paste on these pads** (a bare or test board). The tool refuses to start until you tick that.

## The photo

- **Taken as** the average of 6 camera frames: less sensor noise and JPEG blocking, so faint marks stay visible. The top camera runs at 1920 x 1080 (its largest mode, about 94 pixels per mm).
- **Shown** with the part filling about half of the square (2.2 x the body). The square is as large as the screen allows, and enlarging the window enlarges it. Wheel = zoom (in to the camera pixels, out to the whole frame), drag = pan, right click = fit.
- **Human view:** after the analysis photo, the camera switches to its *human view* (natural colours; *Scripts > Lumen > 4 Machine setup > Camera views*), waits 1.5 s, takes a second photo for you (`…-human.png`) and goes straight back to its settings from before. The analysis always uses the machine-view photo (the camera is switched to the machine view for it if it was left in another view). Best for reading the marking (bench 2026-12-09): *marking: ring off (side lamp)*, even without a lamp.
- **Photo view:** *your view (Camera views)* (the photo taken in the view chosen under *Test placement photo for you*; the default when there is one), *machine view (as taken)*, and computed from the machine photo (display only):
  - *more contrast*: local brightness contrast;
  - *marking (colour)*: red minus blue, smoothed by about 0.05 mm and stretched over the body. Under the Lumen's light a laser-etched pin-1 dot, logo or text looks warmer than the mould compound but hardly brighter, so it is nearly invisible as taken and shows bright here (bench 2026-12-09, SGT65R65ALB: the dot is +14 in red, +1 in blue).
- A mark that shows in no view is not visible to the camera under its light: check the part by eye.

- **Red dot:** pin 1 of the **part**, which you click. It is preset only when a golden sample of the package clearly recognises the turn (make one in Inspect placements, or tick *Save as golden sample* after a correct test).
- **Green ring:** pin 1 of the **board**. It is preset from CAD (pin 1 at the placement rotation). If you see from the silkscreen dot or the pad-1 shape that CAD is wrong, switch the click mode and move it. Without CAD data, click it yourself.
- **Light pads:** the CAD pads at the placement rotation, true scale; red = pad 1.
- **Same corner** → CORRECT. **Different corner** → the part is turned by 90 / 180 / 270 deg, and the window shows the feeder rotation that would have been right.

The result is stored in `~/.openpnp2/lumen/orientation.json` as confirmed marks, the same as a confirmation in *Check*. The list then shows CORRECT or MISMATCH, and every test is recorded under the part's `tests`. Photos are saved to `~/.openpnp2/lumen/testplace/`.

## Recycling: nothing wasted

The pick-up from the board uses the nozzle position of the place. It is corrected by where the camera found the body: up to 0.4 mm and 10 deg, turning about the part centre. The part therefore sits on the nozzle as it did when it was picked from the feeder. The part then goes back through OpenPnP's own `Feeder.takeBackPart()`:

| Feeder | What happens |
|---|---|
| Photon, push-pull | back into its pocket; the **next feed is skipped** (SkipNext): the tape does not move, and the job picks this same part |
| Strip, tray, rotated tray, blinds | back into its pocket; **feed count - 1** |
| Auto feeder | only with "recycle support" on |
| Feeders that cannot take it back | **discarded** at the discard location, and the window says so |

Failures are reported with where the part is:
- not picked up from the board: it is still there, remove it by hand;
- take-back failed after the part was put down: check the pocket and the nozzle tip before the next feed.

If you close the window while the part is on the board, it asks: return it now, or leave it there.

## What it does not do

- It does not run the Lumen while-feeding camera check or the pick vacuum check. Those belong to job feeds, and the test clears the pick vacuum hook's feed record so the test picks are not judged.
- It does not change the job's placed status, or any file except `orientation.json`, the photos, and, only on your Yes, the feeder rotation.
- Bottom side boards are not supported.
