"""What turns about its own axis, as its image shows it (lib/shapes.py): the circle that it turns in, which the image shows at a tilt, and
what in that circle turns, what stays as it is in front of it, and how what turns goes on under that."""
from __future__ import annotations

import math
from dataclasses import dataclass, replace

import numpy as np

from lib import shapes
from lib.geometry import apply, inverse, mul
from lib.paths import Fail

EDGE = 8.0             # steps of colour across an edge that is plainly there
ROUND = 0.6            # how much of a circle's edge is seen, at least, with what its openings say of it
FACING = 0.97          # of its width: a circle no narrower than this faces us
LEAN = 1.0             # how much a pattern that comes round evenly says of the circle, beside its edge
OPEN = 0.4             # of its repeats: where what is behind shows in so many, there is an opening
EVEN = 0.25            # of the openings: how much of each the others tell, at least, where they come round
SIDE = 1.3             # of what stands between two openings: how wide its own side can be, seen beside it
RAYS = 2 * np.pi * np.arange(144) / 144
RING = np.stack([np.cos(RAYS), np.sin(RAYS)])


@dataclass
class Circle:
    """A circle as the image shows it: its middle, half its longest width, the way that runs in degrees, and its width across, of that."""
    x: float
    y: float
    wide: float
    way: float
    ratio: float

    @property
    def tilt(self) -> tuple[float, float]:
        return round(self.way, 2), round(self.ratio, 4)

    @property
    def line(self) -> tuple[float, float, float]:
        """The a, b and c of its points, its middle at 0: a cos t + b sin t, c sin t."""
        a, b, c, d = (self.wide * v for v in plane(self.way, self.ratio)[:4])
        low = math.hypot(b, d)
        return abs(a * d - b * c) / low, (a * b + c * d) / low, low

    def facing(self, x, y) -> tuple[np.ndarray, np.ndarray]:
        """Points of the image as they lie in the circle that faces us: how far from its middle, 1 being its edge, and which way (t)."""
        a, b, c = self.line
        v = (y - self.y) / c
        u = (x - self.x - b * v) / a
        return np.hypot(u, v), np.arctan2(v, u)


def plane(way: float, ratio: float) -> tuple:
    """From a circle that faces us to how the image shows it, as a matrix, by its tilt."""
    c, s = math.cos(math.radians(way)), math.sin(math.radians(way))
    return c, s, -s * ratio, c * ratio, 0, 0


def about(at: tuple, by: float, tilt: tuple | None = None) -> tuple:
    """A turn about a point by so many degrees, as a matrix: on the picture, or in a circle that it shows at this tilt."""
    c, s = math.cos(math.radians(by)), math.sin(math.radians(by))
    m = (c, s, -s, c, 0, 0)
    if tilt:
        m = mul(mul(plane(*tilt), m), inverse(plane(*tilt)))
    return (*m[:4], *(p - q for p, q in zip(at, apply(m, at))))


def circle_of(p: np.ndarray) -> Circle:
    way, (a, b), _ = np.linalg.svd([[p[2], p[3]], [0, p[4]]])
    ratio = float(b / a)
    return Circle(float(p[0]), float(p[1]), float(a), float(np.degrees(np.arctan2(way[1, 0], way[0, 0])) % 180) if ratio < FACING else 0.0, ratio if ratio < FACING else 1.0)


def spread(n: int, k: int) -> np.ndarray:
    """n points spread evenly over a box of k sides, each from -1 to 1 (Halton)."""
    out = np.zeros((n, k))
    for j, base in enumerate((2, 3, 5, 7, 11)[:k]):
        i, f = np.arange(1, n + 1), 1.0
        while i.any():
            f /= base
            out[:, j] += f * (i % base)
            i //= base
    return out * 2 - 1


# ---------- the circle ----------
# one is x, y and a, b, c: its points are x + a cos t + b sin t, y + c sin t

