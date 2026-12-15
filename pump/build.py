"""Generate every printed part (STL) and the assembly description (build/assembly.json)."""
import json, os, sys
import numpy as np
import trimesh
from manifold3d import CrossSection, Manifold
from shapely.geometry import Polygon, Point, box
from shapely.geometry.polygon import orient
from shapely.ops import unary_union
from shapely.affinity import rotate as srot, translate as stra
sys.path.insert(0, os.path.dirname(__file__))
from params import *

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SEG = 96

# ---------- 2D helpers ----------
def cs(poly):
    polys = getattr(poly, "geoms", [poly])
    rings = []
    for p in map(orient, polys):    # CrossSection wants outer CCW, holes CW
        rings.append(np.array(p.exterior.coords)[:-1])
        rings += [np.array(i.coords)[:-1] for i in p.interiors]
    return CrossSection(rings)

def disc(x, y, r): return Point(x, y).buffer(r, 64)
def hull(*g): return unary_union(g).convex_hull
def prism(poly, h, z=0.0): return Manifold.extrude(cs(poly), h).translate((0, 0, z))
def cyl(d, h, x=0, y=0, z=0, d2=None, seg=SEG):
    return Manifold.cylinder(h, d / 2, (d if d2 is None else d2) / 2, seg).translate((x, y, z))
def union(items):
    out = Manifold()
    for i in items: out = out + i
    return out

# ---------- screw profiles ----------
N = 2
AL = np.arccos((C*C + R*R - RP*RP) / (2*C*R))
BE = np.arccos((C*C + RP*RP - R*R) / (2*C*RP))
DE = BE - AL
A_CREST = (2*np.pi/N - 2*DE) / 4     # half angle of both crests
A_ROOT = A_CREST + DE

def trochoid(q, th, m=28):
    t = np.linspace(0, th, m)
    x = C*np.cos(t) - q*np.cos(2*t); y = C*np.sin(t) - q*np.sin(2*t)
    return np.hypot(x, y), np.abs(np.arctan2(y, x))

def ring(ro, ri, ho, hi, fr, fa, ext):
    """Closed N-lobe outline; fr, fa = flank radius and half angle, crest to root.
    ext pushes crest out and root in, so that a later inward offset by ext restores the crest."""
    P = []
    for k in range(N):
        c = 2*np.pi*k/N
        P += [(ro+ext, c+a) for a in np.linspace(-ho, ho, 40)]
        P += list(zip(fr, c+fa))
        P += [(ri-ext, c+a) for a in np.linspace(hi, 2*np.pi/N-hi, 40)]
        P += list(zip(fr[::-1], c+2*np.pi/N-fa[::-1]))
    P = np.array(P)
    return Polygon(np.c_[P[:, 0]*np.cos(P[:, 1]), P[:, 0]*np.sin(P[:, 1])])

def profiles(off=FLANK_OFF, thin=THIN):
    pr, pa = trochoid(RP, BE); ir, ia = trochoid(R, AL)
    h = np.pi/N
    A = ring(R, RP, A_CREST, A_ROOT, pr[::-1], A_ROOT-pa[::-1], off)
    B = ring(RP, RI, h-A_ROOT, h-A_CREST, ir[::-1], h-A_CREST-ia[::-1], off)
    if off:
        A, B = (p.buffer(-off, join_style=2, mitre_limit=3) for p in (A, B))
    if thin:
        e = np.degrees(thin/RP)
        A, B = (srot(p, e, origin=(0, 0)).intersection(srot(p, -e, origin=(0, 0))) for p in (A, B))
    return A.simplify(0.003), B.simplify(0.003)

def section(q, A, B, side=1):
    """World-frame power and idler sections for power angle q (radians)."""
    return (srot(A, np.degrees(q), origin=(0, 0)),
            stra(srot(B, 180+180/N-np.degrees(q), origin=(0, 0)), side*C, 0))

