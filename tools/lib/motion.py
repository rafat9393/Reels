"""What moves in a scene, in words: with each line of the voice, what each element does and how far it goes; and which of the joints and
parts that «العناصر» names do nothing."""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from pathlib import Path

from PIL import Image, ImageDraw

from lib.frame import FPS, H, W
from lib.geometry import apply
from lib.guides import pictures
from lib.stage import PROPS, Element, Plan
from lib.things import Piece

PAST = 0.5        # of the smaller of two boxes: when so much of it comes over the other, or leaves it, one of the two went past the other
FADED = 0.02      # of alpha: what changes by less does not fade


def bare(plan: Plan, file: Path) -> Image.Image:
    """A small frame with its lines of text blacked out."""
    with Image.open(file) as im:
        im = im.convert("RGB")
    k, draw = im.width / W, ImageDraw.Draw(im)
    for t in plan.texts:
        w, h = t["card"]["size"]
        draw.rectangle([k * v for v in (t["x"] - w / 2, t["y"] - h / 2, t["x"] + w / 2, t["y"] + h / 2)], fill="black")
    return im


# ---------- with each line of the voice ----------

def called(e: Element) -> str:
    """An element's name, all its copies' being one."""
    return re.sub(r"[:~]\d+", "", e.name)


def corners(e: Element, piece: Piece, state: dict) -> list[tuple]:
    m, w, h = e.matrix(state, piece), piece.size[0] / 2, piece.size[1] / 2
    return [apply(m, (x, y)) for x in (-w, w) for y in (-h, h)]


def reach(e: Element, a: int, b: int) -> tuple[float, float, list[tuple[int, int]]]:
    """How far an element gets, by its own moves, from where a frame finds it until another: in px of the stage, its corners on average; how
    much it fades; and when these moves are."""
    a, spans = max(a, e.start), [(max(f0, a), min(f1, b)) for _, f0, f1, *_ in e.moves if f0 < b and f1 > a]
    far, faded, piece, home, clear = 0.0, 0.0, None, [], 1.0
    for f in sorted({a, *(f for x, y in spans for f in range(x, y + 1))}):
        if not (now := e.at(f)):
            continue
        stands = corners(e, *now)
        if now[0] is not piece:      # what takes its place is measured from where it came
            piece, home, clear = now[0], stands, now[1]["alpha"]
        far = max(far, sum(map(math.dist, home, stands)) / 4)
        faded = max(faded, abs(now[1]["alpha"] - clear))
    return far, faded, spans


def swapped(e: Element) -> set[int]:
    return {w[1] for w in e.swaps}


def alone(e: Element) -> tuple[bool, bool]:
    """Whether an element comes, and whether it goes, by itself: a part comes and goes with what it is of, and when that is swapped."""
    top = e.root
    return not top or e.start != top.start and e.start not in swapped(top), not top or e.end != top.end and e.end not in swapped(top)


def carriers(e: Element) -> list[Element]:
    return [e.parent, *carriers(e.parent)] if e.parent else []


def commanded(plan: Plan) -> list[tuple[int, str]]:
    """The elements that the script's own AniCraft commands name, each on the frame that the last timeline.goto went to."""
    out, at = [], 0
    for *_, d in plan.commands:
        params = d.get("params", {})
        at = params.get("frame", at) if d["cmd"] == "timeline.goto" else at
        out += [(at, name) for v in params.values() if isinstance(v, str) and (name := v.lstrip("@").partition("#")[0]) in plan.elements]
    return out


@dataclass
class Does:
    """What an element, all its copies together, does with a line: how far it gets, from when to when, and what else, in words."""
    name: str
    px: int = 0
    words: list[str] = field(default_factory=list)
    when: list[tuple[int, int]] = field(default_factory=list)

    def __str__(self) -> str:
        said = ", ".join([*dict.fromkeys(self.words), *([f"{self.px} px"] if self.px else [])])
        return f"{self.name} {said}" + (f" {min(a for a, _ in self.when) / FPS:.1f}–{max(b for _, b in self.when) / FPS:.1f}" if self.when else "")


def with_lines(plan: Plan) -> list[tuple[str, int, int, list[Does]]]:
    """Each line of the voice, from its start to the next one's, and what every element does then, the one that gets farthest first."""
    sc, orders, out = plan.scene, commanded(plan), []
    starts = [0, *(sc.frame(lid) for lid in sc.lines[1:]), sc.frames]
    for lid, a, b in zip(sc.lines, starts, starts[1:]):
        does: dict[str, Does] = {}
        for e in plan.elements.values():
            (far, faded, spans), (comes, goes) = reach(e, a, b), alone(e)
            words = ["enters"] if comes and max(a, 1) <= e.start < b else []
            words += [f"gives way to {w[2].name} at {w[1] / FPS:.1f}" for w in e.swaps if a <= w[1] < b]
            words += ["leaves"] if goes and e.end and a < e.end <= b and e.end < sc.frames else []
            words += ["fades"] if faded > FADED and not {"enters", "leaves"} & {*words} and not any(m[3]["alpha"] != m[4]["alpha"] for p in carriers(e) for m in p.moves) else []
            words += [f"a command at {at / FPS:.1f}" for at, name in orders if name == e.name and a <= at < b]
            if words or round(far):
                one = does.setdefault(called(e), Does(called(e)))
                one.px, one.words = max(one.px, round(far)), one.words + words
                one.when += spans if round(far) or "fades" in words else []
        out.append((lid, a, b, sorted(does.values(), key=lambda d: -d.px)))
    return out


def camera(plan: Plan, a: int, b: int) -> bool:
    """Whether the camera moves between two frames."""
    return any(f0 < b and f1 > a for _, f0, f1, *_ in plan.camera_moves)


