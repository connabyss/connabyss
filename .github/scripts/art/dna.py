"""Painting DNA: a genome of painting rules that is inherited from one repaint to the next and mutated by events.

This file knows nothing about any person, repo or website. It takes a genome (plain JSON) and a list of events,
and gives back the next genome, a lineage log of what changed and why, and a phenotype: the numbers a painter
reads (flow-field waves, vortices, shear bands, ring eddies, contributor knots, palette, stroke, framing).

  event kinds   "fail"  something broke: one mutation, picked by the event's own hash
                "gift"  someone gave something (a merged pull request): a permanent new gene, credited to them
                "quiet" a whole day passed with nothing broken: one gene goes dormant (kept, can wake later)
                "milestone" a big moment the owner planted ahead of time (plant()): its sleeping gene wakes for good
  rare          about one failure in 250 gives a shiny mutation instead: a permanent spiral, marked in the lineage
  mutations     point (nudge a number), duplicate (copy a gene with changes), new (a gene from scratch),
                regulate (switch a gene on or off by mood: failures, hour, weekday), recombine (swap a trait
                between two genes), invert (flip a spin), delete (drop a gene), wake (bring back a dormant gene)
  selection     every mutation is tried on a small sample of the flow field first; if the result would be mush
                (everything parallel), noise (no direction anywhere), dead (stagnant holes) or ruled by one gene,
                it is thrown away and another mutation is tried. That keeps the art alive however long it runs.

Same genome + same events = same result, and an event already seen changes nothing, so a rerun is harmless.
"""
import copy
import hashlib
import math
from datetime import date, timedelta

import numpy as np

VERSION = 1
FIELD_KINDS = ("wave", "vortex", "shear", "ring")
GIFT_KINDS = ("knot", "ring", "dipole")
BIG_KINDS = ("spiral", "ring", "knot")  # what milestones and shiny mutations grow
SHINY_ODDS = 250
MAX_EXPRESSED = 16     # drifting field genes shown at once; the rest sleep (junk DNA that can wake again)
MIN_EXPRESSED = 5      # never fewer
MAX_GENES = 400        # oldest sleeping genes are forgotten past this (gifts never are)
MAX_PER_DAY = 8        # mutations from failures per day; a bad day can't scramble everything
TRIES = 6

# the vital signs a phenotype must keep (see vitals()); tests run years of random events against these
BANDS = {"coherence": (0.90, 1.0), "spread": (0.11, 0.65), "stagnant": (0.0, 0.08), "dominance": (0.0, 0.2)}

OPS = [("point", 34), ("duplicate", 16), ("new", 12), ("regulate", 12), ("recombine", 8), ("invert", 6),
       ("delete", 6), ("wake", 6)]


def _rng(*parts):
    h = hashlib.sha256("|".join(str(p) for p in parts).encode()).digest()
    return np.random.default_rng(int.from_bytes(h[:8], "big"))


def _r(x, n=4):
    return round(float(x), n)


# ---------------------------------------------------------------- genes

def _field_gene(kind, rng):
    if kind == "wave":
        k = rng.normal(0, 1, 2)
        k = k / (np.hypot(*k) + 1e-9) * rng.uniform(1.2, 5)
        return {"kx": _r(k[0]), "ky": _r(k[1]), "phase": _r(rng.uniform(0, 6.283)), "amp": _r(rng.uniform(0.3, 1))}
    if kind == "vortex":
        return {"x": _r(rng.uniform(0.05, 0.95)), "y": _r(rng.uniform(0.08, 0.92)),
                "spin": _r(rng.choice([-1, 1]) * rng.uniform(0.25, 0.8)), "radius": _r(rng.uniform(0.04, 0.14))}
    if kind == "shear":
        return {"angle": _r(rng.uniform(-0.9, 0.9)), "offset": _r(rng.uniform(-0.4, 0.4)),
                "width": _r(rng.uniform(0.03, 0.1)), "slide": _r(rng.choice([-1, 1]) * rng.uniform(0.2, 0.6))}
    if kind == "ring":
        return {"x": _r(rng.uniform(0.08, 0.92)), "y": _r(rng.uniform(0.1, 0.9)),
                "radius": _r(rng.uniform(0.04, 0.12)), "spin": _r(rng.choice([-1, 1]) * rng.uniform(0.3, 0.8))}
    raise ValueError(kind)


