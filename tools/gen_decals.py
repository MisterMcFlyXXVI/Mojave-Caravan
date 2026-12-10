#!/usr/bin/env python3
"""Procedural decal overlays for Mojave Caravan: assets/decals/{bullet_hole,scorch_ring,rad_crack}.png.

Transparent RGBA, fully reproducible (fixed seeds). Needs Pillow and numpy:  pip install pillow numpy
    python3 tools/gen_decals.py
Everything is drawn at 2x and downsampled, so edges are crisp but anti-aliased.
"""
import math, os, random
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'assets', 'decals')
SS = 2  # supersample


def canvas(n):
    return Image.new('RGBA', (n * SS, n * SS), (0, 0, 0, 0))


def finish(im, n, path):
    im = im.resize((n, n), Image.LANCZOS)
    im.save(path, optimize=True)
    a = np.array(im)[:, :, 3]
    print(f'wrote {os.path.relpath(path)}  {n}x{n}  alpha min {a.min()} max {a.max()}  transparent {100 * (a == 0).mean():.0f}%')


def ragged(rng, r, n=40, jag=.35, rough=.12):
    """An irregular closed outline around radius r (list of (angle, radius))."""
    pts = []
    base = [1 + rng.uniform(-jag, jag) for _ in range(n)]
    for i in range(n):
        a = 2 * math.pi * i / n
        rr = r * (base[i] + rng.uniform(-rough, rough))
        pts.append((a, rr))
    return pts


def poly(cx, cy, pts):
    return [(cx + math.cos(a) * r, cy + math.sin(a) * r) for a, r in pts]


def radial_alpha(n, inner, outer, power=1.6):
    y, x = np.mgrid[0:n, 0:n]
    d = np.hypot(x - n / 2, y - n / 2)
    t = np.clip((outer - d) / (outer - inner), 0, 1)
    return t ** power


def bullet_hole(n=256):
    rng = random.Random(11)
    S = n * SS
    c = S / 2
    # 1. gunpowder scorch halo: soft brown-black radial falloff with a ragged edge
    halo = np.zeros((S, S, 4), np.float32)
    a = radial_alpha(S, S * .06, S * .46, 1.9)
    wob = np.array(Image.effect_noise((S, S), 60).filter(ImageFilter.GaussianBlur(S * .02)), np.float32) / 255
    a = np.clip(a * (.75 + wob * .6), 0, 1)
    halo[..., 0], halo[..., 1], halo[..., 2] = 38, 26, 16
    halo[..., 3] = a * 150
    im = Image.fromarray(halo.astype(np.uint8), 'RGBA')
    d = ImageDraw.Draw(im, 'RGBA')
    # 2. torn cardstock fibres: pale paper wedges flaring out of the puncture, with darker fibre hairs between them
    for _ in range(26):
        ang = rng.uniform(0, 2 * math.pi)
        ln = rng.uniform(.13, .34) * S
        w = rng.uniform(.012, .035)
        p0 = (c + math.cos(ang - w) * S * .05, c + math.sin(ang - w) * S * .05)
        p1 = (c + math.cos(ang + w) * S * .05, c + math.sin(ang + w) * S * .05)
        tip = (c + math.cos(ang + rng.uniform(-.06, .06)) * ln, c + math.sin(ang + rng.uniform(-.06, .06)) * ln)
        d.polygon([p0, tip, p1], fill=(236, 224, 196, rng.randint(150, 225)))
    for _ in range(70):
        ang = rng.uniform(0, 2 * math.pi)
        r0 = S * rng.uniform(.06, .1)
        ln = S * rng.uniform(.1, .3)
        bend = rng.uniform(-.08, .08)
        pts = [(c + math.cos(ang + bend * k / 5) * (r0 + (ln - r0) * k / 5), c + math.sin(ang + bend * k / 5) * (r0 + (ln - r0) * k / 5)) for k in range(6)]
        d.line(pts, fill=(250, 244, 224, rng.randint(90, 190)), width=max(1, SS))
    # 3. the puncture: ragged dark core, a bevel of shadow on the upper-left lip, and a faint see-through pinhole
    hole = ragged(rng, S * .065, 36, .32, .1)
    lip = poly(c, c, [(a, r * 1.28) for a, r in hole])
    d.polygon(lip, fill=(60, 40, 24, 235))
    d.polygon(poly(c + SS * 1.5, c + SS * 1.5, hole), fill=(14, 9, 6, 255))
    d.polygon(poly(c, c, [(a, r * .55) for a, r in hole]), fill=(0, 0, 0, 0))
    im = Image.alpha_composite(Image.new('RGBA', im.size, (0, 0, 0, 0)), im)
    # clear the pinhole (alpha 0) so it really reads as punched through
    arr = np.array(im)
    y, x = np.mgrid[0:S, 0:S]
    pin = np.hypot(x - c, y - c) < S * .028
    arr[pin, 3] = 0
    im = Image.fromarray(arr, 'RGBA')
    finish(im, n, os.path.join(OUT, 'bullet_hole.png'))


