"""A drawing that bends at its joints, in one piece. A joint says where the drawing bends (at) and where what it moves ends (to): all that
lies beyond the narrowest cut through it goes with it as it is, and about that cut the drawing gives, as rigid as it can (Sorkine and Alexa,
As-Rigid-As-Possible Surface Modeling, 2007), on a mesh in which nothing is joined across a gap."""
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
from lib.geometry import IDENT, SHAPES, apply, nums
from lib.paths import Fail

CELL, PX = 8, 2       # px: a side of the mesh's squares, and of the points of the silhouette that it covers
SLIT = 16             # px: how wide an opening within the drawing is, that is a gap between two things
SLIVER = 0.5          # of the square of a cut's length: what it parts that is smaller is no limb
NEAR = 24             # px: how far off the drawing a joint may be read
RUN = 30              # px: the longest that an outline goes between two of its points, so that a long side bends too
ROUNDS = 40           # of the solving; more change nothing that is seen
ROUND = 0.5523        # how far a quarter of a circle's handles reach, of its radius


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


def curves(said: list[tuple[str, list]]) -> list[tuple[str, list]]:
    """The same outline all in curves, none of them longer than RUN."""
    out, at, first = [], (0.0, 0.0), (0.0, 0.0)
    middle = lambda p, q: ((p[0] + q[0]) / 2, (p[1] + q[1]) / 2)

    def put(a, b, c, d) -> None:
        if math.dist(a, b) + math.dist(b, c) + math.dist(c, d) <= RUN:
            out.append(("C", [b, c, d]))
            return
        ab, bc, cd = middle(a, b), middle(b, c), middle(c, d)
        left, right = middle(ab, bc), middle(bc, cd)
        put(a, ab, left, middle(left, right))
        put(middle(left, right), right, cd, d)
    for k, points in said:
        end = points[-1] if points else first
        if k == "M":
            out.append((k, points))
            first = end
        elif k == "C":
            put(at, *points)
        elif end != at:
            put(at, *(tuple(a + (b - a) * t for a, b in zip(at, end)) for t in (1 / 3, 2 / 3)), end)
        if k == "Z":
            out.append((k, []))
        at = end
    return out


# ---------- the drawing on its mesh ----------

