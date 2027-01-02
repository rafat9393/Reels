"""The flat shapes of a drawing's image, numbered (tools/images.py shapes), and the parts a drawing's script makes of them
(tools/vectors.py): each shape's outline as it is seen in the image, gone on under everything that stands in front of it."""
from __future__ import annotations

import hashlib
import heapq
import json
import os
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, replace
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageFilter

from lib import contour
from lib.frame import H, W, hexc
from lib.paths import Fail

NEAR = 3.0         # steps of colour (Oklab × 100) within which two flat colours are one
MOST = 40          # flat colours in one image: where it has more, only those farther apart count
SPECK = 40         # px: what is smaller belongs to what is around it
WORTH = 50         # what the picture loses where two areas are made one, for each px of the border between them: with less, they are one
MISSED = 10        # steps of colour that the shapes are off their image, where the eye sees that something is missing
FADE = 4           # px over which one colour fades into the next
BLUR = 12          # levels that a blend of two colours may be off
SLIGHT = 24        # px: a piece no wider than this, that no part takes, goes whole to one of those beside it
CRUMB = 200        # px: what a cut leaves of a shape on its own, no larger than this, is not meant
PAST = 120         # px: how far a shape cut by the frame's edge goes on beyond it
STILL = "~"        # after a part's name: what stands still before it while it turns
RIM = 3            # px that a shape goes on under its neighbour whatever is drawn behind it, so that no gap shows between them
NECK = 0.7         # of the side of a square as large as a piece: what is no wider than this is a neck that joins it to the rest
THING = 1000       # px: the least that a neck joins to the rest
ARM = 10           # px on each side of a point of an outline, over which its turn inwards is measured
HAZE = 6           # px on each side of a border: where the image changes little over them, no edge stands there
NEEDS = 1.5e9      # bytes of memory that finding the shapes of one image may take
SIDES = ((-1, 0), (0, 1), (1, 0), (0, -1))      # above, right of, below, left of


@dataclass
class Shapes:
    """An image's shapes: whose every pixel is (0 is the largest), and of each its colour, its size, its box, which area of one
    colour it is a piece of, and its gradient (as paint.setFill takes it) where it fades from one colour into another. Of an image that
    holds things apart, also the things' names, and which of them each shape is of, from 1, or 0 where it is their ground."""
    image: np.ndarray
    own: np.ndarray
    colours: np.ndarray
    sizes: np.ndarray
    boxes: list[tuple]
    of: np.ndarray
    fades: dict[int, dict]
    things: list[str] | None = None
    whose: np.ndarray | None = None

    def rest(self, part: str) -> set[int]:
        """The numbers of the shapes that a part which takes the rest takes them from: all, or those of its thing."""
        if self.things is None:
            return set(range(1, len(self.sizes) + 1))
        if part not in self.things:
            raise Fail(f"part {part}: the rest is what is left of a thing of the image: {', '.join(self.things)}")
        return {int(n) + 1 for n in np.nonzero(self.whose == self.things.index(part) + 1)[0]}

    def within(self, outline: str) -> set[int]:
        """The numbers of the shapes that lie in an outline by more than half."""
        held = np.bincount(self.own.ravel(), covered(outline)[PAST:-PAST, PAST:-PAST].ravel(), len(self.sizes))
        return {int(n) + 1 for n in np.nonzero(2 * held > self.sizes)[0]}

    def fill(self, n: int) -> dict:
        return {"gradient": self.fades[n]} if n in self.fades else {"color": hexc(self.colours[n])}

    def shade(self, n: int) -> str:
        """The colour of a shape, or the two that it fades between."""
        return "–".join(self.fades[n]["stops"][k]["color"] for k in (0, -1)) if n in self.fades else hexc(self.colours[n])

    def said(self, number: int) -> str:
        """A shape as a line names it, by its number: its colour, its size and its middle."""
        n, (a, b, c, d) = number - 1, self.boxes[number - 1]
        return f"{number} {self.shade(n)} {self.sizes[n]} px at {(a + c) // 2},{(b + d) // 2}"

    def painted(self) -> np.ndarray:
        """The frame in the shapes' own colours."""
        return painted(self.own, self.colours, self.fades)


@dataclass
class Part:
    """A line {"part": ...} of a drawing's script (tools/vectors.py --help)."""
    name: str
    shapes: list[int]
    pivot: tuple[float, float] | None
    inside: dict[int, str | np.ndarray]
    behind: dict[int, str | np.ndarray]
    fill: dict[int, dict]
    but: set[int] | None = None      # it takes what no other part has whole, but these: the rest, or what lies in an outline
    outline: str | None = None       # drawn around them
    redrawn: bool = False            # they are taken away, and the steps after its line draw it
    parent: str | None = None        # the part that it stands in
    turns: str | None = None         # drawn round the circle that it turns in, about its own axis
    stray: np.ndarray | None = None      # the thin lines of its colours along it, which are of nothing
    circle: object | None = None      # that circle, as it was found (lib/turning.py)


def part(d: dict) -> Part:
    """A part line as it was written."""
    if more := set(d) - {"part", "shapes", "but", "pivot", "turns", "inside", "behind", "fill", "redrawn"}:
        raise Fail(f"a part line takes no {', '.join(sorted(more))}")
    taken = d.get("shapes") if isinstance(d.get("shapes"), str) else None
    if "but" in d and not taken:
        raise Fail('"but" goes with shapes that are not said by number: "rest", or an outline')
    try:
        said = {k: {int(n): v for n, v in d.get(k, {}).items()} for k in ("inside", "behind", "fill")}
        p = Part(str(d["part"]), [] if taken else [int(n) for n in d.get("shapes", [])], tuple(map(float, d["pivot"])) if "pivot" in d else None, **said,
                 but={int(n) for n in d.get("but", [])} if taken else None, outline=taken if taken != "rest" else None,
                 redrawn=bool(d.get("redrawn")), turns=d.get("turns") and str(d["turns"]))
    except (KeyError, TypeError, ValueError, AttributeError) as e:
        raise Fail(f"not a part line: {type(e).__name__} {e}") from e
    if p.pivot and len(p.pivot) != 2:
        raise Fail(f"part {p.name}: a pivot is [x, y]")
    if p.turns and p.pivot:
        raise Fail(f'part {p.name}: "turns" finds its axis: it goes without a pivot')
    return p if taken else own_only(p)


def own_only(p: Part) -> Part:
    if other := {*p.inside, *p.behind, *p.fill} - set(p.shapes):
        raise Fail(f"part {p.name}: {', '.join(map(str, sorted(other)))} is none of its shapes")
    return p


def shared_out(found: Shapes, parts: list[Part]) -> list[Part]:
    """The parts, each with its shapes by number: those said so, then those in an outline, from the front to the back, then the rest."""
    whole, taken = {n for p in parts for n in p.shapes if n not in p.inside}, {}
    for p in [*(p for p in reversed(stood(parts)) if p.outline), *(p for p in parts if p.but is not None and not p.outline)]:
        mine = found.rest(p.name.partition(".")[0] if p.outline else p.name) - whole - p.but
        if p.outline and not (mine := mine & found.within(p.outline)):
            raise Fail(f"part {p.name}: no shape lies in its outline, by more than half, that is of {p.name.partition('.')[0]} and that no part in front of it has")
        taken[p.name] = own_only(replace(p, shapes=sorted(mine | {*p.inside})))
        whole |= mine - {*p.inside}
    return [taken.get(p.name, p) for p in parts]


# ---------- finding them ----------

