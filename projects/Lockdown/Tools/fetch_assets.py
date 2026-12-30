#!/usr/bin/env python3
"""Downloads the assets Lockdown uses.

    python3 projects/Lockdown/Tools/fetch_assets.py

The yard and scoped rifle come from Poly Haven (CC0). The pistol, AK and hand rigs are CC BY 4.0
(see Assets/README.md); npx unpacks their mesh compression for Blender.
Everything the Blender build works from goes into .polyhaven/: the props,
which it brings down to a triangle budget, the weapons, which it takes
apart, and the surface textures the yard is built from. The sky panorama goes
straight into Assets/Sky/. Files already present are kept, so a
rerun only fetches what is missing.
"""

import json
import os
import shutil
import subprocess
import sys
import urllib.request

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
SURFACES = os.path.join(ROOT, ".polyhaven")
SKY = os.path.join(ROOT, "Assets", "Sky")
HEADERS = {"User-Agent": "uhe-lockdown-fetch"}

# Seen at arm's length: the 2k maps.
WEAPONS = ["bolt_action_rifle_7_62"]
# Original Sketchfab downloads mirrored with their CC BY metadata intact.
VIEWMODELS = {
    "Pistol43": ("https://raw.githubusercontent.com/arthurlegal552/fps-thing/"
                 "007d3c95a159e6afd934999230b560baa0d37049/assets/pistol_43_tactical__fps_animations.glb",
                 "1a4c9d15818a4522aedbeb70919a17da"),
    "AK47": ("https://huggingface.co/datasets/allenai/objaverse/resolve/main/glbs/000-057/"
             "831519a097d84e079fd8bc4b15e5b57d.glb", "831519a097d84e079fd8bc4b15e5b57d"),
}
# Seen across a yard: 1k is what a 1080p frame can show of them.
PROPS = ["Barrel_01", "Barrel_02", "barrel_03", "wooden_crate_01", "wooden_crate_02", "old_military_crate",
         "concrete_road_barrier_02", "metal_trash_can", "propane_tank", "portable_generator",
         "exterior_aircon_unit", "security_light", "utility_box_01", "utility_box_02", "old_tyre",
         "cardboard_box_01", "worn_metal_rack", "covered_car", "hand_truck", "plastic_crate_03", "ammo_box",
         "metal_jerrycan_green", "korean_fire_extinguisher_01", "water_manhole_cover", "security_camera_02",
         "modular_industrial_pipes_01", "industrial_wall_lamp", "rollershutter_door"]
# Surfaces of the yard's ground, walls, buildings and containers: colour, normal, ARM.
TEXTURES = ["asphalt_02", "concrete_floor_worn_001", "concrete_wall_006", "factory_brick", "container_side",
            "rusty_corrugated_iron", "box_profile_metal_sheet", "painted_metal_shutter", "metal_plate",
            "rusty_metal_02", "painted_concrete"]
SKY_HDRI = "industrial_sunset_02_puresky"
# Keep the hand skeleton, grip poses and external textures at the same revision.
RIG_URL = ("https://raw.githubusercontent.com/cktang88/3d-fps/"
           "9a32eab95bb71b0e3081027c52ee3e048314708e/public/assets/models/fp/")


def get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers=HEADERS), timeout=600) as r:
        return r.read()


def save(url, path):
    if os.path.exists(path):
        return
    os.makedirs(os.path.dirname(path), exist_ok=True)
    data = get(url)
    with open(path + ".part", "wb") as f:
        f.write(data)
    os.replace(path + ".part", path)


def files(asset):
    return json.loads(get(f"https://api.polyhaven.com/files/{asset}"))


def fetch_model(asset, res, into):
    gltf = files(asset)["gltf"][res]["gltf"]
    root = os.path.join(into, asset)
    save(gltf["url"], os.path.join(root, asset + ".gltf"))
    for rel, entry in gltf["include"].items():
        save(entry["url"], os.path.join(root, rel))


def fetch_arms():
    folder = os.path.join(SURFACES, "fps_arms")
    for name in ("arms_basecolor.webp", "arms_normal.webp"):
        save(RIG_URL + name, os.path.join(folder, name))
    source = os.path.join(folder, "m24.glb")
    target = os.path.join(folder, "m24_unpacked.glb")
    if os.path.exists(target):
        return
    npx = shutil.which("npx")
    if not npx:
        sys.exit("fetch_assets: install Node.js with npm (npx) to unpack the hand rig")
    save(RIG_URL + "m24.glb", source)
    temp = os.path.join(folder, "m24.part.glb")
    subprocess.run([npx, "--yes", "@gltf-transform/cli@4.3.0", "dequantize", source, temp], check=True)
    os.replace(temp, target)


def fetch_viewmodels():
    for name, (url, uid) in VIEWMODELS.items():
        path = os.path.join(SURFACES, name + ".glb")
        save(url, path)
        with open(path, "rb") as f:
            header = f.read(20)
            if header[:4] != b"glTF" or header[16:] != b"JSON":
                sys.exit(f"fetch_assets: invalid model: {path}")
            info = json.loads(f.read(int.from_bytes(header[12:16], "little")))["asset"]["extras"]
        if not info["source"].endswith(uid) or not info["license"].startswith("CC-BY-4.0"):
            sys.exit(f"fetch_assets: unexpected model or licence: {path}")
        print(name, info["author"], flush=True)


def fetch_surface(asset):
    info = files(asset)
    for key in ("Diffuse", "nor_gl", "arm"):
        entry = info[key]["2k"]
        url = (entry.get("jpg") or entry["png"])["url"]
        save(url, os.path.join(SURFACES, asset, os.path.basename(url)))


def main():
    fetch_viewmodels()
    fetch_arms()
    print("arms", flush=True)
    for asset in WEAPONS:
        fetch_model(asset, "2k", SURFACES)
        print("weapon", asset, flush=True)
    for asset in PROPS:
        fetch_model(asset, "1k", SURFACES)
        print("prop", asset, flush=True)
    for asset in TEXTURES:
        fetch_surface(asset)
        print("surface", asset, flush=True)
    save(files(SKY_HDRI)["hdri"]["2k"]["hdr"]["url"], os.path.join(SKY, SKY_HDRI + ".hdr"))
    print("sky", SKY_HDRI, flush=True)
    print("done:", os.path.normpath(ROOT))
    return 0


if __name__ == "__main__":
    sys.exit(main())