def rotor(poly, crest, hand, step=0.6):
    m = Manifold.extrude(cs(poly), LR, int(LR/step), hand*360*LR/LEAD)
    ch = 0.5
    env = (cyl(2*crest-2*ch+.02, ch, d2=2*crest+.02, seg=256) + cyl(2*crest+.02, LR-2*ch, z=ch, seg=256)
           + cyl(2*crest+.02, ch, z=LR-ch, d2=2*crest-2*ch+.02, seg=256))
    land = 15.0
    bore = cyl(D_LAND, LR+2, z=-1) + cyl(D_LAND+.5, LR-2*land-.5, z=land+.25)
    bore += cyl(D_LAND, .25, z=land, d2=D_LAND+.5) + cyl(D_LAND+.5, .25, z=LR-land-.25, d2=D_LAND)
    for z0, d1, d2 in ((-.01, D_LAND+1.6, D_LAND), (LR-.79, D_LAND, D_LAND+1.6)):
        bore += cyl(d1, .8, z=z0, d2=d2)
    return (m ^ env) - bore

# ---------- housing ----------
BORES = [(0, 0, R), (C, 0, RP), (-C, 0, RP)]
OUTLINE = hull(*[disc(x, y, 7) for x, y in RODS], *[disc(sx*38, sy*21, 5) for sx in (1, -1) for sy in (1, -1)])
BORE2D = unary_union([Point(x, y).buffer(r+CREST_GAP, 128) for x, y, r in BORES])
HULL2D = hull(*[Point(x, y).buffer(r, 128) for x, y, r in BORES])

def fixings(h, z=0, dowel_z=()):
    m = union(cyl(D_ROD, h+2, x, y, z-1, seg=48) for x, y in RODS)
    for dz, dh in dowel_z:
        m += union(cyl(D_DOWEL, dh, x, y, dz, seg=48) for x, y in DOWELS)
    return m

def body():
    m = prism(OUTLINE, LB) - prism(BORE2D, LB+2, -1) - fixings(LB, 0, ((-.01, 8.5), (LB-8.49, 8.5)))
    for zc in (PLENUM, LB-PLENUM):
        t = hull(disc(0, 0, PORT_R), Point(0, 0)).union(
            Polygon([(-PORT_R*.7071, PORT_R*.7071), (PORT_R*.7071, PORT_R*.7071), (0, PORT_R*1.4142)]))
        t = t.intersection(box(-20, -20, 20, 7.2))
        # local 2D (x, y) -> world (x, z), extruded along -y from the top flat
        p = Manifold.extrude(cs(t), Y_TOP).rotate((90, 0, 0)).translate((0, Y_TOP+1, zc))
        m -= p
        for sx in (1, -1):
            m -= cyl(D_INSERT, 8).rotate((90, 0, 0)).translate((sx*INSERT_X, Y_TOP+.01, zc))
    return m

FOOT_Y, FOOT_X = -41.0, 74.0
def plate():
    foot = box(-FOOT_X, FOOT_Y, FOOT_X, FOOT_Y+8)
    web = hull(box(-58, FOOT_Y, 58, FOOT_Y+8), box(-47, -20, 47, -10))
    m = prism(unary_union([OUTLINE, foot, web]), T_PLATE)
    g = HULL2D.buffer(GROOVE_OFF+GROOVE_W/2, 64).difference(HULL2D.buffer(GROOVE_OFF-GROOVE_W/2, 64))
    m -= prism(g, GROOVE_D+.01, -.01)
    for x, y, _ in BORES:
        m -= cyl(D_SHAFT+.6, T_PLATE+2, x, y, -1)
        m -= cyl(D_GLAND, T_PLATE, x, y, T_THROAT)
        m -= cyl(D_BRG_POCKET, T_PLATE, x, y, T_THROAT+T_GLAND)
    m -= fixings(T_PLATE, 0, ((-.01, 8.5),))
    for sx in (1, -1):
        m -= cyl(5.5, 12, seg=48).rotate((90, 0, 0)).translate((sx*66, FOOT_Y+10, T_PLATE/2))
    return m

def cover(h, inner, shaft_hole):
    """Open side (z=0) sits on the plate outer face; prints closed end down."""
    m = prism(OUTLINE, h) - prism(inner, h-3+.01, -.01) - fixings(h)
    m -= union(cyl(11.4, 8, x, y, -.01) for x, y in RODS)
    if shaft_hole: m -= cyl(D_SHAFT+.6, h+2, z=-1)
    return m

# ---------- small parts ----------
def follower():
    m = cyl(BRG_OD-.05, T_FOL) - cyl(18.6, 2, z=T_FOL-1.0) - cyl(D_SHAFT+.6, 9, z=-1)
    return m
