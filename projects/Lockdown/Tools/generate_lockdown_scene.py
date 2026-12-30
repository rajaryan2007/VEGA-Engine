#!/usr/bin/env python3
"""Writes projects/Lockdown: the project file, Assets/Scenes/Lockdown.unhuman and Assets/Scripts.

    python3 projects/Lockdown/Tools/generate_lockdown_scene.py

Needs the models (Tools/fetch_assets.py, then Tools/blender/build.py), whose
bounds give the props their colliders. The yard's colliders come from
Tools/layout.py, the boxes the Blender build drew. The player, the weapons,
the HUD and the hidden templates the game instantiates (drones, shots,
impacts, casings, explosions, debris) are made here; Tools/scripts/*.lua is
copied to Assets/Scripts.
"""

import json
import math
import os
import shutil
import struct
import sys
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import layout  # noqa: E402

ROOT = os.path.normpath(os.path.join(HERE, ".."))
ASSETS = os.path.join(ROOT, "Assets")

entities = []
by_id = {}


def fmt(v):
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (tuple, list)):
        return "[" + ", ".join(fmt(x) for x in v) + "]"
    if isinstance(v, str):
        return json.dumps(v, ensure_ascii=False)
    return f"{v:.6g}" if isinstance(v, float) else str(v)


def entity(tag, translation=(0, 0, 0), rotation=(0, 0, 0), scale=(1, 1, 1), components=(), parent=0,
           enabled=True):
    """Adds one entity, listed under its parent, and returns its id."""
    uid = 9001 + len(entities)
    record = {"id": uid, "tag": tag, "transform": (translation, rotation, scale), "components": components,
              "parent": parent, "children": [], "enabled": enabled}
    entities.append(record)
    by_id[uid] = record
    if parent:
        by_id[parent]["children"].append(uid)
    return uid


def scene_lines():
    lines = []
    for e in entities:
        translation, rotation, scale = e["transform"]
        lines += [f"  - Entity: {e['id']}", "    TagComponent:", f"      Tag: {fmt(e['tag'])}"]
        if not e["enabled"]:
            lines.append("      Enabled: false")
        lines += ["    TransformComponent:", f"      Translation: {fmt(translation)}",
                  f"      Rotation: {fmt(rotation)}", f"      Scale: {fmt(scale)}"]
        for name, fields in e["components"]:
            lines.append(f"    {name}:")
            lines += [f"      {key}: {fmt(value)}" for key, value in fields.items()]
        lines += ["    RelationshipComponent:", f"      Parent: {e['parent']}"]
        if e["children"]:
            lines.append("      Children:")
            lines += [f"        - {c}" for c in e["children"]]
        else:
            lines.append("      Children: []")
    return lines


# ── components ───────────────────────────────────────────────────────────────

def model(path):
    return ("Model3DComponent", {"ModelPath": path})


def body(kind, mass=1.0, dofs=(True,) * 6, damping=0.05):
    return ("RigidBody3DComponent", {"BodyType": {"static": 0, "kinematic": 1, "dynamic": 2}[kind], "Mass": mass,
                                     "LinearDamping": damping, "AngularDamping": 0.05, "IsSensor": False,
                                     "AllowedDOFs": list(dofs)})


def box_collider(half, offset=(0, 0, 0), friction=0.6, restitution=0.1):
    return ("BoxCollider3DComponent", {"Offset": offset, "Rotation": (0, 0, 0), "HalfExtent": half,
                                       "Friction": friction, "Restitution": restitution})


def script(name):
    return ("ScriptComponent", {"ScriptPath": f"Scripts/{name}.lua", "Enabled": True})


def point_light(color, intensity, radius, shadows=False):
    return ("PointLightComponent", {"Color": color, "Intensity": intensity, "Radius": radius,
                                    "CastShadows": shadows})


def audio(sound, volume=1.0, loop=False, spatial=False, autoplay=False, near=1.0, far=60.0):
    return ("AudioSourceComponent", {"SoundPath": f"Sounds/{sound}.wav", "Volume": volume, "Pitch": 1.0, "Pan": 0.0,
                                     "Loop": loop, "Spatial": spatial, "Autoplay": autoplay, "Muted": False,
                                     "MinDistance": near, "MaxDistance": far, "Rolloff": 1.0})


