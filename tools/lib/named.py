"""How a drawing's script begins (tools/images.py shapes): a line for the place or for each thing of its image, which takes all its
shapes, one for each joint that its row names, to be filled in, and one for each part. Where a part is SAM 3 finds by its name, and the
image's own shapes (lib/shapes.py) that lie there are its part; its outline serves only through a shape that two parts share.

It is asked at Roboflow, which the images are sent to, with the key in ROBOFLOW_API_KEY. The key is read when it is asked and is in no
file and no message. Without it, or with no answer, the shapes of these parts are gathered by their numbers."""
from __future__ import annotations

import base64
import http.client
import io
import json
import os
import re
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from lib import contour, guides, record, shapes
from lib.frame import H, W

KEY = "ROBOFLOW_API_KEY"
SERVICE = "https://serverless.roboflow.com/sam3/concept_segment"
WORDS = 16         # one request takes no more
WAIT = 60          # seconds for an answer
STRAY = 5          # px: how far its outline runs beside an edge of the image
SHARE = 0.1        # of a shape, or of the part if that is smaller: a piece cut off that is no larger is not meant
SOFT = 20          # px on each side over which a cut is smoothed, or a third of the thinner side's half: its outline goes in steps
SAME = 0.7         # of what two things cover together: when they share more, they are one
NUMBER = r"[-_](\d+)$"      # of a name that several have
SMOOTH = 8         # px: how far the curves of a cut may pass from it


@dataclass
class Thing:
    """What the service found for a word: where, and how sure it is."""
    word: str
    sure: float
    at: np.ndarray


# ---------- asking ----------

def key() -> str:
    return os.environ.get(KEY, "").strip()


def word(name: str) -> str:
    """A part's name as the thing it is: man.arm-2 is an arm."""
    return re.sub(NUMBER, "", name.rpartition(".")[2]).replace("-", " ").replace("_", " ")


def asked(name: str, image: Path, words: list[str]) -> list[tuple[str, float, list]]:
    """What the service finds in a drawing's image for each word: how sure it is of it, and its outlines."""
    held, out = io.BytesIO(), []
    guides.fitted(image).save(held, "PNG")
    for k in range(0, len(words), WORDS):
        body = {"id": name, "image": {"type": "base64", "value": base64.b64encode(held.getvalue()).decode()}, "format": "polygon",
                "prompts": [{"type": "text", "text": w} for w in words[k:k + WORDS]]}
        request = urllib.request.Request(SERVICE, json.dumps(body).encode(), {"Content-Type": "application/json", "Accept": "application/json",
                                                                              "User-Agent": "drawing-tools/1.0", "Authorization": f"Bearer {key()}"})
        with urllib.request.urlopen(request, timeout=WAIT) as answer:
            said = json.load(answer)
        out += [(r["echo"]["text"], float(p["confidence"]), [[(float(x), float(y)) for x, y in line] for line in p["masks"] if len(line) > 2])
                for r in said["prompt_results"] for p in r["predictions"]]
    return out


def ask(video: Path, images: dict[str, Path], names: dict[str, list[str]]) -> dict[str, list[tuple]]:
    """The answers for these drawings, all asked at once; none for one that got no answer, and a line that says why."""
    if not key() or not images:
        return {}
    said: dict[str, str] = {}

    def one(name: str):
        began, failed = time.time(), ""
        try:
            return asked(name, images[name], list(dict.fromkeys(map(word, sorted(names[name])))))
        except (OSError, http.client.HTTPException, ValueError, KeyError, TypeError) as e:
            why = e.reason if type(e) is urllib.error.URLError else e
            failed = f": no answer, {type(why).__name__} {getattr(why, 'code', None) or getattr(why, 'errno', None) or ''}".rstrip()
        finally:
            record.log_time(video, f"SAM 3 {name}{failed}", began, not failed)
            said[name] = failed
    with ThreadPoolExecutor(4) as pool:
        out = {name: got for name, got in zip(images, pool.map(one, images)) if got is not None}
    print("".join(f"SAM 3 {name}{said[name]}\n" for name in images if said[name]), end="", flush=True)
    return out


