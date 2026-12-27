"""The image each drawing is made over: images/N03.png. It is a guide: read for its places, set beside the drawing, and never part of
the reel."""
from __future__ import annotations

import functools
import hashlib
import json
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageOps

from lib import sheets
from lib.frame import H, W
from lib.paths import Fail

KINDS = (".png", ".jpg", ".jpeg", ".webp")
OVER = "#E0007A"      # the drawing's outlines over its image


def find(video: Path, name: str) -> Path | None:
    """An image by its name, whatever kind of file the generator gives."""
    found = [f for f in (video / "images" / (name + kind) for kind in KINDS) if f.is_file()]
    if len(found) > 1:
        raise Fail(f"{' and '.join(f.name for f in found)} in {video / 'images'}: one of them is {name}, the other goes")
    return found[0] if found else None


def named(video: Path, name: str) -> Path:
    if not (file := find(video, name)):
        raise Fail(f"no image {name} in {video / 'images'}: a drawing is made over its image (stage 02)")
    return file


def digest(image: Path) -> str:
    """What an image says, short, and what its rows name in it."""
    held = pictures(image.parents[1]).get(image.stem)
    return hashlib.sha256(image.read_bytes() + json.dumps(list(held.things) if held else []).encode()).hexdigest()[:16]


def made_over(drawing: Path, image: Path) -> bool:
    """Whether a drawing (its folder vectors/N03) was made over this image as it is now."""
    kept = drawing / "images.json"
    return not kept.is_file() or json.loads(kept.read_text(encoding="utf-8")).get(image.stem) == digest(image)


