"""What the reel's images hold, each as the scenes take it: a place, or the things that stand apart on one ground, cut from it. From
the drawing once it is made over the image, and until then from the image itself."""
from __future__ import annotations

import hashlib
import json
import shutil
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

from lib import guides, shapes, svg
from lib.frame import H, W
from lib.paths import Fail

APART = 2 * shapes.NEAR      # steps of colour from the ground that make a pixel a thing's
FLAT = 0.6                   # of an image's edge: how much of it is the ground, since a thing may come in over the edge
REACH = 40                   # px: what lies farther than this from every thing, and is no larger than a crumb, is the generator's


@dataclass
class Piece:
    """A place, a thing or a part, as a picture of its own. Where it lies is said in the pixels of its image."""
    of: str                  # N02
    part: str                # man, or man.head; "" for a place, and for an SVG that is no drawing of the reel
    file: Path
    centre: tuple            # the middle of what it shows, which stands at its x, y on the stage
    size: tuple
    pivot: tuple             # what it turns and grows about
    parent: str | None = None      # the part it follows
    corner: tuple | None = None    # of a picture cut from an image, where its corner lies

    @property
    def name(self) -> str:
        return f"{self.of}.{self.part}" if self.part else self.of


@dataclass
class Held:
    """All that one image holds, from back to front."""
    place: bool
    drawn: bool
    pieces: dict[str, Piece]

    def whole(self, part: str) -> list[Piece]:
        """A piece, then what moves by itself in it."""
        return [self.pieces[part], *(p for name, p in self.pieces.items() if name != part and (not part or name.startswith(f"{part}.")))]


def kept(folder: Path, of: str, drawn: bool) -> Held:
    said = json.loads((folder / "split.json").read_text(encoding="utf-8"))
    pieces = [Piece(of, p["part"], folder / p["file"], *map(tuple, (p["centre"], p["size"], p["pivot"])), p.get("parent"), p.get("corner") and tuple(p["corner"]))
              for p in said["pieces"]]
    return Held(said["place"], drawn, {p.part: p for p in pieces})


def held(video: Path, name: str) -> Held:
    """What an image holds: as it is drawn, unless the image has changed since."""
    folder, image = video / "vectors" / name, guides.find(video, name)
    if (folder / "drawing.svg").is_file() and not (image and not guides.made_over(folder, image)):
        return kept(folder / "rig", name, True)
    if name not in guides.pictures(video):
        raise Fail(f"no {name} among the reel's images")
    if not image:
        raise Fail(f"{name} has no image in {video / 'images'}")
    return cut(video, name)


def other(file: Path) -> Piece:
    """An SVG that is no drawing of the reel, on its whole artboard."""
    x, y, w, h = svg.box(file)
    return Piece(str(file), "", file, (x + w / 2, y + h / 2), (w, h), (x + w / 2, y + h / 2))


# ---------- cutting an image ----------

def order(boxes: list[tuple]) -> list[int]:
    """Boxes as they are read: row by row from the top, each from its left; in a row, what stands one over another is a column."""
    def split(some: list[int], axis: int) -> list[list[int]]:
        out, end = [], None
        for i in sorted(some, key=lambda i: boxes[i][axis]):
            a, b = boxes[i][axis], boxes[i][axis + 2]
            if end is not None and a + 0.15 * (b - a) < end:      # a little of one beside the other is still the same row
                out[-1].append(i)
            else:
                out.append([i])
            end = max(end or 0, b - 0.15 * (b - a))
        return out

    def read(some: list[int]) -> list[int]:
        for axis in (1, 0):
            if len(groups := split(some, axis)) > 1:
                return [i for g in groups for i in read(g)]
        return sorted(some, key=lambda i: (boxes[i][1], boxes[i][0]))
    return read(list(range(len(boxes))))


def gaps(label: np.ndarray, count: int) -> list[tuple[float, int, int]]:
    """How far apart the areas 1… of a picture stand, of those with nothing between them, the nearest first."""
    whose, off = label.copy(), np.zeros(label.shape)
    hole = label == 0
    whose[hole], far = shapes.nearest(label, hole)
    off[hole] = np.sqrt(far)
    least = np.full((count + 1, count + 1), np.inf)
    for a, b, d in ((whose[1:], whose[:-1], off[1:] + off[:-1]), (whose[:, 1:], whose[:, :-1], off[:, 1:] + off[:, :-1])):
        meet = a != b
        np.minimum.at(least, (np.minimum(a, b)[meet], np.maximum(a, b)[meet]), d[meet])
    return sorted((float(least[i, j]), i, j) for i, j in np.argwhere(np.isfinite(least)).tolist())