def edges(colour: np.ndarray, p: np.ndarray) -> np.ndarray:
    """How much of each circle's edge the image shows: a step of colour across it, calm inside it, and one colour along it."""
    x, y, a, b, c = (p[:, i, None] for i in range(5))
    px, py = x + a * RING[0] + b * RING[1], y + c * RING[1]
    nx, ny = RING[0] / a, (RING[1] - b / a * RING[0]) / c
    long = np.hypot(nx, ny)
    at = lambda d: colour[np.clip(np.rint(py + d * ny / long), 0, colour.shape[0] - 1).astype(int), np.clip(np.rint(px + d * nx / long), 0, colour.shape[1] - 1).astype(int)]
    deep, just, past = at(-4), at(-2), at(2)
    apart = lambda u, v: np.sqrt(((u - v) ** 2).sum(2))
    return (np.minimum(apart(just, past) / EDGE, 1) * np.clip(1.4 - apart(just, deep) / EDGE, 0, 1) * np.clip(1.5 - apart(deep, np.median(deep, 1, keepdims=True)) / EDGE, 0, 1)).mean(1)


def near(p: np.ndarray, box: tuple) -> np.ndarray:
    """How well circles fill the box that is drawn round theirs."""
    x0, y0, x1, y1 = box
    w, h = np.hypot(p[:, 2], p[:, 3]), np.abs(p[:, 4])
    both = np.maximum(np.minimum(p[:, 0] + w, x1) - np.maximum(p[:, 0] - w, x0), 0) * np.maximum(np.minimum(p[:, 1] + h, y1) - np.maximum(p[:, 1] - h, y0), 0)
    return np.sqrt(both / ((x1 - x0) * (y1 - y0) + 4 * w * h - both))


