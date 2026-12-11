"""Paints "Black sun", the living picture at the top of the profile, in the avatar's colors (dark green grid, mint
rim, thin magenta and cyan fringes). Real numbers drive it:

- the sun is Past Forever's streak: it rises a little each day nobody breaks Past Forever and sets when someone does,
  and the static is loud right after a break and almost gone after a month
- each light is a pull request merged into someone else's project; older lights keep their place, the newest is a moth
- each star is a new OEIS term (A343507, from a(10) on)
- the floor is ...918212890625, the number that is its own square, worked out here 140 digits deep

    python paint.py wall.json OUT_DIR      writes OUT_DIR/sun.png (wide) and OUT_DIR/sun-phone.png (tall), plus
                                           the three project cards (card-bite.png, card-pf.png, card-trawl.png),
                                           the same cards stacked for phones (cards-phone.png) and blank.png, a
                                           clear 1-pixel strip the README swaps in to hide one set or the other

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


REFEREE = "4,311 random loops, 0 wrong"  # tests/referee.js 3000 on past-forever 049b7fc, 2026-12-08: 4311 loops, 5596 answers, 0 wrong


def projects(days):
    """The three project cards: name, one-line hook, four lines of real output, and a try-it footer."""
    streak = "nobody broke it yet" if days is None else f"unbroken {days} day{'' if days == 1 else 's'}"
    return [
        ("bite", "Bite", "did your \"fix\" really fix it?",
         [[("fix: no negative prices", "code")],  # two of `bite --demo`'s commits, their messages shortened
          [("  ✓ undo it: a test fails", "good")],  # what Bite does: take the fix out, run the tests
          [("fix: no 0.30000000000000004", "code")],
          [("  ⚠ UNDO IT: NO TEST FAILS", "bad")]],
         [("→ pip install bite-check", "cta")]),
        ("pf", "Past Forever", "infinite loops, run to the end",
         [[("x = 5; forever: x = x × x", "code")],  # examples/own_square.txt; the start matters (x = 3 never settles)
          [("→ ", "arrow"), ("…918212890625", "out")],
          [("show x × x = x  ", "code"), ("→ ", "arrow"), ("yes (proved)", "good")],  # a check on the answer, not on every x
          [(REFEREE, "dim")]],
         [(streak, "out"), (" · ", "dim"), ("break it →", "cta")]),
        ("trawl", "Trawl", "hunts patterns in numbers",
         [[("a(10) = ", "code"), ("19295451536", "out")],
          [("a(11) = ", "code"), ("91328826321", "out")],
          [("a(12) = ", "code"), ("1490709825264", "out")],
          [("new terms of OEIS A343507", "dim")]],
         [("→ how they were found", "cta")]),  # C searches found them first; Trawl redid them
    ]


def paint_card(card, layout="wide"):
    """One card. Wide cards carry clear side margins so three sit side by side at width 33%."""
    key, name, hook, rows, foot = card
    wide = layout == "wide"
    margin = 10 if wide else 0
    cw = 540 if wide else 820
    # README shows a wide card at 33% of an ~830 px column (0.49 of its 560 px), so 27 px here is 13 px there
    fn, fh, fs = (46, 27, 27) if wide else (52, 30, 36)
    pad = 24 if wide else 40
    lh = int(fs * 1.62)
    ch = pad * 2 + fn + 14 + fh + 30 + lh * len(rows) + 22 + lh
    colors = {"code": (150, 214, 184), "out": (236, 255, 244), "dim": (120, 178, 152), "good": CYA,
              "bad": (240, 70, 140), "arrow": (110, 224, 170), "cta": CYA}
    # the grid sits well back here so the text reads first
    ground = grid(cw, ch, 40) * 0.32 + np.array([5, 18, 13], np.float32) * 0.5
    tile = Image.fromarray(np.clip(ground, 0, 255).astype(np.uint8)).convert("RGBA")
    layer = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    fm, fb = font("Medium", fs), font("Bold", fs)
    y = pad
    d.text((pad, y), name, font=font("Bold", fn), fill=(236, 255, 244, 255))
    y += fn + 14
    d.text((pad, y), hook, font=font("Medium", fh), fill=(150, 200, 176, 255))
    y += fh + 30
    for row in rows + [None, foot]:
        if row is None:
            y += 4
            d.line([pad, y, cw - pad, y], fill=MINT + (60,), width=2)
            y += 18
            continue
        x = pad
        for text, style in row:
            f = fb if style in ("out", "good", "bad", "cta") else fm
            d.text((x, y), text, font=f, fill=colors[style] + (255,))
            x += f.getlength(text)
        y += lh
    g = np.asarray(layer.filter(ImageFilter.GaussianBlur(6))).astype(np.float32)
    g[..., 3] *= 0.35
    tile.alpha_composite(Image.fromarray(g.astype(np.uint8)))
    tile.alpha_composite(layer)
    fr = ImageDraw.Draw(tile)  # a short torn fringe on the left edge, the avatar's magenta and cyan
    fr.line([2, 26, 2, ch * 0.42], fill=MAG + (110,), width=2)
    fr.line([5, ch * 0.5, 5, ch - 26], fill=CYA + (90,), width=2)
    corners = Image.new("L", (cw, ch), 0)
    ImageDraw.Draw(corners).rounded_rectangle([0, 0, cw - 1, ch - 1], 16, fill=255)
    tile.putalpha(corners)
    out = Image.new("RGBA", (cw + 2 * margin, ch), (0, 0, 0, 0))
    out.alpha_composite(tile, (margin, 0))
    return out


def paint_projects(days, layout="wide"):
    """All three cards in one picture: side by side, or stacked for phones."""
    tiles = [paint_card(c, layout) for c in projects(days)]
    gap = 26
    if layout == "wide":
        out = Image.new("RGBA", (sum(t.width for t in tiles), tiles[0].height), (0, 0, 0, 0))
        for i, t in enumerate(tiles):
            out.alpha_composite(t, (sum(u.width for u in tiles[:i]), 0))
    else:
        out = Image.new("RGBA", (tiles[0].width, sum(t.height for t in tiles) + gap * 2), (0, 0, 0, 0))
        for i, t in enumerate(tiles):
            out.alpha_composite(t, (0, sum(u.height + gap for u in tiles[:i])))
    return out


def short(n):
    """17890709825264 -> "17.9T", 938 -> "938", 12345 -> "12,345": big numbers fit a tile."""
    for size, word in ((10 ** 12, "T"), (10 ** 9, "B"), (10 ** 6, "M")):
        if n >= size:
            return f"{n / size:.1f}{word}"
    return f"{n:,}"


def plural(n, word):
    return f"{n:,} {word}{'' if n == 1 else 's'}"


def shift_tiles(shift):
    """The night shift report: one tile per number, in order. Each is (key, label, big number, sub line, its style,
    footer). A part with nothing to read is left out, never shown as a made-up zero. refresh.py links each tile to
    its receipt by key."""
    tiles = [("runs", "robot runs", short(shift["runs"]),
              plural(shift["failed"], "failed run") if shift["failed"] else "none failed",
              "bad" if shift["failed"] else "good", "→ every log")]
    merged_sub = (f"{shift['by_robots']} merged by a robot" if shift.get("by_robots")
                  else f"across {plural(shift.get('repos', 0), 'repo')}" if shift["merged"] else "a quiet day")
    tiles.append(("merged", "pull requests merged", short(shift["merged"]), merged_sub, "dim", "→ the list"))
    siege = shift.get("siege")
    if siege is not None:
        if siege["loops"]:
            sub, style = (f"{siege['flagged']} flagged for a look", "bad") if siege["flagged"] else ("0 got through", "good")
            tiles.append(("siege", "tries to break Past Forever", short(siege["loops"]), sub, style, "→ the break-it game"))
        elif siege.get("days") is not None:
            tiles.append(("siege", "Past Forever unbroken", plural(siege["days"], "day"), "no tries today", "dim",
                          "→ the break-it game"))
    hunt = shift.get("hunt")
    if hunt:
        # no percent: the hunt's end (1e14) is only how far the search tables reach, not a proven bound on a(13)
        sub = "term 13 is past this"
        tiles.append(("hunt", "unsolved number hunt", short(hunt["cleared_to"]), sub, "dim", "→ live status"))
    return tiles


SHIFT_KEYS = ("runs", "merged", "siege", "hunt")
SHIFT_COLORS = {"label": (206, 236, 220), "big": (240, 255, 247), "dim": (206, 236, 220), "good": (90, 230, 240),
                "bad": (255, 150, 190), "cta": (90, 230, 240)}


def shift_ground(w, h, seed):
    """The cards' green screen, set well back, with a short torn fringe and rounded corners."""
    ground = grid(w, h, 40) * 0.32 + np.array([5, 18, 13], np.float32) * 0.5
    ground *= (0.94 + 0.12 * noise(w, h, 30, seed))[..., None]
    return Image.fromarray(np.clip(ground, 0, 255).astype(np.uint8)).convert("RGBA")


