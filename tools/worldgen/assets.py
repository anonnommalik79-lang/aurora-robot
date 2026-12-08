"""Mesh assets for the warehouse world and the AURORA-01 robot."""
from __future__ import annotations

import math
import os

import numpy as np

from . import layout as L
from . import textures as T
from .mesh import Material, MeshBuilder, rot_z, translate


class Palette:
    """All materials, created once per build (textures need an output dir)."""

    def __init__(self, tex_dir: str, light: bool):
        os.makedirs(tex_dir, exist_ok=True)
        t = lambda n: os.path.join(tex_dir, n)  # noqa: E731
        size = 256 if light else 512
        self.box = [
            Material("cardboard_a", (1, 1, 1, 1), 0.0, 0.85, texture=T.cardboard(t("cardboard_a.png"), size, 1)),
            Material("cardboard_b", (0.93, 0.9, 0.86, 1), 0.0, 0.85, texture=T.cardboard(t("cardboard_b.png"), size, 2)),
            Material("cardboard_c", (1, 1, 1, 1), 0.0, 0.85, texture=T.cardboard(t("cardboard_c.png"), size, 3, label=False)),
        ]
        self.wrap = Material("stretch_wrap", (0.78, 0.8, 0.82, 1), 0.0, 0.25)
        self.tote_blue = Material("tote_blue", (0.05, 0.32, 0.62, 1), 0.0, 0.45)
        self.tote_grey = Material("tote_grey", (0.32, 0.35, 0.38, 1), 0.0, 0.5)
        self.wood = Material("pallet_wood", (1, 1, 1, 1), 0.0, 0.9, texture=T.wood(t("pallet_wood.png"), 256))
        self.upright = Material("rack_upright", (0.06, 0.24, 0.58, 1), 0.35, 0.42)
        self.beam = Material("rack_beam", (0.96, 0.42, 0.04, 1), 0.3, 0.45)
        self.guard = Material("guard_yellow", (0.98, 0.74, 0.04, 1), 0.2, 0.5)
        self.hazard = Material("hazard", (1, 1, 1, 1), 0.1, 0.55, texture=T.hazard_stripes(t("hazard.png")))
        self.hazard_red = Material("hazard_red", (1, 1, 1, 1), 0.1, 0.55,
                                   texture=T.hazard_stripes(t("hazard_red.png"), colors=((210, 40, 36), (235, 235, 235))))
        self.wall_in = Material("wall_inner", (1, 1, 1, 1), 0.25, 0.55, texture=T.corrugated(t("wall_corrugated.png"), size))
        self.wall_out = Material("wall_outer", (0.75, 0.82, 0.9, 1), 0.35, 0.5,
                                 texture=T.corrugated(t("wall_outer.png"), size, color=(64, 78, 96)))
        self.shutter = Material("roller_shutter", (0.85, 0.87, 0.9, 1), 0.5, 0.45,
                                texture=T.corrugated(t("shutter.png"), size, color=(170, 176, 182)))
        self.dado = Material("wall_dado", (0.15, 0.17, 0.2, 1), 0.1, 0.6)
        self.partition = Material("partition", (0.88, 0.9, 0.92, 1), 0.05, 0.6)
        self.steel = Material("steel_dark", (0.18, 0.2, 0.23, 1), 0.75, 0.38)
        self.steel_light = Material("steel_light", (0.6, 0.63, 0.67, 1), 0.85, 0.32)
        self.roller = Material("roller_chrome", (0.75, 0.77, 0.8, 1), 0.95, 0.2)
        self.rubber = Material("rubber", (0.05, 0.05, 0.055, 1), 0.0, 0.9)
        self.led_white = Material("led_white", (1, 1, 1, 1), 0.0, 0.3, emissive=(1.0, 0.97, 0.9))
        self.led_amber = Material("led_amber", (1, 0.6, 0.1, 1), 0.0, 0.3, emissive=(1.0, 0.55, 0.05))
        self.led_cyan = Material("led_cyan", (0.2, 0.85, 1, 1), 0.0, 0.3, emissive=(0.0, 0.75, 1.0))
        self.led_green = Material("led_green", (0.2, 1, 0.5, 1), 0.0, 0.3, emissive=(0.1, 0.9, 0.35))
        self.led_red = Material("led_red", (1, 0.15, 0.1, 1), 0.0, 0.3, emissive=(1.0, 0.08, 0.05))
        self.glass = Material("glass_dark", (0.05, 0.08, 0.11, 1), 0.9, 0.08)
        self.white_panel = Material("panel_white", (0.9, 0.92, 0.94, 1), 0.1, 0.35)
        self.graphite = Material("panel_graphite", (0.12, 0.13, 0.15, 1), 0.3, 0.4)
        self.screen = Material("dock_screen", (1, 1, 1, 1), 0.0, 0.3, emissive=(0.55, 0.65, 0.7),
                               texture=T.screen_panel(t("dock_screen.png")))
        self.forklift_body = Material("forklift_orange", (0.98, 0.5, 0.05, 1), 0.35, 0.38)
        self.mesh_fence = Material("fence", (0.3, 0.33, 0.36, 1), 0.7, 0.45)
        self.tex_dir = tex_dir


