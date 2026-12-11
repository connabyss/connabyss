"""The profile's robot chart: how busy each project's robots were over the last 24 hours, in the profile picture's
look (the Black Sun green grid, mint glow, magenta and cyan edges).

One row per project. The line is how many automated runs (GitHub Actions) started in each 15 minutes, a pink dot is
a failure (failures close together make one bigger dot, so dots never pile up), and a gold diamond is a pull request
someone else got merged. Time reads "24 h ago" to "now", so it means the same in every time zone. GitHub hands over
at most 1,000 runs per list; live.py splits busy days to read them all, and a row that still stops at exactly
1,000 starts where its data starts and says "1,000+ runs".

draw(live, genome, lineage, phone=False) -> (picture, []) . paint.py calls it on every repaint. The genome no longer
bends the line (CH 12-11 picked a plain, readable chart); it's still passed in so paint.py doesn't change.
"""
import math
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ET = ZoneInfo("America/New_York")
FONTS = Path(__file__).resolve().parent.parent / "sun" / "fonts"
# README shows pen.png about 830 px wide on a PC and pen-phone.png 358 px wide on a phone
SIZES = {"pen.png": (1680, 1080), "pen-phone.png": (1000, 1840)}
SHOWN = {"pen.png": 830, "pen-phone.png": 358}
SS = 2  # drawn at twice the size, then scaled down, for clean lines

# the profile picture's palette (sun/paint.py)
BASE = (12, 44, 31)
GRID = (62, 124, 100)
MINT = (196, 238, 214)
WHITE = (230, 255, 241)
DIM = (190, 228, 208)
MAG = (222, 40, 120)
CYA = (40, 214, 226)
PINK = (255, 111, 163)
GOLD = (242, 184, 75)
LANES = ["Past Forever", "Bite", "Trawl", "Profile & site"]
GIFT_LANE = {"past-forever": 0, "bite": 1, "trawl": 2}
CAP = 1000  # GitHub's list of a repo's runs stops at the newest 1,000


def when(s):
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def font(px, bold=False):
    return ImageFont.truetype(str(FONTS / ("JetBrainsMono-Bold.ttf" if bold else "JetBrainsMono-Medium.ttf")), int(px))


def gifts_in(lineage, start, end):
    """Merged pull requests from other people inside the window (lineage.json "gift" events)."""
    out = []
    for e in lineage or []:
        if e.get("event") != "gift" or not e.get("url") or not e.get("at"):
            continue
        try:
            t = when(str(e["at"]))
        except ValueError:
            continue
        if t.tzinfo is None:
            t = t.replace(tzinfo=ET)
        if start <= t <= end:
            parts = e["url"].rstrip("/").split("/")
            out.append({"t": t, "who": e.get("who") or "someone", "repo": parts[-3] if len(parts) >= 3 else ""})
    return out


def group_fails(xs, gap):
    """Failures closer than gap (in px) become one dot: [(x, how many)]."""
    groups = []
    for x in sorted(xs):
        if groups and x - groups[-1][-1] < gap:
            groups[-1].append(x)
        else:
            groups.append([x])
    return [(sum(g) / len(g), len(g)) for g in groups]


def spread(xs, gap):
    """Diamonds at least gap apart: a later one is nudged right, never on top of the one before."""
    out, last = [], -1e9
    for x in sorted(xs):
        x = max(x, last + gap)
        out.append(x)
        last = x
    return out


