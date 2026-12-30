"""A scene's motion on one line of time: its frames, what the voice says, how much of the picture changes, and what each element does."""
from __future__ import annotations

import math
import re
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from lib import sheets
from lib.frame import FPS, H, W
from lib.geometry import apply
from lib.script import shown
from lib.stage import Plan, newest_script

LEFT, WIDE, LANE = 230, 1650, 34      # px of the picture: its names, all of it, and each element's row
STEP = 2                              # frames between the two that are compared: 1/15 s
MOST, FAR = 0.5, 300                  # a full row: this share of the picture changed in a step, and a move this many px long
MARK, GRID, QUIET = "#6FA8F5", "#3A3148", "#A79FB5"


def bare(plan: Plan, file: Path) -> Image.Image:
    """A small frame with its lines of text blacked out."""
    with Image.open(file) as im:
        im = im.convert("RGB")
    k, draw = im.width / W, ImageDraw.Draw(im)
    for t in plan.texts:
        w, h = t["card"]["size"]
        draw.rectangle([k * v for v in (t["x"] - w / 2, t["y"] - h / 2, t["x"] + w / 2, t["y"] + h / 2)], fill="black")
    return im


def share(plan: Plan, small: list[Path]) -> list[float]:
    """Of each frame, how much of the picture is other than 1/15 s before it."""
    seen = [np.asarray(bare(plan, f).convert("L"), np.int16) for f in small]
    return [0.0] * STEP + [float((np.abs(b - a) > 12).mean()) for a, b in zip(seen, seen[STEP:])]


def far(ends: list[tuple], way: list) -> float:
    """How far the corners of something go from one matrix to the next, on average."""
    return sum(math.dist(apply(a, e), apply(b, e)) for a, b in zip(way, way[1:]) for e in ends) / len(ends)


def rows(plan: Plan) -> dict[str, dict]:
    """What each element does, copies together: when it is on the stage, its moves with how far each goes, and its swaps. A place and a
    joint that do not move are left out. And how far the camera takes what stands at each depth, the nearest first."""
    out: dict[str, dict] = {}
    for e in plan.elements.values():
        if not e.moves and (e.piece.joint or not e.piece.part and not e.parent):
            continue
        r = out.setdefault(re.sub(r"[:~]\d+", "", e.name), {"on": [], "moves": [], "swaps": []})
        r["on"].append((e.start, e.end or plan.scene.frames))
        r["swaps"] += [w[1] for w in e.swaps]
        for _, f0, f1, start, end, _ in e.moves:
            piece = e.at(f0)[0]
            w, h = piece.size[0] / 2, piece.size[1] / 2
            count = int(abs(end["rotation"] - start["rotation"]) // 90) + 1      # a turn is as long as its way round
            way = [e.matrix({k: start[k] + (end[k] - start[k]) * i / count for k in start}, piece) for i in range(count + 1)]
            r["moves"].append((f0, f1, far([(x, y) for x in (-w, w) for y in (-h, h)], way)))
    if plan.camera_moves:
        stands = plan.distances()
        for px, names in stands.items():
            out[f"camera: {', '.join(names)}" if len(stands) > 1 else "camera"] = {
                "on": [(0, plan.scene.frames)], "moves": [(f0, f1, plan.carried(px, f0, f1)) for _, f0, f1, *_ in plan.camera_moves], "swaps": []}
    return out


def picture(plan: Plan, small: list[Path]) -> Image.Image:
    sc, lanes, changed = plan.scene, rows(plan), share(plan, small)
    x = lambda f: LEFT + (WIDE - LEFT - 20) * f / sc.frames
    count = max(2, min(sc.frames // 5, (WIDE - LEFT - 20) // 118))
    cell = (WIDE - LEFT - 20) // count
    high, tall = round((cell - 6) * H / W), 120
    said, area, first = 14 + high + 34, 14 + high + 92, 14 + high + 92 + tall + 30
    out = Image.new("RGB", (WIDE, first + LANE * len(lanes) + 14), sheets.BACK)
    draw = ImageDraw.Draw(out)
    write = lambda at, text, size=16, fill=sheets.PLAIN, anchor="lm": draw.text(at, text, fill=fill, font=sheets.font(size), anchor=anchor)
    for s in range(int(sc.length) + 1):
        draw.line([x(s * FPS), 14 + high + 4, x(s * FPS), out.height - 10], fill=GRID)
        write((x(s * FPS) + 4, 14 + high + 14), f"{s} s", 14, QUIET)
    for i in range(count):
        with Image.open(small[min(round((i + 0.5) * sc.frames / count), len(small) - 1)]) as im:
            out.paste(im.convert("RGB").resize((cell - 6, high), Image.LANCZOS), (LEFT + i * cell + 3, 14))
    write((14, said + 14), "the voice")
    for lid in sc.lines:
        a, b = (x(min(max(v, 0) * FPS, sc.frames)) for v in sc.voice[lid][:2])
        draw.rectangle([a + 1, said, b - 1, said + 28], outline=QUIET)
        write(((a + b) / 2, said + 14), sheets.fit_text(draw, shown(newest_script(sc.video).lines[lid].text), int(b - a) - 12, 16), anchor="mm")
    write((14, area + tall / 2 - 10), "the picture changes")
    write((14, area + tall / 2 + 12), f"0–{MOST:.0%} of it in 1/15 s", 14, QUIET)
    draw.polygon([(x(0), area + tall), *((x(f), area + tall - tall * min(v / MOST, 1)) for f, v in enumerate(changed)), (x(sc.frames), area + tall)], fill=MARK)
    draw.line([x(0), area + tall, x(sc.frames), area + tall], fill=QUIET)
    for i, (name, r) in enumerate(lanes.items()):
        y = first + LANE * (i + 1) - 6
        write((14, y - 10), sheets.fit_text(draw, name, LEFT - 24, 16))
        for a, b in r["on"]:
            draw.line([x(a), y, x(b), y], fill=QUIET)
        for f0, f1, px in r["moves"]:
            up = max(1, (LANE - 10) * min(px / FAR, 1))
            draw.rectangle([x(f0) + 1, y - up, max(x(f1) - 1, x(f0) + 2), y], fill=MARK)
            alone = sum(a < f1 and f0 < b for a, b, _ in r["moves"]) == 1      # not a copy among others that move then
            if alone and x(f1) - x(f0) > draw.textlength(label := f"{px:.0f} px", font=sheets.font(14)) + 6:
                write(((x(f0) + x(f1)) / 2, y - (up / 2 if up > 15 else up + 8)), label, 14, sheets.BACK if up > 15 else sheets.PLAIN, "mm")
        for f in r["swaps"]:
            draw.polygon([(x(f) - 6, y), (x(f), y - 9), (x(f) + 6, y), (x(f), y + 5)], fill=sheets.NAME)
    return out
