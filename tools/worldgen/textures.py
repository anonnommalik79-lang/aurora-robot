"""Procedural textures for the warehouse (Pillow + numpy only)."""
from __future__ import annotations

import math
import os
import random

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

FONT_CANDIDATES = {
    "industrial": ["C:/Windows/Fonts/bahnschrift.ttf",
                   "/mnt/c/Windows/Fonts/bahnschrift.ttf",
                   "/usr/share/fonts/truetype/dejavu/DejaVuSansCondensed-Bold.ttf"],
    "bold": ["C:/Windows/Fonts/segoeuib.ttf",
             "/mnt/c/Windows/Fonts/segoeuib.ttf",
             "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"],
    "regular": ["C:/Windows/Fonts/segoeui.ttf",
                "/mnt/c/Windows/Fonts/segoeui.ttf",
                "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"],
    "mono": ["C:/Windows/Fonts/consolab.ttf",
             "/mnt/c/Windows/Fonts/consolab.ttf",
             "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf"],
}


def font(kind: str, size: int, variation: str | None = "Bold") -> ImageFont.FreeTypeFont:
    for path in FONT_CANDIDATES[kind]:
        if os.path.exists(path):
            f = ImageFont.truetype(path, size)
            if kind == "industrial" and variation and path.endswith("bahnschrift.ttf"):
                try:
                    f.set_variation_by_name(variation)
                except (OSError, ValueError):
                    pass
            return f
    return ImageFont.load_default()