# =========================================================================== helpers
def pallet(mb: MeshBuilder, P: Palette, cx, cy, z=0.0, w=1.2, d=1.0, simple=False):
    """EUR-like pallet, 0.144 m high, length along X."""
    if simple:
        mb.box(P.wood, (cx, cy, z + 0.072), (w, d, 0.144))
        return z + 0.144
    for dy in (-d / 2 + 0.05, 0.0, d / 2 - 0.05):              # bottom boards
        mb.box(P.wood, (cx, cy + dy, z + 0.011), (w, 0.1, 0.022), faces="xXyYZ")
    for dx in (-w / 2 + 0.07, 0.0, w / 2 - 0.07):              # blocks
        for dy in (-d / 2 + 0.05, 0.0, d / 2 - 0.05):
            mb.box(P.wood, (cx + dx, cy + dy, z + 0.06), (0.14, 0.1, 0.078), faces="xXyY")
    for dx in (-w / 2 + 0.07, 0.0, w / 2 - 0.07):              # stringers
        mb.box(P.wood, (cx + dx, cy, z + 0.11), (0.14, d, 0.022), faces="xXyYz")
    n = 7
    for i in range(n):                                          # top deck
        dy = -d / 2 + (i + 0.5) * d / n
        mb.box(P.wood, (cx, cy + dy, z + 0.133), (w, d / n - 0.03, 0.022), faces="xXyYZ")
    return z + 0.144


def load(mb: MeshBuilder, P: Palette, rng, cx, cy, z, w, d, h, simple=False):
    """Boxes stacked on a pallet footprint up to height h above z."""
    if simple:
        mb.box(P.box[int(rng.integers(0, 3))], (cx, cy, z + h / 2), (w * 0.96, d * 0.96, h), uv_mode="unit")
        return
    kind = rng.random()
    if kind < 0.18:                                             # wrapped unit load
        mb.box(P.wrap, (cx, cy, z + h / 2), (w * 0.97, d * 0.97, h))
        mb.box(P.box[0], (cx, cy, z + h + 0.002), (w * 0.9, d * 0.9, 0.004), uv_mode="unit", faces="Z")
        return
    if kind < 0.3:                                              # plastic totes
        nx, ny = 3, 2
        bw, bd, bh = w / nx, d / ny, 0.24
        layers = max(1, int(h / bh))
        mat = P.tote_blue if rng.random() < 0.6 else P.tote_grey
        for k in range(layers):
            for i in range(nx):
                for j in range(ny):
                    mb.box(mat, (cx - w / 2 + (i + 0.5) * bw, cy - d / 2 + (j + 0.5) * bd, z + k * bh + bh / 2),
                           (bw - 0.02, bd - 0.02, bh - 0.01))
        return
    nx, ny = (3, 2) if rng.random() < 0.5 else (2, 2)
    bw, bd = w / nx, d / ny
    bh = float(rng.choice([0.28, 0.32, 0.4]))
    layers = max(1, int(h / bh))
    for k in range(layers):
        for i in range(nx):
            for j in range(ny):
                if k == layers - 1 and layers > 1 and rng.random() < 0.25:
                    continue
                jx, jy = rng.normal(0, 0.008, 2)
                mb.box(P.box[int(rng.integers(0, 3))],
                       (cx - w / 2 + (i + 0.5) * bw + jx, cy - d / 2 + (j + 0.5) * bd + jy, z + k * bh + bh / 2),
                       (bw - 0.015, bd - 0.015, bh - 0.004), uv_mode="unit", faces="xXyYZ")


