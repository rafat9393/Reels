"""The frame, and what rules/ARABIC-TEXT.md sets for the text on it: its sizes, its safe area, its contrast and how fast it is typed.

A change to one of them is made here alone."""
from __future__ import annotations

W, H, FPS = 1080, 1920, 30
SECONDS = (60, 90)             # a reel's length (WORKFLOW.md)
SAFE = (150, 220, 930, 1480)   # where text may stand: x0, y0, x1, y1
CONTRAST = 4.5
TYPED_S = 0.8                  # a line is typed in this time at most, one frame at least a step
# token -> (font family, weight, px at 1080×1920, line height)
TOKENS = {"t-display": ("Cairo", 900, 96, 1.30), "t-quote": ("Cairo", 700, 72, 1.35), "t-body": ("Readex Pro", 500, 62, 1.40),
          "t-label": ("Readex Pro", 600, 50, 1.40), "t-min": ("Readex Pro", 500, 42, 1.40)}
STROKE_BLUR = 1.5              # px at 1080×1920: the thinnest stroke of the smallest text size is about 4–5 px


def rgb(h: str) -> tuple[int, int, int]:
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def hexc(c) -> str:
    return "#%02X%02X%02X" % tuple(int(round(v)) for v in c[:3])


def unsafe(left: float, top: float, right: float, bottom: float) -> str:
    """What is wrong with letters that lie in this box, or nothing."""
    if left >= SAFE[0] and top >= SAFE[1] and right <= SAFE[2] and bottom <= SAFE[3]:
        return ""
    return (f"its letters lie at x {left:.0f}–{right:.0f}, y {top:.0f}–{bottom:.0f}, outside the safe area "
            f"x {SAFE[0]}–{SAFE[2]}, y {SAFE[1]}–{SAFE[3]}")


def letters_mask(card, x0: int, y0: int):
    """Where a text card's letters sit on the frame, widened by 6 px for the edge that must stand out too."""
    from PIL import Image, ImageFilter
    mask = Image.new("L", (W, H), 0)
    mask.paste(card.getchannel("A").point(lambda v: 255 if v > 40 else 0).filter(ImageFilter.MaxFilter(13)), (x0, y0))
    return mask


def worst(im, colour: str, mask) -> tuple[float, tuple]:
    """Lowest contrast of a colour against the image under the mask (the image's size, 255 where letters sit), and the
    background colour where it happens. It is measured at the size of the thinnest text stroke (STROKE_BLUR), so a detail
    as wide as a stroke counts and grain does not."""
    import numpy as np
    from PIL import ImageFilter
    box = mask.getbbox()
    if not box:
        return 99.0, (0, 0, 0)
    box = max(0, box[0] - 8), max(0, box[1] - 8), min(im.width, box[2] + 8), min(im.height, box[3] + 8)      # past the blur's reach
    blurred = im.crop(box).convert("RGB").filter(ImageFilter.GaussianBlur(STROKE_BLUR))
    behind = np.asarray(blurred, np.float64)[np.asarray(mask.crop(box).convert("L")) > 127]
    if not len(behind):
        return 99.0, (0, 0, 0)

    def light(c):
        c = np.asarray(c, np.float64) / 255
        return np.where(c <= 0.03928, c / 12.92, ((c + 0.055) / 1.055) ** 2.4) @ np.array([0.2126, 0.7152, 0.0722])
    back, ink = light(behind), light(rgb(colour))
    ratio = (np.maximum(back, ink) + 0.05) / (np.minimum(back, ink) + 0.05)
    i = int(np.argmin(ratio))
    return float(ratio[i]), tuple(int(round(v)) for v in behind[i])


def unlike(a, b) -> tuple[float, tuple]:
    """How much of the frame two pictures of it show differently, past what the edges of two renderers differ by, and where."""
    from PIL import ImageChops, ImageFilter
    soft = [im.convert("RGB").filter(ImageFilter.GaussianBlur(STROKE_BLUR)) for im in (a, b)]
    red, green, blue = ImageChops.difference(*soft).split()
    seen = ImageChops.lighter(ImageChops.lighter(red, green), blue).point(lambda v: 255 if v > 24 else 0).filter(ImageFilter.MinFilter(5))      # an edge is thinner
    return sum(seen.histogram()[1:]) / (W * H), seen.getbbox() or (0, 0, 0, 0)