LIMITS = {  # every number a gene can hold stays inside these, so no mutation can leave the style
    "kx": (-6, 6), "ky": (-6, 6), "phase": (0, 6.283), "amp": (0.1, 1.2), "x": (0.02, 0.98), "y": (0.04, 0.96),
    "spin": (-1, 1), "radius": (0.03, 0.18), "angle": (-1.4, 1.4), "offset": (-0.5, 0.5), "width": (0.02, 0.14),
    "slide": (-0.8, 0.8), "mint": (0, 1), "white": (0.6, 1.6), "fail": (0.6, 1.5), "cyan": (0, 1),
    "gain": (0.75, 1.35), "sheen": (0.25, 0.95), "taper": (0.9, 1.9), "grain": (2.5, 6.5), "tilt": (-0.5, 0.5),
    "scale": (0.75, 1.4), "sun": (-0.25, 0.25), "fold": (0, 1),
}


def _clamp(key, v):
    lo, hi = LIMITS.get(key, (-1e9, 1e9))
    if key == "phase":
        return _r(v % 6.283)
    return _r(min(hi, max(lo, v)))


def plant(g, specs):
    """Plant milestone genes that sleep until their event arrives: [{"key", "label", "shape"}]. Planting the same
    key twice does nothing, so the owner can add new milestones at any time."""
    have = {m["key"] for m in g.setdefault("milestones", [])}
    for sp in specs:
        if sp["key"] not in have:
            g["milestones"].append({"key": sp["key"], "label": sp["label"], "shape": sp.get("shape", "spiral"),
                                    "woke": False})
    return g


def dormant(g):
    return [m for m in g.get("milestones", []) if not m["woke"]]


def genesis(seed):
    """The first genome: a handful of waves, one of each other field kind, and the three single traits."""
    for attempt in range(50):  # draw until the first genome is itself healthy
        g = _genesis(seed, attempt)
        if healthy(vitals(express(g))):
            return g
    return g


def _genesis(seed, attempt):
    rng = _rng("genesis", seed, attempt) if attempt else _rng("genesis", seed)
    g = {"version": VERSION, "seed": seed, "generation": 0, "next_id": 1, "genes": [], "seen": [],
         "day": None, "day_fails": 0, "day_mutations": 0}
    for kind in ["wave"] * 6 + ["vortex", "shear", "ring"]:
        _add(g, kind, _field_gene(kind, rng), {"kind": "genesis"})
    _add(g, "palette", {"mint": 0.0, "white": 1.0, "fail": 1.0, "cyan": 1.0}, {"kind": "genesis"})
    _add(g, "stroke", {"gain": 1.0, "sheen": 0.65, "taper": 1.3, "grain": 4.5}, {"kind": "genesis"})
    _add(g, "frame", {"tilt": 0.0, "scale": 1.0, "sun": 0.0, "fold": 0.3}, {"kind": "genesis"})
    return g


def _add(g, kind, params, origin, permanent=False, when=None):
    gene = {"id": g["next_id"], "kind": kind, "params": params, "born": g["generation"], "origin": origin,
            "on": True}
    if permanent:
        gene["permanent"] = True
    if when:
        gene["when"] = when
    g["next_id"] += 1
    g["genes"].append(gene)
    return gene


def _drifters(g, on=None):
    return [x for x in g["genes"] if x["kind"] in FIELD_KINDS and not x.get("permanent")
            and (on is None or x["on"] == on)]


def _single(g, kind):
    return next(x for x in g["genes"] if x["kind"] == kind)


# ---------------------------------------------------------------- mutations

