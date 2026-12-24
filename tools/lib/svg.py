"""SVG files as the tools read, recolour and draw them."""
from __future__ import annotations

import io
import json
import re
import shutil
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path

from PIL import Image, ImageOps

from lib.frame import H, W
from lib.paths import Fail

NS = "http://www.w3.org/2000/svg"
XLINK = "http://www.w3.org/1999/xlink"
ET.register_namespace("", NS)
ET.register_namespace("xlink", XLINK)


def plain(data: bytes) -> bytes:
    """Expand the entities of an internal DOCTYPE (Illustrator exports) and drop it: safe parsers refuse entities."""
    m = re.search(rb"<!DOCTYPE[^\[>]*\[(.*?)\]\s*>", data, re.S)
    if not m:
        return data
    entities = dict(re.findall(rb'<!ENTITY\s+(\w+)\s+"([^"]*)"\s*>', m.group(1)))
    return re.sub(rb"&(\w+);", lambda e: entities.get(e.group(1), e.group(0)), data[: m.start()] + data[m.end():])


def is_svg(data: bytes) -> bool:
    """Whether the bytes parse as XML whose root element is <svg> (an HTML error page that mentions <svg> is not)."""
    try:
        return ET.fromstring(plain(data)).tag.rsplit("}", 1)[-1].lower() == "svg"
    except ET.ParseError:
        return False


def recoloured(data: bytes, colours: dict[str, str], name: str) -> bytes:
    """An SVG with its hex colours swapped by a map, all at once: the map VectorCraft's recolor.apply takes."""
    def full(c: str) -> str:
        c = c.lower()
        return "#" + "".join(x * 2 for x in c[1:]) if len(c) == 4 else c
    swap, used = {full(k): v for k, v in colours.items()}, set()

    def one(m):
        c = full(m.group(0).decode())
        used.add(c)
        return swap.get(c, m.group(0).decode()).encode()
    data = re.sub(rb"(?<![(\w])#(?:[0-9a-fA-F]{6}|[0-9a-fA-F]{3})\b", one, data)
    if set(swap) - used:
        raise Fail(f"recolour: {', '.join(sorted(set(swap) - used))} not in {name}; its colours: {', '.join(sorted(used))}")
    return data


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
    try:
        import cairosvg
        png = cairosvg.svg2png(bytestring=data, output_width=width)
    except ImportError:
        exe = shutil.which("rsvg-convert")
        if not exe:
            raise Fail("no SVG renderer: cairosvg is not in the tools' Python (tools/install_tools.sh)") from None
        ran = subprocess.run([exe, "-w", str(width), "-f", "png"], input=data, capture_output=True)
        if ran.returncode:
            raise Fail(f"rsvg-convert: {ran.stderr.decode(errors='replace').strip()[-300:]}") from None
        png = ran.stdout
    return Image.open(io.BytesIO(png)).convert("RGBA")


def trimmed(file: Path, px: int, ink: str | None = None, colours: dict[str, str] | None = None) -> Image.Image:
    """An icon, or the photo of a real subject, cut to what it shows, its longest side px."""
    if file.suffix.lower() != ".svg":
        im = Image.open(file).convert("RGBA")
    else:
        data = plain(file.read_bytes())
        if ink:
            data = data.replace(b"currentColor", ink.encode())
        im = draw(recoloured(data, colours, file.name) if colours else data, px * 2)
    if box := im.getchannel("A").getbbox():
        im = im.crop(box)
    k = px / max(im.size)
    return im.resize((max(1, round(im.width * k)), max(1, round(im.height * k))), Image.LANCZOS)


# ---------- a whole frame ----------

def as_seen(data: bytes, view: dict) -> bytes:
    """A drawing as one of its scenes shows it: the parts not on the stage left out, and the camera's part of it on the frame."""
    top = ET.fromstring(data)
    gone = {f"part-{name}" for name in view.get("without", [])}
    if missing := gone - {el.get("id") for el in top.iter()}:
        raise Fail(f"{view.get('scene', 'a look')}: without names no part {', '.join(sorted(x[5:] for x in missing))}")
    for parent in list(top.iter()):
        for el in [x for x in parent if x.get("id") in gone]:
            parent.remove(el)
    k = 100 / view.get("zoom", 100)
    w, h = W * k, H * k
    top.set("viewBox", f"{view.get('x', W / 2) - w / 2:g} {view.get('y', H / 2) - h / 2:g} {w:g} {h:g}")
    top.set("width", str(W))
    top.set("height", str(H))
    return ET.tostring(top)


def frame(file: Path, view: dict | None = None, colours: dict[str, str] | None = None) -> Image.Image:
    """A whole-frame drawing as it stands on its artboard, or as one of its scenes shows it."""
    data = file.read_bytes()
    data = recoloured(data, colours, file.name) if colours else data
    im = draw(as_seen(data, view) if view else data, W)
    if im.size != (W, H):
        raise Fail(f"{file} is {im.width}×{im.height} at {W} wide, not a {W}×{H} frame")
    return im


def chosen(need: Path) -> Path:
    """What was chosen for a need: its drawing, or the photo of a real subject."""
    found = next((need / n for n in ("chosen.png", "chosen.svg") if (need / n).is_file()), None)
    if not found:
        raise Fail(f"nothing is chosen yet for {need.name} (no chosen.svg or chosen.png in {need})")
    return found


def scene_frame(drawing: Path, scene: str | None, colours: dict[str, str] | None = None) -> Image.Image:
    """A need's drawing (its folder vectors/N03, or another version of it as a file there) as one of the scenes it carries shows
    it; or the photo of a real subject, filling the frame."""
    file = chosen(drawing) if drawing.is_dir() else drawing
    if not file.is_file():
        raise Fail(f"no {file}")
    if file.suffix.lower() != ".svg":
        with Image.open(file) as im:
            return ImageOps.fit(im.convert("RGBA"), (W, H), Image.LANCZOS)
    pick = next((p for p in (file.parent / "pick.json", file.parent.parent / "pick.json") if p.is_file()), None)
    views = {v["scene"]: v for v in json.loads(pick.read_text(encoding="utf-8")).get("scenes") or []} if pick else {}
    if scene and views and scene not in views:
        raise Fail(f"{pick.parent.name} carries no {scene}; it carries {', '.join(views)}")
    return frame(file, views.get(scene), colours)
