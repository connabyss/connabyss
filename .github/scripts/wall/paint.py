"""Paints the profile's machine-room wall: three big numbers, each on a real-looking object (a steel counter panel,
Past Forever's enamel sign, a brass plaque), on a dark block wall under one lamp. Only big print goes in the picture,
so it reads at GitHub's profile width and on a phone; the details are README text. Drawn from seeded noise, so the
wall and the wear look the same every time and only the numbers change.

    python paint.py wall.json wall.jpg

wall.json comes from data.py. Needs numpy and Pillow."""
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = Path(__file__).resolve().parent
W, H = 2000, 800          # drawn at this size, saved at 1500 x 600
OUT = (1500, 600)
OSWALD, TYPE = "Oswald.ttf", "SpecialElite.ttf"

YY, XX = np.mgrid[0:H, 0:W].astype(np.float32)


def font(name, size):
    return ImageFont.truetype(str(HERE / "fonts" / name), size)


def rgb(h):
    h = h.lstrip("#")
    return np.asarray([int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4)], np.float32)


def noise(cell, seed, octaves=4):
    """Smooth fractal noise over the whole wall, 0..1."""
    rng = np.random.default_rng(seed)
    out = np.zeros((H, W), np.float32)
    amp = total = 0.0
    amp = 1.0
    for o in range(octaves):
        c = max(1, int(cell / 2 ** o))
        g = rng.random((H // c + 2, W // c + 2)).astype(np.float32)
        img = Image.fromarray((g * 255).astype(np.uint8)).resize((W + c * 2, H + c * 2), Image.BICUBIC)
        out += amp * (np.asarray(img, np.float32)[c:c + H, c:c + W] / 255.0)
        total += amp
        amp *= 0.5
    out /= total
    return (out - out.min()) / (np.ptp(out) + 1e-6)


def streaky(seed, rows):
    """Noise stretched sideways or down, for brushed steel and grime runs."""
    n = noise(3, seed, 1)
    small = Image.fromarray((n * 255).astype(np.uint8)).resize(rows)
    return np.asarray(small.resize((W, H), Image.BICUBIC), np.float32) / 255


def blur(a, r):
    img = Image.fromarray(np.clip(a * 255, 0, 255).astype(np.uint8))
    return np.asarray(img.filter(ImageFilter.GaussianBlur(r)), np.float32) / 255.0


def shift(a, dy, dx):
    """Move a mask down and right, letting it fall off the edge instead of wrapping round."""
    out = np.zeros_like(a)
    h, w = a.shape
    out[max(dy, 0):h + min(dy, 0), max(dx, 0):w + min(dx, 0)] = a[max(-dy, 0):h - max(dy, 0), max(-dx, 0):w - max(dx, 0)]
    return out


def mask(draw_fn):
    m = Image.new("L", (W, H), 0)
    draw_fn(ImageDraw.Draw(m))
    return np.asarray(m, np.float32) / 255.0


def placed(tile, x, y, angle=0.0):
    """A small L tile rotated and dropped onto a wall-sized mask."""
    m = Image.new("L", (W, H), 0)
    m.paste(tile.rotate(angle, Image.BICUBIC, expand=True) if angle else tile, (int(x), int(y)))
    return np.asarray(m, np.float32) / 255.0


def lay(img, m, color, alpha=1.0):
    m = (m * alpha)[..., None]
    img[:] = img * (1 - m) + np.asarray(color, np.float32) * m


def fill(img, m, surface):
    img[:] = img * (1 - m[..., None]) + surface * m[..., None]


def drop_shadow(img, m, r, dy, dx, strength):
    img *= (1 - strength * shift(blur(m, r), dy, dx) * (1 - m))[..., None]


def text(txt, f, xy, anchor="mm", spacing=0):
    def d(dr):
        if not spacing:
            dr.text(xy, txt, font=f, fill=255, anchor=anchor)
            return
        widths = [dr.textlength(ch, font=f) for ch in txt]
        total = sum(widths) + spacing * (len(txt) - 1)
        x = xy[0] - total / 2 if anchor[0] == "m" else xy[0]
        for ch, cw in zip(txt, widths):
            dr.text((x, xy[1]), ch, font=f, fill=255, anchor="l" + anchor[1])
            x += cw + spacing
    return mask(d)


def wall():
    """Painted cinder block, dark, under a lamp up and to the left of center."""
    n = noise(60, 1) * 0.6 + noise(6, 2, 2) * 0.4
    img = rgb("#4a4a43") * (0.78 + 0.35 * n)[..., None]
    bw, bh = 400, 200

    def joints(d):
        for row in range(-1, H // bh + 2):
            y = row * bh + 40
            d.line([(0, y), (W, y)], fill=255, width=9)
            off = (row % 2) * bw // 2
            for x in range(-bw + off, W + bw, bw):
                d.line([(x, y), (x, y + bh)], fill=255, width=9)
    img *= (1 - 0.35 * blur(mask(joints), 2.5))[..., None]
    return img


def bolt(img, x, y, seed):
    m = mask(lambda d: d.ellipse([x - 22, y - 22, x + 22, y + 22], fill=255))
    drop_shadow(img, m, 5, 5, 4, 0.6)
    lay(img, m, rgb("#6e675a"))
    turn = np.random.default_rng(seed).uniform(0, 60)
    hexm = mask(lambda d: d.regular_polygon((x, y, 15), 6, rotation=turn, fill=255))
    lay(img, hexm, rgb("#9a9282"))
    lay(img, blur(mask(lambda d: d.ellipse([x - 12, y - 14, x + 2, y - 4], fill=255)), 3) * hexm, [1, 1, 1], 0.4)
    ring = blur(mask(lambda d: d.ellipse([x - 32, y - 30, x + 32, y + 34], fill=255)), 6)
    lay(img, ring * (1 - m) * (noise(7, seed, 3) > 0.58), rgb("#6b3a1c"), 0.3)


def ink_with(img, wear):
    def ink(m, color, level=0.9):
        lay(img, m * (wear < level), color)
    return ink


def steel_plate(img, x, y, w, h, seed, base="#a8a291"):
    m = mask(lambda d: d.rounded_rectangle([x, y, x + w, y + h], 16, fill=255))
    drop_shadow(img, m, 20, 22, 16, 0.75)
    steel = noise(40, seed) * 0.5 + noise(3, seed + 1, 2) * 0.5
    brushed = streaky(seed + 2, (W // 40, H))
    fill(img, m, rgb(base) * (0.80 + 0.16 * steel + 0.08 * brushed)[..., None])
    img *= (1 - 0.25 * np.clip(blur(m, 3) - blur(m, 8), 0, 1))[..., None]
    img *= (1 - 0.14 * m * noise(160, seed + 3) * np.clip((YY - y) / h, 0, 1))[..., None]  # grime low down
    for (bx, by) in [(x + 34, y + 34), (x + w - 34, y + 34), (x + 34, y + h - 34), (x + w - 34, y + h - 34)]:
        bolt(img, bx, by, int(bx + by))
    return m


def counter_panel(img, merged, projects):
    """Big number one: pull requests merged into other people's projects, on counter wheels."""
    px, py, pw, ph = 60, 110, 700, 580
    steel_plate(img, px, py, pw, ph, 31)
    ink = ink_with(img, noise(4, 34, 2))
    ink(text("PULL REQUESTS", font(OSWALD, 64), (px + pw / 2, py + 82), spacing=6), rgb("#1c1a16"))
    ink(text("MERGED UPSTREAM", font(OSWALD, 64), (px + pw / 2, py + 152), spacing=6), rgb("#1c1a16"))
    digits = str(merged)
    hh = 230
    hw = min(pw - 180, 150 * max(len(digits), 2) + 60)
    hx, hy = px + (pw - hw) / 2, py + 205
    hm = mask(lambda d: d.rounded_rectangle([hx, hy, hx + hw, hy + hh], 10, fill=255))
    lay(img, hm, rgb("#151412"))
    ww = (hw - 50) / max(len(digits), 2)
    left = hx + (hw - ww * len(digits)) / 2
    drum = np.clip(1 - ((YY - (hy + hh / 2)) / (hh / 2 - 14)) ** 2, 0, 1) ** 0.6
    for i, ch in enumerate(digits):
        x0 = left + i * ww + 6
        wm = mask(lambda d: d.rectangle([x0, hy + 18, x0 + ww - 12, hy + hh - 18], fill=255))
        tone = 0.10 + 0.14 * drum
        fill(img, wm, np.stack([tone, tone * 0.97, tone * 0.92], -1))
        off = np.random.default_rng(40 + i).uniform(-5, 5)
        dm = text(ch, font(OSWALD, 176), (x0 + (ww - 12) / 2, hy + hh / 2 + off))
        lay(img, dm * wm * (0.45 + 0.55 * drum), rgb("#f4eedd"))
    glass = mask(lambda d: d.polygon([(hx + 20, hy + 14), (hx + 160, hy + 14), (hx + 60, hy + hh - 14),
                                      (hx + 20, hy + hh - 14)], fill=255))
    lay(img, blur(glass, 10) * hm, [1, 1, 1], 0.06)
    lay(img, np.clip(np.clip(blur(hm, 2) - hm, 0, 1) + np.clip(hm - blur(hm, 5), 0, 1), 0, 1), rgb("#55504a"), 0.8)
    ink(text(f"IN {projects} PROJECTS", font(OSWALD, 60), (px + pw / 2, hy + hh + 70), spacing=6), rgb("#1c1a16"))


def pf_sign(img, pf):
    """Big number two: Past Forever's days-without-being-broken sign, in large print for the wall."""
    sx, sy, sw, sh = 820, 110, 620, 580
    if not pf:
        return
    pm = mask(lambda d: d.rounded_rectangle([sx, sy, sx + sw, sy + sh], 20, fill=255))
    drop_shadow(img, pm, 20, 22, 16, 0.75)
    fill(img, pm, rgb("#55524b") * (0.8 + 0.4 * noise(30, 50))[..., None])
    em = mask(lambda d: d.rounded_rectangle([sx + 9, sy + 9, sx + sw - 9, sy + sh - 9], 14, fill=255))
    age = noise(120, 51)
    body = rgb("#ece6d4") * (0.92 + 0.08 * age)[..., None] * (1 - 0.3 * age[..., None]) + rgb("#d9c99a") * 0.3 * age[..., None]
    fill(img, em, body)
    band = em * (YY < sy + 150)
    fill(img, band, rgb("#1d5a38") * (0.85 + 0.25 * noise(40, 52))[..., None])
    ink = ink_with(img, noise(4, 53, 2))
    ink(text("PAST FOREVER", font(OSWALD, 74), (sx + sw / 2, sy + 80), spacing=5), rgb("#f1ebda"))
    n = "-" if pf.get("days") is None else str(pf["days"])
    cw, ch, gap = 150, 250, 14
    total = len(n) * cw + (len(n) - 1) * gap
    slot_x, slot_y = sx + (sw - total) / 2 - 26, sy + 175
    slot = mask(lambda d: d.rounded_rectangle([slot_x, slot_y, slot_x + total + 52, slot_y + ch + 28], 6, fill=255))
    lay(img, slot, rgb("#2b2a26"))
    lip = mask(lambda d: (d.rectangle([slot_x - 6, slot_y - 4, slot_x + total + 58, slot_y + 10], fill=255),
                          d.rectangle([slot_x - 6, slot_y + ch + 18, slot_x + total + 58, slot_y + ch + 32], fill=255)))
    lay(img, lip, rgb("#8d887a"))
    for i, digit in enumerate(n):
        rng = np.random.default_rng(60 + i)
        cx = slot_x + 26 + i * (cw + gap) + rng.uniform(-2, 2)
        cy = slot_y + 14 + rng.uniform(-1, 3)
        tile = Image.new("L", (cw, ch), 0)
        ImageDraw.Draw(tile).rounded_rectangle([0, 0, cw - 1, ch - 1], 8, fill=255)
        glyph = Image.new("L", (cw, ch), 0)
        ImageDraw.Draw(glyph).text((cw / 2, ch / 2), digit, font=font(OSWALD, 230), fill=255, anchor="mm")
        ang = rng.uniform(-0.8, 0.8)
        t, g = placed(tile, cx, cy, ang), placed(glyph, cx, cy, ang)
        drop_shadow(img, t, 6, 6, 4, 0.5)
        fill(img, t, rgb("#ebe5d4") * (0.88 + 0.12 * noise(9, 61 + i, 3))[..., None])
        lay(img, g * (noise(7, 70 + i, 3) < 0.9), rgb("#161411"))
    ink(text("DAYS UNBROKEN", font(OSWALD, 62), (sx + sw / 2, sy + 505), spacing=5), rgb("#1b1916"))
    chip = ((noise(22, 54, 4) * 0.8 + (1 - blur(em, 14)) * 0.75) > 0.88) * em
    lay(img, blur(chip.astype(np.float32), 0.7), rgb("#2e2a25"))
    for (bx, by) in [(sx + 34, sy + 34), (sx + sw - 34, sy + 34), (sx + 34, sy + sh - 34), (sx + sw - 34, sy + sh - 34)]:
        bolt(img, bx, by, int(bx * 3 + by))


def oeis_plaque(img, terms):
    """Big number three: a brass plaque for the OEIS terms Trawl found."""
    bx, by, bw, bh = 1500, 110, 440, 580
    bm = mask(lambda d: d.rounded_rectangle([bx, by, bx + bw, by + bh], 14, fill=255))
    drop_shadow(img, bm, 20, 22, 16, 0.75)
    brushed = streaky(80, (W // 30, H))
    fill(img, bm, rgb("#b08d4a") * (0.74 + 0.30 * (noise(30, 81) * 0.6 + brushed * 0.4))[..., None])
    rim = mask(lambda d: d.rounded_rectangle([bx + 22, by + 22, bx + bw - 22, by + bh - 22], 10, outline=255, width=5))
    lay(img, rim, rgb("#5a4318"), 0.7)

    def engrave(m):
        lay(img, m, rgb("#2e200b"), 0.92)
        lay(img, np.clip(shift(m, 3, 0) - m, 0, 1), rgb("#f4dc9e"), 0.55)
    engrave(text(str(terms), font(OSWALD, 290), (bx + bw / 2, by + 205)))
    engrave(text("NEW TERMS", font(OSWALD, 62), (bx + bw / 2, by + 385), spacing=5))
    engrave(text("IN THE OEIS", font(OSWALD, 62), (bx + bw / 2, by + 458), spacing=5))
    for (x, y) in [(bx + 46, by + 46), (bx + bw - 46, by + 46), (bx + 46, by + bh - 46), (bx + bw - 46, by + bh - 46)]:
        bolt(img, x, y, int(x + y * 5))


def paint(data):
    img = wall()
    counter_panel(img, data["merged"], data["projects"])
    pf_sign(img, data.get("pf"))
    oeis_plaque(img, data.get("oeis_terms", 3))
    # one lamp for everything, then a warm grade and grain
    lamp = np.exp(-(((XX - 1000) / 1500) ** 2 + ((YY - 100) / 750) ** 2))
    img *= (0.34 + 0.78 * lamp)[..., None]
    img = np.clip(img, 0, 1) ** 1.04 * np.asarray([1.03, 1.0, 0.94], np.float32)
    img += np.random.default_rng(5).normal(0, 0.012, (H, W)).astype(np.float32)[..., None]
    return Image.fromarray(np.clip(img * 255, 0, 255).astype(np.uint8)).resize(OUT, Image.LANCZOS)


def main():
    data = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    paint(data).save(sys.argv[2], quality=86, optimize=True, progressive=True)


if __name__ == "__main__":
    main()
