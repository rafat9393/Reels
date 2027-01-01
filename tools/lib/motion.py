"""Whether a scene moves as «الحركة» in the scene descriptions says: with each line of the voice, each thing that it names, as far as it says or
farther, measured as the scene's script moves it."""
from __future__ import annotations

import json
import math
import re
from pathlib import Path

from PIL import Image, ImageDraw

from lib.frame import FPS, W
from lib.geometry import apply, inverse, mul
from lib.script import COLOUR, LEAST, Act
from lib.stage import Element, Plan

EARLY = 0.3      # s: a move may begin so long before its line
ENOUGH = 0.9     # of how far its row says
TIP = 20         # px: a turn, a bend or a growth that takes no corner of a thing so far is not seen on a phone


def bare(plan: Plan, file: Path) -> Image.Image:
    """A small frame with its lines of text blacked out."""
    with Image.open(file) as im:
        im = im.convert("RGB")
    k, draw = im.width / W, ImageDraw.Draw(im)
    for t in plan.texts:
        w, h = t["card"]["size"]
        draw.rectangle([k * v for v in (t["x"] - w / 2, t["y"] - h / 2, t["x"] + w / 2, t["y"] + h / 2)], fill="black")
    return im


def stands(plan: Plan, e: Element, f: int) -> tuple:
    """Where what an element shows is on the stage, as a matrix; a joint or a part, as if the thing that it is of had not moved."""
    m = plan.matrix(e, f, camera=False)
    return m if not e.root else mul(mul(e.root.matrix(e.root.rest, e.root.first_piece), inverse(plan.matrix(e.root, f, camera=False))), m)


def got(plan: Plan, e: Element, a: int, b: int) -> dict[str, float]:
    """How far an element gets from where a frame finds it until another, while it is seen: px, the way of its middle; °, its own turn or bend; ×
    and ÷, how much it grows and shrinks; edge, the way of the corner of it that goes farthest."""
    out, piece = {"px": 0.0, "°": 0.0, "×": 1.0, "÷": 1.0, "edge": 0.0}, None
    for f in (f for f in range(max(a, e.start), b) if plan.seen(e, f)):
        now, s = e.at(f)
        w, h, m = now.size[0] / 2, now.size[1] / 2, stands(plan, e, f)
        ends = [m[4:], *(apply(m, (x, y)) for x in (-w, w) for y in (-h, h))]
        if now is not piece:      # what takes its place is measured from where it came
            piece, home, was = now, ends, s
        gone, grown = [math.dist(p, q) for p, q in zip(home, ends)], s["scale"] / was["scale"]
        for kind, v in (("px", gone[0]), ("°", abs(s["rotation"] - was["rotation"])), ("×", grown), ("÷", 1 / grown), ("edge", max(gone))):
            out[kind] = max(out[kind], v)
    return out


def coloured(plan: Plan, e: Element, what: str, a: int, b: int) -> float:
    """How far the script's commands take a colour of an element, up or down, from what a frame finds it at until another."""
    of = lambda filters: next((x.get(what, 0) for x in filters or [] if x.get("type") == "adjust_color"), 0)
    frame, chosen, now, out = 0, "", of(e.extra.get("filters")), 0.0
    said = []
    for *_, d in plan.commands:
        params = d.get("params", {})
        if d["cmd"] == "timeline.goto":
            frame = params.get("frame", frame)
        elif d["cmd"] == "layer.select":
            chosen = str(params.get("layer", "")).lstrip("@")
        elif d["cmd"] == "element.set_filters" and chosen == e.name:
            said.append((frame, of(params.get("filters"))))
    for frame, v in sorted(said):
        if frame <= a:
            now = v
        elif frame < b:
            out = max(out, v - now, key=abs)
    return out


def less(plan: Plan, act: Act, a: int, b: int) -> str:
    """What a row asks for and the scene does not have with its line, or nothing."""
    pieces = lambda e: {p.name for p in (e.first_piece, *(w[2] for w in e.swaps))}
    there = [e for e in plan.elements.values() if act.name in pieces(e) and e.start < b and (e.end is None or e.end > a)]
    if not there:
        return "is not on the stage then"
    far, edge, out = [got(plan, e, a, b) for e in there], 0, []
    for kind, asked in act.far:
        if kind == "to":
            if not any(a <= w[1] < b and w[2].name == asked for e in there for w in e.swaps):
                out.append(f"does not become {asked}")
            continue
        if kind in COLOUR:
            has = max((coloured(plan, e, kind, a, b) for e in there), key=lambda v: v * asked)
            short, said = has * asked < ENOUGH * asked ** 2, (f"{kind} {asked:+g}", f"{has:+g}")
        elif kind == "×":
            has = max(x["×" if asked >= 1 else "÷"] for x in far)
            has, edge = has if asked >= 1 else 1 / has, TIP
            short, said = abs(math.log(has)) < ENOUGH * abs(math.log(asked)), (f"×{asked:g}", f"×{has:.2g}")
        else:
            has, edge = max(x[kind] for x in far), TIP
            short, said = has < ENOUGH * asked, tuple(f"{v:.0f} px" if kind == "px" else f"{v:.0f}°" for v in (asked, has))
        if short:
            out.append(f"asked for {said[0]}, there is {said[1]}")
    if not out and max(x["edge"] for x in far) < edge:
        out.append(f"it turns or grows as asked, and no corner of it goes {TIP} px: a phone does not show it")
    return ", ".join(out)


def short(plan: Plan, acts: list[Act]) -> list[str]:
    """The rows of a scene's «الحركة» that it does less than, or not with their line."""
    sc, out = plan.scene, []
    starts = [0, *(sc.frame(lid) for lid in sc.lines[1:]), sc.frames]
    when = {lid: (max(a - round(EARLY * FPS), 0), b) for lid, a, b in zip(sc.lines, starts, starts[1:])}
    for act in acts:
        if why := less(plan, act, *when[act.line]):
            a, b = when[act.line]
            out.append(f"{act.line} ({a / FPS:.1f}–{b / FPS:.1f} s) {act.name}: {why}: {act.said}")
    return out


def laid(plan: Plan) -> tuple[str, str]:
    """All that a scene is made from, as it is now; and how it stands and moves, each second of it, in steps that a phone shows: two versions of it
    that say the same look the same."""
    out, sources = {}, plan.sources()
    for name, e in plan.elements.items():
        for f in (*range(0, plan.scene.frames, FPS), plan.scene.frames - 1):
            if plan.seen(e, f):
                piece, s = e.at(f)
                m = plan.matrix(e, f, camera=False)
                out.setdefault(re.sub(r"~\d+", "", name), []).append([piece.name, *(round(v / LEAST["px"]) for v in m[4:]), round(s["rotation"] / LEAST["°"]),
                                                                       round(math.log(max(e.scale * s["scale"], 0.001)) / math.log(LEAST["×"])), round(3 * s["alpha"])])
    return tuple(json.dumps(x, sort_keys=True) for x in (sources, [out, {name: said for name, said in sources.items() if name.startswith(("images/", "vectors/"))}]))
