"""A drawing whose parts move inside it (an SVG exported from VectorCraft): its check, its pose sheet, and its split into one file
a part for AniCraft. tools/vectors.py runs it with every build, and tools/scene.py builds the scene from what it splits.

  part-<name>   a layer or group that moves as one piece; a part nested in a part is its child
  pivot-<name>  a small circle inside part-<name>; its centre is the part's rotation and scale point. A part with no parent may
                go without one: it turns at no joint, so its pivot is its centre
  names: lower-case a-z and digits, with - or _ between them, starting with a letter"""
from __future__ import annotations

import copy
import json
import math
import re
import shutil
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path

from lib import sheets, svg
from lib.geometry import IDENT, SHAPES, apply, box, mul, nums, parse_transform, shape_points

NAME = r"[a-z][a-z0-9]*(?:[-_][a-z0-9]+)*"
PART = re.compile(rf"part-({NAME})")
DRAWN = SHAPES | {"use"}      # VectorCraft writes a symbol instance as <use>: it belongs to its part like a shape
HELD = {"defs", "symbol", "clipPath", "mask", "linearGradient", "radialGradient"}      # what they hold is not drawn where it stands
COLOUR = re.compile(r"#(?:[0-9a-fA-F]{3}){1,2}|rgb\(\s*\d+\s*,\s*\d+\s*,\s*\d+\s*\)|black|white|red|blue|green", re.I)
ANGLE = 15      # how far the pose sheet turns every part


def tag(el) -> str:
    return el.tag.split("}")[-1]


def id_of(el) -> str:
    return el.get("id") or ""


@dataclass
class Node:
    """An element, with what it takes from those above it."""
    el: ET.Element
    matrix: tuple
    style: dict
    part: str | None      # the nearest part it lies in, or is
    above: list


@dataclass
class Part:
    name: str
    parent: str | None
    pivot: tuple
    drawn: bool           # its pivot is a circle in the drawing, not its centre
    own: list             # the box of its own shapes, its children's left out
    order: int
    first: int            # its place among the drawing's shapes, bottom to top


@dataclass
class Rig:
    root: ET.Element
    size: tuple           # the artboard's x, y, width and height
    parts: list[Part] = field(default_factory=list)
    fails: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)


def style_of(el) -> dict:
    style = {k: el.get(k) for k in ("fill", "stroke", "stroke-width", "opacity", "display", "visibility", "vector-effect", "filter") if el.get(k) is not None}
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
        part = m.group(1) if (m := PART.fullmatch(id_of(el))) else part
        out.append(Node(el, matrix, style, part, above))
        for child in el:
            down(child, matrix, style, part, [*above, el])
    down(root, IDENT, {"fill": "#000000"}, None, [])
    return out


# ---------- what does not reach AniCraft as drawn ----------

def foreign(nodes: list[Node], fail) -> None:
    kinds = {tag(n.el) for n in nodes}
    if kinds & {"text", "tspan", "textPath"}:
        fail("text in the drawing: the reel's text is the cards of tools/text_cards.py")
    if "image" in kinds:
        fail("a raster image in the drawing: its image is a guide, never part of the reel")
    if kinds & {"script", "foreignObject"}:
        fail("<script> or <foreignObject> in the drawing")
    if "style" in kinds:
        fail("a <style> block: colours are attributes in what VectorCraft exports by default")
    if link := next((h for n in nodes if (h := n.el.get("href") or n.el.get(f"{{{svg.XLINK}}}href") or "") and not h.startswith("#")), None):
        fail(f"a link to {link[:60]}: a drawing is one self-contained file")
    if any(n.style.get("filter") not in (None, "none") for n in nodes):
        fail("a filter (glow, blur, shadow): AniCraft does not import it. It is given in the scene's script (filters, in scene.py --help)")
    ids = [id_of(n.el) for n in nodes if id_of(n.el)]
    if twice := sorted({i for i in ids if ids.count(i) > 1}):
        fail("ids that stand twice: " + ", ".join(twice[:8]))


def paints(nodes: list[Node], fail) -> None:
    gradients, unset = {id_of(n.el) for n in nodes if tag(n.el) in ("linearGradient", "radialGradient")}, 0
    for n in nodes:
        if tag(n.el) not in SHAPES or id_of(n.el).startswith("pivot-") or any(tag(x) in ("defs", "clipPath", "mask") for x in n.above):
            continue
        unset += not any("fill" in style_of(x) for x in (n.el, *n.above))
        for k in ("fill", "stroke"):
            value = n.style.get(k)
            if value in (None, "none", "transparent"):
                continue
            ref = re.match(r"url\(\s*['\"]?#([^'\")\s]+)", value)
            if value.startswith("url(") and not (ref and ref.group(1) in gradients):
                fail(f"{k} {value} is no linear or radial gradient: a pattern or another paint does not reach AniCraft")
            elif not value.startswith("url(") and not COLOUR.fullmatch(value):
                fail(f"{k} {value!r} on {id_of(n.el) or tag(n.el)}: a colour is written #rrggbb")
        if n.style.get("vector-effect") == "non-scaling-stroke":
            fail("a non-scaling stroke keeps its width while its shape scales, and AniCraft may not read it so")
    if unset:
        fail(f"{unset} shapes with no fill set anywhere, which SVG paints black: set the fill on purpose")


