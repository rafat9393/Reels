"""SVG files as the tools read and draw them."""
from __future__ import annotations

import io
import json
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


# ---------- a whole frame ----------

def as_seen(data: bytes, view: dict) -> bytes:
    """A drawing as one of its scenes shows it: the parts not on the stage left out, and the camera's part of it on the frame."""
    top = ET.fromstring(data)
    gone = {f"part-{name}" for name in view.get("without", [])}
    if missing := gone - {el.get("id") for el in top.iter()}:
        raise Fail(f"{view['scene']}: without names no part {', '.join(sorted(x[5:] for x in missing))}")
    for parent in list(top.iter()):
        for el in [x for x in parent if x.get("id") in gone]:
            parent.remove(el)
    k = 100 / view.get("zoom", 100)
    w, h = W * k, H * k
    top.set("viewBox", f"{view.get('x', W / 2) - w / 2:g} {view.get('y', H / 2) - h / 2:g} {w:g} {h:g}")
    top.set("width", str(W))
    top.set("height", str(H))
    return ET.tostring(top)


def frame(file: Path, view: dict | None = None) -> Image.Image:
    """A whole-frame drawing as it stands on its artboard, or as one of its scenes shows it."""
    data = file.read_bytes()
    im = draw(as_seen(data, view) if view else data, W)
    if im.size != (W, H):
        raise Fail(f"{file} is {im.width}×{im.height} at {W} wide, not a {W}×{H} frame")
    return im


def views(folder: Path) -> list[dict]:
    """What each scene that a drawing carries shows of it, or nothing when it carries one."""
    return json.loads((folder / "views.json").read_text(encoding="utf-8"))


def scene_frame(folder: Path, scene: str) -> Image.Image:
    """A drawing (its folder vectors/N03) as one of the scenes it carries shows it."""
    file = folder / "drawing.svg"
    if not file.is_file():
        raise Fail(f"{folder.name} is not drawn yet: no {file}")
    seen = {v["scene"]: v for v in views(folder)}
    if seen and scene not in seen:
        raise Fail(f"{folder.name} carries no {scene}; it carries {', '.join(seen)}")
    return frame(file, seen.get(scene))
