"""Generate every printed part and the description of how the pump goes together.

Writes
    stl/*.stl             printed parts, turned and centred for the print bed
    build/*.ply           all parts, printed and bought, in assembly coordinates
    build/assembly.json   where each part goes, how it spins and how it explodes

2D outlines are made with shapely, then extruded and combined with manifold3d, whose results are
always closed solids. See params.py for the coordinate system.
"""

import json
import os
import sys

import numpy as np
import trimesh
from manifold3d import CrossSection, Manifold
from shapely.affinity import rotate as srot
from shapely.affinity import translate as stra
from shapely.geometry import Point, Polygon, box
from shapely.geometry.polygon import orient
from shapely.ops import unary_union

sys.path.insert(0, os.path.dirname(__file__))
from params import *  # noqa: E402,F403  every name in params.py is a dimension

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

SEG = 96  # facets in a full circle
EPS = 0.01  # cutters overshoot by this much, so no two faces ever coincide


# ------------------------------------------------------------------------------------------
# Geometry helpers
# ------------------------------------------------------------------------------------------


def cs(poly):
    """Convert a shapely polygon to a manifold3d cross-section."""
    polys = getattr(poly, "geoms", [poly])
    rings = []
    # CrossSection wants outer loops counter-clockwise and holes clockwise.
    for p in map(orient, polys):
        rings.append(np.array(p.exterior.coords)[:-1])
        rings += [np.array(hole.coords)[:-1] for hole in p.interiors]
    return CrossSection(rings)


def disc(x, y, r):
    """2D circle."""
    return Point(x, y).buffer(r, 64)


def hull(*shapes):
    """2D convex hull around all the shapes."""
    return unary_union(shapes).convex_hull


def prism(poly, height, z=0.0):
    """Extrude a 2D outline upward from z."""
    return Manifold.extrude(cs(poly), height).translate((0, 0, z))


def cyl(d, h, x=0, y=0, z=0, d2=None, seg=SEG):
    """Cylinder standing on z. Give d2 for a cone that is d wide at the bottom and d2 at the top."""
    top = d if d2 is None else d2
    return Manifold.cylinder(h, d / 2, top / 2, seg).translate((x, y, z))


def union(items):
    """Join any number of solids."""
    out = Manifold()
    for item in items:
        out = out + item
    return out


# ------------------------------------------------------------------------------------------
# Screw profiles
#
# Each screw's flank is the path traced by the crest corner of the screw it meshes with, as the
# two turn together. That keeps a sealing line between them at every angle. The crest corners,
# the pitch point and both shaft centres form one triangle, which gives the angles below.
# ------------------------------------------------------------------------------------------

N = 2  # thread starts on every screw; with two idlers this is what closes the chambers

# Angle each crest corner turns through between the centre line and the housing cusp.
AL = np.arccos((C * C + R * R - RP * RP) / (2 * C * R))  # power screw
BE = np.arccos((C * C + RP * RP - R * R) / (2 * C * RP))  # idler
DE = BE - AL  # how far a flank leans around the axis from root to crest

A_CREST = (2 * np.pi / N - 2 * DE) / 4  # half angle of a crest, equal on both screws
A_ROOT = A_CREST + DE  # half angle of a power screw thread at its root


def trochoid(q, theta, steps=28):
    """Path of a corner at radius q on one screw, seen from its mate.

    Returns radius and angle, from the centre line (theta = 0) out to the housing cusp.
    """
    t = np.linspace(0, theta, steps)
    x = C * np.cos(t) - q * np.cos(2 * t)
    y = C * np.sin(t) - q * np.sin(2 * t)
    return np.hypot(x, y), np.abs(np.arctan2(y, x))


