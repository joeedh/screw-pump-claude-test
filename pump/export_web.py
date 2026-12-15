"""Export light geometry and metadata for the web viewer into viewer/public/."""
import json, os, shutil, sys
from collections import Counter
import numpy as np, trimesh
sys.path.insert(0, os.path.dirname(__file__))
from params import *
import build as b

OUT = os.path.join(b.ROOT, "viewer", "public")

def chamber():
    """One closed liquid pocket between ideal screws. It moves along the axis by one lead per turn."""
    A, B = b.profiles(0, 0); A, B = A.simplify(.03), B.simplify(.03)
    g = .2; L = 4*LEAD; n = int(L/1.5); tw = 360*L/LEAD
    scr = b.Manifold.extrude(b.cs(A.buffer(g)), L, n, -tw)
    idl = b.Manifold.extrude(b.cs(b.srot(B.buffer(g), 180+180/b.N, origin=(0, 0))), L, n, tw)
    bore = b.unary_union([b.Point(x, y).buffer(r, 96) for x, y, r in b.BORES])
    fluid = b.prism(bore, L) - scr - idl.translate((C, 0, 0)) - idl.translate((-C, 0, 0))
    whole = []
    for m in fluid.decompose():
        z0, z1 = m.bounding_box()[2], m.bounding_box()[5]
        if z0 > .1 and z1 < L-.1 and m.volume() > 3000: whole.append((z0, z1, m))
    assert whole, "no closed chamber found"
    z0, z1, m = min(whole, key=lambda w: abs((w[0]+w[1])/2-L/2))
    print(f"chamber: {len(whole)} closed, {m.volume()/1000:.1f} mL, {z1-z0:.1f} mm long")
    return m, z0, z1

# label, kind, what it does
INFO = dict(
    rotor_power=("Power screw", "Driven by the input shaft. Left-hand thread."),
    rotor_idler=("Idler screw", "Right-hand thread. Seals the power screw's grooves into closed pockets."),
    body=("Body", "Three overlapping bores with a port at each end."),
    end_plate=("End plate", "Carries the seals and bearings. The same part fits both ends."),
    gear_cover=("Gear cover", "Holds the grease around the timing gears."),
    far_cap=("Far cap", "Covers the thrust collars."),
    seal_follower=("Seal follower", "Traps the shaft O-ring. The bearing holds it in place."),
    bearing_spacer=("Bearing spacer", "Passes thrust from the collar to the bearing's inner ring only."),
    gear_power=("Timing gear, power", "Keeps the screws in step so they never touch."),
    gear_idler=("Timing gear, idler", "Opposite helix to the power gear."),
    port_fitting=("Hose fitting", "For 19 mm hose. Suction is at the gear end."),
    crank_arm=("Crank arm", "Optional. For oil and for checking free rotation."),
    crank_knob=("Crank knob", "Optional."),
    fit_coupon=("Fit test", "Print this first to check bearing, shaft and seal fits."),
    shaft_power=("Power shaft", "10 mm steel rod, 300 mm."), shaft_idler=("Idler shaft", "10 mm steel rod, 250 mm."),
    bearing_6900=("6900-2RS bearing", "10 x 22 x 6 mm."), collar_10mm=("Shaft collar", "10 mm steel. The far-end set takes the pumping thrust."),
    oring_10x2=("O-ring 10x2", "Shaft seal."), oring_70x2=("O-ring 70x2", "Seals plate to body."), oring_16x2=("O-ring 16x2", "Seals the hose fitting."),
    rod_M5=("M5 threaded rod", "280 mm. Holds the stack in compression."), nut_M5=("M5 nut", "Fit a washer under each."), dowel_4x16=("4x16 dowel pin", "Lines up plates and body."))

if __name__ == "__main__":
    os.makedirs(os.path.join(OUT, "stl"), exist_ok=True)
    printed, bought = b.all_parts(); inst = b.instances(); n = Counter(i["part"] for i in inst)
    extra = dict(crank_arm=1, crank_knob=1, fit_coupon=1)
    sc = trimesh.Scene(); tris = 0
    ch, z0, z1 = chamber()
    A, B = (p.simplify(.03) for p in b.profiles())      # coarser screws: the print files stay untouched
    printed.update(rotor_power=b.rotor(A, R, -1, 1.5), rotor_idler=b.rotor(B, RP, 1, 1.5))
    for name, m in {**printed, **bought, "chamber": ch}.items():
        if name in extra: continue
        t = b.to_mesh(m.simplify(.03)); tris += len(t.faces)
        sc.add_geometry(t, node_name=name, geom_name=name)
    sc.export(os.path.join(OUT, "model.glb"))
    for k in printed: shutil.copy(os.path.join(b.ROOT, "stl", k+".stl"), os.path.join(OUT, "stl"))
    parts = [dict(id=k, label=INFO[k][0], note=INFO[k][1], printed=k in printed, qty=n.get(k) or extra[k], shown=k in n)
             for k in INFO]
    A0, B0 = b.profiles(0, 0)
    bore = b.unary_union([b.Point(x, y).buffer(r, 128) for x, y, r in b.BORES])
    ml = (bore.area-A0.area-2*B0.area)*LEAD/1000
    json.dump(dict(mlPerRev=round(ml, 1), parts=parts, instances=inst, lead=LEAD, rotor=[PLENUM, PLENUM+LR], body=LB, centre=C, footY=b.FOOT_Y,
                   chamber=dict(z0=z0, z1=z1, ml=ch.volume()/1000)), open(os.path.join(OUT, "pump.json"), "w"))
    print(f"{tris} triangles, {os.path.getsize(os.path.join(OUT, 'model.glb'))/1e6:.2f} MB")
