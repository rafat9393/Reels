"""SVG files as the tools read and draw them."""
from __future__ import annotations

import io
import re
import xml.etree.ElementTree as ET
from pathlib import Path

from PIL import Image

from lib.frame import H, W
from lib.paths import Fail

NS = "http://www.w3.org/2000/svg"
XLINK = "http://www.w3.org/1999/xlink"
ET.register_namespace("", NS)
ET.register_namespace("xlink", XLINK)


def focused(data: bytes) -> bytes:
    """Every radial gradient with its focal point written out. AniCraft 0.3.0 reads a gradient in the drawing's own units that leaves
    it out, as VectorCraft writes them all, with its light thrown to the edge of the circle (its crates/svg: coord("fx", cx, …))."""
    tag = re.compile(rb"<radialGradient\b[^>]*?(?=\s*/?>)")
    said = lambda t, name: (m := re.search(rb"\s" + name + rb"""\s*=\s*["']([^"']*)""", t)) and m.group(1)
    own = {said(t, b"id") for t in tag.findall(data) if said(t, b"fx") or said(t, b"fy")}

    def one(m):
        t, base = m.group(0), said(m.group(0), rb"(?:xlink:)?href")
        for f, c in ((b"fx", b"cx"), (b"fy", b"cy")):
            at = said(t, c) or (None if base else b"50%")      # what a gradient leaves out it takes from the one it refers to
            if at and not said(t, f) and (base or b"").lstrip(b"#") not in own - {None}:
                t += b' %s="%s"' % (f, at)
        return t
    return tag.sub(one, data)


def draw(data: bytes, width: int) -> Image.Image:
    """An SVG as an RGBA picture of this width."""
    data = re.sub(rb'<\w+\b[^>]*\bid="pivot-[^>]*?/>', b"", data)      # a drawing's pivot circles are marks, never part of the picture
    import cairosvg
    return Image.open(io.BytesIO(cairosvg.svg2png(bytestring=data, output_width=width))).convert("RGBA")


def box(file: Path) -> tuple[float, float, float, float]:
    """Where an SVG's artboard lies in its own units: x, y, width and height."""
    top = ET.fromstring(file.read_bytes())
    said = [float(x) for x in re.findall(r"-?[\d.]+", top.get("viewBox") or "")]
    if len(said) != 4:
        side = [re.match(r"\s*([\d.]+)", top.get(k) or "") for k in ("width", "height")]
        if not all(side):
            raise Fail(f"{file}: an SVG with no viewBox and no size")
        said = [0.0, 0.0, *(float(m[1]) for m in side)]
    return tuple(said)


def region(file: Path, at: tuple[float, float, float, float], k: float) -> Image.Image:
    """A part of an SVG (left, top, width, height in its own units), k pixels to a unit."""
    top = ET.fromstring(file.read_bytes())
    wide, high = max(round(at[2] * k), 1), max(round(at[3] * k), 1)
    top.set("viewBox", f"{at[0]:g} {at[1]:g} {at[2]:g} {at[3]:g}")
    top.set("width", str(wide))
    top.set("height", str(high))
    top.set("preserveAspectRatio", "none")
    return draw(ET.tostring(top), wide)


def frame(file: Path, ground: tuple[int, int, int] | None = None) -> Image.Image:
    """A whole-frame drawing as it stands on its artboard; one of things apart, on the ground of its image."""
    im = draw(file.read_bytes(), W)
    if im.size != (W, H):
        raise Fail(f"{file} is {im.width}×{im.height} at {W} wide, not a {W}×{H} frame")
    return Image.alpha_composite(Image.new("RGBA", im.size, (*ground, 255)), im) if ground else im
