"""Black Sun currents: the profile picture, painted from the last day of real GitHub activity.

Reads the Machine Room's live.json (every Actions run and commit of the last 24 h) and paints one picture.
Nothing in it is decoration: every thread of light is a real run.

  today's runs      bundles of light threads, born in the band of the hour they ran (top = midnight ET,
                    bottom = now, so the day so far always fills the frame)
  yesterday's runs  a dim, blurred layer behind, fading out
  long runs         the day's longest runs become wide glowing ribbons; the longest passing one is three times wider
  failed runs       magenta and cyan fringes, and a thin magenta ribbon when a long run failed (never the widest,
                    so a rare failure can't take over the picture)
  commits           bright white threads
  composition       the activity sets it on every redraw: which repos were busy turns the currents, failures
                    make them rougher, the busiest hour moves the black sun, a long quiet stretch makes it bigger
                    (and with no quiet stretch there is no sun at all)

Usage: paint.py live.json out_dir [--frames N]
Writes art.png (desktop), art-phone.png, art-pulse.webp (a slow five-second loop of light swelling along the currents) and
art.json (the numbers behind the picture).
"""
import hashlib
import json
import math
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ET = ZoneInfo("America/New_York")
BASE = np.array([3, 14, 10.0])
MINT = np.array([196, 238, 214.0])
WHITE = np.array([244, 255, 250.0])
MAG = np.array([222, 40, 120.0])
CYA = np.array([40, 214, 226.0])
FONT = Path(__file__).resolve().parent.parent / "sun" / "fonts" / "JetBrainsMono-Medium.ttf"
LIGHT = -2.2  # where the light comes from, for the silk sheen
MONTHS = "jan feb mar apr may jun jul aug sep oct nov dec".split()


def when(s):
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def events(live):
    """Split live.json into today's and yesterday's runs, in ET clock hours since midnight."""
    start = when(live["from"])
    now = when(live["at"]).astimezone(ET)
    midnight = now.replace(hour=0, minute=0, second=0, microsecond=0)
    today, before = [], []
    for lane, off, dur, state, repo, run_id, name in live.get("runs", []):
        t = (start + timedelta(seconds=off)).astimezone(ET)
        hour = (t - midnight).total_seconds() / 3600
        ev = {"hour": hour, "dur": max(1, dur), "fail": state == "f", "repo": live["repos"][repo],
              "id": run_id, "name": name}
        (today if hour >= 0 else before).append(ev)
    commits = []
    for repo, off in live.get("commits", []):
        t = (start + timedelta(seconds=off)).astimezone(ET)
        hour = (t - midnight).total_seconds() / 3600
        if hour >= 0:
            commits.append(hour)
    return now, today, before, commits


def compose(now, today, before, commits):
    """Turn the activity into the picture's composition. Same data, same picture."""
    seed = int(hashlib.sha256(",".join(str(e["id"]) for e in today).encode()).hexdigest()[:12], 16)
    fails = sum(e["fail"] for e in today)
    share = {}
    for e in today:
        share[e["repo"]] = share.get(e["repo"], 0) + 1
    n = max(1, len(today))
    tilt = ((share.get("connabyss/bite", 0) - share.get("connabyss/past-forever", 0)) / n) * 0.55
    tilt += ((share.get("connabyss/trawl", 0)) / n) * 0.25
    hours = np.histogram([e["hour"] for e in today], bins=24, range=(0, 24))[0]
    so_far = max(1, int(math.ceil((now.hour * 60 + now.minute) / 60)))
    peak = int(np.argmax(hours[:so_far])) if today else 12
    quiet, run = 0, 0
    for c in hours[:so_far]:
        run = run + 1 if c == 0 else 0
        quiet = max(quiet, run)
    sun = None
    if quiet >= 2:
        sun = {"x": 0.18 + 0.64 * peak / 23, "y": 0.32 + 0.36 * min(1, fails / max(1, n) * 12),
               "r": min(0.20, 0.09 + 0.012 * quiet)}
    long_runs, seen = [], set()
    for e in sorted((e for e in today if e["dur"] >= 300), key=lambda e: -e["dur"]):
        spot = round(e["hour"] * 4)  # matrix jobs start together: one ribbon per quarter hour
        if spot not in seen:
            seen.add(spot)
            long_runs.append(e)
        if len(long_runs) == 6:
            break
    return {
        "seed": seed, "tilt": round(tilt, 3), "turb": round(0.85 + 0.13 * math.sqrt(fails), 3),
        "scale": round(0.8 + 0.6 * min(1, len({e["name"] for e in today}) / 40), 3),
        "sun": sun, "heroes": [{"hour": e["hour"], "dur": e["dur"], "fail": e["fail"]} for e in long_runs],
        "runs": len(today), "fails": fails, "commits": len(commits), "peak_hour": peak, "quiet_hours": quiet,
        "now": now.strftime("%Y-%m-%d %H:%M"), "label": f"{MONTHS[now.month - 1]} {now.day}",
        # top = midnight, bottom = now: the day so far fills the frame instead of leaving the evening blank
        "span": round(max(6.0, now.hour + now.minute / 60), 2),
    }


