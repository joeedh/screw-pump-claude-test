"""Which screw layouts actually seal? The study that chose this pump's design.

    python analysis/profile_study.py CREST_RADIUS STARTS IDLERS
    python analysis/profile_study.py 19 2 2      the layout used: closed chambers
    python analysis/profile_study.py 19 2 1      one idler: one space runs end to end, so it leaks

It builds an ideal, zero-clearance power screw and idler(s), fills the space between them with
voxels and lists the connected spaces. A layout only works as a positive-displacement pump if no
space reaches from one end to the other. It also reports flank overhang, to judge printability.

Standalone on purpose: it keeps the dimensions it was run with, whatever params.py says now.
"""

import sys

import numpy as np
import shapely
from scipy import ndimage
from shapely.affinity import rotate, translate
from shapely.geometry import Point, Polygon
from shapely.ops import unary_union

CENTRES = 28.0  # centre distance
LEAD = 72.0
PITCH_R = CENTRES / 2
LENGTH = 2.4 * LEAD  # long enough to hold several whole chambers
CELL, SLICE = 0.25, 0.2  # voxel size across and along the axis. SLICE is one degree of twist
GROW = 0.3  # screws grown by this much, so that touching surfaces count as sealed


def trochoid(q, theta, steps=80):
    """Path of a crest corner at radius q, seen from the mating screw: (radius, angle)."""
    t = np.linspace(0, theta, steps)
    x = CENTRES * np.cos(t) - q * np.cos(2 * t)
    y = CENTRES * np.sin(t) - q * np.sin(2 * t)
    return np.hypot(x, y), np.abs(np.arctan2(y, x))


def outline(starts, r_crest, r_root, half_crest, half_root, flank_r, flank_a):
    """Closed screw outline. The flank is given from crest to root."""
    polar = []
    pitch = 2 * np.pi / starts
    for k in range(starts):
        centre = k * pitch
        polar += [(r_crest, centre + a) for a in np.linspace(-half_crest, half_crest, 80)]
        polar += list(zip(flank_r, centre + flank_a))[1:]
        polar += [(r_root, centre + a) for a in np.linspace(half_root, pitch - half_root, 80)][1:]
        polar += list(zip(flank_r[::-1], centre + pitch - flank_a[::-1]))[1:-1]
    r, a = np.array(polar).T
    return Polygon(np.c_[r * np.cos(a), r * np.sin(a)])


def max_overhang(radius, angle, lead):
    """Steepest flank angle from vertical, for a screw printed standing up."""
    x, y = radius * np.cos(angle), radius * np.sin(angle)
    dx, dy = np.gradient(x), np.gradient(y)
    twist = 2 * np.pi / lead
    # Surface normal = profile tangent x helix tangent.
    normal = np.stack([dy, -dx, dy * twist * y + dx * twist * x], 1)
    normal /= np.linalg.norm(normal, axis=1)[:, None]
    # The first two points are skipped: the numerical gradient is poor at the end of the curve.
    return np.degrees(np.arcsin(np.abs(normal[2:, 2]).max()))


def main(crest_r, starts, idlers):
    root_r = CENTRES - crest_r  # idler root

    # Angles of the triangle formed by both centres and the housing cusp.
    alpha = np.arccos((CENTRES**2 + crest_r**2 - PITCH_R**2) / (2 * CENTRES * crest_r))
    beta = np.arccos((CENTRES**2 + PITCH_R**2 - crest_r**2) / (2 * CENTRES * PITCH_R))
    lean = beta - alpha  # angle a flank covers from root to crest
    print(
        f"alpha {np.degrees(alpha):.2f}  beta {np.degrees(beta):.2f}  flank lean {np.degrees(lean):.2f} deg"
    )

    half_pitch = np.pi / starts
    half_crest = (2 * half_pitch - 2 * lean) / 4  # equal crests on both screws
    half_root = half_crest + lean
    power_r, power_a = trochoid(PITCH_R, beta)
    idler_r, idler_a = trochoid(crest_r, alpha)
    power = outline(
        starts, crest_r, PITCH_R, half_crest, half_root, power_r[::-1], half_root - power_a[::-1]
    )
    idler = outline(
        starts,
        PITCH_R,
        root_r,
        half_pitch - half_root,
        half_pitch - half_crest,
        idler_r[::-1],
        half_pitch - half_crest - idler_a[::-1],
    )
    print(
        f"valid outlines: {power.is_valid and idler.is_valid}  crest {np.degrees(2 * half_crest):.1f} deg"
    )

    def screws_at(q):
        """Power screw at angle q and the idler on its right, which turns the other way."""
        turned = rotate(idler, 180 + 180 / starts - np.degrees(q), origin=(0, 0))
        return rotate(power, np.degrees(q), origin=(0, 0)), translate(turned, CENTRES, 0)

    overlap = max(
        a.intersection(b).area for a, b in (screws_at(q) for q in np.linspace(0, np.pi, 90))
    )
    print(f"largest overlap while turning: {overlap:.1e} mm2")

    bores = [Point(0, 0).buffer(crest_r, 256), Point(CENTRES, 0).buffer(PITCH_R, 256)]
    if idlers == 2:
        bores.append(Point(-CENTRES, 0).buffer(PITCH_R, 256))
    bore = unary_union(bores)
    area = bore.area - power.area - idlers * idler.area
    print(f"liquid area {area:.0f} mm2, {area * LEAD / 1000:.1f} mL/rev")

    left = -crest_r - 1 if idlers == 1 else -CENTRES - PITCH_R - 1
    x, y = np.meshgrid(
        np.arange(left, CENTRES + PITCH_R + 1, CELL),
        np.arange(-crest_r - 1, crest_r + 1, CELL),
        indexing="ij",
    )
    in_bore = shapely.contains_xy(bore, x, y)
    liquid = np.zeros(x.shape + (int(LENGTH / SLICE),), bool)
    for k in range(liquid.shape[2]):
        a, b = screws_at(2 * np.pi * k * SLICE / LEAD)
        solid = a.union(b)
        if idlers == 2:
            solid = solid.union(rotate(b, 180, origin=(0, 0)))
        liquid[:, :, k] = in_bore & ~shapely.contains_xy(solid.buffer(GROW), x, y)

    print(f"\nconnected spaces in {LENGTH / LEAD:.1f} leads of screw:")
    labels, _ = ndimage.label(liquid)
    through = 0
    for i, where in enumerate(ndimage.find_objects(labels), start=1):
        cells = (labels[where] == i).sum()
        if cells <= 1500:
            continue  # stray voxels
        start, stop = where[2].start, where[2].stop
        ends = start == 0, stop == liquid.shape[2]
        kind = (
            "END TO END" if all(ends) else "cut off by the end" if any(ends) else "closed chamber"
        )
        through += all(ends)
        print(
            f"  {cells * CELL * CELL * SLICE / 1000:5.1f} mL  "
            f"{start * SLICE / LEAD:4.2f} to {stop * SLICE / LEAD:4.2f} leads  {kind}"
        )
    print(
        "LEAKS: a space runs the full length" if through else "SEALS: no space runs the full length"
    )

    print("\nsteepest flank overhang from vertical, degrees:")
    for lead in (60, 72, 80):
        print(
            f"  lead {lead}: power {max_overhang(power_r, -power_a, lead):.1f}, "
            f"idler {max_overhang(idler_r, idler_a, lead):.1f}"
        )


if __name__ == "__main__":
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    main(float(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3]))