def ring(r_crest, r_root, half_crest, half_root, flank_r, flank_a, extend):
    """Closed outline of a screw with N threads.

    flank_r and flank_a list the flank's radius and half angle from crest to root. `extend` pushes
    the crest out and the root in, so that shrinking the outline by the same amount later puts the
    crest back where it was and deepens the root.
    """
    polar = []
    for k in range(N):
        centre = 2 * np.pi * k / N
        # crest, flank down, root, then the next thread's flank up
        polar += [(r_crest + extend, centre + a) for a in np.linspace(-half_crest, half_crest, 40)]
        polar += list(zip(flank_r, centre + flank_a))
        polar += [
            (r_root - extend, centre + a)
            for a in np.linspace(half_root, 2 * np.pi / N - half_root, 40)
        ]
        polar += list(zip(flank_r[::-1], centre + 2 * np.pi / N - flank_a[::-1]))
    polar = np.array(polar)
    return Polygon(np.c_[polar[:, 0] * np.cos(polar[:, 1]), polar[:, 0] * np.sin(polar[:, 1])])


def profiles(off=FLANK_OFF, thin=THIN):
    """Power and idler outlines with running clearance. profiles(0, 0) gives the ideal pair."""
    power_r, power_a = trochoid(RP, BE)  # traced by the idler's corner
    idler_r, idler_a = trochoid(R, AL)  # traced by the power screw's corner
    half_pitch = np.pi / N
    power = ring(R, RP, A_CREST, A_ROOT, power_r[::-1], A_ROOT - power_a[::-1], off)
    # The idler's threads fill what is left between the power screw's threads.
    idler = ring(
        RP,
        RI,
        half_pitch - A_ROOT,
        half_pitch - A_CREST,
        idler_r[::-1],
        half_pitch - A_CREST - idler_a[::-1],
        off,
    )
    if off:
        power, idler = (p.buffer(-off, join_style=2, mitre_limit=3) for p in (power, idler))
    if thin:
        # Overlap of two slightly rotated copies: narrows the threads, leaves crests and roots alone.
        e = np.degrees(thin / RP)
        power, idler = (
            srot(p, e, origin=(0, 0)).intersection(srot(p, -e, origin=(0, 0)))
            for p in (power, idler)
        )
    return power.simplify(0.003), idler.simplify(0.003)


def section(q, power, idler, side=1):
    """Cross-sections of the power screw and one idler, with the power screw at angle q (radians).

    The idler turns the opposite way and sits half a thread out of phase. side is +1 or -1.
    """
    return (
        srot(power, np.degrees(q), origin=(0, 0)),
        stra(srot(idler, 180 + 180 / N - np.degrees(q), origin=(0, 0)), side * C, 0),
    )


def rotor(profile, crest, hand, step=0.6):
    """A complete screw. hand is +1 for right-hand thread, step the height of each twisted slice."""
    threads = Manifold.extrude(cs(profile), LR, int(LR / step), hand * 360 * LR / LEAD)

    # Envelope with chamfered ends, so a squashed first layer cannot rub on the bore.
    chamfer = 0.5
    d = 2 * crest + 0.02
    envelope = (
        cyl(2 * crest - 2 * chamfer + 0.02, chamfer, d2=d, seg=256)
        + cyl(d, LR - 2 * chamfer, z=chamfer, seg=256)
        + cyl(d, chamfer, z=LR - chamfer, d2=2 * crest - 2 * chamfer + 0.02, seg=256)
    )

    # Bore: a close fit for 15 mm at each end centres the shaft; the wider middle holds epoxy.
    land = 15.0
    d_glue = D_LAND + 0.5
    bore = cyl(D_LAND, LR + 2, z=-1) + cyl(d_glue, LR - 2 * land - 0.5, z=land + 0.25)
    bore += cyl(D_LAND, 0.25, z=land, d2=d_glue) + cyl(d_glue, 0.25, z=LR - land - 0.25, d2=D_LAND)
    # Lead-in chamfers.
    for z, d_bottom, d_top in (
        (-0.01, D_LAND + 1.6, D_LAND),
        (LR - 0.79, D_LAND, D_LAND + 1.6),
    ):
        bore += cyl(d_bottom, 0.8, z=z, d2=d_top)
    return (threads ^ envelope) - bore  # ^ is intersection in manifold3d


# ------------------------------------------------------------------------------------------
# Housing
# ------------------------------------------------------------------------------------------

