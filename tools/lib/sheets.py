"""Sheets of pictures with their labels: every picture the tools draw for the executor to look at."""
from __future__ import annotations

import functools
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from lib.frame import SAFE, H, W
from lib.paths import root

BACK, NAME, PLAIN, BAD = "#1A1225", "#F6C927", "#FFFDF9", "#FF7A7A"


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


def stack(blocks: list[Image.Image], out: Path, height: int = 0) -> list[Path]:
    """Pictures one under another as sheet.png, and sheet-p2.png… where they pass this height. Older pages go first."""
    for old in out.parent.glob(f"{out.stem}*.png"):
        if old.stem == out.stem or old.stem.startswith(out.stem + "-p"):
            old.unlink()
    rows = [[]]
    for b in blocks:
        if rows[-1] and height and sum(x.height for x in rows[-1]) + b.height > height:
            rows.append([])
        rows[-1].append(b)
    written = []
    for k, row in enumerate(rows if blocks else [], 1):
        page, y = Image.new("RGB", (max(b.width for b in row), sum(b.height for b in row)), BACK), 0
        for b in row:
            page.paste(b, (0, y))
            y += b.height
        written.append(out if k == 1 else out.with_name(f"{out.stem}-p{k}.png"))
        page.save(written[-1])
    return written


def pages(tiles: list[Tile], out: Path, cols: int, per: int = 0) -> list[Path]:
    """The tiles on sheets of `per` each."""
    per = per or len(tiles) or 1
    return stack([grid(tiles[p:p + per], cols) for p in range(0, len(tiles), per)], out, 1)
