"""Build the animated Blender assembly and the pictures in renders/.

    blender --background --factory-startup --python pump/blender_scene.py

Run build.py first. Writes screw_pump.blend, where 1 unit = 1 mm. In that file:
    - press play to turn the screws
    - select PUMP and drag its "explode" property from 0 to 1
    - enable the "Cutaway" modifier on the housing parts for a section view
"""

import json
import math
import os

import bpy
from mathutils import Matrix, Vector

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TURN_FRAMES = 120

# Parts opened up by the cutaway. Shafts, screws, bearings and gears stay whole.
HOUSING = {
    "body",
    "end_plate",
    "gear_cover",
    "far_cap",
    "oring_70x2",
    "seal_follower",
    "oring_10x2",
}

with open(os.path.join(ROOT, "build", "assembly.json")) as f:
    DATA = json.load(f)

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.unit_settings.system = "METRIC"
scene.unit_settings.scale_length = 0.001
scene.unit_settings.length_unit = "MILLIMETERS"

collections = {}
for name in ("Printed", "Hardware", "Helpers"):
    collections[name] = bpy.data.collections.new(name)
    scene.collection.children.link(collections[name])


# ------------------------------------------------------------------------------------------
# Materials and meshes
# ------------------------------------------------------------------------------------------


def material(name, colour, metallic=0.0, roughness=0.45):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    shader = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    shader.inputs["Base Color"].default_value = (*colour, 1)
    shader.inputs["Metallic"].default_value = metallic
    shader.inputs["Roughness"].default_value = roughness
    mat.diffuse_color = (*colour, 1)  # colour in the solid viewport
    return mat


MATERIALS = dict(
    housing=material("Housing", (0.10, 0.22, 0.36)),
    cover=material("Covers", (0.045, 0.05, 0.06)),
    power=material("Power rotor", (0.85, 0.22, 0.04)),
    idler=material("Idler rotor", (0.90, 0.58, 0.08)),
    small=material("Small prints", (0.75, 0.75, 0.72)),
    port=material("Ports", (0.30, 0.50, 0.58)),
    steel=material("Steel", (0.62, 0.63, 0.65), 1, 0.28),
    rubber=material("O-ring", (0.012, 0.012, 0.012), 0, 0.6),
)
PART_MATERIAL = dict(
    body="housing",
    end_plate="housing",
    gear_cover="cover",
    far_cap="cover",
    rotor_power="power",
    gear_power="power",
    rotor_idler="idler",
    gear_idler="idler",
    port_fitting="port",
)


def material_for(part):
    if part in PART_MATERIAL:
        return MATERIALS[PART_MATERIAL[part]]
    if part.startswith("oring"):
        return MATERIALS["rubber"]
    return MATERIALS["small" if part in DATA["printed"] else "steel"]


meshes = {}


def mesh_for(part):
    """Import a part once and share its mesh between all copies."""
    if part not in meshes:
        bpy.ops.wm.ply_import(filepath=os.path.join(ROOT, "build", part + ".ply"))
        imported = bpy.context.object
        mesh = imported.data
        mesh.name = part
        mesh.materials.clear()
        mesh.materials.append(material_for(part))
        mesh.shade_smooth()
        mesh.set_sharp_from_angle(angle=math.radians(28))
        bpy.data.objects.remove(imported)
        meshes[part] = mesh
    return meshes[part]


def add_helper(name, data=None):
    obj = bpy.data.objects.new(name, data)
    collections["Helpers"].objects.link(obj)
    return obj


# ------------------------------------------------------------------------------------------
# Rig: one empty for the whole pump, one per shaft
# ------------------------------------------------------------------------------------------

root = add_helper("PUMP")
root.empty_display_size = 60
# Pump (x, y, z) becomes world (Y, Z, X): shafts horizontal, ports up, feet on the floor.
root.matrix_world = Matrix(((0, 0, 1, -100), (1, 0, 0, 0), (0, 1, 0, 41), (0, 0, 0, 1)))
root["explode"] = 0.0
root.id_properties_ui("explode").update(min=0.0, max=1.0, description="0 assembled, 1 exploded")

spinners = {}  # by x position of the shaft
for x in sorted({round(item["M"][0][3]) for item in DATA["parts"] if item["spin"]}):
    spinner = add_helper(f"SPIN_{x:+d}")
    spinner.parent = root
    spinner.location = (x, 0, 0)
    spinner.empty_display_size = 20
    # The power screw turns clockwise seen from the gear end, the idlers the other way.
    direction = -1 if x == 0 else 1
    for frame, angle in ((1, 0), (TURN_FRAMES + 1, 2 * math.pi * direction)):
        spinner.rotation_euler = (0, 0, angle)
        spinner.keyframe_insert("rotation_euler", index=2, frame=frame)
    for curve in spinner.animation_data.action.layers[0].strips[0].channelbags[0].fcurves:
        for key in curve.keyframe_points:
            key.interpolation = "LINEAR"
    spinners[x] = spinner

# Box covering the upper half of the pump (y > 0), subtracted by the Cutaway modifiers.
half_x, height, half_z = 200, 200, 900
box = bpy.data.meshes.new("cutbox")
box.from_pydata(
    [(x, y, z) for x in (-half_x, half_x) for y in (0, height) for z in (-half_z, half_z)],
    [],
    [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)],
)
cut_box = add_helper("CUT_BOX", box)
cut_box.parent = root
cut_box.hide_render = True
cut_box.display_type = "WIRE"
cut_box.hide_set(True)