BORES = [(0, 0, R), (C, 0, RP), (-C, 0, RP)]  # x, y, nominal radius

# Outer shape shared by the body, plates and covers: wrapped around the rods and dowels.
OUTLINE = hull(
    *[disc(x, y, 7) for x, y in RODS],
    *[disc(sx * 38, sy * 21, 5) for sx in (1, -1) for sy in (1, -1)],
)
BORE2D = unary_union([Point(x, y).buffer(r + CREST_GAP, 128) for x, y, r in BORES])
HULL2D = hull(*[Point(x, y).buffer(r, 128) for x, y, r in BORES])  # the face O-ring follows this


def fixings(height, dowel_z=()):
    """Cutter for the tie-rod holes, plus dowel holes given as (z, depth) pairs."""
    m = union(cyl(D_ROD, height + 2, x, y, -1, seg=48) for x, y in RODS)
    for z, depth in dowel_z:
        m += union(cyl(D_DOWEL, depth, x, y, z, seg=48) for x, y in DOWELS)
    return m


def body():
    """Three overlapping bores with a port near each end. Printed standing on end."""
    m = (
        prism(OUTLINE, LB)
        - prism(BORE2D, LB + 2, -1)
        - fixings(LB, ((-EPS, 8.5), (LB - 8.49, 8.5)))
    )
    for z_port in (PLENUM, LB - PLENUM):
        # The port is a horizontal hole, so give it a pointed roof that prints without support.
        # The point is cut off at 7.2 so that it stays inside the port O-ring.
        k = np.round(np.sqrt(0.5), 4)
        hole = hull(disc(0, 0, PORT_R), Point(0, 0)).union(
            Polygon([(-PORT_R * k, PORT_R * k), (PORT_R * k, PORT_R * k), (0, PORT_R * 2 * k)])
        )
        hole = hole.intersection(box(-20, -20, 20, 7.2))
        # Drawn as (x, z) and cut downward from the top flat into the bores.
        m -= Manifold.extrude(cs(hole), Y_TOP).rotate((90, 0, 0)).translate((0, Y_TOP + 1, z_port))
        for side in (1, -1):
            m -= (
                cyl(D_INSERT, 8)
                .rotate((90, 0, 0))
                .translate((side * INSERT_X, Y_TOP + EPS, z_port))
            )
    return m


FOOT_Y, FOOT_X = -41.0, 74.0  # underside of the feet, and half their overall width


def plate():
    """End plate with feet, seals and bearing pockets. The same part fits both ends.

    Modelled and printed with the pump face down at z = 0, so every pocket opens upward.
    """
    foot = box(-FOOT_X, FOOT_Y, FOOT_X, FOOT_Y + 8)
    web = hull(box(-58, FOOT_Y, 58, FOOT_Y + 8), box(-47, -20, 47, -10))
    m = prism(unary_union([OUTLINE, foot, web]), T_PLATE)

    groove = HULL2D.buffer(GROOVE_OFF + GROOVE_W / 2, 64).difference(
        HULL2D.buffer(GROOVE_OFF - GROOVE_W / 2, 64)
    )
    m -= prism(groove, GROOVE_D + EPS, -EPS)

    for x, y, _ in BORES:
        m -= cyl(D_SHAFT + 0.6, T_PLATE + 2, x, y, -1)
        m -= cyl(D_GLAND, T_PLATE, x, y, T_THROAT)
        m -= cyl(D_BRG_POCKET, T_PLATE, x, y, T_THROAT + T_GLAND)
    m -= fixings(T_PLATE, ((-EPS, 8.5),))

    for side in (1, -1):  # screw holes through the feet
        m -= (
            cyl(5.5, 12, seg=48).rotate((90, 0, 0)).translate((side * 66, FOOT_Y + 10, T_PLATE / 2))
        )
    return m


def cover(height, cavity, shaft_hole):
    """Gear cover or far cap. The open side (z = 0) sits on the plate; printed closed end down."""
    m = prism(OUTLINE, height) - prism(cavity, height - 3 + EPS, -EPS) - fixings(height)
    m -= union(cyl(11.4, 8, x, y, -EPS) for x, y in RODS)  # room for the nuts on the plate
    if shaft_hole:
        m -= cyl(D_SHAFT + 0.6, height + 2, z=-1)
    return m


