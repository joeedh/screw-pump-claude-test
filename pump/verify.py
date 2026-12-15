"""Check the generated solids. Exits with 1 if any check fails, which also stops the web deploy.

    1. print files are watertight and fit the bed
    2. no two parts of the assembly overlap
    3. the screws keep their clearance through a full turn, and have the right hand
    4. the timing gears mesh without binding
    5. the liquid chambers really are closed
    6. estimates of flow, shaft bending and thrust (a model, not a pass/fail check)

Run build.py first: section 1 reads stl/, the rest rebuilds the parts in memory.
"""

import glob
import os
import sys

import numpy as np
import shapely
import trimesh
from scipy import ndimage
from shapely.geometry import Point
from shapely.ops import unary_union

sys.path.insert(0, os.path.dirname(__file__))
import build as b  # noqa: E402
from params import *  # noqa: E402,F403

BED = 180  # mm, all three axes
STEEP = 56  # degrees from vertical; the screw flanks are about 51

failures = []


def check(ok, message):
    print(("PASS " if ok else "FAIL ") + message)
    if not ok:
        failures.append(message)


# ------------------------------------------------------------------------------------------


def check_print_files():
    print("== 1. printable files")
    for path in sorted(glob.glob(os.path.join(b.ROOT, "stl", "*.stl"))):
        mesh = trimesh.load(path)
        name = os.path.basename(path)[:-4]
        overhang = np.degrees(np.arcsin(np.clip(-mesh.face_normals[:, 2], 0, 1)))
        off_bed = mesh.triangles_center[:, 2] > 0.05
        steep = mesh.area_faces[off_bed & (overhang > STEEP)].sum()
        # The steep area is reported, not judged: what is left are short bridges.
        check(
            mesh.is_watertight and mesh.is_volume and (mesh.extents <= BED).all(),
            f"{name}: watertight, {mesh.extents.round(1)}; "
            f"down-facing area steeper than {STEEP} deg = {steep:.0f} mm2",
        )


def place(parts, part, matrix, spin=0.0):
    """A part in its assembled position, first turned about its own shaft by spin degrees."""
    return parts[part].rotate((0, 0, spin)).transform(np.asarray(matrix)[:3, :4])


def check_assembly(parts, assembly):
    print("== 2. static assembly: every pair")
    # O-rings are meant to be squeezed, so they overlap their grooves on purpose.
    placed = [(n, place(parts, p, m)) for n, p, m, _ in assembly if "oring" not in p]
    boxes = [np.array(solid.bounding_box()) for _, solid in placed]
    pairs, clashes = 0, []
    for i, (name_i, solid_i) in enumerate(placed):
        for j in range(i + 1, len(placed)):
            name_j, solid_j = placed[j]
            lo_i, hi_i, lo_j, hi_j = boxes[i][:3], boxes[i][3:], boxes[j][:3], boxes[j][3:]
            if (lo_i > hi_j - 1e-6).any() or (lo_j > hi_i - 1e-6).any():
                continue  # bounding boxes are apart
            pairs += 1
            volume = (solid_i ^ solid_j).volume()
            if volume > 0.05:
                clashes.append((name_i, name_j, round(volume, 2)))
    check(not clashes, f"{pairs} overlapping-box pairs, interferences: {clashes}")


def idler_play(power, idler, sign, dy=0.0):
    """Degrees an idler can turn before it touches the power screw, at the worst phase.

    dy shifts the idler sideways, to see what a misaligned print would leave.
    """
    worst = 9
    for q in np.linspace(0, np.pi, 60, endpoint=False):
        power_at, idler_at = b.section(q, power, idler)
        idler_at = b.stra(idler_at, 0, dy)
        free, touching = 0, 6
        for _ in range(12):  # bisect
            mid = (free + touching) / 2
            turned = b.srot(idler_at, sign * mid, origin=(C, dy))
            if power_at.intersection(turned).area > 1e-6:
                touching = mid
            else:
                free = mid
        worst = min(worst, free)
    return worst


