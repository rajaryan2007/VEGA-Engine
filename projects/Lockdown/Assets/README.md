# Lockdown

A first-person shooter in a freight yard at sunset: the yard's security drones
have turned, and they come over the walls in waves. A showcase of what a game
built on the engine looks like: Poly Haven's scanned props and surfaces under a
sunset panorama, cascaded and spot-light shadows, bloom and SSAO, a pistol and a
scoped rifle held in both hands, with recoil, sway, casings and impacts, 3D
sound, and drones that circle the player, fire in bursts and blow apart.

`Assets/` is not in git (about 220 MB). Build it, then open the project in the
editor and press Play, or run it with `UHE_RUNTIME -project projects/Lockdown`.
The fetch needs `7z` for the arms' archive; the build was made with Blender 5.3:

```bash
python3 projects/Lockdown/Tools/fetch_assets.py                                    # Poly Haven downloads, once
blender -b --python projects/Lockdown/Tools/blender/build.py                       # the yard, drone, weapons, effects
uv run --with numpy --with scipy python3 projects/Lockdown/Tools/make_sounds.py    # every sound, synthesised
python3 projects/Lockdown/Tools/generate_lockdown_scene.py                         # project file, scene, scripts
```

| Controls | |
|---|---|
| WASD, Shift, Space | move, sprint, jump |
| Mouse, left button, right button | look, fire, aim down sights (the rifle's scope) |
| R, 1 / 2 or the wheel | reload, switch weapon |
| Escape | release the mouse (pauses) |

| Folder | What it holds |
|---|---|
| `Models/Yard` | The ground, walls, warehouses, containers and the city around, from `Tools/layout.py`, textured with Poly Haven surfaces; the containers are one texture repainted |
| `Models/<poly haven id>` | Barrels, crates, barriers, bins, lamps, cars and the rest, as Poly Haven ships them |
| `Models/Pistol`, `PistolSlide`, `PistolMagazine`, `Rifle`, `RifleBolt` | Poly Haven's `service_pistol` and `bolt_action_rifle_7_62`, taken apart so they can move: the slide cycles on each shot, the magazine drops out on a reload, and the bolt is worked after every rifle shot |
| `Models/PistolArmRight`, `PistolArmLeft`, `RifleArmRight`, `RifleArmLeft` | The player's arms, posed on each weapon by the Blender build and baked, one model per arm so the support hand can leave the weapon to reload: a rigged pair made from MakeHuman by para on [OpenGameArt](https://opengameart.org/content/fps-arms-rigged-only), CC0, in jacket sleeves the build adds |
| `Models/Drone`, `Rotor` and the effects | Modelled by the Blender build: the drone, its rotors, muzzle flash, sparks, bullet hole, bolt, casing, fireball, debris |
| `Sounds` | Synthesised by `Tools/make_sounds.py`: shots, reloads, impacts, the drones, explosions, footsteps, the siren and the yard's ambience |
| `Sky` | Poly Haven's `industrial_sunset_02_puresky`, turned so its sun is where the scene's sun light comes from |
| `Scripts` | `Tools/scripts/*.lua`: `Game` (waves, HUD, pause, death), `Player`, `Weapon`, `Drone`, and the short-lived effects |

The yard's colliders are the same boxes `Tools/layout.py` gives the Blender
build, and every solid prop gets a box collider of its model's bounds. Every
source asset is CC0: [Poly Haven](https://polyhaven.com)'s, and the arms.
