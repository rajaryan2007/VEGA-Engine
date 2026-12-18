"""Builds Lockdown's own models into Assets/Models: the yard, the drone, the two weapons and the effects.

    blender -b --python projects/Lockdown/Tools/blender/build.py

Needs Tools/fetch_assets.py to have run. The yard is made from Tools/layout.py,
the same boxes the scene generator turns into colliders, textured with the
Poly Haven surfaces in .polyhaven/. The weapons are Poly Haven's, taken apart:
the pistol's slide is a model of its own so the game can cycle it. Everything
else is modelled here.

Blender is Z-up and the engine Y-up: an engine point (x, y, z) is (x, -z, y) here,
and the engine's forward (-Z) is Blender's +Y.
"""
import json
import math
import os
import shutil
import sys

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector, noise

TOOLS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, TOOLS)
import layout  # noqa: E402

PROJECT = os.path.normpath(os.path.join(TOOLS, ".."))
PH = os.path.join(PROJECT, ".polyhaven")
OUT = os.path.join(PROJECT, "Assets", "Models")

# Material name -> what the exporter cannot say: an emissive strength.
PATCHES = {}


def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def to_blender(p):
    x, y, z = p
    return Vector((x, -z, y))


# ── materials ────────────────────────────────────────────────────────────────

def principled(name):
    m = bpy.data.materials.get(name)
    if m:
        return m, None
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return m, bsdf


def image(path, colorspace="sRGB"):
    img = bpy.data.images.load(path, check_existing=True)
    img.colorspace_settings.name = colorspace
    return img


def repainted(name, key, tint):
    """The texture set's colour map with its detail kept and its average moved to `tint` (cached beside it)."""
    path = os.path.join(PH, name, f"{key}_diff_2k.jpg")
    if os.path.exists(path):
        return path
    src = image(os.path.join(PH, name, f"{name}_diff_2k.jpg"))
    w, h = src.size
    px = np.empty(w * h * 4, dtype=np.float32)
    src.pixels.foreach_get(px)
    px = px.reshape(-1, 4)
    lum = px[:, :3] @ np.array([0.2126, 0.7152, 0.0722], dtype=np.float32)
    px[:, :3] = np.clip(lum[:, None] / lum.mean() * np.array(tint, dtype=np.float32), 0.0, 1.0)
    out = bpy.data.images.new(key, w, h)
    out.pixels.foreach_set(px.ravel())
    out.filepath_raw = path
    out.file_format = "JPEG"
    out.save()
    return path


def surface(name, tint=None):
    """A Poly Haven texture set as a glTF-exportable material, repainted to `tint` when given."""
    key = name if tint is None else f"{name}_{''.join(f'{round(c * 255):02x}' for c in tint)}"
    m, bsdf = principled(key)
    if bsdf is None:
        return m
    nt = m.node_tree
    base = os.path.join(PH, name, name)
    d = nt.nodes.new("ShaderNodeTexImage")
    d.image = image(base + "_diff_2k.jpg" if tint is None else repainted(name, key, tint))
    nt.links.new(d.outputs["Color"], bsdf.inputs["Base Color"])
    n = nt.nodes.new("ShaderNodeTexImage")
    n.image = image(base + "_nor_gl_2k.jpg", "Non-Color")
    nm = nt.nodes.new("ShaderNodeNormalMap")
    nt.links.new(n.outputs["Color"], nm.inputs["Color"])
    nt.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])
    a = nt.nodes.new("ShaderNodeTexImage")
    a.image = image(base + "_arm_2k.jpg", "Non-Color")
    sep = nt.nodes.new("ShaderNodeSeparateColor")
    nt.links.new(a.outputs["Color"], sep.inputs["Color"])
    nt.links.new(sep.outputs["Green"], bsdf.inputs["Roughness"])
    nt.links.new(sep.outputs["Blue"], bsdf.inputs["Metallic"])
    return m


