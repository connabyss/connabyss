"""Paints the Machine Room from room.json, in the Black sun look (../sun/paint.py's grid, void and colors).

    python draw.py room.json OUT_DIR

Writes room.png (wide), room-phone.png and room-strip.png (one line for the profile README).
"""
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "sun"))
import paint as P  # noqa: E402

BAD = (240, 70, 140)
SLEEP = (90, 130, 112)
COL = {"running": P.CYA, "awake": P.CYA, "broken": BAD, "late": P.MINT, "asleep": SLEEP}
WHITE, SOFT, DIM = (236, 255, 244), (170, 220, 196), (140, 196, 170)


def headline(count):
    """'27 robots keep these projects running: 26 running, 1 broken.' with only the states that are there."""
    total = sum(count.values())
    parts = [f"{count.get('running', 0) + count.get('awake', 0)} running"]
    for k, word in (("late", "late"), ("broken", "broken"), ("asleep", "asleep")):
        if count.get(k):
            parts.append(f"{count[k]} {word}")
    return f"{total} robots keep these projects running: " + ", ".join(parts) + "."


def finish(img, layer):
    im = Image.fromarray(np.clip(img, 0, 255).astype(np.uint8)).convert("RGBA")
    g = np.asarray(layer.filter(ImageFilter.GaussianBlur(6))).astype(np.float32)
    g[..., 3] *= 0.35
    im.alpha_composite(Image.fromarray(g.astype(np.uint8)))
    im.alpha_composite(layer)
    fr = ImageDraw.Draw(im)  # the avatar's torn magenta and cyan fringe on the left edge
    fr.line([3, 30, 3, im.height * 0.4], fill=P.MAG + (120,), width=3)
    fr.line([7, im.height * 0.5, 7, im.height - 30], fill=P.CYA + (90,), width=3)
    return im.convert("RGB")


def lamp(d, x, y, state):
    c = COL[state]
    if state == "asleep":
        d.ellipse([x - 9, y - 9, x + 9, y + 9], outline=c + (255,), width=3)
    elif state == "late":
        d.ellipse([x - 11, y - 11, x + 11, y + 11], outline=c + (255,), width=4)
    else:
        d.ellipse([x - 13, y - 13, x + 13, y + 13], fill=c + (70,))
        d.ellipse([x - 8, y - 8, x + 8, y + 8], fill=c + (255,))


def groups(room):
    out = []
    for r in room["robots"]:
        if not out or out[-1][0] != r["group"]:
            out.append((r["group"], []))
        out[-1][1].append(r)
    return out


def wrap(text, f, width):
    lines, cur = [], ""
    for word in text.split():
        nxt = f"{cur} {word}".strip()
        if f.getlength(nxt) > width and cur:
            lines.append(cur)
            cur = word
        else:
            cur = nxt
    return lines + ([cur] if cur else [])


def paint_room(room, layout="wide"):
    wide = layout == "wide"
    W = 1680 if wide else 820
    x0 = 70 if wide else 40
    fs = P.font("Medium", 24 if wide else 22)
    intro = [headline(room["count"]), "Checked every hour. A broken robot files itself as a starter issue.",
             "Fix it and it goes green with your name on it."]
    if not wide:
        intro = [ln for t in intro for ln in wrap(t, fs, W - 2 * x0 - 120)]
    rowh = 58 if wide else 96
    top = 140 + 32 * len(intro) + 40
    gs = groups(room)
    H = top + len(room["robots"]) * rowh + len(gs) * 64 + 130
    img = P.grid(W, H, 48)
    R, cx, cy = (88, W - 190, 140) if wide else (56, W - 110, 120)
    img = P.void(img, P.rough_disc(W, H, cx, cy, R, 7), 4)
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    d.text((x0, 60), "MACHINE ROOM", font=P.font("Bold", 64 if wide else 54), fill=WHITE + (255,))
    for i, line in enumerate(intro):
        d.text((x0, 150 + i * 32), line, font=fs, fill=(SOFT if i == 0 else (130, 186, 160)) + (255,))
    fn, fd, fsec = P.font("Bold", 27 if wide else 30), P.font("Medium", 22 if wide else 24), P.font("Bold", 20)
    y = top
    for name, rows in gs:
        sec = name.upper()
        d.text((x0, y), sec, font=fsec, fill=P.MINT + (150,))
        d.line([x0 + fsec.getlength(sec) + 16, y + 12, W - x0, y + 12], fill=P.MINT + (45,), width=2)
        y += 44
        for r in rows:
            st = r["state"]
            lamp(d, x0 + 14, y + 16, st)
            tx = x0 + 48
            d.text((tx, y), r["name"], font=fn, fill=((240, 120, 170) if st == "broken" else WHITE) + (255,))
            status = r.get("note", st)
            scol = COL[st] if st != "running" or "fixed by" in status else P.CYA
            if wide:
                d.text((tx + 380, y + 4), r["what"], font=fd, fill=DIM + (255,))
                d.text((W - x0 - fd.getlength(status), y + 4), status, font=fd, fill=scol + (255,))
            else:
                line = status if st != "running" else f"{status} · {r['what']}"
                while fd.getlength(line) > W - tx - x0 and len(line) > 10:
                    line = line[:-2].rstrip() + "…" if not line.endswith("…") else line[:-2] + "…"
                d.text((tx, y + 40), line, font=fd, fill=(scol if st != "running" else DIM) + (255,))
            y += rowh
        y += 20
    d.text((x0, H - 90), "Robots on CH's PC sleep when he does: grey, not red.", font=fd, fill=(120, 170, 148, 255))
    d.text((x0, H - 56), f"Drawn {room['at'].replace('T', ' ').replace('Z', ' UTC')} by a GitHub Action, no AI.",
           font=fd, fill=(100, 150, 128, 255))
    return finish(img, layer)


def paint_strip(room):
    """One line for the profile: the room's state at a glance, linking to the full page."""
    W, H = 1680, 120
    img = P.grid(W, H, 40) * 0.55 + np.array([5, 18, 13], np.float32) * 0.45
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    fb, fm = P.font("Bold", 34), P.font("Medium", 26)
    d.text((40, 38), "MACHINE ROOM", font=fb, fill=WHITE + (255,))
    x = 40 + fb.getlength("MACHINE ROOM") + 50
    c = room["count"]
    bits = [("running", c.get("running", 0) + c.get("awake", 0), "running")]
    bits += [(k, c[k], k) for k in ("late", "broken", "asleep") if c.get(k)]
    for state, n, word in bits:
        lamp(d, x + 12, 58, state)
        x += 36
        t = f"{n} {word}"
        d.text((x, 42), t, font=fm, fill=COL[state] + (255,))
        x += fm.getlength(t) + 44
    more = "every robot, live →"
    d.text((W - 40 - fm.getlength(more), 42), more, font=fm, fill=SOFT + (255,))
    return finish(img, layer)


def main():
    room = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    out = Path(sys.argv[2])
    out.mkdir(parents=True, exist_ok=True)
    paint_room(room, "wide").save(out / "room.png", optimize=True)
    paint_room(room, "phone").save(out / "room-phone.png", optimize=True)
    paint_strip(room).save(out / "room-strip.png", optimize=True)
    print("painted", room["count"])


if __name__ == "__main__":
    main()
