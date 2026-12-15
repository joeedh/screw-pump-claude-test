"""blender --background --factory-startup --python pump/blender_scene.py
Builds screw_pump.blend (1 unit = 1 mm) and renders/. Run build.py first.
In the file: press play to spin; select PUMP and drag its "explode" property (0..1);
enable the "Cutaway" modifiers on the housing parts for a section view."""
import bpy, json, math, os
from mathutils import Matrix, Vector
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
D = json.load(open(os.path.join(ROOT, "build", "assembly.json")))
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.unit_settings.system = "METRIC"; sc.unit_settings.scale_length = 0.001; sc.unit_settings.length_unit = "MILLIMETERS"

def mat(name, col, metal=0.0, rough=0.45):
    m = bpy.data.materials.new(name); m.use_nodes = True
    n = next(x for x in m.node_tree.nodes if x.type == "BSDF_PRINCIPLED")
    n.inputs["Base Color"].default_value = (*col, 1); n.inputs["Metallic"].default_value = metal
    n.inputs["Roughness"].default_value = rough; m.diffuse_color = (*col, 1); return m
M = dict(body=mat("Housing", (.10, .22, .36)), cover=mat("Covers", (.045, .05, .06)), power=mat("Power rotor", (.85, .22, .04)),
         idler=mat("Idler rotor", (.90, .58, .08)), small=mat("Small prints", (.75, .75, .72)), port=mat("Ports", (.30, .50, .58)),
         steel=mat("Steel", (.62, .63, .65), 1, .28), rubber=mat("O-ring", (.012, .012, .012), 0, .6))
def pick(p):
    if p in ("body", "end_plate"): return M["body"]
    if p in ("gear_cover", "far_cap"): return M["cover"]
    if p in ("rotor_power", "gear_power"): return M["power"]
    if p in ("rotor_idler", "gear_idler"): return M["idler"]
    if p == "port_fitting": return M["port"]
    if p.startswith("oring"): return M["rubber"]
    return M["small"] if p in D["printed"] else M["steel"]

meshes = {}
def mesh(p):
    if p not in meshes:
        bpy.ops.wm.ply_import(filepath=os.path.join(ROOT, "build", p+".ply")); o = bpy.context.object
        me = o.data; me.name = p; me.materials.clear(); me.materials.append(pick(p))
        me.shade_smooth(); me.set_sharp_from_angle(angle=math.radians(28)); bpy.data.objects.remove(o); meshes[p] = me
    return meshes[p]

cols = {}
for n in ("Printed", "Hardware", "Helpers"):
    cols[n] = bpy.data.collections.new(n); sc.collection.children.link(cols[n])
root = bpy.data.objects.new("PUMP", None); cols["Helpers"].objects.link(root); root.empty_display_size = 60
# pump (x, y, z) -> world (Y, Z, X): axis horizontal, ports up, resting on its feet
root.matrix_world = Matrix(((0, 0, 1, -100), (1, 0, 0, 0), (0, 1, 0, 41), (0, 0, 0, 1)))
root["explode"] = 0.0; root.id_properties_ui("explode").update(min=0.0, max=1.0, description="0 assembled, 1 exploded")
spin = {}
for x in (0, 28, -28):
    e = bpy.data.objects.new(f"SPIN_{x:+d}", None); cols["Helpers"].objects.link(e); e.parent = root; e.location = (x, 0, 0); e.empty_display_size = 20
    s = -1 if x == 0 else 1            # power rotor clockwise seen from the gear end
    for f, a in ((1, 0), (121, 2*math.pi*s)): e.rotation_euler = (0, 0, a); e.keyframe_insert("rotation_euler", index=2, frame=f)
    act = e.animation_data.action
    for fc in act.layers[0].strips[0].channelbags[0].fcurves:
        for k in fc.keyframe_points: k.interpolation = "LINEAR"
    spin[x] = e

def explode(n, p, z):
    g = 1 if z > 87 else -1
    if p == "body": return (0, 0)
    if p.startswith("port"): return (75 if p == "port_fitting" else 0, 0)
    if p == "oring_16x2": return (38, 0)
    table = dict(dowel_4x16=25, oring_70x2=45, end_plate=85, oring_10x2=110, seal_follower=122, bearing_6900=138,
                 bearing_spacer=152, collar_10mm=168, gear_power=195, gear_idler=195, gear_cover=265, far_cap=205)
    if p in table: return (0, g*table[p])
    if p == "nut_M5": return (0, g*(120 if "_in_" in n else 290 if g > 0 else 225))
    if p.startswith(("rotor", "shaft")): return (0, 0)
    return (0, 0)
def drive(o, idx, k):
    if not k: return
    d = o.driver_add("location", idx).driver; base = o.location[idx]; d.type = "SCRIPTED"
    v = d.variables.new(); v.name = "e"; v.targets[0].id = root; v.targets[0].data_path = '["explode"]'
    d.expression = f"{base:.4f}+{k:.2f}*e"