def rad(degrees):
    return math.radians(degrees)


# ── model bounds, for the props' colliders ───────────────────────────────────

def quat_matrix(q):
    x, y, z, w = q
    return [[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w), 0],
            [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w), 0],
            [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y), 0],
            [0, 0, 0, 1]]


def matmul(a, b):
    return [[sum(a[i][k] * b[k][j] for k in range(4)) for j in range(4)] for i in range(4)]


def node_matrix(node):
    if "matrix" in node:
        m = node["matrix"]
        return [[m[c * 4 + r] for c in range(4)] for r in range(4)]
    t = node.get("translation", [0, 0, 0])
    s = node.get("scale", [1, 1, 1])
    m = quat_matrix(node.get("rotation", [0, 0, 0, 1]))
    m = [[m[r][c] * (s[c] if c < 3 else 1) for c in range(4)] for r in range(4)]
    for r in range(3):
        m[r][3] = t[r]
    return m


def bounds(path):
    """The axis-aligned box around every mesh of a glTF, in the model's own space."""
    gltf = json.load(open(path))
    lo, hi = [math.inf] * 3, [-math.inf] * 3

    def walk(index, parent):
        node = gltf["nodes"][index]
        world = matmul(parent, node_matrix(node))
        if "mesh" in node:
            for primitive in gltf["meshes"][node["mesh"]]["primitives"]:
                accessor = gltf["accessors"][primitive["attributes"]["POSITION"]]
                for corner in range(8):
                    p = [accessor["max"][i] if corner >> i & 1 else accessor["min"][i] for i in range(3)]
                    w = [sum(world[r][c] * (p + [1])[c] for c in range(4)) for r in range(3)]
                    for i in range(3):
                        lo[i], hi[i] = min(lo[i], w[i]), max(hi[i], w[i])
        for child in node.get("children", []):
            walk(child, world)

    identity = [[1 if r == c else 0 for c in range(4)] for r in range(4)]
    for root in gltf["scenes"][gltf.get("scene", 0)]["nodes"]:
        walk(root, identity)
    return lo, hi


def prop_path(asset):
    return f"Models/{asset}/{asset}.gltf"


# ── the yard ─────────────────────────────────────────────────────────────────

def write_yard():
    entity("Yard", components=[model("Models/Yard/Yard.gltf")])
    for b in layout.BOXES:
        if b.solid:
            sx, sy, sz = b.size
            entity(b.name, b.center, (0, rad(b.yaw), rad(b.roll)),
                   components=[body("static"), box_collider((sx / 2, sy / 2, sz / 2), friction=0.8)])
    for p in layout.PROPS:
        components = [model(prop_path(p.asset))]
        if p.solid:
            lo, hi = bounds(os.path.join(ASSETS, prop_path(p.asset)))
            centre = tuple((a + b) / 2 for a, b in zip(lo, hi))
            half = tuple(max(0.02, (b - a) / 2) for a, b in zip(lo, hi))
            components += [body("static"), box_collider(half, centre)]
        entity(p.asset, p.position, (0, rad(p.yaw), 0), components=components)
    for position, yaw in layout.DOORS:
        entity("Door", position, (0, rad(yaw), 0), components=[model(prop_path("rollershutter_door"))])


def write_sun():
    # The sun of the sky panorama is at azimuth SUN_AZIMUTH, on the horizon. The
    # light comes from higher, so the yard is lit and not only grazed.
    elevation = rad(21)
    azimuth = SUN_AZIMUTH
    entity("Sun", (0, 40, 0), (-elevation, math.pi - azimuth, 0), components=[
        ("DirectionalLightComponent", {"Color": (1.0, 0.66, 0.42), "Intensity": 2.8, "CastShadows": True})])


# ── the player and the weapons ───────────────────────────────────────────────

EYE = 0.72  # camera above the capsule's centre: eyes 1.62 m up