def widest_ribbon(heroes):
    """Which of the long runs gets the ribbon three times wider: the longest one that passed, never a failure."""
    return next((j for j, e in enumerate(heroes) if not e["fail"]), None)


class Field:
    def __init__(self, c, w, h, salt, scale_k=1.0, turb_k=1.0):
        rng = np.random.default_rng(c["seed"] + salt)
        self.w, self.h = w, h
        self.waves = [(rng.normal(0, 1, 2) * rng.uniform(1.2, 5) * c["scale"] * scale_k, rng.uniform(0, 6.28),
                       rng.uniform(0.4, 1)) for _ in range(9)]
        self.turb = c["turb"] * turb_k
        self.ux, self.uy = math.cos(c["tilt"]), math.sin(c["tilt"])
        s = c["sun"]
        self.sun = None if s is None else (s["x"] * w, s["y"] * h, s["r"] * h)

    def __call__(self, x, y):
        vx = np.full_like(x, self.ux)
        vy = np.full_like(y, self.uy)
        calm = 1.0
        if self.sun:
            cx, cy, r = self.sun
            calm = np.clip((np.sqrt((x - cx) ** 2 + (y - cy) ** 2) / r - 1.0) / 1.6, 0, 1) ** 1.5
        for k, ph, a in self.waves:
            arg = (k[0] * x + k[1] * y) / self.w * 6.283 + ph
            nk = math.hypot(*k)
            cw = np.cos(arg) * a * self.turb * calm
            vx = vx + cw * k[1] / nk * 0.55
            vy = vy - cw * k[0] / nk * 0.55
        inside = np.zeros(x.shape, bool)
        if self.sun:  # potential flow around a cylinder: the currents part around the sun
            cx, cy, r = self.sun
            dx, dy = x - cx, y - cy
            r2 = dx * dx + dy * dy + 1e-6
            R2 = r * r
            ux, uy = self.ux, self.uy
            # rotate into the stream's frame, apply, rotate back
            px, py = dx * ux + dy * uy, -dx * uy + dy * ux
            fx = -R2 * (px * px - py * py) / (r2 * r2)
            fy = -R2 * (2 * px * py) / (r2 * r2)
            vx = vx + fx * ux - fy * uy
            vy = vy + fx * uy + fy * ux
            inside = r2 < R2 * 1.02
        return vx, vy, inside


def trace(field, X, Y, steps, deposit, max_turn):
    """Follow the currents both ways from each start point, handing every point to deposit()."""
    w, h = field.w, field.h
    dt = w / 1600 * 2
    for direction in (1, -1):
        x, y = X.copy(), Y.copy()
        alive = np.ones(len(x), bool)
        turned = np.zeros(len(x))
        last = None
        for s in range(steps):
            vx, vy, inside = field(x, y)
            sp = np.sqrt(vx * vx + vy * vy) + 1e-6
            ang = np.arctan2(vy, vx)
            if last is not None:  # stop threads caught in a whirlpool, so they don't burn a bright ring
                turned += (ang - last + math.pi) % (2 * math.pi) - math.pi
            last = ang
            x = x + direction * vx / sp * dt
            y = y + direction * vy / sp * dt
            alive &= ~inside & (x > -10) & (x < w + 10) & (y > -10) & (y < h + 10) & (np.abs(turned) < max_turn)
            if not alive.any():
                break
            deposit(x, y, ang, alive, s / steps, s * direction)


