# Plan: 3D-printable triple-screw pump

## Goal
FDM-printable positive-displacement screw pump. Metal shafts, bearings, fasteners, O-rings,
epoxy and grease allowed. Support-free printing, bed <= 180x180x180. Target: water/oil transfer,
continuous <= 0.5 bar, 1 bar peak, 100-600 rpm, driven by drill, coupler or hand crank.

## Architecture
1 power rotor (2-start, left-hand) + 2 identical idlers (2-start, right-hand), in line at C=28 mm, ratio 1:1.
Why not twin-screw: `analysis/profile_study.py R starts idlers` voxel-labels the fluid volume. Every 2-rotor
variant tried has a leak path running the full length even at zero clearance. 2-start power + 2 idlers gives
discrete closed chambers, 1.14 leads long, one starting every half lead.

Transverse profile (pitch radius rp = 14):
- power: crest R=19, root = rp, flank = epicycloid traced by idler crest corner
- idler: crest = rp, root = C-R = 9, flank = epitrochoid traced by power crest corner
- crest arcs equal (79 deg). Lead 72 -> flank overhang <= 51 deg from vertical. 39.3 mL/rev theoretical.
Rotor length 100 (1.39 leads).

Clearance: each profile offset inward 0.125 (0.25 total in-plane) + 0.05 mm/side/rotor tangential thinning;
housing bores nominal radius +0.10 (0.225 radial running gap). Timing gears backlash 0.15 so screws never touch.

## Axes and axial stack
z along shafts. z=0 discharge face of body, body 0..124. Rotors z 12..112, 12 mm plenum each end.
Both ports on top (+y), 14 mm bore, at z=13 and z=111. Suction at gear end, discharge at far end.
Thrust (discharge->suction) goes rotor -> epoxy -> shaft -> steel collar at far end -> far 608 -> plate.

End plate (x2, same part, prismatic, 16 thick, printed pump-face down), from pump face outward:
face O-ring groove (70x2, 1.5 deep, 2.7 wide) around the bores; per shaft: 8.6 throat 0-3, O-ring gland
11.8 dia 3-5.8 (8x2 ring), pocket 22.15 dia 5.8-16 holding a printed follower (2.5 thick, traps the O-ring,
touches only the 608 outer ring) then the 608 (7 wide, ends 0.7 below the face). Foot integral, M5 holes.
Gear end outside plate: printed spacer on 608 inner ring -> herringbone gear (m1.4 z20, 14 wide) -> hub with
2x M3 grub screws in captive nuts (used to set rotor timing). Inside a gear cover (grease).
Far end: spacer -> 8 mm steel shaft collar (16x8), inside a far cap.

Clamping: 6x M5 threaded rods at (+-22,+-26), (+-52,0) through plate/body/plate, nuts on the plates, so the
gears can be timed with the cover off. Covers slide over the same rods with outer nuts.
Keeps the vertically printed body in compression. 2x 4x16 steel dowels per joint at (+-38,-21).

Port fitting (x2): flange + 19 mm hose barb, 16x2 O-ring, 2x M3 into heat-set inserts in the body top flat.
Rotors are epoxied to 8 mm h6 rods. Power shaft extends out of the gear cover. Optional printed hand crank.

## Implementation
- `pump/params.py`, `pump/build.py`: numpy + shapely + manifold3d -> STL per part in `stl/`, assembly JSON.
- `pump/verify.py`: watertight; rotor/rotor and rotor/bore gap through a full turn; gear mesh check;
  pairwise assembly interference; chamber closure; overhang; bed size; slip/torque estimate.
- `pump/blender_scene.py`: headless Blender -> `screw_pump.blend`, animated, renders (assembled, cutaway, exploded).
- Docs: `docs/build-guide.md` (BOM, printing, assembly, timing, limits), `docs/debugging.md`.

## Revision 2 (after independent review; supersedes the numbers above)
- Rotor 144 (2 leads), body 174, plenum 15: mean seal lines in series 1.4 -> 2.6. A chamber is ~1.19 leads long.
- Shafts 10 mm with 6900-2RS (10x22x6): the longer span bends 2.3x more, 10 mm rod is 2.4x stiffer. O-rings 10x2.
- Crest gap is its own parameter (0.20). Profile offset applies to flanks and roots only.
- Gear backlash 0.30, helix 20 deg. Rotor play is about +-1.5 deg, gears use less than half of it.
- Steel collars on all three shafts at BOTH ends take all thrust; gears only hold timing and float axially until clamped.
- Rotor bore has locating lands at both ends with an epoxy relief between; ends chamfered for elephant foot.
- Port roof truncated inside the O-ring; barb has a neck to clear the M3 heads; insert x = 14.75.
- Added a fit-test coupon. Guide must cover: timing by rocking, no deadheading, no reversing under load,
  separate water and oil ratings, stainless rods for water.
