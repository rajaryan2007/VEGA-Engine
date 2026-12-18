"""The yard's layout, shared by the Blender build (what is drawn) and the scene generator (what collides).

Engine space: +Y up, the player starts in the south (+Z) looking north (-Z).
A Blender point (x, y, z) is (x, z, -y) here. Sizes are full extents in metres,
yaw is degrees about +Y.
"""

from collections import namedtuple

# A box of the yard: drawn by the Blender build, a static collider in the scene
# unless `solid` is off. `surface` names a Poly Haven texture set; `tile` is the
# metres one repeat of it covers; `tint`, when given, repaints it: the texture's
# detail around that average colour (sRGB), so one green container texture
# gives containers of every colour.
Box = namedtuple("Box", "name center size yaw surface tile tint solid roll", defaults=(1.0, None, True, 0.0))

CONTAINER = (6.06, 2.59, 2.44)
WALL_H = 4.0

BOXES = [
    # The ground reaches well past the walls, under the buildings around the yard.
    Box("Ground", (0, -0.1, 0), (160, 0.2, 160), 0, "asphalt_02", 5.0),
    # Two centimetres proud of the asphalt: enough not to flicker against it,
    # too little for a prop standing on it to look sunk.
    Box("Pad West", (-17, 0.0, 4), (22, 0.04, 16), 0, "concrete_floor_worn_001", 4.0, solid=False),
    Box("Pad Dock", (-10, 0.0, -9.5), (34, 0.04, 5), 0, "concrete_floor_worn_001", 4.0, solid=False),

    # Perimeter.
    Box("Wall South", (0, WALL_H / 2, 22.2), (60.8, WALL_H, 0.4), 0, "concrete_wall_006", 3.0),
    Box("Wall North", (0, WALL_H / 2, -22.2), (60.8, WALL_H, 0.4), 0, "concrete_wall_006", 3.0),
    Box("Wall West", (-30.2, WALL_H / 2, 0), (0.4, WALL_H, 44.8), 0, "concrete_wall_006", 3.0),
    Box("Wall East", (30.2, WALL_H / 2, 0), (0.4, WALL_H, 44.8), 0, "concrete_wall_006", 3.0),
    Box("Wall Cap South", (0, WALL_H + 0.06, 22.2), (61.2, 0.12, 0.6), 0, "painted_concrete", 2.0),
    Box("Wall Cap North", (0, WALL_H + 0.06, -22.2), (61.2, 0.12, 0.6), 0, "painted_concrete", 2.0),
    Box("Wall Cap West", (-30.2, WALL_H + 0.06, 0), (0.6, 0.12, 45.2), 0, "painted_concrete", 2.0),
    Box("Wall Cap East", (30.2, WALL_H + 0.06, 0), (0.6, 0.12, 45.2), 0, "painted_concrete", 2.0),

    # Warehouse A along the north wall, with a loading dock and a ramp up to it.
    Box("Warehouse A", (-10, 4.5, -17), (32, 9, 10), 0, "factory_brick", 2.5),
    Box("Warehouse A Roof", (-10, 9.15, -17), (32.8, 0.3, 10.8), 0, "box_profile_metal_sheet", 3.0),
    Box("Warehouse A Plinth", (-10, 0.5, -11.9), (32.2, 1.0, 0.3), 0, "painted_concrete", 2.0),
    Box("Dock", (-11, 0.6, -10.5), (22, 1.2, 3), 0, "painted_concrete", 3.0),
    Box("Dock Edge", (-11, 1.17, -9.02), (22, 0.06, 0.06), 0, "metal_plate", 1.0, (0.85, 0.6, 0.05)),
    Box("Ramp", (1.96, 0.456, -10.5), (4.18, 0.3, 3), 0, "painted_concrete", 3.0, roll=-16.7),

    # Warehouse B on the east side: corrugated iron on a frame.
    Box("Warehouse B", (25, 3.5, 3), (10, 7, 22), 0, "rusty_corrugated_iron", 3.0),
    Box("Warehouse B Roof", (25, 7.15, 3), (10.8, 0.3, 22.8), 0, "box_profile_metal_sheet", 3.0),

    # Shipping containers: cover, and two stacks to look over the yard from.
    Box("Container 1", (-24, 1.295, 2), CONTAINER, 90, "container_side", 2.6, (0.16, 0.27, 0.23)),
    Box("Container 2", (-24, 3.885, 2), CONTAINER, 90, "container_side", 2.6, (0.4, 0.11, 0.08)),
    Box("Container 3", (-13, 1.295, 13), CONTAINER, 0, "container_side", 2.6, (0.12, 0.2, 0.33)),
    Box("Container 4", (9, 1.295, -3), CONTAINER, 20, "container_side", 2.6, (0.52, 0.24, 0.07)),
    Box("Container 5", (12.5, 1.295, 11), CONTAINER, 90, "container_side", 2.6, (0.2, 0.3, 0.2)),
    Box("Container 6", (12.5, 3.885, 11), CONTAINER, 90, "container_side", 2.6, (0.52, 0.4, 0.1)),
    Box("Container 7", (-5, 1.295, 1), CONTAINER, -12, "container_side", 2.6, (0.28, 0.28, 0.27)),
    Box("Container 8", (19, 1.295, -16), CONTAINER, 0, "container_side", 2.6, (0.3, 0.08, 0.06)),

    # The city beyond the walls: silhouettes against the sunset, never reached.
    Box("Block 1", (-48, 11, -40), (24, 22, 18), 8, "concrete_wall_006", 4.0, solid=False),
    Box("Block 2", (-12, 16, -52), (30, 32, 16), 0, "factory_brick", 4.0, solid=False),
    Box("Block 3", (22, 9, -44), (22, 18, 20), -6, "concrete_wall_006", 4.0, solid=False),
    Box("Block 4", (52, 13, -14), (18, 26, 28), 0, "factory_brick", 4.0, solid=False),
    Box("Block 5", (50, 7, 22), (20, 14, 24), 12, "rusty_corrugated_iron", 4.0, solid=False),
    Box("Block 6", (12, 10, 46), (36, 20, 16), 0, "concrete_wall_006", 4.0, solid=False),
    Box("Block 7", (-30, 6, 42), (26, 12, 18), -4, "factory_brick", 4.0, solid=False),
    Box("Block 8", (-60, 7, 10), (18, 14, 26), 0, "concrete_wall_006", 4.0, solid=False),
    Box("Chimney", (34, 22, -40), (3, 44, 3), 0, "factory_brick", 3.0, solid=False),
]