def loaded_pallet(mb, P, rng, block: L.Block, simple=False):
    cx, cy, _ = block.center
    w, d, h = block.size
    top = pallet(mb, P, cx, cy, 0.0, w, d, simple)
    load(mb, P, rng, cx, cy, top, w, d, h - top, simple)


# =========================================================================== racks
def racks(P: Palette, light: bool) -> MeshBuilder:
    mb = MeshBuilder("racks")
    rng = np.random.default_rng(42)
    up = 0.08
    for label, y0, y1 in L.RACK_ROWS:
        double = (y1 - y0) > 1.5
        frames = [(y0, y1)] if not double else [(y0, (y0 + y1) / 2 - 0.05), ((y0 + y1) / 2 + 0.05, y1)]
        for x0, x1 in L.RACK_SEGMENTS:
            nbays = int(round((x1 - x0) / L.RACK_BAY))
            xs = [x0 + i * L.RACK_BAY for i in range(nbays + 1)]
            for fy0, fy1 in frames:
                ys = (fy0 + up / 2, fy1 - up / 2)
                for x in xs:
                    xx = min(max(x, x0 + up / 2), x1 - up / 2)
                    for y in ys:
                        mb.box(P.upright, (xx, y, L.RACK_HEIGHT / 2), (up, up, L.RACK_HEIGHT), faces="xXyYZ")
                    # frame bracing
                    for zb in np.arange(0.4, L.RACK_HEIGHT, 1.1 if not light else 2.2):
                        mb.box(P.upright, (xx, (fy0 + fy1) / 2, zb), (0.03, fy1 - fy0 - up, 0.03), faces="xXzZ")
                    # yellow foot protector on the aisle side uprights
                    if not light:
                        for y in ys:
                            mb.box(P.guard, (xx, y, 0.2), (up + 0.04, up + 0.04, 0.4), faces="xXyYZ")
                for lv in L.RACK_LEVELS[1:]:
                    for y in ys:
                        mb.box(P.beam, ((x0 + x1) / 2, y, lv - 0.06), (x1 - x0, 0.05, 0.12), faces="xXyYzZ")
                    if not light:  # wire decks
                        mb.box(P.steel_light, ((x0 + x1) / 2, (fy0 + fy1) / 2, lv + 0.005),
                               (x1 - x0 - 0.1, fy1 - fy0 - 0.1, 0.01), faces="zZ")
                # loads: floor level always (the lidar must see a solid face)
                fy_c = (fy0 + fy1) / 2
                fd = min(1.0, fy1 - fy0 - 0.1)
                for b in range(nbays):
                    bx0 = x0 + b * L.RACK_BAY
                    for slot in range(2):
                        cx = bx0 + 0.125 + 0.55 + slot * 1.25
                        for li, lv in enumerate(L.RACK_LEVELS):
                            if light and li > 1:
                                continue
                            if li > 0 and rng.random() < (0.22 if not light else 0.5):
                                continue
                            hmax = (L.RACK_LEVELS[li + 1] - lv - 0.25) if li + 1 < len(L.RACK_LEVELS) else 0.9
                            h = float(rng.uniform(0.65, 1.0)) * hmax
                            top = pallet(mb, P, cx, fy_c, lv, 1.0, fd, simple=light or li > 1)
                            load(mb, P, rng, cx, fy_c, top, 1.0, fd, h, simple=light)
            # row end protectors (hazard striped)
            for xe in (x0 - 0.12, x1 + 0.12):
                mb.box(P.hazard, (xe, (y0 + y1) / 2, 0.3), (0.12, y1 - y0 + 0.1, 0.6), uv_scale=2.0)
    return mb