def flat(name, color, metallic=0.0, roughness=0.5, emissive=None, strength=1.0):
    m, bsdf = principled(name)
    if bsdf is None:
        return m
    bsdf.inputs["Base Color"].default_value = (*color, 1)
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Roughness"].default_value = roughness
    if emissive:
        bsdf.inputs["Emission Color"].default_value = (*emissive, 1)
        bsdf.inputs["Emission Strength"].default_value = 1.0
        PATCHES.setdefault(name, {})["emissive_strength"] = strength
    return m


# ── meshes ───────────────────────────────────────────────────────────────────

def mesh_object(name, bm, material, collection):
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    me.materials.append(material)
    obj = bpy.data.objects.new(name, me)
    collection.objects.link(obj)
    return obj


def box_uvs(bm, tile):
    """Projects each face onto the plane it faces most, in metres per repeat: brick rows stay level."""
    uv = bm.loops.layers.uv.verify()
    for face in bm.faces:
        n = face.normal
        axis = max(range(3), key=lambda i: abs(n[i]))
        for loop in face.loops:
            co = loop.vert.co
            if axis == 2:
                u, v = co.x, co.y
            elif axis == 0:
                u, v = co.y * (1 if n.x > 0 else -1), co.z
            else:
                u, v = co.x * (-1 if n.y > 0 else 1), co.z
            loop[uv].uv = (u / tile, v / tile)


def box_mesh(size, bevel=0.0):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=Vector(size), verts=bm.verts)
    if bevel > 0:
        bmesh.ops.bevel(bm, geom=bm.edges[:] + bm.verts[:], offset=bevel, segments=2, affect="EDGES",
                        profile=0.5)
    return bm


def yard_box(b, collection):
    sx, sy, sz = b.size
    bm = box_mesh((sx, sz, sy), bevel=0.02 if min(b.size) > 0.2 and b.name != "Ground" else 0.0)
    box_uvs(bm, b.tile)
    obj = mesh_object(b.name, bm, surface(b.surface, b.tint), collection)
    obj.location = to_blender(b.center)
    obj.rotation_euler = (0, -math.radians(b.roll), math.radians(b.yaw))
    return obj


def cylinder(radius, depth, segments=24):
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=segments, radius1=radius, radius2=radius, depth=depth)
    return bm


def place(obj, location=(0, 0, 0), rotation=(0, 0, 0), scale=(1, 1, 1)):
    obj.location = location
    obj.rotation_euler = rotation
    obj.scale = scale
    return obj


def collection(name):
    c = bpy.data.collections.new(name)
    bpy.context.scene.collection.children.link(c)
    return c


def join_by_material(col):
    """One object per material: the yard is drawn in a dozen calls instead of one per box."""
    groups = {}
    for obj in list(col.objects):
        if obj.type == "MESH":
            groups.setdefault(obj.data.materials[0].name, []).append(obj)
    for name, objs in groups.items():
        bpy.ops.object.select_all(action="DESELECT")
        for o in objs:
            o.select_set(True)
        bpy.context.view_layer.objects.active = objs[0]
        if len(objs) > 1:
            bpy.ops.object.join()
        objs[0].name = name


# ── export ───────────────────────────────────────────────────────────────────

def patch(path):
    g = json.load(open(path))
    used = set(g.get("extensionsUsed", []))
    for m in g.get("materials", []):
        p = PATCHES.get(m["name"])
        if not p:
            continue
        if "emissive_strength" in p:
            m["emissiveFactor"] = [min(1.0, c) for c in m.get("emissiveFactor", [1, 1, 1])]
            m.setdefault("extensions", {})["KHR_materials_emissive_strength"] = {
                "emissiveStrength": p["emissive_strength"]}
            used.add("KHR_materials_emissive_strength")
    if used:
        g["extensionsUsed"] = sorted(used)
    json.dump(g, open(path, "w"), indent=1)