# Poly Haven props, placed as they come: asset, position (on the ground unless
# y says otherwise), yaw. `solid` props get a box collider of their bounds.
Prop = namedtuple("Prop", "asset position yaw solid", defaults=(True,))

PROPS = [
    # Barricades across the middle of the yard.
    Prop("concrete_road_barrier_02", (-9.5, 0, 7), 0),
    Prop("concrete_road_barrier_02", (-7.9, 0, 7), 4),
    Prop("concrete_road_barrier_02", (3.5, 0, 6.5), -8),
    Prop("concrete_road_barrier_02", (5.1, 0, 6.3), -4),
    Prop("concrete_road_barrier_02", (16, 0, 2), 90),
    Prop("concrete_road_barrier_02", (-18, 0, -5), 80),
    Prop("concrete_road_barrier_02", (-1, 0, -7), 0),
    # Barrels in clusters.
    Prop("Barrel_01", (-20.5, 0, 9), 0),
    Prop("Barrel_02", (-20.0, 0, 9.6), 40),
    Prop("barrel_03", (-19.4, 0, 9.0), 10),
    Prop("Barrel_01", (7.2, 0, 1.2), 70),
    Prop("Barrel_02", (6.7, 0, 0.6), 0),
    Prop("barrel_03", (17.5, 0, -10), 0),
    Prop("Barrel_02", (18.1, 0, -9.6), 30),
    Prop("Barrel_01", (-27.5, 0, -8), 0),
    Prop("Barrel_01", (-27.4, 0, -8.6), 120),
    # Crates and boxes.
    Prop("old_military_crate", (-2, 0, 12.5), 15),
    Prop("old_military_crate", (-2.1, 0.3, 12.6), 8),
    Prop("wooden_crate_02", (-12.6, 0, 9.4), 20),
    Prop("wooden_crate_01", (-12.0, 0, 10.4), -10),
    Prop("wooden_crate_02", (21.5, 0, -12.5), 0),
    Prop("wooden_crate_01", (-6.5, 1.2, -10.4), 0),
    Prop("cardboard_box_01", (-14.5, 1.2, -10.2), 30, False),
    Prop("cardboard_box_01", (-14.0, 1.2, -10.8), 5, False),
    Prop("plastic_crate_03", (-15.2, 1.2, -10.6), 0, False),
    Prop("ammo_box", (-1.6, 0.6, 12.2), 40, False),
    # Vehicles, bins, machinery.
    Prop("covered_car", (24, 0, 17), 75),
    Prop("covered_car", (-26.5, 0, 16), 5),
    Prop("metal_trash_can", (-28.8, 0, -14), 90),
    Prop("metal_trash_can", (8, 0, 20.9), 180),
    Prop("portable_generator", (17.8, 0, 6), -30),
    Prop("propane_tank", (18.3, 0, 7.0), 0),
    Prop("propane_tank", (18.7, 0, 6.6), 0),
    Prop("hand_truck", (-17, 1.2, -10.0), 60, False),
    Prop("worn_metal_rack", (-25, 0, -11.6), 0),
    Prop("metal_jerrycan_green", (-24.2, 0, -11.2), 20, False),
    Prop("korean_fire_extinguisher_01", (19.7, 0, -1.4), 270, False),
    Prop("old_tyre", (10.5, 0.3, 4.6), 0, False),
    Prop("water_manhole_cover", (0, 0.02, 2), 0, False),
    Prop("water_manhole_cover", (-8, 0.02, 16), 0, False),
    # On the walls.
    Prop("exterior_aircon_unit", (-22, 3.2, -11.7), 0, False),
    Prop("exterior_aircon_unit", (-2, 3.2, -11.7), 0, False),
    Prop("utility_box_02", (19.6, 0, 6), 270),
    Prop("utility_box_01", (-29.8, 0, 6), 90),
    Prop("modular_industrial_pipes_01", (19.85, 3.5, 10), 270, False),
    Prop("security_camera_02", (-26, 7.5, -11.7), 200, False),
    Prop("security_camera_02", (20.1, 6, -7.5), 300, False),
]