def _mutate(g, op, rng):
    """Apply one mutation in place. Returns (gene id, plain note) or None if it can't apply."""
    drift_on = _drifters(g, True)
    if op == "point":
        pool = drift_on + [_single(g, k) for k in ("palette", "stroke", "frame")]
        gene = pool[rng.integers(len(pool))]
        key = sorted(gene["params"])[rng.integers(len(gene["params"]))]
        lo, hi = LIMITS.get(key, (-1, 1))
        old = gene["params"][key]
        gene["params"][key] = _clamp(key, old + rng.normal(0, 0.18) * (hi - lo))
        return gene["id"], f"{gene['kind']} {key} {old} -> {gene['params'][key]}"
    if op == "duplicate" and drift_on:
        src = drift_on[rng.integers(len(drift_on))]
        params = {k: _clamp(k, v + rng.normal(0, 0.12) * (LIMITS[k][1] - LIMITS[k][0]))
                  for k, v in src["params"].items()}
        gene = _add(g, src["kind"], params, {"kind": "copy", "of": src["id"]})
        return gene["id"], f"copied {src['kind']} #{src['id']}"
    if op == "new":
        kind = FIELD_KINDS[rng.integers(len(FIELD_KINDS))]
        gene = _add(g, kind, _field_gene(kind, rng), {"kind": "new"})
        return gene["id"], f"new {kind}"
    if op == "regulate" and drift_on:
        gene = drift_on[rng.integers(len(drift_on))]
        which = rng.integers(4)
        if which == 0:
            when = {"fails_at_least": int(rng.integers(1, 6))}
        elif which == 1:
            a = int(rng.integers(0, 24))
            when = {"hours": [a, (a + int(rng.integers(4, 12))) % 24]}
        elif which == 2:
            when = {"weekdays": sorted({int(d) for d in rng.integers(0, 7, 3)})}
        else:
            when = None  # a switch can also be removed
        if when is None and "when" in gene:
            del gene["when"]
            return gene["id"], f"{gene['kind']} #{gene['id']} always on again"
        if when is None:
            return None
        gene["when"] = when
        return gene["id"], f"{gene['kind']} #{gene['id']} now shows only when {_say(when)}"
    if op == "recombine":
        same = {}
        for x in drift_on:
            same.setdefault(x["kind"], []).append(x)
        pairs = [v for v in same.values() if len(v) >= 2]
        if not pairs:
            return None
        group = pairs[rng.integers(len(pairs))]
        a, b = (group[i] for i in rng.choice(len(group), 2, replace=False))
        key = sorted(a["params"])[rng.integers(len(a["params"]))]
        a["params"][key], b["params"][key] = b["params"][key], a["params"][key]
        return a["id"], f"{a['kind']} #{a['id']} and #{b['id']} swapped {key}"
    if op == "invert":
        spinners = [x for x in drift_on if "spin" in x["params"] or "slide" in x["params"]]
        if not spinners:
            return None
        gene = spinners[rng.integers(len(spinners))]
        key = "spin" if "spin" in gene["params"] else "slide"
        gene["params"][key] = -gene["params"][key]
        return gene["id"], f"{gene['kind']} #{gene['id']} turns the other way"
    if op == "delete" and len(drift_on) > MIN_EXPRESSED:
        gene = drift_on[rng.integers(len(drift_on))]
        g["genes"].remove(gene)
        return gene["id"], f"dropped {gene['kind']} #{gene['id']}"
    if op == "wake":
        asleep = _drifters(g, False)
        if not asleep:
            return None
        gene = asleep[rng.integers(len(asleep))]
        gene["on"] = True
        return gene["id"], f"woke {gene['kind']} #{gene['id']}"
    return None


def _say(when):
    if "fails_at_least" in when:
        n = when["fails_at_least"]
        return f"{n}+ things failed today" if n > 1 else "something failed today"
    if "hours" in when:
        return f"the clock is between {when['hours'][0]}:00 and {when['hours'][1]}:00"
    days = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
    return "it's " + "/".join(days[d] for d in when["weekdays"])


def _tidy(g):
    """Keep at most MAX_EXPRESSED drifters awake (the oldest fall asleep) and forget the oldest sleepers."""
    awake = _drifters(g, True)
    for gene in sorted(awake, key=lambda x: x["born"])[:max(0, len(awake) - MAX_EXPRESSED)]:
        gene["on"] = False
    while len(g["genes"]) > MAX_GENES:
        asleep = sorted(_drifters(g, False), key=lambda x: x["born"])
        if not asleep:
            break
        g["genes"].remove(asleep[0])


# ---------------------------------------------------------------- expression

def _active(gene, mood):
    if not gene["on"]:
        return False
    when = gene.get("when")
    if not when:
        return True
    if "fails_at_least" in when:
        return mood.get("fails", 0) >= when["fails_at_least"]
    if "hours" in when:
        a, b = when["hours"]
        h = mood.get("hour", 12)
        return a <= h < b if a < b else (h >= a or h < b)
    return mood.get("weekday", 0) in when["weekdays"]