def apart(im: Image.Image, names: list[str], said: str) -> np.ndarray:
    """Whose every pixel of an image of things is: 0 the ground, and 1… the things in the order of their names. What is nearest
    together is one thing, until there are as many as names."""
    colour, share = guides.ground(im)
    if share < FLAT:
        raise Fail(f"{said}: its ground is not one flat colour: {share:.0%} of its edge has {shapes.hexc(colour)}")
    calm = np.asarray(im.filter(ImageFilter.MedianFilter(3)))
    away = ((shapes.even(calm) - shapes.even(np.array([[colour]], np.uint8))) ** 2).sum(2) > APART ** 2
    own = shapes.areas(away.astype(np.int8))
    sizes = np.bincount(own.ravel())
    solid = np.zeros(len(sizes), bool)
    solid[np.unique(own[away])] = True
    large = np.nonzero(solid & (sizes >= shapes.CRUMB))[0]
    if len(large) < len(names):
        raise Fail(f"{said}: {len(large)} things stand apart on it, and its rows name {len(names)}: {', '.join(names)}")
    label = np.zeros(len(sizes), np.int64)
    label[large] = np.arange(1, len(large) + 1)
    label = label[own]
    crumbs = away & (label == 0)
    if crumbs.any():
        whose, far = shapes.nearest(label, label == 0)
        near = np.where(far <= REACH ** 2, whose, 0)
        label[crumbs] = near[crumbs[label == 0]]
    to, left = np.arange(len(large) + 1), len(large)
    for _, a, b in gaps(label[::2, ::2], len(large)) if left > len(names) else ():
        if to[a] != to[b]:
            to[to == to[b]] = to[a]
            left -= 1
            if left == len(names):
                break
    things = np.unique(to[1:])
    found = np.searchsorted(things, to) + 1
    found[0] = 0
    label = found[label]
    placed = np.zeros(len(names) + 1, np.int64)
    for n, i in enumerate(order([around(label == k + 1) for k in range(len(names))])):
        placed[i + 1] = n + 1
    return placed[label]


def around(m: np.ndarray) -> tuple[int, int, int, int]:
    """The box of a mask: x0, y0, x1, y1."""
    y, x = np.nonzero(m)
    return int(x.min()), int(y.min()), int(x.max()) + 1, int(y.max()) + 1


def cut(video: Path, name: str) -> Held:
    """An image as the scenes take it before it is drawn, kept in images/cut/ until the image or its rows are others."""
    image, folder, picture = guides.named(video, name), video / "images" / "cut" / name, guides.pictures(video)[name]
    now = hashlib.sha256(guides.digest(image).encode() + Path(__file__).read_bytes()).hexdigest()
    if (folder / "split.json").is_file() and json.loads((folder / "split.json").read_text(encoding="utf-8"))["said"] == now:
        return kept(folder, name, False)
    im, pieces = guides.fitted(image), []
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir(parents=True)
    if picture.place:      # past its edges it goes on as its drawing does
        by = shapes.PAST
        Image.fromarray(np.pad(np.asarray(im), ((by, by), (by, by), (0, 0)), mode="edge")).convert("RGBA").save(folder / "place.png")
        pieces.append({"part": "", "file": "place.png", "centre": [W / 2, H / 2], "size": [W, H], "pivot": [W / 2, H / 2], "corner": [-by, -by]})
    else:
        whose = apart(im, list(picture.things), name)
        Image.fromarray(whose.astype(np.uint8)).save(folder / "whose.png")
        for i, thing in enumerate(picture.things, 1):
            mine = whose == i
            x0, y0, x1, y1 = around(mine)
            left, top = max(x0 - 2, 0), max(y0 - 2, 0)
            box = left, top, min(x1 + 2, W), min(y1 + 2, H)
            out = im.crop(box).convert("RGBA")      # a pixel in from the edge, where the ground is mixed in
            out.putalpha(Image.fromarray(np.uint8(mine) * 255).filter(ImageFilter.MinFilter(3)).filter(ImageFilter.GaussianBlur(0.7)).crop(box))
            out.save(folder / f"{thing}.png")
            pieces.append({"part": thing, "file": f"{thing}.png", "centre": [(x0 + x1) / 2, (y0 + y1) / 2], "size": [x1 - x0, y1 - y0],
                           "pivot": [(x0 + x1) / 2, (y0 + y1) / 2], "corner": [left, top]})
    (folder / "split.json").write_text(json.dumps({"said": now, "place": picture.place, "pieces": pieces}, ensure_ascii=False, indent=1), encoding="utf-8")
    return kept(folder, name, False)


def whose(video: Path, name: str) -> tuple[list[str], np.ndarray] | None:
    """The things of an image and which of them every pixel is, counted from 1, 0 being the ground; None for a place."""
    picture = guides.pictures(video).get(name)
    if not picture or picture.place:
        return None
    cut(video, name)
    with Image.open(video / "images" / "cut" / name / "whose.png") as im:
        return list(picture.things), np.asarray(im).astype(np.int64)