def export(col, name, extras=False):
    for o in bpy.context.view_layer.objects:
        o.select_set(o.name in col.objects)
    folder = os.path.join(OUT, name)
    # Textures an earlier build wrote and this one does not would otherwise ship with it.
    shutil.rmtree(folder, ignore_errors=True)
    os.makedirs(folder)
    path = os.path.join(folder, name + ".gltf")
    bpy.ops.export_scene.gltf(filepath=path, use_selection=True, export_format="GLTF_SEPARATE",
                              export_texture_dir="textures", export_image_format="AUTO", export_yup=True,
                              export_apply=True, export_cameras=False, export_lights=False, export_extras=extras)
    patch(path)
    print("EXPORTED", path, flush=True)


# ── the yard ─────────────────────────────────────────────────────────────────

def build_yard():
    col = collection("Yard")
    for b in layout.BOXES:
        yard_box(b, col)
    join_by_material(col)
    export(col, "Yard")


# ── props ────────────────────────────────────────────────────────────────────

# Triangles a prop keeps. Poly Haven's are made for close-ups (a road barrier is
# 24k); across a yard on an integrated GPU every one of them is drawn four times
# a frame (depth, colour, two shadow cascades), and the normal maps keep the
# detail the triangles lose.
PROP_TRIANGLES = 2500


def build_props():
    assets = sorted({p.asset for p in layout.PROPS} | {"rollershutter_door"})
    for asset in assets:
        before = set(bpy.data.objects)
        bpy.ops.import_scene.gltf(filepath=os.path.join(PH, asset, asset + ".gltf"))
        meshes = [o for o in set(bpy.data.objects) - before if o.type == "MESH"]
        triangles = sum(sum(len(p.vertices) - 2 for p in o.data.polygons) for o in meshes)
        if triangles > PROP_TRIANGLES:
            for o in meshes:
                decimate = o.modifiers.new("budget", "DECIMATE")
                decimate.ratio = PROP_TRIANGLES / triangles
        col = collection(asset)
        move_to(list(set(bpy.data.objects) - before), col)
        export(col, asset)


# ── the drone ────────────────────────────────────────────────────────────────

ROTOR_OFFSET = 0.42  # from the hull's centre along each diagonal, also in the scene generator