# =========================================================================== building
def building(P: Palette, light: bool, signs: dict) -> MeshBuilder:
    mb = MeshBuilder("building")
    (x0, x1), (y0, y1) = L.HALL_X, L.HALL_Y
    t, H = L.WALL_T, L.WALL_H
    # outer walls: inner face corrugated, outer face cladding
    walls = [
        ((x0 + x1) / 2, y1 + t / 2, (x1 - x0 + 2 * t, t, H), "y", "Y"),
        ((x0 + x1) / 2, y0 - t / 2, (x1 - x0 + 2 * t, t, H), "Y", "y"),
        (x0 - t / 2, (y0 + y1) / 2, (t, y1 - y0, H), "X", "x"),
        (x1 + t / 2, (y0 + y1) / 2, (t, y1 - y0, H), "x", "X"),
    ]
    for cx, cy, size, inner, outer in walls:
        mb.box(P.wall_in, (cx, cy, H / 2), size, faces=inner, uv_scale=0.5)
        rest = "".join(f for f in "xXyYZ" if f != inner)
        mb.box(P.wall_out, (cx, cy, H / 2), size, faces=rest, uv_scale=0.5)
    # dark dado band + yellow line on the inner walls
    band = [
        ((x0 + x1) / 2, y1 - 0.01, (x1 - x0, 0.02, 1.2)), ((x0 + x1) / 2, y0 + 0.01, (x1 - x0, 0.02, 1.2)),
        (x0 + 0.01, (y0 + y1) / 2, (0.02, y1 - y0, 1.2)), (x1 - 0.01, (y0 + y1) / 2, (0.02, y1 - y0, 1.2)),
    ]
    for cx, cy, s in band:
        mb.box(P.dado, (cx, cy, 0.6), s)
        mb.box(P.guard, (cx, cy, 1.23), (s[0] + 0.004 if s[0] > 1 else 0.026, s[1] + 0.004 if s[1] > 1 else 0.026, 0.06))
    # steel columns on the walls every 5 m
    for cx in np.arange(x0 + 5, x1, 5.0):
        for cy, sy in ((y1 - 0.12, 1), (y0 + 0.12, -1)):
            mb.box(P.steel, (cx, cy, H / 2), (0.3, 0.2, H), faces="xXyYZ")
    for cy in np.arange(y0 + 5, y1, 5.0):
        for cx in (x0 + 0.12, x1 - 0.12):
            mb.box(P.steel, (cx, cy, H / 2), (0.2, 0.3, H), faces="xXyYZ")
    # partition wall with lintels above the doors
    px, pt, ph = L.PARTITION_X, L.PARTITION_T, L.PARTITION_H
    for b in L.wall_blocks():
        if b.name.startswith("partition"):
            cx, cy, _ = b.center
            mb.box(P.partition, (cx, cy, ph / 2), (pt, b.y1 - b.y0, ph))
            mb.box(P.dado, (cx, cy, 0.5), (pt + 0.02, b.y1 - b.y0, 1.0), faces="xXZ")
            mb.box(P.guard, (cx, cy, 1.03), (pt + 0.024, b.y1 - b.y0, 0.06), faces="xXZ")
    for d in L.DOORS:
        mb.box(P.partition, (px, d.y, (d.height + ph) / 2), (pt, d.width, ph - d.height))
        for s in (-1, 1):  # frame posts
            mb.box(P.hazard, (px, d.y + s * (d.width / 2 + 0.06), d.height / 2), (0.32, 0.12, d.height), uv_scale=2.5)
        mb.box(P.steel, (px, d.y, d.height + 0.12), (0.4, d.width + 0.36, 0.24))
        for s in (-1, 1):  # door beacons both sides
            mb.cylinder(P.led_amber, (px + s * 0.24, d.y + d.width / 2 - 0.15, d.height + 0.3), 0.06, 0.1, 12)
    # truck doors
    for side, wx, wy, width in L.TRUCK_DOORS:
        sgn = 1 if side == "west" else -1
        x = wx + sgn * 0.02
        mb.box(P.shutter, (x, wy, 2.0), (0.04, width, 4.0), uv_scale=0.6)
        mb.box(P.hazard, (x + sgn * 0.02, wy, 4.12), (0.04, width + 0.5, 0.24), uv_scale=3)
        for s in (-1, 1):
            mb.box(P.hazard, (x + sgn * 0.02, wy + s * (width / 2 + 0.12), 2.0), (0.06, 0.24, 4.0), uv_scale=3)
        # dock leveller in front of the door
        mb.box(P.steel, (wx + sgn * 0.5, wy, 0.01), (1.0, width - 0.2, 0.02), faces="Z")
    # roof structure: girders + purlins + LED high-bays
    for gx in L.TRUSS_X:
        mb.box(P.steel, (gx, 0, H - 0.05), (0.22, y1 - y0, 0.04), faces="zZyY")
        mb.box(P.steel, (gx, 0, H - 0.3), (0.03, y1 - y0, 0.5), faces="xXyY")
        mb.box(P.steel, (gx, 0, H - 0.55), (0.22, y1 - y0, 0.04), faces="zZyY")
    for py in L.PURLIN_Y:
        mb.box(P.steel_light, (0, py, H - 0.65), (x1 - x0, 0.08, 0.14), faces="yYz")
    for lx in L.LIGHT_X:
        for ly in L.LIGHT_Y:
            mb.box(P.steel, (lx, ly, 6.95), (1.6, 0.34, 0.08), faces="xXyYZ")
            mb.box(P.led_white, (lx, ly, 6.905), (1.5, 0.26, 0.01), faces="z")
            if not light:
                for sx in (-0.7, 0.7):
                    mb.box(P.steel, (lx + sx, ly, 7.2), (0.01, 0.01, 0.5), faces="xXyY")
    # roof panels (single sided, visible from inside only) with two skylight bands
    if not light:
        roof = [(-15.0, -5.6), (-4.4, 4.4), (5.6, 15.0)]
        for rx0, rx1 in roof:
            mb.quad(P.dado, [(rx0, y1, H), (rx1, y1, H), (rx1, y0, H), (rx0, y0, H)])
    # signage
    for key, (cx, cy, cz, w, h, yaw) in signs["placements"].items():
        mat = signs["materials"][key]
        _sign_panel(mb, P, mat, cx, cy, cz, w, h, yaw)
    return mb


