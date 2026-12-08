"""AURORA-01 visual meshes.  Frames match aurora_description/urdf:
base_link sits on the drive-wheel axle (0.085 m above the floor), X forward."""
from __future__ import annotations

import math
import os

from . import textures as T
from .mesh import Material, MeshBuilder, rot_x, translate

AXLE_Z = 0.085          # base_link height above the floor
WHEEL_R = 0.085
WHEEL_W = 0.05
WHEEL_Y = 0.215


def materials(tex_dir: str) -> dict:
    os.makedirs(tex_dir, exist_ok=True)
    t = lambda n: os.path.join(tex_dir, n)  # noqa: E731
    return {
        "shell": Material("aurora_shell", (0.92, 0.93, 0.95, 1), 0.15, 0.32),
        "chassis": Material("aurora_chassis", (0.11, 0.12, 0.14, 1), 0.45, 0.38),
        "trim": Material("aurora_trim", (0.2, 0.22, 0.25, 1), 0.6, 0.3),
        "rubber": Material("aurora_rubber", (0.04, 0.04, 0.045, 1), 0.0, 0.85),
        "mat": Material("aurora_deck", (1, 1, 1, 1), 0.0, 0.8, texture=T.rubber_mat(t("deck_mat.png"))),
        "status": Material("aurora_status_led", (0.3, 0.9, 1, 1), 0.0, 0.2, emissive=(0.0, 0.8, 1.0)),
        "head": Material("aurora_headlight", (1, 1, 1, 1), 0.0, 0.2, emissive=(1.0, 0.98, 0.92)),
        "tail": Material("aurora_taillight", (1, 0.1, 0.08, 1), 0.0, 0.2, emissive=(1.0, 0.05, 0.03)),
        "glass": Material("aurora_glass", (0.03, 0.05, 0.07, 1), 0.9, 0.05),
        "chrome": Material("aurora_chrome", (0.8, 0.82, 0.85, 1), 1.0, 0.15),
        "estop": Material("aurora_estop", (0.85, 0.06, 0.05, 1), 0.1, 0.35),
        "estop_base": Material("aurora_estop_base", (0.98, 0.78, 0.05, 1), 0.1, 0.45),
        "battery_on": Material("aurora_battery_on", (0.3, 1, 0.5, 1), 0.0, 0.2, emissive=(0.1, 0.95, 0.4)),
        "battery_off": Material("aurora_battery_off", (0.08, 0.15, 0.1, 1), 0.0, 0.4),
        "label": Material("aurora_label", (1, 1, 1, 1), 0.2, 0.35,
                          texture=T.label_panel(t("aurora01_label.png"), "AURORA-01")),
        "label_front": Material("aurora_label_front", (1, 1, 1, 1), 0.2, 0.35,
                                texture=T.label_panel(t("aurora_front.png"), "AURORA", w=1024, h=200)),
    }


