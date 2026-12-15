# Triple-screw pump

**[Open the interactive 3D demo](https://joeedh.github.io/screw-pump-claude-test/)**: spin it, cut it open, take it apart and download the print files.

[![Cutaway of the pump](renders/cutaway.png)](https://joeedh.github.io/screw-pump-claude-test/)

A 3D-printable pump built around steel shafts, bearings and O-rings. Designed by Claude: see [how it was built](docs/how-it-was-built.md).
One left-hand power screw drives two right-hand idlers. The threads trap liquid in closed pockets and carry them
along the axis, so flow is smooth and self-priming once wet. 39 mL per turn in theory.

**Status: checked in CAD, not yet printed or wet-tested.** Flow figures below are from a leakage model.

## What to expect
Net flow in L/min, model estimate, could be off by 30% or more:

| | rpm | 0.1 bar (1 m of water) | 0.25 bar | 0.5 bar | 1 bar |
|---|---|---|---|---|---|
| Water | 300 | 7 | 2.6 | 0 | 0 |
| Water | 600 | 19 | 14 | 9 | ~0 |
| 46 cSt oil | 100 | 3.5 | 2.9 | 1.9 | ~0 |
| 46 cSt oil | 300 | 11 | 11 | 10 | 8 |

- It is at its best with oil. Water leaks back through printed clearances, so it needs speed.
- The hand crank is for oil and for checking free rotation. It will not move water usefully.
- Limits: 0.5 bar continuous, 1 bar short peaks, 600 rpm. Above about 400 rpm on water, keep the suction lift short.

**Never run it against a closed outlet.** With oil a drill can push it to several bar and burst the print. Fit a relief
valve or a bypass tee in the discharge line and set the drill clutch low. Do not run it dry, do not reverse it under load,
and do not use it for drinking water, fuel or hot liquids.

## Buy
| Qty | Part |
|---|---|
| 1 | 10 mm ground steel rod, 300 mm (power shaft). Stainless if pumping water |
| 2 | 10 mm ground steel rod, 250 mm (idler shafts) |
| 6 | 6900-2RS bearing, 10x22x6 |
| 6 | 10 mm steel shaft collar, 20 OD x 10 wide (DIN 705) |
| 6 | O-ring 10x2, NBR (shaft seals) |
| 2 | O-ring 70x2 (end faces) |
| 2 | O-ring 16x2 (ports) |
| 6 | M5 threaded rod, 280 mm |
| 24 / 24 | M5 nuts / M5 washers, 10 OD |
| 4 | 4x16 steel dowel pin |
| 4 + 4 | M3 heat-set insert (4 mm hole, up to 6 long) + M3x10 cap screw (ports) |
| 6 + 6 | M3x6 grub screw + M3 hex nut (gears) |
| 2 + 2 | M3x8 grub screw + M3 hex nut (crank, optional) |
| 1 + 1 | M5x40 cap screw + M5 nut (crank knob, optional) |
| 4 | M5 screw for the feet |
| | Two-part epoxy, silicone grease (seals), lithium or PTFE grease (gears), 19 mm ID hose, 2 hose clamps |

## Print
All files are in `stl/`, already oriented. No supports. Bed 180 x 180, height 180 (the body is 174 tall).

| File | Qty | Notes |
|---|---|---|
| fit_coupon | 1 | **Print first**, see below |
| rotor_power, rotor_idler | 1, 2 | 0.16 mm layers, 5 walls, 30% infill, full cooling, brim, slow outer wall |
| body | 1 | 6 walls, 25% infill, brim. 6 walls are what make it watertight |
| end_plate | 2 | 6 walls, 40% infill |
| gear_power, gear_idler | 1, 2 | 0.16 mm, 100% infill |
| seal_follower, bearing_spacer | 6, 6 | 100% infill |
| port_fitting | 2 | 5 walls, 100% infill |
| gear_cover, far_cap | 1, 1 | 3 walls, 15% infill |
| crank_arm, crank_knob | 1, 1 | optional, 5 walls |

PETG for everything is a good default. ASA also works. PLA creeps under the clamp load. Set elephant-foot compensation, and
put the seam of the rotors in a groove, not on a crest.

**Fit coupon.** In order of size it holds: bearing pocket with O-ring gland, shaft bore, dowel hole, M5 hole, insert hole
and a piece of face groove (underside). You want: bearing pushes in by thumb, rod slides with no wobble, dowel taps in,
an O-ring in the gland grips the rod but still lets you turn it with two fingers. If not, change the matching
value under "fits" in `pump/params.py` and rebuild:

    python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
    .venv/bin/python pump/build.py && .venv/bin/python pump/verify.py
    blender --background --factory-startup --python pump/blender_scene.py   # optional

![Exploded view](renders/exploded.png)

## Assemble
1. **Rotors.** Scuff and degrease the rods. Dry-fit, then epoxy each rotor with **41 mm of rod showing at the far end** (all
   three the same). The bore is tight at both ends to centre the rod and has a glue gap in the middle. Wipe off squeeze-out. Roll the
   shaft on a flat surface before it cures to check it runs true.
2. **Dry spin.** Slide the three rotors into the body together, meshed: power in the middle, idlers outside. Turn by hand. Knock down any
   high spots with fine paper. Light marks are fine, hard spots are not.
3. **Inserts.** Heat-set four M3 inserts into the body top. Press the dowels into the body ends.
4. **Plates.** Grease the 70x2 O-rings and seat them in the plate grooves. The groove floor is a printed bridge and a little rough, so add a thin
   smear of silicone sealant there for oil or pressure. Fit plates with feet down, opposite the ports.
   Put the rods through, with washers and nuts on both plates, and tighten evenly in a cross pattern to snug (about 1 N.m).
5. **Seals and bearings**, at each of the six shaft ends, from outside: greased 10x2 O-ring, follower (flat side to the O-ring), bearing.
   Break the sharp shaft ends first so they do not cut the rings.
6. **Collars.** Spacer, then steel collar, on every shaft at **both** ends. Set them with a strip of paper as shim so the shaft has about 0.1 mm of end play.
   The far-end collars carry the pumping thrust, so tighten them hard on a small filed flat.
7. **Gears.** Put nuts and grub screws in the hubs. Slide all three gears on **together, already meshed** (the herringbone teeth do not allow
   one at a time), hubs outward. Leave a small gap to the collars and let the gears find their own level.
8. **Timing.** This is the step that matters. Tighten the power gear, and stop the power shaft from turning.
   - Leave a hex key standing in an idler's far-end collar as a pointer. Rock that idler until the screws touch each way. The total swing is about 3 degrees
     (2-3 mm at the end of a 50 mm key). Hold it in the middle.
   - Put that idler's gear in the middle of its own backlash and tighten one grub, then recheck. Repeat for the other idler.
   - Turn the pump ten full turns. The gears should have a little slack everywhere and you should never feel the screws touch.
   - Mark the shafts through the grub holes, file small flats, retighten both grubs with thread lock.
9. **Covers.** Pack the gears with grease, fit both covers over the rods, add the outer washers and nuts.
10. **Ports.** Fit the 16x2 O-rings and screw on both fittings **before** pushing on the hose. Gear end is suction, far end is discharge.

The crank swings lower than the feet, so mount the pump at the edge of a table to use it.

## First run
Fill through the discharge port so the screws are wet. Drive the gear-end shaft **clockwise as seen from behind the drill** (normal forward).
Start at 100 rpm for a few minutes with light oil or soapy water and an open outlet, then check for drips and rising temperature.
Light rubbing that fades is normal run-in. A 13 mm drill chuck or a 10 mm shaft coupler both fit.

Something wrong? See [docs/debugging.md](docs/debugging.md).

## Repository
| Path | What |
|---|---|
| `stl/` | Print files |
| `pump/` | Parametric source: `params.py` (dimensions and fits), `build.py`, `verify.py`, `blender_scene.py`, `export_web.py` |
| `screw_pump.blend` | Animated assembly. Select `PUMP` and drag `explode` |
| `viewer/` | The web demo (three.js). GitHub Actions rebuilds it on every push to `master` |
| `analysis/` | The study that picked the screw layout |
| `docs/` | [How it was built](docs/how-it-was-built.md), [design plan](docs/plan.md), [debugging notes](docs/debugging.md), last verification output |

To run the demo locally, after installing `requirements.txt` as above:

    .venv/bin/python pump/build.py && .venv/bin/python pump/export_web.py
    cd viewer && npm ci && npm run dev