def _sign_panel(mb, P, mat, cx, cy, cz, w, h, yaw, two_sided=True):
    """Flat sign; yaw = direction the front face points to."""
    xf = translate(cx, cy, cz) @ rot_z(yaw)
    d = 0.06
    mb.box(P.steel, (0, 0, 0), (d, w + 0.06, h + 0.06), xf=xf, faces="yYzZ")
    mb.quad(mat, [(d / 2 + 0.002, -w / 2, -h / 2), (d / 2 + 0.002, w / 2, -h / 2),
                  (d / 2 + 0.002, w / 2, h / 2), (d / 2 + 0.002, -w / 2, h / 2)], xf=xf)
    if two_sided:
        mb.quad(mat, [(-d / 2 - 0.002, w / 2, -h / 2), (-d / 2 - 0.002, -w / 2, -h / 2),
                      (-d / 2 - 0.002, -w / 2, h / 2), (-d / 2 - 0.002, w / 2, h / 2)], xf=xf)
    else:
        mb.box(P.steel, (0, 0, 0), (d, w + 0.06, h + 0.06), xf=xf, faces="x")


# =========================================================================== props
def props(P: Palette, light: bool) -> MeshBuilder:
    mb = MeshBuilder("props")
    rng = np.random.default_rng(7)
    for b in L.INBOUND_PALLETS + L.DISPATCH_PALLETS:
        loaded_pallet(mb, P, rng, b, simple=light)
    for b in L.STAGING:
        cx, cy, _ = b.center
        w, d, h = b.size
        for k, oy in enumerate((-d / 4, d / 4)):
            blk = L.Block(f"{b.name}_{k}", cx - w / 2, cx + w / 2, cy + oy - d / 4 + 0.02, cy + oy + d / 4 - 0.02, h - 0.1 * k)
            loaded_pallet(mb, P, rng, blk, simple=light)
    # conveyor
    c = L.CONVEYOR
    cx, cy, _ = c.center
    length, width = c.x1 - c.x0, c.y1 - c.y0
    mb.box(P.steel, (cx, cy, 0.45), (length, width, 0.7), faces="xXyY")               # skirt (lidar visible)
    mb.box(P.steel_light, (cx, c.y0 + 0.03, 0.85), (length, 0.06, 0.12), faces="xXyYzZ")
    mb.box(P.steel_light, (cx, c.y1 - 0.03, 0.85), (length, 0.06, 0.12), faces="xXyYzZ")
    for i in range(int(length / 0.12)):
        mb.cylinder(P.roller, (c.x0 + 0.06 + i * 0.12, cy, 0.86), 0.035, width - 0.12, 10, axis="y", caps=False)
    for b in rng.uniform(c.x0 + 0.3, c.x1 - 0.3, 3):
        mb.box(P.box[0], (b, cy, 1.05), (0.4, 0.5, 0.3), uv_mode="unit")
    # QC bench with monitor
    q = L.QC_BENCH
    qx, qy, _ = q.center
    mb.box(P.white_panel, (qx, qy, 0.45), (q.x1 - q.x0, q.y1 - q.y0, 0.9))
    mb.box(P.steel, (qx, qy, 0.93), (q.x1 - q.x0 + 0.04, q.y1 - q.y0 + 0.04, 0.06))
    mb.box(P.graphite, (q.x0 + 0.25, qy, 1.3), (0.05, 0.7, 0.42))
    mb.box(P.led_cyan, (q.x0 + 0.28, qy, 1.3), (0.005, 0.64, 0.36), faces="X")
    mb.box(P.steel, (q.x0 + 0.25, qy, 1.03), (0.04, 0.06, 0.16))
    for k in range(3):
        mb.box(P.box[k], (qx + 0.15, q.y0 + 0.4 + k * 0.5, 1.12), (0.35, 0.35, 0.3), uv_mode="unit")
    # charging station
    ch = L.CHARGER
    chx, chy, _ = ch.center
    mb.box(P.white_panel, (chx, chy, 0.575), (ch.x1 - ch.x0, ch.y1 - ch.y0, 1.15))
    mb.box(P.graphite, (ch.x1 + 0.005, chy, 0.15), (0.02, ch.y1 - ch.y0, 0.3), faces="X")
    mb.box(P.screen, (ch.x1 + 0.006, chy, 0.85), (0.01, 0.6, 0.3), faces="X", uv_mode="unit")
    mb.box(P.led_green, (ch.x1 + 0.006, chy, 1.1), (0.01, 0.9, 0.03), faces="X")
    for s in (-1, 1):  # contact plates
        mb.box(P.roller, (ch.x1 + 0.02, chy + s * 0.15, 0.22), (0.04, 0.12, 0.06))
    pxc, pyc = L.CHARGER_PAD
    mb.box(P.graphite, (pxc, pyc, 0.006), (0.9, 0.7, 0.012), faces="xXyYZ")
    mb.box(P.led_cyan, (pxc, pyc, 0.0125), (0.7, 0.04, 0.002), faces="Z")
    mb.box(P.led_cyan, (pxc, pyc, 0.0125), (0.04, 0.5, 0.002), faces="Z")
    # cable duct from charger to ceiling
    mb.box(P.steel, (ch.x0 + 0.12, chy, (1.15 + 6.5) / 2), (0.1, 0.1, 6.5 - 1.15))
    # hazmat cage: posts, kick panel and wire mesh
    x0, x1, y0, y1 = L.CAGE
    for blk in L.cage_blocks():
        cx, cy, _ = blk.center
        w, d, _ = blk.size
        mb.box(P.guard, (cx, cy, 0.3), (w, d, 0.6))
        long_x = w > d
        span = w if long_x else d
        n = max(2, int(span / 1.0))
        for i in range(n + 1):
            if long_x:
                px, py = blk.x0 + i * w / n, cy
            else:
                px, py = cx, blk.y0 + i * d / n
            mb.box(P.mesh_fence, (px, py, L.CAGE_H / 2), (0.06, 0.06, L.CAGE_H), faces="xXyYZ")
        bars = int(span / (0.1 if not light else 0.3))
        for i in range(bars):
            if long_x:
                mb.box(P.mesh_fence, (blk.x0 + (i + 0.5) * w / bars, cy, 1.5), (0.01, 0.01, 1.8), faces="xXyY")
            else:
                mb.box(P.mesh_fence, (cx, blk.y0 + (i + 0.5) * d / bars, 1.5), (0.01, 0.01, 1.8), faces="xXyY")
        mb.box(P.mesh_fence, (cx, cy, L.CAGE_H - 0.02), (w, d, 0.04))
    # barrels inside the cage
    for bx, by in ((10.0, 8.4), (10.6, 8.3), (10.1, 9.2), (11.9, 9.3), (12.0, 8.6)):
        mb.cylinder(P.hazard_red, (bx, by, 0.45), 0.29, 0.9, 20)
    return mb