def spacer(): return cyl(12.6, SPACER_L) - cyl(D_SHAFT+.2, 9, z=-1)

def gear2d():
    pa = np.radians(GPA); rp = GZ*GM/2; rb = rp*np.cos(pa); ra = rp+GM; rf = rp-1.25*GM
    inv = lambda a: np.tan(a)-a
    half = np.pi/(2*GZ) - BACKLASH/4/rp     # half tooth angle at pitch, each gear gives up half the backlash
    rr = np.linspace(max(rb, rf), ra, 14)
    an = half + inv(pa) - inv(np.arccos(np.clip(rb/rr, -1, 1)))
    P = []
    for k in range(GZ):
        c = 2*np.pi*k/GZ
        pts = [(rf, -an[0])] + list(zip(rr, -an)) + list(zip(rr[::-1], an[::-1])) + [(rf, an[0])]
        P += [(r*np.cos(c+a), r*np.sin(c+a)) for r, a in pts]
    return Polygon(P).buffer(0)

def grub_cuts(z, r_out, top):
    m = Manifold()
    for a in (0, 90):
        s = cyl(3.3, r_out+2, seg=32).rotate((0, 90, 0))
        s += Manifold.cube((2.7, 5.75, top-z+3.0)).translate((7.0, -5.75/2, -3.0))
        m += s.rotate((0, 0, a+45)).translate((0, 0, z))
    return m

def gear(hand, phase):
    g = cs(gear2d()); tw = np.degrees(np.tan(np.radians(GBETA))*(GW/2)/RP)*hand
    lo = Manifold.extrude(g, GW/2, 12, tw)
    hi = Manifold.extrude(g.rotate(tw), GW/2, 12, -tw).translate((0, 0, GW/2))
    m = (lo+hi).rotate((0, 0, phase)) + cyl(HUB_OD, HUB_L+.01, z=GW-.01)
    m -= cyl(D_LAND, 60, z=-5) + grub_cuts(GW+HUB_L/2, HUB_OD/2, GW+HUB_L)
    # timing pointer notch on the hub rim
    m -= Manifold.cube((4, 1, 2)).translate((HUB_OD/2-3, -.5, GW+HUB_L-1.5)).rotate((0, 0, 225))
    return m

def port_fitting():
    """Flange face at z=0, hose barb along +z. Flange local y maps to pump z."""
    fl = box(-20, -12.5, 20, 12.5).buffer(-3).buffer(3)
    m = prism(fl, 5) + cyl(22, 5, z=5, d2=17.5) + cyl(17.5, 30, z=10)
    for i in range(4): m += cyl(17.5, 1.4, z=14.1+6*i, d2=HOSE_ID+1.2) + cyl(HOSE_ID+1.2, 4.5, z=15.49+6*i, d2=17.5)
    m -= cyl(2*PORT_R, 60, z=-1)
    m -= cyl(20.8, 1.55, z=-.01) - cyl(15.8, 3, z=-1)
    for sx in (1, -1):
        m -= cyl(3.4, 9, sx*INSERT_X, 0, -1, seg=32)
        m -= cyl(6.4, 30, sx*INSERT_X, 0, 5, seg=48)
    return m

def crank():
    m = prism(hull(disc(0, 0, 14), disc(65, 0, 9)), 8) + cyl(28, 16)
    m -= cyl(D_LAND, 40, z=-5) + grub_cuts(11, 14, 16) + cyl(5.3, 20, 65, 0, -1, seg=48)
    m -= prism(stra(Polygon([(4.1/np.cos(np.pi/6)*np.cos(a), 4.1/np.cos(np.pi/6)*np.sin(a))
               for a in np.arange(6)*np.pi/3]), 65, 0), 4.5, -.01)
    return m
def knob():
    return cyl(20, 2, d2=24) + cyl(24, 30, z=2) + cyl(24, 3, z=32, d2=18) - cyl(5.5, 50, z=-1, seg=48) \
        - cyl(10.5, 6, z=30.01, seg=48)