# ------------------------------------------------------------------------------------------
# Small printed parts
# ------------------------------------------------------------------------------------------


def follower():
    """Washer that traps the shaft O-ring. Only its rim touches the bearing, on the outer ring."""
    return cyl(BRG_OD - 0.05, T_FOL) - cyl(18.6, 2, z=T_FOL - 1.0) - cyl(D_SHAFT + 0.6, 9, z=-1)


def spacer():
    """Passes thrust from collar to bearing. Narrow enough to touch only the inner ring."""
    return cyl(12.6, SPACER_L) - cyl(D_SHAFT + 0.2, 9, z=-1)


def gear2d():
    """Involute spur outline of a timing gear, thinned for backlash."""
    pressure = np.radians(GPA)
    r_pitch = GZ * GM / 2
    r_base = r_pitch * np.cos(pressure)
    r_tip = r_pitch + GM
    r_root = r_pitch - 1.25 * GM

    def involute(a):
        return np.tan(a) - a

    # Each gear gives up half the backlash, a quarter from each side of a tooth.
    half = np.pi / (2 * GZ) - BACKLASH / 4 / r_pitch
    r = np.linspace(max(r_base, r_root), r_tip, 14)
    a = half + involute(pressure) - involute(np.arccos(np.clip(r_base / r, -1, 1)))

    points = []
    for k in range(GZ):
        centre = 2 * np.pi * k / GZ
        tooth = [(r_root, -a[0])] + list(zip(r, -a)) + list(zip(r[::-1], a[::-1]))
        tooth += [(r_root, a[0])]
        points += [(ri * np.cos(centre + ai), ri * np.sin(centre + ai)) for ri, ai in tooth]
    return Polygon(points).buffer(0)


def grub_cuts(z, r_out, top):
    """Cutter for two M3 grub screws at right angles, with nut slots open at the top of the hub."""
    m = Manifold()
    for angle in (0, 90):
        cut = cyl(3.3, r_out + 2, seg=32).rotate((0, 90, 0))
        cut += Manifold.cube((2.7, 5.75, top - z + 3.0)).translate((7.0, -5.75 / 2, -3.0))
        m += cut.rotate((0, 0, angle + 45)).translate((0, 0, z))
    return m


def gear(hand, phase):
    """Herringbone timing gear with a clamping hub. phase turns the teeth so a pair meshes."""
    outline = cs(gear2d())
    twist = np.degrees(np.tan(np.radians(GBETA)) * (GW / 2) / RP) * hand
    lower = Manifold.extrude(outline, GW / 2, 12, twist)
    upper = Manifold.extrude(outline.rotate(twist), GW / 2, 12, -twist).translate((0, 0, GW / 2))
    m = (lower + upper).rotate((0, 0, phase)) + cyl(HUB_OD, HUB_L + EPS, z=GW - EPS)
    m -= cyl(D_LAND, 60, z=-5) + grub_cuts(GW + HUB_L / 2, HUB_OD / 2, GW + HUB_L)
    # Notch in the hub rim, to read the angle while setting the timing.
    notch = Manifold.cube((4, 1, 2)).translate((HUB_OD / 2 - 3, -0.5, GW + HUB_L - 1.5))
    m -= notch.rotate((0, 0, 225))
    return m


def port_fitting():
    """Bolt-on hose barb. The flange face is at z = 0 and the barb points along +z."""
    flange = box(-20, -12.5, 20, 12.5).buffer(-3).buffer(3)
    # A tall neck keeps the hose clear of the M3 screw heads.
    m = prism(flange, 5) + cyl(22, 5, z=5, d2=17.5) + cyl(17.5, 30, z=10)
    for i in range(4):  # barbs, with a sloped underside so they print cleanly
        m += cyl(17.5, 1.4, z=14.1 + 6 * i, d2=HOSE_ID + 1.2) + cyl(
            HOSE_ID + 1.2, 4.5, z=15.49 + 6 * i, d2=17.5
        )
    m -= cyl(2 * PORT_R, 60, z=-1)
    m -= cyl(20.8, 1.55, z=-EPS) - cyl(15.8, 3, z=-1)  # groove for the 16x2 O-ring
    for side in (1, -1):
        m -= cyl(3.4, 9, side * INSERT_X, 0, -1, seg=32)
        m -= cyl(6.4, 30, side * INSERT_X, 0, 5, seg=48)
    return m