# ---------- gathering ----------

def filled(outlines: list) -> np.ndarray:
    im = Image.new("1", (W, H))
    for line in outlines:
        ImageDraw.Draw(im).polygon(line, fill=1)
    return np.asarray(im)


def apart(things: list[Thing]) -> list[Thing]:
    """The things that are not one another: of two in one place, the one whose word has less, then the surer; and of one word, not a
    whole beside its pieces."""
    shared = lambda a, b: int((a.at & b.at).sum())
    count = lambda t: sum(x.word == t.word for x in things)
    kept: list[Thing] = []
    for t in sorted(things, key=lambda t: (count(t), -t.sure)):
        if all(shared(t, k) < SAME * (t.at | k.at).sum() for k in kept):
            kept.append(t)
    whole = lambda t: sum(shared(t, k) for k in kept if k is not t and k.word == t.word and shared(t, k) > 0.8 * k.at.sum()) > 0.6 * t.at.sum()
    return [t for t in kept if not whole(t)]


def parts(things: list[Thing], names: list[str]) -> dict[str, np.ndarray]:
    """Where each named part is, the largest first. A name takes all that its word found, or, with a number, one of them: they are
    counted from the left, and those past the last name go on in the count."""
    out, things = {}, apart(things)
    for w in dict.fromkeys(map(word, names)):
        found = sorted((t for t in things if t.word == w), key=lambda t: np.nonzero(t.at)[1].mean())
        mine = [n for n in names if word(n) == w]
        numbered = {int(m[1]): n for n in mine if (m := re.search(NUMBER, n))}
        for n in mine if not numbered else []:
            if found:
                out[n] = np.logical_or.reduce([t.at for t in found])
        for i, t in enumerate(found if numbered else [], 1):
            out[numbered.get(i) or f"{re.sub(NUMBER, '', mine[0])}-{i}"] = t.at
    return dict(sorted(out.items(), key=lambda kv: -kv[1].sum()))


def soft(m: np.ndarray, by: int) -> np.ndarray:
    """A mask blurred over so many pixels."""
    a = m.astype(np.float32)
    for axis in (0, 1, 0, 1):
        a = np.cumsum(np.pad(a, [(by + 1, by) if k == axis else (0, 0) for k in (0, 1)], mode="edge"), axis, dtype=np.float64)
        a = (np.take(a, range(2 * by + 1, a.shape[axis]), axis) - np.take(a, range(a.shape[axis] - 2 * by - 1), axis)).astype(np.float32) / (2 * by + 1)
    return a


def solid(m: np.ndarray) -> int:
    """How much of a mask there is without what is only an outline's stray beside an edge."""
    m = np.pad(m, 1)
    return int((shapes.spread(~shapes.spread(~m, STRAY), STRAY + 1) & m).sum())


