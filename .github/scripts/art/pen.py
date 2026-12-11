"""The chart recorder: the profile picture a stranger can read in ten seconds.

One pen per project, the last 24 hours from left to right (US Eastern clock), and every real run in live.json kicks
the pen once: a longer run swings it harder and rings longer. A failed run turns the pen pink and gets a tag with
its name. A pull request someone else merged gets a gold flag with their name: it is also a permanent gene in the
genome (dna.py), and the genome sets the line's slow drift, so the hand that draws the chart is the one that
failures mutate and gifts grow. Nothing is decoration: every spike, tag and flag is a real event.

draw(live, genome, lineage, phone=False) -> (picture, tag boxes). paint.py calls it on every repaint.
"""
import math
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ET = ZoneInfo("America/New_York")
FONTS = Path(__file__).resolve().parent.parent / "sun" / "fonts"
SIZES = {"pen.png": (1680, 960), "pen-phone.png": (1000, 1880)}
SS = 2  # drawn at twice the size, then scaled down, for clean lines

BASE = (4, 15, 11)          # the Black Sun's green-black
GRID = (22, 44, 36)
FINE = (14, 30, 24)
INK = (196, 236, 216)
DIM = (168, 202, 186)
PINK = (240, 104, 160)
CYAN = (88, 214, 226)
GOLD = (236, 204, 132)
PINK_TEXT = (250, 140, 186)
CYAN_TEXT = (128, 228, 238)
RIM = (48, 72, 62)          # the panel's edge
LANES = ["Past Forever", "Bite", "Trawl", "Profile & site"]
GIFT_LANE = {"past-forever": 0, "bite": 1, "trawl": 2}
MAX_ROWS = {False: 3, True: 4}  # tag rows a lane has room for (desktop, phone); the rest are counted, never stacked


def when(s):
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def font(px, bold=False):
    return ImageFont.truetype(str(FONTS / ("JetBrainsMono-Bold.ttf" if bold else "JetBrainsMono-Medium.ttf")), int(px))


def fail_label(parts, short=False):
    """One failing robot: "Copy Desk failed ×5". Several close together: "failed: Copy Desk ×5, Welcome keeper ×4".
    short (the phone, where 12 px type leaves no room for the word): "Copy Desk ×5, Welcome keeper ×4"; the pink ✕
    beside it and the key's "pink ✕ = failed" say it failed."""
    if short:
        return ", ".join(parts)
    if len(parts) == 1:
        nm, _, n = parts[0].partition(" ×")
        return f"{nm} failed" + (f" ×{n}" if n else "")
    return "failed: " + ", ".join(parts)


def nice_name(name):
    """A workflow's name as people say it. A run named after its file means the file itself didn't load."""
    if name.startswith(".github/workflows/"):
        name = name.split("/")[-1].rsplit(".", 1)[0].replace("-", " ").replace("_", " ").title()
    return name[:1].upper() + name[1:]


def clock(t):
    if t.hour == 0:
        return "midnight"
    if t.hour == 12:
        return "noon"
    return f"{t.hour % 12} {'AM' if t.hour < 12 else 'PM'}"


def gifts_in(lineage, start, end):
    """Merged pull requests from other people inside the window, newest gene each (lineage.json events)."""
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
            out.append({"t": t, "who": e.get("who") or "someone", "repo": parts[-3] if len(parts) >= 3 else "",
                        "num": parts[-1]})
    return out