# ---------- the parts and their pivots ----------

def reach(n: Node) -> list[tuple]:
    """Where a shape lies on the artboard, its stroke included."""
    points = [apply(n.matrix, p) for p in shape_points(n.el)]
    wide = float(nums(n.style.get("stroke-width", "1"))[0]) / 2 if n.style.get("stroke") not in (None, "none") else 0
    return points + ([(x + d, y + d) for x, y in points for d in (wide, -wide)] if wide else [])


def middle(b) -> tuple:
    return (b[0] + b[2]) / 2, (b[1] + b[3]) / 2


def parts_of(nodes: list[Node], fail) -> list[Part]:
    found, pivots = {}, {}
    for n in nodes:
        name, said = id_of(n.el), n.el.get("data-name") or ""
        if name.startswith("part-") and not PART.fullmatch(name):
            fail(f"bad part name {name!r}: lower-case a-z and digits, with - or _ between them, starting with a letter")
        elif name.startswith("part-"):
            found[name[5:]] = n
        elif name.startswith("pivot-"):
            pivots[name[6:]] = n
        elif re.match(r"(?i)\s*(part|pivot)(?![a-z])", said or name):
            fail(f"{said or name!r} looks like a part or a pivot, but is exported as {name!r}: VectorCraft turns spaces and other characters "
                 "into '_' and keeps capitals. Name it part-<name> or pivot-<name>, in lower case")
    for name, n in pivots.items():
        if name not in found:
            fail(f"pivot-{name} has no part-{name}")
        elif n.part != name:
            fail(f"pivot-{name} lies in part-{n.part}, not in part-{name}")
    order, out = [n.el for n in nodes], []
    shapes = [n for n in nodes if tag(n.el) in SHAPES and not id_of(n.el).startswith("pivot-")]
    for name, n in found.items():
        parent = next((m.group(1) for x in reversed(n.above) if (m := PART.fullmatch(id_of(x)))), None)
        mine = [(s.part == name, reach(s)) for s in shapes if n.el in s.above]
        whole = box([p for _, points in mine for p in points])
        if name not in pivots and parent:
            fail(f"part-{name} hangs from part-{parent} and has no pivot-{name}: a small circle of that name at the joint")
        elif name in pivots and not (at := box([apply(pivots[name].matrix, p) for p in shape_points(pivots[name].el)])):
            fail(f"pivot-{name} is no shape with a place: a small circle")
        elif whole is None:
            fail(f"part-{name} draws nothing")
        else:
            x, y = middle(at if name in pivots else whole)
            out.append(Part(name, parent, (round(x, 3), round(y, 3)), name in pivots, box([p for own, points in mine if own for p in points]) or whole,
                            order.index(n.el), min((order.index(s.el) for s in shapes if s.part == name), default=order.index(n.el))))
    return sorted(out, key=lambda p: p.order)


def inside(at, b, margin: float = 0) -> bool:
    return b[0] - margin <= at[0] <= b[2] + margin and b[1] - margin <= at[1] <= b[3] + margin


def joints(rig: Rig, shared: list[set[str]], outside: set[str], fail) -> None:
    """A pivot stands at its part's joint: two at one point, one off its part, or a child's outside either of the two fail."""
    by, side = {p.name: p for p in rig.parts}, max(rig.size[2:])
    for name in sorted(outside.union(*shared) - set(by)):
        fail(f"shared-pivot or outside-pivot names {name}, which is no part of this drawing")
    drawn = [p for p in rig.parts if p.drawn]
    for i, a in enumerate(drawn):
        for b in drawn[i + 1:]:
            if math.dist(a.pivot, b.pivot) >= 0.015 * side:      # closer is the same point
                continue
            if any({a.name, b.name} <= group for group in shared):
                rig.notes.append(f"part-{a.name} and part-{b.name} share one pivot on purpose")
            else:
                fail(f"pivot-{a.name} and pivot-{b.name} stand at one point ({a.pivot[0]:g},{a.pivot[1]:g}): each at its own joint; parts that truly "
                     'turn about one take {"shared-pivot": "<their names>"} in the drawing\'s script')
    for p in rig.parts:
        at = f"pivot-{p.name} at {p.pivot[0]:g},{p.pivot[1]:g}"
        if p.name in outside:
            rig.notes.append(f"pivot-{p.name} may stand off its part")
        elif p.parent in by:
            if not (inside(p.pivot, p.own) and inside(p.pivot, by[p.parent].own)):
                fail(f"{at} is not inside both part-{p.name} and its parent part-{p.parent}: a turn opens a gap there. Put it at the joint, on a "
                     "round overlap of the two, or take the part out of a parent it does not hang from")
        elif not inside(p.pivot, p.own, max(0.12 * math.dist(p.own[:2], p.own[2:]), 0.01 * side)):
            fail(f"{at} is outside its part's own shapes: put it where the part is attached; a part that truly turns about a point off itself, "
                 'takes {"outside-pivot": "<its name>"} in the drawing\'s script')