def taken(shape: np.ndarray, part: np.ndarray, least: float) -> np.ndarray | None:
    """What of a shape is the part's: nothing (None), all of it, or, where both sides are pieces of their own, the piece that its
    outline cuts off, along a smooth line. least: a piece no larger than this is not one."""
    mine, rest = shape & part, shape & ~part
    if min(solid(mine), solid(rest)) <= least:
        return shape.copy() if mine.sum() > rest.sum() else None
    by = min(SOFT, int(min(shapes.depth(np.pad(side, 1), 1 << 9).max() for side in (mine, rest))) // 3)
    return shape & (soft(mine, by) > 0.5 * soft(shape, by))


def gather(found: shapes.Shapes, things: list[Thing], names: list[str], thing: str) -> list[dict]:
    """The lines of the parts in a thing, or in a place, which has no name; the largest first."""
    ours = found.whose == found.things.index(thing) + 1 if thing else np.ones(len(found.sizes), bool)
    mine = ours[found.own]
    inner = [Thing(t.word, t.sure, t.at & mine) for t in things if (t.at & mine).sum() > 0.5 * t.at.sum()]
    where, sizes = parts(inner, names), found.sizes
    area = {p: int(m.sum()) for p, m in where.items()}
    has: dict[int, dict[str, np.ndarray]] = {}      # of every shape, which part has what
    lines = {p: {"part": p, "shapes": []} for p in where}
    least = lambda n, *of: max(SHARE * min(sizes[n], *(area[p] for p in of)), shapes.CRUMB)

    def around(n: int) -> tuple[slice, slice]:
        x0, y0, x1, y1 = found.boxes[n]
        return slice(max(y0 - 9, 0), y1 + 9), slice(max(x0 - 9, 0), x1 + 9)
    for p, m in where.items():      # what a smaller part takes, it takes from the larger that it is on
        share = np.bincount(found.own.ravel(), m.ravel(), len(sizes))
        for n in np.nonzero((share > 0.01 * np.minimum(sizes, area[p])) & ours)[0].tolist():
            if (got := taken(found.own[around(n)] == n, m[around(n)], least(n, p))) is not None:
                left = {q: of_q & ~got for q, of_q in has.get(n, {}).items()}
                has[n] = {q: of_q for q, of_q in left.items() if solid(of_q) > least(n, q)} | {p: got}
    for n, who in sorted(has.items()):
        shape = found.own[around(n)] == n
        rest = shape & ~np.logical_or.reduce(list(who.values()))
        most = None if solid(rest) > least(n, *who) else next(iter(who))      # it has what the others leave
        for p, got in who.items():
            lines[p]["shapes"].append(n + 1)
            if p != most:
                got[~shape] = shapes.nearest(got, ~shape)[0]      # only the cut is drawn: beyond the shape's own edges it runs on to the box's
                y, x = (s.start for s in around(n))
                lines[p].setdefault("inside", {})[str(n + 1)] = re.sub(r"[\d.]+", lambda v: str(round(float(v[0]))),
                                                                       contour.path(got, np.full((4, *got.shape), 0.5), x, y, SMOOTH))
    for p in where:
        if on := p.rpartition(".")[0]:
            lines[p]["pivot"] = axis(where[p], where.get(on, mine))
    return sorted((lines[p] for p in where if lines[p]["shapes"]), key=lambda d: d["part"].count("."))      # what a part is in stands before it


def axis(m: np.ndarray, on: np.ndarray) -> list[int]:
    """The point a part turns about in the one it is on: its own middle where that one is all around it. Where it hangs from it, the
    point is seen, not measured, and stays empty."""
    rim = m & shapes.spread(~m, 1)
    if (rim & shapes.spread(on & ~m, 3)).sum() < 0.9 * rim.sum():
        return []
    y, x = np.argwhere(m).mean(0)
    return [round(float(x)), round(float(y))]


def line(d: dict) -> str:
    return json.dumps(d, separators=(",", ": ")) + "\n"


def begin(video: Path, images: dict[str, Path], found: dict[str, shapes.Shapes], pictures: dict) -> dict[str, list[dict]]:
    """The first lines of each of these images. A drawing's script begins with them, unless it has one. found: the shapes of those that
    have parts."""
    apart = {n: [x for parts in p.things.values() for x in parts] for n, p in pictures.items()}
    out, answers = {}, ask(video, {n: f for n, f in images.items() if apart[n]}, apart)
    for n in images:
        things = [Thing(w, sure, at) for w, sure, outlines in answers.get(n, []) if (at := filled(outlines)).any()]
        out[n] = [d for thing, parts in pictures[n].things.items() for d in ({"part": thing or "bg", "shapes": "rest"}, *(gather(found[n], things, parts, thing) if things and parts else ()),
                                                                             *({"joint": j, "at": [], "to": []} for j in pictures[n].joints[thing]))]
        if not (script := video / "vectors" / n / "edit" / f"{n}.jsonl").is_file():
            script.parent.mkdir(parents=True, exist_ok=True)
            script.write_text("".join(map(line, out[n])), encoding="utf-8")
    return out
