"""A drawing (an SVG exported from VectorCraft): its check, the pictures of what moves in it, and its split into one file a piece for
AniCraft. tools/vectors.py runs it with every build, and the scenes are built from what it splits (lib/things.py).

A part line of the drawing's script (lib/shapes.py, steps) comes here as:
  part-<name>   a layer that moves as one piece; part-man.head lies in part-man, and follows it
  still-<name>  a layer inside part-<name>: what stands still before it while it turns (lib/turning.py)
  pivot-<name>  a small circle inside part-<name>; its centre is the part's rotation and scale point. A part in no other may
                go without one: it turns about its middle
A joint line (lib/bend.py) is no layer: the part that it is in stays one piece, and bends there."""
from __future__ import annotations

import copy
import json
import math
import re
import shutil
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from lib import bend, paths, shapes, sheets, svg, turning
from lib.geometry import IDENT, SHAPES, apply, box, mul, nums, parse_transform, shape_points
from lib.paths import Fail
from lib.script import PART as NAME, within

PART = re.compile(rf"part-({NAME})")
STILL = re.compile(rf"still-({NAME})")
DRAWN = SHAPES | {"use"}      # VectorCraft writes a symbol instance as <use>: it belongs to its part like a shape
HELD = {"defs", "symbol", "clipPath", "mask", "linearGradient", "radialGradient"}      # what they hold is not drawn where it stands
ANGLE, BEND, ROUND = 15, 30, (25, 130)      # how far the pose sheet turns every part, bends every joint, and turns what goes round about its axis


def tag(el) -> str:
    return el.tag.split("}")[-1]


def id_of(el) -> str:
    return el.get("id") or ""


def part_of(el, part: str | None) -> str | None:
    """The part that an element is, or what stands still before it, or else the one that it lies in."""
    if m := PART.fullmatch(id_of(el)):
        return m.group(1)
    return m.group(1) + shapes.STILL if (m := STILL.fullmatch(id_of(el))) else part


@dataclass
class Node:
    """An element, with what it takes from those above it."""
    el: ET.Element
    matrix: tuple
    style: dict
    part: str | None      # the nearest part it lies in, or is
    above: list


@dataclass
class RigPart:
    name: str
    parent: str | None
    pivot: tuple
    drawn: bool           # its pivot is a circle in the drawing, not its centre
    own: list             # the box of its own shapes, its children's left out
    whole: list           # the box of all that it holds
    order: int
    first: int            # its place among the drawing's shapes, bottom to top
    tilt: tuple | None = None      # of the circle that it turns in


@dataclass
class Rig:
    root: ET.Element
    size: tuple           # the artboard's x, y, width and height
    joints: list[bend.Joint] = field(default_factory=list)
    parts: list[RigPart] = field(default_factory=list)
    fails: list[str] = field(default_factory=list)


def style_of(el) -> dict:
    style = {k: el.get(k) for k in ("fill", "stroke", "stroke-width", "stroke-linecap", "opacity", "display", "visibility", "filter") if el.get(k) is not None}
    for one in (el.get("style") or "").split(";"):
        name, colon, value = one.partition(":")
        if colon:
            style[name.strip()] = value.strip()
    return style


def walk(root) -> list[Node]:
    out = []

    def down(el, matrix, taken, part, above):
        style = {**{k: v for k, v in taken.items() if k not in ("display", "visibility", "opacity")}, **style_of(el)}
        matrix = mul(matrix, parse_transform(el.get("transform")))
        part = part_of(el, part)
        out.append(Node(el, matrix, style, part, above))
        for child in el:
            down(child, matrix, style, part, [*above, el])
    down(root, IDENT, {"fill": "#000000"}, None, [])
    return out


# ---------- what does not reach AniCraft as drawn ----------

def foreign(nodes: list[Node], fail) -> None:
    kinds = {tag(n.el) for n in nodes}
    if kinds & {"text", "tspan", "textPath"}:
        fail("text in the drawing: the reel's text stands in its scenes' scripts")
    if "image" in kinds:
        fail("a raster image in the drawing: its image is a guide, never part of the reel")
    if any(n.style.get("filter") not in (None, "none") for n in nodes):
        fail("a filter (glow, blur, shadow): AniCraft does not import it; in its place a shape of one colour")


