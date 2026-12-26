"""The reel's Arabic text, shaped here alone, in Pillow with libraqm: a transparent card for each line, and its typing steps."""
from __future__ import annotations

import functools
import hashlib
import math
import re
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFont, features

from lib.frame import CONTRAST, EDGE, FPS, SAFE, TOKENS, TYPED_S, contrasts, hexc, letters_mask, unsafe, worst
from lib.paths import Fail, pins, root
from lib.script import Line

FILES = {"Cairo": ("Cairo[slnt,wght].ttf", "CAIRO_SHA"), "Readex Pro": ("ReadexPro[HEXP,wght].ttf", "READEX_SHA")}
SAFE_W = SAFE[2] - SAFE[0]
STEPS = round(TYPED_S * FPS)
SS = 8  # Pillow with raqm draws a line as one mask, yet at 1x it leaves thin semi-transparent seams where Arabic letters join (Cairo
        # 900 at 96 px: 45 seam columns, alpha down to 132; Cairo 700 at 72: 40, down to 59; measured 2026-12-19). Drawing at 4x alone
        # left faint ones (Cairo 700: 11, alpha 225). Drawing at 8x, closing the mask with a 3 px max filter and reducing leaves none in
        # any token, and widths move by 2 px at most.


def font_file(family: str) -> Path:
    """A pinned font, once its bytes are the ones the reel was made with."""
    name, sha = FILES[family]
    path = root() / "tools" / "fonts" / name
    if not path.is_file():
        raise Fail(f"no font {path} (tools/install_tools.sh)")
    if hashlib.sha256(path.read_bytes()).hexdigest() != pins()[sha]:
        raise Fail(f"{path} is not the pinned font: its sha256 differs (tools/install_tools.sh)")
    return path


@functools.cache
def font(token: str):
    if not features.check("raqm"):
        raise Fail("Pillow without libraqm: Arabic would come out unjoined (tools/install_tools.sh)")
    family, weight, px, _ = TOKENS[token]
    f = ImageFont.truetype(str(font_file(family)), px * SS, layout_engine=ImageFont.Layout.RAQM)
    name = lambda axis: axis["name"].decode() if isinstance(axis["name"], bytes) else axis["name"]
    f.set_variation_by_axes([weight if name(x).lower() == "weight" else 0 for x in f.get_variation_axes()])      # the order is the file's
    return f


def bare(text: str) -> str:
    return text.replace("{", "").replace("}", "")


def width(f, text: str) -> float:
    """Width in final pixels of text shaped with a font loaded at SS times the size."""
    left, _, right, _ = f.getbbox(text, direction="rtl", language="ar") if text else (0, 0, 0, 0)
    return (right - left) / SS


# ---------- its lines on the card ----------

def broken(f, text: str) -> list[str]:
    """A line as the lines of its card: broken at every //, and where a part does not fit the safe width, at the fewest and most
    balanced word boundaries, never leaving one word alone when that can be avoided."""
    if "//" in text:
        return [line for part in text.split("//") if part.strip() for line in broken(f, part.strip())]
    words = text.split()
    n, wide = len(words), functools.cache(lambda i, j: width(f, bare(" ".join(words[i:j]))))
    if wide(0, n) <= SAFE_W:
        return [text]

    @functools.cache
    def best(start: int, lines: int, least: int):
        """The breaks of the words from `start` on, over this many lines: (the widest line, where each ends)."""
        if not lines:
            return (0.0, ()) if start == n else None
        found = None
        for end in range(start + least, n + 1):
            if wide(start, end) > SAFE_W:
                break
            rest = best(end, lines - 1, least)
            if rest and (found is None or max(wide(start, end), rest[0]) < found[0]):
                found = (max(wide(start, end), rest[0]), (end, *rest[1]))
        return found
    for lines in range(2, n + 1):
        for least in (2, 1):
            if got := best(0, lines, least):
                return [" ".join(words[a:b]) for a, b in zip((0, *got[1]), got[1])]
    return [text]


