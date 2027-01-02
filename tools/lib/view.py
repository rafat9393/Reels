"""A scene's frame as its plan has it, without AniCraft: every piece from its image or its drawing in its place, and whether the text
stands out from what is behind it."""
from __future__ import annotations

import functools
import math
from collections.abc import Callable
from dataclasses import replace

from PIL import Image

from lib import bend, cards, shapes, svg
from lib.frame import CONTRAST, EDGE, FPS, TYPED_S, H, W, contrasts, hexc, letters_mask, worst
from lib.geometry import apply, inverse, mul
from lib.script import COLOUR
from lib.planned import Plan
from lib.things import Piece

FINE = 2      # a drawing is drawn at up to so many times its size, for what is shown larger


@functools.lru_cache(64)
def picture(file, when: float, size: tuple, k: float, whole: bool, bent: tuple) -> tuple[Image.Image, float, float]:
    """What a piece shows, k pixels to one of its image, and where its corner lies from its middle. bent: its joints (Plan.bent)."""
    if file.suffix != ".svg":      # k: 1, a half, a quarter … of the image
        with Image.open(file) as im:
            return im.convert("RGBA").reduce(round(1 / k)), 0, 0
    data, past = file.read_bytes(), shapes.PAST if whole else 4      # a place goes on past the frame
    x, y, w, h = svg.box(data)
    ends = [c + s * v / 2 for s in (-1, 1) for c, v in zip((x + w / 2, y + h / 2), size)]
    if bent:
        data, ends = bend.of(file, when).posed(dict(bent))
    left, top = (v - past for v in ends[:2])
    return svg.region(data, (left, top, ends[2] - left + past, ends[3] - top + past), k), left - x - w / 2, top - y - h / 2


def put(frame: Image.Image, piece: Piece, m: tuple, alpha: float, bent: tuple = (), colour: tuple = ()) -> None:
    """Draws a piece on the frame; m: from its image's pixels, about its middle, to the frame's; colour: how far it is changed, as COLOUR says it."""
    if alpha > 0 and (seen := on_frame(piece.file, piece.file.stat().st_mtime, tuple(piece.size), piece.corner and tuple(c - m for c, m in zip(piece.corner, piece.centre)),
                                       not piece.part, tuple(round(v, 4) for v in m), alpha, bent, colour, frame.size)):
        frame.alpha_composite(*seen)


@functools.lru_cache(16)      # what stands still is the same on the next frame
def on_frame(file, when: float, size: tuple, corner: tuple | None, whole: bool, m: tuple, alpha: float, bent: tuple, colour: tuple, screen: tuple) -> tuple[Image.Image, tuple] | None:
    """What of a piece is on the frame, and where."""
    large = max((m[0] ** 2 + m[1] ** 2) ** 0.5, (m[2] ** 2 + m[3] ** 2) ** 0.5)
    if large < 0.002:
        return None
    k = next((k for k in (1 / 64, 1 / 32, 1 / 16, 1 / 8, 1 / 4, 1 / 2) if large <= k and k * min(size) > 3), 1.0)      # so that none of its pixels is skipped
    if not corner:
        k = max(k, 0.25) if large <= 1 else float(FINE)
    im, left, top = picture(file, when, size, k, whole, bent)
    if corner:
        left, top = corner
    to = mul(m, (1 / k, 0, 0, 1 / k, left, top))      # from the picture's own pixels
    ends = [apply(to, p) for p in ((0, 0), (im.width, 0), (0, im.height), im.size)]
    x0, y0 = max(int(min(x for x, _ in ends)), 0), max(int(min(y for _, y in ends)), 0)
    x1, y1 = min(int(max(x for x, _ in ends)) + 2, screen[0]), min(int(max(y for _, y in ends)) + 2, screen[1])
    if x0 >= x1 or y0 >= y1:
        return None
    back = inverse(mul((1, 0, 0, 1, -x0, -y0), to))
    out = im.transform((x1 - x0, y1 - y0), Image.AFFINE, (back[0], back[2], back[4], back[1], back[3], back[5]), Image.BILINEAR)
    if any(colour):
        out = Image.merge("RGBA", (*out.convert("RGB").convert("RGB", coloured(colour)).split(), out.getchannel("A")))
    if alpha < 1:
        out.putalpha(out.getchannel("A").point(lambda v: round(v * alpha)))
    return out, (x0, y0)