def value_noise(w: int, h: int, cell: int, rng: np.random.Generator) -> np.ndarray:
    """Smooth noise in [0,1] with features roughly `cell` pixels wide."""
    gw, gh = max(2, w // cell + 2), max(2, h // cell + 2)
    small = Image.fromarray((rng.random((gh, gw)) * 255).astype(np.uint8), "L")
    big = small.resize((w + cell, h + cell), Image.BICUBIC)
    return np.asarray(big, dtype=np.float32)[:h, :w] / 255.0


def fbm(w, h, base_cell, octaves, rng, persistence=0.5):
    total = np.zeros((h, w), np.float32)
    amp, norm, cell = 1.0, 0.0, base_cell
    for _ in range(octaves):
        total += amp * value_noise(w, h, max(2, int(cell)), rng)
        norm += amp
        amp *= persistence
        cell /= 2
    return total / norm


def save(img: Image.Image, path: str, quality: int = 90):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if path.lower().endswith(".jpg"):
        img.convert("RGB").save(path, quality=quality, optimize=True)
    else:
        img.save(path, optimize=True)
    return path


# --------------------------------------------------------------------------- materials
def concrete(w, h, seed=7, tint=(150, 152, 154)) -> np.ndarray:
    rng = np.random.default_rng(seed)
    low = fbm(w, h, max(w, h) // 6, 4, rng)
    mid = fbm(w, h, 48, 3, rng)
    speck = rng.random((h, w)).astype(np.float32)
    shade = 0.86 + 0.16 * (low - 0.5) + 0.07 * (mid - 0.5) + 0.05 * (speck - 0.5)
    pores = (rng.random((h, w)) > 0.9985).astype(np.float32)
    shade -= pores * 0.18
    rgb = np.stack([shade * tint[0], shade * tint[1], shade * tint[2]], axis=-1)
    return np.clip(rgb, 0, 255)


def cardboard(path, size=512, seed=1, label=True):
    rng = np.random.default_rng(seed)
    w = h = size
    fib = fbm(w, h, 40, 4, rng)
    streak = value_noise(w, 8, 6, rng)
    streak = np.repeat(streak, h // 8 + 1, axis=0)[:h]
    shade = 0.9 + 0.12 * (fib - 0.5) + 0.05 * (streak - 0.5)
    base = np.array([176, 134, 88], np.float32)
    rgb = np.clip(shade[..., None] * base, 0, 255).astype(np.uint8)
    img = Image.fromarray(rgb, "RGB")
    d = ImageDraw.Draw(img)
    # packing tape band
    tape_h = int(h * 0.12)
    d.rectangle([0, h // 2 - tape_h // 2, w, h // 2 + tape_h // 2], fill=(196, 160, 112))
    d.line([0, h // 2 - tape_h // 2, w, h // 2 - tape_h // 2], fill=(150, 112, 70), width=2)
    d.line([0, h // 2 + tape_h // 2, w, h // 2 + tape_h // 2], fill=(150, 112, 70), width=2)
    if label:
        lx, ly = int(w * 0.08), int(h * 0.66)
        d.rectangle([lx, ly, lx + int(w * 0.42), ly + int(h * 0.24)], fill=(236, 234, 226))
        f = font("mono", int(h * 0.05))
        d.text((lx + 10, ly + 8), f"AUR-{rng.integers(1000, 9999)}", fill=(30, 30, 30), font=f)
        for i in range(18):  # barcode
            bw = int(rng.integers(1, 4))
            x = lx + 10 + i * 7
            d.rectangle([x, ly + int(h * 0.11), x + bw, ly + int(h * 0.21)], fill=(25, 25, 25))
        # "this side up" arrows
        ax = int(w * 0.72)
        for k in range(2):
            x = ax + k * int(w * 0.09)
            d.polygon([(x, int(h * 0.12)), (x - 14, int(h * 0.2)), (x + 14, int(h * 0.2))], fill=(40, 30, 20))
            d.rectangle([x - 4, int(h * 0.2), x + 4, int(h * 0.3)], fill=(40, 30, 20))
    return save(img.filter(ImageFilter.SMOOTH), path)


def wood(path, size=256, seed=3):
    rng = np.random.default_rng(seed)
    w = h = size
    grain = value_noise(w, h // 16 + 2, 3, rng)
    grain = np.repeat(grain, 16, axis=0)[:h]
    rings = np.sin(np.linspace(0, 40, w)[None, :] + 6 * fbm(w, h, 64, 2, rng)) * 0.5 + 0.5
    shade = 0.82 + 0.1 * (grain - 0.5) + 0.08 * (rings - 0.5)
    base = np.array([182, 146, 102], np.float32)
    rgb = np.clip(shade[..., None] * base, 0, 255).astype(np.uint8)
    return save(Image.fromarray(rgb, "RGB"), path)


def corrugated(path, size=512, color=(214, 218, 222)):
    w = h = size
    x = np.linspace(0, 2 * math.pi * 10, w)  # 10 ribs per tile
    rib = 0.5 + 0.5 * np.sin(x)
    rib = np.where(rib > 0.82, 1.0, rib * 0.94)
    rng = np.random.default_rng(11)
    dirt = fbm(w, h, 128, 3, rng)
    shade = (0.8 + 0.18 * rib)[None, :] * (0.95 + 0.08 * (dirt - 0.5))
    rgb = np.clip(shade[..., None] * np.array(color, np.float32), 0, 255).astype(np.uint8)
    return save(Image.fromarray(rgb, "RGB"), path)


def hazard_stripes(path, size=256, colors=((245, 190, 0), (25, 25, 25)), period=64):
    img = Image.new("RGB", (size, size), colors[0])
    d = ImageDraw.Draw(img)
    for k in range(-size, size * 2, period):
        d.polygon([(k, 0), (k + period // 2, 0), (k + period // 2 - size, size), (k - size, size)], fill=colors[1])
    return save(img, path)


def rubber_mat(path, size=256):
    rng = np.random.default_rng(5)
    img = Image.new("RGB", (size, size), (34, 36, 38))
    d = ImageDraw.Draw(img)
    step = size // 8
    for i in range(8):
        for j in range(8):
            cx, cy = i * step + step // 2, j * step + step // 2
            if (i + j) % 2:
                d.rectangle([cx - step // 3, cy - 3, cx + step // 3, cy + 3], fill=(48, 50, 53))
            else:
                d.rectangle([cx - 3, cy - step // 3, cx + 3, cy + step // 3], fill=(48, 50, 53))
    arr = np.asarray(img, np.float32) * (0.95 + 0.1 * rng.random((size, size, 1)))
    return save(Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8)), path)


# --------------------------------------------------------------------------- signage
def sign(path, lines, w=1024, h=256, bg=(24, 28, 33), fg=(240, 244, 248),
         accent=(0, 168, 255), icon=None, sub=None, border=True):
    img = Image.new("RGB", (w, h), bg)
    d = ImageDraw.Draw(img)
    if border:
        d.rectangle([6, 6, w - 7, h - 7], outline=(70, 78, 88), width=4)
        d.rectangle([0, 0, 18, h], fill=accent)
    x0 = 60
    if icon == "bolt":
        cx, cy, s = 110, h // 2, h * 0.32
        d.polygon([(cx + 0.1 * s, cy - s), (cx - 0.45 * s, cy + 0.12 * s), (cx - 0.02 * s, cy + 0.12 * s),
                   (cx - 0.12 * s, cy + s), (cx + 0.45 * s, cy - 0.12 * s), (cx + 0.02 * s, cy - 0.12 * s)],
                  fill=accent)
        x0 = 190
    elif icon == "arrow":
        cy = h // 2
        d.polygon([(w - 70, cy), (w - 140, cy - 60), (w - 140, cy - 25), (w - 210, cy - 25),
                   (w - 210, cy + 25), (w - 140, cy + 25), (w - 140, cy + 60)], fill=accent)
    elif icon == "warn":
        cx, cy, s = 110, h // 2 + 6, h * 0.36
        d.polygon([(cx, cy - s), (cx - s, cy + s * 0.75), (cx + s, cy + s * 0.75)], fill=(245, 190, 0))
        d.rectangle([cx - 6, cy - s * 0.45, cx + 6, cy + s * 0.25], fill=(20, 20, 20))
        d.rectangle([cx - 6, cy + s * 0.38, cx + 6, cy + s * 0.55], fill=(20, 20, 20))
        x0 = 190
    size = int(h * (0.52 if len(lines) == 1 else 0.36))
    f = font("industrial", size)
    y = (h - size * len(lines) - (int(h * 0.16) if sub else 0)) // 2 - size // 10
    for line in lines:
        d.text((x0, y), line, font=f, fill=fg)
        y += int(size * 1.05)
    if sub:
        d.text((x0 + 2, y + 4), sub, font=font("industrial", int(h * 0.14), "SemiBold"), fill=(150, 160, 172))
    return save(img, path)


def big_number(path, text, w=512, h=512, bg=(245, 190, 0), fg=(20, 20, 20)):
    img = Image.new("RGB", (w, h), bg)
    d = ImageDraw.Draw(img)
    d.rectangle([14, 14, w - 15, h - 15], outline=fg, width=12)
    f = font("industrial", int(h * 0.62))
    bbox = d.textbbox((0, 0), text, font=f)
    d.text(((w - (bbox[2] - bbox[0])) / 2 - bbox[0], (h - (bbox[3] - bbox[1])) / 2 - bbox[1]), text, font=f, fill=fg)
    return save(img, path)


def brand_wall(path, w=2048, h=512):
    img = Image.new("RGB", (w, h), (20, 24, 29))
    d = ImageDraw.Draw(img)
    # aurora glyph: three stacked arcs
    cx, cy = 250, h // 2 + 40
    for i, col in enumerate([(0, 200, 255), (0, 150, 255), (90, 120, 255)]):
        r = 170 - i * 42
        d.arc([cx - r, cy - r, cx + r, cy + r], 200, 340, fill=col, width=26)
    d.text((470, 90), "AURORA", font=font("industrial", 230), fill=(242, 246, 250))
    d.text((480, 340), "SMART LOGISTICS  ·  АҚЫЛДЫ ҚОЙМА  ·  УМНЫЙ СКЛАД",
           font=font("industrial", 60, "SemiBold"), fill=(130, 190, 230))
    return save(img, path)


def label_panel(path, text, w=1024, h=256, bg=(28, 31, 36), fg=(235, 240, 245), accent=(0, 190, 255)):
    img = Image.new("RGB", (w, h), bg)
    d = ImageDraw.Draw(img)
    d.rectangle([0, h - 22, w, h], fill=accent)
    f = font("industrial", int(h * 0.55))
    bbox = d.textbbox((0, 0), text, font=f)
    d.text(((w - (bbox[2] - bbox[0])) / 2 - bbox[0], (h - 22 - (bbox[3] - bbox[1])) / 2 - bbox[1]),
           text, font=f, fill=fg)
    return save(img, path)


def screen_panel(path, w=512, h=256):
    """Front display of the charging station."""
    img = Image.new("RGB", (w, h), (6, 14, 22))
    d = ImageDraw.Draw(img)
    d.text((24, 18), "AURORA DOCK", font=font("industrial", 44), fill=(120, 220, 255))
    d.text((24, 80), "CHARGER READY", font=font("industrial", 30, "SemiBold"), fill=(80, 230, 140))
    for i in range(10):
        d.rectangle([24 + i * 46, 150, 24 + i * 46 + 38, 210], fill=(40, 220, 120) if i < 8 else (30, 60, 50))
    return save(img, path)


def random_seeded(seed):
    random.seed(seed)
    return random