def draw_line(f, text: str, ink: str, accent: str | None, box) -> Image.Image:
    """One shaped line as one coverage mask at SS times its size, closed at the joins and reduced; the {keyword} takes the accent
    colour inside its word box. The line hangs from its right edge, where Arabic starts, so a prefix of it drawn with the whole
    line's box lands exactly where those letters sit in the whole line."""
    plain = bare(text)
    pad = math.ceil(f.size * 0.25)                             # room for marks and descending tails
    w, h = box[2] - box[0] + 2 * pad, box[3] - box[1] + 2 * pad
    mask = Image.new("L", (w, h), 0)
    if plain:
        ImageDraw.Draw(mask).text((pad - box[0], pad - box[1]), plain, font=f, fill=255, anchor="ra", direction="rtl", language="ar")
    for x, y in ((1, 0), (0, 1)):      # a 3 px max filter, which closes the join seams and grows each edge by 1/SS px
        mask = ImageChops.lighter(ImageChops.lighter(mask, ImageChops.offset(mask, x, y)), ImageChops.offset(mask, -x, -y))
    colour = Image.new("RGB", (w, h), ink)
    if m := re.search(r"\{([^}]+)\}", text):
        # the word alone, measured from the line's right edge; the marks around it (، ؟ « ») keep the ink colour
        lead, word, _ = re.fullmatch(r"(\W*)(.*?)(\W*)", m.group(1), re.S).groups()
        before = text[: m.start()] + lead
        after = plain[len(before) + len(word):]
        at = lambda t: pad - box[0] - f.getlength(t, direction="rtl", language="ar")
        gap = max(2, f.size // 10)      # room for a letter that reaches past its own width, into the space beside it
        right = at(before) + (gap if not before or before[-1].isspace() else 0)
        left = at(before + word) - (gap if not after or after[0].isspace() else 0)
        colour.paste(accent, (max(0, int(left)), 0, min(w, int(right)), h))
    size = max(1, round(w / SS)), max(1, round(h / SS))
    out = colour.resize(size, Image.BOX).convert("RGBA")
    out.putalpha(mask.resize(size, Image.LANCZOS))
    return out


# ---------- its typing steps ----------

def first(line: str, n: int) -> str:
    """The first n characters of a line, counted without the keyword's braces, which stay around them."""
    out, k, inside = "", 0, False
    for ch in line:
        if ch not in "{}" and k == n:
            break
        out, k, inside = out + ch, k + (ch not in "{}"), ch == "{" or (inside and ch != "}")
    return out + ("}" if inside else "")


def typing(lines: list[str], unit: str) -> list[list[int]]:
    """For each step, how many characters of each line show. A word step ends at a word's end; a letter step ends after a letter
    and its marks (shadda, tanween), so that a letter never shows without them."""
    plain, steps = [bare(line) for line in lines], []
    for i, text in enumerate(plain):
        for j, ch in enumerate(text):
            after = text[j + 1] if j + 1 < len(text) else " "
            if not ch.isspace() and not unicodedata.combining(after) and (unit == "letter" or after.isspace()):
                steps.append([len(p) if k < i else j + 1 if k == i else 0 for k, p in enumerate(plain)])
    return steps


def seams(alpha) -> tuple[int, int]:
    """Columns where a pixel under 235 sits between two opaque ones for 3 rows or more in a row, and the lowest of them. Two dots
    touching at a corner make one such row; a seam at a letter join makes a vertical line of them."""
    import numpy as np
    a = np.asarray(alpha, np.int16)
    gap = np.zeros(a.shape, bool)
    gap[:, 1:-1] = (a[:, 1:-1] < 235) & (a[:, :-2] >= 250) & (a[:, 2:] >= 250)
    run = gap[:-2] & gap[1:-1] & gap[2:] if len(a) > 2 else gap[:0]
    columns = run.any(axis=0)
    return int(columns.sum()), int(a[:, columns][gap[:, columns]].min()) if columns.any() else 255


# ---------- a card ----------

@dataclass
class Card:
    """A line's card, its typing steps, what cards.json keeps of it, and what is wrong with it."""
    image: Image.Image
    steps: list[Image.Image]
    kept: dict
    fails: list[str] = field(default_factory=list)


def laid(line: Line) -> tuple:
    """A line as it lies on its card: its font, its lines, the box of each at SS times its size, and the step from one to the next."""
    f, (_, _, px, height) = font(line.token), TOKENS[line.token]
    lines = broken(f, line.text)
    # one top and one bottom for every line of the card (the highest mark and the deepest tail of any line), so that each keeps its
    # whole height and all sit on baselines one step apart
    boxes = [f.getbbox(bare(x), anchor="ra", direction="rtl", language="ar") for x in lines]
    top, bottom = min(b[1] for b in boxes), max(b[3] for b in boxes)
    return f, lines, [(b[0], top, b[2], bottom) for b in boxes], round(px * height)


def room(line: Line) -> tuple[int, int]:
    """The width and height that a line's letters take on the frame, with the edge that must stand out around them."""
    _, _, boxes, step = laid(line)
    return (round(max(b[2] - b[0] for b in boxes) / SS) + 2 * EDGE, round((boxes[0][3] - boxes[0][1]) / SS) + step * (len(boxes) - 1) + 2 * EDGE)


def make(line: Line, ink: str, accent: str | None, align: str = "center", unit: str = "word") -> Card:
    f, lines, boxes, step = laid(line)
    drawn = [draw_line(f, x, ink, accent, b) for x, b in zip(lines, boxes)]
    w, h = max(im.width for im in drawn), drawn[0].height + step * (len(drawn) - 1)

    def canvas(images) -> Image.Image:
        out = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        for k, im in enumerate(images):
            if im:
                out.alpha_composite(im, ((w - drawn[k].width) // (2 if align == "center" else 1), k * step))
        return out
    card = canvas(drawn)
    typed = [canvas([im if n == len(bare(x)) else draw_line(f, first(x, n), ink, accent, b) if n else None for im, x, b, n in zip(drawn, lines, boxes, cut)])
             for cut in typing(lines, unit)]
    count, low = seams(card.getchannel("A"))
    kept = {"id": line.id, "text": line.text, "token": line.token,
            "size": [w, h], "file": f"{line.id}.png",
            "type": {"unit": unit, "steps": len(typed), "dir": f"{line.id}.type", "max_frames_per_step": max(1, STEPS // max(1, len(typed)))}}
    made = Card(card, typed, kept)
    alpha = card.getchannel("A")
    if typed and typed[-1].tobytes() != card.tobytes():
        made.fails.append("the last typing step differs from the card")
    if len(typed) > STEPS:
        made.fails.append(f"{len(typed)} typing steps; a line is typed in {TYPED_S} s, {STEPS} steps at most: type it word by word")
    if max(alpha.crop(b).getextrema()[1] for b in ((0, 0, w, 1), (0, h - 1, w, h), (0, 0, 1, h), (w - 1, 0, w, h))):
        made.fails.append("letters touch the card's edge, so part of a letter or a mark is cut off")
    if count:
        made.fails.append(f"{count} seams at letter joins, alpha down to {low}")
    if "{" in line.text and re.search(r"[A-Za-z0-9]", line.text):
        made.fails.append("a keyword in a line with Latin letters or digits cannot be coloured")
    return made


def corner(card: Image.Image, x: float, y: float) -> tuple[int, int]:
    """Where a card's corner stands when its centre is at x, y: a whole pixel, or its letters blur."""
    return round(x - card.width / 2), round(y - card.height / 2)


def place(frame: Image.Image, card: Image.Image, x: float, y: float) -> None:
    left, top = corner(card, x, y)
    whole = Image.new("RGBA", frame.size)
    whole.paste(card, (left, top))
    frame.alpha_composite(whole)


def stands(card: Image.Image, x: float, y: float, ground: Image.Image, colours: dict[str, str]) -> tuple[list[str], float, tuple]:
    """What is wrong with a card at a place on a picture, its lowest contrast there, and the box its letters take."""
    left, top = corner(card, x, y)
    a, b, c, d = card.getchannel("A").getbbox()
    outside, mask, lowest = unsafe(left + a, top + b, left + c, top + d), letters_mask(card, left, top), 99.0
    fails = [outside] if outside else []
    for name, colour in colours.items():
        ratio, behind = worst(ground, colour, mask)
        lowest = min(lowest, ratio)
        if ratio < CONTRAST:
            fails.append(f"{name} {colour} at worst {ratio:.2f}:1, on {hexc(behind)} behind it, under {CONTRAST}:1")
    return fails, lowest, mask.getbbox() or (0, 0, 0, 0)


def nearest(card: Image.Image, x: float, y: float, ground: Image.Image, colours) -> tuple[float, float] | None:
    """The place nearest to x, y where a card stands on a picture in these colours, or None: how many pixels that a colour does not
    stand out from lie under its letters, at every place of the safe area at once."""
    import numpy as np
    size, (w, h) = (ground.height, ground.width), (card.width, card.height)
    a, b, c, d = card.getchannel("A").getbbox()
    left, top = np.arange(SAFE[0] - a, SAFE[2] - c + 1), np.arange(SAFE[1] - b, SAFE[3] - d + 1)      # the card's corner
    if not len(left) or not len(top):
        return None
    dull = np.logical_or.reduce([contrasts(ground, colour)[0] < CONTRAST for colour in colours])
    mask = np.asarray(letters_mask(card, 0, 0))[:h, :w] > 0
    under = np.fft.irfft2(np.fft.rfft2(dull, size) * np.conj(np.fft.rfft2(mask, size)), size)
    clear = under[top[:, None], left] < 0.5
    if not clear.any():
        return None
    far = np.where(clear, np.hypot(left + w / 2 - x, (top + h / 2 - y)[:, None]), np.inf)
    j, i = np.unravel_index(far.argmin(), far.shape)
    return float(left[i] + w / 2), float(top[j] + h / 2)