def paint(c, today, before, commits, size, phase=None, ss=2, labels=True):
    W, H = size
    w, h = W * ss, H * ss
    rng = np.random.default_rng(c["seed"])

    def band(hour, spread=0.012, span=None):
        return min(1.0, hour / (span or c.get("span", 24))) * h * 0.9 + h * 0.05 + rng.normal(0, h * spread)

    layers = []
    specs = [  # (events, colour key, gain, field salt, scale, turbulence)
        ("far", 0.022), ("mid", 0.016), ("near", 0.024)]
    groups = {"far": [], "mid": [], "near": []}
    for e in before:  # yesterday: dim, behind everything, placed by its own clock hour
        for _ in range(3):
            groups["far"].append((rng.uniform(-0.05 * w, w), band((e["hour"] + 24) % 24, span=24), "p"))
    for e in today:
        n = 3 + int(3 * math.log2(1 + e["dur"] / 30))
        n = max(n, 8) if e["fail"] else n
        key = "mid" if e["dur"] < 300 else "near"
        for _ in range(n):
            groups[key].append((rng.uniform(-0.05 * w, w), band(e["hour"]), "f" if e["fail"] else "p"))
    for hour in commits:
        groups["near"].append((rng.uniform(-0.05 * w, w), band(hour, 0.02), "c"))
    for i, (key, gain) in enumerate(specs):
        acc = np.zeros((h, w, 3), np.float32)
        pts = groups[key]
        if pts:
            field = Field(c, w, h, i * 7, (0.6, 1.0, 1.25)[i], (0.7, 1.0, 1.15)[i])
            X = np.array([p[0] for p in pts]); Y = np.array([p[1] for p in pts]); C = np.array([p[2] for p in pts])
            idx = np.arange(len(pts))

            def dep(x, y, ang, alive, frac, sidx, C=C, acc=acc, gain=gain, wide=(key == "near"), idx=idx):
                wgt = (1 - frac) ** 1.3 * (0.35 + 0.65 * np.abs(np.cos(ang - LIGHT)) ** 3)
                if phase is not None:
                    wgt = wgt * (0.7 + 0.5 * np.cos(sidx * 0.012 - phase * 6.283 + idx * 1.7) ** 2)  # slow, soft swells
                ix = np.clip(x.astype(int), 0, w - 1); iy = np.clip(y.astype(int), 0, h - 1)
                for k, col, g in (("p", MINT, gain), ("c", WHITE, gain * 2.2)):
                    m = alive & (C == k)
                    np.add.at(acc, (iy[m], ix[m]), (col * g)[None, :] * wgt[m][:, None])
                    if wide:
                        np.add.at(acc, (np.clip(iy[m] + 1, 0, h - 1), ix[m]), (col * g * 0.6)[None, :] * wgt[m][:, None])
                m = alive & (C == "f")
                for oy in (-1, 0, 1):
                    yy = np.clip(iy[m] + oy, 0, h - 1)
                    np.add.at(acc, (yy, np.clip(ix[m] - 5, 0, w - 1)), (MAG * 0.11)[None, :] * wgt[m][:, None])
                    np.add.at(acc, (yy, np.clip(ix[m] + 5, 0, w - 1)), (CYA * 0.09)[None, :] * wgt[m][:, None])

            trace(field, X, Y, 900, dep, 3 * math.pi)
        layers.append(acc)
    # the day's longest runs: wide ribbons, the longest one three times wider
    hero = np.zeros((h, w, 3), np.float32)
    if c["heroes"]:
        field = Field(c, w, h, 14, 1.25, 1.15)
        # a failed run never gets the widest ribbon, so a rare failure can't take over the picture
        widest = widest_ribbon(c["heroes"])
        for j, e in enumerate(c["heroes"]):
            col = MAG if e["fail"] else WHITE
            half = 6 * ss * (3 if j == widest else 1)
            X = np.array([rng.uniform(-0.05 * w, 0.4 * w)]); Y = np.array([band(e["hour"], 0)])

            def dep(x, y, ang, alive, frac, sidx, col=col, half=half):
                if not alive[0]:
                    return
                wgt = (1 - frac) ** 1.1 * (0.35 + 0.65 * abs(math.cos(ang[0] - LIGHT)) ** 3)
                if phase is not None:
                    wgt *= 0.75 + 0.4 * math.cos(sidx * 0.008 - phase * 6.283) ** 2
                ix = int(min(max(x[0], 0), w - 1)); iy = int(y[0])
                ys = np.arange(iy - half, iy + half + 1)
                ok = (ys >= 0) & (ys < h)
                g = np.exp(-((ys - iy) / (half * 0.55)) ** 2) * 2.5 * wgt
                hero[ys[ok], ix] += col[None, :] * g[ok][:, None]

            trace(field, X, Y, 1400, dep, 2.5 * math.pi)

    def tone(a, k):
        return (1 - np.exp(-a / k)) ** 1.6

    def img8(a):
        return Image.fromarray((np.clip(a, 0, 1) * 255).astype("uint8"))

    dense = max(1.0, math.sqrt(sum(len(g) for g in groups.values()) / 4000))  # busy days don't blow out
    dense *= 3360 / w  # smaller pictures pack the same threads into fewer pixels
    far = np.asarray(img8(tone(layers[0], 5 * 3360 / w)).filter(ImageFilter.GaussianBlur(3 * ss)), float) / 255
    mid = np.asarray(img8(tone(layers[1], 14 * dense)).filter(ImageFilter.GaussianBlur(0.7 * ss)), float) / 255
    near = np.clip(tone(layers[2], 24 * dense), 0, 1)
    hero_im = img8(tone(hero, 60 * (3360 / w) ** 0.5)).filter(ImageFilter.GaussianBlur(1.6 * ss))
    hero_glow = np.asarray(hero_im.filter(ImageFilter.GaussianBlur(10 * ss)), float) / 255
    hero_a = np.asarray(hero_im, float) / 255

    yy, xx = np.mgrid[0:h, 0:w]
    img = np.ones((h, w, 3)) * BASE / 255
    img *= (1 - 0.55 * (((xx / w - 0.55) ** 2) * 1.6 + ((yy / h - 0.5) ** 2) * 1.2))[..., None]
    if c["sun"]:
        cx, cy, r = c["sun"]["x"] * w, c["sun"]["y"] * h, c["sun"]["r"] * h
        rr = np.sqrt((xx - cx) ** 2 + (yy - cy) ** 2) / r
        img += (np.exp(-np.clip(rr - 1, 0, None) * 0.8) * np.clip((rr - 0.9) / 0.15, 0, 1))[..., None] \
            * np.array([26, 84, 60.0]) / 255 * 0.22
    for layer, k in ((far, 0.75), (mid, 0.9), (near, 1.0), (hero_glow, 0.8), (hero_a, 1.0)):
        img = 1 - (1 - img) * (1 - layer * k)
    if c["sun"]:
        void = np.clip((1.10 - rr) / 0.55, 0, 1) ** 1.6 * 0.92
        img = img * (1 - void[..., None]) + np.array([1, 5, 4.0]) / 255 * void[..., None]
        rim = np.exp(-((rr - 1.04) / 0.035) ** 2)
        img += rim[..., None] * np.where((xx < cx)[..., None], MAG, CYA) / 255 * 0.10
    im = img8(img)
    a = np.asarray(im, float)
    for radius, k in ((18, 0.5), (4, 0.25)):
        b = np.asarray(im.filter(ImageFilter.GaussianBlur(radius * ss)), float)
        a = 255 - (255 - a) * (255 - b * k) / 255
    a += np.random.default_rng(2).normal(0, 4.5, (h, w, 1))
    im = Image.fromarray(np.clip(a, 0, 255).astype("uint8")).resize((W, H), Image.LANCZOS)
    return label(c, im) if labels else im


