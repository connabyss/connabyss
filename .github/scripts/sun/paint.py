"""Paints "Black sun", the living picture at the top of the profile, in the avatar's colors (dark green grid, mint
rim, thin magenta and cyan fringes). Real numbers drive it:

- the sun is Past Forever's streak: it rises a little each day nobody breaks Past Forever and sets when someone does,
  and the static is loud right after a break and almost gone after a month
- each light is a pull request merged into someone else's project; older lights keep their place, the newest is a moth
- each star is a new OEIS term (A343507, from a(10) on)
- the floor is ...918212890625, the number that is its own square, worked out here 140 digits deep

    python paint.py wall.json OUT_DIR      writes OUT_DIR/sun.png (wide) and OUT_DIR/sun-phone.png (tall), plus
                                           proof.png and proof-phone.png: a small Past Forever proof in the same
                                           colors, with the live streak

wall.json comes from ../wall/data.py. Drawn from seeded noise, so the same numbers always give the same picture.
Needs numpy and Pillow."""
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = Path(__file__).resolve().parent
BASE = np.array([12, 44, 31], np.float32)
GRID = np.array([62, 124, 100], np.float32)
MINT = (196, 238, 214)
MAG = (222, 40, 120)
CYA = (40, 214, 226)
MOTH = ["X.......X",
        "XX..X..XX",
        "XXX.X.XXX",
        ".XXXXXXX.",
        "..XX.XX..",
        ".X.....X."]
NO_SIGN_DAYS = 15  # if Past Forever's sign can't be read, the sun sits halfway


def font(weight, size):
    return ImageFont.truetype(str(HERE / "fonts" / f"JetBrainsMono-{weight}.ttf"), size)


def own_square(digits=140):
    """The last digits of the 10-adic number ending in 5 that is its own square: square 5 again and again."""
    x = 5
    while True:
        y = x * x % 10 ** digits
        if y == x:
            return str(x).zfill(digits)
        x = y