def crank():
    """Optional hand crank, clamped to the power shaft like a gear."""
    m = prism(hull(disc(0, 0, 14), disc(65, 0, 9)), 8) + cyl(28, 16)
    m -= cyl(D_LAND, 40, z=-5) + grub_cuts(11, 14, 16) + cyl(5.3, 20, 65, 0, -1, seg=48)
    # Hexagonal pocket under the arm for the knob's M5 nut.
    corner = 4.1 / np.cos(np.pi / 6)
    hexagon = Polygon([(corner * np.cos(a), corner * np.sin(a)) for a in np.arange(6) * np.pi / 3])
    m -= prism(stra(hexagon, 65, 0), 4.5, -EPS)
    return m


def knob():
    """Crank handle. Spins freely on an M5 screw whose head sits in the counterbore."""
    return (
        cyl(20, 2, d2=24)
        + cyl(24, 30, z=2)
        + cyl(24, 3, z=32, d2=18)
        - cyl(5.5, 50, z=-1, seg=48)
        - cyl(10.5, 6, z=30.01, seg=48)
    )


def coupon():
    """Small block that samples each critical fit. Print it before anything else."""
    m = prism(box(-14, -14, 44, 14).buffer(-3).buffer(3), 12)
    # bearing pocket, O-ring gland and throat, stacked as in the end plate
    m -= cyl(D_SHAFT + 0.6, 20, z=-1) + cyl(D_GLAND, 20, z=2) + cyl(D_BRG_POCKET, 20, z=2 + T_GLAND)
    # shaft, dowel and insert holes
    m -= (
        cyl(D_LAND, 20, 23, 5, -1)
        + cyl(D_DOWEL, 20, 36, 7, -1, seg=48)
        + cyl(D_INSERT, 20, 36, -1, -1, seg=48)
    )
    m -= cyl(D_ROD, 20, 36, -9, -1, seg=48)
    # a length of face O-ring groove, on the underside as in the end plate
    m -= prism(box(16, -11, 30, -11 + GROOVE_W), GROOVE_D, -EPS)
    return m


# ------------------------------------------------------------------------------------------
# Bought parts, modelled simply for the interference checks and the pictures
# ------------------------------------------------------------------------------------------


def tube(od, bore, h):
    return cyl(od, h) - cyl(bore, h + 2, z=-1)


def oring(bore, cord):
    return Manifold.revolve(
        CrossSection.circle(cord / 2, 24).translate((bore / 2 + cord / 2, 0)), 96
    )


def face_oring():
    """The 70x2 ring as it lies in its groove, squeezed flat."""
    path = HULL2D.buffer(GROOVE_OFF, 64)
    return prism(path.buffer(SEAL_CS / 2, 32).difference(path.buffer(-SEAL_CS / 2, 32)), GROOVE_D)


def nut():
    return Manifold.cylinder(4, 8 / np.sqrt(3), -1, 6) - cyl(5, 6, z=-1, seg=48)


# ------------------------------------------------------------------------------------------
# Assembly
# ------------------------------------------------------------------------------------------

Z0_SHAFT, L_IDLER, L_POWER = -26.0, 250.0, 300.0  # shafts all start level at the far end
L_ROD, Z0_ROD = 280.0, -(T_PLATE + FCAP_H) - 8.5