def write_player():
    x, _, z = layout.PLAYER_START
    player = entity("Player", (x, 0.92, z), components=[
        body("dynamic", mass=80.0, dofs=(True, True, True, False, False, False), damping=0.0),
        ("CapsuleCollider3DComponent", {"Offset": (0, 0, 0), "Rotation": (0, 0, 0), "Radius": 0.35,
                                        "HalfHeight": 0.55, "Friction": 0.0, "Restitution": 0.0}),
        script("Player")])
    camera = entity("Camera", (0, EYE, 0), parent=player, components=[
        ("CameraComponent", {"ProjectionType": 0, "PerspectiveFOV": rad(74), "PerspectiveNear": 0.02,
                             "PerspectiveFar": 800, "OrthographicSize": 10, "OrthographicNear": -1,
                             "OrthographicFar": 1, "Primary": True, "FixedAspectRatio": False})])
    rig = entity("Weapon Rig", parent=camera, components=[script("Weapon")])

    # Hip positions must match the offsets used to aim in Weapon.lua.
    pistol = entity("Pistol", (0.012, -0.055, -0.044), parent=rig)
    entity("Pistol 43", rotation=(0, math.pi, 0), scale=(1.28,) * 3, parent=pistol, components=[
        model(prop_path("Pistol43")), ("AnimatorComponent", {"CurrentAnimationName": "Fire",
                                      "PlaybackSpeed": 1, "IsPlaying": False, "LoopMode": 0})])
    entity("Pistol Flash", (0.098, -0.033, -0.414), scale=(0.7,) * 3, parent=pistol, enabled=False,
           components=[model(prop_path("MuzzleFlash")), point_light((1.0, 0.62, 0.3), 5.0, 6.0)])
    entity("Pistol Port", (0.115, -0.036, -0.278), parent=pistol)

    rifle = entity("Rifle", (0.14, -0.16, -0.53), parent=rig, enabled=False,
                   components=[model("Models/Rifle/Rifle.gltf")])
    entity("Rifle Arm Right", parent=rifle, components=[model("Models/RifleArmRight/RifleArmRight.gltf")])
    entity("Rifle Arm Left", parent=rifle, components=[model("Models/RifleArmLeft/RifleArmLeft.gltf")])
    bolt_path = os.path.join(ASSETS, "Models", "RifleBolt", "RifleBolt.gltf")
    pivot = json.load(open(bolt_path))["nodes"][0]["extras"]["pivot"]
    entity("Rifle Bolt", tuple(pivot), parent=rifle, components=[model("Models/RifleBolt/RifleBolt.gltf")])
    muzzle = entity("Rifle Muzzle", (0, 0.012, -0.615), parent=rifle)
    entity("Rifle Flash", (0, 0, -0.02), scale=(1.3, 1.3, 1.6), parent=muzzle, enabled=False,
           components=[model("Models/MuzzleFlash/MuzzleFlash.gltf"), point_light((1.0, 0.62, 0.3), 8.0, 8.0)])
    entity("Rifle Port", (0.02, 0.05, -0.02), parent=rifle)

    ak = entity("AK-47", (0.145, -0.21, -0.45), parent=rig, enabled=False, components=[model(prop_path("AK47"))])
    entity("AK Arm Right", (0, 0.005, -0.151), parent=ak, components=[model(prop_path("RifleArmRight"))])
    entity("AK Arm Left", (0, 0.024, -0.033), parent=ak, components=[model(prop_path("RifleArmLeft"))])
    entity("AK Magazine", (0, 0.05, -0.01), parent=ak, components=[model(prop_path("AKMagazine"))])
    entity("AK Carrier", parent=ak, components=[model(prop_path("AKCarrier"))])
    entity("AK Flash", (0, 0.065, -0.49), parent=ak, enabled=False,
           components=[model(prop_path("MuzzleFlash")), point_light((1.0, 0.62, 0.3), 6.0, 7.0)])
    entity("AK Port", (0.027, 0.075, 0.048), parent=ak)


# ── templates the scripts instantiate ────────────────────────────────────────