def wrap(text, f, width):
    """Split text into lines that fit width, at spaces."""
    lines, line = [], ""
    for word in text.split():
        trial = f"{line} {word}".strip()
        if line and f.getlength(trial) > width:
            lines.append(line)
            line = word
        else:
            line = trial
    return lines + [line]


def accent(img, h):
    """One clean bar down the left edge, the avatar's magenta fading into its cyan."""
    bar = Image.new("RGBA", (3, h - 40), (0, 0, 0, 0))
    for y in range(h - 40):
        t = y / max(1, h - 41)
        col = tuple(int(MAG[i] * (1 - t) + CYA[i] * t) for i in range(3))
        for x in range(3):
            bar.putpixel((x, y), col + (230,))
    img.alpha_composite(bar, (3, 20))


def paint_shift_tile(tile, layout="wide", seed=0):
    """One shift tile. Wide: four sit side by side at width 25%. Phone: a bigger-type tile, two side by side at
    width 50%, so four make a 2x2 block that reads at phone size. Side margins are built in."""
    key, label, big, sub, style, foot = tile
    wide = layout == "wide"
    margin = 10 if wide else 9
    w = 420
    c = SHIFT_COLORS
    # README shows a wide tile at 25% of an ~830 px column (0.47 of its 440 px) and a phone tile at 50% of ~358 px
    # (0.41), so 27 px wide and 30 px phone type is 12 px or more on screen. CH 12-11: no one should squint.
    pad = 22 if wide else 20
    fl = font("Medium", 27 if wide else 30)
    if wide:
        labels = [label]
    else:
        labels = wrap(label, fl, w - 2 * pad)
    fs = 27 if wide else 30
    fb = font("Bold", 76 if wide else 96)
    while fb.getlength(big) > w - 2 * pad:
        fb = font("Bold", fb.size - 2)
    lab_h = int(fl.size * 1.25) * 2  # room for two label lines on phones, so every tile is the same size
    big_y = pad + (fl.size + 12 if wide else lab_h + 4)
    sub_y = big_y + (106 if wide else 128)
    line_y = sub_y + int(fs * 1.9)
    foot_y = line_y + 14
    h = foot_y + int(fs * 1.25) + pad
    tile_img = shift_ground(w, h, 900 + seed)
    layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    top = pad + (2 - len(labels)) * int(fl.size * 1.25) if not wide else pad  # a short label sits on the number
    for i, text in enumerate(labels):
        d.text((pad, top + i * int(fl.size * 1.25)), text, font=fl, fill=c["label"] + (255,))
    d.text((pad - 3, big_y), big, font=fb, fill=c["big"] + (255,))
    d.text((pad, sub_y), sub, font=font("Medium", fs), fill=c[style] + (255,))
    d.line([pad, line_y, w - pad, line_y], fill=MINT + (60,), width=2)
    d.text((pad, foot_y), foot, font=font("Medium", fs), fill=c["cta"] + (255,))
    tile_img.alpha_composite(layer)  # no glow here: at tile size a halo washes thin letters into the ground
    accent(tile_img, h)
    corners = Image.new("L", (w, h), 0)
    ImageDraw.Draw(corners).rounded_rectangle([0, 0, w - 1, h - 1], 16, fill=255)
    tile_img.putalpha(corners)
    out = Image.new("RGBA", (w + 2 * margin, h + (0 if wide else 18)), (0, 0, 0, 0))
    out.alpha_composite(tile_img, (margin, 0))
    return out