def scorch_ring(n=512):
    rng = random.Random(23)
    S = n * SS
    c = S / 2
    y, x = np.mgrid[0:S, 0:S]
    dx, dy = x - c, y - c
    ang = np.arctan2(dy, dx)
    dist = np.hypot(dx, dy)
    # irregular radius as a sum of harmonics, so the ring is lopsided like a real blast
    rr = np.zeros_like(ang) + S * .30
    for k in range(2, 14):
        rr += S * rng.uniform(.004, .022) / (k ** .5) * np.sin(k * ang + rng.uniform(0, 6.28))
    off = dist - rr
    width = S * .075
    ring = np.exp(-(off / width) ** 2)                                   # char band
    soot = np.exp(-(np.clip(off, 0, None) / (S * .13)) ** 1.4) * (off > 0)  # soot falloff outside
    inner = np.clip(1 - dist / (rr * .9), 0, 1) ** 2.2 * .35              # light scorch inside
    noise = np.array(Image.effect_noise((S, S), 80).filter(ImageFilter.GaussianBlur(SS * 1.6)), np.float32) / 255
    mottle = np.clip(.55 + noise * .9, 0, 1.2)
    alpha = np.clip(ring * .95 * mottle + soot * .42 * mottle + inner, 0, 1)
    alpha *= np.clip((S * .5 - dist) / (S * .05), 0, 1)                   # fade out before the canvas edge
    col = np.zeros((S, S, 4), np.float32)
    char = np.clip(ring, 0, 1)
    col[..., 0] = 24 + 20 * (1 - char)
    col[..., 1] = 17 + 14 * (1 - char)
    col[..., 2] = 12 + 8 * (1 - char)
    # embers: scattered glowing specks on and just outside the ring edge
    ember = np.zeros((S, S), np.float32)
    im = Image.new('L', (S, S), 0)
    dr = ImageDraw.Draw(im)
    for _ in range(190):
        a = rng.uniform(0, 2 * math.pi)
        r = rr[int(c + math.sin(a) * S * .3) % S, int(c + math.cos(a) * S * .3) % S] + rng.gauss(0, S * .05)
        px, py = c + math.cos(a) * r, c + math.sin(a) * r
        s = rng.uniform(1.2, 4.2) * SS
        dr.ellipse([px - s, py - s, px + s, py + s], fill=rng.randint(150, 255))
    ember = np.array(im.filter(ImageFilter.GaussianBlur(SS * .7)), np.float32) / 255
    glow = np.array(im.filter(ImageFilter.GaussianBlur(SS * 5)), np.float32) / 255
    col[..., 0] = np.clip(col[..., 0] + ember * 235 + glow * 120, 0, 255)
    col[..., 1] = np.clip(col[..., 1] + ember * 140 + glow * 55, 0, 255)
    col[..., 2] = np.clip(col[..., 2] + ember * 40, 0, 255)
    alpha = np.clip(alpha + ember * .95 + glow * .35, 0, 1)
    col[..., 3] = alpha * 255
    finish(Image.fromarray(col.astype(np.uint8), 'RGBA'), n, os.path.join(OUT, 'scorch_ring.png'))


def rad_crack(n=512):
    rng = random.Random(37)
    S = n * SS
    layer = Image.new('RGBA', (S, S), (0, 0, 0, 0))
    glow = Image.new('RGBA', (S, S), (0, 0, 0, 0))
    d, g = ImageDraw.Draw(layer), ImageDraw.Draw(glow)

    def crack(x, y, ang, length, depth, width):
        pts = [(x, y)]
        step = S * .012
        n_steps = max(2, int(length / step))
        for i in range(n_steps):
            ang += rng.uniform(-.34, .34)
            x += math.cos(ang) * step * rng.uniform(.7, 1.3)
            y += math.sin(ang) * step * rng.uniform(.7, 1.3)
            pts.append((x, y))
            if depth > 0 and rng.random() < .13:
                crack(x, y, ang + rng.choice([-1, 1]) * rng.uniform(.5, 1.1), length * rng.uniform(.25, .5), depth - 1, max(1, width * .6))
        fade = 1.0 if depth == 2 else .8
        g.line(pts, fill=(57, 255, 20, int(120 * fade)), width=int(width * 5), joint='curve')
        d.line(pts, fill=(205, 255, 190, int(235 * fade)), width=max(1, int(width)), joint='curve')

    # cracks start at the four corners and run toward the middle, fading before they get there
    for cx, cy, base in [(0, 0, math.pi / 4), (S, 0, 3 * math.pi / 4), (0, S, -math.pi / 4), (S, S, -3 * math.pi / 4)]:
        for _ in range(rng.randint(4, 6)):
            crack(cx, cy, base + rng.uniform(-.7, .7), S * rng.uniform(.18, .4), 2, SS * rng.uniform(1.2, 2.2))
    glow = glow.filter(ImageFilter.GaussianBlur(SS * 3))
    arr = np.array(Image.alpha_composite(glow, layer)).astype(np.float32)
    y, x = np.mgrid[0:S, 0:S]
    corner = np.minimum(np.hypot(x, y), np.minimum(np.hypot(S - x, y), np.minimum(np.hypot(x, S - y), np.hypot(S - x, S - y))))
    arr[..., 3] *= np.clip(1.15 - corner / (S * .55), 0, 1)               # strongest at the corners, gone in the middle
    finish(Image.fromarray(arr.astype(np.uint8), 'RGBA'), n, os.path.join(OUT, 'rad_crack.png'))


if __name__ == '__main__':
    os.makedirs(OUT, exist_ok=True)
    bullet_hole()
    scorch_ring()
    rad_crack()