ROTOR = 0.42  # Tools/blender/build.py ROTOR_OFFSET


def write_templates():
    drone = entity("Template Drone", (0, -20, 0), enabled=False, components=[
        model("Models/Drone/Drone.gltf"), body("kinematic", mass=12.0),
        ("SphereCollider3DComponent", {"Offset": (0, 0, 0), "Rotation": (0, 0, 0), "Radius": 0.5, "Friction": 0.5,
                                       "Restitution": 0.2}),
        point_light((1.0, 0.1, 0.05), 2.5, 4.0),
        audio("drone_hum", 0.75, loop=True, spatial=True, autoplay=True, near=2.0, far=45.0),
        script("Drone")])
    for i, (sx, sz) in enumerate([(1, -1), (-1, -1), (-1, 1), (1, 1)]):
        entity(f"Rotor {i + 1}", (sx * ROTOR, 0.075, sz * ROTOR), parent=drone,
               components=[model("Models/Rotor/Rotor.gltf"), script("Rotor")])

    entity("Template Bolt", (0, -20, 0), enabled=False, components=[
        model("Models/Bolt/Bolt.gltf"), script("Bolt")])
    entity("Template Impact", (0, -20, 0), enabled=False, components=[
        model("Models/BulletHole/BulletHole.gltf"), script("Impact")])
    entity("Template Sparks", (0, -20, 0), enabled=False, components=[
        model("Models/Sparks/Sparks.gltf"), script("Sparks")])
    entity("Template Casing", (0, -20, 0), enabled=False, components=[
        model("Models/Casing/Casing.gltf"), body("dynamic", mass=0.012, damping=0.1),
        box_collider((0.006, 0.006, 0.012), friction=0.6, restitution=0.35), script("Casing")])
    entity("Template Explosion", (0, -20, 0), enabled=False, components=[
        model("Models/Fireball/Fireball.gltf"), point_light((1.0, 0.5, 0.2), 25.0, 14.0), script("Explosion")])
    lo, hi = bounds(os.path.join(ASSETS, prop_path("AKMagazine")))
    entity("Template Magazine", (0, -20, 0), enabled=False, components=[
        model(prop_path("AKMagazine")), body("dynamic", mass=0.15, damping=0.1),
        box_collider(tuple((b - a) / 2 for a, b in zip(lo, hi)), tuple((a + b) / 2 for a, b in zip(lo, hi)),
                     friction=0.7, restitution=0.2),
        script("Magazine")])
    entity("Template Debris", (0, -20, 0), enabled=False, components=[
        model("Models/Debris/Debris.gltf"), body("dynamic", mass=0.6, damping=0.05),
        box_collider((0.08, 0.025, 0.05), friction=0.7, restitution=0.25), script("Debris")])


# ── the game and its HUD ─────────────────────────────────────────────────────

def rect(anchor_min, anchor_max, pivot, position, size, order=0, visible=True):
    return ("UIRectComponent", {"AnchorMin": anchor_min, "AnchorMax": anchor_max, "Pivot": pivot,
                                "Position": position, "Size": size, "Order": order, "Visible": visible})


def panel(color, radius=0, border=0.0, border_color=(1, 1, 1, 0.12), texture=""):
    return ("UIImageComponent", {"Color": color, "TexturePath": texture, "CornerRadius": radius,
                                 "BorderWidth": border, "BorderColor": border_color})


def label(value, size, align=0, color=(0.95, 0.96, 0.98, 1.0)):
    return ("UITextComponent", {"Text": value, "FontSize": size, "Color": color, "Align": align, "FontPath": ""})


CENTER = ((0.5, 0.5), (0.5, 0.5), (0.5, 0.5))


def centred(position, size, order=0, visible=True):
    return rect(*CENTER, position, size, order, visible)