# Doors on the warehouse fronts (rollershutter_door: 3.08 wide, origin 0.54 in from its left edge).
DOORS = [((-21, 1.2, -11.95), 0), ((-14, 1.2, -11.95), 0), ((-7, 1.2, -11.95), 0), ((19.95, 0, 0), 270)]

# Lamps over the yard: a wall fitting and the spot light under it. Warm sodium
# lamps on the brick, cold security floods on the steel. In the low sun only the
# floods on the dock throw shadows worth their cost, and the small wall fittings
# are dark: in daylight their light is not seen, and every light is paid for
# at every pixel it reaches.
Lamp = namedtuple("Lamp", "asset position yaw color intensity shadows")
LAMPS = [
    Lamp("security_light", (-24, 6.0, -11.75), 0, (1.0, 0.62, 0.3), 60, False),
    Lamp("security_light", (-10, 6.0, -11.75), 0, (1.0, 0.62, 0.3), 60, True),
    Lamp("security_light", (4, 6.0, -11.75), 0, (1.0, 0.62, 0.3), 60, False),
    Lamp("security_light", (19.75, 5.2, -6), 270, (0.75, 0.85, 1.0), 55, False),
    Lamp("security_light", (19.75, 5.2, 9), 270, (0.75, 0.85, 1.0), 55, False),
    Lamp("industrial_wall_lamp", (-29.95, 3.2, -4), 90, None, 0, False),
    Lamp("industrial_wall_lamp", (-29.95, 3.2, 12), 90, None, 0, False),
    Lamp("industrial_wall_lamp", (-10, 3.2, 21.95), 180, None, 0, False),
    Lamp("industrial_wall_lamp", (10, 3.2, 21.95), 180, None, 0, False),
]

PLAYER_START = (0.0, 0.0, 17.0)