# ------------------------------------------------------------------------------------------
# Parts
# ------------------------------------------------------------------------------------------


def drive_explode(obj, axis, distance):
    """Make obj slide by distance along one axis as PUMP's "explode" goes from 0 to 1."""
    if not distance:
        return
    start = obj.location[axis]
    driver = obj.driver_add("location", axis).driver
    driver.type = "SCRIPTED"
    variable = driver.variables.new()
    variable.name = "e"
    variable.targets[0].id = root
    variable.targets[0].data_path = '["explode"]'
    # Simple arithmetic only, so it works without allowing scripts in the file.
    driver.expression = f"{start:.4f}+{distance:.2f}*e"


parts = []  # (object, part name)
for item in DATA["parts"]:
    part = item["part"]
    obj = bpy.data.objects.new(item["name"], mesh_for(part))
    collections["Printed" if part in DATA["printed"] else "Hardware"].objects.link(obj)

    matrix = Matrix(item["M"])
    if item["spin"]:
        x = matrix[0][3]
        obj.parent = spinners[round(x)]
        matrix = Matrix.Translation((-x, 0, 0)) @ matrix
    else:
        obj.parent = root
    obj.matrix_basis = matrix

    shift_y, shift_z = item["explode"]
    drive_explode(obj, 1, shift_y)
    drive_explode(obj, 2, shift_z)

    if part in HOUSING:
        cutaway = obj.modifiers.new("Cutaway", "BOOLEAN")
        cutaway.object = cut_box
        cutaway.operation = "DIFFERENCE"
        cutaway.solver = "MANIFOLD"
        cutaway.show_viewport = cutaway.show_render = False
    parts.append((obj, part))


# ------------------------------------------------------------------------------------------
# Floor, light and camera
# ------------------------------------------------------------------------------------------

floor = bpy.data.meshes.new("floor")
floor.from_pydata(
    [(-4000, -4000, 0), (4000, -4000, 0), (4000, 4000, 0), (-4000, 4000, 0)], [], [(0, 1, 2, 3)]
)
floor.materials.append(material("Floor", (0.62, 0.63, 0.64), 0, 0.8))
add_helper("FLOOR", floor)

world = bpy.data.worlds.new("W")
scene.world = world
world.use_nodes = True
background = next(n for n in world.node_tree.nodes if n.type == "BACKGROUND")
background.inputs[0].default_value = (0.85, 0.9, 1, 1)
background.inputs[1].default_value = 0.55


def aim(obj, target):
    obj.rotation_euler = (Vector(target) - obj.location).to_track_quat("-Z", "Y").to_euler()


# Energies look huge because the scene is in millimetres.
for location, energy, size in (((-300, -700, 900), 9e6, 500), ((700, 500, 700), 4e6, 600)):
    lamp = bpy.data.lights.new("Key", "AREA")
    lamp.energy = energy
    lamp.size = size
    lamp_obj = add_helper("Key", lamp)
    lamp_obj.location = location
    aim(lamp_obj, (0, 0, 40))

camera = add_helper("Cam", bpy.data.cameras.new("Cam"))
camera.data.clip_start = 1
camera.data.clip_end = 20000
camera.data.lens = 50
scene.camera = camera


def look(location, target):
    camera.location = location
    aim(camera, target)


# ------------------------------------------------------------------------------------------
# Renders
# ------------------------------------------------------------------------------------------

scene.render.engine = "CYCLES"
scene.cycles.device = "CPU"
scene.cycles.samples = 64
scene.cycles.use_denoising = True
scene.render.resolution_x, scene.render.resolution_y = 1600, 1000
scene.view_settings.view_transform = "AgX"
scene.render.fps = 30
scene.frame_start, scene.frame_end = 1, TURN_FRAMES
scene.frame_set(1)


def hidden(obj, part, exploded, section):
    """Leave out parts that would float in the air or block the view."""
    if part in ("port_fitting", "oring_16x2"):
        return section
    above_cut = obj.matrix_basis[1][3] > 1
    if part == "nut_M5":
        return section and above_cut
    if part == "rod_M5":
        return exploded or (section and above_cut)
    return False


def shot(name, explode=0.0, section=False):
    root["explode"] = explode
    root.update_tag()
    for obj, part in parts:
        obj.hide_render = hidden(obj, part, explode > 0, section)
        if part in HOUSING:
            obj.modifiers["Cutaway"].show_render = section
    scene.render.filepath = os.path.join(ROOT, "renders", name + ".png")
    bpy.ops.render.render(write_still=True)


os.makedirs(os.path.join(ROOT, "renders"), exist_ok=True)
look((60, -330, 560), (15, 0, 20))
shot("cutaway", section=True)
look((-560, -1250, 700), (25, 0, 45))
shot("exploded", explode=1.0)
look((-330, -560, 330), (10, 0, 35))
shot("assembled")  # last, so the file is saved whole and assembled

scene.render.filepath = "//renders/"  # keep local paths out of the saved file
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(ROOT, "screw_pump.blend"), compress=True)