def said(plan: Plan) -> list[str]:
    """A scene's motion as its build says it."""
    out = [f"{plan.scene.sid}, what moves with each line, how far from where the line finds it, and when:"]
    for lid, a, b, does in with_lines(plan):
        out.append(f"{lid} {a / FPS:.1f}–{b / FPS:.1f}: " + ("; ".join(map(str, does)) or ("nothing but the camera" if camera(plan, a, b) else "nothing")))
    if plan.camera_moves:
        swept = [f"{plan.swept(px):.0f} px" for px in plan.distances()]
        out.append(f"the camera takes {f'the nearest {swept[0]} over the screen, the farthest {swept[-1]}' if len(swept) > 1 else f'all of it {swept[0]} over the screen'}")
    if left := [name for name in named(plan.scene.video) if name in shows(plan) - acts(plan)]:
        out.append(f"named in «العناصر», and does nothing in this scene: {', '.join(left)}")
    return out


def quietest(plans: list[Plan], most: int = 5) -> list[tuple[str, Does | None, bool]]:
    """Of these scenes' lines, those with which least moves: every one with nothing but the camera, or not even that, and the next until there
    are so many; with what gets farthest in it, and whether the camera moves. A line with which something comes, goes or changes is none."""
    lines = [(does[0].px if does else 0, lid, does[0] if does else None, camera(p, a, b)) for p in plans for lid, a, b, does in with_lines(p) if not any(d.words for d in does)]
    ranked = sorted(lines, key=lambda x: x[0])
    return [x[1:] for i, x in enumerate(ranked) if i < most or not x[0]]


# ---------- what «العناصر» names, and what of it does nothing ----------

def named(video: Path) -> dict[str, bool]:
    """Every joint and part that «العناصر» names, N02.man.arm, and whether it is a joint. A place's parts are its distances from the camera,
    and are left out."""
    return {f"{of}.{x}": joint for of, p in pictures(video).items() for thing in p.things
            for joint, names in ((True, p.joints[thing]), (False, [] if p.place else p.things[thing])) for x in names}


def shows(plan: Plan) -> set[str]:
    """All that a scene has on its stage at some time, by its name in the reel's images."""
    return {p.name for e in plan.elements.values() for p in (e.first_piece, *(w[2] for w in e.swaps))}


def acts(plan: Plan) -> set[str]:
    """What does something by itself in a scene, by its name in the reel's images. A joint moves. A part moves, gives way to another or takes its
    place, comes or goes alone, has a colour or a depth of its own, carries what does one of these, or is what something stands on, goes
    under or goes past."""
    asked = {str(d[k]) for _, _, d in plan.lines for k in ("in", "on", "behind") if k in d} | {name for _, name in commanded(plan)}
    out, parts = set(), [e for e in plan.elements.values() if not e.piece.joint]
    for e in plan.elements.values():
        for n, f0, _, start, end, _ in e.moves:
            if any(start[k] != end[k] for k in PROPS[:-1]) or start["alpha"] != end["alpha"] and not any(m[0] == n for p in carriers(e) for m in p.moves):
                out.add(e.at(f0)[0].name)
    for e in parts:
        if (e.swaps or any(alone(e)) or e.depth != e.parent.depth or e.extra.get("filters") != e.root.extra.get("filters") or {e.name, called(e)} & asked):
            out |= {e.first_piece.name, *(w[2].name for w in e.swaps)}
    for e in plan.elements.values():
        if e.piece.name in out:
            out |= {p.piece.name for p in carriers(e) if not p.piece.joint}
    return out | {e.piece.name for e in parts if e.root and e.piece.name not in out
                  and any(x.moves and x is not e and x not in carriers(e) and past(plan, e, x) for x in plan.own(e.root))}


def past(plan: Plan, e: Element, x: Element) -> bool:
    """Whether one element goes past another: most of the smaller of the two comes over the other, or leaves it."""
    def over(f: int) -> float | None:
        boxes = []
        for one in (e, x):
            if not (m := plan.matrix(one, f, camera=False)):
                return None
            w, h = (v / 2 for v in one.at(f)[0].size)
            at = [apply(m, (i, j)) for i in (-w, w) for j in (-h, h)]
            boxes.append([*map(min, zip(*at)), *map(max, zip(*at))])
        a, b = boxes
        wide, high = (max(min(a[k + 2], b[k + 2]) - max(a[k], b[k]), 0) for k in (0, 1))
        return wide * high / max(min((q[2] - q[0]) * (q[3] - q[1]) for q in boxes), 1)
    shares = [v for f in {f for _, f0, f1, *_ in x.moves for f in (f0, (f0 + f1) // 2, f1)} if (v := over(f)) is not None]
    return bool(shares) and max(shares) - min(shares) >= PAST


def idle(video: Path, plans: list[Plan], later: list[Plan]) -> list[str]:
    """The joints and parts that «العناصر» names, and that do nothing in any of these scenes. later: the scenes that are still to be moved, when
    these are not all; then only what is in the things of these alone is asked."""
    thing = lambda name: ".".join(name.split(".")[:2])
    shown, acted, out = {p.scene.sid: shows(p) for p in plans}, set().union(*map(acts, plans)), []
    here, there = ({thing(name) for names in of for name in names} for of in (shown.values(), map(shows, later)))
    for name, joint in named(video).items():
        if name in acted or later and thing(name) not in here - there:
            continue
        sids = [sid for sid, names in shown.items() if name in names]
        out.append(f"{', '.join(sids) or 'no scene shows it'}: {name}, {'a joint' if joint else 'a part'} that «العناصر» names, does nothing in the reel")
    return out