def noise(w, h, cell, seed):
    rng = np.random.default_rng(seed)
    small = rng.random((max(2, h // cell), max(2, w // cell))).astype(np.float32)
    img = Image.fromarray((small * 255).astype(np.uint8)).resize((w, h), Image.BICUBIC)
    return np.asarray(img, np.float32) / 255.0


def grid(w, h, cell=48):
    """The avatar's green screen, toned down: soft grid, scanlines, darker corners."""
    yy, xx = np.mgrid[0:h, 0:w]
    img = np.zeros((h, w, 3), np.float32) + BASE
    img *= (0.92 + 0.16 * noise(w, h, 60, 21))[..., None]
    major = ((xx % cell) < 2) | ((yy % cell) < 2)
    img[major] = img[major] * 0.62 + GRID * 0.38
    img[(yy % 3) == 0] *= 0.82
    r = np.sqrt(((xx - w / 2) / (w / 2)) ** 2 + ((yy - h / 2) / (h / 2)) ** 2)
    img *= np.clip(1.1 - 0.32 * r ** 2, 0.5, 1.2)[..., None]
    return img


def void(img, mask, fringe):
    """A black hole in the screen with a mint rim, magenta on its left edge and cyan on its right, like the avatar."""
    stripe = (np.arange(mask.shape[0]) % 3 != 0)[:, None]
    left = np.roll(mask, -fringe, axis=1) & ~mask & stripe
    right = np.roll(mask, fringe, axis=1) & ~mask & stripe
    img[left] = img[left] * 0.25 + np.array(MAG) * 0.75
    img[right] = img[right] * 0.25 + np.array(CYA) * 0.75
    grown = Image.fromarray((mask * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(5))
    rim = (np.asarray(grown) > 0) & ~mask
    img[rim] = img[rim] * 0.2 + np.array(MINT) * 0.8
    img[mask] = (4, 10, 8)
    return img


def rough_disc(w, h, cx, cy, r, seed):
    """A disc whose edge is fuzzed the way the avatar's cut-out edge is."""
    yy, xx = np.mgrid[0:h, 0:w]
    d = np.sqrt((xx - cx) ** 2 + (yy - cy) ** 2)
    return d + (noise(w, h, 2, seed) - 0.5) * 2.2 < r


def tears(arr, bands):
    """Slide bands of rows sideways (y, height, shift), clipped so nothing wraps round the edge."""
    for y, hgt, s in bands:
        band = arr[y:y + hgt].copy()
        arr[y:y + hgt] = np.roll(band, s, axis=1)
        if s > 0:
            arr[y:y + hgt, :s] = band[:, :1]
        elif s < 0:
            arr[y:y + hgt, s:] = band[:, -1:]
    return arr


def moth(scale):
    im = Image.new("RGBA", (len(MOTH[0]), len(MOTH)), (0, 0, 0, 0))
    for y, row in enumerate(MOTH):
        for x, c in enumerate(row):
            if c == "X":
                im.putpixel((x, y), MINT + (255,))
    return im.resize((im.width * scale, im.height * scale), Image.NEAREST)


def star(d, x, y, r, col):
    k = r * 0.22
    d.polygon([(x, y - r), (x + k, y - k), (x + r, y), (x + k, y + k),
               (x, y + r), (x - k, y + k), (x - r, y), (x - k, y - k)], fill=col)


LAYOUTS = {
    # size, floor height from the bottom, sun radius and x, star spots, mote spread, type sizes
    "wide": dict(W=1680, H=760, floor=120, R=150, sx=0.64, spread=(1.7, 0.95), ring=(45, 30), digits=21, label=19,
                 stars=[(170, 130), (330, 230), (470, 100), (610, 185), (250, 330), (720, 90), (90, 260), (540, 300)]),
    "phone": dict(W=820, H=1000, floor=110, R=120, sx=0.5, spread=(0.95, 1.25), ring=(38, 34), digits=19, label=19,
                  stars=[(110, 110), (250, 190), (380, 90), (560, 150), (700, 100), (170, 280), (470, 250), (650, 270)]),
}


def paint(merged, days, terms, layout="wide"):
    L = LAYOUTS[layout]
    W, H, R = L["W"], L["H"], L["R"]
    floor_y = H - L["floor"]
    if days is None:
        days = NO_SIGN_DAYS
    calm = min(1.0, days / 30)
    loud = 1 - calm
    rise = min(days, 45) / 45
    img = grid(W, H)
    sx = int(W * L["sx"])
    sy = int(floor_y + R * 0.9 - rise * (floor_y - R - 120))
    yy, xx = np.mgrid[0:H, 0:W]
    halo = np.exp(-np.sqrt((xx - sx) ** 2 + ((yy - sy) * 1.15) ** 2) / 260) * (0.35 + 0.65 * rise)
    img += halo[..., None] * np.array([40, 90, 70])
    img[floor_y + 6:] *= 0.55
    sun = rough_disc(W, H, sx, sy, R, seed=days + 2)
    sun[floor_y + 6:] = False
    img = void(img, sun, int(6 + 12 * loud))
    base = Image.fromarray(np.clip(img, 0, 255).astype(np.uint8)).convert("RGBA")
    top = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d, g = ImageDraw.Draw(top), ImageDraw.Draw(glow)

    fd = font("Medium", L["digits"])
    n = int((W - 60) / fd.getlength("0")) - 1
    row = "…" + own_square()[-n:]
    d.line([0, floor_y + 6, W, floor_y + 6], fill=MINT + (80,), width=2)
    d.text((W - 30 - fd.getlength(row), floor_y + 26), row, font=fd, fill=(150, 214, 184, 140))

    fl = font("Medium", L["label"])
    spots = L["stars"][:terms]
    for i, (x, y) in enumerate(spots):
        g.ellipse([x - 26, y - 26, x + 26, y + 26], fill=(120, 230, 240, 80))
        star(d, x, y, 13, (205, 250, 255, 255))
        d.text((x, y + 28), f"a({10 + i})", font=fl, fill=(130, 206, 210, 190), anchor="mm")

    kx, ky = L["spread"]
    r0, step = L["ring"]
    for i in range(merged):
        ang = np.pi + ((i * 0.6180339) % 1) * np.pi           # spread over the sky above the sun
        r = R + r0 + step * np.sqrt(i) + 18 * ((i * 0.37) % 1)
        x, y = sx + r * np.cos(ang) * kx, floor_y - 30 + r * np.sin(ang) * ky
        if not (24 < x < W - 30 and 24 < y < floor_y - 24) or (x - sx) ** 2 + (y - sy) ** 2 < (R + 20) ** 2:
            continue
        if any((x - a) ** 2 + (y - b) ** 2 < 40 ** 2 for a, b in spots):
            continue
        if i == merged - 1:
            sp = moth(4).rotate(90 - np.degrees(np.arctan2(sy - y, sx - x)), resample=Image.NEAREST, expand=True)
            g.ellipse([x - 26, y - 26, x + 26, y + 26], fill=(170, 240, 210, 120))
            top.alpha_composite(sp, (int(x - sp.width / 2), int(y - sp.height / 2)))
            continue
        a = int(100 + 120 * (i + 1) / merged)
        d.rectangle([x - 3, y - 3, x + 3, y + 3], fill=MINT + (a,))
        g.ellipse([x - 11, y - 11, x + 11, y + 11], fill=(170, 240, 210, int(a * 0.3)))
    base.alpha_composite(glow.filter(ImageFilter.GaussianBlur(12)))
    base.alpha_composite(top)
    ImageDraw.Draw(base).text((40, H - 50), "CH", font=font("Bold", 22), fill=(150, 214, 184, 190))

    arr = np.asarray(base.convert("RGB")).copy()
    rng = np.random.default_rng(500 + days)
    bands = []
    for _ in range(1 + int(12 * loud)):
        y = int(rng.uniform(40, floor_y - 10))
        for _ in range(20):  # when calm, keep the tears off the star labels
            if loud >= 0.6 or all(abs(y - (b + 14)) >= 40 for _, b in spots):
                break
            y = int(rng.uniform(40, floor_y - 10))
        bands.append((y, int(rng.integers(2, 4 + int(20 * loud))), int(rng.choice([-1, 1]) * rng.uniform(6, 12 + 60 * loud))))
    arr = tears(arr, bands)
    if loud > 0.6:
        for _ in range(int(5 * loud)):
            y = int(rng.uniform(50, floor_y - 20))
            col = np.array(MAG if rng.random() < 0.5 else CYA)
            hgt = int(rng.integers(2, 5))
            arr[y:y + hgt] = np.clip(arr[y:y + hgt] * 0.55 + col * 0.25, 0, 255).astype(np.uint8)
    out = Image.fromarray(arr).convert("RGBA")
    corners = Image.new("L", (W, H), 0)
    ImageDraw.Draw(corners).rounded_rectangle([0, 0, W - 1, H - 1], 20, fill=255)
    out.putalpha(corners)
    return out


PROOF = [("x = 5", ""), ("forever: x = x × x", "…918212890625"), ("show x × x = x", "yes (proved)")]


def paint_proof(days, layout="wide"):
    """A small strip under the title: Past Forever's own_square example and what it prints, then the streak.
    Same dark ground as the floor of the big picture, so the two read as one piece."""
    wide = layout == "wide"
    W = 1680 if wide else 820
    fs = 30 if wide else 30
    lh = int(fs * 1.7)
    rows = []
    for code, out in PROOF:
        if wide:
            rows.append([(code, "code"), (out, "out")])
        else:
            rows.append([(code, "code")])
            if out:
                rows.append([("→ " + out, "out")])
    streak = "nobody has broken it yet" if days is None else f"unbroken {days} day{'' if days == 1 else 's'}"
    rows.append([(streak, "streak"), ("  ·  try to break it", "dim")])
    pad = 46 if wide else 36
    H = pad * 2 + lh * len(rows) + 12
    img = grid(W, H) * 0.6
    base = Image.fromarray(np.clip(img, 0, 255).astype(np.uint8)).convert("RGBA")
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    fm, fb = font("Medium", fs), font("Bold", fs)
    col_out = int(W * 0.46)
    colors = {"code": (150, 214, 184), "out": (236, 255, 244), "streak": (236, 255, 244), "dim": (120, 178, 152)}
    for i, row in enumerate(rows):
        y = pad + i * lh + (12 if i == len(rows) - 1 else 0)
        x = pad + 14
        for text, style in row:
            if not text:
                continue
            if style == "out" and wide:
                x = col_out
                d.text((x - fm.getlength("→  "), y), "→", font=fm, fill=(110, 224, 170, 255))
            f = fb if style in ("out", "streak") else fm
            if style == "out" and "proved" in text:
                d.text((x, y), text, font=f, fill=CYA + (255,))
            else:
                d.text((x, y), text, font=f, fill=colors[style] + (255,))
            x += f.getlength(text)
    d.line([pad + 14, pad + lh * (len(rows) - 1) - 4, W - pad - 14, pad + lh * (len(rows) - 1) - 4],
           fill=MINT + (60,), width=2)
    g = np.asarray(layer.filter(ImageFilter.GaussianBlur(6))).astype(np.float32)
    g[..., 3] *= 0.4
    base.alpha_composite(Image.fromarray(g.astype(np.uint8)))
    base.alpha_composite(layer)
    corners = Image.new("L", (W, H), 0)
    ImageDraw.Draw(corners).rounded_rectangle([0, 0, W - 1, H - 1], 16, fill=255)
    base.putalpha(corners)
    return base


def numbers(data):
    return data["merged"], (data.get("pf") or {}).get("days"), data["oeis_terms"]


def main():
    data = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    out = Path(sys.argv[2])
    out.mkdir(parents=True, exist_ok=True)
    paint(*numbers(data), "wide").save(out / "sun.png", optimize=True)
    paint(*numbers(data), "phone").save(out / "sun-phone.png", optimize=True)
    days = numbers(data)[1]
    paint_proof(days, "wide").save(out / "proof.png", optimize=True)
    paint_proof(days, "phone").save(out / "proof-phone.png", optimize=True)
    print("painted", numbers(data))


if __name__ == "__main__":
    main()
