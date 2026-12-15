"""Checks on the generated solids. Exit code 1 if any hard check fails."""
import os, sys, glob
import numpy as np, shapely, trimesh
from scipy import ndimage
from shapely.geometry import Point
from shapely.ops import unary_union
sys.path.insert(0, os.path.dirname(__file__))
from params import *
import build as b

FAIL = []
def check(ok, msg):
    print(("PASS " if ok else "FAIL ") + msg)
    if not ok: FAIL.append(msg)

printed, bought = b.all_parts(); P = {**printed, **bought}; asm = b.assembly()
def place(part, M, spin=0.0):
    return P[part].rotate((0, 0, spin)).transform(np.asarray(M)[:3, :4])

print("== 1. printable files")
BED = 180
for f in sorted(glob.glob(os.path.join(b.ROOT, "stl", "*.stl"))):
    m = trimesh.load(f); n = os.path.basename(f)[:-4]; e = m.extents
    c = m.triangles_center; nz = m.face_normals[:, 2]
    ov = np.degrees(np.arcsin(np.clip(-nz, 0, 1)))          # angle from vertical, down-facing
    off = c[:, 2] > 0.05
    steep = m.area_faces[off & (ov > 56)].sum()
    check(m.is_watertight and m.is_volume and (e <= BED).all(), f"{n}: watertight, {e.round(1)}; down-facing area steeper than 56 deg = {steep:.0f} mm2")

print("== 2. static assembly: every pair")
inst = [(n, p, place(p, M)) for n, p, M, s in asm]
boxes = [np.array(m.bounding_box()) for *_, m in inst]
# O-rings are meant to be squeezed; timing gears and rotors are handled in 3 and 4
bad = []; cnt = 0
for i in range(len(inst)):
    for j in range(i+1, len(inst)):
        if "oring" in inst[i][1] or "oring" in inst[j][1]: continue
        A, B = boxes[i], boxes[j]
        if (A[:3] > B[3:]-1e-6).any() or (B[:3] > A[3:]-1e-6).any(): continue
        cnt += 1; v = (inst[i][2] ^ inst[j][2]).volume()
        if v > 0.05: bad.append((inst[i][0], inst[j][0], round(v, 2)))
check(not bad, f"{cnt} overlapping-box pairs, interferences: {bad}")

print("== 3. rotors through half a turn (repeats after that)")
by = {n: (p, M) for n, p, M, s in asm}
def at(n, q, s): p, M = by[n]; return place(p, M, s*q)
rr, rb = [], []
body = at("body", 0, 0)
for q in np.arange(0, 180, 7.5):
    a = at("rotor_power", q, 1); i0 = at("rotor_idler_0", q, -1); i1 = at("rotor_idler_1", q, -1)
    rr += [a.min_gap(i0, 2), a.min_gap(i1, 2)]; rb += [x.min_gap(body, 2) for x in (a, i0, i1)]
check(min(rr) > .15, f"power/idler true 3D gap {min(rr):.3f}..{max(rr):.3f} mm")
check(min(rb) > .17, f"rotor/bore gap {min(rb):.3f}..{max(rb):.3f} mm")
A, B = b.profiles()
def free(sign, dy=0.0):
    """Idler rotation (deg) until its profile touches the power rotor, worst phase."""
    worst = 9
    for q in np.linspace(0, np.pi, 60, endpoint=False):
        pa, pb = b.section(q, A, B); pb = b.stra(pb, 0, dy); lo, hi = 0, 6
        for _ in range(12):
            mid = (lo+hi)/2
            if pa.intersection(b.srot(pb, sign*mid, origin=(C, dy))).area > 1e-6: hi = mid
            else: lo = mid
        worst = min(worst, lo)
    return worst
play = free(1), free(-1); play_off = min(free(1, .1), free(-1, .1))
lash = np.degrees(BACKLASH/2/RP)
check(min(play) > 1.5*lash, f"idler free play +{play[0]:.2f}/-{play[1]:.2f} deg ({play_off:.2f} with 0.1 mm side offset); gears allow +-{lash:.2f}")

def sl(z): return unary_union([shapely.Polygon(c) for c in P["rotor_power"].slice(z).to_polygons() if np.hypot(*c.T).max() > 10])
a, c = sl(40), sl(49); same = a.symmetric_difference(b.srot(c, 360*9/LEAD, origin=(0, 0))).area
opp = a.symmetric_difference(b.srot(c, -360*9/LEAD, origin=(0, 0))).area
check(same < 2 < opp, f"power rotor is left-hand (mismatch {same:.2f} vs {opp:.0f} mm2): clockwise seen from the gear end moves fluid gear end -> far end")

print("== 4. timing gears through one tooth pitch")
gg = []
for q in np.arange(0, 18, 1.5):
    a = at("gear_power", q, 1)
    for n in ("gear_idler_0", "gear_idler_1"):
        i = at(n, q, -1); gg.append(((a ^ i).volume(), a.min_gap(i, 2)))
check(max(v for v, _ in gg) < 1e-3, f"overlap {max(v for v,_ in gg):.4f} mm3, smallest gap {min(g for _,g in gg):.3f} mm")

