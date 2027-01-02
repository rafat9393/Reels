"""A drawing that bends at its joints, in one piece. A joint says where the drawing bends (at) and where what it moves ends (to): all that
lies beyond the narrowest cut through it goes with it as it is, and about that cut the drawing gives, as rigid as it can (Sorkine and Alexa,
As-Rigid-As-Possible Surface Modeling, 2007), on a mesh in which nothing is joined across a gap. What is much thicker than the cut, on either
side of it, stays as it is; what a joint moves is painted whole over what carries it; and when it turns far, the half of the cut that it is
pressed against lets go, so that nothing folds."""
from __future__ import annotations

import functools
import json
import math
import re
import xml.etree.ElementTree as ET
from collections.abc import Iterable
from pathlib import Path
from typing import NamedTuple

import numpy as np
from PIL import Image, ImageDraw

from lib import contour, shapes, svg
from lib.geometry import IDENT, SHAPES, apply, inverse, mul, nums
from lib.paths import Fail

CELL, PX = 8, 2       # px: a side of the mesh's squares, and of the points of the silhouette that it covers
SLIT = 16             # px: how wide an opening within the drawing is, that is a gap between two things
SLIVER = 0.5          # of the square of a cut's length: what it parts that is smaller is no limb
NEAR = 24             # px: how far off the drawing a joint may be read
RUN, FINE = 30, 12    # px: the longest that an outline goes between two of its points, so that a long side bends too; and where it gives
THICK = 1.25          # of the cut: what is so much thicker stays as it is, but by the cut itself
PRESS, HOLD = 0.7, 0.7      # how much of the room by its cut a turn takes from the pressed half, and radians, before that half lets go
SHORT = 4             # points of the silhouette: what of a line lies beyond a cut for less than this is not parted
RIM, STEP = 7, 0.7    # px: how far what carries a joint goes on under what it moves; and each shape there under the next, so that no edge shows
ROUNDS, STILL = 40, 0.02      # of the solving, at most; and px: what moves by less in one has come to where it goes
ROUND = 0.5523        # how far a quarter of a circle's handles reach, of its radius
WAYS = np.array([1, 1j])      # a place as one number
GEOMETRY = {"d", "id", "transform", "x", "y", "width", "height", "cx", "cy", "r", "rx", "ry", "x1", "y1", "x2", "y2", "points"}


class Joint(NamedTuple):
    """name: man.arm, or man.arm.hand, which man.arm carries; on: the joint that carries it, if one does."""
    name: str
    at: tuple[float, float]
    to: tuple[float, float]
    on: str | None = None


def joint(d: dict) -> Joint:
    """A joint line of a drawing's script as it was written."""
    if more := set(d) - {"joint", "at", "to"}:
        raise Fail(f"a joint line takes no {', '.join(sorted(more))}")
    try:
        name, ends = str(d["joint"]), [tuple(map(float, d[k])) for k in ("at", "to")]
    except (KeyError, TypeError, ValueError) as e:
        raise Fail(f"not a joint line: {type(e).__name__} {e}") from e
    if [len(p) for p in ends] != [2, 2] or ends[0] == ends[1]:
        raise Fail(f"joint {name}: \"at\" is [x, y] where it bends, and \"to\" [x, y] where what it moves ends")
    return Joint(name, *ends)


@functools.lru_cache(16)
def of(file: Path, when: float) -> Bent:
    """A drawing as it was split for the scenes, with the joints in it (lib/rig.py)."""
    said = {p["part"]: p for p in json.loads((file.parent / "split.json").read_text(encoding="utf-8"))["pieces"]}

    def holds(p: dict) -> dict:
        up = said[p["parent"]]
        return holds(up) if "to" in up else up
    return Bent(file.read_bytes(), [Joint(p["part"], tuple(p["pivot"]), tuple(p["to"]), p["parent"] if "to" in said[p["parent"]] else None)
                                    for p in said.values() if "to" in p and holds(p)["file"] == file.name])


# ---------- outlines ----------

def outline(el: ET.Element) -> list[tuple[str, list]]:
    """A shape's outline as moves, lines and curves in absolute numbers."""
    kind, of = el.tag.split("}")[-1], lambda k: float((nums(el.get(k)) or [0])[0])
    if kind == "path":
        out, at, takes = [], (0.0, 0.0), {"M": 2, "L": 2, "H": 1, "V": 1, "C": 6, "Z": 0}
        for c, args in re.findall(r"([A-DF-Za-df-z])([^A-DF-Za-df-z]*)", el.get("d") or ""):
            if c not in takes:
                raise Fail(f"a path with {c} in it does not bend: VectorCraft writes M, L, H, V, C and Z")
            v = nums(args)
            for i in range(0, len(v), takes[c] or 1):
                one = v[i:i + takes[c]]
                one = [one[0], at[1]] if c == "H" else [at[0], one[0]] if c == "V" else one
                out.append(("M" if c == "M" and not i else "C" if c == "C" else "L", [*zip(one[::2], one[1::2])]))
                at = out[-1][1][-1]
            if c == "Z":
                out.append(("Z", []))
        return out
    if kind in ("polygon", "polyline", "line"):
        v = nums(el.get("points")) if kind != "line" else [of(k) for k in ("x1", "y1", "x2", "y2")]
        return [("L" if i else "M", [p]) for i, p in enumerate(zip(v[::2], v[1::2]))] + [("Z", [])] * (kind == "polygon")
    if kind == "rect":
        x, y, w, h = map(of, ("x", "y", "width", "height"))
        rx, ry = min(of("rx") or of("ry"), w / 2), min(of("ry") or of("rx"), h / 2)
    else:
        rx, ry = (of("r"),) * 2 if kind == "circle" else (of("rx"), of("ry"))
        x, y, w, h = of("cx") - rx, of("cy") - ry, 2 * rx, 2 * ry
    a, b, out = rx * (1 - ROUND), ry * (1 - ROUND), [("M", [(x + rx, y)])]
    for end, *turn in (((x + w - rx, y), (x + w - a, y), (x + w, y + b), (x + w, y + ry)), ((x + w, y + h - ry), (x + w, y + h - b), (x + w - a, y + h), (x + w - rx, y + h)),
                       ((x + rx, y + h), (x + a, y + h), (x, y + h - b), (x, y + h - ry)), ((x, y + ry), (x, y + b), (x + a, y), (x + rx, y))):
        out += [("L", [end]), ("C", turn)]
    return [*out, ("Z", [])]

