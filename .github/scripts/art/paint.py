"""Black Sun currents: the profile picture, an evolving painting of real GitHub activity.

Reads the Machine Room's live.json (every Actions run and commit of the last 24 h). Nothing in it is decoration:
every thread of light is a real run. The picture is a canvas that keeps its past: each repaint ages it and lays
only the newest runs on top, and the threads flow the way a genome of painting rules says (dna.py).

  runs              bundles of light threads; each one starts a little higher or lower depending on the hour it ran,
                    then flows wherever the currents take it, so where a thread sits never tells you its time
  older days        fade (half gone in HALF_LIFE hours) and wear away faster in some patches than others
  long runs         wide glowing ribbons; the longest passing one is three times wider (a failure never is, so a
                    rare failure can't take over the picture)
  failed runs       pink (the key's word; drawn as a magenta edge on one side and cyan on the other), and they
                    mutate the genome (one change each, at most 8 a day)
  commits           bright white threads
  gifts             every merged pull request from someone else adds a permanent gene (a knot, ring or lens in the
                    currents, by repo), credited in DNA.md
  milestones        sleeping genes that wake once, for good, at big moments (MILESTONES)
  composition       which repos were busy turns the currents, failures make them rougher, the busiest hour moves
                    the black sun, a long quiet stretch makes it bigger (and with no quiet stretch there is no sun);
                    the paint never touches the sun: it stays a whole, clean black circle, above the caption

Usage: paint.py live.json out_dir [--genome genome.json --lineage lineage.json --last art.json --canvas-dir DIR]
                [--gifts gifts.json] [--stars stars.json]
Writes pen.png and pen-phone.png (+ .webp): the chart recorder the profile shows (pen.py), one pen per project.
Also art.png (desktop), art-phone.png (+ art-phone.webp), art-pulse.webp (the painting, kept going), art.json (the
numbers behind the picture), canvas.png and canvas-phone.png (the saved canvases), genome.json, lineage.json and
DNA.md (every gene and every change, linked to its cause).
"""
import copy
import hashlib
import json
import math
import sys
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import dna
import pen
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ET = ZoneInfo("America/New_York")
# this profile's settings for the DNA (dna.py itself knows nothing about anyone)
SCHEME = "black-sun"        # a preset in dna.SCHEMES, five hex colours, or {"image": "avatar.png"}
SEED = 340279802            # the genome's first draw
GIFT_SHAPES = {"connabyss/bite": "knot", "connabyss/trawl": "ring", "connabyss/past-forever": "dipole"}
NOT_GIFTS = {"connabyss"}   # the owner's own pull requests are work, not gifts (bots are left out too)
MILESTONES = [  # sleeping genes; each wakes once, for good, when its moment comes (see milestone_events)
    {"key": "a13", "label": "Trawl finds a(13) of A343507", "shape": "spiral"},
    {"key": "stars10:connabyss/past-forever", "label": "Past Forever reaches 10 stars", "shape": "ring"},
    {"key": "stars10:connabyss/trawl", "label": "Trawl reaches 10 stars", "shape": "ring"},
    {"key": "stars10:connabyss/bite", "label": "Bite reaches 10 stars", "shape": "ring"},
    {"key": "gifts100", "label": "the 100th merged pull request from someone else", "shape": "knot"},
    {"key": "year1", "label": "the art's first birthday", "shape": "spiral"},
]
FONT = Path(__file__).resolve().parent.parent / "sun" / "fonts" / "JetBrainsMono-Medium.ttf"
LIGHT = -2.2  # where the light comes from, for the silk sheen
MONTHS = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"]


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
              "id": run_id, "name": name, "start": t, "done": state != "r"}
        (today if hour >= 0 else before).append(ev)
    commits = []
    for repo, off in live.get("commits", []):
        t = (start + timedelta(seconds=off)).astimezone(ET)
        hour = (t - midnight).total_seconds() / 3600
        if hour >= 0:
            commits.append(hour)
    return now, today, before, commits


def commits_at(live):
    """Every commit as (ET clock hour, time), for adding only the ones newer than the saved canvas."""
    start = when(live["from"])
    out = []
    for repo, off in live.get("commits", []):
        t = (start + timedelta(seconds=off)).astimezone(ET)
        out.append((t.hour + t.minute / 60, t))
    return out


def compose(now, today, before, commits, genome=None):
    """Turn the activity and the genome into the picture's composition. Same data, same picture."""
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
    long_runs = longest(today)
    threads = sum(max(3 + int(3 * math.log2(1 + e["dur"] / 30)), 8 if e["fail"] else 0) for e in today)
    return {
        "seed": seed, "tilt": round(tilt, 3), "turb": round(0.85 + 0.13 * math.sqrt(fails), 3),
        "scale": round(0.8 + 0.6 * min(1, len({e["name"] for e in today}) / 40), 3),
        "sun": sun, "heroes": [{"hour": e["hour"], "dur": e["dur"], "fail": e["fail"]} for e in long_runs],
        "hero_ids": [e["id"] for e in long_runs[:3]],  # the day's three longest runs get ribbons, once
        "runs": len(today), "fails": fails, "commits": len(commits), "peak_hour": peak, "quiet_hours": quiet,
        "now": now.strftime("%Y-%m-%d %H:%M"), "label": f"{MONTHS[now.month - 1]} {now.day}",
        "colors": dna.colours(dna.scheme(SCHEME), dna.express(genome or dna.genesis(SEED))),
        "dna": _jsonable(dna.express(genome or dna.genesis(SEED), {"fails": fails, "hour": now.hour,
                                                                  "weekday": now.weekday()})),
        "threads": max(4000, threads), "generation": (genome or {}).get("generation", 0),
        "dormant": len([m for m in (genome or {}).get("milestones", []) if not m.get("woke")]),
        "broken": still_broken(today, before, now),
    }


def still_broken(today, before, now):
    """Robots broken right now: each workflow whose newest finished run failed, with how long it has been broken
    (hours since the first failure of its losing streak) and the newest failed run. Lights the sun's ring pink and
    pulls that run's threads toward the sun."""
    runs = {}
    for e in sorted((e for e in before + today if e["done"]), key=lambda e: e["start"]):
        runs.setdefault((e["repo"], e["name"]), []).append(e)
    out = []
    for (repo, name), rs in sorted(runs.items(), key=lambda kv: (kv[0][0], str(kv[0][1]))):
        if not rs[-1]["fail"]:
            continue
        k = len(rs) - 1
        while k > 0 and rs[k - 1]["fail"]:
            k -= 1
        out.append({"repo": repo, "name": name, "id": rs[-1]["id"], "hour": round(rs[-1]["hour"], 3),
                    "hours": round((now - rs[k]["start"]).total_seconds() / 3600, 2)})
    return out