def place(tags, headers, rows, th, x_lo, x_hi, gap, taken=(), mark=0, order=False):
    """Give every tag a spot in its lane's rows: right of its mark, else left of it, else the next row down. A tag
    takes its text AND its marker; its stalk runs from its row down through every row below to the pen, so no tag
    may sit on another's stalk, and a tag's own stalk may not cross a tag already placed lower. Nothing touches;
    a tag with no room left is dropped and counted instead.
    tags: dicts with x, lane, w. headers: {lane: (x0, x1)} spans of row 0 the header text uses.
    Returns the placed tags (with tx and row) and, per lane, how many didn't fit."""
    spans, stalks = {}, {}  # (lane, row) -> [(a, b)]; lane -> [(x, row)]
    for lane, (a, b) in headers.items():
        spans.setdefault((lane, 0), []).append((a, b))

    def add(t, tx, row):
        a, b = min(tx, t["x"] - mark) if t["x"] is not None else tx, max(tx + t["w"], t["x"] + mark) if t["x"] is not None else tx + t["w"]
        spans.setdefault((t["lane"], row), []).append((a, b))
        if t["x"] is not None:
            stalks.setdefault(t["lane"], []).append((t["x"], row))

    for p in taken:
        add(p, p["tx"], p["row"])
    placed, dropped = [], {}
    for t in tags if order else sorted(tags, key=lambda t: (t["lane"], t.get("rank", 0), t["x"] if t["x"] is not None else 1e9)):
        best = None
        for row in range(rows):
            spots = ((t["x"] + mark + gap, t["x"] - mark - gap - t["w"]) if t["x"] is not None  # "+N more": the far right
                     else [x_hi - t["w"] - k * gap for k in range(int((x_hi - x_lo - t["w"]) / gap) + 1)])  # or nearer
            for tx in spots:
                if tx < x_lo or tx + t["w"] > x_hi:
                    continue
                a = min(tx, t["x"] - mark) if t["x"] is not None else tx
                b = max(tx + t["w"], t["x"] + mark) if t["x"] is not None else tx + t["w"]
                free = all(a > q + gap or b < p - gap for p, q in spans.get((t["lane"], row), []))
                # a stalk from a tag above may pass this tag's own marker when the two marks sit at one spot (two
                # PRs merged minutes apart): the line runs through the dot, never through the words
                clear = all(not (a - gap <= sx <= b + gap) or (t["x"] is not None and abs(sx - t["x"]) <= 2 * mark
                                                               and not (tx - gap <= sx <= tx + t["w"] + gap))
                            for sx, sr in stalks.get(t["lane"], []) if sr < row)
                below = t["x"] is None or all(not (p - gap <= t["x"] <= q + gap)
                                              for r in range(row + 1, rows) for p, q in spans.get((t["lane"], r), []))
                if free and clear and below:
                    best = (row, tx)
                    break
            if best:
                break
        if best is None:
            dropped[t["lane"]] = dropped.get(t["lane"], 0) + t.get("n", 1)
            continue
        row, tx = best
        add(t, tx, row)
        placed.append(dict(t, tx=tx, row=row))
    return placed, dropped


def place_best(tags, *args, **kw):
    """Lane by lane, try a few orders and keep the one that leaves out the fewest tags (a stranger's credit counts
    100 times), so one crowded lane never costs another its labels."""
    x = lambda t: t["x"] if t["x"] is not None else 1e9
    keys = (lambda t: (t.get("rank", 0), x(t)), lambda t: (t.get("rank", 0), -x(t)), lambda t: -x(t), lambda t: x(t))
    placed, dropped = [], {}
    for lane in sorted({t["lane"] for t in tags}):
        for way in ("u", "m"):  # failures one tag each, or close ones sharing a tag
            mine = [t for t in tags if t["lane"] == lane and t.get("way", way) == way]
            best = None
            for k in keys:
                p, dr = place(sorted(mine, key=k), *args, order=True, **kw)
                got = {q["text"] for q in p}
                cost = sum(100 if t.get("rank", 0) == 0 else 10 * t.get("n", 1) for t in mine if t["text"] not in got)
                cost += max((q["row"] for q in p), default=0)  # then the fewest rows: a busy stretch is one line
                if best is None or cost < best[0]:
                    best = (cost, p, dr)
            if way == "u" or best[0] <= kept[0]:  # sharing wins a tie: fewer, calmer labels
                kept = best
        placed += kept[1]
        dropped.update(kept[2])
    return placed, dropped