def write_hud():
    entity("Game", components=[script("Game"), audio("ambience", 0.45, loop=True, autoplay=True)])

    # Full-screen layers, back to front: the scope, the hurt flash.
    full = ((0, 0), (1, 1), (0.5, 0.5), (0, 0), (0, 0))
    entity("HUD Scope", components=[rect(*full, order=1, visible=False),
                                    panel((1, 1, 1, 1), texture="Textures/scope.png")])
    entity("HUD Hurt", components=[rect(*full, order=2), panel((0.75, 0.02, 0.0, 0.0))])

    # Crosshair: four ticks round the centre, and a ring that flashes on a hit.
    white = (1, 1, 1, 0.85)
    for name, pos, size in [("Top", (0, -11), (2, 8)), ("Bottom", (0, 11), (2, 8)), ("Left", (-11, 0), (8, 2)),
                            ("Right", (11, 0), (8, 2))]:
        entity(f"HUD Cross {name}", components=[centred(pos, size, 5), panel(white, 1)])
    entity("HUD Hit", components=[centred((0, 0), (30, 30), 6, False),
                                  panel((1, 1, 1, 0), 15, 2.5, (1, 1, 1, 0.95))])

    # Bottom left: health.
    health = entity("HUD Health", components=[rect((0, 1), (0, 1), (0, 1), (28, -28), (300, 66), 5),
                                              panel((0.02, 0.03, 0.04, 0.68), 8)])
    entity("HUD Health Label", parent=health, components=[rect((0, 0), (0, 0), (0, 0), (16, 10), (120, 18)),
                                                          label("HEALTH", 13, 0, (0.7, 0.75, 0.8, 1))])
    entity("HUD Health Value", parent=health, components=[rect((1, 0), (1, 0), (1, 0), (-16, 4), (90, 30)),
                                                          label("100", 26, 2)])
    entity("HUD Health Bar", parent=health, components=[
        rect((0, 0), (0, 0), (0, 0), (16, 40), (190, 10)),
        ("UIProgressBarComponent", {"Value": 1.0, "FillColor": (0.35, 0.95, 0.55, 1), "CornerRadius": 3,
                                    "BackgroundColor": (0.1, 0.12, 0.14, 0.9), "Interactable": False})])

    # Bottom right: the weapon and its rounds.
    ammo = entity("HUD Ammo Panel", components=[rect((1, 1), (1, 1), (1, 1), (-28, -28), (260, 66), 5),
                                                panel((0.02, 0.03, 0.04, 0.68), 8)])
    entity("HUD Weapon", parent=ammo, components=[rect((0, 0), (0, 0), (0, 0), (16, 10), (150, 18)),
                                                  label("PISTOL 43", 13, 0, (0.7, 0.75, 0.8, 1))])
    entity("HUD Ammo", parent=ammo, components=[rect((0, 0), (0, 0), (0, 0), (16, 28), (120, 32)),
                                                label("8", 30, 0)])
    entity("HUD Reserve", parent=ammo, components=[rect((1, 0), (1, 0), (1, 0), (-16, 34), (110, 24)),
                                                   label("/ 48", 20, 2, (0.7, 0.75, 0.8, 1))])

    # Top: wave, drones left, score.
    top = entity("HUD Top", components=[rect((0.5, 0), (0.5, 0), (0.5, 0), (0, 22), (420, 48), 5),
                                        panel((0.02, 0.03, 0.04, 0.68), 8)])
    entity("HUD Wave", parent=top, components=[rect((0, 0), (0, 1), (0, 0.5), (18, 0), (130, 0)),
                                               label("WAVE 1", 18, 0, (1.0, 0.72, 0.3, 1))])
    entity("HUD Drones", parent=top, components=[rect((0.5, 0), (0.5, 1), (0.5, 0.5), (0, 0), (150, 0)),
                                                 label("DRONES 0", 16, 1)])
    entity("HUD Score", parent=top, components=[rect((1, 0), (1, 1), (1, 0.5), (-18, 0), (130, 0)),
                                                label("0", 18, 2)])

    task = entity("HUD Task", components=[rect((0.5, 0), (0.5, 0), (0.5, 0), (0, 74), (420, 39), 5, False),
                                          panel((0.015, 0.045, 0.065, 0.88), 6)])
    entity("HUD Route", parent=task, components=[centred((0, -3), (416, 24)), label("", 15, 1, (0.45, 0.94, 1, 1))])
    entity("HUD Transfer", parent=task, components=[
        centred((0, 13), (386, 4)), ("UIProgressBarComponent", {"Value": 0, "FillColor": (0.24, 0.95, 1, 1),
                                                                 "BackgroundColor": (0.1, 0.22, 0.28, 1)})])

    entity("HUD Message", components=[centred((0, -150), (900, 60), 7, False), label("", 44, 1, (1, 0.8, 0.35, 1))])
    entity("HUD Submessage", components=[centred((0, -100), (900, 30), 7, False), label("", 20, 1)])
    entity("HUD Points", components=[centred((70, -30), (120, 24), 7, False), label("", 18, 0, (1, 0.85, 0.4, 1))])

    # The title card, which is also the pause and game-over screen.
    card = entity("HUD Card", components=[rect(*full, order=20), panel((0.01, 0.015, 0.02, 0.72))])
    entity("HUD Title", parent=card, components=[centred((0, -120), (900, 90)), label("LOCKDOWN", 84, 1)])
    entity("HUD Tagline", parent=card, components=[centred((0, -55), (900, 30)),
                                                   label("Hold the three blue relays. Escape through the green gate.", 20, 1,
                                                         (0.8, 0.84, 0.9, 1))])
    # A button, not a click anywhere: the card also holds the sensitivity slider, which takes clicks.
    amber = (1.0, 0.62, 0.18, 0.95)
    entity("HUD Play", parent=card, components=[
        centred((-117, 25), (218, 52)), panel(amber, 8),
        ("UIButtonComponent", {"NormalColor": amber, "HoverColor": (1.0, 0.72, 0.3, 1.0),
                               "PressedColor": (0.8, 0.45, 0.1, 1.0), "Interactable": True}),
        label("BREAKOUT", 21, 1, (0.08, 0.05, 0.02, 1))])
    blue = (0.07, 0.17, 0.23, 0.96)
    entity("HUD Survival", parent=card, components=[
        centred((117, 25), (218, 52)), panel(blue, 8, 1, (0.3, 0.75, 0.9, 1)),
        ("UIButtonComponent", {"NormalColor": blue, "HoverColor": (0.1, 0.3, 0.4, 1.0),
                               "PressedColor": (0.06, 0.12, 0.19, 1.0), "Interactable": True}),
        label("SURVIVAL", 21, 1)])
    entity("HUD Sensitivity Label", parent=card, components=[centred((-150, 95), (200, 24)),
                                                             label("MOUSE SENSITIVITY", 15, 2, (0.7, 0.75, 0.8, 1))])
    entity("HUD Sensitivity", parent=card, components=[
        centred((40, 95), (160, 12)),
        ("UIProgressBarComponent", {"Value": 0.29, "FillColor": amber, "CornerRadius": 5,
                                    "BackgroundColor": (0.15, 0.17, 0.2, 0.95), "Interactable": True})])
    entity("HUD Sensitivity Value", parent=card, components=[centred((160, 95), (70, 24)), label("1.60", 16, 0)])
    entity("HUD Controls", parent=card, components=[
        centred((0, 165), (1000, 60)),
        label("WASD run    SHIFT walk (quiet, steadier aim)    SPACE jump    MOUSE aim    LMB fire    RMB aim\n"
              "R reload    F inspect pistol    1 pistol    2 scope rifle    3 AK-47    WHEEL cycle    ESC pause",
              16, 1, (0.7, 0.75, 0.8, 1))])