# =========================================================================== floor + yard
def floor(P: Palette, floor_tex: str) -> MeshBuilder:
    mb = MeshBuilder("floor")
    (x0, x1), (y0, y1) = L.HALL_X, L.HALL_Y
    mat = Material("floor_concrete", (1, 1, 1, 1), 0.0, 0.42, texture=floor_tex)
    mb.quad(mat, [(x0, y0, 0), (x1, y0, 0), (x1, y1, 0), (x0, y1, 0)])
    return mb


def yard(P: Palette, tex: str) -> MeshBuilder:
    mb = MeshBuilder("yard")
    mat = Material("yard_asphalt", (1, 1, 1, 1), 0.0, 0.9, texture=tex)
    s = 60.0
    mb.quad(mat, [(-s, -s, -0.03), (s, -s, -0.03), (s, s, -0.03), (-s, s, -0.03)],
            uv=((0, 0), (12, 0), (12, 12), (0, 12)))
    return mb


# =========================================================================== dynamic actors
def forklift(P: Palette) -> MeshBuilder:
    """Counterbalance forklift, model origin on the ground between the drive wheels,
    forks pointing +X."""
    mb = MeshBuilder("forklift")
    body = P.forklift_body
    mb.box(body, (-0.25, 0, 0.55), (1.5, 1.05, 0.6))                     # chassis
    mb.box(P.graphite, (-0.95, 0, 0.75), (0.35, 1.05, 0.9))              # counterweight
    mb.box(P.graphite, (-0.35, 0, 0.95), (0.5, 0.5, 0.18))               # seat base
    mb.box(P.graphite, (-0.5, 0, 1.25), (0.08, 0.48, 0.5))               # backrest
    for sx in (0.35, -0.85):                                             # overhead guard posts
        for sy in (-0.48, 0.48):
            mb.box(P.steel, (sx, sy, 1.55), (0.07, 0.07, 1.4))
    mb.box(P.steel, (-0.25, 0, 2.25), (1.3, 1.02, 0.06))
    for i in range(5):
        mb.box(P.steel, (-0.8 + i * 0.27, 0, 2.29), (0.05, 1.0, 0.04))
    mb.cylinder(P.led_amber, (-0.85, 0, 2.38), 0.07, 0.12, 14)            # beacon
    mb.box(P.steel, (0.62, -0.3, 1.25), (0.1, 0.12, 2.3))                # mast
    mb.box(P.steel, (0.62, 0.3, 1.25), (0.1, 0.12, 2.3))
    mb.box(P.steel, (0.68, 0, 0.45), (0.06, 0.75, 0.5))                  # carriage
    for sy in (-0.25, 0.25):                                             # forks (raised, carrying)
        mb.box(P.steel, (1.25, sy, 0.24), (1.15, 0.12, 0.05))
    mb.box(P.white_panel, (0.0, 0, 0.88), (0.4, 0.7, 0.06))
    mb.box(P.led_white, (0.52, 0.42, 0.75), (0.02, 0.12, 0.08), faces="X")
    mb.box(P.led_white, (0.52, -0.42, 0.75), (0.02, 0.12, 0.08), faces="X")
    mb.box(P.led_red, (-1.125, 0.4, 0.9), (0.01, 0.12, 0.08), faces="x")
    mb.box(P.led_red, (-1.125, -0.4, 0.9), (0.01, 0.12, 0.08), faces="x")
    mb.box(P.hazard, (-1.13, 0, 0.45), (0.02, 1.05, 0.12), faces="x", uv_scale=3)
    # pallet carried on the forks
    top = pallet(mb, P, 1.3, 0, 0.27, 1.0, 0.9)
    load(mb, P, np.random.default_rng(99), 1.3, 0, top, 1.0, 0.9, 0.7)
    return mb