def coupon():
    """Fit test: bearing pocket + gland + throat, shaft land, dowel, M5 rod, insert, O-ring groove width."""
    m = prism(box(-14, -14, 44, 14).buffer(-3).buffer(3), 12)
    m -= cyl(D_SHAFT+.6, 20, z=-1) + cyl(D_GLAND, 20, z=2) + cyl(D_BRG_POCKET, 20, z=2+T_GLAND)
    m -= cyl(D_LAND, 20, 23, 5, -1) + cyl(D_DOWEL, 20, 36, 7, -1, seg=48) + cyl(D_INSERT, 20, 36, -1, -1, seg=48)
    m -= cyl(D_ROD, 20, 36, -9, -1, seg=48)
    m -= prism(box(16, -11, 30, -11+GROOVE_W), GROOVE_D, -.01)
    return m

# ---------- bought parts (for checks and renders only) ----------
def tube(od, idd, h): return cyl(od, h) - cyl(idd, h+2, z=-1)
def oring(idd, c): return Manifold.revolve(CrossSection.circle(c/2, 24).translate((idd/2+c/2, 0)), 96)
def face_oring():
    path = HULL2D.buffer(GROOVE_OFF, 64)
    return prism(path.buffer(SEAL_CS/2, 32).difference(path.buffer(-SEAL_CS/2, 32)), GROOVE_D)
def nut(): return Manifold.cylinder(4, 8/np.sqrt(3), -1, 6) - cyl(5, 6, z=-1, seg=48)

Z0_SHAFT, L_IDLER, L_POWER = -26.0, 250.0, 300.0
L_ROD, Z0_ROD = 280.0, -(T_PLATE+FCAP_H) - 8.5

def all_parts():
    A, B = profiles()
    inner_g = hull(*[disc(x, 0, RP+GM+1.2) for x in (-C, 0, C)])
    inner_f = hull(*[disc(x, 0, COL_OD/2+2) for x in (-C, 0, C)])
    printed = dict(
        rotor_power=rotor(A, R, -1), rotor_idler=rotor(B, RP, +1), body=body(), end_plate=plate(),
        gear_cover=cover(GCOV_H, inner_g, True), far_cap=cover(FCAP_H, inner_f, False),
        seal_follower=follower(), bearing_spacer=spacer(), gear_power=gear(+1, 0), gear_idler=gear(-1, 180/GZ),
        port_fitting=port_fitting(), crank_arm=crank(), crank_knob=knob(), fit_coupon=coupon())
    bought = dict(
        shaft_idler=cyl(D_SHAFT, L_IDLER), shaft_power=cyl(D_SHAFT, L_POWER),
        bearing_6900=tube(BRG_OD, D_SHAFT, BRG_W), collar_10mm=tube(COL_OD, D_SHAFT, COL_W),
        oring_10x2=oring(D_SHAFT-.1, 1.85), oring_70x2=face_oring(), oring_16x2=oring(16, 2.0),
        rod_M5=cyl(5, L_ROD, seg=32), nut_M5=nut(), dowel_4x16=cyl(4, 16, seg=32))
    return printed, bought

