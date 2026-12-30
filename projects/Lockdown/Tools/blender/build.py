"""Builds Lockdown's own models into Assets/Models: the yard, the drone, the two weapons and the effects.

    blender -b --python projects/Lockdown/Tools/blender/build.py

Needs Tools/fetch_assets.py to have run. The yard is made from Tools/layout.py,
the same boxes the scene generator turns into colliders, textured with the
Poly Haven surfaces in .polyhaven/. The pistol uses its authored skeleton and
animation clips; the rifles have moving parts and fitted arms (Assets/README.md).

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

# Material overrides that do not survive a Blender glTF round trip.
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
        if "fill" in p:
            base = m["pbrMetallicRoughness"].get("baseColorTexture")
            if base:
                m["emissiveTexture"] = base
                m["emissiveFactor"] = [p["fill"]] * 3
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
    place(mesh_object("Eye Ring", cylinder(0.11, 0.07, 32), glass, col), (0, 0.34, 0.0), (math.pi / 2, 0, 0))
    place(mesh_object("Eye", cylinder(0.085, 0.02, 32), eye, col), (0, 0.375, 0.0), (math.pi / 2, 0, 0))
    for side in (-1, 1):
        place(mesh_object("Brow", box_mesh((0.15, 0.034, 0.028)), eye, col),
              (side * 0.166, 0.307, 0.057), (0, -side * 0.32, 0))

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
    join_by_material(col)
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
        # The viewmodel sits in the player's shadow at spawn. Keep a little
        # diffuse bounce on both metal and wood so the sights remain readable.
        for mat in obj.data.materials:
            PATCHES[mat.name] = {"fill": 0.16}
    return kept


def move_to(objs, col):
    for o in objs:
        for c in o.users_collection:
            c.objects.unlink(o)
        col.objects.link(o)


def build_beacons():
    # A segmented perimeter leaves the floor readable through the capture zone.
    for name, colour in (("Relay", (0.02, 0.8, 1.0)), ("Exit", (0.22, 1.0, 0.34))):
        col = collection(name)
        light = flat(name + " Beacon", colour, emissive=colour, strength=3.0)
        for i in range(32):
            a = i * math.tau / 32
            x, y = 2.8 * math.cos(a), 2.8 * math.sin(a)
            place(mesh_object("Mark", box_mesh((0.09, 0.46, 0.015)), light, col), (x, y, 0.04), (0, 0, a))
            if i % 8 == 0:
                place(mesh_object("Post", cylinder(0.035, 0.82, 8), light, col), (x, y, 0.41))
        for height in (3.6, 3.95):
            for sign in (-1, 1):
                place(mesh_object("Chevron", box_mesh((0.55, 0.09, 0.1)), light, col),
                      (sign * 0.225, 0, height), (0, -sign * 0.55, 0))
        join_by_material(col)
        export(col, name)


def build_pistol():
    """Keep the native skin and finger tracks. Blender's FBX round trip would
    resample the keys and lose the independent hand and slide bind spaces."""
    with open(os.path.join(PH, "Pistol43.glb"), "rb") as source:
        header = source.read(20)
        gltf = json.loads(source.read(int.from_bytes(header[12:16], "little")))
        source.read(8)  # BIN chunk header
        data = bytearray(source.read())

    gun = next(m for m in gltf["meshes"] if m["name"].startswith("Glock_"))
    pos = gltf["accessors"][gun["primitives"][0]["attributes"]["POSITION"]]
    view = gltf["bufferViews"][pos["bufferView"]]
    offset = view.get("byteOffset", 0) + pos.get("byteOffset", 0)
    vertices = np.frombuffer(data, dtype="<f4", count=pos["count"] * 3, offset=offset).reshape(-1, 3)
    # The weapon alone is in different units from its joints. The two identical
    # magazines are 2222.083 mesh units apart versus 82.123 in the bind pose.
    vertices *= 82.123 / 2222.083
    pos["min"], pos["max"] = vertices.min(0).tolist(), vertices.max(0).tolist()

    names = {"Hands|Shot": "Fire", "Hands|Reloat_t": "Reload", "Hands|Reloat_f": "ReloadEmpty",
             "Hands|Inspect": "Inspect"}
    gltf["animations"] = [a for a in gltf["animations"] if a["name"] in names]
    for action in gltf["animations"]:
        action["name"] = names[action["name"]]
    for mat in gltf["materials"]:
        if mat["name"] != "Glock_Mat":
            mat["emissiveTexture"] = mat["pbrMetallicRoughness"]["baseColorTexture"]
            mat["emissiveFactor"] = [0.18] * 3
    folder = os.path.join(OUT, "Pistol43")
    os.makedirs(folder, exist_ok=True)
    gltf["buffers"][0]["uri"] = "Pistol43.bin"
    with open(os.path.join(folder, "Pistol43.bin"), "wb") as f:
        f.write(data)
    with open(os.path.join(folder, "Pistol43.gltf"), "w") as f:
        json.dump(gltf, f, indent=1)


def build_ak():
    """Separate the rigid skin by joint. The spare magazine in the source
    sits off camera; the reload reuses one magazine through the handoff."""
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=os.path.join(PH, "AK47.glb"))
    bpy.context.scene.frame_set(0)
    imported = set(bpy.data.objects) - before
    body = next(o for o in imported if o.type == "MESH" and o.vertex_groups)
    baked = bpy.data.meshes.new_from_object(body.evaluated_get(bpy.context.evaluated_depsgraph_get()))
    baked.transform(Matrix.Scale(0.001, 4) @ body.matrix_world)
    material = baked.materials[0]
    PATCHES[material.name] = {"fill": 0.16}
    parts = {"Bone_00": "AK47", "Bone.001_02": "AKMagazine", "Bone.003_03": "AKCarrier",
             "Bone.004_04": "AKMagazine", "Bone.005_05": "AK47"}
    labels = [parts.get(body.vertex_groups[v.groups[0].group].name) for v in body.data.vertices]
    for name in dict.fromkeys(parts.values()):
        bm = bmesh.new()
        bm.from_mesh(baked)
        bmesh.ops.delete(bm, geom=[v for v in bm.verts if labels[v.index] != name], context="VERTS")
        if name == "AKMagazine":
            # Rotate about the front catch rather than about the rifle origin.
            bmesh.ops.translate(bm, vec=Vector((0, -0.01, -0.05)), verts=bm.verts)
        col = collection(name)
        mesh_object(name, bm, material, col)
        export(col, name)
    bpy.data.meshes.remove(baked)
    for obj in imported:
        bpy.data.objects.remove(obj, do_unlink=True)


def build_weapons():
    build_pistol()
    build_ak()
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

    build_arms()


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

def gloves():
    # Only UV0 is available at runtime. The donor's packed occlusion map uses
    # UV1, which would stamp its unrelated atlas islands across the leather.
    material, bsdf = principled("Gloves")
    if bsdf is None:
        return material
    PATCHES[material.name] = {"fill": 0.16}
    material.use_backface_culling = True
    bsdf.inputs["Roughness"].default_value = 0.68
    nt = material.node_tree
    for name, space in (("arms_basecolor", "sRGB"), ("arms_normal", "Non-Color")):
        # Save a new PNG: changing file_format on the imported image alone
        # leaves the packed WebP in the exported glTF.
        path = os.path.join(PH, "fps_arms", name)
        src = image(path + ".webp", space)
        rgba = np.empty(len(src.pixels), dtype=np.float32)
        src.pixels.foreach_get(rgba)
        if space == "sRGB":
            rgb = rgba.reshape(-1, 4)[:, :3]
            rgb[:] = np.minimum(rgb * (1.47, 1.52, 1.6), 1.0)
        out = bpy.data.images.new(name, *src.size)
        # Changing the colour space resets a generated image's pixel buffer.
        out.colorspace_settings.name = space
        out.pixels.foreach_set(rgba)
        out.filepath_raw = path + ".png"
        out.file_format = "PNG"
        out.save()
        tex = nt.nodes.new("ShaderNodeTexImage")
        tex.image = image(out.filepath_raw, space)
        if space == "sRGB":
            nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
        else:
            normal = nt.nodes.new("ShaderNodeNormalMap")
            nt.links.new(tex.outputs["Color"], normal.inputs["Color"])
            nt.links.new(normal.outputs["Normal"], bsdf.inputs["Normal"])
    return material


def build_arms():
    """Keep the posed skin, not the donor weapon or its skeleton. Each arm has
    its own grip pivot so it can release and return without a mesh swap."""
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=os.path.join(PH, "fps_arms", "m24_unpacked.glb"))
    bpy.context.view_layer.update()
    imported = set(bpy.data.objects) - before
    body = next(o for o in imported if o.type == "MESH" and o.name.startswith("FPArms"))
    baked = bpy.data.meshes.new_from_object(body.evaluated_get(bpy.context.evaluated_depsgraph_get()))
    baked.transform(Matrix.Translation(Vector((0, -0.025, -0.037))) @ Matrix.Scale(0.54, 4) @ body.matrix_world)

    material = gloves()

    for side, label in (("L", "Left"), ("R", "Right")):
        groups = {g.index for g in body.vertex_groups if f"_{side}" in g.name or f".{side}" in g.name}
        bm = bmesh.new()
        bm.from_mesh(baked)
        discard = [v for v in bm.verts if sum(g.weight for g in body.data.vertices[v.index].groups
                                             if g.group in groups) <= 0.5]
        bmesh.ops.delete(bm, geom=discard, context="VERTS")
        # Lower the support elbow away from the lens, keeping the grip fixed.
        if side == "L":
            for v in bm.verts:
                v.co.z -= max(0, 0.04 - v.co.y) * 0.78
        else:
            # The scan's stock has a shallower grip than the M24.
            bmesh.ops.translate(bm, vec=Vector((-0.012, 0.027, 0.055)), verts=bm.verts)
        name = "RifleArm" + label
        col = collection(name)
        mesh_object(name, bm, material, col)
        export(col, name)

    bpy.data.meshes.remove(baked)
    for obj in imported:
        bpy.data.objects.remove(obj, do_unlink=True)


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
    build_beacons()
    build_weapons()
    build_effects()


main()
