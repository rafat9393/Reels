"""What the other tools share: the frame, its safe area, how contrast is measured, and where the tools are installed. Not a
command.

A change to the safe area (rules/REELS-FORMAT.md §2) or to the contrast floor (rules/DESIGN.md §6) is made here alone. A tool
imports this file before any installed package: whichever python3 started it, it goes on in the tools' own Python."""
from __future__ import annotations

import os
import re
import shutil
import sys
from pathlib import Path

W, H, FPS = 1080, 1920, 30
SAFE = (150, 220, 930, 1480)   # rules/REELS-FORMAT.md §2: x0, y0, x1, y1
CONTRAST = 4.5                 # rules/DESIGN.md §6
STROKE_BLUR = 1.5              # px at 1080×1920: the thinnest stroke of the smallest text size is about 4–5 px
REPO = Path(__file__).resolve().parent.parent


def in_repo(p: Path) -> bool:
    """Whether a path lies in the repository: what belongs to a video never does (WORKFLOW.md §2)."""
    return p.expanduser().resolve().is_relative_to(REPO)


def reels_root() -> Path:
    """Where tools/install_tools.sh put the programs, the fonts and the libraries: REELS_ROOT, or the folder this repository
    was cloned into as tools/repo (WORKFLOW.md §2.1), whatever HOME is, or ~/reels."""
    if "REELS_ROOT" not in os.environ and (REPO.parent.name, REPO.name) == ("tools", "repo"):
        return REPO.parent.parent
    return Path(os.environ.get("REELS_ROOT", "~/reels")).expanduser()


def find(exe: str) -> str | None:
    """A program where tools/install_tools.sh put it, or in PATH."""
    installed = reels_root() / "tools" / "bin" / exe
    return str(installed) if installed.exists() else shutil.which(exe)


def newest(folder: Path, stem: str) -> Path | None:
    """The highest version of an output: script-v3.md over script-v2.md."""
    found = [(int(m.group(1)), p) for p in folder.glob(f"{stem}-v*.md") if (m := re.fullmatch(rf"{stem}-v(\d+)", p.stem))]
    return max(found)[1] if found else None


def _own_python() -> None:
    venv = reels_root() / "tools" / "venv"
    python = venv / "bin" / "python"
    if Path(sys.argv[0]).resolve().parent == REPO / "tools" and python.is_file() and Path(sys.prefix).resolve() != venv.resolve():
        os.execv(python, [str(python), *sys.argv])


_own_python()


def rgb(h: str) -> tuple[int, int, int]:
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def hexc(c) -> str:
    return "#%02X%02X%02X" % tuple(int(round(v)) for v in c[:3])


def lum(c) -> float:
    def ch(v):
        v = v / 255
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    r, g, b = (ch(float(x)) for x in c[:3])
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a, b) -> float:
    la, lb = sorted((lum(a), lum(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def worst(im, box, colour, mask=None) -> tuple[float, tuple]:
    """Lowest contrast of `colour` against the image, inside box, or under mask when one is given (a mask the size of the
    image, 255 where letters sit), and the background colour where it happens. It is measured at the size of the thinnest
    text stroke (STROKE_BLUR), so a detail as wide as a stroke counts and grain does not."""
    import numpy as np
    from PIL import ImageFilter
    rgb_im = im.convert("RGB").filter(ImageFilter.GaussianBlur(STROKE_BLUR))
    if mask is not None:
        sel = np.asarray(mask.convert("L")) > 127
    else:
        sel = np.zeros((im.height, im.width), bool)
        x0, y0, x1, y1 = box
        sel[max(0, y0):max(0, y1), max(0, x0):max(0, x1)] = True
    a = np.asarray(rgb_im, np.float64)[sel]
    if not len(a):
        return 99.0, (0, 0, 0)
    c = a / 255
    lin = np.where(c <= 0.03928, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    lb = lin @ np.array([0.2126, 0.7152, 0.0722])
    lc = lum(colour)
    ratio = (np.maximum(lb, lc) + 0.05) / (np.minimum(lb, lc) + 0.05)
    i = int(np.argmin(ratio))
    return float(ratio[i]), tuple(int(round(v)) for v in a[i])


def letters_mask(card, x0: int, y0: int):
    """Where a text card's letters sit on the frame, widened by 6 px for the edge that must stand out too."""
    from PIL import Image, ImageFilter
    mask = Image.new("L", (W, H), 0)
    mask.paste(card.getchannel("A").point(lambda v: 255 if v > 40 else 0).filter(ImageFilter.MaxFilter(13)), (x0, y0))
    return mask


def draw_safe(im, x: int = 0, y: int = 0, k: int = 3, colour: str = "#6E6A75") -> None:
    """The safe area's outline on a frame drawn at 1/k with its corner at x, y."""
    from PIL import ImageDraw
    ImageDraw.Draw(im).rectangle([x + SAFE[0] // k, y + SAFE[1] // k, x + SAFE[2] // k, y + SAFE[3] // k], outline=colour)