def all_parts():
    """Return (printed, bought), each a dict of part name to solid."""
    power, idler = profiles()
    gear_cavity = hull(*[disc(x, 0, RP + GM + 1.2) for x in (-C, 0, C)])
    collar_cavity = hull(*[disc(x, 0, COL_OD / 2 + 2) for x in (-C, 0, C)])
    printed = dict(
        rotor_power=rotor(power, R, -1),
        rotor_idler=rotor(idler, RP, +1),
        body=body(),
        end_plate=plate(),
        gear_cover=cover(GCOV_H, gear_cavity, True),
        far_cap=cover(FCAP_H, collar_cavity, False),
        seal_follower=follower(),
        bearing_spacer=spacer(),
        gear_power=gear(+1, 0),
        gear_idler=gear(-1, 180 / GZ),
        port_fitting=port_fitting(),
        crank_arm=crank(),
        crank_knob=knob(),
        fit_coupon=coupon(),
    )
    bought = dict(
        shaft_idler=cyl(D_SHAFT, L_IDLER),
        shaft_power=cyl(D_SHAFT, L_POWER),
        bearing_6900=tube(BRG_OD, D_SHAFT, BRG_W),
        collar_10mm=tube(COL_OD, D_SHAFT, COL_W),
        oring_10x2=oring(D_SHAFT - 0.1, 1.85),  # drawn squeezed, as fitted
        oring_70x2=face_oring(),
        oring_16x2=oring(16, 2.0),
        rod_M5=cyl(5, L_ROD, seg=32),
        nut_M5=nut(),
        dowel_4x16=cyl(4, 16, seg=32),
    )
    return printed, bought


def rotation(axis, degrees):
    return trimesh.transformations.rotation_matrix(np.radians(degrees), axis)


def pose(x=0, y=0, z=0, turn=None):
    """4x4 matrix: turn first, then move to (x, y, z)."""
    m = np.eye(4) if turn is None else turn.copy()
    m[:3, 3] = (x, y, z)
    return m


def assembly():
    """List every part in place, as (instance name, part, 4x4 matrix, spin).

    spin is +1 for parts on the power shaft, -1 for parts on an idler shaft and 0 if fixed.
    """
    out = []

    def add(name, part, matrix, spin=0):
        out.append((name, part, matrix, spin))

    add("body", "body", pose())

    # The two ends are the same stack of parts. The far end is turned over about the y axis.
    flip = rotation((0, 1, 0), 180)
    for end, base, turn, sign, cover_h in (
        ("gear", LB, np.eye(4), 1, GCOV_H),
        ("far", 0.0, flip, -1, FCAP_H),
    ):
        add(f"plate_{end}", "end_plate", pose(z=base, turn=turn))
        add(f"face_oring_{end}", "oring_70x2", pose(z=base, turn=turn))
        for i, x in enumerate((0, C, -C)):
            spin = 1 if x == 0 else -1

            def at(depth):
                """Place on this shaft, at a depth measured outward from the pump face."""
                return pose(x, 0, base + sign * depth, turn)

            add(f"seal_{end}_{i}", "oring_10x2", at(T_THROAT + T_GLAND / 2))
            add(f"follower_{end}_{i}", "seal_follower", at(T_THROAT + T_GLAND))
            add(f"bearing_{end}_{i}", "bearing_6900", at(Z_BRG))
            add(f"spacer_{end}_{i}", "bearing_spacer", at(Z_BRG + BRG_W), spin)
            add(f"collar_{end}_{i}", "collar_10mm", at(T_PLATE + 1.5), spin)
        for i, (x, y) in enumerate(RODS):
            add(f"nut_in_{end}_{i}", "nut_M5", pose(x, y, base + sign * T_PLATE, turn))
            add(f"nut_out_{end}_{i}", "nut_M5", pose(x, y, base + sign * (T_PLATE + cover_h), turn))
        for i, (x, y) in enumerate(DOWELS):
            add(f"dowel_{end}_{i}", "dowel_4x16", pose(x, y, base - 8))

    z_gear = LB + T_PLATE + GEAR_Z
    add("rotor_power", "rotor_power", pose(z=PLENUM), 1)
    idler_turn = rotation((0, 0, 1), 180 + 180 / N)  # same phase as in section()
    for i, x in enumerate((C, -C)):
        add(f"rotor_idler_{i}", "rotor_idler", pose(x, 0, PLENUM, idler_turn), -1)
        add(f"shaft_idler_{i}", "shaft_idler", pose(x, 0, Z0_SHAFT), -1)
        add(f"gear_idler_{i}", "gear_idler", pose(x, 0, z_gear), -1)
    add("shaft_power", "shaft_power", pose(z=Z0_SHAFT), 1)
    add("gear_power", "gear_power", pose(z=z_gear), 1)

    add("gear_cover", "gear_cover", pose(z=LB + T_PLATE))
    add("far_cap", "far_cap", pose(z=-T_PLATE, turn=flip))
    for i, (x, y) in enumerate(RODS):
        add(f"rod_{i}", "rod_M5", pose(x, y, Z0_ROD))

    up = rotation((1, 0, 0), -90)
    for name, z in (("suction", LB - PLENUM), ("discharge", PLENUM)):
        add(f"port_{name}", "port_fitting", pose(0, Y_TOP, z, up))
        add(f"port_oring_{name}", "oring_16x2", pose(0, Y_TOP + 0.775, z, up))
    return out


