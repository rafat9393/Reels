"""Sheets of pictures with their labels: every picture the tools draw for the executor to look at."""
from __future__ import annotations

import functools
import os
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFont

from lib.frame import SAFE, H, W
from lib.paths import root

BACK, NAME, PLAIN, BAD = "#1A1225", "#F6C927", "#FFFDF9", "#FF7A7A"
AS_BEFORE: set[Path] = set()      # the pictures of this run that came out as they were


@functools.cache
def font(size: int = 18):
    """The reel's own Readex Pro, which writes Latin and Arabic labels; or Pillow's, before the tools are installed."""
    try:
        return ImageFont.truetype(str(root() / "tools" / "fonts" / "ReadexPro[HEXP,wght].ttf"), size)
    except OSError:
        return ImageFont.load_default(size)


@dataclass
class Tile:
    """A picture and what is written under it: its name, then a second line."""
    picture: Image.Image
    name: str
    more: str = ""
    ok: bool = True


def fit_text(draw, text: str, width: int, size: int) -> str:
    while text and draw.textlength(text, font=font(size)) > width:
        text = text[:-2] + "…" if len(text) > 2 else ""
    return text


def framed(im: Image.Image, k: int, safe: bool = True) -> Image.Image:
    """A frame at 1/k of its size, on the sheet's own ground, with the safe area's outline over it."""
    small = Image.new("RGB", (W // k, H // k), BACK)
    part = im.convert("RGBA").resize(small.size, Image.LANCZOS)
    small.paste(part, (0, 0), part)
    if safe:
        ImageDraw.Draw(small).rectangle([v // k for v in SAFE], outline="#9A93A6")
    return small


def grid(tiles: list[Tile], cols: int, gap: int = 16) -> Image.Image:
    """The tiles in rows, each with its label under it."""
    w, h = max(t.picture.width for t in tiles), max(t.picture.height for t in tiles)
    label, across = 56 if any(t.more for t in tiles) else 34, min(cols, len(tiles))
    sheet = Image.new("RGB", (across * (w + gap) + gap, -(-len(tiles) // across) * (h + label + gap) + gap), BACK)
    draw = ImageDraw.Draw(sheet)
    for i, t in enumerate(tiles):
        x, y = gap + i % across * (w + gap), gap + i // across * (h + label + gap)
        sheet.paste(t.picture, (x, y), t.picture if t.picture.mode == "RGBA" else None)
        draw.text((x, y + h + 6), fit_text(draw, t.name, w, 18), fill=NAME if t.ok else BAD, font=font(18))
        draw.text((x, y + h + 32), fit_text(draw, t.more, w, 15), fill=PLAIN if t.ok else BAD, font=font(15))
    return sheet


def under(picture: Image.Image, lines: list[str], size: int = 20) -> Image.Image:
    """A picture with these lines written below it, each from a row of its own."""
    rows, high = [], round(1.4 * size)
    for line in lines:
        rows.append("")
        for word in line.split():
            longer = f"{rows[-1]} {word}".strip()
            rows = [*rows[:-1], longer] if font(size).getlength(longer) <= picture.width - 8 else [*rows, word]
    out = Image.new("RGB", (picture.width, picture.height + high * len(rows) + 8), BACK)
    out.paste(picture, (0, 0))
    draw = ImageDraw.Draw(out)
    for i, said in enumerate(rows):
        draw.text((picture.width / 2, picture.height + size + high * i), said, fill=PLAIN, font=font(size), anchor="mm")
    return out


def alike(im: Image.Image, file: Path) -> bool:
    """Whether a picture is the one in this file."""
    if not file.is_file():
        return False
    with Image.open(file) as was:
        return was.size == im.size and not ImageChops.difference(was.convert("RGB"), im.convert("RGB")).getbbox()


def saved(im: Image.Image, out: Path) -> Path:
    """Writes a picture to be looked at, and marks the one that is as it was."""
    (AS_BEFORE.add if alike(im, out) else AS_BEFORE.discard)(out)
    im.save(out)
    return out


def together(what: str, files, look: str = "") -> list[Path]:
    """What a tool that draws pictures ends with: the new ones, which are looked at side by side, and what is looked for in them; then
    those that are as they were, which are not opened again (WORKFLOW.md §3). Answers with the new."""
    new, same = [f for f in files if f not in AS_BEFORE], [f for f in files if f in AS_BEFORE]
    if new:
        print(f"open together, {what}{listed(new)}" + (f"\n{look}" if look else ""), flush=True)
    if same:
        print(f"as before, {what}{listed(same)}", flush=True)
    return new


def listed(files: list[Path]) -> str:
    """Where files are, their folder said once."""
    folder = Path(os.path.commonpath([f.parent for f in files]))
    return f": {files[0]}" if len(files) == 1 else f", in {folder}: " + " ".join(str(f.relative_to(folder)) for f in files)


def pages(tiles: list[Tile], out: Path, cols: int, per: int = 0) -> list[Path]:
    """The tiles on sheets of `per` each: sheet.png, then sheet-p2.png…"""
    per = per or len(tiles) or 1
    written = [saved(grid(tiles[at:at + per], cols), out if not at else out.with_name(f"{out.stem}-p{at // per + 1}.png")) for at in range(0, len(tiles), per)]
    for old in out.parent.glob(f"{out.stem}-p[0-9]*.png"):
        if old not in written:
            old.unlink()
    return written