def build_drone():
    col = collection("Drone")
    shell = surface("metal_plate", (0.12, 0.13, 0.15))
    armour = surface("painted_metal_shutter", (0.8, 0.4, 0.05))
    dark = flat("Drone Joints", (0.04, 0.04, 0.045), metallic=0.8, roughness=0.35)
    eye = flat("Drone Eye", (0.05, 0.0, 0.0), roughness=0.1, emissive=(1.0, 0.06, 0.03), strength=10)
    lamp = flat("Drone Lamp", (0.05, 0.0, 0.0), roughness=0.3, emissive=(1.0, 0.1, 0.04), strength=4)
    glass = flat("Drone Lens Ring", (0.02, 0.02, 0.02), metallic=1.0, roughness=0.15)

    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=32, v_segments=16, radius=1.0)
    bmesh.ops.scale(bm, vec=Vector((0.3, 0.38, 0.15)), verts=bm.verts)
    box_uvs(bm, 0.5)
    mesh_object("Hull", bm, shell, col)

    bm = box_mesh((0.26, 0.36, 0.06), bevel=0.015)
    box_uvs(bm, 0.5)
    place(mesh_object("Armour", bm, armour, col), (0, -0.02, 0.13))
    bm = box_mesh((0.36, 0.16, 0.08), bevel=0.012)
    box_uvs(bm, 0.5)
    place(mesh_object("Belly", bm, shell, col), (0, -0.05, -0.12))

    # The sensor eye looks forward (+Y): a dark ring round a red lens.
    place(mesh_object("Eye Ring", cylinder(0.085, 0.07, 32), glass, col), (0, 0.34, 0.0), (math.pi / 2, 0, 0))
    place(mesh_object("Eye", cylinder(0.06, 0.02, 32), eye, col), (0, 0.375, 0.0), (math.pi / 2, 0, 0))

    for side in (-1, 1):
        bm = box_mesh((0.012, 0.22, 0.012))
        place(mesh_object(f"Lamp Strip {side}", bm, lamp, col), (side * 0.285, 0.02, 0.03))

    # Arms from inside the hull out to the motors, along the diagonals.
    reach = ROTOR_OFFSET * math.sqrt(2)
    inner = 0.2
    for i, (sx, sy) in enumerate([(1, 1), (-1, 1), (-1, -1), (1, -1)]):
        bm = box_mesh((reach - inner, 0.055, 0.035), bevel=0.008)
        box_uvs(bm, 0.5)
        mid = (reach + inner) / 2 / math.sqrt(2)
        place(mesh_object(f"Arm {i}", bm, shell, col), (sx * mid, sy * mid, 0.02), (0, 0, math.atan2(sy, sx)))
        cx, cy = sx * ROTOR_OFFSET, sy * ROTOR_OFFSET
        place(mesh_object(f"Motor {i}", cylinder(0.05, 0.08), dark, col), (cx, cy, 0.03))
        bm = bmesh.new()
        bmesh.ops.create_circle(bm, cap_ends=False, segments=48, radius=0.2)
        ring = bmesh.ops.extrude_edge_only(bm, edges=bm.edges[:])
        bmesh.ops.translate(bm, vec=Vector((0, 0, 0.04)),
                            verts=[v for v in ring["geom"] if isinstance(v, bmesh.types.BMVert)])
        bmesh.ops.solidify(bm, geom=bm.faces[:], thickness=0.008)
        place(mesh_object(f"Guard {i}", bm, dark, col), (cx, cy, 0.03))

    # A short gun under the nose, and an antenna.
    place(mesh_object("Gun", cylinder(0.022, 0.22), dark, col), (0, 0.24, -0.16), (math.pi / 2, 0, 0))
    place(mesh_object("Gun Tip", cylinder(0.016, 0.01), lamp, col), (0, 0.355, -0.16), (math.pi / 2, 0, 0))
    place(mesh_object("Antenna", cylinder(0.005, 0.18, 8), dark, col), (0.08, -0.2, 0.24), (0.3, 0, 0))
    export(col, "Drone")

    col = collection("Rotor")
    blade = flat("Rotor Blade", (0.02, 0.02, 0.022), roughness=0.4)
    bm = box_mesh((0.34, 0.035, 0.006))
    for v in bm.verts:  # twist the blade: leading edge up on one side, down on the other
        v.co.z += v.co.x * v.co.y * 0.6
    mesh_object("Blade", bm, blade, col)
    place(mesh_object("Hub", cylinder(0.018, 0.025), blade, col), (0, 0, 0))
    export(col, "Rotor")


# ── weapons ──────────────────────────────────────────────────────────────────

def import_weapon(asset, keep):
    """Imports a Poly Haven weapon and keeps the named objects, muzzle turned to the engine's forward."""
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=os.path.join(PH, asset, asset + ".gltf"))
    objs = {o.name: o for o in set(bpy.data.objects) - before}
    for name, obj in objs.items():
        if name not in keep:
            bpy.data.objects.remove(obj, do_unlink=True)
    kept = [objs[name] for name in keep]
    for obj in kept:
        # The models point their muzzles along +X; the engine's forward is Blender's +Y.
        obj.matrix_world = Matrix.Rotation(math.pi / 2, 4, "Z") @ obj.matrix_world
    return kept


def move_to(objs, col):
    for o in objs:
        for c in o.users_collection:
            c.objects.unlink(o)
        col.objects.link(o)


