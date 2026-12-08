"""Warehouse layout: the single source of truth for world, map and stations.

Frame: `map` == Gazebo world frame. Origin in the centre of the hall,
+X towards the dispatch area (east), +Y north. Units: metres / radians.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

# ----------------------------------------------------------------- building shell
HALL_X = (-15.0, 15.0)
HALL_Y = (-10.0, 10.0)
WALL_T = 0.3
WALL_H = 8.0

PARTITION_X = 7.5
PARTITION_T = 0.2
PARTITION_H = 4.5


@dataclass(frozen=True)
class Door:
    name: str
    x: float
    y: float          # centre of the opening
    width: float = 2.0
    height: float = 3.0


DOORS = [Door("door_d1", PARTITION_X, 1.0), Door("door_d2", PARTITION_X, -7.8)]

# truck (roller) doors on the outer walls - decorative, always closed
TRUCK_DOORS = [
    ("west", -15.0, 6.5, 2.8),
    ("east", 15.0, 6.0, 3.0),
    ("east", 15.0, 0.0, 3.0),
    ("east", 15.0, -6.0, 3.0),
]

# ----------------------------------------------------------------- storage racks
# rows run along X; each row: (label, y_min, y_max)
RACK_ROWS = [("A", 6.9, 8.0), ("B", 2.2, 4.4), ("C", -2.5, -0.3), ("D", -6.1, -5.0)]
RACK_SEGMENTS = [(-7.0, -2.0), (0.0, 5.0)]
RACK_LEVELS = [0.0, 1.35, 2.7, 4.05]     # beam heights (floor level first)
RACK_HEIGHT = 5.0
RACK_BAY = 2.5

# aisles between rows (name, y centre) - used for signage and floor paint
AISLES = [("1", 5.65), ("2", 0.95), ("3", -3.75)]


@dataclass(frozen=True)
class Block:
    """Axis aligned static obstacle that appears both in Gazebo and on the map."""
    name: str
    x0: float
    x1: float
    y0: float
    y1: float
    z1: float = 1.0

    @property
    def center(self):
        return ((self.x0 + self.x1) / 2, (self.y0 + self.y1) / 2, self.z1 / 2)

    @property
    def size(self):
        return (self.x1 - self.x0, self.y1 - self.y0, self.z1)


def _pallet(name, cx, cy, w=1.2, d=1.0, h=1.25):
    return Block(name, cx - w / 2, cx + w / 2, cy - d / 2, cy + d / 2, h)


INBOUND_PALLETS = [
    _pallet("in_p1", -14.2, 9.2), _pallet("in_p2", -12.9, 9.2, h=0.95),
    _pallet("in_p3", -14.2, 8.0, h=1.45), _pallet("in_p4", -12.9, 8.0),
    _pallet("in_p5", -14.2, 5.0), _pallet("in_p6", -12.9, 5.0, h=0.8),
    _pallet("in_p7", -14.2, 3.8, h=1.5), _pallet("in_p8", -12.9, 3.8, h=1.1),
]
CONVEYOR = Block("conveyor", -15.0, -12.2, 6.1, 6.9, 0.9)
QC_BENCH = Block("qc_bench", -15.0, -13.9, -3.0, -0.5, 0.95)
CHARGER = Block("charger", -15.0, -14.55, -8.0, -7.0, 1.15)
CHARGER_PAD = (-13.8, -7.5)

DISPATCH_DOCKS = [6.0, 0.0, -6.0]       # y of each outbound dock door
DISPATCH_PALLETS = []
for _i, _yd in enumerate(DISPATCH_DOCKS, start=1):
    DISPATCH_PALLETS.append(_pallet(f"out{_i}_a", 14.2, _yd + 0.8, w=1.0, d=1.2, h=1.2 + 0.1 * _i))
    DISPATCH_PALLETS.append(_pallet(f"out{_i}_b", 14.2, _yd - 0.8, w=1.0, d=1.2, h=0.9 + 0.15 * _i))

STAGING = [
    Block("stage_n", 7.8, 8.9, 3.6, 5.6, 1.4),
    Block("stage_s", 7.8, 8.9, -3.6, -1.6, 1.1),
]

# hazmat cage: closed fence in the north-east corner (target of the unreachable goal test)
CAGE = (9.5, 12.5, 7.6, 10.0)
CAGE_T = 0.08
CAGE_H = 2.4


def cage_blocks():
    x0, x1, y0, y1 = CAGE
    t = CAGE_T
    return [
        Block("cage_s", x0, x1, y0, y0 + t, CAGE_H),
        Block("cage_w", x0, x0 + t, y0, y1, CAGE_H),
        Block("cage_e", x1 - t, x1, y0, y1, CAGE_H),
    ]


def rack_blocks():
    out = []
    for label, y0, y1 in RACK_ROWS:
        for k, (x0, x1) in enumerate(RACK_SEGMENTS, start=1):
            out.append(Block(f"rack_{label}{k}", x0, x1, y0, y1, RACK_HEIGHT))
    return out


def wall_blocks():
    (x0, x1), (y0, y1), t = HALL_X, HALL_Y, WALL_T
    walls = [
        Block("wall_n", x0 - t, x1 + t, y1, y1 + t, WALL_H),
        Block("wall_s", x0 - t, x1 + t, y0 - t, y0, WALL_H),
        Block("wall_w", x0 - t, x0, y0, y1, WALL_H),
        Block("wall_e", x1, x1 + t, y0, y1, WALL_H),
    ]
    # partition with door openings
    px, pt = PARTITION_X, PARTITION_T
    cuts = sorted((d.y - d.width / 2, d.y + d.width / 2) for d in DOORS)
    y = y0
    for i, (c0, c1) in enumerate(cuts):
        walls.append(Block(f"partition_{i}", px - pt / 2, px + pt / 2, y, c0, PARTITION_H))
        y = c1
    walls.append(Block(f"partition_{len(cuts)}", px - pt / 2, px + pt / 2, y, y1, PARTITION_H))
    return walls


def static_blocks():
    return (wall_blocks() + rack_blocks() + INBOUND_PALLETS + [CONVEYOR, QC_BENCH, CHARGER]
            + DISPATCH_PALLETS + STAGING + cage_blocks())


# ----------------------------------------------------------------- stations
@dataclass(frozen=True)
class Station:
    name: str
    x: float
    y: float
    yaw: float
    kind: str
    label: str


STATIONS = [
    Station("HOME_DOCK", CHARGER_PAD[0], CHARGER_PAD[1], math.pi, "dock", "Charging dock"),
    Station("INBOUND", -11.2, 6.5, math.pi, "pickup", "Inbound conveyor"),
    Station("QC_STATION", -12.8, -1.75, math.pi, "pickup", "Quality control"),
    Station("RACK_A", -4.5, 5.65, 0.0, "pickup", "Aisle 1 / rack A"),
    Station("RACK_B", 2.5, 0.95, 0.0, "pickup", "Aisle 2 / rack B"),
    Station("RACK_C", -4.5, -3.75, math.pi, "pickup", "Aisle 3 / rack C"),
    Station("DISPATCH_1", 12.2, 6.0, 0.0, "dropoff", "Outbound dock 1"),
    Station("DISPATCH_2", 12.2, 0.0, 0.0, "dropoff", "Outbound dock 2"),
    Station("DISPATCH_3", 12.2, -6.0, 0.0, "dropoff", "Outbound dock 3"),
    Station("HAZMAT_CAGE", 11.0, 8.75, 0.0, "restricted", "Closed hazmat cage"),
]

ROBOT_START = (CHARGER_PAD[0], CHARGER_PAD[1], math.pi)

# ----------------------------------------------------------------- dynamic actors
FORKLIFT_START = (9.6, -8.6, math.pi / 2)
FORKLIFT_ROUTE = [(9.6, -8.6), (9.6, 5.0)]
OBSTACLE_PARK = (22.0, 12.0)          # pallet cart waits outside the building

# ----------------------------------------------------------------- lighting grid
LIGHT_X = [-12.5, -7.5, -2.5, 2.5, 7.5, 12.5]
LIGHT_Y = [-7.0, -2.0, 3.0, 7.5]
TRUSS_X = [-15.0 + 2.5 * i for i in range(13)]
PURLIN_Y = [-7.5, -2.5, 2.5, 7.5]

# ----------------------------------------------------------------- map
MAP_RESOLUTION = 0.05
MAP_ORIGIN = (-15.5, -10.5)
MAP_SIZE = (31.0, 21.0)