# ---------- lines of curves ----------

class Curves(NamedTuple):
    """One line of an outline, all in curves: of each, its start, its two handles and its end; whether the line is shut; and, of each curve,
    the joint under which it goes on past the cut, or 0."""
    curves: np.ndarray
    shut: bool
    rim: np.ndarray


def lines(said: list[tuple[str, list]], matrix: tuple) -> list[Curves]:
    """An outline's lines as the matrix lays them, with no curve longer than RUN."""
    out, now, at, first = [], [], (0.0, 0.0), (0.0, 0.0)
    middle = lambda p, q: ((p[0] + q[0]) / 2, (p[1] + q[1]) / 2)

    def put(a, b, c, d) -> None:
        if math.dist(a, b) + math.dist(b, c) + math.dist(c, d) <= RUN:
            now.append((a, b, c, d))
            return
        ab, bc, cd = middle(a, b), middle(b, c), middle(c, d)
        left, right = middle(ab, bc), middle(bc, cd)
        put(a, ab, left, middle(left, right))
        put(middle(left, right), right, cd, d)

    def end(shut: bool) -> None:
        if now:
            out.append(Curves(np.array(now, float), shut, np.zeros(len(now), int)))
            now.clear()
    for k, points in said:
        points = [apply(matrix, p) for p in points]
        to = points[-1] if points else first
        if k == "M":
            end(False)
            first = to
        elif k == "C":
            put(at, *points)
        elif to != at:
            put(at, *(tuple(a + (b - a) * t for a, b in zip(at, to)) for t in (1 / 3, 2 / 3)), to)
        if k == "Z":
            end(True)
        at = to
    end(False)
    return out


def straight(*stops) -> np.ndarray:
    """The way from stop to stop, in curves no longer than a square of the mesh."""
    out = [np.empty((0, 4, 2))]
    for a, b in zip(stops, stops[1:]):
        if n := math.ceil(math.dist(a, b) / CELL):
            p = a + np.linspace(0, 1, 3 * n + 1)[:, None] * (b - a)
            out.append(np.stack([p[:-1:3], p[1::3], p[2::3], p[3::3]], 1))
    return np.concatenate(out)


def along(c: np.ndarray, t: np.ndarray) -> np.ndarray:
    """Where curves are at t of each."""
    t = t[..., None]
    return (1 - t) ** 3 * c[..., 0, :] + 3 * (1 - t) ** 2 * t * c[..., 1, :] + 3 * (1 - t) * t ** 2 * c[..., 2, :] + t ** 3 * c[..., 3, :]


def between(c: np.ndarray, a: float, b: float) -> tuple[np.ndarray, np.ndarray]:
    """What of a shut line lies from one place of it to another, each a curve's number and how far along that is, b past the end if it goes
    round; and which curve each of these was."""
    def cut(q, s, e):
        for t, tail in ((e, False), (s / e if e else 0, True)):
            ab, bc, cd = q[0] + t * (q[1] - q[0]), q[1] + t * (q[2] - q[1]), q[2] + t * (q[3] - q[2])
            left, right = ab + t * (bc - ab), bc + t * (cd - bc)
            at = left + t * (right - left)
            q = np.stack([at, right, cd, q[3]] if tail else [q[0], ab, left, at])
        return q
    if b - a < 1e-6:
        return np.empty((0, 4, 2)), np.empty(0, int)
    of = np.arange(math.floor(a), math.ceil(b))
    out = c[of % len(c)].copy()
    out[-1] = cut(out[-1], 0, b - of[-1])
    out[0] = cut(out[0], a - of[0], 1) if len(of) > 1 else cut(c[of[0] % len(c)], a - of[0], b - of[0])
    return out, of % len(c)


class Cut:
    """The cut through a joint: two halves, from the joint out of the drawing on either side."""

    def __init__(self, at: np.ndarray, ends: list[np.ndarray], to: np.ndarray):
        self.at, ways = at, np.array(ends) - at
        self.long = np.hypot(*ways.T)
        self.ways = ways / self.long[:, None]
        across, goes = np.stack([-self.ways[:, 1], self.ways[:, 0]], 1), (to - at) / max(math.dist(to, at), 1)
        self.across = across * np.where(across @ goes > 0, 1, -1)[:, None]      # towards what the joint moves
        self.wide = np.abs(ways @ np.array([-goes[1], goes[0]])).sum()      # the drawing there, across what the joint moves

    def off(self, p: np.ndarray) -> np.ndarray:
        """How far each point is from either half."""
        q = p - self.at
        t = np.clip(q @ self.ways.T, 0, self.long)
        return np.hypot(*(q[:, None] - t[..., None] * self.ways).transpose(2, 0, 1))

    def beyond(self, p: np.ndarray) -> np.ndarray:
        """How far beyond the cut each point is, or, below 0, before it."""
        return np.take_along_axis((p - self.at) @ self.across.T, self.off(p).argmin(1)[:, None], 1)[:, 0]

    def along(self, p: np.ndarray, half: int) -> np.ndarray:
        """How much each point is by one half and not by the other: from 0 to 1."""
        off, out = self.off(p), np.clip((p - self.at) @ self.ways[half] / (0.6 * self.long[half]), 0, 1)
        by = off[:, 1 - half] / np.maximum(off.sum(1), 1e-6)
        return (out * out * (3 - 2 * out)) * (by * by * (3 - 2 * by))

    def way(self, a: np.ndarray, b: np.ndarray, past: float) -> np.ndarray:
        """The way along the cut from one point of it to another, so far past it."""
        one, two = self.off(np.stack([a, b])).argmin(1)
        middle = self.across.sum(0)
        return straight(a, b) if one == two else straight(a, self.at + past * middle / max(np.hypot(*middle), 1e-6), b)

    def drawn(self, turn: float) -> int:
        """Which half is drawn out when what the joint moves turns so: the other is pressed."""
        return int((self.ways[1, 0] * self.across[1, 1] - self.ways[1, 1] * self.across[1, 0]) * turn > 0)