def ground(im: Image.Image) -> tuple[tuple[int, int, int], float]:
    """The colour that most of a picture's edge has, and how much of the edge has it."""
    import numpy as np
    px = np.asarray(im.convert("RGB").resize((270, 480), Image.BOX)).astype(int)
    edge = np.concatenate([px[:3].reshape(-1, 3), px[-3:].reshape(-1, 3), px[:, :3].reshape(-1, 3), px[:, -3:].reshape(-1, 3)])
    kinds, at, n = np.unique(edge // 12, axis=0, return_inverse=True, return_counts=True)
    colour = np.median(edge[at.ravel() == n.argmax()], 0)
    return tuple(int(v) for v in colour), float((np.abs(edge - colour).max(1) <= 12).mean())


def fitted(file: Path) -> Image.Image:
    """The image at the frame's size, filling it; one of things apart whole, its ground going on around it."""
    with Image.open(file) as im:
        im = im.convert("RGB")
        held = pictures(file.parents[1]).get(file.stem)
        return ImageOps.fit(im, (W, H), Image.LANCZOS) if not held or held.place else ImageOps.pad(im, (W, H), Image.LANCZOS, ground(im)[0])


@functools.cache
def pictures(video: Path) -> dict:
    """The images that the scene descriptions name, or none while there are none."""
    from lib.script import scenes_of
    try:
        return scenes_of(video).images
    except Fail:
        return {}


def outlined(drawing: Image.Image, image: Image.Image) -> Image.Image:
    """The drawing's outlines over its image: where they leave the image's own, the drawing left its place."""
    edges = drawing.convert("RGB").filter(ImageFilter.GaussianBlur(1)).filter(ImageFilter.FIND_EDGES).split()
    line = ImageChops.lighter(ImageChops.lighter(*edges[:2]), edges[2]).point(lambda v: 255 if v > 14 else 0).filter(ImageFilter.MaxFilter(3))
    ImageDraw.Draw(line).rectangle((0, 0, line.width - 1, line.height - 1), outline=0, width=3)      # the frame's own edge
    out = Image.blend(image.convert("L").convert("RGB"), Image.new("RGB", image.size, "white"), 0.35)
    out.paste(OVER, (0, 0), line)
    return out


def part(im: Image.Image, at: tuple[int, int, int, int], width: int) -> Image.Image:
    """A part of a frame (left, top, width, height), at this width."""
    left, top, w, h = at
    return im.convert("RGB").crop((left, top, left + w, top + h)).resize((width, round(h * width / w)), Image.LANCZOS)


def ruled(im: Image.Image, at: tuple[int, int, int, int]) -> Image.Image:
    """That part under a grid, its rulers around it in the frame's own pixels. Every fifth line is yellow."""
    (left, top, w, h), side, font = at, 56, sheets.font(20)
    k, step = im.width / w, next(s for s in (10, 20, 50, 100) if w / s <= 12)
    glass = Image.new("RGBA", im.size)
    draw, out = ImageDraw.Draw(glass), Image.new("RGB", (im.width + 2 * side, im.height + 2 * side), sheets.BACK)
    write = ImageDraw.Draw(out)
    for across, start, size in ((True, left, w), (False, top, h)):
        for v in range(-(-start // step) * step, start + size + 1, step):
            p, fifth = round((v - start) * k), not v % (5 * step)
            for d, colour in ((0, (246, 201, 39, 210) if fifth else (255, 255, 255, 110)), (1, (0, 0, 0, 110))):
                draw.line((p + d, 0, p + d, im.height) if across else (0, p + d, im.width, p + d), fill=colour)
            for far in (side // 2, (out.height if across else out.width) - side // 2):
                write.text((p + side, far) if across else (far, p + side), str(v), fill=sheets.NAME if fifth else sheets.PLAIN, font=font, anchor="mm")
    out.paste(Image.alpha_composite(im.convert("RGBA"), glass).convert("RGB"), (side, side))
    return out


def row(panels: list[Image.Image], gap: int = 10) -> Image.Image:
    """Pictures of one height side by side."""
    out = Image.new("RGB", (sum(p.width for p in panels) + gap * (len(panels) - 1), max(p.height for p in panels)), sheets.BACK)
    x = 0
    for p in panels:
        out.paste(p, (x, 0))
        x += p.width + gap
    return out


def column(rows: list[Image.Image], gap: int = 10) -> Image.Image:
    """Pictures one under the other."""
    out = Image.new("RGB", (max(r.width for r in rows), sum(r.height for r in rows) + gap * (len(rows) - 1)), sheets.BACK)
    y = 0
    for r in rows:
        out.paste(r, (0, y))
        y += r.height + gap
    return out


def strays(drawing: Image.Image, image: Image.Image, by: int = 55) -> Image.Image:
    """Where the drawing is not as its image, by more than so many levels, but for a line's width along edges: white on black."""
    one, two = drawing.convert("RGB"), image.convert("RGB")
    off = ImageChops.difference(one, two).split()
    return ImageChops.lighter(ImageChops.lighter(*off[:2]), off[2]).point(lambda v: 255 if v > by else 0).filter(ImageFilter.MinFilter(3)).filter(ImageFilter.MaxFilter(7))


def worst(off: Image.Image, most: int = 4) -> list[tuple[int, int, int, int]]:
    """The parts of the frame (left, top, width, height) that hold the largest places marked, each once."""
    left, out = off.copy(), []
    while len(out) < most:
        held = left.reduce(8).filter(ImageFilter.BoxBlur(7))      # each pixel: how much is marked about it
        if not (peak := held.getextrema()[1]):
            break
        y, x = (8 * v + 4 for v in divmod(held.tobytes().index(peak), held.width))
        box = left.crop((max(x - 90, 0), max(y - 90, 0), min(x + 90, W), min(y + 90, H))).getbbox()
        x0, y0 = max(x - 90, 0) + box[0], max(y - 90, 0) + box[1]
        x1, y1 = x0 + box[2] - box[0], y0 + box[3] - box[1]
        side = min(max(x1 - x0, y1 - y0) + 60, W)
        at = min(max((x0 + x1 - side) // 2, 0), W - side), min(max((y0 + y1 - side) // 2, 0), H - side)
        out.append((*at, side, side))
        left.paste(0, (*at, at[0] + side, at[1] + side))
    return out


def beside(image: Image.Image, drawing: Image.Image, k: int) -> Image.Image:
    """The image, its drawing, and where the drawing is not as the image, or the drawing's outlines over it where most of it is not,
    each at 1/k of the frame; then the first two at arm's length, and under them all the image and the drawing where they differ
    most, larger."""
    small = lambda im, k: im.convert("RGB").resize((W // k, H // k), Image.LANCZOS)
    far = Image.new("RGB", (W // (3 * k), H // k), sheets.BACK)
    far.paste(small(image, 3 * k), (0, 0))
    far.paste(small(drawing, 3 * k), (0, H // (3 * k) + 10))
    off = strays(drawing, image)
    traced = off.histogram()[255] < 0.2 * W * H
    over = Image.blend(image.convert("L").convert("RGB"), Image.new("RGB", image.size, "white"), 0.35) if traced else outlined(drawing, image)
    if traced:
        over.paste(OVER, (0, 0), off)
    top = row([small(image, k), small(drawing, k), small(over, k), far])
    if not (traced and (places := worst(off))):
        return top
    side = (top.width - 70) // 8
    return column([top, row([part(im, at, side) for at in places for im in (image, drawing)])])
