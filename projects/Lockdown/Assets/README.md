# Lockdown

A first-person shooter in a freight yard at sunset: the yard's security drones
have turned, and they come over the walls in waves. A showcase of what a game
built on the engine looks like: Poly Haven's scanned props and surfaces under a
sunset panorama, cascaded shadows and SSAO, a pistol, a scoped rifle and an
automatic AK-47, with recoil, sway, casings, impacts and reloads the
support hand works through, 3D sound, and drones that circle the player, fire
in bursts and blow apart. The pace is a tactical shooter's: a fast run by
default, a quiet walk on Shift, and shots that only land true standing still.

**Breakout:** hold each blue ring for five seconds, in any order. Progress
stays when you leave cover to fight or retreat. Each link grants ammunition
and brings reinforcements. After the third, reach the green south gate to win.
The compass suggests the nearest unfinished relay. **Survival:** clear waves
for a score, with a breather and a resupply between waves.

To reduce the load on an integrated GPU, every prop is
decimated to a triangle budget by the Blender build, the sun is the only
shadow-casting light, and the game draws its 3D scene at 80% of the window
(`RenderScale` in `Project.uheproject`, or `-renderscale 1` on the command
line) with the HUD at full resolution.

`Assets/` is not in git (about 220 MB). Build it, then open the project in the
editor and press Play, or run it with `UHE_RUNTIME -project projects/Lockdown`.
The fetch needs Node.js with npm (`npx`) to unpack the rigs. The build uses Blender 5.3:

```bash
python3 projects/Lockdown/Tools/fetch_assets.py                                    # props, weapons and arm rigs
blender -b --python projects/Lockdown/Tools/blender/build.py                       # the yard, drone, weapons, effects
uv run --with numpy --with scipy python3 projects/Lockdown/Tools/make_sounds.py    # every sound, synthesised
python3 projects/Lockdown/Tools/generate_lockdown_scene.py                         # project file, scene, scripts
```

| Controls | |
|---|---|
| WASD, Shift, Space | run, walk (quiet, steadier aim), jump |
| Mouse, left button, right button | look, fire, aim down sights (the rifle's scope) |
| 1 / 2 / 3 or wheel | Pistol 43 / scoped rifle / AK-47; wheel cycles in either direction |
| R, F | reload, inspect the pistol (aim or fire to interrupt) |
| Hold left button with the AK-47 | automatic fire |
| Escape | pause: the card there sets the mouse sensitivity, in Counter-Strike's units (Valorant's × 3.18) |

| Folder | What it holds |
|---|---|
| `Models/Yard` | The ground, walls, warehouses, containers and the city around, from `Tools/layout.py`, textured with Poly Haven surfaces; the containers are one texture repainted |
| `Models/<poly haven id>` | Barrels, crates, barriers, bins, lamps, cars and the rest, fetched into `.polyhaven/` and decimated to 2,500 triangles each |
| `Models/Pistol43` | Animated pistol and hands, with separate partial and empty reloads, fire and inspection |
| `Models/AK47`, `AKMagazine`, `AKCarrier` | Automatic rifle with a detachable magazine and cycling action |
| `Models/Rifle`, `RifleBolt`, `RifleArm*` | Poly Haven's `bolt_action_rifle_7_62` and the gloved arms shared by both rifles |
| `Models/Drone`, `Rotor` and the effects | Modelled by the Blender build: the drone, its rotors, muzzle flash, sparks, bullet hole, bolt, casing, fireball, debris |
| `Sounds` | Synthesised by `Tools/make_sounds.py`: shots, reloads, impacts, the drones, explosions, footsteps, the siren and the yard's ambience |
| `Sky` | Poly Haven's `industrial_sunset_02_puresky`, turned so its sun is where the scene's sun light comes from |
| `Scripts` | `Tools/scripts/*.lua`: `Game` (waves, HUD, pause, death), `Player`, `Weapon`, `Drone`, and the short-lived effects |

The yard's colliders are the same boxes `Tools/layout.py` gives the Blender
build, and every solid prop gets a box collider of its model's bounds.

## Asset credits

The yard, scoped rifle and sky use [Poly Haven](https://polyhaven.com) assets (CC0).
The following assets are [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
Keep these credits with distributions:

- [Pistol 43 Tactical | FPS Animations](https://skfb.ly/oMt7u) by Vlasov Daniil
  (dan741vlasov). Weapon scale corrected to match the hands, materials adjusted,
  clips selected and renamed for the game.
- [Ak47](https://skfb.ly/6unpx) by wburton (wburton95). Converted to metres,
  separated the magazine and carrier, fitted rifle arms and animated in Lua.
- [Fps arms](https://sketchfab.com/3d-models/fps-arms-9452ce4cddde4110a4fd73e555a8e412) by bumstrum (DJMaesen).
- [FPS animations sniper rifle](https://sketchfab.com/3d-models/fps-animations-sniper-rifle-c15ae8393d824f5b929e3f69691cdd31) by ccransh.
- Rigs and textures adapted via [Ironline](https://github.com/cktang88/3d-fps/tree/9a32eab95bb71b0e3081027c52ee3e048314708e).
  The grip used [Naudaff3D's M24](https://sketchfab.com/3d-models/m24-bounty-hunter-sniper-rifle-d40e74e2259549f5b025807163f1028c).
  Lockdown removes the M24 and its skeleton, refits and separates the
  arms, adjusts the leather colour and animates the resulting meshes in Lua.