def write_scope_texture():
    """A rifle scope seen through: black round a clear circle, with a fine reticle (RGBA PNG)."""
    width, height = 1280, 720
    cx, cy, radius = width / 2, height / 2, height * 0.46
    rows = []
    for y in range(height):
        row = bytearray()
        for x in range(width):
            d = math.hypot(x - cx, y - cy)
            alpha = min(1.0, max(0.0, (d - radius) / 2.5))
            ring = max(0.0, 1.0 - abs(d - radius) / 6.0) * 0.6
            reticle = (abs(y - cy) < 1.0 and abs(x - cx) < radius) or (abs(x - cx) < 1.0 and abs(y - cy) < radius)
            gap = d < radius * 0.05
            a = max(alpha, ring, 0.9 if reticle and not gap else 0.0)
            row += bytes((0, 0, 0, int(a * 255)))
        rows.append(b"\x00" + bytes(row))
    raw = zlib.compress(b"".join(rows), 9)

    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)) + \
        chunk(b"IDAT", raw) + chunk(b"IEND", b"")
    os.makedirs(os.path.join(ASSETS, "Textures"), exist_ok=True)
    with open(os.path.join(ASSETS, "Textures", "scope.png"), "wb") as f:
        f.write(png)


# The sky panorama's sun: column 0.5996 of industrial_sunset_02_puresky, on the
# horizon. ImageRotation turns the panorama so the sun sits at SUN_AZIMUTH: low
# in the south-west, behind a player who starts looking north, so the warehouse
# fronts the yard faces are in warm light and the sunset is there to turn round to.
SKY_SUN_U = 0.5996
SUN_AZIMUTH = rad(-135)