@functools.lru_cache(64)
def coloured(by: tuple) -> tuple:
    """A change of colour as the matrix that makes it, its rows one after another, as AniCraft's adjust_color does (checked against it)."""
    import numpy as np
    bright, contrast, saturation, hue = by
    made = np.eye(4)
    made[:3, 3] = 2.55 * bright
    much = 1 + contrast / 100 * (9 if contrast > 0 else 1)
    made = np.array([*([much * (i == j) for j in range(3)] + [127.5 * (1 - much)] for i in range(3)), [0, 0, 0, 1]]) @ made
    much, apart, turn = 1 + saturation / 100 * (2 if saturation > 0 else 1), np.eye(4), np.eye(4)
    apart[:3, :3] = (1 - much) * np.array([0.3086, 0.6094, 0.0820]) + much * np.eye(3)
    c, s, grey = math.cos(math.radians(hue)), math.sin(math.radians(hue)), np.array([0.213, 0.715, 0.072])
    turn[:3, :3] = grey + c * (np.eye(3) - grey) + s * np.array([[-0.213, -0.715, 0.928], [0.143, 0.140, -0.283], [-0.787, 0.715, 0.072]])
    return tuple((turn @ apart @ made)[:3].ravel().tolist())


@functools.lru_cache(64)
def letters(file, k: float) -> Image.Image:
    with Image.open(file) as im:
        return im.convert("RGBA").resize((round(im.width * k), round(im.height * k)), Image.LANCZOS) if k != 1 else im.convert("RGBA")


def frame(plan: Plan, f: int, text: bool = True, camera: bool = True, k: float = 1.0, typed: bool = False) -> Image.Image:
    """The scene on a frame, k of its size, each line of text there from its start, whole, or as far as it is typed; or, with no camera, as its
    elements were placed."""
    out, deepest = Image.new("RGBA", (round(W * k), round(H * k)), "#FFFFFF"), sorted(plan.elements.values(), key=lambda e: -plan.later.get(e.name, e.depth))
    small = lambda m: mul((k, 0, 0, k, 0, 0), m) if k != 1 else m
    for e in deepest:
        if not e.piece.joint and (m := plan.matrix(e, f, camera)):
            piece, state = e.at(f)
            alpha, colour = state["alpha"] if state["scale"] else 0, tuple(round(state[k], 2) for k in COLOUR)
            put(out, piece, small(m), alpha, plan.bent(e, f), colour)
            if piece.still:
                put(out, replace(piece, file=piece.still), small(plan.matrix(e, f, camera, True)), alpha, (), colour)
    for t in plan.texts if text else ():
        if t["start"] <= f < t["end"]:
            im = letters(t["steps"][min((f - t["start"]) // t["each"], len(t["steps"]) - 1)] if typed else t["card"]["dir"] / "card.png", k)
            out.alpha_composite(im, cards.corner(im, k * t["x"], k * t["y"]))
    return out.convert("RGB")


def unread(plan: Plan, shot: Callable[[int], Image.Image]) -> list[str]:
    """The lines that do not stand out from what is behind them at some moment while they are up, each with the nearest place where it does
    all that time, and others clear of it. shot: the scene on a frame, without its text."""
    import numpy as np
    seen, fails = functools.cache(shot), []
    for t in plan.texts:
        look, found = t["card"]["look"], []
        with Image.open(t["card"]["dir"] / "card.png") as im:
            card = im.convert("RGBA")
        mask, typed = letters_mask(card, *cards.corner(card, t["x"], t["y"])), min(t["start"] + round(TYPED_S * FPS), t["end"] - 1)
        frames = sorted({typed, t["end"] - 1, *(m for m in plan.moments() if typed < m < t["end"])})
        colours = {k: look[k] for k in ("ink", "accent") if look[k]}
        found = [(*worst(seen(f), colour, mask), name, f) for f in frames for name, colour in colours.items()]
        ratio, behind, name, f = min(found)
        if ratio >= CONTRAST:
            continue
        dull = lambda colours: np.logical_or.reduce([contrasts(seen(f), c)[0] < CONTRAST for f in frames for c in colours])
        said = f"line {t['n']}, {t['id']}: {name} {colours[name]} at worst {ratio:.2f}:1, on {hexc(behind)} at {f / FPS:.2f} s, under {CONTRAST}:1; "
        near = lambda x, y: np.hypot(x - t["x"], y - t["y"])
        where = lambda colours: "; ".join(f"x {x:g}, y {y:g}" for x, y in cards.places(card, cards.halved(dull(colours)), near))
        if at := where(colours.values()):
            fails.append(f"{said}in these colours it stands at {at}, the nearest first")
            continue
        others = " and ".join(f"{c} at {at}" for c in ("#FFFFFF", "#000000") if (at := where([c])))
        a, b, c, d = t["card"]["letters"]
        fails.append(f"{said}no place holds its {c - a + 2 * EDGE}×{d - b + 2 * EDGE} in these colours all the time it is up, " + (f"but {others} would" if others else "nor in white or black"))
    return fails