print("== 5. chamber sealing, ideal (zero-clearance) profile, 144 mm rotor")
A0, B0 = b.profiles(0, 0); h = .3; dz = .25
X, Y = np.meshgrid(np.arange(-C-RP-1, C+RP+1, h), np.arange(-R-1, R+1, h), indexing="ij")
bm = shapely.contains_xy(unary_union([Point(x, y).buffer(r, 128) for x, y, r in b.BORES]), X, Y)
nrot, nph = int(LR/dz), int(LEAD/2/dz)
v = np.zeros(X.shape+(nrot+nph,), bool)
for k in range(v.shape[2]):
    q = -2*np.pi*k*dz/LEAD; s = unary_union([b.section(q, A0, B0, 1)[0], b.section(q, A0, B0, 1)[1], b.section(q, A0, B0, -1)[1]])
    v[:, :, k] = bm & ~shapely.contains_xy(s.buffer(.3), X, Y)
thru, nseal = 0, []
clen = []
for k0 in range(0, nph, 12):
    lab, _ = ndimage.label(v[:, :, k0:k0+nrot]); a = set(np.unique(lab[:, :, 0]))-{0}; z = set(np.unique(lab[:, :, -1]))-{0}
    thru += bool(a & z); closed = 0
    for i, s in enumerate(ndimage.find_objects(lab)):
        if i+1 in a or i+1 in z: continue
        if (lab[s] == i+1).sum()*h*h*dz > 2000: closed += 1; clen.append((s[2].stop-s[2].start)*dz)
    nseal.append(closed+1)
check(thru == 0, f"through-leak at {thru} of {len(nseal)} phases; chamber length {np.mean(clen):.1f} mm = {np.mean(clen)/LEAD:.2f} leads; seal lines in series min {min(nseal)} mean {np.mean(nseal):.2f}")
NS = (LR-1.19*LEAD)/(LEAD/2)+1     # 1.19 leads: chamber length from the finer-grid review run
print(f'     mean seal lines used for slip: {NS:.2f}')

print("== 6. performance estimate (model, not a measurement)")
bore = unary_union([Point(x, y).buffer(r, 128) for x, y, r in b.BORES])
Vd = (bore.area-A0.area-2*B0.area)*LEAD                  # mm3/rev
# crest: one thread turn per seal line, land = crest arc measured across the thread
def land(r): s = np.arctan(LEAD/(2*np.pi*r)); return 2*b.A_CREST*r*np.sin(s), r/np.cos(s)
arc = lambda r, hid: 2*np.pi-hid
lines = [(R, 2*np.pi-4*b.AL, 1), (RP, 2*np.pi-2*b.BE, 2)]
def slip(dp, mu, rho, hgap):
    """Crest leakage (laminar + turbulent channel + entry loss) and rotor-mesh leakage (orifice), L/min."""
    dpl = dp/NS; Q = 0
    for r, a, n in lines:
        w = land(r)[1]*a*n/1000; l = land(r)[0]/1000; g = hgap/1000; u = 1e-4
        for _ in range(200):
            Re = max(rho*u*2*g/mu, 1e-9); f = max(96/Re, .316/Re**.25 if Re > 2300 else 0)
            u = .5*u+.5*np.sqrt(2*dpl/rho/(f*l/(2*g)+1.5))
        Q += w*u*g
    Am = 2*(2*(R+RP-C)/np.sin(np.arctan(LEAD/(2*np.pi*RP))))*2*FLANK_OFF*1e-6*1.5     # two meshes, contact line x gap
    g = 2*FLANK_OFF*1e-3; w = Am/g; l = 2e-3; u = 1e-4
    for _ in range(200): Re = max(rho*u*2*g/mu, 1e-9); u = .5*u+.5*np.sqrt(2*dpl/rho/(96/Re*l/(2*g)+1.5))
    return (Q+w*u*g)*60000
print(f"displacement {Vd/1000:.1f} mL/rev; torque {Vd*1e-9*.5e5/2/np.pi:.2f} N.m hydraulic at 0.5 bar")
for nm, mu, rho in (("water", .001, 1000), ("46 cSt oil", .04, 870)):
    for rpm in (100, 300, 600):
        print(f"  {nm:10s} {rpm} rpm: " + "  ".join(f"{p} bar {max(0, Vd*rpm/1e6-slip(p*1e5, mu, rho, CREST_GAP)):5.1f}" for p in (.1, .25, .5, 1)) + "   L/min")
I = np.pi*D_SHAFT**4/64; span = LB+2*(Z_BRG+BRG_W/2)
for p in (.5, 1): F = 74*p*LR/100*.5*2; print(f"  idler side load ~{F:.0f} N at {p} bar -> rod deflection {5/384*F*span**3/(200e3*I):.3f} mm (span {span:.0f})")
F = [p_*.05 for p_ in (bore.area,)][0]; print(f"  total axial thrust at 0.5 bar ~{F:.0f} N over three shafts")
print("\nRESULT:", "ALL CHECKS PASS" if not FAIL else f"{len(FAIL)} FAILED"); sys.exit(bool(FAIL))