def build_weapons():
    pistol = import_weapon("service_pistol", ["service_pistol_pistol_a", "service_pistol_slide_a",
                                              "service_pistol_hammer_a", "service_pistol_trigger_a",
                                              "service_pistol_magazine_loaded"])
    body, slide, hammer, trigger, magazine = pistol
    # The file shows the magazine beside the pistol; it goes in the grip.
    magazine.location = (0.0, 0.0, magazine.location.z)
    # The moving parts are models of their own, in the pistol's space: the slide
    # cycles on each shot, the magazine drops out and goes back in on a reload.
    for name, parts in (("Pistol", [body, hammer, trigger]), ("PistolSlide", [slide]),
                        ("PistolMagazine", [magazine])):
        col = collection(name)
        move_to(parts, col)
        export(col, name)

    rifle = import_weapon("bolt_action_rifle_7_62", ["bolt_action_rifle_7_62", "bolt_action_rifle_7_62_scope",
                                                     "bolt_action_rifle_7_62_wrap", "bolt_action_rifle_7_62_trigger",
                                                     "bolt_action_rifle_7_62_bolt_a"])
    bolt = rifle.pop()
    col = collection("Rifle")
    move_to(rifle, col)
    export(col, "Rifle")
    col = collection("RifleBolt")
    move_to([bolt], col)
    centre_on_bore(bolt)
    export(col, "RifleBolt", extras=True)

    build_arms("Pistol", PISTOL_HIP, PISTOL_GRIP, {"ArmLeftMag": PISTOL_MAG_HAND})
    build_arms("Rifle", RIFLE_HIP, RIFLE_GRIP, {"ArmLeftLoad": RIFLE_LOAD_HAND})


def centre_on_bore(bolt):
    """Moves the bolt's origin onto the bore, the axis its handle turns about, and records where that is.

    The scene places the bolt there (glTF extras "pivot", engine axes, in the rifle's space), so
    turning the entity about its forward axis lifts the handle as the real bolt does.
    """
    bolt.data.transform(bolt.matrix_world)
    bolt.matrix_world = Matrix.Identity(4)
    co = np.array([v.co for v in bolt.data.vertices])
    # The bolt body is a cylinder along the bore (+Y) with the handle at its rear: its front
    # part is cylinder alone, and the middle of that is the axis.
    front = co[co[:, 1] > co[:, 1].min() + 0.6 * (co[:, 1].max() - co[:, 1].min())]
    pivot = Vector(((front[:, 0].min() + front[:, 0].max()) / 2, co[:, 1].mean(),
                    (front[:, 2].min() + front[:, 2].max()) / 2))
    bolt.data.transform(Matrix.Translation(-pivot))
    bolt["pivot"] = [pivot.x, pivot.z, -pivot.y]


# ── the player's arms ────────────────────────────────────────────────────────

# Where each weapon is held, in the camera's space (engine axes): also the hip
# positions in Tools/scripts/Weapon.lua and the scene generator.
PISTOL_HIP = (0.1, -0.13, -0.3)
RIFLE_HIP = (0.14, -0.17, -0.42)

# Each hand: the wrist, relative to the weapon's origin (Blender axes: +Y is the
# muzzle's way, +Z up), the way its fingers point, the way its palm faces, and
# the bends of its fingers (degrees about each finger's base). The second and
# third joints of a finger follow its first in the rig.
PISTOL_GRIP = {
    # The shooting hand round the grip, index finger along the trigger guard,
    # thumb along the frame's left side.
    "R": ((0.025, -0.105, -0.015), (0, 1, -0.35), (-1, 0, 0),
          {"f_index.01": (20, 0, 0), "f_middle.01": (48, 0, 0), "f_ring.01": (50, 0, 0),
           "f_pinky.01": (52, 0, 0), "thumb.01": (0, 0, 25)}),
    # The support hand on the grip's other side, fingers over the shooting hand's.
    "L": ((-0.035, -0.095, -0.05), (0, 1, -0.4), (1, 0, 0),
          {"f_index.01": (45, 0, 0), "f_middle.01": (45, 0, 0), "f_ring.01": (45, 0, 0),
           "f_pinky.01": (45, 0, 0), "thumb.01": (40, 0, 0)}),
}
RIFLE_GRIP = {
    # Round the wrist of the stock behind the trigger.
    "R": ((0.03, -0.22, 0.0), (0, 1, -0.9), (-1, 0, 0),
          {"f_index.01": (20, 0, 0), "f_middle.01": (52, 0, 0), "f_ring.01": (54, 0, 0),
           "f_pinky.01": (56, 0, 0), "thumb.01": (0, 0, 25)}),
    # Under the forend, palm up, fingers over its right side.
    "L": ((-0.01, 0.06, -0.045), (0.7, 0.7, 0.1), (0, 0, 1),
          {"f_index.01": (40, 0, 0), "f_middle.01": (42, 0, 0), "f_ring.01": (44, 0, 0),
           "f_pinky.01": (46, 0, 0), "thumb.01": (40, 0, 0)}),
}

