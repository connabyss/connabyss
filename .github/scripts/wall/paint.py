"""Paints the profile's machine-room wall: a steel counter panel, the Past Forever safety sign, and a time card in a
bent steel rack, all on a dark block wall under one lamp. Drawn from seeded noise, so the wall, the steel and the
wear look the same every time and only the numbers, the sign and the stamped rows change.

    python paint.py wall.json wall.jpg [sign.jpg]

wall.json comes from data.py. sign.jpg is the Past Forever sign as its own workflow paints it; without it the
middle of the wall stays empty. Needs numpy and Pillow."""
import json
import sys
import textwrap
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = Path(__file__).resolve().parent
W, H = 2000, 800          # drawn at this size, saved at 1500 x 600
OUT = (1500, 600)
OSWALD, TYPE = "Oswald.ttf", "SpecialElite.ttf"
SIGN_PLATE = (113, 83, 1087, 667)  # where the plate sits in Past Forever's 1200 x 750 sign picture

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


def counter_panel(img, merged, projects):
    px, py, pw, ph = 70, 90, 820, 600
    pm = mask(lambda d: d.rounded_rectangle([px, py, px + pw, py + ph], 16, fill=255))
    drop_shadow(img, pm, 20, 22, 16, 0.75)
    steel = noise(40, 31) * 0.5 + noise(3, 32, 2) * 0.5
    brushed = streaky(33, (W // 40, H))
    fill(img, pm, rgb("#a8a291") * (0.78 + 0.18 * steel + 0.10 * brushed)[..., None])
    img *= (1 - 0.25 * np.clip(blur(pm, 3) - blur(pm, 8), 0, 1))[..., None]
    img *= (1 - 0.18 * pm * noise(160, 30) * np.clip((YY - py) / ph, 0, 1))[..., None]  # grime low down

    wear = noise(4, 34, 2)

    def ink(m, color):
        lay(img, m * (wear < 0.88), color)
    ink(text("PULL REQUESTS MERGED", font(OSWALD, 46), (px + pw / 2, py + 62), spacing=6), rgb("#24211c"))
    ink(text("INTO OTHER PEOPLE'S CODE", font(OSWALD, 30), (px + pw / 2, py + 108), spacing=5), rgb("#3a352c"))

    # counter wheels in a black housing behind glass
    digits = "%04d" % merged if merged < 10000 else str(merged)
    hx, hy, hw, hh = px + 120, py + 150, pw - 240, 210
    hm = mask(lambda d: d.rounded_rectangle([hx, hy, hx + hw, hy + hh], 10, fill=255))
    lay(img, hm, rgb("#151412"))
    ww = (hw - 60) / len(digits)
    drum = np.clip(1 - ((YY - (hy + hh / 2)) / (hh / 2 - 14)) ** 2, 0, 1) ** 0.6
    size = 150 if len(digits) <= 4 else int(150 * 4 / len(digits))
    for i, ch in enumerate(digits):
        x0 = hx + 30 + i * ww + 6
        wm = mask(lambda d: d.rectangle([x0, hy + 18, x0 + ww - 12, hy + hh - 18], fill=255))
        tone = 0.10 + 0.14 * drum
        fill(img, wm, np.stack([tone, tone * 0.97, tone * 0.92], -1))
        off = np.random.default_rng(40 + i).uniform(-6, 6)
        dm = text(ch, font(OSWALD, size), (x0 + (ww - 12) / 2, hy + hh / 2 + off))
        lay(img, dm * wm * (0.35 + 0.65 * drum), rgb("#efe8d6"))
    glass = mask(lambda d: d.polygon([(hx + 20, hy + 14), (hx + 160, hy + 14), (hx + 60, hy + hh - 14),
                                      (hx + 20, hy + hh - 14)], fill=255))
    lay(img, blur(glass, 10) * hm, [1, 1, 1], 0.07)
    lay(img, np.clip(np.clip(blur(hm, 2) - hm, 0, 1) + np.clip(hm - blur(hm, 5), 0, 1), 0, 1), rgb("#55504a"), 0.8)
    ink(text(f"INTO {projects} PROJECTS · COUNTED EVERY DAY", font(OSWALD, 30), (px + pw / 2, hy + hh + 50),
             spacing=4), rgb("#24211c"))

    # brass plaque
    bx, by, bw, bh = px + 130, py + 450, pw - 260, 100
    bm = mask(lambda d: d.rounded_rectangle([bx, by, bx + bw, by + bh], 8, fill=255))
    drop_shadow(img, bm, 6, 6, 0, 0.5)
    fill(img, bm, rgb("#b08d4a") * (0.75 + 0.35 * (noise(30, 35) * 0.6 + brushed * 0.4))[..., None])
    for e in (text("3 NEW TERMS IN THE OEIS", font(OSWALD, 34), (bx + bw / 2, by + 38), spacing=4),
              text("A343507 · ERDOS PROBLEM 727 · TRAWL", font(OSWALD, 22), (bx + bw / 2, by + 74), spacing=3)):
        lay(img, e, rgb("#3b2a10"), 0.9)
        lay(img, np.clip(shift(e, 2, 0) - e, 0, 1), rgb("#f2d99a"), 0.5)
    for (x, y) in [(px + 34, py + 34), (px + pw - 34, py + 34), (px + 34, py + ph - 34), (px + pw - 34, py + ph - 34)]:
        bolt(img, x, y, int(x + y))


def hang_sign(img, sign_path):
    """Past Forever's own sign picture, cut out along its plate and hung in the middle."""
    if not sign_path or not Path(sign_path).exists():
        return img
    sign = Image.open(sign_path).convert("RGB").resize((1200, 750))
    alpha = Image.new("L", sign.size, 0)
    ImageDraw.Draw(alpha).rounded_rectangle(SIGN_PLATE, 20, fill=255)
    sign = sign.convert("RGBA")
    sign.putalpha(alpha)
    x0, y0, x1, y1 = SIGN_PLATE
    sign = sign.crop((x0 - 5, y0 - 5, x1 + 5, y1 + 5))
    s = sign.resize((600, int(600 * sign.height / sign.width)), Image.LANCZOS)
    sx, sy = 925, 150
    a = placed(s.getchannel("A"), sx, sy)
    drop_shadow(img, a, 14, 20, 14, 0.7)
    rgbs = Image.new("RGB", (W, H))
    rgbs.paste(s.convert("RGB"), (sx, sy))
    fill(img, a, np.asarray(rgbs, np.float32) / 255)
    return img


def time_card(img, shifts):
    cx, cy, cw, ch, ang = 1575, 60, 350, 720, 2.2
    card = placed(Image.new("L", (cw, ch), 255), cx, cy, ang)
    drop_shadow(img, card, 10, 12, 8, 0.6)
    fill(img, card, rgb("#e3d3a8") * (0.86 + 0.16 * noise(50, 36) + 0.04 * noise(2, 37, 1))[..., None])
    img *= (1 - 0.10 * card * noise(18, 41, 3) * (noise(90, 42) > 0.55))[..., None]  # thumb smudges

    form = Image.new("L", (cw, ch), 0)
    fd = ImageDraw.Draw(form)
    stamp = Image.new("L", (cw, ch), 0)
    sd = ImageDraw.Draw(stamp)
    fd.text((cw / 2, 40), "TIME CARD", font=font(OSWALD, 40), fill=255, anchor="mm")
    fd.text((24, 86), "NAME", font=font(OSWALD, 18), fill=255, anchor="lm")
    fd.line([(80, 96), (cw - 24, 96)], fill=255, width=2)
    sd.text((90, 84), "CH", font=font(TYPE, 28), fill=255, anchor="lm")
    fd.text((24, 130), "LAST SHIFTS", font=font(OSWALD, 18), fill=255, anchor="lm")
    top, row, rows = 150, 58, 6
    for r in range(rows + 1):
        fd.line([(16, top + r * row), (cw - 16, top + r * row)], fill=255, width=2)
    fd.line([(110, top), (110, top + rows * row)], fill=255, width=2)
    for r, s in enumerate(shifts[:rows]):
        y = top + r * row + row / 2
        sd.text((22, y - 9), s["time"], font=font(TYPE, 23), fill=255, anchor="lm")
        sd.text((22, y + 14), s["where"], font=font(TYPE, 12), fill=255, anchor="lm")
        lines = textwrap.wrap(s["what"], 22)
        if len(lines) > 2:
            lines = [lines[0], lines[1].rstrip("…,;:") + "…"]
        for i, line in enumerate(lines):
            sd.text((122, y + (i - (len(lines) - 1) / 2) * 21), line, font=font(TYPE, 17), fill=255, anchor="lm")
    lay(img, placed(form, cx, cy, ang), rgb("#a8392b"), 0.75)
    ink = noise(3, 38, 2) * 0.6 + noise(40, 39) * 0.4
    lay(img, placed(stamp, cx, cy, ang) * (0.55 + 0.45 * ink), rgb("#3b2f6e"), 0.9)

    # the rack: a sheet of steel bent into a pocket, with a rolled lip, side flanges and two rivets
    rx0, rx1, lip, bottom = cx - 34, cx + cw + 44, cy + 560, H + 10
    back = mask(lambda d: d.rectangle([rx0 + 8, lip - 6, rx1 - 8, bottom], fill=255))
    drop_shadow(img, back, 12, 14, 10, 0.7)
    inside = np.clip((YY - lip + 70) / 70, 0, 1) * card * (YY < lip)  # the card darkens as it goes in
    img *= (1 - 0.55 * inside)[..., None]
    front = mask(lambda d: d.polygon([(rx0, lip), (rx1, lip), (rx1 - 6, bottom), (rx0 + 6, bottom)], fill=255))
    bend = np.clip((YY - lip) / 160, 0, 1)
    brushed = streaky(43, (W, H // 30))
    face = rgb("#7b766a") * (1.05 - 0.45 * bend + 0.10 * brushed + 0.08 * noise(25, 44))[..., None]
    fill(img, front, face)
    for fx in (rx0, rx1 - 16):
        flange = mask(lambda d: d.rectangle([fx, lip + 4, fx + 16, bottom], fill=255))
        lay(img, flange * front, rgb("#3e3b35"), 0.55)
    curl = mask(lambda d: d.rounded_rectangle([rx0 - 4, lip - 10, rx1 + 4, lip + 12], 11, fill=255))
    roll = np.clip(1 - np.abs(YY - (lip - 2)) / 11, 0, 1)
    fill(img, curl, rgb("#55514a") * (0.7 + 0.9 * roll ** 2)[..., None])
    lay(img, mask(lambda d: d.line([(rx0 + 6, lip - 5), (rx1 - 6, lip - 5)], fill=255, width=2)), rgb("#ece6d4"), 0.55)
    lay(img, blur(mask(lambda d: d.line([(rx0, lip + 14), (rx1, lip + 14)], fill=255, width=5)), 3) * front,
        [0, 0, 0], 0.45)
    scuffs = (noise(6, 45, 3) > 0.83) * front
    lay(img, blur(scuffs.astype(np.float32), 0.8), rgb("#5a3a20"), 0.35)
    for rx in (rx0 + 40, rx1 - 40):
        m = mask(lambda d: d.ellipse([rx - 9, lip + 46, rx + 9, lip + 64], fill=255))
        drop_shadow(img, m, 2, 3, 2, 0.5)
        lay(img, m, rgb("#a39b8a"))
        lay(img, blur(mask(lambda d: d.ellipse([rx - 6, lip + 48, rx + 1, lip + 54], fill=255)), 2) * m, [1, 1, 1], 0.5)
    wear = noise(4, 46, 2)
    lay(img, text("C · H", font(OSWALD, 30), ((rx0 + rx1) / 2, lip + 110), spacing=8) * front * (wear < 0.85),
        rgb("#e9e2cf"), 0.75)


def paint(data, sign_path=None):
    img = wall()
    counter_panel(img, data["merged"], data["projects"])
    hang_sign(img, sign_path)
    time_card(img, data["shifts"])
    # one lamp for everything, then a warm grade and grain
    lamp = np.exp(-(((XX - 900) / 1500) ** 2 + ((YY - 100) / 700) ** 2))
    img *= (0.30 + 0.80 * lamp)[..., None]
    img = np.clip(img, 0, 1) ** 1.04 * np.asarray([1.03, 1.0, 0.94], np.float32)
    img += np.random.default_rng(5).normal(0, 0.012, (H, W)).astype(np.float32)[..., None]
    return Image.fromarray(np.clip(img * 255, 0, 255).astype(np.uint8)).resize(OUT, Image.LANCZOS)


def main():
    data = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    paint(data, sys.argv[3] if len(sys.argv) > 3 else None).save(sys.argv[2], quality=86, optimize=True,
                                                                  progressive=True)


if __name__ == "__main__":
    main()
