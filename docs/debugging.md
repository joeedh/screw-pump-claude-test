# Debugging guide (running notes)

## Built pump
| Symptom | Likely cause | Fix |
|---|---|---|
| Hard spot once per turn | Rotor bent or off-centre on its rod | Find it by dry-spinning pairs; sand the crest, or reprint |
| Hard spot every few degrees | Gears too tight | Raise `BACKLASH` (0.30 -> 0.40), check axial alignment of the three gears |
| Clicking, then worse under load | Timing slipped, screws touching | Redo step 8 and file flats for the grub screws |
| Tight only when rods are tightened | Plate warped or dowels binding | Sand plate face flat; loosen, spin, retighten in a cross |
| No flow | Turning backwards, not primed, or too slow on water | Clockwise from behind the drill; fill through discharge; more rpm |
| Flow drops sharply with height | Leak-back | Normal on water. Reduce `CREST_GAP` to 0.15 if your printer allows |
| Drip at a shaft | Gland printed oversize, scratched rod | Measure gland, adjust `D_GLAND`, polish rod |
| Weeping through the body wall | Too few walls | 6+ walls, hotter nozzle, or thin epoxy coat inside a test piece |
| Air bubbles in discharge | Suction leak | Reseat suction O-ring, clamp hose |

## Design and code
- **A sealed-looking cross-section is not proof of sealing.** Two-rotor profiles have no gap in any 2D slice, yet chambers still join
  along the axis. Always label the 3D fluid volume (`verify.py` section 5, `analysis/profile_study.py`).
- When voxel labelling, axial step must be small (about 1 degree of twist); 3.75 degrees per slice jumps across real walls.
- In-plane flank clearance shrinks by about cos(51 deg) when measured square to the thread. 0.25 in-plane was only 0.14 real; `FLANK_OFF` was raised to 0.16.
- `manifold3d.CrossSection` has no fill-rule argument in current versions: outer loops must be CCW and holes CW (`orient` in `cs()`).
- To confirm that `verify.py` still catches errors, set `CREST_GAP = -0.05` and `BACKLASH = -0.2` in a scratch copy: sections 2, 3 and 4 must fail.
- `build/*.ply` are in assembly coordinates for Blender; `stl/*.stl` are turned for printing. Do not mix them.