def assembly():
    """(instance name, part, 4x4, spin) ; spin = +1/-1 about its own shaft, else 0."""
    out = []
    def T(x=0, y=0, z=0, r=None):
        M = np.eye(4) if r is None else r.copy(); M[:3, 3] = (x, y, z); return M
    def rot(axis, deg): return trimesh.transformations.rotation_matrix(np.radians(deg), axis)
    flip = rot((0, 1, 0), 180)
    add = lambda n, p, M, s=0: out.append((n, p, M, s))
    add("body", "body", T())
    for end, base, Rm, sg in (("gear", LB, np.eye(4), 1), ("far", 0.0, flip, -1)):
        add(f"plate_{end}", "end_plate", T(z=base, r=Rm)); add(f"face_oring_{end}", "oring_70x2", T(z=base, r=Rm))
        for i, x in enumerate((0, C, -C)):
            sp = 1 if x == 0 else -1
            P = lambda z: T(x, 0, base+sg*z, Rm)
            add(f"seal_{end}_{i}", "oring_10x2", P(T_THROAT+T_GLAND/2))
            add(f"follower_{end}_{i}", "seal_follower", P(T_THROAT+T_GLAND))
            add(f"bearing_{end}_{i}", "bearing_6900", P(Z_BRG))
            add(f"spacer_{end}_{i}", "bearing_spacer", P(Z_BRG+BRG_W), sp)
            add(f"collar_{end}_{i}", "collar_10mm", P(T_PLATE+1.5), sp)
        for i, (x, y) in enumerate(RODS):
            add(f"nut_in_{end}_{i}", "nut_M5", T(x, y, base+sg*T_PLATE, Rm))
            add(f"nut_out_{end}_{i}", "nut_M5", T(x, y, base+sg*(T_PLATE+(GCOV_H if sg > 0 else FCAP_H)), Rm))
        for i, (x, y) in enumerate(DOWELS): add(f"dowel_{end}_{i}", "dowel_4x16", T(x, y, base-8))
    add("rotor_power", "rotor_power", T(z=PLENUM), 1)
    R0 = rot((0, 0, 1), 180+180/N)
    for i, x in enumerate((C, -C)):
        add(f"rotor_idler_{i}", "rotor_idler", T(x, 0, PLENUM, R0), -1)
        add(f"shaft_idler_{i}", "shaft_idler", T(x, 0, Z0_SHAFT), -1)
        add(f"gear_idler_{i}", "gear_idler", T(x, 0, LB+T_PLATE+GEAR_Z), -1)
    add("shaft_power", "shaft_power", T(z=Z0_SHAFT), 1)
    add("gear_power", "gear_power", T(z=LB+T_PLATE+GEAR_Z), 1)
    add("gear_cover", "gear_cover", T(z=LB+T_PLATE)); add("far_cap", "far_cap", T(z=-T_PLATE, r=flip))
    for i, (x, y) in enumerate(RODS): add(f"rod_{i}", "rod_M5", T(x, y, Z0_ROD))
    up = rot((1, 0, 0), -90)
    for n, z in (("suction", LB-PLENUM), ("discharge", PLENUM)):
        add(f"port_{n}", "port_fitting", T(0, Y_TOP, z, up)); add(f"port_oring_{n}", "oring_16x2", T(0, Y_TOP+.775, z, up))
    return out

def explode(name, part, z):
    """(y, z) offset of an instance in the exploded view; used by Blender and the web viewer."""
    g = 1 if z > LB/2 else -1
    if part == "port_fitting": return (75, 0)
    if part == "oring_16x2": return (38, 0)
    if part == "nut_M5": return (0, g*(120 if "_in_" in name else 290 if g > 0 else 225))
    table = dict(dowel_4x16=25, oring_70x2=45, end_plate=85, oring_10x2=110, seal_follower=122, bearing_6900=138,
                 bearing_spacer=152, collar_10mm=168, gear_power=195, gear_idler=195, gear_cover=265, far_cap=205)
    return (0, g*table.get(part, 0))

def instances():
    return [dict(name=n, part=p, M=np.asarray(M).tolist(), spin=s, explode=explode(n, p, M[2, 3]))
            for n, p, M, s in assembly()]

# STL orientation on the bed (parts not listed print as modelled)
PRINT_FLIP = {"gear_cover", "far_cap", "crank_knob"}

def to_mesh(m):
    k = m.to_mesh(); return trimesh.Trimesh(k.vert_properties[:, :3], k.tri_verts, process=False)

if __name__ == "__main__":
    printed, bought = all_parts()
    for d in ("stl", "build"): os.makedirs(os.path.join(ROOT, d), exist_ok=True)
    for grp, dd in ((printed, "stl"), (bought, "build")):
        for n, m in grp.items():
            to_mesh(m).export(os.path.join(ROOT, "build", n+".ply"))
            if dd == "stl":
                q = m.rotate((180, 0, 0)) if n in PRINT_FLIP else m
                b = q.bounding_box(); q = q.translate((-(b[0]+b[3])/2, -(b[1]+b[4])/2, -b[2]))
                to_mesh(q).export(os.path.join(ROOT, "stl", n+".stl"))
                print(f"{n:16s} {b[3]-b[0]:6.1f} x {b[4]-b[1]:6.1f} x {b[5]-b[2]:6.1f}  {m.volume()/1000:7.1f} cm3  {m.num_tri()} tris  {m.status()}  bodies={len(m.decompose())}")
    json.dump(dict(printed=list(printed), parts=instances()), open(os.path.join(ROOT, "build", "assembly.json"), "w"))