def forklift_wheel(P: Palette, radius, width) -> MeshBuilder:
    mb = MeshBuilder("forklift_wheel")
    mb.cylinder(P.rubber, (0, 0, 0), radius, width, 24, axis="y")
    mb.cylinder(P.forklift_body, (0, 0, 0), radius * 0.55, width + 0.01, 16, axis="y")
    return mb


def pallet_cart(P: Palette) -> MeshBuilder:
    mb = MeshBuilder("pallet_cart")
    rng = np.random.default_rng(5)
    mb.box(P.steel, (0, 0, 0.1), (1.2, 0.8, 0.06))
    for sx in (-0.5, 0.5):
        for sy in (-0.32, 0.32):
            mb.cylinder(P.rubber, (sx, sy, 0.05), 0.05, 0.04, 12, axis="y")
    mb.box(P.steel, (-0.6, 0, 0.6), (0.04, 0.7, 1.0))
    mb.box(P.steel, (-0.6, 0, 1.08), (0.06, 0.74, 0.04))
    load(mb, P, rng, 0.02, 0, 0.13, 1.1, 0.76, 0.95)
    mb.box(P.hazard, (0.62, 0, 0.35), (0.02, 0.78, 0.4), faces="X", uv_scale=3)
    return mb


def door_leaf(P: Palette, width: float, height: float) -> MeshBuilder:
    mb = MeshBuilder("door_leaf")
    mb.box(P.steel_light, (0, 0, height / 2), (0.05, width, height))
    mb.box(P.glass, (0, 0, height * 0.62), (0.056, width * 0.7, height * 0.45))
    mb.box(P.hazard, (0, 0, 0.15), (0.058, width, 0.3), uv_scale=3)
    return mb