box = bpy.data.meshes.new("cutbox"); X, Y, Z = 200, 200, 900
box.from_pydata([(x, y, z) for x in (-X, X) for y in (0, Y) for z in (-Z, Z)], [],
                [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)])
cut = bpy.data.objects.new("CUT_BOX", box); cols["Helpers"].objects.link(cut); cut.parent = root; cut.hide_render = True; cut.display_type = "WIRE"; cut.hide_set(True)
HOUSE = {"body", "end_plate", "gear_cover", "far_cap", "oring_70x2", "seal_follower", "oring_10x2"}
objs = []
for q in D["parts"]:
    o = bpy.data.objects.new(q["name"], mesh(q["part"])); cols["Printed" if q["part"] in D["printed"] else "Hardware"].objects.link(o)
    T = Matrix(q["M"])
    if q["spin"]:
        e = spin[int(round(T[0][3]))]; o.parent = e; T = Matrix.Translation((-T[0][3], 0, 0)) @ T
    else: o.parent = root
    o.matrix_basis = T
    ey, ez = explode(q["name"], q["part"], q["M"][2][3]); drive(o, 1, ey); drive(o, 2, ez)
    if q["part"] in HOUSE:
        m = o.modifiers.new("Cutaway", "BOOLEAN"); m.object = cut; m.operation = "DIFFERENCE"; m.solver = "MANIFOLD"
        m.show_viewport = m.show_render = False
    objs.append((o, q["part"]))

# studio
fl = bpy.data.meshes.new("floor"); fl.from_pydata([(-4000, -4000, 0), (4000, -4000, 0), (4000, 4000, 0), (-4000, 4000, 0)], [], [(0, 1, 2, 3)])
fo = bpy.data.objects.new("FLOOR", fl); cols["Helpers"].objects.link(fo); fl.materials.append(mat("Floor", (.62, .63, .64), 0, .8))
w = bpy.data.worlds.new("W"); sc.world = w; w.use_nodes = True
bg = next(n for n in w.node_tree.nodes if n.type == "BACKGROUND"); bg.inputs[0].default_value = (.85, .9, 1, 1); bg.inputs[1].default_value = .55
for loc, e, s in (((-300, -700, 900), 9e6, 500), ((700, 500, 700), 4e6, 600)):
    l = bpy.data.lights.new("Key", "AREA"); l.energy = e; l.size = s; lo = bpy.data.objects.new("Key", l); cols["Helpers"].objects.link(lo)
    lo.location = loc; lo.rotation_euler = (Vector((0, 0, 40))-Vector(loc)).to_track_quat("-Z", "Y").to_euler()
cam = bpy.data.objects.new("Cam", bpy.data.cameras.new("Cam")); cols["Helpers"].objects.link(cam); sc.camera = cam
cam.data.clip_end = 20000; cam.data.clip_start = 1
def look(loc, tgt, lens):
    cam.location = loc; cam.rotation_euler = (Vector(tgt)-Vector(loc)).to_track_quat("-Z", "Y").to_euler(); cam.data.lens = lens
sc.render.engine = "CYCLES"; sc.cycles.samples = 64; sc.cycles.use_denoising = True; sc.cycles.device = "CPU"
sc.render.resolution_x, sc.render.resolution_y = 1600, 1000; sc.view_settings.view_transform = "AgX"; sc.view_settings.exposure = 0.0
sc.frame_start, sc.frame_end = 1, 120; sc.render.fps = 30; sc.frame_set(1)
os.makedirs(os.path.join(ROOT, "renders"), exist_ok=True)
def shot(n, e=0.0, section=False):
    root["explode"] = e; root.update_tag()
    for o, p in objs:
        if "Cutaway" in o.modifiers: o.modifiers["Cutaway"].show_render = section
        if p in ("port_fitting", "oring_16x2"): o.hide_render = section
        if p in ("rod_M5",): o.hide_render = e > 0
        if p == "nut_M5" and section: o.hide_render = o.matrix_basis[1][3] > 1
        elif p == "nut_M5": o.hide_render = False
        if p == "rod_M5" and section: o.hide_render = o.matrix_basis[1][3] > 1
    sc.render.filepath = os.path.join(ROOT, "renders", n+".png"); bpy.ops.render.render(write_still=True)
look((-330, -560, 330), (10, 0, 35), 50); shot("assembled")
look((60, -330, 560), (15, 0, 20), 50); shot("cutaway", section=True)
look((-560, -1250, 700), (25, 0, 45), 50); shot("exploded", e=1.0)
shot_reset = [setattr(o, "hide_render", False) for o, _ in objs]
for o, _ in objs:
    if "Cutaway" in o.modifiers: o.modifiers["Cutaway"].show_render = False
root["explode"] = 0.0; look((-330, -560, 330), (10, 0, 35), 50)
sc.render.filepath = "//renders/"     # keep local paths out of the saved file
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(ROOT, "screw_pump.blend"), compress=True)
print("SAVED")