def draw(live, genome=None, lineage=(), phone=False):
    name = "pen-phone.png" if phone else "pen.png"
    W, H = SIZES[name]
    S = SS
    u = W * S / (380 if phone else 900)  # layout below is in the mockup's units (380 or 900 wide)

    def px(v):
        return v * u

    start, end = when(live["from"]), when(live["at"])
    span = max(1.0, (end - start).total_seconds())
    repos = live.get("repos") or []

    def lane_of(r):  # by the run's repo, so the rows are always the same four
        repo = repos[r[4]] if isinstance(r[4], int) and r[4] < len(repos) else ""
        return GIFT_LANE.get(repo.split("/")[-1], len(LANES) - 1)
    runs = [(lane_of(r), float(r[1]), r[3]) for r in live.get("runs", [])]

    # smallest type is 12 px where the README shows it (CH 12-11: no one should have to squint)
    shown = SHOWN[name] / W  # one picture px -> README px
    small = max(px(13), 15 / shown * S)  # 15: the gate reads a lowercase word ("runs") by its x-height
    f_small, f_mid = font(small), font(max(px(15 if phone else 16), small * 1.15))
    f_title = font(px(19 if phone else 22), bold=not phone)  # bold strokes at phone size read as a smudge to OCR

    W2, H2 = W * S, H * S
    pad = px(28)
    if phone:
        x0, x1, top, lh = pad, W2 - pad, px(92), px(118)
    else:
        x0, x1, top, lh = px(172), W2 - px(130), px(96), px(100)
    N = 64 if phone else 96

    def X(t):
        return x0 + (x1 - x0) * min(max(t, 0), span) / span

    im = Image.new("RGB", (W2, H2), BASE)
    d = ImageDraw.Draw(im)
    step = px(24)
    g = tuple(int(BASE[k] + (GRID[k] - BASE[k]) * 0.22) for k in range(3))
    for k in range(int(W2 / step) + 1):
        d.line([(k * step, 0), (k * step, H2)], fill=g, width=max(1, S))
    for k in range(int(H2 / step) + 1):
        d.line([(0, k * step), (W2, k * step)], fill=g, width=max(1, S))

    d.text((pad, px(22)), "My robots, last 24 hours", font=f_title, fill=WHITE)
    d.text((pad, px(22) + px(19 if phone else 22) * 1.35), "Automated jobs that run my projects" if phone
           else "Small automated jobs (GitHub Actions) that keep each project running", font=f_small, fill=DIM)
    if not phone:
        tot = f"{len(runs):,} runs · "
        bad = f"{sum(1 for r in runs if r[2] == 'f')} failed"
        w = d.textlength(tot + bad, font=f_mid)
        d.text((W2 - pad - w, px(26)), tot, font=f_mid, fill=DIM)
        d.text((W2 - pad - w + d.textlength(tot, font=f_mid), px(26)), bad, font=f_mid, fill=PINK)

    glow = Image.new("RGB", (W2, H2), (0, 0, 0))
    gd = ImageDraw.Draw(glow)
    fill = Image.new("L", (W2, H2), 0)
    fd = ImageDraw.Draw(fill)
    bins = [[0] * N for _ in LANES]
    for li, t, _ in runs:
        bins[li][min(N - 1, int(t / span * N))] += 1
    peak = max([max(b) for b in bins] + [1])
    gifts = gifts_in(lineage, start, end)
    later = []  # dots and diamonds go on top of the glow
    for li, lane in enumerate(LANES):
        base = top + lh * li + lh - px(24)
        amp = lh - px(72 if phone else 46)  # a phone stacks the name over its counts
        mine = [r for r in runs if r[0] == li]
        fails = [r[1] for r in mine if r[2] == "f"]
        more = "+" if len(mine) == CAP else ""  # exactly 1,000: GitHub cut the list off (live.py now splits busy days, so rare)
        count = f"{len(mine):,}{more} runs"
        if phone:
            ly = base - amp - px(50)
            d.text((pad, ly), lane, font=f_mid, fill=WHITE)
            x = pad
            for t, c in [(count, DIM)] + ([(" · ", DIM), (f"{len(fails)} failed", PINK)] if fails else []):
                d.text((x, ly + px(24)), t, font=f_small, fill=c)
                x += d.textlength(t, font=f_small)
            base += px(8)
        else:
            cy = base - amp / 2
            d.text((pad, cy - px(10)), lane, font=f_mid, fill=WHITE)
            d.text((x1 + px(18), cy - px(28)), f"{len(mine):,}{more}", font=f_mid, fill=MINT)
            d.text((x1 + px(18), cy - px(7)), "runs", font=f_mid, fill=DIM)
            if fails:
                d.text((x1 + px(18), cy + px(14)), f"{len(fails)} failed", font=f_small, fill=PINK)
        d.line([(x0, base), (x1, base)], fill=tuple(int(BASE[k] + (GRID[k] - BASE[k]) * .6) for k in range(3)),
               width=S)
        b = bins[li]
        pts = [(x0 + (x1 - x0) * (k + .5) / N,
                base - amp * math.sqrt(((b[k - 1] if k else b[0]) + 2 * b[k] + b[min(N - 1, k + 1)]) / 4 / peak))
               for k in range(N)]
        if len(mine) == CAP:  # before GitHub's oldest run we don't know: start the line where the data starts
            first = min(r[1] for r in mine)
            pts = pts[min(N - 1, int(first / span * N)):]
        fd.polygon(pts + [(pts[-1][0], base), (pts[0][0], base)], fill=46)
        for off, col in ((-1.5, MAG), (1.5, CYA)):  # the cat's chromatic edge
            gd.line([(x + px(off), y) for x, y in pts], fill=tuple(int(c * .45) for c in col), width=int(px(1.2)))
        gd.line(pts, fill=MINT, width=int(px(1.8)), joint="curve")

        for x, n in group_fails([X(t) for t in fails], px(14)):
            y = min(pts, key=lambda p, x=x: abs(p[0] - x))[1]  # on the line, where it failed
            later.append(("dot", x, y, px(3.4 + 1.3 * min(n - 1, 4))))
        for x in spread([X((gf["t"] - start).total_seconds()) for gf in gifts
                         if GIFT_LANE.get(gf["repo"], len(LANES) - 1) == li], px(13)):
            later.append(("gem", x, base, px(6)))

    # the soft fill under each line, fading down
    shade = Image.new("RGB", (W2, H2), MINT)
    im = Image.composite(shade, im, fill.filter(ImageFilter.GaussianBlur(px(1))))
    halo = glow.filter(ImageFilter.GaussianBlur(px(2.2)))
    im = Image.fromarray(np.clip(np.asarray(im, float) + np.asarray(halo, float) * .9
                                 + np.asarray(glow, float) * .8, 0, 255).astype(np.uint8))
    d = ImageDraw.Draw(im)
    for kind, x, y, r in later:
        if kind == "dot":
            d.ellipse([x - r - px(2), y - r - px(2), x + r + px(2), y + r + px(2)],
                      fill=tuple(int(BASE[k] * .4 + MAG[k] * .6) for k in range(3)))
            d.ellipse([x - r, y - r, x + r, y + r], fill=PINK)
        else:
            d.polygon([(x, y - r), (x + px(5), y), (x, y + r), (x - px(5), y)], fill=GOLD)

    ay = top + lh * len(LANES) + px(18 if phone else 10)
    for lab, t in (("24 h ago", 0), ("12 h ago", span / 2), ("Now", span)):  # "Now": OCR reads a capital clearly
        w = d.textlength(lab, font=f_small)
        x = X(t) - (0 if t == 0 else w if t == span else w / 2)
        d.text((x, ay - small), lab, font=f_small, fill=DIM)

    # the key, right under the chart it explains; it wraps rather than run off the edge
    ky = ay + px(30 if phone else 28)
    x = x0 if not phone else pad
    for kind, label in (("line", "how busy"), ("dot", "failed (bigger = more)"),
                        ("gem", "other people's work merged" if phone else "someone else's pull request merged")):
        need = px(30) + d.textlength(label, font=f_small)
        if x > (x0 if not phone else pad) and x + need > W2 - pad:
            x, ky = (x0 if not phone else pad), ky + px(26)
        cy = ky - small * 0.35
        if kind == "line":
            d.line([(x + px(12 * k / 8), cy - px(5) * math.sin(math.pi * k / 4)) for k in range(17)], fill=MINT,
                   width=int(px(2)), joint="curve")
        elif kind == "dot":
            d.ellipse([x + px(2), cy - px(4), x + px(10), cy + px(4)], fill=PINK)
        else:
            d.polygon([(x + px(6), cy - px(6)), (x + px(11), cy), (x + px(6), cy + px(6)), (x + px(1), cy)], fill=GOLD)
        d.text((x + px(30), ky - small), label, font=f_small, fill=MINT)
        x += need + px(22)

    # rounded corners see-through, for GitHub's light theme
    mask = Image.new("L", (W2, H2), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, W2 - 1, H2 - 1], radius=px(14), fill=255)
    im = im.convert("RGBA")
    im.putalpha(mask)
    return im.resize((W, H), Image.LANCZOS), []