def climbed(p: np.ndarray, said, step: np.ndarray, rounds: int, tries: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Each of these circles moved on to the best by it, in smaller and smaller steps."""
    for k in range(rounds):
        some = p[:, None] + np.concatenate([np.zeros((1, 5)), tries * step * 0.75 ** k])[None]
        good = said(some.reshape(-1, 5)).reshape(len(p), -1)
        p = some[np.arange(len(p)), good.argmax(1)]
    return p, good.max(1)


class Around:
    """The image about an outline: its colours, its flat ones, which shape every pixel is of, which is the ground that things stand on, and
    which is of the parts that stand before what turns, by their shapes' numbers."""

    def __init__(self, found: shapes.Shapes, outline: str, before: set[int] = frozenset()):
        y, x = np.nonzero(shapes.covered(outline)[shapes.PAST:-shapes.PAST, shapes.PAST:-shapes.PAST])
        if not len(x) or min(np.ptp(x), np.ptp(y)) < 16:
            raise Fail('"turns" is an outline, "M… Z", drawn round the circle that it turns in')
        self.box = tuple(float(v) for v in (x.min(), y.min(), x.max() + 1, y.max() + 1))
        self.points = np.stack([x, y]).astype(float)
        far = 0.5 * max(self.box[2] - self.box[0], self.box[3] - self.box[1])
        self.x0, self.y0 = (max(int(v - far), 0) for v in self.box[:2])
        self.cut = cut = slice(self.y0, int(self.box[3] + far)), slice(self.x0, int(self.box[2] + far))
        self.found, self.own, self.colour = found, found.own[cut], shapes.even(found.image[cut])
        self.flat = shapes.even(found.painted()[cut])
        self.air = found.whose[self.own] == 0 if found.things else np.zeros(self.own.shape, bool)
        self.before = np.isin(self.own + 1, list(before))
        self.sizes, self.kind = found.sizes, shapes.even(found.colours)

    def drawn(self) -> Circle:
        """The circle that the outline itself is."""
        (x, y), m = self.points.mean(1), np.cov(self.points) * 4
        low = np.sqrt(m[1, 1])
        return circle_of(np.array([x, y, np.sqrt(m[0, 0] - (m[0, 1] / low) ** 2), m[0, 1] / low, low]))

    def lies(self, c: Circle) -> tuple[np.ndarray, np.ndarray]:
        """Every pixel as it lies in a circle that faces us."""
        y, x = np.mgrid[self.cut]
        return c.facing(x[:self.own.shape[0], :self.own.shape[1]].astype(float), y[:self.own.shape[0], :self.own.shape[1]].astype(float))

    def tones(self, r: np.ndarray, way: np.ndarray, low: float, high: float, round_: float) -> np.ndarray:
        """The flat colours of a ring, but the ground's, that are met on at least such a share of the way round."""
        there = (r > low) & (r < high) & ~self.air
        n = np.zeros((len(self.sizes), 36))
        np.add.at(n, (self.own[there], ((way[there] + np.pi) / 2 / np.pi * 35.999).astype(int)), 1)
        out: list[list] = []
        for k in np.argsort(-n.sum(1))[:np.count_nonzero(n.sum(1))]:
            if same := next((o for o in out if ((o[0] - self.kind[k]) ** 2).sum() < shapes.NEAR ** 2), None):
                same[1] += n[k]
            else:
                out.append([self.kind[k], n[k]])
        return np.array([c for c, size in out if (size > 3).mean() >= round_]).reshape(-1, 3)

    def like(self, colours: np.ndarray, near: float = 2 * shapes.NEAR) -> np.ndarray:
        """The shapes that have one of these colours."""
        return shapes.far(self.kind, colours).min(1, initial=np.inf) < near ** 2

    def shares(self, c: Circle) -> tuple[np.ndarray, np.ndarray]:
        """What has the colour of a circle's rim, and what is behind the circle: its ground, and what has the colour of what is round it."""
        r, way = self.lies(c)
        tones, held = self.tones(r, way, 0.88, 0.98, 0.4), lambda m: np.bincount(self.own[m], minlength=len(self.sizes))
        edge = (r > 0.95) & (r < 1)
        y, x = np.nonzero(edge)
        past = np.sqrt(((self.flat[edge] - looked(self.flat, np.array([[c.x - self.x0, c.y - self.y0, *c.line]]), np.full(len(y), 1.06), way[edge])[0]) ** 2).sum(1)) < 2 * shapes.NEAR
        edge[y, x] = past      # where it goes on beyond the circle
        on = (held(r < 1.02) > 0.75 * self.sizes) & (held(edge) < 0.02 * self.sizes)
        same = self.like(tones, shapes.NEAR) | self.like(tones) & (held(r > 1.04) < 0.15 * self.sizes)
        rim = ~self.air & (same[self.own] | on[self.own] & (r > 0.8))      # what lies on it is of it
        return rim, self.air | self.like(self.tones(r, way, 1.05, 1.35, 0.1))[self.own] & ~rim


def looked(m: np.ndarray, p: np.ndarray, r: np.ndarray, way: np.ndarray) -> np.ndarray:
    """What a mask has at points of circles; p: k × 5, r and way: how far from the middle and which way, of one shape."""
    a = p.reshape(len(p), 5, *[1] * r.ndim)
    c, s = r * np.cos(way), r * np.sin(way)
    x, y = np.rint(a[:, 0] + a[:, 2] * c + a[:, 3] * s).astype(int), np.rint(a[:, 1] + a[:, 4] * s).astype(int)
    return m[np.clip(y, 0, m.shape[0] - 1), np.clip(x, 0, m.shape[1] - 1)].astype(np.float32)


def even(behind: np.ndarray, p: np.ndarray, n: int, low: float = 0.4, high: float = 0.68) -> np.ndarray:
    """How evenly the openings of each circle come round n times: how much of each of its n repeats the others tell, where any is seen."""
    m = looked(behind, p, *np.meshgrid(np.linspace(low, high, 14), np.arange(n * 30) * 2 * np.pi / (n * 30), indexing="ij")).reshape(len(p), 14, n, 30)
    m = (m - m.mean(3, keepdims=True)).transpose(0, 2, 1, 3).reshape(len(p), n, -1)
    rest, whole = m.sum(1, keepdims=True) - m, (m ** 2).sum((1, 2))
    told = np.maximum((m * rest).sum(2) / np.maximum((rest * rest).sum(2), 1e-6), 0)[..., None] * rest
    seen = np.sort((m ** 2).sum(2), 1)      # of three at least, or it says nothing
    return np.where((whole > 0.02 * m[0].size) & (seen[:, -3] > 0.2 * seen[:, -1]), 1 - ((m - told) ** 2).sum((1, 2)) / np.maximum(whole, 1e-6), 0)


def times(behind: np.ndarray, p: np.ndarray) -> int:
    """How often the openings of a circle come round, or 0 where they do not."""
    good = [even(behind, p[None], n)[0] for n in range(3, 41)]
    return int(np.argmax(good)) + 3 if max(good) > EVEN else 0


def found_in(a: Around) -> Circle | None:
    """The circle whose edge stands in the outline."""
    box = tuple(v - o for v, o in zip(a.box, (a.x0, a.y0) * 2))
    w, h = (box[2] - box[0]) / 2, (box[3] - box[1]) / 2
    tries, size = spread(6000, 5), np.array([w, h, w, w, h])
    said = lambda p: edges(a.colour, p) * near(p, box)
    first = np.array([box[0] + w, box[1] + h, w, 0, h]) + tries * [0.4, 0.4, 0.45, 0.35, 0.45] * size
    p, good = climbed(first[np.argsort(-said(first))[:60]], said, 0.06 * size, 14, tries[:40])
    kept: list[np.ndarray] = []
    for i in np.argsort(-good):
        if len(kept) < 12 and all(np.abs(p[i] - q).max() > 3 for q in kept):
            kept.append(p[i])
    best = None
    for q in kept:      # of the edges that a thick rim shows, the one that its openings come round in evenly
        behind = a.shares(circle_of(q + (a.x0, a.y0, 0, 0, 0)))[1]
        n = times(behind, q)
        both = lambda p, behind=behind, n=n: said(p) + (LEAN * even(behind, p, n) if n else 0)
        value = float(both(q[None])[0])
        if best is None or value > best[0]:
            best = value, q, both
    q = climbed(best[1][None], best[2], 0.05 * size, 14, tries[:300])[0][0]
    return circle_of(q + (a.x0, a.y0, 0, 0, 0)) if best[2](q[None])[0] >= ROUND else None


# ---------- what turns in it ----------

@dataclass
class Face:
    """What of a circle turns: of each shape of the image, by its number, what is seen of it, and what stands before it, as masks of the
    frame; what stands still before it, by its shapes too; and the thin lines of its colours along it, which are of nothing."""
    turns: dict[int, np.ndarray]
    under: dict[int, np.ndarray]
    front: dict[int, np.ndarray]
    stray: np.ndarray


def repeats(behind: np.ndarray, air: np.ndarray, p: np.ndarray, n: int) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """The openings of a circle as its n repeats show them together: in how many each point of a repeat is open, from the middle out and
    across, from a bar's middle to the next; and which way each bar runs, since they are drawn by hand: a bar can have the colour of what is
    behind it, but not of the ground (air)."""
    step, out = 2 * np.pi / n, np.linspace(0.02, 1, 99)[:, None]
    across = ((np.arange(90) + 0.5) / 90 - 0.5) * step
    seen = lambda way, r=out, m=(behind + air.astype(np.float32)) / 2: looked(m, p[None], *np.broadcast_arrays(r, way))[0]
    wave = np.fft.rfft(seen(np.arange(720)[None] * np.pi / 360, np.linspace(0.4, 0.68, 14)[:, None]).mean(0))[n]
    bars, off, some, tries = (np.pi - np.angle(wave)) / n + step * np.arange(n), np.zeros(n), out[(out > 0.35) & (out < 0.8)][:, None], np.linspace(-0.4, 0.4, 65) * step
    for _ in range(4):
        m = np.stack([seen(b + across[None], some) for b in bars + off]).mean(0)
        for k in range(n):
            good = [((q - q.mean()) * (m - m.mean())).mean() - 0.02 * (t / step) ** 2 for t in tries for q in [seen(bars[k] + t + across[None], some)]]
            off[k] = tries[int(np.argmax(good))]
        off -= np.median(off)
    return np.stack([seen(b + across[None], m=behind) for b in bars + off]).mean(0), bars + off, across


def hub(c: Circle, r: np.ndarray, way: np.ndarray, wide: float, gain: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """What stands out from the middle of a circle towards us: from a disc of this width along the circle's axis, which the image shows
    across its tilt, as far as that holds more of what is gained. And the side away from it, where a thick rim shows its own side."""
    _, _, x, y, _, _ = plane(c.way, c.ratio)
    way = way - c.facing(c.x + x, c.y + y)[1]
    u, v = r * np.sin(way), r * np.cos(way)      # v: along the axis
    best, out, back = 0.0, r < wide, np.zeros(r.shape, bool)
    for reach in np.arange(0.1, 0.85, 0.05):
        for end in (0.5, 0.75, 1.0):
            for side in (-1, 1):
                t = np.linspace(0, 1, 9)
                m = (np.stack([np.hypot(u, v - side * reach * k) - wide * (1 + (end - 1) * k) for k in t]) < 0).any(0)
                if (value := float(gain[m & (r >= wide)].sum())) > best:
                    best, out, back = value, m, side * v < 0
    return out, back


def beside(turns: np.ndarray, air: np.ndarray, p: np.ndarray, r: np.ndarray, way: np.ndarray, solid: np.ndarray, wide: np.ndarray, most: float, asked: np.ndarray) -> np.ndarray:
    """Of the pixels asked about, those between a bar and the ground next to it, no wider than the bar, or, with some place where a bar runs
    (solid), between two grounds no farther apart than most: the bar's own side, in another colour. wide: a bar's width there; both in
    radians."""
    out, (y, x) = np.zeros(turns.shape, bool), np.nonzero(asked)
    far = np.arange(61)[None] / 60 * most
    first = {(k, side): np.where((hit := looked(m, p[None], np.broadcast_to(r[y, x][:, None], (len(y), 61)), way[y, x][:, None] + side * far)[0] > 0).any(1), hit.argmax(1) / 60 * most, 9)
             for side in (-1, 1) for k, m in (("bar", turns), ("ground", air), ("solid", solid))}
    for side in (-1, 1):
        bar, ground, other = first["bar", side], first["ground", -side], first["ground", side]
        own = (bar + ground <= SIDE * wide[y, x]) & (other > bar) & (first["bar", -side] > ground)
        out[y, x] |= own | (other + ground <= np.where(first["solid", side] < other, most, 2 * SIDE * wide[y, x]))
    for _ in range(3):      # evened, each pixel as most of those round it are
        ring = np.pad(out | turns, 1).astype(np.int8)
        out = asked & (sum(ring[1 + i:out.shape[0] + 1 + i, 1 + j:out.shape[1] + 1 + j] for i in (-1, 0, 1) for j in (-1, 0, 1)) >= 5)
    return out


def face(a: Around, c: Circle) -> Face:
    """What turns in a circle: all that is in it, but what is behind it and what stands before it. Where openings come round in it the bars
    between them do so too, and what has their colour in an opening is behind it."""
    (r, way), (rim, behind), p = a.lies(c), a.shares(c), np.array([c.x - a.x0, c.y - a.y0, *c.line])
    disc, n, still = r <= 1, times(behind, p), np.zeros(r.shape, bool)
    under, front, back, bar = still, still, still, disc
    if n:
        open_, bars, across = repeats(behind, a.air, p, n)
        step, out = 2 * np.pi / n, np.linspace(0.02, 1, 99)
        gap = np.abs(across) > 0.35 * step
        off = (way[..., None] - bars + np.pi) % (2 * np.pi) - np.pi
        which = np.abs(off).argmin(2)
        off = np.take_along_axis(off, which[..., None], 2)[..., 0] / step + 0.5
        row, column = np.clip(np.rint((r - 0.02) / 0.98 * 98), 0, 98).astype(int), np.clip(off * 90, 0, 89).astype(int)
        solid = (open_[row, column] < OPEN) & (abs(off - 0.5) < 0.5)
        inner = out[min(np.nonzero(open_[:, gap].mean(1) >= OPEN)[0].max() + 1, 98)]      # where the rim ends
        seen = (repeats(a.air, a.air, p, n)[0] if (a.air & disc).sum() > 0.02 * disc.sum() else open_)[:, gap].mean(1)
        middle = out[np.nonzero(seen >= 0.2 * seen.max())[0].min()]      # where the bars start
        band, thick = (r > middle) & (r < inner), ((open_ < OPEN).mean(1) * step)[row]
        hold, back = hub(c, r, way, middle, np.where(~disc | (r >= inner), -1.0, np.where(a.air, -2.0, np.where(behind, -0.2, np.where(solid, 0.0, 1.0)))))
        ring = disc & (r >= inner)
        last = np.minimum(row, np.abs(out - 0.85 * inner).argmin())      # a bar goes on to the rim, whatever is seen of its end
        bar = band & (open_[last, column] < OPEN / 2) & (abs(off - 0.5) < 0.5)
        ends = bar & (row > last) & ~a.air
        turns = band & solid & ~behind | ring & rim
        side = beside((turns | ends) & band, a.air, p, r, way, band & solid, thick, 0.75 * step, band & ~turns & ~ends & ~a.air)
        own, has = turns | side, np.zeros((n, 99), bool)
        has[which[own & band], row[own & band]] = True      # where nothing of a bar is told apart, it is as the others are there
        turns = own | ends | bar & ~has[which, row] & ~a.air
        over = shapes.areas((ring & ~rim & ~a.air).astype(int))
        front = (hold | ring & ~rim & (np.bincount(over.ravel()) >= shapes.CRUMB)[over]) & ~a.air
        turns = (turns | disc & (r >= inner) & shapes.spread(turns, 3)) & ~front
        under = disc & (front | a.before) & (solid | ring | (r < middle))
    else:
        of = shapes.areas((behind & ~a.air).astype(int))      # what has the colour of what is round it, and goes on out of it, is not on it
        other = disc & behind & ~a.air & np.isin(of, np.unique(of[r > 1]))
        over = other & shapes.spread(~shapes.spread(~other, 2), 3)      # but for a thin line of it along the edge
        own, turns = disc & ~other & ~a.air, disc & ~over & ~a.air
        if over.sum() < 0.1 * disc.sum():
            front, under = over, over | disc & a.before
    one = shapes.areas((turns | under).astype(int))      # what is of one piece with neither the rim nor the middle does not turn with them
    whole = np.isin(one, np.unique(one[(turns | under) & ((r > 0.9) | (r < 0.3))]))
    turns, stray = turns & whole & ~a.before, still.copy()
    rest = ~turns & ~front & ~a.air & ~a.before & ((r < 1) | rim & (r < 1.1))
    beside_, kinds = (shapes.spread(turns, 4) & (rim | (r > 1)) | shapes.spread(turns & bar, 4)) & rest, np.where(rest, a.own, -1)
    for k in np.unique(kinds[beside_]):
        m = kinds == k
        thin = [m & ~shapes.spread(~shapes.spread(~m, by), by) for by in (1, 2)]
        past = shapes.areas((m & back & (r > 1)).astype(int))      # on that side, its own side too grows thin where it ends
        stray |= beside_ & np.where(r > 1, thin[0] & ~(back & np.isin(past, np.unique(past[m & ~thin[0]]))), thin[1])
    return parted(a, turns, under & whole, front & ~a.before, own, stray)


def parted(a: Around, turns: np.ndarray, under: np.ndarray, front: np.ndarray, own: np.ndarray, stray: np.ndarray) -> Face:
    """Those masks by the shapes they are of. own: where the image shows what turns; elsewhere it is of the shape beside it."""
    number = a.own + 1
    of = np.where(turns & own, number, 0)
    of[(np.bincount(of.ravel()) < shapes.SPECK)[of]] = 0
    if (left := (turns | under) & (of == 0)).any():
        of[left] = shapes.nearest(of, left, of == 0)[0]

    def by(m: np.ndarray, of: np.ndarray) -> dict[int, np.ndarray]:
        out = {}
        for k in np.unique(of[m]):
            out[int(k)] = np.zeros(a.found.own.shape, bool)
            out[int(k)][a.cut] = m & (of == k)
        return out
    return Face(by(turns, of), by(under, of), by(front, number), by(stray, np.zeros(of.shape, int)).get(0))


# ---------- the parts of a drawing's script ----------

def parts(found: shapes.Shapes, asked: list[shapes.Part]) -> list[shapes.Part]:
    """The parts, each that turns about its axis with its middle and its tilt; and one that is round, whose line says no shapes, with what
    of its circle turns, and after it what stands still before that."""
    order, out = shapes.stood(asked), []
    for p in asked:
        if not p.turns:
            out.append(p)
            continue
        said, late = bool(p.shapes or p.but is not None), order[order.index(p) + 1:]
        try:
            a = Around(found, p.turns, {n for q in late for n in (found.within(q.outline) - q.but if q.outline else q.shapes) if n not in q.inside})
            c = found_in(a)
            if not c and not said:
                raise Fail('no round edge stands in "turns": it is drawn round the circle as the image shows it; where the part is not round, "shapes" beside it says what turns')
        except Fail as e:
            raise Fail(f"part {p.name}: {e}") from None
        c = c or a.drawn()
        p = replace(p, pivot=(round(c.x, 2), round(c.y, 2)), circle=c)
        out.append(p)
        if not said:
            f, none = face(a, c), np.zeros(found.own.shape, bool)
            mine = sorted({*f.turns, *f.under})
            out[-1] = replace(p, shapes=mine, inside={n: f.turns.get(n, none) for n in mine}, behind={n: f.under.get(n, none) for n in mine}, stray=f.stray)
            if f.front:
                out.append(shapes.Part(p.name + shapes.STILL, sorted(f.front), None, f.front, {}, {}, parent=p.name))
    return out
