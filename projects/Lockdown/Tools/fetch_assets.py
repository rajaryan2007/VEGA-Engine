#!/usr/bin/env python3
"""Downloads the Poly Haven assets Lockdown uses.

    python3 projects/Lockdown/Tools/fetch_assets.py

Everything comes from Poly Haven (https://polyhaven.com), CC0, about 190 MB.
Props are used as they come: their glTF goes into Assets/Models/<asset>/,
where the scene names it. The two weapons, which the Blender build takes
apart, and the surface textures the yard is built from go into .polyhaven/,
and the sky panorama into Assets/Sky/. Files already present are kept, so a
rerun only fetches what is missing.
"""

import json
import os
import shutil
import subprocess
import sys
import urllib.request

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
MODELS = os.path.join(ROOT, "Assets", "Models")
SURFACES = os.path.join(ROOT, ".polyhaven")
SKY = os.path.join(ROOT, "Assets", "Sky")
HEADERS = {"User-Agent": "uhe-lockdown-fetch"}

# Seen at arm's length: the 2k maps.
WEAPONS = ["bolt_action_rifle_7_62", "service_pistol"]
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
# The player's arms: a rigged pair made from MakeHuman by "para" on OpenGameArt, CC0
# (https://opengameart.org/content/fps-arms-rigged-only). The Blender build poses them
# on each weapon. The download is a 7z archive, so this needs the 7z tool.
ARMS_URL = "https://opengameart.org/sites/default/files/fps%20arms.7z"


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
    if os.path.exists(os.path.join(folder, "FPS ARMS RIG 1.blend")):
        return
    archive = os.path.join(folder, "fps_arms.7z")
    save(ARMS_URL, archive)
    if not shutil.which("7z"):
        sys.exit("fetch_assets: extracting the arms needs 7z (p7zip)")
    subprocess.run(["7z", "x", "-y", f"-o{folder}", archive], check=True, stdout=subprocess.DEVNULL)


def fetch_surface(asset):
    info = files(asset)
    for key in ("Diffuse", "nor_gl", "arm"):
        entry = info[key]["2k"]
        url = (entry.get("jpg") or entry["png"])["url"]
        save(url, os.path.join(SURFACES, asset, os.path.basename(url)))


def main():
    for asset in WEAPONS:
        fetch_model(asset, "2k", SURFACES)
        print("weapon", asset, flush=True)
    for asset in PROPS:
        fetch_model(asset, "1k", MODELS)
        print("prop", asset, flush=True)
    for asset in TEXTURES:
        fetch_surface(asset)
        print("surface", asset, flush=True)
    save(files(SKY_HDRI)["hdri"]["2k"]["hdr"]["url"], os.path.join(SKY, SKY_HDRI + ".hdr"))
    print("sky", SKY_HDRI, flush=True)
    fetch_arms()
    print("arms", flush=True)
    print("done:", os.path.normpath(ROOT))
    return 0


if __name__ == "__main__":
    sys.exit(main())
