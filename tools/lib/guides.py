"""The generated image each drawing is made over: images/N03.png, and images/N03-S05.png for a scene that shows the drawing otherwise.
It is a guide: read for its places, set beside the drawing, and never part of the reel."""
from __future__ import annotations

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
        raise Fail(f"no image {name} in {video / 'images'}: a drawing is made over its generated image (stage 02)")
    return file


def of(video: Path, need: str, scene: str | None) -> Path:
    """The image a drawing is made over, as this scene shows it when it has one of its own."""
    return (scene and find(video, f"{need}-{scene}")) or named(video, need)


def fitted(file: Path) -> Image.Image:
    """The image at the frame's size, filling it."""
    with Image.open(file) as im:
        return ImageOps.fit(im.convert("RGB"), (W, H), Image.LANCZOS)


def seen(im: Image.Image, view: dict | None) -> Image.Image:
    """The part of it a scene's camera shows, as lib/svg.py shows the drawing."""
    if not view:
        return im
    k = 100 / view.get("zoom", 100)
    x, y, w, h = view.get("x", W / 2), view.get("y", H / 2), W * k, H * k
    return im.transform((W, H), Image.EXTENT, (x - w / 2, y - h / 2, x + w / 2, y + h / 2), Image.BICUBIC, fillcolor=sheets.BACK)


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


def beside(image: Image.Image, drawing: Image.Image, k: int) -> Image.Image:
    """The image, its drawing, and the drawing's outlines over the image, each at 1/k of the frame; then the first two at arm's length."""
    small = lambda im, k: im.convert("RGB").resize((W // k, H // k), Image.LANCZOS)
    far = Image.new("RGB", (W // (3 * k), H // k), sheets.BACK)
    far.paste(small(image, 3 * k), (0, 0))
    far.paste(small(drawing, 3 * k), (0, H // (3 * k) + 10))
    return row([small(image, k), small(drawing, k), small(outlined(drawing, image), k), far])