def check_rotors(parts, at):
    print("== 3. rotors through half a turn (repeats after that)")
    screw_gaps, bore_gaps = [], []
    body = at("body", 0)
    for q in np.arange(0, 180, 7.5):
        power = at("rotor_power", q)
        idlers = at("rotor_idler_0", -q), at("rotor_idler_1", -q)
        screw_gaps += [power.min_gap(idler, 2) for idler in idlers]
        bore_gaps += [screw.min_gap(body, 2) for screw in (power, *idlers)]
    check(
        min(screw_gaps) > 0.15,
        f"power/idler true 3D gap {min(screw_gaps):.3f}..{max(screw_gaps):.3f} mm",
    )
    check(min(bore_gaps) > 0.17, f"rotor/bore gap {min(bore_gaps):.3f}..{max(bore_gaps):.3f} mm")

    # The gears must reach the end of their backlash well before the screws touch.
    profiles = b.profiles()
    play = idler_play(*profiles, 1), idler_play(*profiles, -1)
    play_offset = min(idler_play(*profiles, 1, 0.1), idler_play(*profiles, -1, 0.1))
    lash = np.degrees(BACKLASH / 2 / RP)
    check(
        min(play) > 1.5 * lash,
        f"idler free play +{play[0]:.2f}/-{play[1]:.2f} deg ({play_offset:.2f} with 0.1 mm side "
        f"offset); gears allow +-{lash:.2f}",
    )

    # Hand of the thread decides the flow direction. Compare slices 9 mm apart, the upper one
    # turned back by the twist a left-hand or a right-hand thread would have.
    def slice_at(z):
        loops = parts["rotor_power"].slice(z).to_polygons()
        return unary_union([shapely.Polygon(c) for c in loops if np.hypot(*c.T).max() > 10])

    low, high = slice_at(40), slice_at(49)
    twist = 360 * 9 / LEAD
    left = low.symmetric_difference(b.srot(high, twist, origin=(0, 0))).area
    right = low.symmetric_difference(b.srot(high, -twist, origin=(0, 0))).area
    check(
        left < 2 < right,
        f"power rotor is left-hand (mismatch {left:.2f} vs {right:.0f} mm2): clockwise seen from "
        "the gear end moves fluid gear end -> far end",
    )


def check_gears(at):
    print("== 4. timing gears through one tooth pitch")
    overlaps, gaps = [], []
    for q in np.arange(0, 360 / GZ, 1.5):
        power = at("gear_power", q)
        for name in ("gear_idler_0", "gear_idler_1"):
            idler = at(name, -q)
            overlaps.append((power ^ idler).volume())
            gaps.append(power.min_gap(idler, 2))
    check(max(overlaps) < 1e-3, f"overlap {max(overlaps):.4f} mm3, smallest gap {min(gaps):.3f} mm")


def check_chambers():
    """Fill the space between ideal screws with voxels and see which ones are connected.

    A 2D slice is not enough: a pair of screws can look sealed in every slice and still leak
    along the axis. See docs/debugging.md.
    """
    print(f"== 5. chamber sealing, ideal (zero-clearance) profile, {LR:.0f} mm rotor")
    power, idler = b.profiles(0, 0)
    h, dz = 0.3, 0.25  # voxel size; dz must stay small or thin walls are skipped
    x, y = np.meshgrid(
        np.arange(-C - RP - 1, C + RP + 1, h), np.arange(-R - 1, R + 1, h), indexing="ij"
    )
    in_bore = shapely.contains_xy(
        unary_union([Point(bx, by).buffer(r, 128) for bx, by, r in b.BORES]), x, y
    )

    # Build one screw length plus one repeat, then slide a screw-length window along it. That is
    # the same as turning the screws.
    n_rotor, n_phase = int(LR / dz), int(LEAD / 2 / dz)
    fluid = np.zeros(x.shape + (n_rotor + n_phase,), bool)
    for k in range(fluid.shape[2]):
        q = -2 * np.pi * k * dz / LEAD
        power_at, idler_right = b.section(q, power, idler, 1)
        _, idler_left = b.section(q, power, idler, -1)
        # Grown by one voxel, so that surfaces in contact count as sealed.
        screws = unary_union([power_at, idler_right, idler_left]).buffer(0.3)
        fluid[:, :, k] = in_bore & ~shapely.contains_xy(screws, x, y)

    leaks, seals, lengths = 0, [], []
    for start in range(0, n_phase, 12):
        labels, _ = ndimage.label(fluid[:, :, start : start + n_rotor])
        at_inlet = set(np.unique(labels[:, :, 0])) - {0}
        at_outlet = set(np.unique(labels[:, :, -1])) - {0}
        leaks += bool(at_inlet & at_outlet)
        closed = 0
        for i, where in enumerate(ndimage.find_objects(labels), start=1):
            if i in at_inlet or i in at_outlet:
                continue
            if (labels[where] == i).sum() * h * h * dz > 2000:  # ignore stray voxels
                closed += 1
                lengths.append((where[2].stop - where[2].start) * dz)
        seals.append(closed + 1)
    check(
        leaks == 0,
        f"through-leak at {leaks} of {len(seals)} phases; chamber length {np.mean(lengths):.1f} mm "
        f"= {np.mean(lengths) / LEAD:.2f} leads; seal lines in series min {min(seals)} "
        f"mean {np.mean(seals):.2f}",
    )