def express(g, mood=None):
    """The phenotype: what the painter draws with. mood = {"fails", "hour", "weekday"} for switched genes."""
    mood = mood or {}
    p = {"waves": [], "vortices": [], "shears": [], "rings": [], "gifts": []}
    for gene in g["genes"]:
        if gene["kind"] not in FIELD_KINDS or gene.get("permanent") or not _active(gene, mood):
            continue
        q = gene["params"]
        if gene["kind"] == "wave":
            p["waves"].append((q["kx"], q["ky"], q["phase"], q["amp"]))
        elif gene["kind"] == "vortex":
            p["vortices"].append((q["x"], q["y"], q["spin"], q["radius"]))
        elif gene["kind"] == "shear":
            p["shears"].append((q["angle"], q["offset"], q["width"], q["slide"]))
        else:
            p["rings"].append((q["x"], q["y"], q["radius"], q["spin"]))
    gifts = [x for x in g["genes"] if x.get("permanent") and x["origin"].get("kind") == "gift"]
    k = (12 / len(gifts)) ** 0.25 if len(gifts) > 12 else 1.0  # many gifts share the stage, gently
    for gene in (x for x in g["genes"] if x.get("permanent")):
        q = gene["params"]
        kk = k if gene["origin"].get("kind") == "gift" else 1.0  # milestones and shinies stay big
        p["gifts"].append({"id": gene["id"], "kind": gene["kind"], "x": q["x"], "y": q["y"], "radius": q["radius"],
                           "spin": _r(q["spin"] * kk), "who": gene["origin"].get("who"),
                           "url": gene["origin"].get("url")})
    for kind in ("palette", "stroke", "frame"):
        p[kind] = dict(_single(g, kind)["params"])
    return p


def velocity(p, x, y, aspect=1680 / 760, parts=False):
    """The phenotype's flow at points x, y (0..1 across, 0..1 down). The painter and the vital signs share it.
    Every term is a swirl or a slide, so threads bend smoothly instead of piling up."""
    X, Y = x * aspect, y
    tilt = p["frame"]["tilt"]
    base = (np.full_like(x, math.cos(tilt)), np.full_like(x, math.sin(tilt)))
    terms = []
    sc = p["frame"]["scale"]
    for kx, ky, ph, amp in p["waves"]:
        nk = math.hypot(kx, ky) + 1e-9
        c = np.cos((kx * X + ky * Y) * sc * 6.283 / aspect + ph) * amp * 0.55
        terms.append([c * ky / nk, -c * kx / nk])

    def swirl(cx, cy, spin, radius, ring=False):
        dx, dy = X - cx * aspect, Y - cy
        r = np.sqrt(dx * dx + dy * dy) + 1e-6
        if ring:  # swirl strongest on a circle, calm in the middle: an eddy with an eye
            prof = np.exp(-((r - radius) / (radius * 0.45)) ** 2)
        else:     # a soft-cored vortex
            prof = (1 - np.exp(-(r / radius) ** 2)) * radius / r
        return [-dy / r * prof * spin * 1.4, dx / r * prof * spin * 1.4]

    for cx, cy, spin, rad in p["vortices"]:
        terms.append(swirl(cx, cy, spin, rad))
    for cx, cy, rad, spin in p["rings"]:
        terms.append(swirl(cx, cy, spin, rad, ring=True))
    for ang, off, wid, slide in p["shears"]:
        ux, uy = math.cos(ang), math.sin(ang)
        d = (X - aspect / 2) * -uy + (Y - 0.5) * ux - off
        prof = np.exp(-(d / wid) ** 2) * slide * 1.2
        terms.append([prof * ux, prof * uy])
    for gf in p["gifts"]:
        if gf["kind"] == "spiral":  # a vortex that also draws the threads inward: arms instead of circles
            t = swirl(gf["x"], gf["y"], gf["spin"], gf["radius"])
            dx, dy = X - gf["x"] * aspect, Y - gf["y"]
            r = np.sqrt(dx * dx + dy * dy) + 1e-6
            pull = (1 - np.exp(-(r / gf["radius"]) ** 2)) * gf["radius"] / r * abs(gf["spin"]) * 0.5
            terms.append([t[0] - dx / r * pull, t[1] - dy / r * pull])
        elif gf["kind"] == "dipole":  # a source and a sink side by side: threads bow through like a lens
            t = swirl(gf["x"] - gf["radius"] * 0.5, gf["y"], gf["spin"], gf["radius"] * 0.7)
            u = swirl(gf["x"] + gf["radius"] * 0.5, gf["y"], -gf["spin"], gf["radius"] * 0.7)
            terms.append([t[0] + u[0], t[1] + u[1]])
        else:
            terms.append(swirl(gf["x"], gf["y"], gf["spin"], gf["radius"], ring=gf["kind"] == "ring"))
    vx = base[0] + sum(t[0] for t in terms)
    vy = base[1] + sum(t[1] for t in terms)
    if parts:
        return vx, vy, terms
    return vx, vy