# ---------- what gives about a joint ----------

class Give(NamedTuple):
    """The mesh by a cut: which of its corners each of the drawing's is, or -1; where they are; which go with the joint; which are free; the
    sides between them; and what solves for the free ones."""
    of: np.ndarray
    at: np.ndarray
    mine: np.ndarray
    free: np.ndarray
    a: np.ndarray
    b: np.ndarray
    back: np.ndarray

    def pull(self, d: np.ndarray) -> np.ndarray:
        """What the sides ask of each corner, a side being so long and so turned."""
        n = len(self.at)
        return sum(np.bincount(e, s * d.real, n) + 1j * np.bincount(e, s * d.imag, n) for e, s in ((self.a, 1), (self.b, -1)))

    def solved(self, to: np.ndarray, turn: complex) -> tuple[np.ndarray, np.ndarray]:
        """Where the corners go when the joint takes its own there, turned so; and how each has turned."""
        now, turns, free, a, b = np.where(self.mine, to, self.at), np.where(self.mine, turn, 1), self.free, self.a, self.b
        rest, first, held = self.at[a] - self.at[b], now[free], np.where(free, 0, now)
        fixed, known = self.pull(held[a] - held[b])[free], np.conj(rest)
        ends = np.concatenate([a, b])
        for _ in range(ROUNDS):
            z = np.tile(known * (now[a] - now[b]), 2)      # how each side has turned
            seen = (np.bincount(ends, z.real, len(now)) + 1j * np.bincount(ends, z.imag, len(now)))[free]
            turns[free] = seen / (np.abs(seen) + 1e-9)
            asks = self.pull((turns[a] + turns[b]) / 2 * rest)[free] - fixed + 1e-6 * first
            was, now[free] = now[free], (self.back @ asks.view(float).reshape(-1, 2)).copy().view(complex)[:, 0]
            if np.abs(now[free] - was).max(initial=0) < STILL:
                break
        return now, turns


def joined(count: int, pairs: np.ndarray) -> np.ndarray:
    """Of so many things, some of them one in pairs, the first that each is one with."""
    top, (a, b) = np.arange(count), pairs.T
    while (top[a] != top[b]).any():
        low = np.minimum(top[a], top[b])
        np.minimum.at(top, a, low)
        np.minimum.at(top, b, low)
        top = top[top]
    return top


# ---------- the drawing ----------