def body(M: dict) -> MeshBuilder:
    """Chassis + shell + head module, everything rigidly attached to base_link."""
    mb = MeshBuilder("aurora_body")
    z = lambda world_z: world_z - AXLE_Z  # noqa: E731  (world height -> base_link)
    L, W = 0.74, 0.44
    # lower chassis (graphite) with wheel arches left open
    mb.box(M["chassis"], (0.0, 0.0, z(0.15)), (L - 0.06, W - 0.08, 0.2))
    for sx, length in ((0.235, 0.27), (-0.235, 0.27)):
        for sy in (-1, 1):
            mb.box(M["shell"], (sx, sy * (W / 2 + 0.03), z(0.17)), (length, 0.06, 0.2))
            mb.box(M["status"], (sx, sy * (W / 2 + 0.061), z(0.255)), (length - 0.02, 0.004, 0.012), faces="yY")
    # wheel arch hoods
    for sy in (-1, 1):
        mb.box(M["chassis"], (0.0, sy * (W / 2 + 0.03), z(0.24)), (0.2, 0.06, 0.04))
    # front + rear bumpers
    mb.box(M["rubber"], (L / 2 - 0.01, 0, z(0.1)), (0.05, W + 0.1, 0.1))
    mb.box(M["rubber"], (-L / 2 + 0.01, 0, z(0.1)), (0.05, W + 0.1, 0.1))
    mb.box(M["trim"], (L / 2 + 0.016, 0, z(0.1)), (0.004, 0.08, 0.03), faces="X")      # front ToF window
    mb.box(M["trim"], (-L / 2 - 0.016, 0, z(0.1)), (0.004, 0.08, 0.03), faces="x")     # rear ToF window
    # top deck / cargo platform
    mb.box(M["shell"], (-0.08, 0, z(0.285)), (0.5, W + 0.1, 0.03))
    mb.box(M["mat"], (-0.08, 0, z(0.3015)), (0.46, W + 0.04, 0.003), faces="Z", uv_scale=4)
    for sy in (-1, 1):
        mb.box(M["trim"], (-0.08, sy * (W / 2 + 0.04), z(0.315)), (0.5, 0.02, 0.03))
    # head module (front), lidar sits on top of it
    hx0, hx1 = 0.17, 0.37
    mb.box(M["shell"], ((hx0 + hx1) / 2, 0, z(0.37)), (hx1 - hx0, W + 0.1, 0.2))
    mb.box(M["chassis"], ((hx0 + hx1) / 2, 0, z(0.465)), (hx1 - hx0 - 0.02, 0.3, 0.01))
    # front face: black glass panel with headlights, stereo camera and the AURORA mark
    mb.box(M["glass"], (hx1 + 0.002, 0, z(0.372)), (0.006, W + 0.02, 0.165), faces="xXyYzZ")
    mb.box(M["label_front"], (hx1 + 0.0055, 0, z(0.333)), (0.002, 0.26, 0.05), faces="X", uv_mode="unit")
    for sy in (-1, 1):
        mb.box(M["head"], (hx1 + 0.006, sy * 0.165, z(0.425)), (0.004, 0.12, 0.018), faces="X")
        mb.box(M["tail"], (-L / 2 - 0.0, sy * 0.2, z(0.24)), (0.004, 0.1, 0.022), faces="x")
    mb.box(M["status"], (hx1 + 0.002, 0, z(0.282)), (0.004, W + 0.1, 0.01), faces="X")
    mb.box(M["status"], (-L / 2 - 0.0, 0, z(0.205)), (0.004, W - 0.02, 0.008), faces="x")
    # chamfer strip on the head top edge
    mb.box(M["trim"], (hx1 - 0.015, 0, z(0.468)), (0.03, W + 0.1, 0.006))
    # rear face of the head: battery gauge (5 segments) facing the cargo deck
    for i in range(5):
        mat = M["battery_on"] if i < 4 else M["battery_off"]
        mb.box(mat, (hx0 - 0.001, -0.1 + i * 0.05, z(0.42)), (0.002, 0.04, 0.02), faces="x")
    # side labels behind the wheel arch
    for sy, faces in ((1, "Y"), (-1, "y")):
        mb.box(M["label"], (-0.235, sy * (W / 2 + 0.061), z(0.19)), (0.2, 0.002, 0.05), faces=faces, uv_mode="unit")
    # rear module: raised block carrying the e-stop and the antenna
    mb.box(M["shell"], (-0.33, 0, z(0.335)), (0.08, W + 0.1, 0.07))
    mb.cylinder(M["estop_base"], (-0.33, -0.19, z(0.378)), 0.028, 0.016, 16)
    mb.cylinder(M["estop"], (-0.33, -0.19, z(0.398)), 0.022, 0.024, 16)
    mb.cylinder(M["trim"], (-0.33, 0.2, z(0.46)), 0.006, 0.18, 8)
    mb.cylinder(M["chassis"], (-0.33, 0.2, z(0.375)), 0.012, 0.012, 10)
    return mb


def wheel(M: dict) -> MeshBuilder:
    mb = MeshBuilder("aurora_wheel")
    mb.cylinder(M["rubber"], (0, 0, 0), WHEEL_R, WHEEL_W, 32, axis="y")
    mb.cylinder(M["chrome"], (0, 0, 0), WHEEL_R * 0.62, WHEEL_W + 0.004, 24, axis="y")
    mb.cylinder(M["chassis"], (0, 0, 0), WHEEL_R * 0.22, WHEEL_W + 0.012, 12, axis="y")
    for i in range(5):  # spokes, visible when the wheel turns
        a = 2 * math.pi * i / 5
        xf = rot_x(0) @ translate(0, 0, 0)
        cx, cz = math.cos(a) * WHEEL_R * 0.4, math.sin(a) * WHEEL_R * 0.4
        mb.box(M["chassis"], (cx, 0, cz), (0.018, WHEEL_W + 0.008, 0.018), xf=xf)
    return mb


def lidar(M: dict) -> MeshBuilder:
    """Origin = optical centre of the scanner."""
    mb = MeshBuilder("aurora_lidar")
    mb.cylinder(M["chassis"], (0, 0, -0.03), 0.045, 0.03, 24)
    mb.cylinder(M["glass"], (0, 0, 0.0), 0.041, 0.03, 24)
    mb.cylinder(M["status"], (0, 0, -0.0145), 0.0455, 0.003, 24, caps=False)
    mb.cylinder(M["trim"], (0, 0, 0.022), 0.045, 0.014, 24)
    return mb


def camera(M: dict) -> MeshBuilder:
    """Origin = camera_link (X forward)."""
    mb = MeshBuilder("aurora_camera")
    mb.box(M["chassis"], (-0.012, 0, 0), (0.025, 0.09, 0.03))
    mb.cylinder(M["trim"], (0.004, 0.022, 0), 0.011, 0.008, 16, axis="x")
    mb.cylinder(M["glass"], (0.009, 0.022, 0), 0.008, 0.004, 16, axis="x")
    mb.cylinder(M["trim"], (0.004, -0.022, 0), 0.011, 0.008, 16, axis="x")
    mb.cylinder(M["glass"], (0.009, -0.022, 0), 0.008, 0.004, 16, axis="x")
    return mb