class Bent:
    """A drawing (an SVG of one part's shapes) and its joints; posed() is it as they stand."""

    def __init__(self, data: bytes, joints: Iterable[Joint]):
        from lib.rig import tag, walk
        self.root, self.joints = ET.fromstring(data), sorted(joints, key=lambda j: j.name.count("."))
        self.shapes, points, holds = [], [], []      # holds: of every point, the one on the outline that it goes with
        self.shades = {el.get("id"): (el, el.get("gradientTransform") or "") for el in self.root.iter()
                       if tag(el) in ("linearGradient", "radialGradient") and el.get("gradientUnits") == "userSpaceOnUse"}
        for n in walk(self.root):
            if tag(n.el) == "use":
                raise Fail("a symbol's copy does not bend: its shapes are drawn themselves")
            if tag(n.el) in SHAPES:
                line, start = [(k, [apply(n.matrix, p) for p in ps]) for k, ps in curves(outline(n.el))], len(points)
                for k, ps in line:
                    here = len(points)
                    holds += [here] if k == "M" else [here - 1, here + 2, here + 2] if k == "C" else []
                    points += ps
                fill = re.fullmatch(r"url\(#(.+)\)", (n.style.get("fill") or "").strip())
                self.shapes.append((n.el, [k for k, _ in line], slice(start, len(points)), fill and fill[1]))
                n.el.tag = f"{{{svg.NS}}}path"
                for k in ("x", "y", "width", "height", "cx", "cy", "r", "rx", "ry", "x1", "y1", "x2", "y2", "points"):
                    n.el.attrib.pop(k, None)
            n.el.attrib.pop("transform", None)
        self.points = np.array(points)
        self.cover(data)
        owner = self.owners()
        self.weigh(np.array(holds), owner)

    def cover(self, data: bytes) -> None:
        """The silhouette, and its squares: a square that holds two things with a gap between them is two."""
        low, high = (np.floor(self.points.min(0) / CELL) - 1) * CELL, (np.ceil(self.points.max(0) / CELL) + 1) * CELL
        self.low, size = low, high - low
        self.there = np.asarray(svg.region(data, (*low, *size), 1 / PX).getchannel("A")) > 127
        gaps, wide = shapes.areas(np.where(self.there, 0, 1)), shapes.spread(self.there, SLIT // 2 // PX)      # what it leaves open within itself, and is thin, parts nothing
        self.there |= ~np.isin(gaps, np.unique(gaps[~wide]))
        y, x = np.nonzero(self.there)
        cell = np.full(self.there.shape, -1)
        cell[y, x] = y // (CELL // PX) * self.there.shape[1] + x // (CELL // PX)
        own = shapes.areas(cell)
        self.own = np.full(own.shape, -1)
        _, first, self.own[y, x] = np.unique(own[y, x], return_index=True, return_inverse=True)
        self.squares = np.stack([x[first], y[first]], 1) // (CELL // PX) * CELL + low
        same = []      # corners of neighbours that are one: each square's are counted from its top left, clockwise
        for a, b, one in ((self.own[:, :-1], self.own[:, 1:], ((1, 0), (2, 3))), (self.own[:-1], self.own[1:], ((3, 0), (2, 1)))):
            meet = np.unique(np.stack([a, b], 2)[(a != b) & (a >= 0) & (b >= 0)], axis=0)
            same += [np.stack([4 * meet[:, 0] + i, 4 * meet[:, 1] + j], 1) for i, j in one]
        a, b = np.concatenate(same).T
        top = np.arange(4 * len(self.squares))
        while True:
            low_ = np.minimum(top[a], top[b])
            if (low_ == top[a]).all() and (low_ == top[b]).all():
                break
            np.minimum.at(top, a, low_)
            np.minimum.at(top, b, low_)
        kept, of = np.unique(top, return_inverse=True)
        self.corners = of.reshape(-1, 4)
        self.at = (self.squares[:, None] + np.array([(0, 0), (CELL, 0), (CELL, CELL), (0, CELL)])).reshape(-1, 2)[kept]
        q = self.corners
        self.edges = np.unique(np.sort(np.concatenate([q[:, [i, j]] for i, j in ((0, 1), (1, 2), (2, 3), (3, 0), (0, 2), (1, 3))]), 1), axis=0)

    # ---------- what each joint moves ----------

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

    def owners(self) -> np.ndarray:
        """Which joint moves every square, by its place in self.joints and from 1, or 0; and which corners are free, near a cut."""
        whose, found, self.free = np.zeros(self.there.shape, int), {}, np.zeros(len(self.at), bool)
        for i, j in enumerate(self.joints, 1):
            mine, cut = self.beyond(j)
            for k, other in found.items():
                carried, shared = f"{j.name}.".startswith(f"{k}."), (mine & other).sum()
                if carried and shared < 0.9 * mine.sum():
                    raise Fail(f"joint {j.name}: it does not lie beyond {k}, which carries it by its name")
                if not carried and shared > 0.5 * min(mine.sum(), other.sum()):
                    one, two = (k, j.name) if other.sum() > mine.sum() else (j.name, k)
                    raise Fail(f"joint {two}: it lies beyond {one}, which carries it, so its name begins with that one's: {one}.{two.rpartition('.')[2]}")
            found[j.name] = mine
            whose[mine] = i
            up = next((o for o in self.joints if o.name == j.on), None)
            give = max(min(max(math.dist(cut[0], e) for e in cut[1:]), 0.4 * math.dist(j.at, j.to), 0.4 * math.dist(j.at, up.at) if up else math.inf), 1.5 * CELL)
            for e in cut[1:]:
                way = e - cut[0]
                t = np.clip((self.at - cut[0]) @ way / max(way @ way, 1e-6), 0, 1)
                self.free |= np.hypot(*(self.at - cut[0] - t[:, None] * way).T) <= give
        # what stands apart, with no joint in it, goes with what is nearest to it
        pieces = shapes.areas(np.where(self.there, 1, 0))
        jointed = np.isin(pieces, [int(pieces[int(y), int(x)]) for x, y in (self.on(j, "at") for j in self.joints)]) & self.there
        loose = self.there & ~jointed
        if loose.any():
            whose[loose] = shapes.nearest(whose, ~jointed)[0][loose[~jointed]]
            count = np.zeros((pieces.max() + 1, len(self.joints) + 1), int)
            np.add.at(count, (pieces[loose], whose[loose]), 1)
            whose[loose] = count.argmax(1)[pieces[loose]]
        count = np.zeros((len(self.squares), len(self.joints) + 1), int)
        np.add.at(count, (self.own[self.there], whose[self.there]), 1)
        owner = count.argmax(1)
        still = np.unique(self.corners[np.unique(self.own[loose])]) if loose.any() else []
        self.free[still] = False
        return owner

    def weigh(self, holds: np.ndarray, owner: np.ndarray) -> None:
        """Which corners carry every point of the outlines, and by how much; and what solves for the free corners."""
        own = self.own.copy()
        own[own < 0] = shapes.nearest(self.own, self.own < 0)[0]
        x, y = self.pixel(self.points[holds]).T
        square = own[y, x]
        u, v = ((self.points - self.squares[square]) / CELL).T
        self.by, self.much = self.corners[square], np.stack([(1 - u) * (1 - v), u * (1 - v), u * v, (1 - u) * v], 1)
        self.whose = np.zeros(len(self.at), int)
        self.whose[self.corners] = owner[:, None]
        self.edges = self.edges[self.free[self.edges].any(1)]
        i, j = self.edges.T
        count, place = int(self.free.sum()), np.cumsum(self.free) - 1
        lap = np.zeros((count, count))
        for a, b in ((i, j), (j, i)):
            np.add.at(lap, (place[a[self.free[a]]],) * 2, 1)
            both = self.free[a] & self.free[b]
            np.add.at(lap, (place[a[both]], place[b[both]]), -1)
        self.back = np.linalg.inv(lap + 1e-6 * np.eye(count))

    def moves(self, name: str) -> np.ndarray:
        """Where what a joint moves lies, with all that it carries."""
        mine = [i for i, j in enumerate(self.joints, 1) if f"{j.name}.".startswith(f"{name}.")]
        return self.at[np.isin(self.whose, mine)]

    # ---------- as its joints stand ----------

    def posed(self, moved: dict[str, tuple]) -> tuple[bytes, tuple]:
        """The drawing as an SVG, and its box. moved: how far each joint has carried what it moves, a matrix in the drawing's own numbers."""
        by = np.array([IDENT, *(moved.get(j.name, IDENT) for j in self.joints)], float)[self.whose]
        now = np.stack([by[:, 0] * self.at[:, 0] + by[:, 2] * self.at[:, 1] + by[:, 4], by[:, 1] * self.at[:, 0] + by[:, 3] * self.at[:, 1] + by[:, 5]], 1)
        (i, j), free = self.edges.T, self.free
        rest, held, first = self.at[i] - self.at[j], now.copy(), now[free]
        turn = by[:, 0] + 1j * by[:, 1]
        turn /= np.abs(turn)
        held[free] = 0
        fixed = self.pull(held[i] - held[j], i, j)[free]
        for _ in range(ROUNDS):
            d = now[i] - now[j]
            z = (rest[:, 0] - 1j * rest[:, 1]) * (d[:, 0] + 1j * d[:, 1])      # how each side has turned
            seen = sum(np.bincount(a, z.real, len(now)) + 1j * np.bincount(a, z.imag, len(now)) for a in (i, j))
            turn[free] = seen[free] / (np.abs(seen[free]) + 1e-9)
            t = (turn[i] + turn[j]) / 2 * (rest[:, 0] + 1j * rest[:, 1])
            now[free] = self.back @ (self.pull(np.stack([t.real, t.imag], 1), i, j)[free] - fixed + 1e-6 * first)
        at = (now[self.by] * self.much[:, :, None]).sum(1)
        for el, kinds, mine, _ in self.shapes:
            said, n = [], mine.start
            for k in kinds:
                many = {"M": 1, "C": 3, "Z": 0}[k]
                said.append(k + " ".join(f"{x:.2f} {y:.2f}" for x, y in at[n:n + many].tolist()))
                n += many
            el.set("d", " ".join(said))
        for name, (el, was) in self.shades.items():      # a shade goes with what it is on
            if mine := [np.arange(len(at))[m] for *_, m, fill in self.shapes if fill == name]:
                a, b = (p[np.concatenate(mine)] @ np.array([1, 1j]) for p in (self.points, at))
                k = np.vdot(a - a.mean(), b - b.mean()) / max(np.vdot(a - a.mean(), a - a.mean()).real, 1e-9)
                off = b.mean() - k * a.mean()
                el.set("gradientTransform", f"matrix({k.real:.5f} {k.imag:.5f} {-k.imag:.5f} {k.real:.5f} {off.real:.3f} {off.imag:.3f}) {was}".strip())
        return ET.tostring(self.root), (*at.min(0).tolist(), *at.max(0).tolist())

    def pull(self, d: np.ndarray, i: np.ndarray, j: np.ndarray) -> np.ndarray:
        """What the sides of the mesh ask of each corner, a side being so long and so turned."""
        return np.stack([np.bincount(i, d[:, k], len(self.at)) - np.bincount(j, d[:, k], len(self.at)) for k in (0, 1)], 1)
