"""Whether a scene moves as its rows of «الحركة» say and as long as it is spoken, as the scene's script moves it: each row with its line of the
voice, something seen to move at every time, and what stands on a thing still on it."""
from __future__ import annotations

import json
import math
import re
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter

from lib.frame import FPS, H, W
from lib.geometry import apply, inverse, mul
from lib.script import COLOUR, LEAST, Act
from lib.stage import Element, Plan

EARLY = 0.3      # s: a move may begin so long before its line
STILL = 2.0      # s: while nothing goes as far as a phone shows (LEAST) in so long, the scene stands still
TOUCH = 12       # px between a thing and what it stands on, and it is still on it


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


def filters(plan: Plan) -> dict[str, list[tuple[int, list]]]:
    """The filters that the script's commands give an element, each with its frame, in the order of their time."""
    frame, chosen, out = 0, "", {}
    for *_, d in plan.commands:
        params = d.get("params", {})
        if d["cmd"] == "timeline.goto":
            frame = params.get("frame", frame)
        elif d["cmd"] == "layer.select":
            chosen = str(params.get("layer", "")).lstrip("@")
        elif d["cmd"] == "element.set_filters":
            out.setdefault(chosen, []).append((frame, params.get("filters") or []))
    return {name: sorted(said, key=lambda x: x[0]) for name, said in out.items()}


def coloured(plan: Plan, e: Element, what: str, a: int, b: int) -> float:
    """How far the script's commands take a colour of an element, up or down, from what a frame finds it at until another."""
    of = lambda said: next((x.get(what, 0) for x in said or [] if x.get("type") == "adjust_color"), 0)
    now, out = of(e.extra.get("filters")), 0.0
    for frame, v in ((frame, of(said)) for frame, said in filters(plan).get(e.name, [])):
        if frame <= a:
            now = v
        elif frame < b:
            out = max(out, v - now, key=abs)
    return out


def done(plan: Plan, act: Act, a: int, b: int) -> tuple[str, float]:
    """What a row says and the scene does not do with its line, or that a phone does not show what it does, or nothing; and how many px its thing goes
    where it goes farthest, or all that it takes to be seen where a colour changes."""
    least, size = LEAST["px"], act.size
    small = lambda px, by: px < least and all(by.get(kind, 0) < LEAST[kind] for kind in ("°", "×"))
    unseen = lambda px: f"goes {px:.0f} px where it goes farthest: a phone does not show it under {least}"
    if waits := [px for x, f0, f1, px in plan.waiting if x in (act.name, act.name.partition(".")[0]) and f0 < b and f1 > a]:
        return unseen(max(waits)) if size and small(max(waits), size) else "", max(waits)
    pieces = lambda e: {p.name for p in (e.first_piece, *(w[2] for w in e.swaps))}
    there = [e for e in plan.elements.values() if act.name in pieces(e) and e.start < b and (e.end is None or e.end > a)]
    if not there:
        return "is not on the stage then", 0
    out, ways = [], [got(plan, e, a, b) for e in there]
    far = {kind: max(x[kind] for x in ways) for kind in ways[0]}
    for kind, asked in act.far:
        if kind == "to":
            if not any(a <= w[1] < b and w[2].name == asked for e in there for w in e.swaps):
                out.append(f"does not become {asked}")
        elif kind in COLOUR:
            if max(coloured(plan, e, kind, a, b) * math.copysign(1, asked) for e in there) < LEAST[kind]:
                out.append(f"its {kind} does not change so")
            else:
                far["edge"] = max(far["edge"], least)
        elif far["÷" if kind == "×" and asked < 1 else "px" if kind in "xy" else kind] < 0.95 * min(LEAST["px" if kind in "xy" else kind], max(asked, 1 / asked) if kind == "×" else abs(asked)):
            out.append("does not go" if kind in "xy" else "does not turn" if kind == "°" else f"does not {'shrink' if asked < 1 else 'grow'}")
    if size and not out and small(far["edge"], {"°": far["°"], "×": max(far["×"], far["÷"])}):
        out.append(unseen(far["edge"]))
    return ", ".join(dict.fromkeys(out)), far["edge"]


