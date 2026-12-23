"""What the other tools share: the frame, its safe area, and how contrast is measured. Not a command.

A change to the safe area (rules/REELS-FORMAT.md §2) or to the contrast floor (rules/DESIGN.md §6) is made here alone."""
from __future__ import annotations

from pathlib import Path

W, H, FPS = 1080, 1920, 30
SAFE = (150, 220, 930, 1480)   # rules/REELS-FORMAT.md §2: x0, y0, x1, y1
CONTRAST = 4.5                 # rules/DESIGN.md §6
REPO = Path(__file__).resolve().parent.parent


def in_repo(p: Path) -> bool:
    """Whether a path lies in the repository: what belongs to a video never does (WORKFLOW.md §2)."""
    return p.expanduser().resolve().is_relative_to(REPO)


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