# How far each part moves along the shafts in the exploded view.
EXPLODE_Z = dict(
    dowel_4x16=25,
    oring_70x2=45,
    end_plate=85,
    oring_10x2=110,
    seal_follower=122,
    bearing_6900=138,
    bearing_spacer=152,
    collar_10mm=168,
    gear_power=195,
    gear_idler=195,
    gear_cover=265,
    far_cap=205,
)


def explode(name, part, z):
    """(y, z) shift of one part in the exploded view. Used by Blender and the web viewer."""
    outward = 1 if z > LB / 2 else -1
    if part == "port_fitting":
        return (75, 0)
    if part == "oring_16x2":
        return (38, 0)
    if part == "nut_M5":
        if "_in_" in name:
            return (0, outward * 120)
        return (0, outward * (290 if outward > 0 else 225))
    return (0, outward * EXPLODE_Z.get(part, 0))


def instances():
    """The assembly as plain data, ready for JSON."""
    return [
        dict(name=n, part=p, M=np.asarray(m).tolist(), spin=s, explode=explode(n, p, m[2, 3]))
        for n, p, m, s in assembly()
    ]


# ------------------------------------------------------------------------------------------
# Output
# ------------------------------------------------------------------------------------------

# Parts printed upside down compared with how they are modelled.
PRINT_FLIP = {"gear_cover", "far_cap", "crank_knob"}


def to_mesh(solid):
    mesh = solid.to_mesh()
    return trimesh.Trimesh(mesh.vert_properties[:, :3], mesh.tri_verts, process=False)


def on_bed(name, solid):
    """Turn a part for printing, centre it and rest it on z = 0."""
    if name in PRINT_FLIP:
        solid = solid.rotate((180, 0, 0))
    x0, y0, z0, x1, y1, _ = solid.bounding_box()
    return solid.translate((-(x0 + x1) / 2, -(y0 + y1) / 2, -z0))


def main():
    stl_dir, build_dir = (os.path.join(ROOT, d) for d in ("stl", "build"))
    os.makedirs(stl_dir, exist_ok=True)
    os.makedirs(build_dir, exist_ok=True)

    printed, bought = all_parts()
    for name, solid in {**printed, **bought}.items():
        to_mesh(solid).export(os.path.join(build_dir, name + ".ply"))
    for name, solid in printed.items():
        mesh = to_mesh(on_bed(name, solid))
        mesh.export(os.path.join(stl_dir, name + ".stl"))
        x, y, z = mesh.extents
        print(
            f"{name:16s} {x:6.1f} x {y:6.1f} x {z:6.1f}  {solid.volume() / 1000:7.1f} cm3  "
            f"{solid.num_tri()} tris  {solid.status()}  bodies={len(solid.decompose())}"
        )

    with open(os.path.join(build_dir, "assembly.json"), "w") as f:
        json.dump(dict(printed=list(printed), parts=instances()), f)


if __name__ == "__main__":
    main()