# The support hand's other poses, swapped in by the reloads (Tools/scripts/Weapon.lua).
# Round a seated magazine's base, palm up: the reload moves it with the magazine.
PISTOL_MAG_HAND = ((-0.005, -0.1, -0.068), (0.1, 1, 0.35), (0, -0.35, 1),
                   {"f_index.01": (45, 0, 0), "f_middle.01": (48, 0, 0), "f_ring.01": (50, 0, 0),
                    "f_pinky.01": (52, 0, 0), "thumb.01": (40, 0, 0)})
# Up the receiver's left side and over the open action, pressing rounds in. The
# forearm hangs below the rifle: from above, it would fill the camera.
RIFLE_LOAD_HAND = ((-0.075, -0.2, -0.07), (0.35, 0.15, 1), (1, 0, -0.2),
                   {"f_index.01": (55, 0, 0), "f_middle.01": (58, 0, 0), "f_ring.01": (60, 0, 0),
                    "f_pinky.01": (62, 0, 0), "thumb.01": (10, 0, 0)})

ARMS_RIG = os.path.join(PH, "fps_arms", "FPS ARMS RIG 1.blend")
# The rig is modelled in MakeHuman's decimetres, scaled down a little more to
# fit a 1.8 m player. Its own camera, the eye the arms were made for, is this
# far from the armature's origin: it goes where the game's camera is.
ARMS_SCALE = 0.14
ARMS_EYE = Vector((0.0, 0.1525, 1.19))


def frame(forward, side):
    """A rotation whose Y axis is `forward` and whose Z axis is `side`, made perpendicular to it."""
    f = Vector(forward).normalized()
    s = Vector(side)
    s = (s - s.dot(f) * f).normalized()
    return Matrix((f.cross(s), f, s)).transposed()


SLEEVE_BONES = ("clavicle", "deltoid", "upper_arm", "forearm")
SLEEVE_THICKNESS = 0.006
GLOVE_THICKNESS = 0.0015


def dress(mesh, body):
    """A jacket sleeve down to the wrist and a glove on the hand. The sleeve stands a few
    millimetres proud of the arm, so the cuff is a step at the wrist rather than a painted
    line; the glove thickens the fingers a little, as leather does."""
    sleeve_groups = {g.index for g in body.vertex_groups if g.name.split(".")[0] in SLEEVE_BONES}
    covered = []
    for v in body.data.vertices:
        weight = sum(g.weight for g in v.groups if g.group in sleeve_groups)
        covered.append(weight > 0.5)
    for v, on in zip(mesh.vertices, covered):
        # The mesh is still in the rig's units.
        v.co += v.normal * ((SLEEVE_THICKNESS if on else GLOVE_THICKNESS) / ARMS_SCALE)
    for poly in mesh.polygons:
        poly.material_index = 1 if sum(covered[i] for i in poly.vertices) * 2 > len(poly.vertices) else 0


def load_arms(col):
    """The arms rig in collection `col`, scaled and placed so its eye is the game camera's."""
    with bpy.data.libraries.load(ARMS_RIG) as (_, data):
        data.objects = ["caucasian_male_1", "caucasian_male_1:Body"]
    rig, body = data.objects
    for o in (rig, body):
        col.objects.link(o)
    # Its drivers would put the file's own pose back over this one.
    rig.animation_data_clear()
    rig.scale = (ARMS_SCALE,) * 3
    rig.location = -ARMS_EYE * ARMS_SCALE
    bpy.context.view_layer.update()
    return rig, body