def short(plan: Plan, acts: list[Act]) -> list[str]:
    """The rows of a scene's «الحركة» that it does not do with their line, and the lines with which none of what their rows move is seen to go far."""
    sc, out = plan.scene, []
    starts = [0, *(sc.frame(lid) for lid in sc.lines[1:]), sc.frames]
    for lid, a, b in zip(sc.lines, starts, starts[1:]):
        rows, when = [act for act in acts if act.line == lid], (max(a - round(EARLY * FPS), 0), b)
        at, did = f"{lid} ({when[0] / FPS:.1f}–{b / FPS:.1f} s)", [done(plan, act, *when) for act in rows]
        fails = [f"{at} {act.name} {why}: {act.said}, {act.how}" for act, (why, _) in zip(rows, did) if why]
        if rows and not fails and (most := max(px for _, px in did)) < LEAST["px"]:
            fails = [f"{at}: nothing that its rows move goes {LEAST['px']} px; the farthest goes {most:.0f}"]
        out += fails
    return out


def still(plan: Plan) -> list[tuple[float, float]]:
    """The seconds of a scene, from and to, in which nothing that is seen goes, turns or grows as far as a phone shows, the camera and the text
    aside. What enters, leaves or is swapped is no motion; what waits for its drawing counts as far as its end will go."""
    frames, step = plan.scene.frames, FPS // 10
    window, ways = min(round(STILL * FPS), frames - 1) // step * step, {}
    for e in plan.elements.values():
        for f in range(0, frames, step):
            if plan.seen(e, f):
                piece, _ = e.at(f)
                w, h, m = piece.size[0] / 2, piece.size[1] / 2, plan.matrix(e, f, camera=False)
                ways.setdefault((e.name, piece.name), {})[f] = [apply(m, (x, y)) for x in (-w, w) for y in (-h, h)]
    busy = [(f0, f1) for _, f0, f1, px in plan.waiting if px >= LEAST["px"]] + [(a, b) for said in filters(plan).values() for (a, was), (b, now) in zip(said, said[1:]) if was != now]
    out = []
    for a in range(0, max(frames - window, 1), step):
        b = a + window
        if any(f0 < b and f1 > a for f0, f1 in busy):
            continue
        seen = ([way[f] for f in range(a, b + 1, step) if f in way] for way in ways.values())
        if not any(math.dist(p, q) >= LEAST["px"] for ends in seen for now in ends[1:] for p, q in zip(ends[0], now)):
            if out and a <= out[-1][1]:
                out[-1][1] = b
            else:
                out.append([a, b])
    return [(a / FPS, b / FPS) for a, b in out]


def loose(plan: Plan) -> list[str]:
    """What is not on the thing that its line stands it on, once it has come there or one of its own moves has ended."""
    from lib import view
    k, out = 0.25, []

    def shape(e: Element, f: int) -> Image.Image:
        im = Image.new("RGBA", (round(W * k), round(H * k)))
        for x in (e, *plan.own(e)):
            if not x.piece.joint and (now := x.at(f)) and (m := plan.matrix(x, f, camera=False)):
                view.put(im, now[0], mul((k, 0, 0, k, 0, 0), m), 1, plan.bent(x, f))
        return im.getchannel("A")
    for e in plan.elements.values():
        if not e.on or e.on.piece.joint:
            continue
        rests = {m[2] for m in e.moves} | ({e.start} if all(m[1] > e.start for m in e.moves) else set())
        for f in sorted(rests - {m[1] for m in e.moves}):
            if f >= plan.scene.frames or not (plan.seen(e, f) and plan.seen(e.on, f)):
                continue
            mine = shape(e, f).filter(ImageFilter.MaxFilter(2 * round(TOUCH * k) + 1))
            if not ImageChops.multiply(mine, shape(e.on, f)).point(lambda v: 255 * (v > 60)).getbbox():
                out.append(f"{e.name} stands on {e.on.name}, and at {f / FPS:.2f} s it does not touch it")
                break
    return out


def faults(plan: Plan, acts: list[Act]) -> list[str]:
    return [*plan.unsure, *short(plan, acts), *(f"nothing is seen to move from {a:.1f} to {b:.1f} s" for a, b in still(plan)), *loose(plan)]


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
