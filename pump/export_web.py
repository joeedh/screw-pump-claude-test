"""Export light geometry and part descriptions for the web viewer into viewer/public/.

Run build.py first. The screws are rebuilt here with coarser slices to keep the download small;
model.glb is for looking at, never for printing.
"""

import json
import os
import shutil
import sys
from collections import Counter

import trimesh

sys.path.insert(0, os.path.dirname(__file__))
import build as b  # noqa: E402
from params import *  # noqa: E402,F403

OUT = os.path.join(b.ROOT, "viewer", "public")
STEP = 1.5  # height of a twisted slice; the print files use 0.6
TOLERANCE = 0.03  # how far simplified surfaces may move

# part: (label, one-line description), in the order the viewer lists them
INFO = dict(
    rotor_power=("Power screw", "Driven by the input shaft. Left-hand thread."),
    rotor_idler=(
        "Idler screw",
        "Right-hand thread. Seals the power screw's grooves into closed pockets.",
    ),
    body=("Body", "Three overlapping bores with a port at each end."),
    end_plate=("End plate", "Carries the seals and bearings. The same part fits both ends."),
    gear_cover=("Gear cover", "Holds the grease around the timing gears."),
    far_cap=("Far cap", "Covers the thrust collars."),
    seal_follower=("Seal follower", "Traps the shaft O-ring. The bearing holds it in place."),
    bearing_spacer=(
        "Bearing spacer",
        "Passes thrust from the collar to the bearing's inner ring only.",
    ),
    gear_power=("Timing gear, power", "Keeps the screws in step so they never touch."),
    gear_idler=("Timing gear, idler", "Opposite helix to the power gear."),
    port_fitting=("Hose fitting", "For 19 mm hose. Suction is at the gear end."),
    crank_arm=("Crank arm", "Optional. For oil and for checking free rotation."),
    crank_knob=("Crank knob", "Optional."),
    fit_coupon=("Fit test", "Print this first to check bearing, shaft and seal fits."),
    shaft_power=("Power shaft", "10 mm steel rod, 300 mm."),
    shaft_idler=("Idler shaft", "10 mm steel rod, 250 mm."),
    bearing_6900=("6900-2RS bearing", "10 x 22 x 6 mm."),
    collar_10mm=("Shaft collar", "10 mm steel. The far-end set takes the pumping thrust."),
    oring_10x2=("O-ring 10x2", "Shaft seal."),
    oring_70x2=("O-ring 70x2", "Seals plate to body."),
    oring_16x2=("O-ring 16x2", "Seals the hose fitting."),
    rod_M5=("M5 threaded rod", "280 mm. Holds the stack in compression."),
    nut_M5=("M5 nut", "Fit a washer under each."),
    dowel_4x16=("4x16 dowel pin", "Lines up plates and body."),
)

# Printed, but not part of the assembled pump, so they only appear in the list.
NOT_SHOWN = dict(crank_arm=1, crank_knob=1, fit_coupon=1)


def chamber():
    """One closed liquid pocket between ideal screws, as (solid, z_start, z_end).

    Fill the bores over four leads, subtract the screws and keep the whole pocket nearest the
    middle. Because the screws are helical, turning them by one turn moves this shape along the
    axis by exactly one lead, so the viewer only has to slide it.
    """
    power, idler = (p.simplify(TOLERANCE) for p in b.profiles(0, 0))
    grow = 0.2  # close the hairline gaps left by flat facets
    length = 4 * LEAD
    slices = int(length / STEP)
    twist = 360 * length / LEAD
    idler_turned = b.srot(idler.buffer(grow), 180 + 180 / b.N, origin=(0, 0))
    power_screw = b.Manifold.extrude(b.cs(power.buffer(grow)), length, slices, -twist)
    idler_screw = b.Manifold.extrude(b.cs(idler_turned), length, slices, twist)

    bore = b.unary_union([b.Point(x, y).buffer(r, 96) for x, y, r in b.BORES])
    fluid = (
        b.prism(bore, length)
        - power_screw
        - idler_screw.translate((C, 0, 0))
        - idler_screw.translate((-C, 0, 0))
    )

    whole = []
    for pocket in fluid.decompose():
        z0, z1 = pocket.bounding_box()[2], pocket.bounding_box()[5]
        if z0 > 0.1 and z1 < length - 0.1 and pocket.volume() > 3000:
            whole.append((z0, z1, pocket))
    assert whole, "no closed chamber found"
    z0, z1, solid = min(whole, key=lambda w: abs((w[0] + w[1]) / 2 - length / 2))
    print(f"chamber: {len(whole)} closed, {solid.volume()/1000:.1f} mL, {z1-z0:.1f} mm long")
    return solid, z0, z1


def millilitres_per_turn():
    power, idler = b.profiles(0, 0)
    bore = b.unary_union([b.Point(x, y).buffer(r, 128) for x, y, r in b.BORES])
    return (bore.area - power.area - 2 * idler.area) * LEAD / 1000


def main():
    stl_out = os.path.join(OUT, "stl")
    os.makedirs(stl_out, exist_ok=True)

    printed, bought = b.all_parts()
    pocket, z0, z1 = chamber()
    power, idler = (p.simplify(TOLERANCE) for p in b.profiles())
    printed.update(rotor_power=b.rotor(power, R, -1, STEP), rotor_idler=b.rotor(idler, RP, 1, STEP))

    # One mesh per part; the viewer places the copies using pump.json.
    scene = trimesh.Scene()
    triangles = 0
    for name, solid in {**printed, **bought, "chamber": pocket}.items():
        if name in NOT_SHOWN:
            continue
        mesh = b.to_mesh(solid.simplify(TOLERANCE))
        triangles += len(mesh.faces)
        scene.add_geometry(mesh, node_name=name, geom_name=name)
    model = os.path.join(OUT, "model.glb")
    scene.export(model)

    for name in printed:  # full-detail files for the download links
        shutil.copy(os.path.join(b.ROOT, "stl", name + ".stl"), stl_out)

    instances = b.instances()
    count = Counter(i["part"] for i in instances)
    parts = [
        dict(
            id=name,
            label=label,
            note=note,
            printed=name in printed,
            qty=count.get(name) or NOT_SHOWN[name],
            shown=name in count,
        )
        for name, (label, note) in INFO.items()
    ]
    data = dict(
        mlPerRev=round(millilitres_per_turn(), 1),
        parts=parts,
        instances=instances,
        lead=LEAD,
        rotor=[PLENUM, PLENUM + LR],
        body=LB,
        centre=C,
        footY=b.FOOT_Y,
        chamber=dict(z0=z0, z1=z1, ml=pocket.volume() / 1000),
    )
    with open(os.path.join(OUT, "pump.json"), "w") as f:
        json.dump(data, f)
    print(f"{triangles} triangles, {os.path.getsize(model)/1e6:.2f} MB")


if __name__ == "__main__":
    main()