def pose_hand(rig, weapon, side, hand):
    """Puts one hand (wrist, finger direction, palm direction, finger bends) on a weapon at `weapon`."""
    wrist, fingers, palm, bends = hand
    pose = rig.pose.bones
    turn = rig.matrix_world.to_3x3().normalized()
    control = pose[f"hand.{side}.control"]
    rest = turn @ control.bone.matrix_local.to_3x3()
    # The hand's own axes at rest: along its bone, and the way its middle finger curls.
    along = turn @ pose[f"hand.{side}"].bone.matrix_local.to_3x3() @ Vector((0, 1, 0))
    curl = turn @ pose[f"f_middle.01.{side}"].bone.matrix_local.to_3x3() @ Vector((0, 0, 1))
    delta = frame(fingers, palm) @ frame(along, curl).inverted()
    world = Matrix.Translation(weapon + Vector(wrist)) @ (delta @ rest).to_4x4()
    control.matrix = rig.matrix_world.inverted() @ world
    for bone in ("f_index.01", "f_middle.01", "f_ring.01", "f_pinky.01", "thumb.01"):
        b = pose[f"{bone}.{side}"]
        b.rotation_mode = "XYZ"
        b.rotation_euler = [math.radians(a) for a in bends.get(bone, (0, 0, 0))]
    bpy.context.view_layer.update()


def build_arms(name, hip, grip, left_poses):
    """The arms posed on a weapon held at `hip`, baked into the weapon's own space: each arm a
    model (the support hand leaves the weapon on a reload), and a left arm for each extra pose."""
    col = collection(name + " Rig")
    rig, body = load_arms(col)
    weapon = to_blender(hip)
    # Tan leather: a darker glove reads as a black blob in the shade the player mostly stands in.
    glove = flat("Glove", (0.2, 0.15, 0.1), roughness=0.6)
    sleeve = flat("Sleeve", (0.12, 0.13, 0.1), roughness=0.92)

    def bake(side, label):
        mesh = bpy.data.meshes.new_from_object(body.evaluated_get(bpy.context.evaluated_depsgraph_get()))
        mesh.materials.clear()
        mesh.materials.append(glove)
        mesh.materials.append(sleeve)
        dress(mesh, body)
        arm = bpy.data.objects.new(name + label, one_side(mesh, body, side))
        arm.matrix_world = Matrix.Translation(-weapon) @ body.matrix_world
        out = collection(name + label)
        out.objects.link(arm)
        export(out, name + label)

    for side, hand in grip.items():
        pose_hand(rig, weapon, side, hand)
    bake("R", "ArmRight")
    bake("L", "ArmLeft")
    for label, hand in left_poses.items():
        pose_hand(rig, weapon, "L", hand)
        bake("L", label)
    for o in (body, rig):
        bpy.data.objects.remove(o, do_unlink=True)


def one_side(mesh, body, side):
    """A copy of the arms mesh with only the vertices that follow the bones of `side` ("L" or "R")."""
    groups = {g.index for g in body.vertex_groups if g.name.endswith("." + side)}
    keep = [sum(g.weight for g in v.groups if g.group in groups) > 0.5 for v in body.data.vertices]
    bm = bmesh.new()
    bm.from_mesh(mesh)
    bm.verts.ensure_lookup_table()
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not keep[v.index]], context="VERTS")
    part = mesh.copy()
    bm.to_mesh(part)
    bm.free()
    return part


# ── effects ──────────────────────────────────────────────────────────────────