def numbers(data):
    return data["merged"], (data.get("pf") or {}).get("days"), data["oeis_terms"]


def main():
    data = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    out = Path(sys.argv[2])
    out.mkdir(parents=True, exist_ok=True)
    paint(*numbers(data), "wide").save(out / "sun.png", optimize=True)
    paint(*numbers(data), "phone").save(out / "sun-phone.png", optimize=True)
    days = numbers(data)[1]
    for c in projects(days):
        paint_card(c, "wide").save(out / f"card-{c[0]}.png", optimize=True)
    paint_projects(days, "phone").save(out / "cards-phone.png", optimize=True)
    Image.new("RGBA", (1600, 1), (0, 0, 0, 0)).save(out / "blank.png", optimize=True)
    for key in SHIFT_KEYS:  # every name exists, so the wall branch always has the full set
        Image.new("RGBA", (1600, 1), (0, 0, 0, 0)).save(out / f"shift-{key}.png", optimize=True)
        Image.new("RGBA", (1600, 1), (0, 0, 0, 0)).save(out / f"shift-{key}-phone.png", optimize=True)
    if data.get("shift"):
        for i, t in enumerate(shift_tiles(data["shift"])):
            paint_shift_tile(t, "wide", i).save(out / f"shift-{t[0]}.png", optimize=True)
            paint_shift_tile(t, "phone", i).save(out / f"shift-{t[0]}-phone.png", optimize=True)
    print("painted", numbers(data))


if __name__ == "__main__":
    main()