# ------------------------------------------------------------------------------------------


def flow_speed(dp, mu, rho, gap, length, turbulent):
    """Mean speed (m/s) through a thin slot, from friction along it plus the entry and exit loss."""
    u = 1e-4
    for _ in range(200):  # friction depends on speed, so iterate, averaging to keep it stable
        reynolds = max(rho * u * 2 * gap / mu, 1e-9)
        friction = 96 / reynolds
        if turbulent and reynolds > 2300:
            friction = max(friction, 0.316 / reynolds**0.25)
        u = 0.5 * u + 0.5 * np.sqrt(2 * dp / rho / (friction * length / (2 * gap) + 1.5))
    return u


def slip(dp, mu, rho, seals):
    """Leak-back in L/min at pressure dp (Pa), with viscosity mu (Pa.s) and density rho (kg/m3)."""
    dp_line = dp / seals  # the seal lines share the pressure
    total = 0

    # 1. Over the crests, between thread and bore. (radius, angle inside the bore, how many)
    for r, angle, count in ((R, 2 * np.pi - 4 * b.AL, 1), (RP, 2 * np.pi - 2 * b.BE, 2)):
        lead_angle = np.arctan(LEAD / (2 * np.pi * r))
        length = 2 * b.A_CREST * r * np.sin(lead_angle) / 1000  # across the crest
        width = r / np.cos(lead_angle) * angle * count / 1000  # along the thread
        gap = CREST_GAP / 1000
        total += width * flow_speed(dp_line, mu, rho, gap, length, True) * gap

    # 2. Between meshing screws: contact line length times gap, with 1.5 as an allowance.
    gap = 2 * FLANK_OFF / 1000
    depth = R + RP - C
    line = 2 * 2 * depth / np.sin(np.arctan(LEAD / (2 * np.pi * RP)))  # mm, both idlers
    width = line * 1e-3 * 1.5
    total += width * flow_speed(dp_line, mu, rho, gap, 2e-3, False) * gap
    return total * 60000


def estimate_performance():
    print("== 6. performance estimate (model, not a measurement)")
    # 1.19 leads is the chamber length from the finer-grid run in the design review. It is slightly
    # longer, so more cautious, than the length found in section 5.
    seals = (LR - 1.19 * LEAD) / (LEAD / 2) + 1
    power, idler = b.profiles(0, 0)
    bore = unary_union([Point(x, y).buffer(r, 128) for x, y, r in b.BORES])
    per_turn = (bore.area - power.area - 2 * idler.area) * LEAD  # mm3
    torque = per_turn * 1e-9 * 0.5e5 / 2 / np.pi
    print(f"  mean seal lines in series: {seals:.2f}")
    print(
        f"  displacement {per_turn / 1000:.1f} mL/rev; hydraulic torque {torque:.2f} N.m at 0.5 bar"
    )

    for fluid, mu, rho in (("water", 0.001, 1000), ("46 cSt oil", 0.04, 870)):
        for rpm in (100, 300, 600):
            flows = [
                f"{bar} bar {max(0, per_turn * rpm / 1e6 - slip(bar * 1e5, mu, rho, seals)):5.1f}"
                for bar in (0.1, 0.25, 0.5, 1)
            ]
            print(f"  {fluid:10s} {rpm} rpm: " + "  ".join(flows) + "   L/min")

    # Idler shafts as simply supported beams. 74 N per bar on a 100 mm screw is from the review.
    inertia = np.pi * D_SHAFT**4 / 64
    span = LB + 2 * (Z_BRG + BRG_W / 2)
    for bar in (0.5, 1):
        force = 74 * bar * LR / 100
        bend = 5 / 384 * force * span**3 / (200e3 * inertia)
        print(
            f"  idler side load ~{force:.0f} N at {bar} bar -> rod deflection {bend:.3f} mm "
            f"(span {span:.0f})"
        )
    thrust = bore.area * 0.05  # 0.5 bar = 0.05 N/mm2
    print(f"  total axial thrust at 0.5 bar ~{thrust:.0f} N over three shafts")


def main():
    printed, bought = b.all_parts()
    parts = {**printed, **bought}
    assembly = b.assembly()
    where = {name: (part, matrix) for name, part, matrix, _ in assembly}

    def at(name, degrees):
        part, matrix = where[name]
        return place(parts, part, matrix, degrees)

    check_print_files()
    check_assembly(parts, assembly)
    check_rotors(parts, at)
    check_gears(at)
    check_chambers()
    estimate_performance()

    print("\nRESULT:", f"{len(failures)} FAILED" if failures else "ALL CHECKS PASS")
    return bool(failures)


if __name__ == "__main__":
    sys.exit(main())