def wrap_parts(parts, width, measure):
    """Colored text [(text, color)] broken at spaces into rows no wider than width. A " · " separator never starts
    or ends a row."""
    import re
    toks = [(t, c) for text, c in parts for t in re.findall(r"\s*\S+|\s+$", text)]
    rows, cur, w = [], [], 0
    for t, c in toks:
        if cur and w + measure(t) > width:
            rows.append(cur)
            cur, w = [], 0
        if not cur:
            t = t.lstrip()
            if t == "·" or not t:
                continue
        cur.append((t, c))
        w += measure(t)
    if cur:
        rows.append(cur)
    out = []
    for row in rows:
        while row and row[-1][0].strip() in ("·", ""):
            row.pop()
        merged = []
        for t, c in row:  # one run of text per color, so a phrase is drawn (and read back) whole
            if merged and merged[-1][1] == c:
                merged[-1] = (merged[-1][0] + t, c)
            else:
                merged.append((t, c))
        if merged:
            out.append(merged)
    return out


def draw(live, genome=None, lineage=(), phone=False):
    """The chart recorder picture, and the boxes its tags landed in, for the tests: (x0, y0, x1, y1, text, stalk),
    stalk = (x, top, bottom) of the line from its marker down to the pen, or None for "+N more"."""
    genome = genome or {}
    W, H = SIZES["pen-phone.png" if phone else "pen.png"]
    S = SS
    W2, H2 = W * S, H * S
    start, end = when(live["from"]), when(live["at"])
    span = max(1.0, (end - start).total_seconds())
    names = live.get("names") or []
    nl = len(LANES)
    lanes = LANES
    repos = live.get("repos") or []

    def lane_of(r):  # by the run's repo, so the lanes are always the same four
        repo = repos[r[4]] if isinstance(r[4], int) and r[4] < len(repos) else ""
        return GIFT_LANE.get(repo.split("/")[-1], nl - 1)
    runs = [[lane_of(r)] + list(r[1:]) for r in live.get("runs", [])]

    padL = (40 if phone else 320) * S
    padR = (40 if phone else 72) * S
    top = (150 if phone else 100) * S
    bottom = (400 if phone else 210) * S
    laneH = (H2 - top - bottom) / nl
    x0, x1 = padL, W2 - padR
    mid_at = 0.75 if phone else 0.74  # below the tag rows (4 on a phone, 3 on a PC)
    amp_max = laneH * (0.26 if phone else 0.30)

    def X(off):
        return x0 + (x1 - x0) * min(max(off, 0), span) / span

    def mid(li):
        return top + laneH * li + laneH * mid_at

    # README shows pen.png 830 px wide (0.49) and pen-phone.png 358 px wide (0.36): 25 px here is 12 px on a PC
    # and 34 px is 12 px on a phone (36 here: OCR reads 34 as 8.9 px, a hair under the gate's 9). CH 12-11: no one should have to squint.
    hour_font = font((36 if phone else 25) * S)
    lane_font = font((38 if phone else 28) * S, bold=True)
    sub_font = font((36 if phone else 25) * S)
    tag_font = font((36 if phone else 25) * S)
    head_font = font((42 if phone else 32) * S, bold=True)
    key_font = font((36 if phone else 25) * S)

    # chart paper: a fine line every 15 minutes, every lane split in four, a heavy line every 3 hours
    im = Image.new("RGB", (W2, H2), BASE)
    d = ImageDraw.Draw(im)
    for q in range(97):
        x = x0 + (x1 - x0) * q / 96
        d.line([(x, top - 6 * S), (x, H2 - bottom + 6 * S)], fill=FINE, width=1)
    for i in range(nl * 4 + 1):
        y = top + laneH * i / 4
        d.line([(x0, y), (x1, y)], fill=FINE, width=1)
    # time runs back from "now" (the right edge), in hours: the same for everyone, wherever they read it
    for h in range(1, 24):
        x = X(span - h * 3600)
        heavy = h % 3 == 0
        d.line([(x, top - 6 * S), (x, H2 - bottom + 6 * S)], fill=GRID if heavy else FINE, width=S if heavy else 1)
    for h in range(0, 25, 6):
        if phone and h == 18:  # at 12 px "24 h ago" reaches it on a phone: leave the gap, the grid still marks it
            continue
        lab = "Now" if h == 0 else (f"{h} h ago" if h == 24 else f"{h} h")
        x = X(span - h * 3600)
        tw = d.textlength(lab, font=hour_font)
        d.text((min(max(x0, x - tw / 2), x1 - tw), H2 - bottom + 14 * S), lab, font=hour_font,
               fill=CYAN_TEXT if h == 0 else DIM)
    for i in range(nl + 1):
        d.line([(x0, top + laneH * i), (x1, top + laneH * i)], fill=GRID, width=S)

    # the genome's waves set the line's slow drift, so the hand changes as failures mutate it and gifts grow it
    waves = [(g["params"].get("kx", 1), g["params"].get("phase", 0), g["params"].get("ky", 1), g["params"].get("amp", .3))
             for g in genome.get("genes", []) if g.get("kind") == "wave" and isinstance(g.get("params"), dict)]
    waves = waves or [(1.0, 1.0, 1.0, 0.3)]
    n = int(x1 - x0)
    xs = np.arange(n)
    rng = np.random.default_rng(int(genome.get("seed", 7)) % (2 ** 32))
    ink = Image.new("RGB", (W2, H2), (0, 0, 0))
    di = ImageDraw.Draw(ink)
    pink = Image.new("RGBA", (W2, H2), (0, 0, 0, 0))
    dp = ImageDraw.Draw(pink)
    tags, headers = [], {}
    for li in range(nl):
        rs = [r for r in runs if r[0] == li]
        sig = np.zeros(n)
        fenv = np.zeros(n)
        for r in rs:
            off, dur, state = r[1], max(1, r[2]), r[3]
            c = X(off) - x0
            k = xs - c
            if state == "f":  # the pen jumps hard and rings: a failure is never a small spike
                m = (k >= 0) & (k < 54 * S)
                sig[m] += 1.6 * np.exp(-k[m] / (9 * S)) * np.sin(k[m] * 0.5 / S + 1.57)
                fenv[max(0, int(c) - 2 * S):min(n, int(c) + 46 * S)] = 1
                continue
            a = 0.06 if state == "s" else min(1.0, 0.10 + 0.17 * math.log10(1 + dur))  # skipped runs barely twitch
            length = 2 + 4 * math.log10(1 + dur)  # a longer run rings longer
            m = (k >= 0) & (k < length * 6 * S)
            sig[m] += a * np.exp(-k[m] / (length * S)) * np.sin(
                k[m] * 0.55 / S * (0.8 + 0.4 * rng.random()) + rng.uniform(0, 6.28))
        sig = np.tanh(sig * 0.9)
        wav = np.zeros(n)
        for (a, b, c2, w) in waves[:6]:
            wav += w * np.sin(xs / max(n, 1) * (abs(a) + 1) * 3.0 + b + li * c2)
        wav = wav / (np.abs(wav).max() + 1e-9) * laneH * 0.05
        jitter = np.convolve(rng.normal(0, 1, n), np.ones(15) / 15, mode="same") * S * 0.5
        ys = mid(li) - sig * amp_max * np.where(fenv > 0, 1.2, 1.0) + wav + jitter

        def strokes(mask):
            out, seg = [], []
            for xi in np.flatnonzero(np.diff(np.concatenate([[0], mask.astype(int), [0]])) != 0).reshape(-1, 2):
                a, b = xi
                if b - a > 1:
                    out.append(list(zip((x0 + xs[a:b]).tolist(), ys[a:b].tolist())))
            return out
        white = fenv == 0
        white[1:] |= (fenv[:-1] > 0) & (fenv[1:] == 0)
        for seg in strokes(white):
            di.line(seg, fill=INK, width=int(1.25 * S), joint="curve")
        red = fenv > 0
        red[:-1] |= red[1:]
        for seg in strokes(red):
            dp.line(seg, fill=PINK + (255,), width=int(2.0 * S), joint="curve")

        # the lane's header: its name, runs and failures
        nf = sum(1 for r in rs if r[3] == "f")
        ly = top + laneH * li + 10 * S
        if phone:
            d.text((x0, ly), lanes[li], font=lane_font, fill=INK)
            x = x0 + d.textlength(lanes[li] + "  ", font=lane_font)
            d.text((x, ly + 5 * S), f"{len(rs):,} runs" if rs else "quiet: 0 runs", font=sub_font, fill=DIM)
            x += d.textlength((f"{len(rs):,} runs" if rs else "quiet: 0 runs") + " · ", font=sub_font)
            if nf:
                d.text((x, ly + 5 * S), f"{nf} failed", font=sub_font, fill=PINK_TEXT)
                x += d.textlength(f"{nf} failed", font=sub_font)
            headers[li] = (x0, x)
        else:
            d.text((40 * S, mid(li) - 34 * S), lanes[li], font=lane_font, fill=INK)
            d.text((40 * S, mid(li) + 2 * S), f"{len(rs):,} runs" if rs else "quiet: 0 runs", font=sub_font, fill=DIM)
            if nf:
                d.text((40 * S, mid(li) + 28 * S), f"{nf} failed", font=sub_font, fill=PINK_TEXT)

        # tags: one per failing workflow (repeats counted), at its first failure
        groups = {}
        for r in rs:
            if r[3] == "f":
                nm = names[r[6]] if isinstance(r[6], int) and r[6] < len(names) else str(r[6])
                groups.setdefault(nice_name(nm), []).append(r[1])
        # failures close enough that their tags would stack share ONE tag ("failed: Copy Desk ×5, Welcome keeper
        # ×4"), so a busy stretch reads as one line instead of a pile; failures far apart keep their own tag
        parts = sorted(((X(min(offs)), nm + (f" ×{len(offs)}" if len(offs) > 1 else "")) for nm, offs in groups.items()))
        bunch = []
        for x, part in parts:
            if bunch and x - bunch[-1][0] < d.textlength(fail_label(bunch[-1][1], phone), font=tag_font) + 40 * S:
                bunch[-1][1].append(part)
            else:
                bunch.append((x, [part]))
        for x, ps in bunch:  # the lane is placed both ways, and keeps whichever names every robot in fewer rows
            tags.append({"x": x, "lane": li, "text": fail_label(ps, phone), "col": PINK, "rank": 1, "n": len(ps), "way": "m"})
        for x, part in parts:
            tags.append({"x": x, "lane": li, "text": fail_label([part], phone), "col": PINK, "rank": 1, "n": 1, "way": "u"})

    # gold flags: someone else's merged pull request, now a permanent gene
    owner = "" if phone else "'s"  # "200msEthan PR 164" on the phone: two credits fit side by side at 12 px
    near = []  # gifts merged within an hour of each other in one lane share one flag, so the credits never pile up
    for g in sorted(gifts_in(lineage, start, end), key=lambda g: g["t"]):
        li = min(GIFT_LANE.get(g["repo"], nl - 1), nl - 1)
        if near and near[-1]["lane"] == li and (g["t"] - near[-1]["last"]).total_seconds() < 3600:
            near[-1]["who"].append(f"{g['who']}{owner} PR {g['num']}")
            near[-1]["last"] = g["t"]
        else:
            near.append({"lane": li, "t": g["t"], "last": g["t"], "who": [f"{g['who']}{owner} PR {g['num']}"]})
    if phone:  # names that don't fit side by side at 12 px get a flag each (two long logins are wider than a phone)
        roomy = (W2 - padR + 20 * S - padL) * 0.9
        split = []
        for n_ in near:
            if len(n_["who"]) > 1 and d.textlength(", ".join(n_["who"]), font=tag_font) > roomy:
                split += [dict(n_, who=[w]) for w in n_["who"]]
            else:
                split.append(n_)
        near = split
    for n_ in near:
        lab = ", ".join(n_["who"]) if phone else ("+ gene: " if len(n_["who"]) == 1 else "+ genes: ") + ", ".join(n_["who"])
        tags.append({"x": X((n_["t"] - start).total_seconds()), "lane": n_["lane"], "text": lab, "col": GOLD,
                     "rank": 0})  # a stranger's credit is placed first, so it is never the one left out
    for t in tags:
        t["w"] = d.textlength(t["text"], font=tag_font)

    # ink, with a faint phosphor glow, on paper with a little grain
    ink = ink.filter(ImageFilter.GaussianBlur(0.6 * S))
    glow = ink.filter(ImageFilter.GaussianBlur(5 * S))
    a = np.asarray(im, np.float32) + np.asarray(glow, np.float32) * 0.35 + np.asarray(ink, np.float32)
    grain = np.random.default_rng(3).normal(0, 3.0, (H2 // 2 + 1, W2 // 2 + 1))
    a += np.kron(grain, np.ones((2, 2)))[:H2, :W2, None]
    im = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8)).convert("RGBA")
    halo = Image.new("RGBA", (W2, H2), BASE + (0,))
    ha = np.asarray(pink.split()[3].filter(ImageFilter.MaxFilter(7)).filter(ImageFilter.GaussianBlur(2 * S)))
    halo.putalpha(Image.fromarray((ha * 0.9).astype(np.uint8)))
    im = Image.alpha_composite(im, halo)
    soft = pink.filter(ImageFilter.GaussianBlur(4 * S))
    soft.putalpha(Image.fromarray((np.asarray(soft.split()[3], np.float32) * 0.6).astype(np.uint8)))
    im = Image.alpha_composite(im, soft)
    im = Image.alpha_composite(im, pink.filter(ImageFilter.GaussianBlur(0.5 * S))).convert("RGB")
    d = ImageDraw.Draw(im)

    # tags, placed so none overlap; a lane with more than fits says how many more
    th = (38 if phone else 34) * S
    row0 = 54 * S if phone else laneH * 0.05  # phone: the rows start under the lane's header
    heads = {}
    x_hi = x1 + (20 if phone else 40) * S  # tags may run into the margin past "now": the rows sit above the pens
    placed, dropped = place_best(tags, heads, MAX_ROWS[phone], th, x0, x_hi, 10 * S, mark=6 * S)
    for li, k in dropped.items():  # "+N more" takes a free spot at the right end, or the last tag's place
        while True:
            lab = f"+{k} more"
            more = {"x": None, "lane": li, "text": lab, "col": DIM, "w": d.textlength(lab, font=tag_font)}
            more["x"] = None
            spot, _ = place([more], {}, MAX_ROWS[phone], th, x0, x_hi, 10 * S, taken=placed, mark=6 * S)
            fails = [p for p in placed if p["lane"] == li and p.get("rank", 0) != 0]  # a credit is never given up
            if spot or not fails:
                break
            placed.remove(max(fails, key=lambda p: (p["row"], p["tx"])))
            k += 1
        placed.extend(spot)
    # plates first, see-through enough that a pen running behind a label still shows
    plates = Image.new("RGBA", im.size, (0, 0, 0, 0))
    dpl = ImageDraw.Draw(plates)
    for p in placed:
        ty = top + laneH * p["lane"] + row0 + p["row"] * th
        dpl.rounded_rectangle([p["tx"] - 4 * S, ty - S, p["tx"] + p["w"] + 4 * S, ty + th - 3 * S], radius=3 * S,
                              fill=BASE + (205,))
    im = Image.alpha_composite(im.convert("RGBA"), plates).convert("RGB")
    d = ImageDraw.Draw(im)
    boxes = []
    for p in placed:
        ty = top + laneH * p["lane"] + row0 + p["row"] * th
        if p["x"] is not None:
            d.line([(p["x"], ty + th / 2), (p["x"], mid(p["lane"]))], fill=tuple(int(v * 0.55) for v in p["col"]),
                   width=S)
            cx, cy, r = p["x"], ty + th / 2, 5 * S
            if p["col"] == PINK:  # a cross for a failure, so it never rests on colour alone
                d.line([(cx - r, cy - r), (cx + r, cy + r)], fill=PINK, width=int(1.5 * S))
                d.line([(cx - r, cy + r), (cx + r, cy - r)], fill=PINK, width=int(1.5 * S))
            else:  # a diamond for a gift
                d.polygon([(cx, cy - r), (cx + r, cy), (cx, cy + r), (cx - r, cy)], fill=p["col"])
        d.text((p["tx"], ty), p["text"], font=tag_font, fill=PINK_TEXT if p["col"] == PINK else p["col"])
        boxes.append((p["tx"] / S, ty / S, (p["tx"] + p["w"]) / S, (ty + th - 2 * S) / S, p["text"],
                      None if p["x"] is None else (p["x"] / S, (ty + th / 2) / S, mid(p["lane"]) / S)))

    # the pens, at "now" on the right edge
    for li in range(nl):
        y = mid(li)
        d.polygon([(x1 + 4 * S, y), (x1 + 16 * S, y - 6 * S), (x1 + 16 * S, y + 6 * S)], fill=CYAN)

    # title, key and counts: the key sits right under the chart it explains
    if phone:
        d.text((x0, 34 * S), "My robots' last 24 hours", font=head_font, fill=INK)
        d.text((x0, 86 * S), "one pen per project · newest on the right", font=key_font, fill=DIM)
    else:
        d.text((40 * S, 30 * S), "My robots' last 24 hours, a pen for each project", font=head_font, fill=INK)
    total = len(runs)
    fails = sum(1 for r in runs if r[3] == "f")
    gen = genome.get("generation", 0)
    stamp = f"as of {end.astimezone(ZoneInfo('UTC')):%H:%M} UTC"
    gifts = sum(1 for g in genome.get("genes", []) if g.get("permanent") and (g.get("origin") or {}).get("kind") == "gift")
    if phone:
        lines = [[("each spike is a real run,", INK)], [("taller = ran longer", INK)], [("pink ✕ = failed", PINK_TEXT)],
                 [("gold ◆ = a stranger's merged PR,", GOLD)], [("kept as a gene", GOLD)],
                 [(f"{total:,} runs · {fails} failed · {stamp}", DIM)],
                 [(f"the line's slow drift: genome gen {gen}", DIM)]]
    else:
        lines = [[("each spike is a real run, taller = ran longer", INK), ("  ·  ", DIM), ("pink ✕ = failed", PINK_TEXT),
                  ("  ·  ", DIM), ("gold ◆ = a stranger's merged PR, now a permanent gene", GOLD)],
                 [(f"{total:,} runs · {fails} failed · {stamp} · the line's slow drift is set by a genome: {gen} generations, "
                   f"{gifts} genes from strangers' PRs", DIM)]]
    lh = (44 if phone else 33) * S
    ky = H2 - bottom + (66 if phone else 50) * S
    left = x0 if phone else 40 * S
    k = 0
    for parts in lines:  # each key line wraps at words to fit, so bigger type never runs off the edge
        for row in wrap_parts(parts, W2 - 40 * S - left, lambda t: d.textlength(t, font=key_font)):
            x = left
            for text, col in row:
                d.text((x, ky + k * lh), text, font=key_font, fill=col)
                x += d.textlength(text, font=key_font)
            k += 1

    # rounded corners see-through, and a thin rim so the panel has an edge on GitHub's light theme too
    ImageDraw.Draw(im).rounded_rectangle([0, 0, W2 - 1, H2 - 1], radius=18 * S, outline=RIM, width=2 * S)
    mask = Image.new("L", (W2, H2), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, W2 - 1, H2 - 1], radius=18 * S, fill=255)
    im = im.convert("RGBA")
    im.putalpha(mask)
    return im.resize((W, H), Image.LANCZOS), boxes