def _jsonable(p):
    return json.loads(json.dumps(p))


def dna_events(live, gifts=()):
    """The events that change the genome: every failed run in live.json, and every merged pull request from
    someone else (gifts: [{"repo", "number", "login", "merged_at", "title"}])."""
    start = when(live["from"])
    out = []
    for lane, off, dur, state, repo, run_id, name in live.get("runs", []):
        if state == "f":
            t = (start + timedelta(seconds=off)).astimezone(ET)
            r = live["repos"][repo]
            out.append({"kind": "fail", "key": f"run:{run_id}", "at": t.isoformat(),
                        "url": f"https://github.com/{r}/actions/runs/{run_id}"})
    for pr in gifts:
        who = pr["login"]
        if who in NOT_GIFTS or who.endswith("[bot]") or pr["repo"] not in GIFT_SHAPES:
            continue
        out.append({"kind": "gift", "key": f"pr:{pr['repo']}#{pr['number']}", "who": who, "anchor": who,
                    "at": when(pr["merged_at"]).astimezone(ET).isoformat(), "title": pr.get("title"),
                    "shape": GIFT_SHAPES[pr["repo"]], "url": f"https://github.com/{pr['repo']}/pull/{pr['number']}"})
    return out


def milestone_events(genome, live, stars=None):
    """Which planted milestones have arrived (dna.step ignores ones already awake)."""
    at = when(live["at"]).astimezone(ET).isoformat()
    out = []
    hunt = live.get("hunt") or {}
    if hunt.get("state") == "found" or hunt.get("found"):
        out.append({"kind": "milestone", "key": "a13", "at": at,
                    "url": f"https://github.com/connabyss/trawl/issues/{live.get('hunt_issue', '')}"})
    for repo, n in (stars or {}).items():
        if n >= 10:
            out.append({"kind": "milestone", "key": f"stars10:{repo}", "at": at,
                        "url": f"https://github.com/{repo}/stargazers"})
    if sum(1 for x in genome["genes"] if x["origin"].get("kind") == "gift") >= 100:
        out.append({"kind": "milestone", "key": "gifts100", "at": at})
    born = genome.get("born")
    if born and (when(live["at"]).astimezone(ET).date() - datetime.fromisoformat(born).date()).days >= 365:
        out.append({"kind": "milestone", "key": "year1", "at": at})
    return out


def grow(genome, lineage, live, gifts=(), history=None, stars=None):
    """Inherit last repaint's genome and mutate it with what happened since. With no genome yet, start one and
    replay the history (failed runs and gifts from before the art had DNA) so the lineage starts at the start."""
    now = when(live["at"]).astimezone(ET)
    if genome is None:
        genome, lineage = dna.genesis(SEED), []
        if history:
            genome, log = dna.step(genome, history["events"])
            lineage += log
    genome = dna.plant(genome, MILESTONES)
    genome, log = dna.step(genome, dna_events(live, gifts), today=now.date().isoformat())
    genome, log2 = dna.step(genome, milestone_events(genome, live, stars))
    return genome, lineage + log + log2


def widest_ribbon(heroes):
    """Which of the long runs gets the ribbon three times wider: the longest one that passed, never a failure."""
    return next((j for j, e in enumerate(heroes) if not e["fail"]), None)


def band_top(w, h):
    """Where the caption's dark band starts to show (its blur included): the sun stays above this line."""
    phone = w < h
    sc = w / 1000 if phone else w / 1680
    rows, line = (3, int(44 * sc)) if phone else (1, int(40 * sc))
    return h - rows * line - int(40 * sc) - int(46 * sc) - int(26 * sc)


def sun_at(c, w, h):
    """The sun in pixels, moved up or down only as far as it takes to show whole: never under the caption, and on
    the desktop picture never in the top 22% (the Machine Room crops that much off on a 1440 x 900 laptop)."""
    s = c["sun"]
    if s is None:
        return None
    r = s["r"] * h
    lo, hi = (0.22 * h if w > h else 0.03 * h) + r * 1.12, band_top(w, h) - r * 1.12
    return s["x"] * w, min(max(s["y"] * h, lo), max(lo, hi)), r


PULL = 1.0    # where the currents stop, in units of the sun's pull radius below
SRC = 0.42    # in the unbent painting the currents part round a small core (0.42 sun radii); lens() then bends
              # that light outward, so threads hug the black disc the way light hugs a black hole's shadow
SWIRL = 0.8   # its gravity: how hard the currents wind round it (under 2, so they still pass it, not orbit forever)