def paints(nodes: list[Node], fail) -> None:
    gradients = {f"url(#{id_of(n.el)})" for n in nodes if tag(n.el) in ("linearGradient", "radialGradient")}
    for n in nodes:
        if tag(n.el) in SHAPES and not any(tag(x) in ("defs", "clipPath", "mask") for x in n.above):
            for k in ("fill", "stroke"):
                if (value := n.style.get(k) or "").startswith("url(") and value not in gradients:
                    fail(f"{k} {value} is no linear or radial gradient: a pattern or another paint does not reach AniCraft")


# ---------- the parts and their pivots ----------

def reach(n: Node) -> list[tuple]:
    """Where a shape lies on the artboard, its stroke included."""
    points = [apply(n.matrix, p) for p in shape_points(n.el)]
    wide = float(nums(n.style.get("stroke-width", "1"))[0]) / 2 if n.style.get("stroke") not in (None, "none") else 0
    return points + ([(x + d, y + d) for x, y in points for d in (wide, -wide)] if wide else [])


def middle(b) -> tuple:
    return (b[0] + b[2]) / 2, (b[1] + b[3]) / 2


def parts_of(nodes: list[Node], fail) -> list[RigPart]:
    found, pivots = {}, {}
    for n in nodes:
        name = id_of(n.el)
        if name.startswith("part-") and not PART.fullmatch(name):
            fail(f"bad part name {name[5:]!r}: lower-case a-z and digits, with - or _ between them, starting with a letter")
        elif name.startswith("part-"):
            found[name[5:]] = n
        elif name.startswith("pivot-"):
            pivots[name[6:]] = n
    order, out = [n.el for n in nodes], []
    shapes = [n for n in nodes if tag(n.el) in SHAPES and not id_of(n.el).startswith("pivot-")]
    for name, n in found.items():
        parent = next((m.group(1) for x in reversed(n.above) if (m := PART.fullmatch(id_of(x)))), None)
        mine = [(s.part == name, reach(s)) for s in shapes if n.el in s.above]
        whole = box([p for _, points in mine for p in points])
        if name not in pivots and parent:
            fail(f'{name} is in {parent}, and its line has no axis, "turns" or "pivot"')
        elif whole is None:
            fail(f"{name} draws nothing")
        else:
            x, y = middle(box([apply(pivots[name].matrix, p) for p in shape_points(pivots[name].el)]) if name in pivots else whole)
            out.append(RigPart(name, parent, (round(x, 3), round(y, 3)), name in pivots, box([p for own, points in mine if own for p in points]) or whole, whole,
                            order.index(n.el), min((order.index(s.el) for s in shapes if s.part == name), default=order.index(n.el))))
    return sorted(out, key=lambda p: p.order)


def inside(at, b, margin: float = 0) -> bool:
    return b[0] - margin <= at[0] <= b[2] + margin and b[1] - margin <= at[1] <= b[3] + margin


def pivots(rig: Rig, shared: list[set[str]], outside: set[str], fail) -> None:
    """A pivot stands on its part's axis: two at one point, one off its part, or a child's outside either of the two fail."""
    by, side = {p.name: p for p in rig.parts}, max(rig.size[2:])
    for name in sorted(outside.union(*shared) - set(by)):
        fail(f"shared-pivot or outside-pivot names {name}, which is no part of this drawing")
    drawn = [p for p in rig.parts if p.drawn and not p.tilt]      # that axis is measured
    for i, a in enumerate(drawn):
        for b in drawn[i + 1:]:
            if math.dist(a.pivot, b.pivot) < 0.015 * side and not any({a.name, b.name} <= group for group in shared):      # closer is the same point
                fail(f"the pivots of {a.name} and {b.name} stand at one point ({a.pivot[0]:g},{a.pivot[1]:g}): each at its own axis; parts that truly "
                     'turn about one take {"shared-pivot": "<their names>"} in the drawing\'s script')
    for p in rig.parts:
        at = f"the pivot of {p.name}, {p.pivot[0]:g},{p.pivot[1]:g},"
        if p.name in outside or p.tilt:
            continue
        if p.parent in by:
            if not (inside(p.pivot, p.own) and inside(p.pivot, by[p.parent].own)):
                fail(f"{at} is not inside both it and {p.parent}, which it is in: a turn opens a gap there. Put it where the two overlap, or "
                     "take the part out of a parent that does not carry it")
        elif not inside(p.pivot, p.own, max(0.12 * math.dist(p.own[:2], p.own[2:]), 0.01 * side)):
            fail(f"{at} is outside its own shapes: put it where the part is attached; a part that truly turns about a point off itself, "
                 'takes {"outside-pivot": "<its name>"} in the drawing\'s script')