def spikes(name, material, col, count, length, width, spread, seed):
    """Thin tapered spikes fanning out along +Y (the engine's forward) within `spread` radians."""
    import random
    rng = random.Random(seed)
    for i in range(count):
        bm = bmesh.new()
        bmesh.ops.create_cone(bm, cap_ends=True, segments=6, radius1=width, radius2=0.0,
                              depth=length * rng.uniform(0.6, 1.0))
        bmesh.ops.translate(bm, vec=Vector((0, 0, length * 0.5)), verts=bm.verts)
        obj = mesh_object(f"{name} {i}", bm, material, col)
        yaw = rng.uniform(0, 2 * math.pi)
        tilt = rng.uniform(0.0, spread)
        obj.rotation_euler = (-(math.pi / 2) + tilt * math.cos(yaw), tilt * math.sin(yaw), 0)


def build_effects():
    col = collection("Muzzle Flash")
    fire = flat("Muzzle Fire", (1.0, 0.6, 0.25), emissive=(1.0, 0.55, 0.2), strength=14)
    core = flat("Muzzle Core", (1.0, 0.9, 0.7), emissive=(1.0, 0.85, 0.6), strength=24)
    spikes("Flash", fire, col, 7, 0.22, 0.018, 0.5, 3)
    spikes("Petal", fire, col, 5, 0.07, 0.02, 1.4, 5)
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=2, radius=0.025)
    mesh_object("Core", bm, core, col)
    export(col, "MuzzleFlash")

    col = collection("Sparks")
    spark = flat("Spark", (1.0, 0.8, 0.4), emissive=(1.0, 0.72, 0.35), strength=18)
    # Out of a surface along the engine's +Z (Blender -Y), as a bullet hole faces.
    spikes("Spark", spark, col, 9, 0.16, 0.006, 1.1, 11)
    for o in col.objects:
        o.rotation_euler.x += math.pi
    export(col, "Sparks")

    col = collection("Bullet Hole")
    hole = flat("Bullet Hole", (0.012, 0.011, 0.01), roughness=0.95)
    rim = flat("Bullet Hole Rim", (0.16, 0.15, 0.14), metallic=0.3, roughness=0.6)
    place(mesh_object("Rim", cylinder(0.045, 0.004, 20), rim, col), (0, -0.002, 0), (math.pi / 2, 0, 0))
    place(mesh_object("Hole", cylinder(0.022, 0.006, 16), hole, col), (0, -0.003, 0), (math.pi / 2, 0, 0))
    export(col, "BulletHole")

    col = collection("Bolt")
    bolt = flat("Drone Bolt", (1.0, 0.1, 0.05), emissive=(1.0, 0.12, 0.05), strength=20)
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=12, v_segments=8, radius=1.0)
    bmesh.ops.scale(bm, vec=Vector((0.035, 0.4, 0.035)), verts=bm.verts)
    mesh_object("Bolt", bm, bolt, col)
    export(col, "Bolt")

    col = collection("Casing")
    brass = flat("Brass", (0.85, 0.6, 0.28), metallic=1.0, roughness=0.28)
    place(mesh_object("Casing", cylinder(0.0055, 0.024, 12), brass, col), rotation=(math.pi / 2, 0, 0))
    export(col, "Casing")

    col = collection("Fireball")
    flame = flat("Fireball", (1.0, 0.45, 0.12), emissive=(1.0, 0.42, 0.1), strength=8)
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=3, radius=0.5)
    for v in bm.verts:
        v.co *= 1.0 + 0.35 * noise.noise(v.co * 4.0)
    mesh_object("Fireball", bm, flame, col)
    export(col, "Fireball")

    col = collection("Debris")
    shell = surface("metal_plate", (0.12, 0.13, 0.15))
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=Vector((0.16, 0.1, 0.05)), verts=bm.verts)
    for v in bm.verts:
        v.co += Vector((noise.noise(v.co * 9.0), noise.noise(v.co * 7.0 + Vector((3, 1, 2))), 0.0)) * 0.025
    box_uvs(bm, 0.5)
    mesh_object("Debris", bm, shell, col)
    export(col, "Debris")


def main():
    reset()
    build_props()
    build_yard()
    build_drone()
    build_weapons()
    build_effects()


main()
