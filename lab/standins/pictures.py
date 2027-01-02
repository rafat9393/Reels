"""SVG files and pictures as the stand-ins draw them: each once at a size, then moved by a matrix."""
from __future__ import annotations

import functools
import io
import re

from PIL import Image


@functools.lru_cache(64)
def raster(data: bytes, k: float) -> Image.Image:
    """An SVG, k pixels to one of its units."""
    import cairosvg
    wide = float(re.search(rb'viewBox="[\s]*[-\d.eE]+[ ,]+[-\d.eE]+[ ,]+([\d.eE]+)', data).group(1))
    return Image.open(io.BytesIO(cairosvg.svg2png(bytestring=data, output_width=max(round(wide * k), 1)))).convert("RGBA")


@functools.lru_cache(128)
def cut(source, k: float) -> tuple[Image.Image, float, float] | None:
    """What a source shows, without the nothing around it, and where its corner lies from its middle, in its own units; source: an SVG's bytes, or the path of a picture."""
    if isinstance(source, bytes):
        im = raster(source, k)
    else:
        with Image.open(source) as whole:
            im, k = whole.convert("RGBA"), 1.0
    if not (box := im.getchannel("A").getbbox()):
        return None
    return im.crop(box), (box[0] - im.width / 2) / k, (box[1] - im.height / 2) / k


def times(a: tuple, b: tuple) -> tuple:
    return (a[0] * b[0] + a[2] * b[1], a[1] * b[0] + a[3] * b[1], a[0] * b[2] + a[2] * b[3], a[1] * b[2] + a[3] * b[3], a[0] * b[4] + a[2] * b[5] + a[4], a[1] * b[4] + a[3] * b[5] + a[5])


def back(m: tuple) -> tuple:
    a, b, c, d, e, f = m
    det = a * d - b * c
    return d / det, -b / det, -c / det, a / det, (c * f - d * e) / det, (b * e - a * f) / det


def put(frame: Image.Image, source, m: tuple, alpha: float, change=None) -> None:
    """Draws a source on a frame. m: from its own units, about its middle, to the frame's pixels."""
    large = max((m[0] ** 2 + m[1] ** 2) ** 0.5, (m[2] ** 2 + m[3] ** 2) ** 0.5)
    if alpha <= 0 or large < 0.002:
        return
    fine = next((k for k in (0.125, 0.25, 0.5, 1.0) if large <= k), 2.0)
    if not (shown := cut(source, fine)):
        return
    im, left, top = shown
    fine = fine if isinstance(source, bytes) else 1.0
    im = change(im) if change else im
    to = times(m, (1 / fine, 0, 0, 1 / fine, left, top))
    ends = [(to[0] * x + to[2] * y + to[4], to[1] * x + to[3] * y + to[5]) for x in (0, im.width) for y in (0, im.height)]
    x0, y0 = max(int(min(x for x, _ in ends)), 0), max(int(min(y for _, y in ends)), 0)
    x1, y1 = min(int(max(x for x, _ in ends)) + 2, frame.width), min(int(max(y for _, y in ends)) + 2, frame.height)
    if x0 >= x1 or y0 >= y1:
        return
    a, b, c, d, e, f = back(times((1, 0, 0, 1, -x0, -y0), to))
    out = im.transform((x1 - x0, y1 - y0), Image.AFFINE, (a, c, e, b, d, f), Image.BILINEAR)
    if alpha < 1:
        out.putalpha(out.getchannel("A").point(lambda v: round(v * alpha)))
    frame.alpha_composite(out, (x0, y0))
