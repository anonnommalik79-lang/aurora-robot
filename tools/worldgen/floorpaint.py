"""Bakes concrete + floor markings for the whole hall into one texture."""
from __future__ import annotations

import math

import numpy as np
from PIL import Image, ImageDraw

from . import layout as L
from .textures import concrete, font, save

YELLOW = (236, 182, 24)
WHITE = (226, 230, 232)
CYAN = (40, 170, 225)
GREEN = (40, 175, 110)
RED = (200, 52, 48)
ORANGE = (232, 120, 30)
BLACK = (28, 28, 28)


class Painter:
    def __init__(self, ppm: float):
        self.ppm = ppm
        (x0, x1), (y0, y1) = L.HALL_X, L.HALL_Y
        self.x0, self.y1 = x0, y1
        self.w = int(round((x1 - x0) * ppm))
        self.h = int(round((y1 - y0) * ppm))
        base = concrete(self.w, self.h, seed=21)
        self.img = Image.fromarray(base.astype(np.uint8), "RGB").convert("RGBA")
        self.layer = Image.new("RGBA", (self.w, self.h), (0, 0, 0, 0))
        self.d = ImageDraw.Draw(self.layer)

    def px(self, x, y):
        return ((x - self.x0) * self.ppm, (self.y1 - y) * self.ppm)

    def rect(self, x0, y0, x1, y1, fill=None, outline=None, width_m=0.1, alpha=235):
        a, b = self.px(x0, y1), self.px(x1, y0)
        w = max(1, int(width_m * self.ppm))
        self.d.rectangle([a, b], fill=(*fill, alpha) if fill else None,
                         outline=(*outline, alpha) if outline else None, width=w)

    def line(self, pts, color, width_m=0.1, alpha=235, dash=None):
        w = max(1, int(width_m * self.ppm))
        if dash is None:
            self.d.line([self.px(*p) for p in pts], fill=(*color, alpha), width=w)
            return
        on, off = dash
        for (ax, ay), (bx, by) in zip(pts[:-1], pts[1:]):
            length = math.hypot(bx - ax, by - ay)
            t = 0.0
            while t < length:
                t1 = min(length, t + on)
                p0 = (ax + (bx - ax) * t / length, ay + (by - ay) * t / length)
                p1 = (ax + (bx - ax) * t1 / length, ay + (by - ay) * t1 / length)
                self.d.line([self.px(*p0), self.px(*p1)], fill=(*color, alpha), width=w)
                t += on + off

    def hatch(self, x0, y0, x1, y1, color=YELLOW, bg=BLACK, stripe_m=0.25, alpha=225):
        tile = Image.new("RGBA", (int((x1 - x0) * self.ppm), int((y1 - y0) * self.ppm)), (*bg, alpha))
        td = ImageDraw.Draw(tile)
        s = int(stripe_m * self.ppm)
        for k in range(-tile.height, tile.width + tile.height, 2 * s):
            td.polygon([(k, 0), (k + s, 0), (k + s - tile.height, tile.height), (k - tile.height, tile.height)],
                       fill=(*color, alpha))
        a = self.px(x0, y1)
        self.layer.alpha_composite(tile, (int(a[0]), int(a[1])))

    def text(self, x, y, s, size_m, color=WHITE, rot=0, alpha=230, kind="industrial"):
        f = font(kind, max(8, int(size_m * self.ppm)))
        bbox = f.getbbox(s)
        tw, th = bbox[2] - bbox[0] + 8, bbox[3] - bbox[1] + 8
        tile = Image.new("RGBA", (tw, th), (0, 0, 0, 0))
        ImageDraw.Draw(tile).text((4 - bbox[0], 4 - bbox[1]), s, font=f, fill=(*color, alpha))
        if rot:
            tile = tile.rotate(rot, expand=True, resample=Image.BICUBIC)
        cx, cy = self.px(x, y)
        self.layer.alpha_composite(tile, (int(cx - tile.width / 2), int(cy - tile.height / 2)))

    def chevrons(self, x0, y, x1, color=CYAN, size=0.35, spacing=1.6, alpha=150):
        step = spacing if x1 > x0 else -spacing
        n = int(abs(x1 - x0) / spacing)
        sgn = 1 if x1 > x0 else -1
        for i in range(n + 1):
            x = x0 + i * step
            pts = [(x - sgn * size * 0.5, y + size * 0.6), (x + sgn * size * 0.5, y), (x - sgn * size * 0.5, y - size * 0.6)]
            self.line(pts, color, width_m=0.07, alpha=alpha)

    def chevrons_y(self, x, y0, y1, color=CYAN, size=0.35, spacing=1.6, alpha=150):
        n = int(abs(y1 - y0) / spacing)
        sgn = 1 if y1 > y0 else -1
        for i in range(n + 1):
            y = y0 + sgn * i * spacing
            pts = [(x - size * 0.6, y - sgn * size * 0.5), (x, y + sgn * size * 0.5), (x + size * 0.6, y - sgn * size * 0.5)]
            self.line(pts, color, width_m=0.07, alpha=alpha)

    def target(self, x, y, color=WHITE, r=0.32):
        a, b = self.px(x - r, y + r), self.px(x + r, y - r)
        self.d.ellipse([a, b], outline=(*color, 220), width=max(1, int(0.05 * self.ppm)))
        self.line([(x - r * 1.3, y), (x + r * 1.3, y)], color, 0.03)
        self.line([(x, y - r * 1.3), (x, y + r * 1.3)], color, 0.03)

    def finish(self, path, quality=90):
        # control joints every 5 m (saw cuts)
        for gx in np.arange(L.HALL_X[0] + 5, L.HALL_X[1], 5.0):
            self.line([(gx, L.HALL_Y[0]), (gx, L.HALL_Y[1])], (90, 92, 95), 0.012, alpha=160)
        for gy in np.arange(L.HALL_Y[0] + 5, L.HALL_Y[1], 5.0):
            self.line([(L.HALL_X[0], gy), (L.HALL_X[1], gy)], (90, 92, 95), 0.012, alpha=160)
        out = Image.alpha_composite(self.img, self.layer).convert("RGB")
        return save(out, path, quality)