HEADER = f"""Scene: Lockdown
SceneFormat: 2
Environment:
  Environment:
    SkyColor: [0.42, 0.52, 0.72]
    GroundColor: [0.28, 0.24, 0.2]
    AmbientIntensity: 0.6
    Exposure: 1.0
  Sky:
    Mode: Image
    Intensity: 1.0
    ImagePath: "Sky/industrial_sunset_02_puresky.hdr"
    ImageRotation: {math.degrees((SKY_SUN_U - 0.5) * 2 * math.pi - SUN_AZIMUTH):.2f}
    AmbientFromSky: false
  AntiAliasing:
    FXAA: true
  UI:
    ScaleWithScreen: true
    ReferenceHeight: 720
  Shadows:
    Enabled: true
    CascadeCount: 2
    Distance: 55
    SplitLambda: 0.85
    Resolution: 1024
    DepthBias: 0.6
    NormalBias: 1.5
    Softness: 1.0
  LocalShadows:
    Enabled: false
  SSAO:
    Enabled: true
    Radius: 0.7
    Intensity: 1.3
    Bias: 0.025
  Bloom:
    Enabled: false
    Intensity: 0.02
    FilterRadius: 1
Physics:
  TickRate: 120
  Gravity: [0, -9.81, 0]
Entities:"""


def main():
    write_yard()
    for name, x, z in (("Mid", 0, 6), ("West", -16, 1), ("East", 13, -9)):
        entity(name, (x, 0, z), enabled=False, components=[model(prop_path("Relay"))])
    entity("South Gate", (3, 0, 18), enabled=False, components=[model(prop_path("Exit"))])
    write_sun()
    write_player()
    write_templates()
    write_hud()
    write_scope_texture()

    os.makedirs(os.path.join(ASSETS, "Scenes"), exist_ok=True)
    with open(os.path.join(ASSETS, "Scenes", "Lockdown.unhuman"), "w") as f:
        f.write(HEADER + "\n" + "\n".join(scene_lines()) + "\n")
    scripts = os.path.join(ASSETS, "Scripts")
    os.makedirs(scripts, exist_ok=True)
    for name in sorted(os.listdir(os.path.join(HERE, "scripts"))):
        shutil.copyfile(os.path.join(HERE, "scripts", name), os.path.join(scripts, name))
    with open(os.path.join(ROOT, "Project.uheproject"), "w") as f:
        f.write("\n".join([
            "Project:",
            "  Name: Lockdown",
            '  EngineVersion: "0.1"',
            '  StartScene: "Assets/Scenes/Lockdown.unhuman"',
            "  Window:",
            "    Title: Lockdown",
            "    Width: 1600",
            "    Height: 900",
            "    Mode: Windowed",
            # Prefer mailbox where supported so old frames don't queue up.
            "    VSync: false",
            # Leave the HUD at native resolution; -renderscale 1 for the whole scene.
            "    RenderScale: 0.8",
        ]) + "\n")
    print("wrote", ROOT, f"({len(entities)} entities)")


if __name__ == "__main__":
    main()