def vitals(p):
    """Measure a phenotype on a coarse grid: is it alive (flowing, varied) or mush, noise or dead?
      coherence  how much neighbouring directions agree (low = noise: threads would scribble)
      stagnant   share of the canvas where the flow nearly stops (threads would clot there)
      spread     how much the direction changes across the whole canvas (0 = every thread parallel, mush)
    dominance  the biggest share of the motion owed to one single gene"""
    gy, gx = np.mgrid[0:44, 0:96]
    x, y = (gx + 0.5) / 96, (gy + 0.5) / 44
    vx, vy, terms = velocity(p, x, y, parts=True)
    sp = np.sqrt(vx * vx + vy * vy) + 1e-9
    ux, uy = vx / sp, vy / sp
    k = 4
    bx = ux[:44 // k * k, :96 // k * k].reshape(44 // k, k, 96 // k, k).mean(axis=(1, 3))
    by = uy[:44 // k * k, :96 // k * k].reshape(44 // k, k, 96 // k, k).mean(axis=(1, 3))
    coherence = float(np.mean(np.sqrt(bx * bx + by * by)))
    spread = 1 - float(np.hypot(ux.mean(), uy.mean()))  # 0 = every thread parallel across the whole canvas
    stagnant = float(np.mean(sp < 0.2 * np.median(sp)))
    energy = [float(np.mean(t[0] ** 2 + t[1] ** 2)) for t in terms]
    total = sum(energy) + 1.0  # the steady stream counts too
    dominance = max(energy) / total if energy else 0.0
    return {"coherence": round(coherence, 4), "spread": round(spread, 4), "stagnant": round(stagnant, 4), "dominance": round(dominance, 4)}


def healthy(v):
    return all(lo <= v[k] <= hi for k, (lo, hi) in BANDS.items())


# ---------------------------------------------------------------- colour schemes

SCHEMES = {  # base (background), thread, bright (highlights), fail, fringe; a gene only mixes between these
    "black-sun": ["#030e0a", "#c4eed6", "#f4fffa", "#de2878", "#28d6e2"],
    "ember": ["#0d0604", "#f0b48a", "#fff3e6", "#ff3b30", "#ffcc4d"],
    "ink": ["#f3efe6", "#1d2a3a", "#000000", "#c0392b", "#2e86ab"],
}


def _hex(c):
    c = c.lstrip("#")
    return [int(c[i:i + 2], 16) for i in (0, 2, 4)]


def scheme(spec="black-sun"):
    """A colour scheme: a preset name, a list of five hex colours, or {"image": path} to take them from a
    picture (an avatar): its darkest colour becomes the background, the most common bright one the threads."""
    if isinstance(spec, str):
        spec = SCHEMES[spec]
    if isinstance(spec, dict):
        spec = _from_image(spec["image"])
    if len(spec) != 5:
        raise ValueError("a colour scheme has five colours: base, thread, bright, fail, fringe")
    return dict(zip(("base", "thread", "bright", "fail", "fringe"), (_hex(c) if isinstance(c, str) else list(c)
                                                                      for c in spec)))


def _from_image(path):
    from PIL import Image
    im = Image.open(path).convert("RGB").resize((96, 96)).quantize(8, method=Image.Quantize.MEDIANCUT)
    pal = im.getpalette()[:24]
    counts = sorted(im.getcolors(), reverse=True)
    cols = [pal[i * 3:i * 3 + 3] for _, i in counts]
    lum = lambda c: 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]
    sat = lambda c: max(c) - min(c)
    base = min(cols, key=lum)
    base = [int(v * 0.35) for v in base]  # backgrounds stay dark so threads glow
    bright = [c for c in cols if lum(c) > 90] or [[230, 240, 235]]
    thread = bright[0]
    loud = sorted(cols, key=sat, reverse=True)
    fail = next((c for c in loud if c != thread), [222, 40, 120])
    fringe = next((c for c in loud if c not in (thread, fail)), [40, 214, 226])
    hi = [min(255, int(v * 0.4 + 255 * 0.6)) for v in thread]
    return [base, thread, hi, fail, fringe]


def colours(sch, p):
    """The scheme as the palette gene mixes it: threads lean toward the fringe colour and fringes toward the
    threads. (The gene's white and fail numbers are brightness, which the painter applies.) Every colour stays a
    blend of the scheme's own."""
    mix = lambda a, b, t: [round(x + (y - x) * t, 1) for x, y in zip(a, b)]
    q = p["palette"]
    return {"base": sch["base"], "thread": mix(sch["thread"], sch["fringe"], 0.3 * q["mint"]),
            "bright": sch["bright"], "fail": sch["fail"],
            "fringe": mix(sch["fringe"], sch["thread"], 0.4 * (1 - q["cyan"]))}


# ---------------------------------------------------------------- stepping

def _day(at):
    return at[:10]


def step(genome, events, today=None):
    """Feed events (oldest first) to a genome. Returns (new genome, lineage entries).
    An event: {"kind": "fail"|"gift", "key": unique id, "at": ISO time (local day first 10 chars), "url": link,
    and for gifts "who", "title" and "shape" (one of GIFT_KINDS) plus "anchor" (a stable string per giver)}.
    today = local date string; whole days between the last one seen and today with no failure become "quiet"."""
    g = copy.deepcopy(genome)
    seen = set(g["seen"])
    log = []
    for ev in sorted(events, key=lambda e: (e["at"], str(e["key"]))):
        if ev["key"] in seen:
            continue
        log += _roll_days(g, _day(ev["at"]))
        seen.add(ev["key"])
        g["seen"].append(ev["key"])
        if ev["kind"] == "gift":
            log.append(_gift(g, ev))
        elif ev["kind"] == "milestone":
            entry = _milestone(g, ev)
            if entry:
                log.append(entry)
        elif ev["kind"] == "fail":
            g["day_fails"] += 1
            if g["day_mutations"] < MAX_PER_DAY:
                entry = _evolve(g, ev)
                if entry:
                    g["day_mutations"] += 1
                    log.append(entry)
    if today:
        log += _roll_days(g, today)
    g["seen"] = g["seen"][-5000:]
    return g, log


def _roll_days(g, day):
    log = []
    if g["day"] is None:
        g["day"] = g["born"] = day
        return log
    while g["day"] < day:
        if g["day_fails"] == 0:
            log.append(_quiet(g, g["day"]))
        nxt = (date.fromisoformat(g["day"]) + timedelta(days=1)).isoformat()
        g["day"], g["day_fails"], g["day_mutations"] = nxt, 0, 0
    return [x for x in log if x]


def _entry(g, ev, op, gene, note, v=None):
    g["generation"] += 1
    e = {"gen": g["generation"], "at": ev.get("at"), "event": ev["kind"], "op": op, "gene": gene, "note": note}
    for k in ("url", "who", "title"):
        if ev.get(k):
            e[k] = ev[k]
    if v:
        e["vitals"] = v
    return e


def _big_gene(g, ev, shape, rng, origin):
    params = {"x": _r(rng.uniform(0.25, 0.75)), "y": _r(rng.uniform(0.25, 0.75)), "radius": _r(rng.uniform(0.15, 0.2)),
              "spin": _r(rng.choice([-1, 1]) * rng.uniform(1.3, 1.5))}  # strong enough to curl the threads into arms
    trial = copy.deepcopy(g)
    _add(trial, shape, params, origin, permanent=True)
    for _ in range(TRIES):  # big genes must keep the picture alive too: move it until it does
        if healthy(vitals(express(trial))):
            break
        trial["genes"][-1]["params"]["x"] = _r(rng.uniform(0.15, 0.85))
        trial["genes"][-1]["params"]["radius"] = _r(trial["genes"][-1]["params"]["radius"] * 0.85)
        trial["genes"][-1]["params"]["spin"] = _r(trial["genes"][-1]["params"]["spin"] * 0.9)
    g.clear()
    g.update(trial)
    return g["genes"][-1]


def _milestone(g, ev):
    m = next((m for m in dormant(g) if m["key"] == ev["key"]), None)
    if m is None:
        return None
    m["woke"] = True
    rng = _rng(g["seed"], "milestone", ev["key"])
    gene = _big_gene(g, ev, m["shape"], rng, {"kind": "milestone", "label": m["label"], "url": ev.get("url"),
                                               "at": ev.get("at")})
    pal = _single(g, "palette")["params"]  # and the colours shift for good: every milestone leaves a tint
    pal["mint"] = _clamp("mint", pal["mint"] + 0.35)
    pal["white"] = _clamp("white", pal["white"] + 0.1)
    return _entry(g, ev, "milestone", gene["id"], f"woke for good: {m['label']} ({m['shape']}, and a lasting tint)")


def _evolve(g, ev):
    rng = _rng(g["seed"], ev["key"])
    if rng.integers(SHINY_ODDS) == 0:
        gene = _big_gene(g, ev, "spiral", rng, {"kind": "shiny", "url": ev.get("url"), "at": ev.get("at")})
        gene["shiny"] = True
        return _entry(g, ev, "shiny", gene["id"], "a rare shiny mutation: a permanent spiral")
    names, weights = zip(*OPS)
    weights = np.array(weights, float) / sum(weights)
    for _ in range(TRIES):
        op = names[rng.choice(len(names), p=weights)]
        trial = copy.deepcopy(g)
        done = _mutate(trial, op, rng)
        if not done:
            continue
        _tidy(trial)
        v = vitals(express(trial, {"fails": 0}))
        v2 = vitals(express(trial, {"fails": 9}))  # it must stay alive on a bad day too
        if healthy(v) and healthy(v2):
            g.clear()
            g.update(trial)
            return _entry(g, ev, op, done[0], done[1], v)
    return _entry(g, ev, "rejected", None, "every mutation tried would have hurt the picture; kept as it was")


def _gift(g, ev):
    rng = _rng(g["seed"], "gift", ev["key"])
    home = _rng("anchor", ev.get("anchor") or ev.get("who") or ev["key"])  # one giver's genes gather together
    ax, ay = home.uniform(0.1, 0.9), home.uniform(0.14, 0.86)
    mine = [x for x in g["genes"] if x.get("permanent") and x["origin"].get("anchor") == ev.get("anchor")]
    ang = rng.uniform(0, 6.283)
    dist = 0.0 if not mine else 0.05 + 0.025 * math.sqrt(len(mine))  # repeat givers grow a constellation
    shape = ev.get("shape") if ev.get("shape") in GIFT_KINDS else GIFT_KINDS[rng.integers(len(GIFT_KINDS))]
    params = {"x": _clamp("x", ax + math.cos(ang) * dist / (1680 / 760)), "y": _clamp("y", ay + math.sin(ang) * dist),
              "radius": _r(rng.uniform(0.035, 0.07)), "spin": _r(rng.choice([-1, 1]) * rng.uniform(0.35, 0.6))}
    origin = {"kind": "gift", "who": ev.get("who"), "url": ev.get("url"), "title": ev.get("title"),
              "anchor": ev.get("anchor"), "at": ev.get("at")}
    gene = _add(g, shape, params, origin, permanent=True)
    return _entry(g, ev, "gift", gene["id"], f"permanent {shape} from {ev.get('who')}")


def _quiet(g, day):
    awake = sorted(_drifters(g, True), key=lambda x: x["id"])
    if len(awake) <= MIN_EXPRESSED:
        return None
    rng = _rng(g["seed"], "quiet", day)
    gene = awake[rng.integers(len(awake))]
    gene["on"] = False
    return _entry(g, {"kind": "quiet", "at": day}, "sleep", gene["id"],
                  f"a day with nothing broken: {gene['kind']} #{gene['id']} fell asleep")