def paint_floor(path: str, ppm: float = 136.0) -> str:
    p = Painter(ppm)

    # storage racks: yellow keep-out frame 0.2 m around each rack segment
    for label, y0, y1 in L.RACK_ROWS:
        for x0, x1 in L.RACK_SEGMENTS:
            p.rect(x0 - 0.2, y0 - 0.2, x1 + 0.2, y1 + 0.2, outline=YELLOW, width_m=0.1)
            p.rect(x0 - 0.05, y0 - 0.05, x1 + 0.05, y1 + 0.05, fill=(70, 72, 76), alpha=110)

    # aisle letters / numbers at both ends of each aisle
    for name, yc in L.AISLES:
        p.text(-7.55, yc, f"AISLE {name}", 0.36, WHITE, rot=90)
        p.text(5.5, yc, f"AISLE {name}", 0.36, WHITE, rot=-90)

    # AMR route: south corridor, cross aisles and through the doors
    route = CYAN
    p.line([(-12.4, -7.0), (6.2, -7.0)], route, 0.06, alpha=120, dash=(0.6, 0.4))
    p.line([(-12.4, -8.6), (6.2, -8.6)], route, 0.06, alpha=120, dash=(0.6, 0.4))
    p.chevrons(-11.0, -7.8, 5.5, route)
    p.chevrons_y(-8.6, -6.0, 6.5, route)
    p.chevrons_y(6.25, -6.0, -0.4, route, spacing=1.8)

    # walkway along the north wall
    p.line([(-12.0, 8.45), (6.8, 8.45)], GREEN, 0.1)
    p.text(-1.0, 9.15, "PEDESTRIAN WALKWAY  ·  ЖАЯУ ЖҮРГІНШІЛЕР ЖОЛЫ", 0.3, GREEN)

    # charging bay
    cx, cy = L.CHARGER_PAD
    p.rect(cx - 1.1, cy - 0.95, cx + 0.95, cy + 0.95, fill=(20, 60, 40), alpha=150)
    p.rect(cx - 1.1, cy - 0.95, cx + 0.95, cy + 0.95, outline=GREEN, width_m=0.1)
    p.text(cx + 2.35, cy - 1.75, "CHARGING  ·  ЗАРЯДТАУ", 0.3, GREEN)
    p.rect(cx - 1.1, cy + 1.25, cx + 0.95, cy + 3.15, outline=GREEN, width_m=0.06, alpha=160)
    p.text(cx - 0.05, cy + 2.2, "BAY 2", 0.4, GREEN, alpha=170)

    # inbound zone
    p.rect(-15.0, 3.0, -10.0, 10.0, outline=CYAN, width_m=0.12)
    p.text(-10.7, 2.45, "INBOUND  ·  ҚАБЫЛДАУ", 0.34, CYAN)
    p.target(-11.2, 6.5, CYAN)

    # quality control
    p.rect(-15.0, -3.6, -11.9, 0.1, outline=WHITE, width_m=0.08)
    p.text(-12.5, -3.25, "QC", 0.4, WHITE)
    p.target(-12.8, -1.75, WHITE)

    # rack pick points
    for name, x, y in (("A", -4.5, 5.65), ("B", 2.5, 0.95), ("C", -4.5, -3.75)):
        p.target(x, y, YELLOW, 0.26)

    # partition door thresholds
    for d in L.DOORS:
        p.hatch(d.x - 0.9, d.y - d.width / 2, d.x - 0.2, d.y + d.width / 2, stripe_m=0.18)
        p.hatch(d.x + 0.2, d.y - d.width / 2, d.x + 0.9, d.y + d.width / 2, stripe_m=0.18)
        p.text(d.x - 1.15, d.y, "AUTO DOOR", 0.24, YELLOW, rot=90)

    # dispatch drop zones
    for i, yd in enumerate(L.DISPATCH_DOCKS, start=1):
        p.hatch(11.55, yd - 0.75, 12.85, yd + 0.75, stripe_m=0.22, alpha=200)
        p.rect(11.55, yd - 0.75, 12.85, yd + 0.75, outline=YELLOW, width_m=0.08)
        p.text(12.2, yd - 1.15, f"DISPATCH {i}", 0.32, WHITE)
        p.rect(13.55, yd - 1.5, 14.85, yd + 1.5, outline=WHITE, width_m=0.06, alpha=180)

    # forklift lane
    p.line([(9.0, -9.6), (9.0, 6.4)], ORANGE, 0.1, dash=(0.8, 0.5))
    p.line([(10.2, -9.6), (10.2, 6.4)], ORANGE, 0.1, dash=(0.8, 0.5))
    p.text(9.6, -3.0, "FORKLIFT LANE", 0.34, ORANGE, rot=90)

    # hazmat cage
    x0, x1, y0, y1 = L.CAGE
    p.hatch(x0 - 0.35, y0 - 0.35, x1 + 0.35, y0, color=(230, 230, 230), bg=RED, stripe_m=0.2)
    p.text((x0 + x1) / 2, y0 + 0.9, "HAZMAT", 0.42, RED)

    # building perimeter safety line
    p.rect(L.HALL_X[0] + 0.15, L.HALL_Y[0] + 0.15, L.HALL_X[1] - 0.15, L.HALL_Y[1] - 0.15,
           outline=YELLOW, width_m=0.08, alpha=180)
    return p.finish(path)