def label(c, im):
    """The key and the counts, drawn last so the motion never smears the words."""
    W, H = im.size
    phone = W < H
    s = W / 1000 if phone else W / 1680
    d = ImageDraw.Draw(im)
    font = ImageFont.truetype(str(FONT), int((30 if phone else 26) * s))
    soft, pink = (196, 232, 214), tuple(int(v) for v in (MAG + 255) / 2)
    pad, line = int(40 * s), int((44 if phone else 40) * s)
    key = [("bot runs, painted live · ", soft), ("white passed", soft), (" · ", soft), ("pink failed", pink)]
    count = f"{c['label']} · {c['runs']:,} runs today · {c['fails']} failed"
    shade = Image.new("L", (W, H), 0)  # a soft dark band so the words read on any picture
    ImageDraw.Draw(shade).rectangle([0, H - (2 if phone else 1) * line - pad, W, H], fill=150)
    shade = shade.filter(ImageFilter.GaussianBlur(int(30 * s)))
    im.paste(Image.new("RGB", (W, H), tuple(int(v) for v in BASE)), (0, 0), shade)
    y = H - pad - line
    if phone:  # two lines: the key above, the counts below
        x = pad
        for text, col in key:
            d.text((x, y - line), text, font=font, fill=col)
            x += d.textlength(text, font=font)
        d.text((pad, y), count, font=font, fill=soft)
    else:
        x = pad
        for text, col in key:
            d.text((x, y), text, font=font, fill=col)
            x += d.textlength(text, font=font)
        d.text((W - pad - d.textlength(count, font=font), y), count, font=font, fill=soft)
    mask = Image.new("L", (W, H), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, W - 1, H - 1], int(18 * s), fill=255)
    out = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    out.paste(im, (0, 0), mask)
    return out


def main(argv):
    live = json.loads(Path(argv[1]).read_text(encoding="utf-8"))
    out = Path(argv[2])
    frames = int(argv[argv.index("--frames") + 1]) if "--frames" in argv else 24
    now, today, before, commits = events(live)
    c = compose(now, today, before, commits)
    paint(c, today, before, commits, (1680, 760)).save(out / "art.png", optimize=True)
    paint(c, today, before, commits, (1000, 1150)).save(out / "art-phone.png", optimize=True)
    if frames:
        pics = [paint(c, today, before, commits, (1000, 452), phase=i / frames, ss=2) for i in range(frames)]
        pics[0].save(out / "art-pulse.webp", save_all=True, append_images=pics[1:], duration=220, loop=0,
                     quality=82, method=4)
    (out / "art.json").write_text(json.dumps(c, indent=1) + "\n", encoding="utf-8")
    print(f"{c['runs']} runs, {c['fails']} failed, {c['commits']} commits, sun {'yes' if c['sun'] else 'no'}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