class Bent:
    """A drawing (an SVG of one part's shapes) and its joints; posed() is it as they stand. A joint is known here by its place in self.joints,
    from 1; 0 is what no joint moves."""

    def __init__(self, data: bytes, joints: Iterable[Joint]):
        from lib.rig import tag, walk
        self.root, self.joints = ET.fromstring(data), sorted(joints, key=lambda j: j.name.count("."))
        self.up = [None, *(next((k for k, o in enumerate(self.joints, 1) if o.name == j.on), 0) for j in self.joints)]
        self.shades = {el.get("id"): (el, el.get("gradientTransform") or "") for el in self.root.iter()
                       if tag(el) in ("linearGradient", "radialGradient") and el.get("gradientUnits") == "userSpaceOnUse"}
        drawn = []
        for n in walk(self.root):
            if tag(n.el) == "use":
                raise Fail("a symbol's copy does not bend: its shapes are drawn themselves")
            if tag(n.el) in SHAPES and (said := lines(outline(n.el), n.matrix)):
                drawn.append((n, said))
        self.cover(data, np.concatenate([line.curves.reshape(-1, 2) for _, said in drawn for line in said]))
        self.owners()
        self.mesh()
        self.solve()
        self.layers(drawn)

    def held(self, k: int) -> list[int]:
        """A joint, and all that it carries."""
        return [k, *(h for j in range(1, len(self.up)) if self.up[j] == k for h in self.held(j))]

    # ---------- the silhouette, and what of it each joint moves ----------

    def cover(self, data: bytes, points: np.ndarray) -> None:
        """Where the drawing is: what it leaves open within itself, and is thin, is no gap."""
        self.low, high = (np.floor(points.min(0) / CELL) - 1) * CELL, (np.ceil(points.max(0) / CELL) + 1) * CELL
        self.there = np.asarray(svg.region(data, (*self.low, *(high - self.low)), 1 / PX).getchannel("A")) > 127
        gaps, wide = shapes.areas(np.where(self.there, 0, 1)), shapes.spread(self.there, SLIT // 2 // PX)
        self.there |= ~np.isin(gaps, np.unique(gaps[~wide]))

    def pixel(self, p) -> np.ndarray:
        """The point of the silhouette where a place of the drawing is."""
        return np.clip(((np.asarray(p) - self.low) / PX).astype(int), 0, np.array(self.there.shape[::-1]) - 1)

    def on(self, j: Joint, what: str) -> np.ndarray:
        """Where a joint's end is on the silhouette, or the nearest place that is."""
        y, x = np.nonzero(self.there)
        off = np.hypot(*((np.stack([x, y], 1) + 0.5) * PX + self.low - getattr(j, what)).T)
        if off.min() > NEAR:
            raise Fail(f"joint {j.name}: \"{what}\", {getattr(j, what)[0]:g},{getattr(j, what)[1]:g}, is off the drawing")
        return np.array([x[off.argmin()], y[off.argmin()]]) + 0.5

    def beyond(self, j: Joint) -> tuple[np.ndarray, list[np.ndarray]]:
        """What of the silhouette lies beyond a joint, and the cut through it, out of the drawing on either side."""
        at, to = self.on(j, "at"), self.on(j, "to")
        if not (ends := self.narrowest(at, to)):
            raise Fail(f"joint {j.name}: no cut through it parts what it moves from the rest: that touches the rest beyond the joint, and bends only as a part of its own")
        cut = Image.new("1", self.there.shape[::-1])
        for end in ends:
            past = end + 2 * (end - at) / max(math.dist(end, at), 1)
            ImageDraw.Draw(cut).line([*map(float, (*at, *past))], fill=1)
        left = shapes.areas(np.where(self.there & ~np.asarray(cut), 1, 0))
        mine = left == left[int(to[1]), int(to[0])]
        for end in ends:      # and what lies close along the cut, on the same side
            n = np.array([at[1] - end[1], end[0] - at[0]], float)
            n *= (1 if n @ (to - at) > 0 else -1) / max(np.hypot(*n), 1)
            for t in (0.2, 0.4, 0.6, 0.8):
                x, y = map(int, at + t * (end - at) + 2 * n)
                if self.there[y, x] and not cut.getpixel((x, y)):
                    mine |= left == left[y, x]
        return mine & self.there, [at * PX + self.low, *(e * PX + self.low for e in ends)]

    def off(self, j: Joint, mine: np.ndarray) -> float:
        """How far what a joint moves lies off the way from it to its end, and off those of the joints it carries, but for its last twentieth."""
        y, x = np.nonzero(mine)
        p, far = np.stack([x, y], 1) * PX + self.low, np.inf
        for o in (o for o in self.joints if f"{o.name}.".startswith(f"{j.name}.")):
            at, way = np.array(o.at), np.subtract(o.to, o.at)
            far = np.minimum(far, np.hypot(*(p - at - np.clip((p - at) @ way / (way @ way), 0, 1)[:, None] * way).T))
        return float(np.percentile(far, 95))

    def narrowest(self, at: np.ndarray, to: np.ndarray) -> list[np.ndarray]:
        """Where a cut through a joint leaves the drawing on either side of the way to what it moves: the shortest that has more than a
        sliver before it and behind it."""
        whole = shapes.areas(np.where(self.there, 1, 0))
        line = max(contour.loops(whole == whole[int(at[1]), int(at[0])], np.full((4, *whole.shape), 0.5)), key=len)
        line = line[::max(len(line) // 500, 1)]
        steps = np.linspace(0, 0.97, 80)[:, None, None]
        x, y = (at + steps * (line - at)).astype(int).transpose(2, 0, 1)
        off, long = line - at, np.where(self.there[y, x].all(0), np.hypot(*(line - at).T), np.inf)
        side, n = (to - at)[0] * off[:, 1] - (to - at)[1] * off[:, 0], len(line)
        cross = lambda p, q: (p[..., 0] * q[..., 1] - p[..., 1] * q[..., 0]) / 2
        run = np.concatenate([[0], np.cumsum(cross(off, np.roll(off, -1, 0)))])
        tip, a, b = int(np.hypot(*(line - to).T).argmin()), *(np.arange(n)[:, None], np.arange(n)[None])
        mine = np.abs(run[b] - run[a] + (b < a) * run[-1])      # what lies between two places of the outline, and the joint
        size, both = abs(run[-1]), long[a] + long[b]
        fits = ((tip - a) % n < (b - a) % n) & (side[a] * side[b] < 0) & (np.minimum(mine, size - mine) > SLIVER * both ** 2)
        if not (fits & np.isfinite(both)).any():
            return []
        one, two = divmod(int(np.where(fits, both, np.inf).argmin()), n)
        return [line[one], line[two]]

    def owners(self) -> None:
        """Which joint moves every point of the silhouette; and each one's cut."""
        self.whose, self.cuts, found = np.zeros(self.there.shape, int), [None], {}
        for i, j in enumerate(self.joints, 1):
            mine, cut = self.beyond(j)
            if (off := self.off(j, mine)) > max(math.dist(j.at, j.to) / 2, sum(math.dist(cut[0], end) for end in cut[1:])):
                raise Fail(f"joint {j.name}: {100 * mine.sum() / self.there.sum():.0f}% of the drawing would go with it, as far as {off:.0f} px off the way from its \"at\" to its \"to\": "
                           f"what lies over the rest, or touches it beyond the joint, is a part of its own, {{\"part\": \"{j.name}\", …}}")
            for k, other in found.items():
                carried, shared = f"{j.name}.".startswith(f"{k}."), (mine & other).sum()
                if carried and shared < 0.9 * mine.sum():
                    raise Fail(f"joint {j.name}: it does not lie beyond {k}, which carries it by its name")
                if not carried and shared > 0.5 * min(mine.sum(), other.sum()):
                    one, two = (k, j.name) if other.sum() > mine.sum() else (j.name, k)
                    raise Fail(f"joint {two}: it lies beyond {one}, which carries it, so its name begins with that one's: {one}.{two.rpartition('.')[2]}")
            found[j.name] = mine
            self.whose[mine] = i
            self.cuts.append(Cut(cut[0], cut[1:], np.array(j.to)))
        # what stands apart, with no joint in it, goes with what is nearest to it
        pieces = shapes.areas(np.where(self.there, 1, 0))
        jointed = np.isin(pieces, [int(pieces[int(y), int(x)]) for x, y in (self.on(j, "at") for j in self.joints)]) & self.there
        loose = self.there & ~jointed
        if loose.any():
            self.whose[loose] = shapes.nearest(self.whose, ~jointed)[0][loose[~jointed]]
            count = np.zeros((pieces.max() + 1, len(self.up)), int)
            np.add.at(count, (pieces[loose], self.whose[loose]), 1)
            self.whose[loose] = count.argmax(1)[pieces[loose]]
        self.near = self.whose.copy()      # and off the silhouette, the nearest one
        self.near[~self.there] = shapes.nearest(self.whose, ~self.there)[0]

    def mesh(self) -> None:
        """The silhouette in squares: a square that holds two things with a gap or a cut between them is two."""
        y, x = np.nonzero(self.there)
        step, wide = CELL // PX, self.there.shape[1]
        cell, place = np.full(self.there.shape, -1), np.arange(self.there.shape[0])[:, None] // step * wide + np.arange(wide) // step
        cell[y, x] = place[y, x] * len(self.up) + self.whose[y, x]
        own = shapes.areas(cell)
        self.own = np.full(own.shape, -1)
        _, first, self.own[y, x] = np.unique(own[y, x], return_index=True, return_inverse=True)
        self.squares, whose = np.stack([x[first], y[first]], 1) // step * CELL + self.low, self.whose[y[first], x[first]]
        one, two = [], []      # corners that are one, each square's counted from its top left, clockwise: in one thing, and across a cut
        for a, b, p, q, side in ((self.own[:, :-1], self.own[:, 1:], place[:, :-1], place[:, 1:], ((1, 0), (2, 3))),
                                 (self.own[:-1], self.own[1:], place[:-1], place[1:], ((3, 0), (2, 1)))):
            meet = (a != b) & (a >= 0) & (b >= 0)
            for these, ends in ((meet & (p != q), side), (meet & (p == q), ((0, 0), (1, 1), (2, 2), (3, 3)))):
                pairs = np.unique(np.stack([a[these], b[these]], 1), axis=0)
                within = whose[pairs[:, 0]] == whose[pairs[:, 1]]
                for end in ends:
                    one.append(4 * pairs[within] + end)
                    two.append(4 * pairs[~within] + end)
        kept, of = np.unique(joined(4 * len(self.squares), np.concatenate(one)), return_inverse=True)
        self.corners, self.ties = of.reshape(-1, 4), np.unique(np.sort(of[np.concatenate(two)], 1), axis=0)
        self.at, self.side = (self.squares[:, None] + np.array([(0, 0), (CELL, 0), (CELL, CELL), (0, CELL)])).reshape(-1, 2)[kept], whose[kept // 4]
        q = self.corners
        self.edges = np.unique(np.sort(np.concatenate([q[:, [i, j]] for i, j in ((0, 1), (1, 2), (2, 3), (3, 0), (0, 2), (1, 3))]), 1), axis=0)

    def solve(self) -> None:
        """What gives about each joint: with the drawing whole along both halves of its cut, along the first alone, and along the second."""
        self.gives, self.reach = [None], [0]
        parts = [next((k for k, o in ((a, b), (b, a)) if self.up[k] == o), 0) for a, b in self.side[self.ties].tolist()]      # the joint whose cut a tie is on
        for k, j in enumerate(self.joints, 1):
            cut, mine, here = self.cuts[k], np.isin(self.side, self.held(k)), np.array(parts, int) == k
            off, half = cut.off(self.at).min(1), cut.off(self.at[self.ties[:, 0]])
            ends = [j.to, *(o.at for o in self.joints if o.name == j.on)]
            reach = max(min(cut.long.max(), *(0.4 * math.dist(j.at, e) for e in ends)), 1.5 * CELL)
            free = off <= reach
            deep = np.flatnonzero(free & (off > max(cut.wide / 4, 1.5 * CELL)))
            free[deep] = ~self.thick(self.at[deep], mine[deep], k)
            self.reach.append(reach)
            self.gives.append([self.give(free, mine, self.ties[~here | on]) for on in (here, *(half[:, h] <= half[:, 1 - h] + CELL / 4 for h in (0, 1)))])

    def thick(self, points: np.ndarray, beyond: np.ndarray, k: int) -> np.ndarray:
        """Which places by a joint's cut, on their own side of it, lie where the drawing is much thicker than the cut."""
        out, wide = np.zeros(len(points), bool), THICK * self.cuts[k].long.sum() / 2 / PX
        for side in (False, True):
            if not len(at := np.flatnonzero(beyond == side)):
                continue
            (x, y), far = self.pixel(points[at]).T, math.ceil(2 * wide) + 1
            left, top = max(x.min() - far, 0), max(y.min() - far, 0)
            near = self.whose[top:y.max() + far + 1, left:x.max() + far + 1], self.there[top:y.max() + far + 1, left:x.max() + far + 1]
            on = np.pad(near[1] & (np.isin(near[0], self.held(k)) == side), 1)
            deep = np.zeros(on.shape)
            deep[on] = shapes.nearest(on, on)[1]
            if (core := deep > wide ** 2).any():
                deep[~core] = shapes.nearest(core, ~core)[1]
                out[at] = (core | (deep <= (wide + 1.5 * CELL / PX) ** 2))[y - top + 1, x - left + 1]
        return out

    def give(self, free: np.ndarray, mine: np.ndarray, ties: np.ndarray) -> Give:
        """The part of the mesh in which some corners are free, whole along these ties."""
        one, gives = joined(len(self.at), ties), np.ones(len(self.at), bool)
        np.logical_and.at(gives, one, free)
        a, b = one[self.edges].T
        on = (gives[a] | gives[b]) & (a != b)
        near, sides = np.unique(np.stack([a[on], b[on]]), return_inverse=True)
        (a, b), gives, moved = sides.reshape(2, -1), gives[near], np.zeros(len(self.at), bool)
        moved[one[mine & ~free]] = True
        place, n = np.cumsum(gives) - 1, int(gives.sum())
        lap = 1e-6 * np.eye(n)
        for p, q in ((a, b), (b, a)):
            np.add.at(lap, (place[p[gives[p]]],) * 2, 1)
            both = gives[p] & gives[q]
            np.add.at(lap, (place[p[both]], place[q[both]]), -1)
        of = np.full(len(self.at), -1)
        of[near] = np.arange(len(near))
        return Give(of[one], self.at[near] @ WAYS, np.where(gives, mine[near], moved[near]), gives, a, b, np.linalg.inv(lap))

    # ---------- what each joint moves, drawn whole ----------

    def layers(self, drawn: list) -> None:
        """Every shape parted at the cuts, and what each joint moves painted over what carries it, or under it where that hides its root."""
        self.crossed, shown = [0] * len(self.up), []      # by how many shapes each cut is, from the topmost down
        for n, said in reversed(drawn):
            said = [self.finer(line) for line in said]
            line, whole = n.style.get("stroke") not in (None, "none"), {k: v for k, v in n.el.attrib.items() if k not in GEOMETRY}
            if line:
                ends = 0 if n.style.get("stroke-linecap", "butt") == "butt" else (nums(n.style.get("stroke-width")) or [1])[0] / 2
                shown.append((n, {**whole, "fill": "none"}, self.part(said, 0, ends)))
            if n.style.get("fill") != "none":
                shown.append((n, {**whole, "stroke": "none"} if line else whole, self.part(said, 0)))
        shown.reverse()

        def order(k: int) -> list[int]:      # what a joint moves is over what the joints written before it move
            before, after, held = [], [], [p.get(k, []) if how.get("fill") != "none" else [] for _, how, p in shown]
            for c in (c for c in range(1, len(self.up)) if self.up[c] == k):
                last = max((i for i, (*_, p) in enumerate(shown) if any(h in p for h in self.held(c))), default=0)
                top = self.seen(c, held)
                (before if 2 * (top > last).sum() > len(top) else after).extend(order(c))
            return [*before, k, *after]
        for n, _ in drawn:
            (n.above[-1] if n.above else self.root).remove(n.el)
        for el in reversed([el for n, _ in drawn for el in n.above[1:]]):      # what held them alone goes with them
            for over in self.root.iter():
                if el in list(over) and not len(el):
                    over.remove(el)
        self.shapes, points, place, rims, count = [], [], [], [], 0
        for k in order(0):
            into = above = None
            for n, how, p in shown:
                if k not in p:
                    continue
                if above != n.above:
                    into, above = self.root, n.above
                    for g in above[1:]:
                        into = ET.SubElement(into, g.tag, {a: v for a, v in g.attrib.items() if a not in ("id", "transform")})
                el, start = ET.SubElement(into, f"{{{svg.NS}}}path", how), count
                for line in p[k]:
                    points.append(line.curves.reshape(-1, 2))
                    place.append(self.square(points[-1], k))
                    rims.append(np.repeat(line.rim, 4))
                    count += len(points[-1])
                fill = re.fullmatch(r"url\(#(.+)\)", (n.style.get("fill") or "").strip())
                self.shapes.append((el, [(len(line.curves), line.shut) for line in p[k]], slice(start, count), fill and fill[1]))
        self.points, place, rims = np.concatenate(points), np.concatenate(place), np.concatenate(rims)
        self.within = [None]      # for each joint, and each way that it gives, the square that every point goes with
        for k in range(1, len(self.up)):
            on = np.flatnonzero(rims == k)
            under, half = self.square(self.points[on], k), self.cuts[k].off(self.points[on]).argmin(1)
            self.within.append([place.copy() for _ in range(3)])
            for way, whole in enumerate((half >= 0, half == 0, half == 1)):      # a rim goes with what lies on it, where the drawing is whole there
                self.within[k][way][on[whole]] = under[whole]

    def seen(self, k: int, held: list[list[Curves]]) -> np.ndarray:
        """Which of the shapes shows at each place just before a joint's cut. held: what each of them has of what carries the joint."""
        cut = self.cuts[k]
        x, y = np.meshgrid(*(np.arange(a, b, PX) for a, b in zip(cut.at - cut.long.max() - CELL, cut.at + cut.long.max() + CELL)))
        p, top = np.stack([x, y], -1).reshape(-1, 2) + PX / 2, np.full(x.size, -1)
        for i, those in enumerate(held):
            on = np.zeros(x.size, bool)
            for line in those:
                paint = Image.new("1", x.shape[::-1])
                ImageDraw.Draw(paint).polygon([*map(tuple, (line.curves[:, 0] - (x[0, 0], y[0, 0])) / PX)], fill=1)
                on ^= np.asarray(paint).ravel()
            top[on] = i
        return top[(cut.off(p).min(1) <= CELL) & (cut.beyond(p) < 0) & (top >= 0)]

    def finer(self, line: Curves) -> Curves:
        """The same line, in short curves where the drawing gives."""
        c = line.curves
        long, middle, many = np.hypot(*np.diff(c, axis=1).transpose(2, 0, 1)).sum(1), along(c, np.full(len(c), 0.5)), np.ones(len(c), int)
        for cut, reach in zip(self.cuts[1:], self.reach[1:]):
            on = cut.off(middle).min(1) <= reach + long / 2
            many[on] = np.maximum(np.ceil(long[on] / FINE), 1)
        c = np.concatenate([between(c, k + i / n, k + (i + 1) / n)[0] for k, n in enumerate(many.tolist()) for i in range(n)])
        return Curves(c, line.shut, np.zeros(len(c), int))

    def part(self, said: list[Curves], k: int, line: float | None = None) -> dict[int, list[Curves]]:
        """A shape's lines as the joints move them: what lies beyond each cut, and the rest, with a rim that goes on under it. line: it is a
        line that is parted, whose ends reach so far on, and not what it holds."""
        out = {}
        for c in (c for c in range(1, len(self.up)) if self.up[c] == k):
            beyond, rest = [], []
            for one in said:
                for got, to in zip(self.split(one, c, line), (beyond, rest)):
                    to += got
            if beyond:
                out |= self.part(beyond, c, line)
                self.crossed[c] += bool(rest)
            said = rest
        return out | ({k: said} if said else {})

    def split(self, one: Curves, k: int, line: float | None) -> tuple[list[Curves], list[Curves]]:
        """What of a line lies beyond a joint's cut, and what does not."""
        c, cut, rim = one.curves, self.cuts[k], one.rim
        if not one.shut:
            back = straight(c[-1, 3], c[0, 0])
            c, rim = np.concatenate([c, back]), np.concatenate([rim, np.zeros(len(back), int)])
        many = np.maximum(np.ceil(np.hypot(*np.diff(c, axis=1).transpose(2, 0, 1)).sum(1) / PX), 1).astype(int)
        u = np.repeat(np.arange(len(c)), many) + np.concatenate([np.arange(m) / m for m in many])      # places all along it, PX apart
        p, n = along(c[u.astype(int)], u % 1), len(u)
        x, y = self.pixel(p).T
        mine = np.isin(self.near[y, x], self.held(k))
        while len(turns := np.flatnonzero(mine != np.roll(mine, 1))):      # the first place on the other side of the cut, each time
            long = np.diff(turns, append=turns[0] + n)
            m = long.argmin()
            if long[m] >= SHORT:
                break
            mine[np.arange(turns[m], turns[m] + long[m]) % n] ^= True      # so little is none
        if not len(turns):
            return ([one], []) if mine[0] else ([], [one])
        past, off = cut.beyond(p), cut.off(p).min(1)

        def place(i: int, level: float) -> float:      # where, between a place and the one before it, the line is so far past the cut
            a, b = u[(i - 1) % n], u[i % n]
            t = np.clip((level - past[(i - 1) % n]) / ((past[i % n] - past[(i - 1) % n]) or 1), 0, 1)
            return (a + t * (b + len(c) * (b < a) - a)) % len(c)
        edge, found = min(self.crossed[k] * STEP, RIM - 1.5), []      # where it crosses the cut, where what lies beyond is parted, where the rim ends
        long = np.diff(turns, append=turns[0] + n)
        for m, far in zip(turns, np.where(mine[turns], long, np.roll(long, 1))):
            goes = mine[m]
            m = next((m + d for d in sorted(range(-SHORT, SHORT + 1), key=abs)
                      if (past[(m + d) % n] > 0) == goes != (past[(m + d - 1) % n] > 0) and off[(m + d) % n] < SHORT * PX), m)
            stops = [place(m, 0)]
            for level in (edge + (line or 0), RIM):
                those = [m + d if goes else m - 1 - d for d in range(min(4 * RIM // PX, far))]
                i = next((i for i in those if past[i % n] >= level), those[-1] if level == RIM else None)
                stops.append(stops[0] if i is None else place(i if goes else i + 1, level))
            found.append((*stops, goes))
        first = next(i for i, f in enumerate(found) if f[3])
        found = found[first:] + found[:first]
        after = lambda a, b: b if b >= a else b + len(c)
        spot = lambda a: along(c[int(a) % len(c)], np.array(a % 1))

        def run(*stops) -> Curves:      # from place to place: the rim, what is not, and the rim again
            got = [between(c, a, after(a, b)) for a, b in zip(stops, stops[1:])]
            marks = [rim[of] for _, of in got]
            if len(got) == 3:
                marks[0][:], marks[2][:] = k, k
            of = np.concatenate([of for _, of in got])
            return Curves(np.concatenate([g for g, _ in got]), False, np.concatenate(marks)), of < len(one.curves)
        inner, outer = [], []
        for m in range(0, len(found), 2):
            goes, back, again = found[m], found[m + 1], found[(m + 2) % len(found)]
            inner.append((run(goes[1], back[1]), cut.way(spot(back[1]), spot(again[1]), edge), 0))
            outer.append((run(back[2], back[0], again[0], again[2]), cut.way(spot(again[2]), spot(found[(m + 3) % len(found)][2]), RIM), k))
        out = []
        for runs in (inner, outer):
            if line is not None:      # a line has no side along the cut, nor the one that shut it
                parts = []
                for (got, own), *_ in runs:
                    ends = np.flatnonzero(np.diff(own, prepend=False, append=False))
                    parts += [Curves(got.curves[a:b], False, got.rim[a:b]) for a, b in zip(ends[::2], ends[1::2])]
                out.append(parts)
            else:
                out.append([Curves(np.concatenate([q for (got, _), way, _ in runs for q in (got.curves, way)]), True,
                                 np.concatenate([q for (got, _), way, mark in runs for q in (got.rim, np.full(len(way), mark))]))])
        return out[0], out[1]

    def square(self, points: np.ndarray, k: int) -> np.ndarray:
        """The square of a joint's own that is nearest to each point."""
        reach = 2 * CELL // PX
        steps = sorted(((dx, dy) for dx in range(-reach, reach + 1) for dy in range(-reach, reach + 1)), key=lambda d: d[0] ** 2 + d[1] ** 2)
        out, (x, y), (high, wide) = np.full(len(points), -1), self.pixel(points).T, self.there.shape
        for dx, dy in steps:
            if not len(left := np.flatnonzero(out < 0)):
                return out
            a, b = np.clip(x[left] + dx, 0, wide - 1), np.clip(y[left] + dy, 0, high - 1)
            fits = self.there[b, a] & (self.whose[b, a] == k)
            out[left[fits]] = self.own[b[fits], a[fits]]
        mine = np.unique(self.own[self.there & (self.whose == k)])
        for i in np.flatnonzero(out < 0):
            out[i] = mine[np.hypot(*(self.squares[mine] + CELL / 2 - points[i]).T).argmin()]
        return out

    def moves(self, name: str) -> np.ndarray:
        """Where what a joint moves lies, with all that it carries."""
        return self.at[np.isin(self.side, self.held(next(k for k, j in enumerate(self.joints, 1) if j.name == name)))]

    # ---------- as its joints stand ----------

    def posed(self, moved: dict[str, tuple]) -> tuple[bytes, tuple]:
        """The drawing as an SVG, and its box. moved: how far each joint has carried what it moves, a matrix in the drawing's own numbers."""
        rest, at = self.points @ WAYS, self.placed(moved)
        for el, runs, mine, _ in self.shapes:
            said, n = [], mine.start
            for many, shut in runs:
                p = at[n:n + 4 * many].reshape(many, 4)
                said.append(f"M{p[0, 0].real:.2f} {p[0, 0].imag:.2f}")
                said += [f"C{b.real:.2f} {b.imag:.2f} {c.real:.2f} {c.imag:.2f} {d.real:.2f} {d.imag:.2f}" for _, b, c, d in p.tolist()]
                said += ["Z"] * shut
                n += 4 * many
            el.set("d", " ".join(said))
        for name, (el, was) in self.shades.items():      # a shade goes with what it is on
            if mine := [np.arange(len(at))[m] for *_, m, fill in self.shapes if fill == name]:
                a, b = (p[np.concatenate(mine)] for p in (rest, at))
                k = np.vdot(a - a.mean(), b - b.mean()) / max(np.vdot(a - a.mean(), a - a.mean()).real, 1e-9)
                off = b.mean() - k * a.mean()
                el.set("gradientTransform", f"matrix({k.real:.5f} {k.imag:.5f} {-k.imag:.5f} {k.real:.5f} {off.real:.3f} {off.imag:.3f}) {was}".strip())
        return ET.tostring(self.root), (float(at.real.min()), float(at.imag.min()), float(at.real.max()), float(at.imag.max()))

    def placed(self, moved: dict[str, tuple]) -> np.ndarray:
        """Where every point of the outlines is when the joints have moved so."""
        at = self.points @ WAYS
        for k in range(len(self.joints), 0, -1):      # from the last carried on, each as if what carries it stood still
            j, up = self.joints[k - 1], self.up[k]
            m = moved.get(j.name, IDENT)
            m = mul(inverse(moved.get(self.joints[up - 1].name, IDENT)), m) if up else m
            if np.allclose(m, IDENT, atol=1e-4):
                continue
            turn, was = math.atan2(m[1] - m[2], m[0] + m[3]), at
            at = self.gone(k, 0, m, was)
            cut, out = self.cuts[k], self.cuts[k].drawn(turn)
            hold = min(HOLD, PRESS * self.reach[k] / cut.long[1 - out])
            if abs(turn) > hold:      # by the half that is pressed: so far with the cut whole, and the rest of the way with that half let go
                (x, y), back = apply(m, j.at), math.copysign(hold, turn) - turn
                c, s = math.cos(back), math.sin(back)
                near = mul((c, s, -s, c, x - c * x + s * y, y - s * x - c * y), m)
                share = cut.along(self.points, out)
                at = share * at + (1 - share) * self.gone(k, 1 + out, mul(m, inverse(near)), self.gone(k, 0, near, was))
        return at

    def gone(self, k: int, way: int, m: tuple, at: np.ndarray) -> np.ndarray:
        """Where the points come when a joint moves so, from where what it carries has brought them. way: along which halves of its cut the
        drawing is whole, as solve() has them."""
        a, b, c, d, e, f = m
        one, two, off = complex(a + d, b - c) / 2, complex(a - d, b + c) / 2, complex(e, f)      # the same matrix, on places as one number
        take, give, rest = lambda z: one * z + two * np.conj(z) + off, self.gives[k][way], self.at @ WAYS
        mine, free = np.isin(self.side, self.held(k)), np.where(give.of >= 0, give.free[give.of], False)
        to, turned, bent = np.where(mine, take(rest), rest), np.where(mine, one, 1), np.where(mine, two, 0)
        now, turns = give.solved(take(give.at), one / abs(one))
        to[free], turned[free], bent[free] = now[give.of[free]], turns[give.of[free]], 0
        square = self.within[k][way]
        by, here = self.corners[square], self.points @ WAYS
        u, v = ((self.points - self.squares[square]) / CELL).T
        much = np.stack([(1 - u) * (1 - v), u * (1 - v), u * v, (1 - u) * v], 1)
        q = at[:, None] - (rest[by] + here[:, None]) / 2      # half as the corners lie, half as each has turned: so what bends stays round
        return ((to[by] + turned[by] * q + bent[by] * np.conj(q)) * much).sum(1)