def even(rgb: np.ndarray) -> np.ndarray:
    """Colours in Oklab, where equal steps look equal, × 100; a little lifted, because on a screen two blacks look the same."""
    c = (np.asarray(rgb, np.float32) + 10) / 265
    c = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    c = np.cbrt(c @ np.array([[0.4122214708, 0.2119034982, 0.0883024619], [0.5363325363, 0.6806995451, 0.2817188376],
                              [0.0514459929, 0.1073969566, 0.6299787005]], np.float32))
    return c @ np.array([[0.2104542553, 1.9779984951, 0.0259040371], [0.7936177850, -2.4285922050, 0.7827717662],
                         [-0.0040720468, 0.4505937099, -0.8086757660]], np.float32) * 100


def each(px: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """The colours that there are in a picture, and which of them each pixel has: what is worked out of a colour is worked out of each once."""
    code = px.astype(np.int32) @ np.array([1 << 16, 1 << 8, 1], np.int32)
    there = np.zeros(1 << 24, bool)
    there[code.ravel()] = True
    found = np.nonzero(there)[0]
    number = np.zeros(1 << 24, np.int32)
    number[found] = np.arange(len(found))
    return np.stack([found >> 16, found >> 8 & 255, found & 255], 1).astype(np.uint8), number[code]


def far(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    return ((a[:, None] - b[None]) ** 2).sum(2)


def palette(px: np.ndarray) -> np.ndarray:
    """The flat colours among these pixels: each colour met, the most common first, is one already found or a new one; then every
    one settles in the middle of its own."""
    _, at, n = np.unique((px // 6).astype(np.int64) @ np.array([1 << 16, 1 << 8, 1]), return_inverse=True, return_counts=True)
    colour = even(np.stack([np.bincount(at, px[:, k]) for k in range(3)], 1) / n[:, None])
    order, near, found = np.argsort(-n, kind="stable"), NEAR, None
    while found is None or len(found) > MOST:
        found, near = colour[order[:1]], near if found is None else near * 1.15
        for i in order:
            if len(found) <= 4 * MOST and far(found, colour[i:i + 1]).min() > near ** 2:
                found = np.concatenate([found, colour[i:i + 1]])
        for _ in range(6):
            to = far(colour, found).argmin(1)
            weight = np.bincount(to, n, len(found))
            found = (np.stack([np.bincount(to, n * colour[:, k], len(found)) for k in range(3)], 1) / np.maximum(weight, 1)[:, None])[weight > SPECK]
            weight = weight[weight > SPECK]
            while len(found) > 1:      # two that settled together are one
                apart = far(found, found) + np.eye(len(found)) * 1e9
                i, j = np.unravel_index(apart.argmin(), apart.shape)
                if apart[i, j] >= near ** 2:
                    break
                found[i] = (found[i] * weight[i] + found[j] * weight[j]) / (weight[i] + weight[j])
                weight[i] += weight[j]
                found, weight = np.delete(found, j, 0), np.delete(weight, j)
    return found


def spread(m: np.ndarray, by: int) -> np.ndarray:
    """A mask grown by so many pixels each way."""
    return cv2.dilate(m.astype(np.uint8), np.ones((2 * by + 1, 2 * by + 1), np.uint8)) > 0


def areas(label: np.ndarray) -> np.ndarray:
    """The areas of one label that hold together, numbered."""
    new = np.ones(label.shape, bool)
    new[:, 1:] = label[:, 1:] != label[:, :-1]
    run = np.cumsum(new).reshape(label.shape) - 1      # a stretch of one row
    n, same = int(run[-1, -1]) + 1, label[1:] == label[:-1]
    a, b = np.divmod(np.unique(run[:-1][same] * n + run[1:][same]), n)
    top = np.arange(n)
    while True:
        was, low = top.copy(), np.minimum(top[a], top[b])
        np.minimum.at(top, top[a], low)
        np.minimum.at(top, top[b], low)
        while not np.array_equal(top[top], top):
            top = top[top]
        if np.array_equal(was, top):
            return np.unique(top, return_inverse=True)[1][run]


def depth(m: np.ndarray, beyond: int) -> np.ndarray:
    """How far each pixel of a mask is from the first outside it, up, down, left or right; beyond: how far off the picture's own
    edge counts as outside."""
    out = np.full(m.shape, 1 << 14, np.int32)
    for axis in (0, 1):
        n = np.arange(m.shape[axis], dtype=np.int32).reshape((-1, 1) if axis == 0 else (1, -1))
        before = n - np.maximum.accumulate(np.where(m, -beyond, n), axis)
        past = np.flip(np.minimum.accumulate(np.flip(np.where(m, m.shape[axis] - 1 + beyond, n), axis), axis), axis) - n
        out = np.minimum(out, np.minimum(before, past))
    return out


def nearest(own: np.ndarray, hole: np.ndarray, gone: np.ndarray | None = None) -> tuple[np.ndarray, np.ndarray]:
    """Whose the nearest pixel outside the hole is, for each pixel of the hole (in the order of np.nonzero), and how far it is,
    squared; gone: other pixels that do not count."""
    gone = hole if gone is None else hole | gone
    x, y, w, h = cv2.boundingRect(gone.view(np.uint8))
    cut = slice(max(y - 1, 0), y + h + 1), slice(max(x - 1, 0), x + w + 1)
    own, hole, gone = own[cut], hole[cut], gone[cut]
    _, label = cv2.distanceTransformWithLabels(np.uint8(gone), cv2.DIST_L2, 5, labelType=cv2.DIST_LABEL_PIXEL)
    at = np.zeros(int(label.max()) + 1, np.int64)
    at[label[~gone]] = np.nonzero(~gone.ravel())[0]
    at, (y, x) = at[label[hole]], np.nonzero(hole)
    there = np.divmod(at, own.shape[1])
    return own.ravel()[at], (there[0] - y) ** 2 + (there[1] - x) ** 2


def joined(own: np.ndarray, label: np.ndarray, colour: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """The areas, two beside each other made one while that loses less than WORTH of the picture, the least first; and the label of each."""
    n, x, y = int(own.max()) + 1, *(np.concatenate([a.ravel(), b.ravel()]).astype(np.int64) for a, b in ((own[1:], own[:, 1:]), (own[:-1], own[:, :-1])))
    sizes, kind = np.bincount(own.ravel()).astype(float), np.zeros(n, np.int64)
    kind[own] = label
    mean = (np.stack([np.bincount(own.ravel(), colour[..., k].ravel()) for k in range(3)], 1) / sizes[:, None]).tolist()
    size, to, turn, beside, apart = sizes.tolist(), np.arange(n), [0] * n, [{} for _ in range(n)], x != y
    for pair, border in zip(*(v.tolist() for v in np.unique(np.minimum(x, y)[apart] * n + np.maximum(x, y)[apart], return_counts=True))):
        a, b = divmod(pair, n)
        beside[a][b] = beside[b][a] = border
    lost = lambda a, b: sum((p - q) ** 2 for p, q in zip(mean[a], mean[b])) * size[a] * size[b] / (size[a] + size[b]) / beside[a][b]
    due = [(lost(a, b), a, b, 0, 0) for a in range(n) for b in beside[a] if a < b]
    heapq.heapify(due)
    while due and due[0][0] < WORTH:
        _, a, b, *then = heapq.heappop(due)
        if b not in beside[a] or then != [turn[a], turn[b]]:      # one of them is gone, or another than it was
            continue
        a, b = (a, b) if size[a] >= size[b] else (b, a)
        mean[a] = [(p * size[a] + q * size[b]) / (size[a] + size[b]) for p, q in zip(mean[a], mean[b])]
        to[b], turn[a], size[a] = a, turn[a] + 1, size[a] + size[b]
        for c, border in beside[b].items():
            del beside[c][b]
            if c != a:
                beside[a][c] = beside[c][a] = beside[a].get(c, 0) + border
        beside[b] = {}
        for c in beside[a]:
            heapq.heappush(due, (lost(a, c), a, c, turn[a], turn[c]))
    while not np.array_equal(to[to], to):
        to = to[to]
    names, new = np.unique(to, return_inverse=True)
    return new[own], kind[names]


def contacts(own: np.ndarray, of: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Of the areas chosen, the areas each touches, and along how many pixels."""
    a = np.concatenate([own[1:].ravel(), own[:-1].ravel(), own[:, 1:].ravel(), own[:, :-1].ravel()])
    b = np.concatenate([own[:-1].ravel(), own[1:].ravel(), own[:, :-1].ravel(), own[:, 1:].ravel()])
    touch = (a != b) & of[a]
    pairs, times = np.unique(a[touch] * len(of) + b[touch], return_counts=True)
    return *np.divmod(pairs, len(of)), times


def rims(own: np.ndarray, deep: np.ndarray, rgb: np.ndarray, hair: bool = True) -> np.ndarray:
    """The thin areas that are no shape but the edge between two others: the blend of their colours, or, with hair, a hair's breadth between them."""
    sizes = np.bincount(own.ravel())
    n = len(sizes)
    mean = np.stack([np.bincount(own.ravel(), rgb[..., k].ravel(), n) for k in range(3)], 1) / sizes[:, None]
    solid, out = np.bincount(own.ravel(), deep.ravel(), n), np.zeros(n, bool)
    slight = solid < 0.08 * sizes
    one, by, times = contacts(own, slight)
    for i in np.nonzero(slight)[0]:
        mine = one == i
        sides = by[mine][times[mine] > 0.2 * times[mine].sum()]
        out[i] = hair and len(sides) > 1 and not solid[i]
        for j, p in enumerate(sides):
            for q in sides[:j]:
                way = mean[q] - mean[p]
                t = (mean[i] - mean[p]) @ way / max(way @ way, 1)
                out[i] |= bool(way @ way > 400 and 0.08 < t < 0.92 and np.linalg.norm(mean[p] + t * way - mean[i]) < 16)
    return out


def thin(label: np.ndarray, solid: np.ndarray, beside: np.ndarray, colour: np.ndarray, flat: np.ndarray) -> None:
    """Gives each thin line, and each thin end of a shape, its colour, which is nowhere on it alone: what stands on one colour and
    is not of it. An end is of the shape it runs into when its colour fades from that one's; a line has the colour that it has
    farthest from its ground."""
    count, ground = beside.sum(2), beside.argmax(2)
    line = (count == 1) & ~solid & (label != ground)
    if not line.any():
        return
    y, x = np.nonzero(line)
    mine = np.unique(areas(line.astype(np.int8))[y, x], return_inverse=True)[1]
    n, under = int(mine.max()) + 1, flat[ground[y, x]]
    away, most = ((colour[y, x] - under) ** 2).sum(1), np.zeros(n, np.float32)
    np.maximum.at(most, mine, away)
    full = away >= 0.6 * most[mine]
    votes = np.zeros((n, len(flat)))
    np.add.at(votes, (mine[full], label[y, x][full]), 1)
    own = votes.argmax(1)
    mean = lambda v: np.stack([np.bincount(mine[full], v[full, k], n) for k in range(3)], 1) / np.bincount(mine[full], minlength=n)[:, None]
    here, base = mean(colour[y, x]), mean(under)
    for dy, dx in SIDES:
        at = np.clip(y + dy, 0, H - 1), np.clip(x + dx, 0, W - 1)
        i, k = np.nonzero(beside[at] & (count[at] > 1)[:, None])
        for one, to in np.unique(np.stack([mine[i], k], 1), axis=0):
            way = flat[to] - base[one]
            t = (here[one] - base[one]) @ way / max(way @ way, 1)
            if t > 0.2 and ((base[one] + t * way - here[one]) ** 2).sum() < (2 * NEAR) ** 2:
                own[one] = to
    own = own[mine]
    is_own = (((colour[y, x] - flat[own]) ** 2).sum(1) < away) & (most[mine] > (2 * NEAR) ** 2)
    label[y[is_own], x[is_own]] = own[is_own]
    solid[y[is_own], x[is_own]] = True


def steps_from(m: np.ndarray) -> np.ndarray:
    """How many pixels away from a mask each pixel is, up to FADE."""
    out, (x, y, w, h) = np.full(m.shape, FADE + 1, np.uint8), cv2.boundingRect(m.view(np.uint8))
    if w:
        cut = slice(max(y - FADE, 0), y + h + FADE), slice(max(x - FADE, 0), x + w + FADE)
        out[cut] = np.minimum(cv2.distanceTransform(np.uint8(~m[cut]), cv2.DIST_C, 3), FADE + 1)
    return out


def between(label: np.ndarray, mixed: np.ndarray, away: np.ndarray, off: np.ndarray, which: np.ndarray, image: np.ndarray) -> None:
    """Gives each pixel of an edge its colour: of the flat areas beside it, the two that it stands between are those near on both
    sides whose blend it is, and it goes to the one it has more of. A third that only comes close there takes nothing."""
    y, x = np.nonzero(mixed & (away.min(2) <= FADE))
    near, px = away[y, x], image[y, x].astype(np.float32)
    own = np.where(near <= FADE, off[which[y, x]], np.inf).argmin(1)
    flat = np.stack([np.median(image[away[..., c] == 0], 0) if (away[..., c] == 0).any() else np.zeros(3) for c in range(near.shape[1])]).astype(np.float32)
    order, row = np.argsort(near, 1, kind="stable")[:, :4], np.arange(len(y))
    best = np.full(len(y), np.inf, np.float32)
    for i in range(order.shape[1]):
        for j in range(i):
            a, b = order[:, j], order[:, i]
            way = flat[b] - flat[a]
            t = np.clip(((px - flat[a]) * way).sum(1) / np.maximum((way * way).sum(1), 1), 0, 1)
            cost = ((flat[a] + t[:, None] * way - px) ** 2).sum(1) / BLUR ** 2 + near[row, a] + near[row, b]
            better = (cost < best) & (near[row, b] <= FADE)
            best, own = np.where(better, cost, best), np.where(better, np.where(t > 0.5, b, a), own)
    label[y, x] = own


def boxes(own: np.ndarray) -> list[tuple]:
    y, x = (v.ravel() for v in np.indices(own.shape))
    out = np.full((int(own.max()) + 1, 4), 1 << 14)
    for k, v in enumerate((x, y, -x - 1, -y - 1)):
        np.minimum.at(out[:, k], own.ravel(), v)
    return [(a, b, -c, -d) for a, b, c, d in out.tolist()]


def blend(gradient: dict, x: np.ndarray, y: np.ndarray) -> np.ndarray:
    """The colours of a linear gradient at these points."""
    (x0, y0), (x1, y1), stops = gradient["start"], gradient["end"], gradient["stops"]
    t = ((x - x0) * (x1 - x0) + (y - y0) * (y1 - y0)) / ((x1 - x0) ** 2 + (y1 - y0) ** 2)
    colours = np.array([[int(s["color"][k:k + 2], 16) for k in (1, 3, 5)] for s in stops], np.float32)
    return np.stack([np.interp(t, [s["offset"] for s in stops], colours[:, k]) for k in range(3)], 1).astype(np.float32)


def fade(x: np.ndarray, y: np.ndarray, px: np.ndarray) -> dict:
    """The linear gradient nearest to the colours of these pixels."""
    middle = np.array([x.mean(), y.mean()])
    slope = np.linalg.lstsq(np.stack([x - middle[0], y - middle[1]], 1), px - px.mean(0), rcond=None)[0]
    way = np.linalg.svd(slope)[0][:, 0]
    t = (x - middle[0]) * way[0] + (y - middle[1]) * way[1]
    ends = t.min(), max(t.max(), t.min() + 1)
    at, off = np.divmod((t - ends[0]) / (ends[1] - ends[0]) * 3.999, 1)
    hats = np.zeros((len(t), 5))
    hats[np.arange(len(t)), at.astype(int)], hats[np.arange(len(t)), at.astype(int) + 1] = 1 - off, off
    colours = np.linalg.lstsq(hats, px, rcond=None)[0]
    return {"kind": "linear", "start": [round(float(v), 1) for v in middle + way * ends[0]], "end": [round(float(v), 1) for v in middle + way * ends[1]],
            "stops": [{"offset": k / 4, "color": hexc(np.clip(c, 0, 255)), "opacity": 100} for k, c in enumerate(colours)]}


def faded(own: np.ndarray, image: np.ndarray) -> tuple[np.ndarray, dict[int, dict]]:
    """The areas, those that fade into each other as one, and the gradients of such: where no edge stands between two colours, the
    image shows one surface."""
    n, soft = int(own.max()) + 1, even(np.asarray(Image.fromarray(image).filter(ImageFilter.BoxBlur(1))))
    sizes = np.bincount(own.ravel())
    mean = lambda c: np.stack([np.bincount(own.ravel(), c[..., k].ravel()) for k in range(3)], 1) / sizes[:, None]
    middle, pairs, across = mean(soft), [], []
    for axis, whole in ((0, H), (1, W)):
        one, by = (np.take(own, range(k, whole - 1 + k), axis) for k in (0, 1))
        at = np.nonzero(one != by)
        one, by, low, high = one[at], by[at], list(at), list(at)
        low[axis], high[axis] = np.maximum(at[axis] - HAZE, 0), np.minimum(at[axis] + 1 + HAZE, whole - 1)
        low, high, way = tuple(low), tuple(high), middle[by] - middle[one]
        apart = (way ** 2).sum(1)
        plain = (own[low] == one) & (own[high] == by) & (apart < (3 * NEAR) ** 2)
        across.append((((soft[high] - soft[low]) * way).sum(1) / np.maximum(apart, 1e-6))[plain])
        pairs.append((np.minimum(one, by) * n + np.maximum(one, by))[plain])
    pairs, across = np.concatenate(pairs), np.concatenate(across)
    plain = [(float(np.median(across[pairs == p])), *divmod(int(p), n)) for p in np.unique(pairs) if (pairs == p).sum() > HAZE]
    one, by, _ = contacts(own, sizes < CRUMB)
    plain += [(0.0, a, b) for a, b in zip(one.tolist(), by.tolist()) if ((middle[a] - middle[b]) ** 2).sum() < (1.5 * NEAR) ** 2]
    held, to, flat, fading = np.split(np.argsort(own.ravel(), kind="stable"), np.cumsum(sizes)[:-1]), np.arange(n), mean(image), {}
    for change, a, b in sorted(plain):
        a, b, alike = to[a], to[b], ((middle[a] - middle[b]) ** 2).sum() < (NEAR / 2) ** 2
        if a == b or change > 0.45 and not alike:
            continue
        both = np.concatenate([held[a], held[b]])
        some = both[::len(both) // 8000 + 1]
        y, x = np.divmod(some, W)
        px = image[y, x]
        off = lambda c: float(np.sqrt(((even(c) - even(px)) ** 2).sum(1).mean()))
        if min(len(held[a]), len(held[b])) < CRUMB or alike and not (a in fading or b in fading):
            gradient = fading.get(a if len(held[a]) > len(held[b]) else b)
        elif off(blend(gradient := fade(x, y, px.astype(np.float32)), x, y)) > 1.1 * off(flat[own[y, x]]):
            continue      # together they fade otherwise than in a line
        to[to == b], held[a], fading[a] = a, both, gradient
    names, new = np.unique(to, return_inverse=True)
    return new[own], {k: g for k, a in enumerate(names) if (g := fading.get(a))}


def coloured(own: np.ndarray, of: np.ndarray, image: np.ndarray) -> np.ndarray:
    """The colour of each shape: the middle one that its area has where no edge touches it. All the pieces of an area have the same."""
    ring, area = np.pad(own, 1, mode="edge"), of[own]
    deep = np.logical_and.reduce([ring[1 + dy:H + 1 + dy, 1 + dx:W + 1 + dx] == own for dy, dx in SIDES])
    deep |= (np.bincount(area.ravel(), deep.ravel()) == 0)[area]
    order, n = np.argsort(area[deep], kind="stable"), np.bincount(area[deep])
    return np.array([np.median(px, 0) if len(px) else np.zeros(3) for px in np.split(image[deep][order], np.cumsum(n)[:-1])])[of]


def painted(own: np.ndarray, colours: np.ndarray, fades: dict[int, dict]) -> np.ndarray:
    """The frame in its shapes' own colours."""
    out = colours.astype(np.float32)[own]
    for n, g in fades.items():
        y, x = np.nonzero(own == n)
        out[y, x] = blend(g, x, y)
    return out


def missed(own: np.ndarray, of: np.ndarray, shown: np.ndarray, image: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """The shapes, and as shapes of their own the small things that the eye misses in them beside the image: a brow, a rivet, a crack."""
    soft = lambda px: even(cv2.blur(px.astype(np.float32), (3, 3)))      # an edge that is only softer in the image is the same then
    off = ((soft(image) - soft(shown)) ** 2).sum(2)
    n, part = cv2.connectedComponents(np.uint8(off > MISSED ** 2), connectivity=8)
    ring = np.pad(part, 1)
    border = sum(np.bincount(part[ring[1 + dy:H + 1 + dy, 1 + dx:W + 1 + dx] != part], minlength=n) for dy, dx in SIDES)
    seen = np.bincount(part.ravel(), off.ravel()) > MISSED ** 2 * np.maximum(border, 1)
    seen[0] = False
    new = np.where(seen[part], len(of) + part, own)
    names = np.unique(new)
    edge = rims(np.searchsorted(names, new), cv2.erode(np.uint8(seen[part]), np.ones((5, 5), np.uint8)) > 0, image.astype(np.float64), hair=False)
    seen[names[edge & (names >= len(of))] - len(of)] = False
    names, new = np.unique(np.where(seen[part], len(of) + part, own), return_inverse=True)
    last = int(of.max()) + 1
    return new.reshape(own.shape), np.array([of[k] if k < len(of) else last + k for k in names])


def inward(line: np.ndarray) -> np.ndarray:
    """The points where an area's outline turns inwards."""
    p = contour.even(line)
    turns = []
    for arm in (min(ARM, len(p) // 4), min(ARM, len(p) // 4) // 2):
        a, b = p - np.roll(p, arm, 0), np.roll(p, -arm, 0) - p
        turn = np.degrees(np.arctan2(a[:, 1] * b[:, 0] - a[:, 0] * b[:, 1], (a * b).sum(1)))
        turns.append(np.where(turn < -150, -turn, turn))      # the end of a line turns all the way
    wide, near = turns
    around = lambda v, by: np.max([np.roll(v, k) for k in range(-by, by + 1)], 0)
    sharp = around(near, 2) > 0.62 * wide if len(p) < 16 * ARM else True      # a dot turns everywhere
    at = np.nonzero((wide > 35) & (wide >= around(wide, ARM) - 1e-9) & sharp)[0]
    return p[at[np.diff(at, prepend=-ARM) > ARM // 2]]


def necks(own: np.ndarray, sizes: np.ndarray, boxes: list[tuple]) -> list[np.ndarray]:
    """The shortest lines across each area, from one point where its outline turns inwards to another, none across another."""
    out = []
    side = lambda a, b, c: (b[..., 0] - a[..., 0]) * (c[..., 1] - a[..., 1]) - (b[..., 1] - a[..., 1]) * (c[..., 0] - a[..., 0])
    for n in np.nonzero(sizes >= 2 * THING)[0]:
        x0, y0, x1, y1 = boxes[n]
        mine = own[y0:y1, x0:x1] == n
        p = np.concatenate([np.zeros((0, 2)), *(inward(line) + (x0, y0) for line in contour.loops(mine, np.full((4, *mine.shape), 0.5)) if len(line) > 2 * ARM)])
        p = p[(p > 3).all(1) & (p < (W - 4, H - 4)).all(1)]
        i, j = np.triu_indices(len(p), 1)
        long = np.hypot(*(p[i] - p[j]).T)
        short = np.nonzero((long > 3) & (long < NECK * np.sqrt(sizes[n] / 2)) & (long < W / 4))[0]
        held = np.zeros((0, 2, 2))
        for k in short[np.argsort(long[short])]:
            line, t = p[[i[k], j[k]]], np.arange(3, long[k] - 2)[:, None] / long[k]
            x, y = np.rint(line[0] + (line[1] - line[0]) * t).astype(int).T
            a, b, c, d = line[0], line[1], held[:, 0], held[:, 1]
            meet = (held[:, :, None] == line[None, None]).all(3).any((1, 2))
            if (own[y, x] != n).sum() <= 0.1 * len(y) and not ((side(a, b, c) * side(a, b, d) < 0) & (side(c, d, a) * side(c, d, b) < 0) & ~meet).any():
                held = np.concatenate([held, line[None]])
        out += list(held)
    return out


def parted(own: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """The areas cut at their necks, and which area each piece was of. Two things of one colour that touch are one area in the image,
    and stand apart only where its outline turns in from both sides."""
    from PIL import ImageDraw
    sizes = np.bincount(own.ravel())
    cut = Image.new("1", (W, H))
    for a, b in necks(own, sizes, boxes(own)):
        past = (b - a) / np.hypot(*(b - a)) * 1.5
        ImageDraw.Draw(cut).line([*(a - past), *(b + past)], fill=1, width=2)
    cut = np.asarray(cut)
    piece = areas(np.where(cut, len(sizes) + own, own))
    whole = np.where(cut, -1, piece)
    for dy, dx in SIDES * 8:      # what a line took goes back to the piece beside it
        beside = np.roll(whole, (dy, dx), (0, 1))
        back = (whole < 0) & (beside >= 0) & (np.roll(own, (dy, dx), (0, 1)) == own)
        whole[back] = beside[back]
    piece = areas(np.where(whole < 0, piece, whole))
    n, of = int(piece.max()) + 1, np.zeros(int(piece.max()) + 1, np.int64)
    of[piece] = own
    size, wide, to = np.bincount(piece.ravel()).astype(float), {}, np.arange(n)
    for axis, count in ((0, H), (1, W)):
        a, b = (np.take(piece, range(k, count - 1 + k), axis) for k in (0, 1))
        a, b = (v[(a != b) & (of[a] == of[b])] for v in (a, b))
        for pair, times in zip(*(v.tolist() for v in np.unique(np.minimum(a, b) * n + np.maximum(a, b), return_counts=True))):
            wide.setdefault(divmod(pair, n), [0, 0])[axis] = times
    wide, beside = {k: float(np.hypot(*v)) for k, v in wide.items()}, {}
    for a, b in wide:
        beside.setdefault(a, set()).add(b)
        beside.setdefault(b, set()).add(a)
    share = lambda k: wide[k] / np.sqrt(least := min(size[k[0]], size[k[1]])) + 9 * (least < THING)
    joined = {k: share(k) for k in wide}
    while joined:      # what a line cuts off that is small, or joined as widely as it is large, is no thing of its own
        a, b = pair = max(joined, key=joined.get)
        if joined[pair] < NECK:
            break
        to[to == b], size[a] = a, size[a] + size[b]
        for c in beside.pop(b) - {a}:
            old, new = tuple(sorted((b, c))), tuple(sorted((a, c)))
            wide[new] = wide.get(new, 0) + wide.pop(old)
            del joined[old]
            beside[c] = beside[c] - {b} | {a}
            beside[a].add(c)
        beside[a].discard(b)
        del wide[pair], joined[pair]
        joined |= {k: share(k) for c in beside[a] for k in [tuple(sorted((a, c)))]}
    names, new = np.unique(to, return_inverse=True)
    return new[piece], of[names]


def find(im: Image.Image) -> Shapes:
    """The shapes of an image at the frame's size. A pixel on an edge goes to the nearer in colour of the flat areas beside it, so
    an edge makes no shape of its own."""
    image, calm = np.asarray(im.convert("RGB")), np.asarray(im.convert("RGB").filter(ImageFilter.MedianFilter(3)))
    step = np.zeros((H, W), np.int16)
    for axis in (0, 1):
        d = np.abs(np.diff(calm.astype(np.int16), axis=axis)).max(2)
        step = np.maximum(step, np.maximum(np.pad(d, ((1, 0), (0, 0)) if axis == 0 else ((0, 0), (1, 0))), np.pad(d, ((0, 1), (0, 0)) if axis == 0 else ((0, 0), (0, 1)))))
    flat = palette(calm[step < 10].astype(np.int64))
    there, which = each(calm)
    there = even(there)
    colour, off = there[which], np.stack([((there - c) ** 2).sum(1) for c in flat], 1)
    label = off.argmin(1)[which]
    ring = np.pad(label, 1, mode="edge")
    like = sum((ring[1 + dy:H + 1 + dy, 1 + dx:W + 1 + dx] == label).astype(np.int8) for dy in (-1, 0, 1) for dx in (-1, 0, 1))
    solid = (like >= 5) & ((off.min(1)[which] < (1.2 * NEAR) ** 2) | (step < 10))
    for c in range(len(flat)):
        solid &= (label != c) | spread((like == 9) & solid & (label == c), 2)
    beside = lambda: np.stack([steps_from(solid & (label == c)) for c in range(len(flat))], 2)
    thin(label, solid, beside() <= FADE, colour, flat)
    between(label, ~solid, beside(), off, which, image)
    own = areas(label)
    own, kind = joined(own, label, colour)
    label = kind[own]
    gone = ((np.bincount(own.ravel()) < SPECK // 3) | rims(own, like == 9, calm.astype(np.float64)))[own]
    solid &= ~gone
    between(label, gone, beside(), off, which, image)
    for c in np.unique(label[gone]):      # to the nearest area of the colour that it is given
        mine, there = gone & (label == c), ~gone & (label == c)
        own[mine] = nearest(own, mine, ~there if there.any() else gone)[0]
    own = areas(own)
    gone = (np.bincount(own.ravel()) < SPECK // 3)[own]
    if gone.any():
        own[gone] = nearest(own, gone)[0]
        own = areas(own)
    own, fading = faded(own, image)
    own, of = parted(own)
    own, of = missed(own, of, painted(own, coloured(own, of, image), {n: fading[a] for n, a in enumerate(of.tolist()) if a in fading}), image)
    sizes = np.bincount(own.ravel())
    order = np.argsort(-sizes, kind="stable")
    own, of, sizes = np.argsort(order)[own], of[order], sizes[order]
    return Shapes(image, own, coloured(own, of, image), sizes, boxes(own), of, {n: fading[a] for n, a in enumerate(of.tolist()) if a in fading})


def of(file: Path) -> Shapes:
    """The shapes of an image file, and of which thing each is where the image holds things apart."""
    from lib import things
    found, held = flat(file), things.whose(file.parents[1], file.stem)
    if held:
        names, whose = held
        n = len(found.sizes)
        votes = np.stack([np.bincount(found.own.ravel(), (whose == i).ravel(), n) for i in range(len(names) + 1)], 1)
        found.things, found.whose = names, votes.argmax(1)
    return found


def flat(file: Path) -> Shapes:
    """An image's shapes, found once and kept in images/grid/ until the image is another."""
    from lib import guides
    kept, said = file.parent / "grid" / f"{file.stem}.npz", hashlib.sha256(guides.digest(file).encode() + Path(__file__).read_bytes()).hexdigest()
    if kept.is_file():
        with np.load(kept) as k:
            if str(k["said"]) == said:
                return Shapes(np.asarray(guides.fitted(file)), k["own"].astype(np.int64), k["colours"], k["sizes"], [tuple(b) for b in k["boxes"].tolist()], k["of"],
                              {int(n): g for n, g in json.loads(str(k["fades"])).items()})
    found = find(guides.fitted(file))
    kept.parent.mkdir(exist_ok=True)
    half = kept.with_name(f"{file.stem}.half.npz")      # a run that is stopped leaves no half of it in its place
    np.savez_compressed(half, said=said, own=found.own.astype(np.uint16), colours=found.colours, sizes=found.sizes, boxes=np.array(found.boxes), of=found.of, fades=json.dumps(found.fades))
    half.replace(kept)
    return found


def of_all(files: list[Path]) -> list[Shapes]:
    """The shapes of several image files, found side by side as far as the machine carries."""
    side = min(len(files), os.cpu_count() or 1, int(os.sysconf("SC_AVPHYS_PAGES") * os.sysconf("SC_PAGE_SIZE") / NEEDS))
    if side < 2:
        return [of(f) for f in files]
    with ProcessPoolExecutor(side) as pool:
        return list(pool.map(of, files))


# ---------- showing them ----------

def crowded(found: Shapes, hidden: set[int] = frozenset(), side: int = 360, most: int = 4) -> list[tuple[int, int, int, int]]:
    """The places of the frame (left, top, width, height) where small shapes stand close together, the fullest first; hidden: shapes
    that do not count."""
    at = np.array([((b[0] + b[2]) / 2, (b[1] + b[3]) / 2, max(b[2] - b[0], b[3] - b[1])) for b in found.boxes])
    left, out = {i for i in range(len(at)) if i + 1 not in hidden and at[i, 2] < side * 0.7 and found.sizes[i] < side * side / 40}, []
    while len(out) < most:
        best = []
        for i in left:
            x, y = (int(np.clip(at[i, k] - side / 2, 0, whole - side)) for k, whole in ((0, W), (1, H)))
            held = [j for j in left if found.boxes[j][0] >= x and found.boxes[j][1] >= y and found.boxes[j][2] <= x + side and found.boxes[j][3] <= y + side]
            if len(held) > len(best):
                best, place = held, (x, y, side, side)
        if len(best) < 3:
            break
        left -= set(best)
        out.append(place)
    return out


def numbered(found: Shapes, at: tuple[int, int, int, int], width: int, hidden: set[int] = frozenset(), parts: dict[str, np.ndarray] | None = None) -> tuple[Image.Image, list[int]]:
    """A part of the frame (left, top, width, height) with every shape in a colour of its own, unlike those it touches, and its number
    on it, or beside it where it is too small; and the numbers. hidden: the shapes that show none. parts: where each part is, by its
    name; then the colours and the names on it are theirs, their shapes' numbers stand where they fit, and what is in no part is grey."""
    from PIL import ImageDraw
    from lib import sheets
    left, top, w, h = at
    cut = slice(top, top + h), slice(left, left + w)
    own, k, font = found.own[cut], width / w, sheets.font(24)
    turned = lambda angle: np.stack([np.sin(angle + by) for by in (0, 2.1, 4.2)], -1)
    if parts is None:
        one, by, _ = contacts(found.own, np.ones(len(found.sizes), bool))
        hues = np.zeros(len(found.sizes))
        for n in range(1, len(hues)):
            beside, some = hues[by[(one == n) & (by < n)]], np.arange(24) * np.pi / 12 + n
            hues[n] = some[np.min([1 - np.cos(some - h) for h in beside] or [some * 0], 0).argmax()]
        seen = 0.35 * found.image[cut] + 0.65 * (turned(hues) * 85 + 128)[own]
    else:
        light = 0.7 + 0.45 * (np.arange(len(found.sizes)) * 0.618 % 1)      # each shape of a part a little lighter or darker than the next
        seen = 70 + 0.3 * found.image[cut].mean(2, keepdims=True) * light[own][..., None]
        for i, m in enumerate(parts.values()):
            m = m[cut]
            seen = np.where(m[..., None], (turned(np.array(i * 2.4)) * 85 + 128) * light[own][..., None], seen)
    im = Image.fromarray(seen.clip(0, 255).astype(np.uint8)).resize((width, round(h * k)), Image.LANCZOS)
    draw, taken, shown = ImageDraw.Draw(im), [], [int(i) for i in np.unique(own) if int(i) + 1 not in hidden]
    held = np.logical_or.reduce([m[cut] for m in (parts or {}).values()] + [np.zeros((h, w), bool)])
    under = np.pad(held.cumsum(0).cumsum(1), ((1, 0), (1, 0)))

    def label(m: np.ndarray, x0: int, y0: int, name: str, font, ink: str, back: str, beside: bool = True) -> None:
        deep = depth(m, 1) * m
        y, x = np.unravel_index(deep.argmax(), m.shape)
        x, y, deep = (x + x0 + 0.5) * k, (y + y0 + 0.5) * k, deep.max() * k
        half = draw.textlength(name, font=font) / 2 + 5, font.size * 0.625
        place = lambda px, py: (px - half[0], py - half[1], px + half[0], py + half[1])
        clear = lambda b: b[0] >= 0 and b[1] >= 0 and b[2] <= im.width and b[3] <= im.height and not any(b[0] < o[2] and o[0] < b[2] and b[1] < o[3] and o[1] < b[3] for o in taken)

        def bare(b) -> bool:      # no part is under it
            a0, b0, a1, b1 = (int(np.clip(v / k, 0, most)) for v, most in zip(b, (w, h, w, h)))
            return under[b1, a1] - under[b0, a1] - under[b1, a0] + under[b0, a0] == 0
        spot = (x, y)
        if deep < half[0] or not clear(place(x, y)):
            if not beside:
                return
            around = [(x + r * np.cos(a), y + r * np.sin(a)) for r in range(34, 200, 14) for a in np.arange(0, 6.28, 0.52)]
            free = [s for s in around if clear(place(*s))]
            spot = next((s for s in free if bare(place(*s))), None) or (free or ([spot] if deep >= half[0] else around))[0]
        if spot != (x, y):
            draw.line([(x, y), spot], fill="#FFFFFF", width=2)
            draw.ellipse((x - 3, y - 3, x + 3, y + 3), fill="#FFFFFF")
        taken.append(place(*spot))
        draw.rounded_rectangle(taken[-1], 6, fill=back)
        draw.text(spot, name, fill=ink, font=font, anchor="mm")
    for name, m in (parts or {}).items():
        if m[cut].any():
            label(m[cut], 0, 0, name, sheets.font(26), "#000000", "#FFFFFF")
    for i in shown:
        x0, y0, x1, y1 = found.boxes[i]
        x0, y0 = max(x0 - left, 0), max(y0 - top, 0)
        at = own[y0:y1 - top, x0:x1 - left] == i
        label(at, x0, y0, str(i + 1), font, "#FFFFFF", sheets.BACK, beside=2 * held[y0:y1 - top, x0:x1 - left][at].sum() < at.sum())
    return im, [i + 1 for i in shown]


def where(found: Shapes, parts: list[Part]) -> dict[str, np.ndarray]:
    """Where each part is but the one that takes the rest."""
    parts = [p for p in parts if p.but is None]
    to = np.full(len(found.sizes) + 1, -1)
    for i, p in enumerate(parts):
        to[[n for n in p.shapes if n not in p.inside]] = i
    whose = to[found.own + 1]
    for i, p in enumerate(parts):
        for n, d in p.inside.items():
            whose[(found.own == n - 1) & covered(d)[PAST:-PAST, PAST:-PAST]] = i
    return {p.name: whose == i for i, p in enumerate(parts)}


# ---------- what a script makes of them ----------

def covered(d: str | np.ndarray) -> np.ndarray:
    """What a path given by the script covers, or a mask of the frame, on the frame and past its edges."""
    from lib import svg
    if isinstance(d, np.ndarray):
        return np.pad(d, PAST)
    drawn = f'<svg xmlns="{svg.NS}" viewBox="{-PAST} {-PAST} {W + 2 * PAST} {H + 2 * PAST}" width="{W + 2 * PAST}" height="{H + 2 * PAST}"><path d="{d}" fill="#000000"/></svg>'
    return np.asarray(svg.draw(drawn.encode(), W + 2 * PAST).getchannel("A")) > 127


def stood(parts: list[Part]) -> list[Part]:
    """The parts from back to front, as their layers lie: a part is in its parent's, over what that holds by then, so one whose line comes
    before its parent's stands behind it."""
    held, by = {None: []}, {p.name: p for p in parts}

    def flat(some: list) -> list[Part]:
        return [q for x in some for q in (flat(held[x]) if isinstance(x, str) else [x])]
    for p in parts:
        for q in opened(p, by, held):
            held[q.name] = []
            held[q.parent].append(q.name)
        held[p.name].append(p)
    return flat(held[None])


def opened(p: Part, by: dict[str, Part], there) -> list[Part]:
    """The parts whose layers a part's line opens, the outermost first: its own, and those it is in, but for what is there."""
    return [] if p.name in there else [*(opened(by[p.parent], by, there) if p.parent else ()), p]


def let_go(whose: np.ndarray, colours: np.ndarray, free: np.ndarray) -> np.ndarray:
    """Whose every pixel is once each area that no piece takes (free, by its number) has gone to what it touches: whole to the
    piece nearly of its colour, or, where it is small, to the nearest in colour; a large one to the nearest in place."""
    own = areas(whose)
    sizes, kind = np.bincount(own.ravel()), np.zeros(int(own.max()) + 1, np.int64)
    kind[own] = whose
    one, by, times = contacts(own, free[kind])
    apart = ((colours[kind[one]] - colours[kind[by]]) ** 2).sum(1)
    around, open_, to = np.bincount(one, times, len(sizes)), free[kind], np.arange(len(sizes))
    small = 2 * sizes < SLIGHT * np.maximum(around, 1)
    while True:
        near = [(apart[k], one[k], by[k]) for k in range(len(one)) if open_[one[k]] and not open_[by[k]]
                and (apart[k] < (4 * NEAR) ** 2 or small[one[k]] and times[k] > 0.15 * around[one[k]])]
        if not near:
            break
        _, i, k = min(near)
        to[i], open_[i] = to[k], False
    whose, left = kind[to[own]], open_[to[own]]
    if left.any():
        whose[left] = nearest(whose, left)[0]
    return whose


class Stack:
    """The pieces of a drawing, from back to front: of each part its shapes, as far as it takes them; and, on a frame that goes PAST the image on
    every side, which piece every pixel is of (top)."""

    def __init__(self, found: Shapes, parts: list[Part]):
        self.found, self.parts = found, shared_out(found, parts)
        ground = {int(n) + 1 for n in np.nonzero(found.whose == 0)[0]} if found.things else set()      # behind everything, and never drawn
        self.ground = sorted(ground - {n for p in self.parts for n in p.shapes})
        self.pieces = [(p, n) for p in [Part("", self.ground, None, {}, {}, {}), *stood(self.parts)] for n in p.shapes]
        self.refuse()
        self.left = sorted({*range(1, len(found.sizes) + 1)} - {n for _, n in self.pieces})
        whole, one = np.arange(len(found.sizes)), {}      # pieces of one area that a part holds are one again in it, with no seam
        for p, n in self.pieces:
            if not any(n in d for q in self.parts for d in (q.inside, q.behind, q.fill)):
                whole[n - 1] = one.setdefault((p.name, found.of[n - 1]), n - 1)
        self.pieces = [(p, n) for p, n in self.pieces if whole[n - 1] == n - 1]
        edge = lambda a: np.pad(a, ((PAST, PAST), (PAST, PAST), *((0, 0) for _ in a.shape[2:])), mode="edge")
        self.own, self.image, self.colour = edge(whole[found.own]), edge(found.image).astype(np.float32), edge(found.painted())
        if self.ground:      # around things apart is their ground, on every side: a thing that touches the frame's edge ends there
            past, widest = np.ones(self.own.shape, bool), max(self.ground, key=lambda n: found.sizes[n - 1]) - 1
            past[PAST:-PAST, PAST:-PAST] = False
            self.own[past], self.image[past], self.colour[past] = whole[widest], found.colours[widest], found.colours[widest]
        colours = found.colours[[n - 1 for _, n in self.pieces]].astype(np.float32)
        self.shade = even(np.concatenate([colours, found.colours]))      # of each piece, and then of each shape
        self.share()
        self.cut, self.behind = {i for i, (p, n) in enumerate(self.pieces) if isinstance(p.inside.get(n), np.ndarray)}, {}      # cut: those the tool has cut out itself
        self.seen = self.top.copy()
        self.hide()

    def refuse(self) -> None:
        for p, n in self.pieces:
            if not 1 <= n <= len(self.found.sizes):
                raise Fail(f"part {p.name}: there is no shape {n}; the image has {len(self.found.sizes)}")
            if (sharing := [q.name for q, m in self.pieces if m == n and n not in q.inside]) and len(sharing) > 1:
                raise Fail(f"shape {n} is in {' and '.join(sharing)}: all but one of them say in \"inside\" which part of it they take")

    def share(self) -> None:
        """Whose piece every pixel is, as the image shows it; what is in no piece keeps its shape's number, after theirs, until it goes to those beside
        it."""
        count = len(self.pieces)
        takes = count + np.arange(len(self.found.sizes))
        for i, (p, n) in enumerate(self.pieces):
            if n not in p.inside:
                takes[n - 1] = i
        top = takes[self.own]
        for i, (p, n) in enumerate(self.pieces):
            if isinstance(p.inside.get(n), np.ndarray):      # what the tool found, of whatever shape it is
                top[covered(p.inside[n])] = i
            elif n in p.inside:
                mine = (self.own == n - 1) & covered(p.inside[n])
                if not mine.any():
                    raise Fail(f"part {p.name}: its \"inside\" for shape {n} holds nothing of that shape")
                top[mine] = i
        for n in {n for p in self.parts for n, d in p.inside.items() if isinstance(d, str)}:      # a cut leaves no crumbs: the smallest go with the other side of it, of the same colour
            held = self.own == n - 1
            whose = areas(np.where(held, top, -1))
            crumbs = held & (np.bincount(whose.ravel()) < CRUMB)[whose]
            if crumbs.any() and (held & ~crumbs).any():
                top[crumbs] = nearest(top, crumbs, ~held)[0]
        if (top >= count).any():
            top = let_go(top, self.shade, np.arange(len(self.shade)) >= count)
        for p in self.parts:
            if p.stray is not None and p.stray.any():      # they go to what is beside them there, and not with what turns
                stray = covered(p.stray)
                top[stray] = nearest(top, stray, np.isin(top, [i for i, (q, _) in enumerate(self.pieces) if q.name.startswith(p.name)]))[0]
        self.top = top

    def hide(self) -> None:
        """Where a piece goes on behind what stands before it, as its part says or as the tool cut it: no farther than that (rim)."""
        self.behind = {i: covered(p.behind[n]) for i, (p, n) in enumerate(self.pieces) if n in p.behind}
        for i in self.cut:      # they end at their own edge, so what stands before them goes a pixel over it, and no gap shows
            before = (self.seen > i) & ~np.isin(self.seen, [*self.cut])
            if (lip := spread(before, 1) & (self.seen == i)).any():
                self.top[lip], self.behind[i] = nearest(self.seen, lip, ~before)[0], lip | self.behind.get(i, False)
        self.rim = {i: spread(self.seen == i, RIM) for i in self.behind if i not in self.cut}

    def drawn(self) -> dict[str, list[tuple[str, dict]]]:
        """Of every part its shapes as the script takes them, each as path data and its fill. From the front: each piece is taken away, and those
        behind it go on where it stood."""
        out: dict[str, list] = {p.name: [] for p in self.parts}
        at, anywhere = boxes(self.top), (0, 0, self.top.shape[1], self.top.shape[0])      # where each piece is, or may be: with what is cut out, anywhere
        for i in range(len(self.pieces) - 1, sum(not p.name for p, _ in self.pieces) - 1, -1):
            (p, n), box = self.pieces[i], anywhere if self.cut else at[i]
            x0, y0, x1, y1 = box
            here = slice(max(y0 - 3 * RIM, 0), y1 + 3 * RIM), slice(max(x0 - 3 * RIM, 0), x1 + 3 * RIM)
            mine = self.top[here] == i
            if not mine.any():
                if self.cut:      # all of it turns, or is under what does
                    continue
                raise Fail(f"part {p.name}: nothing is left of its shape {n}; another part takes all of it")
            if not p.redrawn and (d := outline(mine, self.seen[here] == i, self.colour[here], self.image[here], (here[1].start, here[0].start), p.circle if i in self.cut else None)):
                out[p.name].append((d, p.fill.get(n) or self.found.fill(n - 1)))
            if not i:
                break      # nothing is behind the last
            for k in self.uncover(i, here, mine):
                at[k] = tuple(f(u, v) for f, u, v in zip((min, min, max, max), at[k], box))
        return {name: shapes[::-1] for name, shapes in out.items()}

    def uncover(self, i: int, here: tuple[slice, slice], mine: np.ndarray) -> list[int]:
        """Gives the pixels of a piece, in a part of the frame, to those behind it; and answers with these."""
        now = self.top[here]
        others = mine | np.isin(now, [k for k in self.cut if self.pieces[k][0] is not self.pieces[i][0]])      # what turns ends at its own edge
        to, off = nearest(now, mine, None if others.all() else others)
        held, unlike = off <= RIM ** 2, ((self.shade - self.shade[i]) ** 2).sum(1)
        for k in np.unique(to):      # where a line goes on in another shape, that one goes on under its end, and the line stays whole
            if k in self.rim:      # its hidden part is drawn: past what the image shows of it, it goes on no farther than there
                held &= (to != k) | self.rim[k][here][mine]
            elif i not in self.cut and unlike[k] < (5 * NEAR) ** 2:
                along = spread(now == k, 3 * RIM)[mine] & (unlike[k] < unlike[to] / 4)
                to[along], held[along] = k, True
        ended = sorted((k for k in self.behind if k < i), reverse=True)
        for k in ended:
            there = self.behind[k][here][mine] & (~held | (k in self.cut))
            to[there], held[there] = k, True
        late = np.isin(to, ended) & ~held      # a shape whose hidden part is drawn ends where it is drawn
        if late.any():
            hole, gone = np.zeros((2, *self.top.shape), bool)
            hole[here][mine], gone[here] = late, others
            if not (gone := gone | np.isin(self.top, ended)).all():
                to[late] = nearest(self.top, hole, gone)[0]
        now[mine] = to
        return np.unique(to).tolist()


def outline(mine: np.ndarray, seen: np.ndarray, colour: np.ndarray, image: np.ndarray, corner: tuple[int, int], circle=None) -> str:
    """A piece's outline, in a part of the frame that begins at this corner, x and y; seen: where the image shows it, colour: the flat colour that
    every pixel is of. Where the image shows its edge, the blend of the two colours there says where between two pixels it runs; along the circle that
    it ends at, the circle does."""
    y, x = np.nonzero(mine)
    y0, x0, y1, x1 = max(y.min() - 1, 0), max(x.min() - 1, 0), min(y.max() + 2, mine.shape[0]), min(x.max() + 2, mine.shape[1])
    cut = slice(y0, y1), slice(x0, x1)
    m, seen, colour, px = mine[cut], seen[cut], colour[cut], image[cut]
    x0, y0 = x0 + corner[0], y0 + corner[1]
    reach = np.full((4, *m.shape), 0.5)
    for side, (dy, dx) in enumerate(SIDES):
        at = np.nonzero(m & seen)
        to = np.clip(at[0] + dy, 0, m.shape[0] - 1), np.clip(at[1] + dx, 0, m.shape[1] - 1)
        edge = ~m[to] & ~seen[to]
        at, to = tuple(v[edge] for v in at), tuple(v[edge] for v in to)
        way = colour[at] - colour[to]
        full = np.maximum((way * way).sum(1), 1)
        here, there = (((px[k] - colour[to]) * way).sum(1) / full for k in (at, to))
        fall = here - there
        reach[side][at] = np.where(fall > 0.15, np.clip((here - 0.5) / np.where(fall > 0.15, fall, 1), -0.6, 1.6), 0.5)
    if circle:
        off = circle.facing(*(v.astype(float) for v in np.meshgrid(np.arange(m.shape[1]) + x0 - PAST, np.arange(m.shape[0]) + y0 - PAST)))[0]
        for side, (dy, dx) in enumerate(SIDES):
            past = np.roll(off, (-dy, -dx), (0, 1))
            at = m & ~np.roll(m, (-dy, -dx), (0, 1)) & (past > 1)
            reach[side][at] = np.clip((1 - off[at]) / np.maximum(past[at] - off[at], 1e-6), -0.6, 1.6)
    return contour.path(m, reach, x0 - PAST, y0 - PAST)


def steps(p: Part, made: list[tuple[str, dict]], new: list[Part]) -> list[dict]:
    """The steps that draw a part in VectorCraft: the layers that its line opens, its shapes and its pivot. A layer's name in later steps is
    its part's."""
    on, name = {"onLayer": f"@{p.name}"}, lambda q: f"still-{q.parent}" if q.name.endswith(STILL) else f"part-{q.name}"
    out = [{"command": "layer.newSublayer", "params": {"parent": f"@{q.parent}", "name": name(q)}, "as": q.name} if q.parent else
           {"command": "layer.new", "params": {"name": name(q), "top": True}, "as": q.name} for q in new]
    for d, fill in made:
        out += [{"command": "path.create", "params": {"d": d, **on}}, {"command": "paint.setFill", "params": fill}]
    if p.pivot:
        x, y = p.pivot
        out += [{"command": "shape.ellipse", "params": {"x": x - 4, "y": y - 4, "width": 8, "height": 8, **on}},
                {"command": "object.setProps", "params": {"name": f"pivot-{p.name}"}}]
    return out