def place_sun(c, light):
    """Where the sun sits in this picture: right beside the day's brightest current, so its gravity always has
    threads to bend (CH 12-09: a sun in an empty patch looked cheap). Every spot inside sun_at()'s limits is scored
    by how much light runs through the ring 1.1-2.2 radii round it, minus what the disc itself would hide; the best
    one wins. Same canvas, same place. Returns (x, y, r) in pixels, or None on a day with no sun."""
    h, w = light.shape[:2]
    base = sun_at(c, w, h)
    if base is None:
        return None
    r = base[2]
    k = 4  # score on a quarter-size map: it's smooth and this keeps it quick
    # score what the eye sees (the tone curve finish() uses), so one blown-out ribbon doesn't outweigh a whole current
    seen = 1 - np.exp(-light.sum(-1) / 3 * 24 / TAU)
    lum = seen[: h // k * k, : w // k * k].reshape(h // k, k, w // k, k).mean((1, 3))
    H, W = lum.shape
    pad = int(math.ceil(2.3 * r / k))  # zero padding, so the score never wraps round from the far edge
    P = np.pad(lum, pad)
    yy, xx = np.mgrid[-pad:pad + 1, -pad:pad + 1]
    d = np.sqrt(yy ** 2 + xx ** 2) * k / r
    ring, disc = (d > 1.1) & (d < 2.2), d < 1.0
    kern = ring / ring.sum() - 0.5 * disc / disc.sum()  # bright all round it, without hiding the current under it
    KP = np.zeros_like(P)
    KP[: kern.shape[0], : kern.shape[1]] = kern
    KP = np.roll(KP, (-pad, -pad), (0, 1))
    score = np.real(np.fft.ifft2(np.fft.fft2(P) * np.fft.fft2(KP)))[pad: pad + H, pad: pad + W]
    yy, xx = np.mgrid[0:H, 0:W]
    lo = (0.22 * h if w > h else 0.03 * h) + r * 1.12
    hi = max(lo, band_top(w, h) - r * 1.12)
    ok = (yy * k >= lo) & (yy * k <= hi) & (xx * k >= r * 1.12) & (xx * k <= w - r * 1.12)
    if not ok.any():
        return base
    i = np.argmax(np.where(ok, score, -np.inf))
    return float(i % W * k + k / 2), float(i // W * k + k / 2), r


class Field:
    """The currents: the genome's flow (dna.velocity) turned by the day's activity, parting around the sun."""

    def __init__(self, c, w, h, salt, scale_k=1.0, turb_k=1.0, fall=0.0, sun=None):
        p = copy.deepcopy(c["dna"])
        p["frame"]["tilt"] = p["frame"]["tilt"] + c["tilt"]
        p["frame"]["scale"] = p["frame"]["scale"] * c["scale"] * scale_k
        rough = c["turb"] * turb_k
        p["waves"] = [(kx, ky, ph + salt * 0.9, amp * rough) for kx, ky, ph, amp in p["waves"]]  # depth layers drift
        self.p, self.w, self.h = p, w, h
        tilt = p["frame"]["tilt"]
        self.ux, self.uy = math.cos(tilt), math.sin(tilt)
        # the canvas's currents flow freely (the sun bends them only when the picture is finished, in lens()); a
        # broken robot's falling threads are traced toward a sun that's already placed
        self.sun, self.fall = (None if sun is None else (sun[0], sun[1], sun[2] * SRC)), fall
        # the flow is smooth, so it's worked out once on a coarse grid and looked up while tracing: the cost no
        # longer grows with the number of genes
        self.step = 4
        gy, gx = np.mgrid[0:h // self.step + 2, 0:w // self.step + 2] * self.step
        self.gx, self.gy = self.exact(gx.astype(float), gy.astype(float))[:2]

    def __call__(self, x, y):
        s = self.step
        fx, fy = np.clip(x / s, 0, self.gx.shape[1] - 1.001), np.clip(y / s, 0, self.gx.shape[0] - 1.001)
        ix, iy = fx.astype(int), fy.astype(int)
        tx, ty = fx - ix, fy - iy

        def look(g):
            return ((g[iy, ix] * (1 - tx) + g[iy, ix + 1] * tx) * (1 - ty)
                    + (g[iy + 1, ix] * (1 - tx) + g[iy + 1, ix + 1] * tx) * ty)

        inside = np.zeros(x.shape, bool)
        if self.sun:
            cx, cy, r = self.sun
            inside = (x - cx) ** 2 + (y - cy) ** 2 < (r * (1.02 if self.fall else PULL)) ** 2  # falling threads reach the rim
        return look(self.gx), look(self.gy), inside

    def exact(self, x, y):
        vx, vy = dna.velocity(self.p, x / self.w, y / self.h, aspect=self.w / self.h)
        inside = np.zeros(x.shape, bool)
        if self.sun:  # calm near the sun, then potential flow around a cylinder: the currents part around it
            cx, cy, r = self.sun
            r = r * PULL  # the currents bend around a ring a little wider than the disc, so none run into its edge
            calm = np.clip((np.sqrt((x - cx) ** 2 + (y - cy) ** 2) / r - 1.0) / 1.6, 0, 1) ** 1.5
            vx = self.ux + (vx - self.ux) * calm
            vy = self.uy + (vy - self.uy) * calm
            dx, dy = x - cx, y - cy
            r2 = dx * dx + dy * dy + 1e-6
            R2 = r * r
            ux, uy = self.ux, self.uy
            px, py = dx * ux + dy * uy, -dx * uy + dy * ux
            fx = -R2 * (px * px - py * py) / (r2 * r2)
            fy = -R2 * (2 * px * py) / (r2 * r2)
            vx = vx + fx * ux - fy * uy
            vy = vy + fx * uy + fy * ux
            # its gravity: a swirl around it (flow past a cylinder with circulation), strongest at the rim and gone by
            # about 3 radii, so passing currents curve round it like light round a black hole instead of just parting
            swirl = SWIRL * R2 / r2 * np.clip(1 - (np.sqrt(r2) / r - 1) / 2, 0, 1) ** 2
            vx, vy = vx - dy / r * swirl, vy + dx / r * swirl
            if self.fall:  # a broken robot's threads fall toward the sun; the longer it stays broken, the harder
                d = np.sqrt(r2)
                pull = self.fall * np.clip(r / d, 0, 1) ** 0.6  # reaches across the picture, strongest near the sun
                vx, vy = vx - dx / d * pull, vy - dy / d * pull
            inside = r2 < R2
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


SIZES = {"art.png": (1680, 760), "art-phone.png": (1000, 1150)}
HALF_LIFE = 30.0   # hours until a mark has faded to half; marks older than about a week are gone


def colours(c):
    return (np.array(c["colors"][k], float) for k in ("base", "thread", "bright", "fail", "fringe"))


RIVERS = 12            # the most rivers a batch draws: the busiest workflows get one each, the rest a faint hairline
FAIL_HALF_LIFE = 10.0  # hours until a failed run's pink is half gone, so pink means "failed lately"


def _start(key, w, h):
    """Where a workflow's river starts: the same spot every batch, so a workflow that runs all day deepens one river
    instead of laying down a new thread for every run (CH 12-10: busy days blew out into a white smear)."""
    g = np.random.default_rng(int(hashlib.sha256("|".join(map(str, key)).encode()).hexdigest()[:12], 16))
    return g.uniform(-0.05 * w, 0.7 * w), g.uniform(0.06 * h, 0.94 * h)


def marks(c, runs, commits, size, ss=2, salt=0):
    """New light for the canvas, on a fixed budget whatever the day's volume: one river per workflow (brighter with
    more runs, a bundle of up to 10 threads), a faint hairline for workflows past the busiest RIVERS, white threads for
    commits, and wide ribbons for the day's longest runs (c["hero_ids"]). Failed runs are not drawn here: they go in
    fail_marks(), on their own layer, so pink always shows on top. Returns a light layer (H x W x 3) to lay over the
    canvas. runs: events() dicts; commits: hours (they only set the height a thread starts at)."""
    W, H = size
    w, h = W * ss, H * ss
    rng = np.random.default_rng([c["seed"], salt, len(runs)])
    _, MINT, WHITE, MAG, CYA = colours(c)
    st = c["dna"]["stroke"]
    pal = c["dna"]["palette"]
    groups = {}
    for e in runs:
        groups.setdefault((e["repo"], e["name"]), []).append(e)
    pts = {0: [], 1: []}  # depth layer -> (x, y, brightness)
    for rank, (key, rs) in enumerate(sorted(groups.items(), key=lambda kv: (-len(kv[1]), str(kv[0])))):
        n = len(rs)
        x0, y0 = _start(key, w, h)
        river = rank < RIVERS
        k = int(min(10, 3 + 2 * math.log2(n))) if river else 1
        spread = h * 0.003 * (1 + math.log2(n)) if river else 0.0
        bright = n ** 0.6 / k if river else 0.25
        depth = 0 if np.median([e["dur"] for e in rs]) < 300 else 1
        for _ in range(k):
            pts[depth].append((x0 + rng.normal(0, w * 0.008), y0 + rng.normal(0, spread + 1e-6), bright))
    starts = [(rng.uniform(-0.05 * w, w), (hr % 24) / 24 * h * 0.9 + h * 0.05) for hr in commits[:30]]
    layers = []
    for i in (0, 1):
        acc = np.zeros((h, w, 3), np.float32)
        field = Field(c, w, h, (i + 1) * 7, (1.0, 1.25)[i], (1.0, 1.15)[i])
        if pts[i]:
            X = np.array([q[0] for q in pts[i]]); Y = np.array([q[1] for q in pts[i]]); B = np.array([q[2] for q in pts[i]])

            def dep(x, y, ang, alive, frac, sidx, acc=acc, B=B):
                wgt = (1 - frac) ** st["taper"] * (1 - st["sheen"] + st["sheen"] * np.abs(np.cos(ang - LIGHT)) ** 3) * B
                ix = np.clip(x.astype(int), 0, w - 1); iy = np.clip(y.astype(int), 0, h - 1)
                for oy, k in ((0, 1.0), (1, 0.7), (-1, 0.4)):
                    np.add.at(acc, (np.clip(iy[alive] + oy, 0, h - 1), ix[alive]),
                              (MINT * 0.05 * st["gain"] * k)[None, :] * wgt[alive][:, None])

            trace(field, X, Y, 900, dep, 3 * math.pi)
        if i == 1 and starts:
            X = np.array([q[0] for q in starts]); Y = np.array([q[1] for q in starts])

            def dep(x, y, ang, alive, frac, sidx, acc=acc):
                wgt = np.full(len(x), (1 - frac) ** (st["taper"] * 1.5))
                ix = np.clip(x.astype(int), 0, w - 1); iy = np.clip(y.astype(int), 0, h - 1)
                np.add.at(acc, (iy[alive], ix[alive]), (WHITE * 0.05 * pal["white"])[None, :] * wgt[alive][:, None])

            trace(field, X, Y, 500, dep, 3 * math.pi)
        layers.append(acc)
    hero = np.zeros((h, w, 3), np.float32)
    ids = set(c.get("hero_ids", []))
    heroes = [e for e in longest(runs) if e["id"] in ids]
    if heroes:
        field = Field(c, w, h, 14, 1.25, 1.15)
        widest = widest_ribbon(heroes)  # a failed run never gets the widest ribbon
        for j, e in enumerate(heroes):
            col = MAG if e["fail"] else WHITE
            half = max(2, int(6 * ss * W / 1680)) * (3 if j == widest else 1)
            X = np.array([rng.uniform(-0.05 * w, 0.4 * w)]); Y = np.array([(e["hour"] % 24) / 24 * h * 0.9 + h * 0.05])

            def dep(x, y, ang, alive, frac, sidx, col=col, half=half):
                if not alive[0]:
                    return
                wgt = (1 - frac) ** (st["taper"] * 0.85) * (1 - st["sheen"] + st["sheen"] * abs(math.cos(ang[0] - LIGHT)) ** 3)
                ix = int(min(max(x[0], 0), w - 1)); iy = int(y[0])
                ys = np.arange(iy - half, iy + half + 1)
                ok = (ys >= 0) & (ys < h)
                g = np.exp(-((ys - iy) / (half * 0.55)) ** 2) * 2.5 * wgt
                hero[ys[ok], ix] += col[None, :] * g[ok][:, None]

            trace(field, X, Y, 1400, dep, 2.5 * math.pi)

    # linear light, each layer scaled by its own exposure, so batches simply add up and the tone comes at the end
    sc = 3360 / w
    light = _blur(layers[0] / 14 * sc, 0.8 * ss) + _blur(layers[1] / 14 * sc, 1.1 * ss)
    light = light + _blur(light, 8 * ss) * 0.1
    hero_l = _blur(hero / (60 * sc ** 0.5), 1.6 * ss)
    energy = light + hero_l + _blur(hero_l, 10 * ss) * 0.5
    if ss > 1:
        energy = energy.reshape(H, ss, W, ss, 3).mean(axis=(1, 3))
    return energy.astype(np.float32)


def fail_marks(c, runs, size, ss=2, salt=0):
    """The failed runs, on their own layer (H x W): one thin thread each, starting near its workflow's river, at
    most 10 a batch. finish() draws this layer on top of everything in pink, with a dark gap round it, so a failure
    shows however busy the day was. Only real failures count (live.py's "f"), the same ones the caption counts."""
    W, H = size
    w, h = W * ss, H * ss
    out = np.zeros((h, w), np.float32)
    bad = [e for e in runs if e["fail"]][:10]
    if not bad:
        return np.zeros((H, W), np.float32)
    st = c["dna"]["stroke"]
    X, Y = [], []
    for e in bad:
        x0, y0 = _start((e["repo"], e["name"]), w, h)
        r = np.random.default_rng(int(hashlib.sha256(str(e["id"]).encode()).hexdigest()[:12], 16))
        X.append(r.uniform(-0.05 * w, 0.8 * w)); Y.append(y0 + r.normal(0, h * 0.04))
    field = Field(c, w, h, 7, 1.0, 1.0)

    def dep(x, y, ang, alive, frac, sidx):
        wgt = np.full(len(x), (1 - frac) ** (st["taper"] * 0.8))
        ix = np.clip(x.astype(int), 0, w - 1); iy = np.clip(y.astype(int), 0, h - 1)
        for oy in range(-ss, ss + 1):
            np.add.at(out, (np.clip(iy[alive] + oy, 0, h - 1), ix[alive]), 0.16 * wgt[alive])

    trace(field, np.array(X), np.array(Y), 900, dep, 3 * math.pi)
    out = _blur(out, 0.9 * ss)
    if ss > 1:
        out = out.reshape(H, ss, W, ss).mean(axis=(1, 3))
    return out.astype(np.float32)


def fade_fails(fail, hours):
    """Pink fades faster than the rest (FAIL_HALF_LIFE), so the pink on the picture is the failures of about the
    last day, the ones the caption is about."""
    return (fail * 0.5 ** (max(0.0, hours) / FAIL_HALF_LIFE)).astype(np.float32)


def _nice(n):
    """The next size the FFT handles fast (only factors 2, 3 and 5)."""
    while True:
        m = n
        for p in (2, 3, 5):
            while m % p == 0:
                m //= p
        if m == 1:
            return n
        n += 1


def _blur(a, radius):
    """Gaussian blur of a float image (edge-clamped), through the FFT: the same blur at any radius in about the
    same time, which keeps a repaint quick."""
    if radius <= 0:
        return a
    r = int(radius * 3) + 1
    extra = [(0, 0)] * (a.ndim - 2)
    b = np.pad(a, [(r, r), (r, r)] + extra, mode="edge").astype(np.float32)
    h0, w0 = b.shape[:2]
    H, W = _nice(h0), _nice(w0)
    b = np.pad(b, [(0, H - h0), (0, W - w0)] + extra, mode="edge")
    fy = np.fft.fftfreq(H)[:, None]
    fx = np.fft.rfftfreq(W)[None, :]
    g = np.exp(-2 * math.pi ** 2 * radius ** 2 * (fy ** 2 + fx ** 2))
    if a.ndim == 3:
        g = g[..., None]
    out = np.fft.irfft2(np.fft.rfft2(b, axes=(0, 1)) * g, s=(H, W), axes=(0, 1))[r:h0 - r, r:w0 - r]
    if a.min() >= 0:  # light is never negative: drop the FFT's rounding ripples
        out = np.maximum(out, 0)
    return out.astype(np.float32)


def longest(runs):
    """The batch's long runs (5 min or more) that get ribbons: at most six, one per quarter hour."""
    out, seen = [], set()
    for e in sorted((e for e in runs if e["dur"] >= 300), key=lambda e: -e["dur"]):
        spot = round(e["hour"] * 4)  # matrix jobs start together: one ribbon per quarter hour
        if spot not in seen:
            seen.add(spot)
            out.append(e)
        if len(out) == 6:
            break
    return out


TAU = HALF_LIFE / math.log(2)  # average life of a mark, in hours
EMAX = 12.0                     # the most light the saved canvas can hold per pixel


def weather(energy, hours, seed):
    """Age the canvas by some hours: every mark fades (half gone after HALF_LIFE hours), softens a little, and
    wears away faster in some patches than others, so old days erode instead of just dimming."""
    if hours <= 0:
        return energy
    H, W = energy.shape[:2]
    rng = np.random.default_rng(seed)
    coarse = rng.uniform(0, 1, (6, 12))
    patch = np.asarray(Image.fromarray((coarse * 255).astype("uint8")).resize((W, H), Image.BICUBIC), float) / 255
    rate = (0.6 + 0.8 * patch) / TAU  # some patches wear almost twice as fast as others
    out = energy * np.exp(-rate * hours)[..., None]
    soft = min(0.5, hours / 48)
    return (out * (1 - soft) + _blur(out, 1.0) * soft).astype(np.float32)


def lay(energy, new):
    """New marks go on top of the old ones: light adds up (the tone at the end keeps it from blowing out)."""
    return np.minimum(energy + new, EMAX).astype(np.float32)


def encode(energy):
    """The canvas as an 8-bit picture (log scale, so faint old marks keep their detail)."""
    v = np.log1p(np.clip(energy, 0, EMAX) * 40) / math.log1p(EMAX * 40)
    return Image.fromarray(np.round(v * 255).astype("uint8"))


def decode(im, seed=0):
    """Back from the saved picture. A little random dither, so fading never sticks on a rounding step."""
    v = np.asarray(im.convert("RGB"), float)
    v = np.where(v > 0, v + np.random.default_rng(seed).uniform(-0.5, 0.5, v.shape), 0) / 255
    return (np.expm1(np.clip(v, 0, 1) * math.log1p(EMAX * 40)) / 40).astype(np.float32)


def _img8(a):
    return Image.fromarray((np.clip(a, 0, 1) * 255).astype("uint8"))


def falling(c, w, h, sun):
    """Light for the robots still broken: the newest failed run of each, drawn fresh at every repaint (never saved
    into the canvas), its threads pulled toward the sun a little harder each hour it stays broken. Once it's fixed
    this layer lets go, and only the run's own thread, painted where the currents took it, stays."""
    out = np.zeros((h, w, 3), np.float32)
    if not sun or not c.get("broken"):
        return out
    _, _, _, MAG, CYA = colours(c)
    rng = np.random.default_rng([c["seed"], 99])
    off = max(1, round(5 * w / 3360))
    for b in c["broken"]:
        field = Field(c, w, h, 21, 1.25, 1.15, fall=min(4.0, 1.5 + 0.25 * b["hours"]), sun=sun)
        X = rng.uniform(-0.05 * w, w, 10)
        Y = (b["hour"] % 24) / 24 * h * 0.9 + h * 0.05 + rng.normal(0, h * 0.012, 10)

        def dep(x, y, ang, alive, frac, sidx):
            wgt = np.full(len(x), 1 - 0.6 * frac)  # they don't fade out before they reach the sun
            ix = np.clip(x.astype(int), 0, w - 1); iy = np.clip(y.astype(int), 0, h - 1)
            for oy in (-1, 0, 1):
                yy = np.clip(iy[alive] + oy, 0, h - 1)
                np.add.at(out, (yy, np.clip(ix[alive] - off, 0, w - 1)), (MAG * 0.012)[None, :] * wgt[alive][:, None])
                np.add.at(out, (yy, np.clip(ix[alive] + off, 0, w - 1)), (CYA * 0.01)[None, :] * wgt[alive][:, None])

        trace(field, X, Y, 1600, dep, 3 * math.pi)
    return _blur(out, 0.7)


LENS = 1.15  # the sun's Einstein radius, in sun radii: how hard it bends the painting round it


def _sample(a, x, y):
    """Bilinear lookup of a (H x W x 3) at float pixel positions."""
    h, w = a.shape[:2]
    x, y = np.clip(x, 0, w - 1.001), np.clip(y, 0, h - 1.001)
    ix, iy = x.astype(int), y.astype(int)
    tx, ty = (x - ix)[..., None], (y - iy)[..., None]
    return ((a[iy, ix] * (1 - tx) + a[iy, ix + 1] * tx) * (1 - ty)
            + (a[iy + 1, ix] * (1 - tx) + a[iy + 1, ix + 1] * tx) * ty)


def lens(c, light, sun):
    """The sun's gravity, done the way light really bends round a black hole (a point-mass lens): every pixel near
    it shows the painting from where the bent ray started, beta = theta - E^2/theta. Threads passing close swing
    round it and stretch into arcs hugging the disc (the disc is the shadow, bigger than the core they part round).
    Then the photon ring: light from threads skimming the sun, gathered angle by angle into a thin uneven rim, so
    it's bright where real threads feed it and takes their colour (pink where a broken robot's threads fall in)."""
    h, w = light.shape[:2]
    if not sun:
        return light, None
    cx, cy, r = sun
    E, reach = LENS * r, 5 * r
    x0, x1 = int(max(0, cx - reach)), int(min(w, cx + reach + 1))
    y0, y1 = int(max(0, cy - reach)), int(min(h, cy + reach + 1))
    yy, xx = np.mgrid[y0:y1, x0:x1].astype(float)
    dx, dy = xx - cx, yy - cy
    th = np.sqrt(dx * dx + dy * dy) + 1e-6
    fade = np.clip((reach - th) / (2.5 * r), 0, 1) ** 2  # back to the plain painting by 5 radii, no seam
    beta = th - E * E / th * fade
    out = light.copy()
    src = light.astype(np.float32)
    out[y0:y1, x0:x1] = _sample(src, cx + dx / th * beta, cy + dy / th * beta)
    # photon ring: what passes within 1-3 radii, per angle (and half of it from the far side), smoothed
    bins = 720
    ang = ((np.arctan2(dy, dx) + math.pi) / (2 * math.pi) * bins).astype(int) % bins
    near = (th > 1.0 * r) & (th < 3.0 * r)
    feed = np.zeros((bins, 3))
    np.add.at(feed, ang[near], src[y0:y1, x0:x1][near] * (r / th[near])[:, None])
    feed = feed + 0.2 * np.roll(feed, bins // 2, axis=0)
    k = np.exp(-0.5 * (np.arange(-24, 25) / 4.0) ** 2); k /= k.sum()
    feed = np.stack([np.convolve(np.r_[feed[-24:, i], feed[:, i], feed[:24, i]], k, "valid") for i in range(3)], 1)
    feed = np.clip(feed - 0.9 * feed.min(axis=0), 0, None) ** 1.3  # uneven: dim where nothing passes, bright where threads do
    feed = feed / max(1e-6, np.percentile(feed.sum(1), 90)) * max(np.percentile(light.reshape(-1, 3).sum(1), 99.7), 0.3 * light.sum(-1).max()) / 2  # as bright as the brightest threads
    s = w / 1680 if w > h else w / 1000
    prof = np.exp(-((th - r - 2.2 * s) / (1.6 * s)) ** 2) + 0.35 * np.exp(-((th - r - 5 * s) / (4 * s)) ** 2)
    ring = np.zeros_like(light)
    ring[y0:y1, x0:x1] = prof[..., None] * feed[ang]
    return out, ring


def finish(c, light, labels=True, fail=None):
    """The finished picture: dark ground, the canvas of marks (linear light), the black sun, the failed runs in pink
    on top, bloom and grain, the key. The light is exposed by the picture itself, so the brightest current never
    blows out on a busy day and a quiet day isn't left dim, with nobody tuning it."""
    BASE, _, _, MAG, CYA = colours(c)
    h, w = light.shape[:2]
    hi = float(np.percentile(light.sum(-1) / 3, 99.8))
    light = light * float(np.clip(4.5 / max(hi, 1e-6), 0.05, 8))
    yy, xx = np.mgrid[0:h, 0:w]
    img = np.ones((h, w, 3)) * BASE / 255
    img *= (1 - 0.55 * (((xx / w - 0.55) ** 2) * 1.6 + ((yy / h - 0.5) ** 2) * 1.2))[..., None]
    sun = place_sun(c, light)
    if sun:
        c.setdefault("sun_px", {})[f"{w}x{h}"] = [round(v, 1) for v in sun]
        cx, cy, r = sun
        rr = np.sqrt((xx - cx) ** 2 + (yy - cy) ** 2) / r
        img += (np.exp(-np.clip(rr - 1, 0, None) * 0.8) * np.clip((rr - 0.9) / 0.15, 0, 1))[..., None] \
            * np.array([26, 84, 60.0]) / 255 * 0.22
    tone = lambda l: (1 - np.exp(-l * 24 / TAU)) ** 1.6  # a steady stream of marks looks like one full day
    light, ring = lens(c, light + falling(c, w, h, sun), sun)
    img = 1 - (1 - img) * (1 - tone(light))
    if fail is not None and fail.max() > 0:  # failures on top: a dark gap, then the pink thread with a soft glow
        bent, _ = lens(c, np.repeat(fail[..., None], 3, -1), sun)
        a = 0.92 * (1 - np.exp(-np.clip(bent[..., 0], 0, None) * 140))
        s = w / 1680 if w > h else w / 1000
        img *= (1 - 0.7 * np.clip(_blur(a, 4 * s) * 1.6, 0, 1))[..., None]
        pink = (MAG * 0.75 + 255 * 0.25) / 255
        img = img * (1 - a[..., None]) + pink * a[..., None]
        img = 1 - (1 - img) * (1 - pink * np.clip(_blur(a, 3 * s), 0, 1)[..., None] * 0.9)
    if sun:  # a soft dark halo hugging the disc (light that came too close and fell in), then the photon ring on it
        void = np.clip((1.12 - rr) / 0.3, 0, 1) ** 1.4 * 0.85
        img = img * (1 - void[..., None]) + BASE / 255 * 0.3 * void[..., None]
        img = 1 - (1 - img) * (1 - tone(ring))
    im = _img8(img)
    a = np.asarray(im, float)
    s = w / 1680 if w > h else w / 1000
    for radius, k in ((18, 0.5), (4, 0.25)):
        b = np.asarray(im.filter(ImageFilter.GaussianBlur(radius * s)), float)
        a = 255 - (255 - a) * (255 - b * k) / 255
    if sun:  # the sun is immune to the paint: a perfect round disc over every thread, edge feathered over 3 px;
        # a green-black, not pure black, with the same film grain over it as the rest, so it sits in the picture
        edge = np.clip((r - np.sqrt((xx - cx) ** 2 + (yy - cy) ** 2)) / (3.0 * s) + 0.5, 0, 1)[..., None]
        a = a * (1 - edge) + BASE * 0.42 * edge
    a += np.random.default_rng(2).normal(0, c["dna"]["stroke"]["grain"], (h, w, 1))
    im = Image.fromarray(np.clip(a, 0, 255).astype("uint8"))
    return label(c, im) if labels else im


def start_canvas(c, today, before, commits, size, ss=2):
    """A first canvas from the last 24 hours (yesterday already weathered), lifted to look like a canvas that has
    been collecting marks for days. Returns (light, fail): the marks and the failed runs' own layer."""
    light = weather(marks(c, before, [], size, ss, salt=1), 18, c["seed"])
    fail = fade_fails(fail_marks(c, before, size, ss, salt=1), 18)
    for k in range(8):  # today in 3-hour batches, as the half-hourly repaints would have laid it: rivers fill in
        batch = [e for e in today if k * 3 <= e["hour"] < k * 3 + 3]
        light = weather(light, 3, [c["seed"], k])
        fail = fade_fails(fail, 3)
        if batch:
            light = lay(light, marks(c, batch, [h for h in commits if k * 3 <= h < k * 3 + 3], size, ss, salt=2 + k))
            fail = fail + fail_marks(c, batch, size, ss, salt=2 + k)
    return light * (TAU / 24 * 0.75), fail


def paint(c, today, before, commits, size, ss=2, labels=True):
    """A finished picture from a first canvas (used by the tests and when there's nothing saved)."""
    light, fail = start_canvas(c, today, before, commits, size, ss)
    return finish(c, light, labels, fail)


def caption(c, phone, soft=(0, 0, 0), pink=(0, 0, 0)):
    """The words on the picture, line by line, each a list of (text, colour). Desktop: the key on the left and the
    counts on the right of one line. Phone: three short lines, so nothing runs off the edge."""
    key = [("white passed", soft), (" · ", soft), ("pink failed", pink), (" · older days fade", soft)]
    count = f"{c['label']} · {c['runs']:,} runs today · {c['fails']} failed"
    genes = f"gen {c.get('generation', 0)}" + (f" · {c['dormant']} dormant" if c.get("dormant") else "")
    if phone:
        return [key, [(count, soft)], [(genes + (" genes" if c.get("dormant") else ""), soft)]]
    return [key, [(count + " · " + genes, soft)]]


CAPTION_SHADE = 235  # how dark the band under the words gets (0-255); tests/test_art.py keeps the words readable


def label(c, im):
    """The key and the counts, drawn last so the motion never smears the words."""
    W, H = im.size
    phone = W < H
    s = W / 1000 if phone else W / 1680
    d = ImageDraw.Draw(im)
    font = ImageFont.truetype(str(FONT), int((28 if phone else 23) * s))
    MAG, BASE = np.array(c["colors"]["fail"], float), np.array(c["colors"]["base"], float)
    soft = tuple(int(v * 0.6 + 214 * 0.4) for v in c["colors"]["thread"])
    pink = tuple(int(v) for v in (MAG + 255) / 2)
    pad, line = int(40 * s), int((44 if phone else 40) * s)
    lines = caption(c, phone, soft, pink)
    rows = len(lines) if phone else 1
    shade = Image.new("L", (W, H), 0)  # a soft dark band so the words read on any picture, even over white threads
    ImageDraw.Draw(shade).rectangle([0, H - rows * line - pad - int(46 * s), W, H], fill=CAPTION_SHADE)
    shade = shade.filter(ImageFilter.GaussianBlur(int(26 * s)))
    im.paste(Image.new("RGB", (W, H), tuple(int(v) for v in BASE)), (0, 0), shade)
    for k, parts in enumerate(lines):
        y = H - pad - (len(lines) - k) * line if phone else H - pad - line
        width = d.textlength("".join(t for t, _ in parts), font=font)
        x = W - pad - width if (not phone and k == 1) else pad  # desktop: key left, counts right
        for text, col in parts:
            d.text((x, y), text, font=font, fill=col, stroke_width=max(1, int(3 * s)), stroke_fill=tuple(int(v * 0.5) for v in BASE))
            x += d.textlength(text, font=font)
    mask = Image.new("L", (W, H), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, W - 1, H - 1], int(18 * s), fill=255)
    out = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    out.paste(im, (0, 0), mask)
    return out


def _read(path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _arg(argv, name, default=None):
    return argv[argv.index(name) + 1] if name in argv else default


def dna_page(genome, lineage, c=None):
    """DNA.md: every gene alive now, every gift with its giver, and the newest changes, each linked to its cause."""
    # only merged pull requests are gifts; shiny mutations and milestones are permanent too, but nobody gave them
    gifts = [x for x in genome["genes"] if x.get("permanent") and x["origin"].get("kind") == "gift"]
    other = [x for x in genome["genes"] if x.get("permanent") and x["origin"].get("kind") != "gift"]
    awake = [x for x in genome["genes"] if x["kind"] in dna.FIELD_KINDS and not x.get("permanent") and x["on"]]
    asleep = sum(1 for x in genome["genes"] if x["kind"] in dna.FIELD_KINDS and not x["on"])
    intro = ("The profile picture is painted by a genome of painting rules. Each repaint inherits it from the last "
             "one. A failed run mutates it (one change, kept only if the picture stays alive). A merged pull request "
             "from someone else adds a permanent gene: their mark stays in the art for good. A day with nothing broken "
             "puts one gene to sleep, and milestone genes sleep until their big day. Code: "
             "[paint.py](https://github.com/connabyss/connabyss/blob/main/.github/scripts/art/paint.py), "
             "[dna.py](https://github.com/connabyss/connabyss/blob/main/.github/scripts/art/dna.py).")
    stats = (f"Generation {genome['generation']} · {len(awake)} genes awake, {asleep} asleep · {len(gifts)} gifts "
             f"from {len({x['origin'].get('who') for x in gifts})} people · "
             f"{len(dna.dormant(genome))} milestone genes still dormant")
    lines = ["# The art's DNA", "", intro, "", stats, "", "## Reading the picture", "",
             "- Every thread is one bot run, carried by the currents. Pink threads failed, bright white ones are "
             "commits, the wide ribbons are the longest runs. Older days fade (half gone after 30 hours).",
             "- The black sun shows after 2 or more quiet hours today; the longer the quiet, the bigger it is. It sits "
             "right beside the brightest current on the canvas (the busiest stretch of runs), so its gravity always has "
             "threads to bend. Nothing is painted over it.",
             "- Its gravity bends the painting the way a black hole bends light: threads that pass close swing round it, "
             "and the ones that skim it gather into a thin bright ring, brightest where they pass, in their own colours.",
             "- Pink threads falling into the sun are a broken robot's newest failed run, pulled harder each hour it "
             "stays broken, so the ring turns pink where they land. Fixed, it lets go.", ""]
    if c is not None:
        broken = c.get("broken") or []
        lines += [("Right now, falling in: " + ", ".join(
            f"[{b.get('workflow', 'a robot')} ({b['repo'].split('/')[-1]})](https://github.com/{b['repo']}/actions/runs/{b['id']}),"
            f" {b['hours']:g} h" for b in broken)) if broken else "Right now nothing is broken, so nothing is falling in.",
            "" if c.get("sun") else "(No sun right now: today hasn't had 2 quiet hours yet.)", ""]
    lines += ["## Gifts (permanent)", ""]
    for x in reversed(gifts):
        o = x["origin"]
        lines.append(f"- {x['kind']} #{x['id']} from [@{o.get('who')}](https://github.com/{o.get('who')}): "
                     f"[{(o.get('title') or 'pull request').replace('[', '(').replace(']', ')')}]({o.get('url')})")
    if other:
        lines += ["", "## Rare and milestone genes (permanent)", ""]
        for x in reversed(other):
            o = x["origin"]
            what = "a rare shiny mutation from a failed run" if o.get("kind") == "shiny" else f"milestone: {o.get('label') or 'a big day'}"
            lines.append(f"- {x['kind']} #{x['id']}: [{what}]({o['url']})" if o.get("url") else f"- {x['kind']} #{x['id']}: {what}")
    sleeping = dna.dormant(genome)
    if sleeping:
        lines += ["", "## Still dormant", ""] + [f"- {m['label']} (wakes a {m['shape']})" for m in sleeping]
    lines += ["", "## Newest changes", ""]
    for e in reversed(lineage[-60:]):
        why = {"fail": "a run failed", "gift": "a gift", "quiet": "a quiet day"}.get(e["event"], e["event"])
        cause = f"[{why}]({e['url']})" if e.get("url") else why
        lines.append(f"- gen {e['gen']} · {str(e.get('at') or '')[:10]} · {cause}: {e['note']}")
    return "\n".join(lines) + "\n"


def main(argv):
    live = json.loads(Path(argv[1]).read_text(encoding="utf-8"))
    out = Path(argv[2])
    genome = _read(_arg(argv, "--genome", "")) if "--genome" in argv else None
    lineage = (_read(_arg(argv, "--lineage", "")) or []) if "--lineage" in argv else []
    gifts = (_read(_arg(argv, "--gifts", "")) or []) if "--gifts" in argv else []
    stars = (_read(_arg(argv, "--stars", "")) or {}) if "--stars" in argv else {}
    history = _read(Path(__file__).resolve().parent / "history.json")
    genome, lineage = grow(genome, lineage if genome else [], live, gifts, history, stars)
    now, today, before, commits = events(live)
    c = compose(now, today, before, commits, genome)
    for b in c["broken"]:  # name the workflow, for DNA.md's links
        names = live.get("names") or []
        b["workflow"] = names[b["name"]] if isinstance(b["name"], int) and b["name"] < len(names) else str(b["name"])
    prev = (_read(_arg(argv, "--last", "")) or {}) if "--last" in argv else {}  # last repaint's art.json
    since = when(prev["canvas_at"]) if prev.get("canvas_at") else None
    c["canvas_at"] = live["at"]
    c["painted"] = sorted(e["id"] for e in today + before if e["done"])
    for name, size in SIZES.items():
        saved = out / ("canvas.png" if name == "art.png" else "canvas-phone.png")
        saved_fail = saved.with_name(saved.stem + "-fail.png")  # the failed runs' own layer, drawn on top in pink
        old = _arg(argv, "--canvas-dir")
        light = fail = None
        # a canvas saved before the pink layer existed was painted one thread per run (the white smear): start
        # that one over from the last 24 hours instead of carrying it on; the genome carries on either way
        if since and old and (Path(old) / saved.name).exists() and (Path(old) / saved_fail.name).exists():
            im = Image.open(Path(old) / saved.name)
            if im.size == size:
                light = decode(im, int(since.timestamp()))
                fail = decode(Image.open(Path(old) / saved_fail.name), int(since.timestamp()))[..., 0]
        if light is not None:
            hours = (when(live["at"]) - since).total_seconds() / 3600
            painted = set(prev.get("painted", []))  # runs already on the canvas; a run still going waits
            fresh = [e for e in today + before if e["done"] and e["id"] not in painted]
            fresh_commits = [h for h, t in commits_at(live) if t > since]
            salt = int(since.timestamp())
            light = weather(light, hours, [c["seed"], salt])
            light = lay(light, marks(c, fresh, fresh_commits, size, salt=salt))
            fail = np.minimum(fade_fails(fail, hours) + fail_marks(c, fresh, size, salt=salt), EMAX)
        else:  # no saved canvas yet: start from the last 24 hours, as if it had been running all along
            light, fail = start_canvas(c, today, before, commits, size)
        encode(light).save(saved, optimize=True)
        encode(fail).save(saved_fail, optimize=True)
        pic = finish(c, light, fail=fail)
        pic.save(out / name, optimize=True)
        if name == "art.png":  # the Machine Room page still asks for this name; it's a still now (motion was dropped)
            pic.save(out / "art-pulse.webp", quality=88, method=4)
        else:  # the same phone picture at about a tenth of the PNG's weight, for the Machine Room on a phone
            pic.save(out / "art-phone.webp", quality=88, method=4)
    # the picture the profile and the Machine Room show: the chart recorder (pen.py), drawn by the same genome
    for name in pen.SIZES:
        pic, _ = pen.draw(live, genome, lineage, phone=name != "pen.png")
        pic.save(out / name, optimize=True)
        pic.save(out / name.replace(".png", ".webp"), quality=90, method=4)
    (out / "art.json").write_text(json.dumps(c, indent=1) + "\n", encoding="utf-8")
    (out / "genome.json").write_text(json.dumps(genome, indent=1) + "\n", encoding="utf-8")
    (out / "lineage.json").write_text(json.dumps(lineage, separators=(",", ":")) + "\n", encoding="utf-8")
    (out / "DNA.md").write_text(dna_page(genome, lineage, c), encoding="utf-8")
    print(f"{c['runs']} runs, {c['fails']} failed, {c['commits']} commits, sun {'yes' if c['sun'] else 'no'}, "
          f"generation {genome['generation']}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