def read(file: Path, shared: list[set[str]], outside: set[str]) -> Rig:
    root = ET.fromstring(file.read_bytes())
    size, side = nums(root.get("viewBox")), [nums(root.get(k)) for k in ("width", "height")]
    rig = Rig(root, tuple(size) if len(size) == 4 else (0, 0, *(s[0] for s in side)) if all(side) else (0, 0, 1, 1))
    fail = lambda message: rig.fails.append(message) if message not in rig.fails else None
    if len(size) != 4:
        fail("no viewBox, so every tool would scale the drawing its own way")
    nodes = walk(root)
    foreign(nodes, fail)
    rig.parts = parts_of(nodes, fail)
    joints(rig, shared, outside, fail)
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


def poses(rig: Rig) -> list[sheets.Tile]:
    """The drawing without each part, and the part turned each way about its drawn pivot, or, where it turns about none, what it holds
    in its colours on the drawing in grey. Each as near as shows the whole part. Where nothing is drawn, the ground shows."""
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
    for part in rig.parts:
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
        for turn in (None, *((-ANGLE, ANGLE) if part.drawn else ())):
            posed = copy.deepcopy(whole)
            above, el = next((a, e) for a in posed.iter() for e in a if id_of(e) == f"part-{part.name}")
            if turn is None:
                above.remove(el)
            else:
                el.set("transform", f"rotate({turn} {part.pivot[0]} {part.pivot[1]}) " + (el.get("transform") or ""))
            shown(posed, f"{part.name} {turn:+g}°" if turn else f"without {part.name}", part if turn else None)
    return tiles


def only(root: ET.Element, wanted: str | None) -> ET.Element:
    """A copy that draws one part's own shapes alone, or what lies in no part."""
    out = unmarked(root)

    def keep(el, part):
        for child in list(el):
            m = PART.fullmatch(id_of(child))
            inner = m.group(1) if m else part
            if tag(child) in DRAWN and inner != wanted:
                el.remove(child)
            elif tag(child) not in HELD and tag(child) not in DRAWN:
                keep(child, inner)
                if tag(child) == "g" and not len(child):      # so that AniCraft gets no hollow layers
                    el.remove(child)
    keep(out, None)
    return out


def split(rig: Rig, folder: Path) -> None:
    """One file a part, bottom to top as drawn, and split.json for tools/scene.py."""
    folder.mkdir(parents=True)
    x0, y0, w, h = rig.size
    save = lambda root, name: ET.ElementTree(root).write(folder / name, encoding="utf-8", xml_declaration=True)
    layers = []
    for p in sorted(rig.parts, key=lambda p: p.first):
        save(only(rig.root, p.name), f"{p.name}.svg")
        layers.append({"part": p.name, "file": f"{p.name}.svg", "parent": p.parent, "pivot": [round(p.pivot[0] - x0, 2), round(p.pivot[1] - y0, 2)]})
    rest = only(rig.root, None)
    static = any(tag(n.el) in DRAWN and not any(tag(x) in HELD for x in n.above) for n in walk(rest))
    if static:
        save(rest, "static.svg")
    (folder / "split.json").write_text(json.dumps({"artboard": {"width": w, "height": h}, "layers_bottom_to_top": layers,
                                                   "static": "static.svg" if static else None}, ensure_ascii=False, indent=2), encoding="utf-8")


def check(file: Path, out: Path, shared: list[set[str]], outside: set[str]) -> tuple[list[str], list[sheets.Tile]]:
    """Checks a drawing, and one with parts it also draws part by part and, when nothing fails, splits. Answers what fails, and the
    pictures of its parts; the whole report is kept in report.txt beside the split."""
    shutil.rmtree(out, ignore_errors=True)      # an earlier split never outlives a failed check
    rig = read(file, shared, outside)
    if not rig.parts:
        return rig.fails, []
    out.mkdir(parents=True)
    tiles = poses(rig)
    sheets.pages(tiles, out / "rig-sheet.png", cols=6, per=18)
    if not rig.fails:
        split(rig, out / "anicraft")
    report = "\n".join([f"{file.stem}: artboard {rig.size[2]:g}×{rig.size[3]:g}, {len(rig.parts)} parts",
                        *(f"  {p.name:<16} follows {p.parent or '-':<12} pivot {p.pivot[0]:g},{p.pivot[1]:g}" + ("" if p.drawn else "  (its centre)") for p in rig.parts),
                        *rig.notes, *(f"FAIL {f}" for f in rig.fails), f"Result: {'FAIL' if rig.fails else 'PASS'} ({len(rig.fails)} fail)"])
    (out / "report.txt").write_text(report + "\n", encoding="utf-8")
    return rig.fails, tiles