def read(file: Path, shared: list[set[str]], outside: set[str], joints: list[bend.Joint], tilts: dict[str, tuple]) -> Rig:
    root = ET.fromstring(file.read_bytes())
    rig = Rig(root, tuple(nums(root.get("viewBox"))), joints)
    fail = lambda message: rig.fails.append(message) if message not in rig.fails else None
    nodes = walk(root)
    foreign(nodes, fail)
    rig.parts = parts_of(nodes, fail)
    for p in rig.parts:
        p.tilt = tilts.get(p.name)
    pivots(rig, shared, outside, fail)
    paints(nodes, fail)
    return rig


# ---------- what it writes ----------

def unmarked(root: ET.Element) -> ET.Element:
    """A copy with no pivot circles."""
    out = copy.deepcopy(root)
    for parent in list(out.iter()):
        for el in [x for x in parent if id_of(x).startswith("pivot-")]:
            parent.remove(el)
    return out


def poses(rig: Rig, parts: list[RigPart]) -> list[sheets.Tile]:
    """The drawing without each of these parts, and each part turned each way about its axis, or, where it turns about none, what
    it holds in its colours on the drawing in grey. Each as near as shows the whole part. Where nothing is drawn, the ground shows."""
    from PIL import Image, ImageDraw
    cell, (x0, y0, w, h), tiles, mark, whole = 320, rig.size, [], "#E84A7F", unmarked(rig.root)

    def shown(root, name, turned=None, under=None):
        im = under or Image.new("RGBA", (wide, round(wide * h / w)), mark)
        im.alpha_composite(svg.draw(ET.tostring(root), wide).resize(im.size))
        im = im.crop(near).resize((cell, round(cell * h / w)), Image.LANCZOS)
        if turned:
            x, y = (((v - o) / w * wide - n) / (near[2] - near[0]) * cell for v, o, n in zip(turned.pivot, (x0, y0), near))
            ImageDraw.Draw(im).line([x - 8, y, x + 8, y], fill=mark, width=2)
            ImageDraw.Draw(im).line([x, y - 8, x, y + 8], fill=mark, width=2)
        tiles.append(sheets.Tile(im, name))
    for part in (p for p in rig.parts if p in parts or p.tilt):
        held = only(whole, part.name)
        alone = svg.draw(ET.tostring(held), 2 * cell)
        box = [v / alone.width for v in alone.getchannel("A").getbbox() or (0, 0, *alone.size)]      # in widths of the drawing
        near = min(max(box[2] - box[0], (box[3] - box[1]) * w / h, 0.2) * 1.15, 1)
        wide = round(cell / near) + 1
        left, top = (min(max((a + b - size) / 2, 0), all_ - size) for a, b, size, all_ in ((box[0], box[2], near, 1), (box[1], box[3], near * h / w, h / w)))
        near = tuple(round(v * wide) for v in (left, top, left + near, top + near * h / w))
        if not part.drawn:
            grey = svg.draw(ET.tostring(whole), wide).resize((wide, round(wide * h / w)))
            grey = Image.alpha_composite(Image.new("RGBA", grey.size, "white"), grey).convert("L").point(lambda v: 150 + v * 2 // 5).convert("RGBA")
            shown(held, f"{part.name} alone", under=grey)
        for turn in (*([None] if part in parts else []), *(ROUND if part.tilt else (-ANGLE, ANGLE) if part.drawn else ())):
            posed = copy.deepcopy(whole)
            above, el = next((a, e) for a in posed.iter() for e in a if id_of(e) == f"part-{part.name}")
            if turn is None and part.tilt:
                for x in [x for x in el if not STILL.fullmatch(id_of(x))]:
                    el.remove(x)
            elif turn is None:
                above.remove(el)
            else:
                turns = ET.Element(f"{{{svg.NS}}}g", {"transform": f"matrix({' '.join(f'{v:g}' for v in turning.about(part.pivot, turn, part.tilt))})"})
                for x in [x for x in el if not STILL.fullmatch(id_of(x))]:
                    el.remove(x)
                    turns.append(x)
                el.insert(0, turns)
            shown(posed, f"{part.name} {turn:+g}°" if turn else f"without {part.name}", part if turn else None)
    return tiles


def bends(rig: Rig, held: dict[str, bend.Bent], place: bool) -> list[sheets.Tile]:
    """Each joint bent each way, with all that lies on it, and what is around it as it is. held: every part that has joints."""
    from PIL import Image
    cell, (*_, w, h), tiles, mark = 320, rig.size, [], "#E84A7F"
    own = {name: ET.tostring(only(rig.root, name)) for name in (None, *(n for p in sorted(rig.parts, key=lambda p: p.first) for n in ((p.name, p.name + shapes.STILL) if p.tilt else (p.name,))))}
    for part, bent in held.items():
        for j in bent.joints:
            turned = [turning.about(j.at, by) for by in (-BEND, BEND)]
            ends = np.concatenate([bent.moves(j.name) @ np.array([m[:2], m[2:4]]) + m[4:] for m in (IDENT, *turned)])
            (left, top), (right, low) = ends.min(0), ends.max(0)
            wide = max(right - left, (low - top) * w / h, 0.2 * w) * 1.25
            near = (left + right - wide) / 2, (top + low - wide * h / w) / 2, wide, wide * h / w
            for m, by in zip(turned, (-BEND, BEND)):
                im = Image.new("RGBA", (cell, round(cell * h / w)), mark)
                for name in own if place else [name for name in own if name and name.partition(".")[0] == part.partition(".")[0]]:
                    data = own[name]
                    if name == part:
                        data, _ = bent.posed({k.name: m for k in bent.joints if f"{k.name}.".startswith(f"{j.name}.")})
                    elif name and name.startswith(f"{j.name}."):
                        data = moved(data, m)
                    im.alpha_composite(svg.region(data, near, cell / wide).resize(im.size))
                tiles.append(sheets.Tile(im, f"{j.name} {by:+g}°"))
    return tiles


def moved(data: bytes, m: tuple, about: bool = False) -> bytes:
    """An SVG with all that it draws moved by a matrix. about: on an artboard that has 0,0 in its middle."""
    root = ET.fromstring(data)
    if about:
        x, y, w, h = nums(root.get("viewBox"))
        root.set("viewBox", f"{-w / 2:g} {-h / 2:g} {w:g} {h:g}")
    held = ET.Element(f"{{{svg.NS}}}g", {"transform": f"matrix({' '.join(f'{v:g}' for v in m)})"})
    for el in list(root):
        root.remove(el)
        held.append(el)
    root.append(held)
    return ET.tostring(root)


def only(root: ET.Element, wanted: str | None) -> ET.Element:
    """A copy that draws one part's own shapes alone, or what lies in no part."""
    out = unmarked(root)

    def keep(el, part):
        for child in list(el):
            inner = part_of(child, part)
            if tag(child) in DRAWN and inner != wanted:
                el.remove(child)
            elif tag(child) not in HELD and tag(child) not in DRAWN:
                keep(child, inner)
                if tag(child) == "g" and not len(child):      # so that AniCraft gets no hollow layers
                    el.remove(child)
    keep(out, None)
    return out


def split(rig: Rig, folder: Path, things: dict[str, tuple] | None) -> None:
    """One file a piece, bottom to top as drawn, each on an artboard about its own middle, and split.json (lib/things.py)."""
    folder.mkdir(parents=True)
    x0, y0, w, h = rig.size
    frame, pieces = (x0 + w / 2, y0 + h / 2), []

    def save(root: ET.Element, part: str, b, pivot=None, parent: str | None = None, tilt: tuple | None = None) -> None:
        cx, cy = middle(b) if b else frame
        before = only(rig.root, part + shapes.STILL) if tilt else None
        files = {f"{part or 'place'}.svg": root, **({f"{part}-still.svg": before} if before is not None and any(tag(x) in DRAWN for x in before.iter()) else {})}
        for name, one in files.items():
            one.set("viewBox", f"{cx - w / 2:g} {cy - h / 2:g} {w:g} {h:g}")
            ET.ElementTree(one).write(folder / name, encoding="utf-8", xml_declaration=True)
        pieces.append({"part": part, "file": f"{part or 'place'}.svg", "centre": [round(cx, 2), round(cy, 2)], "size": [round(b[2] - b[0], 2), round(b[3] - b[1], 2)] if b else [w, h],
                       "pivot": [round(v, 2) for v in pivot or (cx, cy)], "parent": parent,
                       **({"tilt": tilt, "still": list(files)[1] if len(files) > 1 else None} if tilt and (tilt[1] < 1 or len(files) > 1) else {})})      # what faces us, with nothing before it, just turns
    ground = "" if things is None else None      # what stands in a place and in no other part of it follows the place
    names = {p.name for p in rig.parts} | {j.name for j in rig.joints}
    if things is None and loose(rig):
        save(only(rig.root, None), "", None)
    for p in sorted(rig.parts, key=lambda p: p.first):
        if things is None and not pieces:
            save(only(rig.root, p.name), "", None)
        else:
            b = (things or {}).get(p.name, p.whole)
            save(only(rig.root, p.name), p.name, b, p.pivot if p.drawn else None, within(p.name, names) or ground, p.tilt)
        for j in sorted((j for j in rig.joints if within(j.name, {q.name for q in rig.parts}) == p.name), key=lambda j: j.name.count(".")):
            x0, y0, x1, y1 = box([j.at, *(k.to for k in rig.joints if f"{k.name}.".startswith(f"{j.name}."))])
            pieces.append({"part": j.name, "file": "split.json", "centre": [(x0 + x1) / 2, (y0 + y1) / 2], "size": [x1 - x0, y1 - y0],
                           "pivot": [*j.at], "to": [*j.to], "parent": within(j.name, names)})
    paths.whole(folder / "split.json", json.dumps({"place": things is None, "pieces": pieces}, ensure_ascii=False, indent=1))


def loose(rig: Rig) -> bool:
    """Whether something is drawn in no part."""
    return any(tag(n.el) in DRAWN and not any(tag(x) in HELD for x in n.above) for n in walk(only(rig.root, None)))


def check(file: Path, out: Path, shared: list[set[str]], outside: set[str], joints: list[bend.Joint], things: dict[str, tuple] | None,
          tilts: dict[str, tuple]) -> tuple[list[str], list[sheets.Tile]]:
    """Checks a drawing, draws what moves in it, and when nothing fails splits it. things: the box of each thing of an image that holds
    things apart; None for a place. tilts: of the circle of each part that turns about its axis. Answers what fails, and the pictures."""
    shutil.rmtree(out, ignore_errors=True)      # an earlier split never outlives a failed check
    rig = read(file, shared, outside, joints, tilts)
    if things is not None and loose(rig):
        rig.fails.append("something is drawn in no part, and its image holds things apart: each shape is in the thing it is of")
    lowest = min(rig.parts, key=lambda p: p.first, default=None)
    moving = [p for p in rig.parts if p.parent or things is None and (p is not lowest or loose(rig))]
    held = {}
    for p in rig.parts:
        if mine := [j for j in joints if within(j.name, {q.name for q in rig.parts}) == p.name]:
            if things is None and p not in moving:
                rig.fails.append(f"joint {mine[0].name}: a place stays as it is, and what bends in it is a part of its own")
                continue
            try:
                held[p.name] = bend.Bent(ET.tostring(only(rig.root, p.name)), mine)
            except Fail as e:
                rig.fails.append(str(e))
    tiles = bends(rig, held, things is None) + poses(rig, moving)
    if not rig.fails:
        split(rig, out, things)
    return rig.fails, tiles
