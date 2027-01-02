"""Where each thing stands in the image of its scene, and how large it is there: found by its colours where that image is not as the image
of its place alone, the surest first, so that what stands before another is known when that one is looked for. What is not surely found
is said to be so, and is placed by eye."""
from __future__ import annotations

import fcntl
import functools
import hashlib
import json
import math
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

from lib import guides, paths, shapes, things
from lib.frame import H, W

Q = 2              # px of the frame to one of the arrays that a scene is looked at in
OFF = 14.0         # steps of colour (lib/shapes.py) from which one colour is no longer the other
FLATS = 10         # colours that a thing is searched by, at most
REST = 0.06        # of a thing: what these leave out of it
SIZES = [60 * 1.08 ** k for k in range(46)]      # px of its longer side on the frame
AT = 1800          # points that a thing is compared at
BESIDE = 0.5       # how much it counts against a place that the thing's colours go on past its edge
SEEN = 0.4         # of a thing: less of it than this, before the frame's edge and what stands before it, does not tell
SURE = 1.04        # of what speaks for a place (judged): from here on it is the thing's
TOLD = 0.55        # and from here on it is worth a first look there
MARKS = 10         # of a thing's points that lie in the scene as they do in it: from here on it is there
TURNED = 12        # degrees that a thing may be turned by there, and is still seen as in its image


def lit(im: Image.Image, k: int) -> np.ndarray:
    return shapes.even(np.asarray(im.reduce(k) if k > 1 else im)).astype(np.float32)


def unlike(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """From 0, one colour, to 1, two."""
    d = a - b
    return np.minimum(np.einsum("...i,...i", d, d) / OFF ** 2, 1)


def marks(im: Image.Image, mask: np.ndarray | None = None) -> tuple[np.ndarray, np.ndarray]:
    """The points of a picture that are told again in another one, and how each looks."""
    points, looks = cv2.SIFT_create(contrastThreshold=0.01, edgeThreshold=15).detectAndCompute(np.asarray(im.convert("L")), mask)
    return np.array([p.pt for p in points], np.float32).reshape(-1, 2), looks if len(points) else np.zeros((0, 128), np.float32)


class SceneImage:
    """A scene's image: its colours, how far each point is from its place's alone, and which are not taken yet."""

    def __init__(self, whole: Image.Image, place: Image.Image | None):
        self.colour, self.shift, self.marks = lit(whole, Q), (0, 0), marks(whole)
        self.new = np.full(self.colour.shape[:2], 0.5, np.float32)
        if place is not None:
            bare = lit(place, Q)
            self.shift = shifted(self.colour, bare)
            bare = np.roll(bare, self.shift[::-1], (0, 1))
            self.new = np.minimum.reduce([unlike(self.colour, np.roll(bare, (i, j), (0, 1))) for i in (-1, 0, 1) for j in (-1, 0, 1)])      # an edge a pixel off is no change
            if np.mean(self.new < 0.3) < 0.4:      # it is not seen as in its own image
                self.shift, self.new = (0, 0), np.full_like(self.new, 0.5)
        self.free = np.ones_like(self.new)

    def seen(self, thing: CutOut, poses: np.ndarray) -> dict[str, np.ndarray]:
        """How a thing fits at each of these places: rows of size, x and y in the frame's px."""
        k, out = (poses[:, 0] / thing.long)[:, None], []
        for at, colour in ((thing.inside, thing.colours), (thing.beside, thing.edge)):
            x, y = (np.floor((poses[:, i + 1, None] + k * at[:, i]) / Q).astype(int) for i in (0, 1))
            on = (x >= 0) & (x < W // Q) & (y >= 0) & (y < H // Q)
            x, y = np.where(on, x, 0), np.where(on, y, 0)
            free = np.where(on, self.free[y, x], 0)
            out.append((free, self.new[y, x], unlike(self.colour[y, x], colour)))
        (free, new, off), (by, more, other) = out
        for_it, against = (free * new * (1 - off)).mean(1), (free * off).mean(1)
        past, inside, about = (by * more * (1 - other)).mean(1), (free * new).sum(1) / (free.sum(1) + 1e-9), (by * more).sum(1) / (by.sum(1) + 1e-9)
        area = thing.area * k[:, 0] ** 2
        return {"pay": area * (for_it - against - BESIDE * past), "fit": for_it / (for_it + against + 1e-9) * (1 - past / (by.mean(1) + 1e-9)), "seen": free.mean(1), "ends": 1 - np.minimum(about / (inside + 1e-9), 1)}


class CutOut:
    """A thing cut from its image: points in it and just beside it, from its middle, each with its colour."""

    def __init__(self, name: str, im: Image.Image):
        self.name, self.long, dice = name, max(im.size), np.random.default_rng(7)
        bare = Image.new("RGBA", im.size, (128, 128, 128, 255))
        bare.alpha_composite(im)
        points, self.looks = marks(bare, cv2.erode(np.uint8(np.asarray(im)[..., 3] > 127), np.ones((5, 5), np.uint8)))
        self.points = points - np.float32(im.size) / 2
        k = max(self.long // 400, 1)
        small = im.reduce(k) if k > 1 else im
        px = np.asarray(small)
        self.lit, self.mask, self.k = shapes.even(px[..., :3]).astype(np.float32), px[..., 3] > 127, k
        by = max(round(0.012 * self.long / k), 2)
        m = np.pad(self.mask, by + 1)
        rim = shapes.spread(m, by) & ~m
        whose = np.zeros(m.shape, np.int64)
        whose[m] = np.arange(1, m.sum() + 1)
        near = shapes.nearest(whose, rim, ~m & ~rim)[0] - 1
        at = lambda y, x, off=0: (np.stack([x - off + 0.5, y - off + 0.5], 1) * k - np.array(im.size) / 2).astype(np.float32)
        y, x = np.nonzero(self.mask)
        some = dice.permutation(len(y))[:AT]
        self.inside, self.colours = at(y[some], x[some]), self.lit[y[some], x[some]]
        y, x = np.nonzero(rim)
        some = dice.permutation(len(y))[:AT // 3]
        self.beside, self.edge = at(y[some], x[some], by + 1), self.lit[self.mask][near[some]]
        self.area = float(self.mask.sum()) * k * k
        self.flats, which = flats(self.lit, self.mask)
        self.flat = [Image.fromarray(np.uint8(self.mask & (which == i)) * 255) for i in range(len(self.flats))]

    def small(self, size: float, q: int) -> np.ndarray:
        """How much of each px each of its colours takes, at this size on the frame, q px to one."""
        h, w = (max(round(v * self.k / self.long * size / q), 1) for v in self.mask.shape)
        return np.stack([np.asarray(im.resize((w, h), Image.BOX), np.float32) for im in self.flat]) / 255


def flats(lit: np.ndarray, mask: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """The few colours that come nearest to all that a thing is made of, and which of them each pixel is nearest to."""
    some = lit[mask]
    some = some[np.random.default_rng(7).permutation(len(some))[:500]]
    far, left, found = np.minimum(shapes.far(some, some), OFF ** 2), np.full(len(some), OFF ** 2), []
    while len(found) < FLATS and left.mean() > REST * OFF ** 2:
        found.append(int(np.maximum(left - far, 0).sum(1).argmax()))
        left = np.minimum(left, far[found[-1]])
    return some[found], np.stack([((lit - some[i]) ** 2).sum(-1) for i in found]).argmin(0)


def shifted(a: np.ndarray, b: np.ndarray) -> tuple[int, int]:
    """How far, x and y, a picture stands from another of the same place."""
    def edges(m):
        e = np.zeros(m.shape[:2], np.float32)
        e[:, 1:] += np.abs(np.diff(m, axis=1)).sum(2)
        e[1:] += np.abs(np.diff(m, axis=0)).sum(2)
        e = np.minimum(e, 20)
        return np.fft.rfft2(e - e.mean())
    like = np.fft.irfft2(edges(a) * np.conj(edges(b)), a.shape[:2])
    y, x = np.unravel_index(like.argmax(), like.shape)
    y, x = (int(v) - n if v > n // 2 else int(v) for v, n in zip((y, x), like.shape))
    return (x, y) if max(abs(x), abs(y)) <= 12 else (0, 0)


def recognised(scene: SceneImage, thing: CutOut) -> tuple[int, np.ndarray]:
    """Where a thing is seen in what is left of a scene by its points, as it stands in its image: how many of them say so, and its size, x and y."""
    points, looks = scene.marks
    x, y = np.minimum(points / Q, (W // Q - 1, H // Q - 1)).astype(int).T
    left = scene.free[y, x] > 0
    points, looks, none = points[left], looks[left], (0, np.zeros(3))
    if min(len(points), len(thing.points)) < MARKS:
        return none
    pairs = [a for a, b in cv2.BFMatcher().knnMatch(thing.looks, looks, k=2) if a.distance < 0.8 * b.distance]
    if len(pairs) < MARKS:
        return none
    own, there = thing.points[[p.queryIdx for p in pairs]], points[[p.trainIdx for p in pairs]]
    by, held = cv2.estimateAffinePartial2D(own, there, ransacReprojThreshold=8, maxIters=5000)
    if by is None or abs(math.degrees(math.atan2(by[1, 0], by[0, 0]))) > TURNED:
        return none
    own, there = (v[held[:, 0] > 0].astype(float) for v in (own, there))
    a, b = own.mean(0), there.mean(0)
    k = ((own - a) * (there - b)).sum() / max(((own - a) ** 2).sum(), 1e-9)      # upright, as its line stands it
    return (len(own), np.array([k * thing.long, *(b - k * a)])) if SIZES[0] / 1.2 < k * thing.long < 1.2 * SIZES[-1] else none


def looked(scene: SceneImage, thing: CutOut, most: int = 6) -> np.ndarray:
    """The places where a thing may stand, over the whole frame and at every size: each by its size, x and y."""
    out, off = [], np.stack([unlike(scene.colour, c) for c in thing.flats])
    each = scene.free * (np.sqrt(scene.new) * (1 - off) - off / 3)      # milder than what judges: few colours, and one size in so many, come only near the thing's own
    for q, sizes in ((8, [s for s in SIZES if s >= 200]), (4, [s for s in SIZES if s < 260])):
        n, pad = q // Q, 120 // q
        shape = tuple(next(m for m in range(v // q + 2 * pad, 9999) if max_prime(m) <= 5) for v in (H, W))
        pay = np.fft.rfft2(np.pad(each.reshape(-1, H // q, n, W // q, n).mean((2, 4)), ((0, 0), (pad, pad), (pad, pad))), shape)
        for size in sizes:
            held = thing.small(size, q)
            h, w = held.shape[1:]
            if h > H // q + pad or w > W // q + pad or held.sum() < 12:
                continue
            got = np.fft.irfft2((pay * np.conj(np.fft.rfft2(held, shape))).sum(0), shape)
            tall, wide = (slice(max(pad - v // 2, 0), pad + n // q - v // 2) for v, n in ((h, H), (w, W)))      # its middle in the frame
            got[:tall.start], got[tall.stop:], got[:, :wide.start], got[:, wide.stop:] = -np.inf, -np.inf, -np.inf, -np.inf
            for _ in range(10):
                y, x = np.unravel_index(got.argmax(), got.shape)
                out.append((size, (x - pad + w / 2) * q, (y - pad + h / 2) * q))
                got[max(y - h // 4, 0):y + h // 4 + 1, max(x - w // 4, 0):x + w // 4 + 1] = -np.inf
    out = np.array(out).reshape(-1, 3)
    how = scene.seen(thing, out)
    like = how["fit"] + 0.25 * how["ends"] - 0.3 * (1 - how["seen"]) + 0.1 * np.log2(out[:, 0]) - 9 * (how["seen"] < SEEN)      # of two that fit as well, the larger
    return apart(out[np.argsort(-like)], most)


def max_prime(n: int) -> int:
    for p in (2, 3, 5):
        while n % p == 0:
            n //= p
    return n


def same(a, b) -> bool:
    """Whether two places are one."""
    return max(a[0], b[0]) < 1.25 * min(a[0], b[0]) and math.dist(a[1:], b[1:]) < 0.15 * min(a[0], b[0])


def apart(poses: np.ndarray, most: int) -> np.ndarray:
    kept = []
    for p in poses:
        if len(kept) < most and not any(same(p, k) for k in kept):
            kept.append(p)
    return np.array(kept).reshape(-1, 3)


STEPS = np.array([(s, x, y) for s in (-1, 0, 1) for x in (-1, 0, 1) for y in (-1, 0, 1)], float)


def settled(scene: SceneImage, thing: CutOut, pose: np.ndarray, step: float = 0.06) -> np.ndarray:
    """A place moved to where the thing fits best about it."""
    best, by = np.asarray(pose, float), 0.15 * pose[0]
    low, high = np.array([max(pose[0] / 1.2, SIZES[0]), pose[1] - by, pose[2] - by]), np.array([pose[0] * 1.2, pose[1] + by, pose[2] + by])
    while step > 0.002:
        tried = np.clip(np.stack([best[0] * (1 + step) ** STEPS[:, 0], best[1] + STEPS[:, 1] * step * best[0], best[2] + STEPS[:, 2] * step * best[0]], 1), low, high)
        pay = scene.seen(thing, tried)["pay"]
        pay = np.where(pay < 0, pay * (best[0] / tried[:, 0]) ** 2, pay)      # what fits badly does not gain by being small
        if pay.max() <= pay[13] + 0.002 * abs(pay[13]):
            step /= 2
        else:
            best = tried[pay.argmax()]
    return best


def judged(scene: SceneImage, thing: CutOut, pose: np.ndarray, found: list[tuple[float, float]] = ()) -> dict:
    """What speaks for a place: how the thing fits there, how much worse it would a little to any side, that what is new in the scene ends
    where it ends, and that it is seen whole. More is asked of something small, which finds its like in more places, and of a size that does
    not go with those of what was found, each beside how large it is on its image: what is as large there is as large in the scene, and what
    is larger may be more so."""
    by = 0.08 * pose[0]
    got = scene.seen(thing, np.array([pose, *(pose + np.array(d) * by for d in ((0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1)))]))
    out = {k: float(v[0]) for k, v in got.items()}
    worse = (out["pay"] - got["pay"][1:].mean()) / (thing.area * (pose[0] / thing.long) ** 2)
    out["speaks"] = out["fit"] + 1.4 * float(worse) + 0.25 * out["ends"] - 0.35 * (1 - out["seen"]) + 0.15 * min(math.log2(pose[0] / 300), 0)
    if found:
        size, long = (float(np.median([math.log2(f[i]) for f in found])) for i in (0, 1))
        larger = math.log2(thing.long) - long
        off = math.log2(pose[0]) - size - larger
        out["speaks"] -= 0.35 * max(off - 2 * max(larger, 0) - 0.25, 2 * min(larger, 0) - off - 0.25, 0)
    out["sure"] = out["speaks"] >= SURE and out["seen"] >= SEEN
    return out


def taken(scene: SceneImage, thing: CutOut, pose: np.ndarray) -> np.ndarray:
    """What of the scene a thing found there takes: where it is seen in its own colours, with a little about its edge. Where it is not,
    something stands before it."""
    h, w = (max(round(v * thing.k / thing.long * pose[0] / Q), 1) for v in thing.mask.shape)
    held = np.stack([np.asarray(Image.fromarray(a).resize((w, h), Image.BOX)) for a in (thing.mask.astype(np.float32), *thing.lit.transpose(2, 0, 1))], 2)
    x, y = round(pose[1] / Q - w / 2), round(pose[2] / Q - h / 2)
    a, b = slice(max(y, 0), max(y + h, 0)), slice(max(x, 0), max(x + w, 0))
    mine, off = np.zeros((2, *scene.free.shape), bool)
    part = held[max(-y, 0):, max(-x, 0):][:mine[a, b].shape[0], :mine[a, b].shape[1]]
    mine[a, b], off[a, b] = part[..., 0] > 0.5, unlike(scene.colour[a, b], part[..., 1:]) >= 0.5
    return shapes.spread(mine, 2) & ~(mine & off)


def matched(scene: SceneImage, sought: list[CutOut], there: list[tuple[CutOut, np.ndarray]] = ()) -> tuple[dict[str, np.ndarray], dict[str, np.ndarray]]:
    """Where each of these things stands, of those that are surely found; and where each of the others most likely does. there: what was found in the
    scene before."""
    by, places, found, again = {t.name: t for t in sought}, {}, {}, True
    for thing, pose in there:
        scene.free[taken(scene, thing, pose)] = 0
    best: dict[str, tuple] = {}

    def look(name: str, poses: np.ndarray, step: float) -> None:
        sizes = [*((pose[0], thing.long) for thing, pose in there), *((found[n][0], by[n].long) for n in found)]
        poses = [*apart(np.array([settled(scene, by[name], p, step) for p in poses]), 6)]
        how = [judged(scene, by[name], p, sizes) for p in poses]
        for i, p in enumerate(poses):
            if abs(how[i]["speaks"] - SURE) < 0.35:      # it hangs on a pixel or two
                near = [np.array([p[0] * 1.015 ** s, p[1] + 0.01 * x * p[0], p[2] + 0.01 * y * p[0]]) for s, x, y in STEPS]
                how[i], poses[i] = max(((judged(scene, by[name], q, sizes), q) for q in near), key=lambda x: x[0]["speaks"])
        order = sorted(range(len(poses)), key=lambda i: -how[i]["speaks"])
        places[name] = np.array([poses[i] for i in order]).reshape(-1, 3)
        best[name] = (how[order[0]], poses[order[0]]) if order else ({"sure": False, "speaks": 0.0}, None)

    while (seen := {n: recognised(scene, by[n]) for n in by if n not in found}) and (name := max(seen, key=lambda n: seen[n][0])) and seen[name][0] >= MARKS:
        found[name] = seen[name][1]
        scene.free[taken(scene, by[name], found[name])] = 0
    for name in (n for n in by if n not in found):
        look(name, looked(scene, by[name]), 0.06)
    while True:
        sure = [n for n, (how, _) in best.items() if how["sure"] and n not in found]
        if sure:
            name = rival(max(sure, key=lambda n: best[n][0]["speaks"]), sure, best, places, by)
            found[name] = best[name][1]
            scene.free[taken(scene, by[name], found[name])] = 0
            for n in [n for n in by if n not in found]:
                look(n, places[n], 0.015)
        elif again and found:
            again = False      # once more, over all that is left of the scene
            for n in [n for n in by if n not in found]:
                look(n, np.concatenate([places[n], looked(scene, by[n])]).reshape(-1, 3), 0.06)
        else:
            return found, likely(scene, by, found, best, [*((pose[0], thing.long) for thing, pose in there), *((found[n][0], by[n].long) for n in found)])


def likely(scene: SceneImage, by: dict[str, CutOut], found: dict, best: dict, sizes: list[tuple[float, float]]) -> dict[str, np.ndarray]:
    """Where each of the things that are not surely found first stands: where its colours say, where they say enough; else on what the scene has that its
    place has not and nothing takes yet, as much of it as the thing is, with its foot on that one's. sizes: those of what was found, each beside how
    large it is on its image, which the sizes of the others go with."""
    k, out = float(np.median([a / b for a, b in sizes])) if sizes else 0, {}
    left = cv2.morphologyEx(np.uint8((scene.new * scene.free > 0.5) * 255), cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    _, whose, about, _ = cv2.connectedComponentsWithStats(left)
    spots = [i for i in range(1, len(about)) if about[i, cv2.CC_STAT_AREA] > 60]
    for n in sorted((n for n in by if n not in found), key=lambda n: -by[n].area):
        thing, (how, pose), same = by[n], best[n], {}
        if how["speaks"] < TOLD:
            want = thing.area * (k or 0.6) ** 2 / Q ** 2
            for i in spots:
                px = scene.colour[whose == i][::max(about[i, cv2.CC_STAT_AREA] // 400, 1)]
                same[i] = float((np.min([unlike(px, c) for c in thing.flats], 0) < 0.5).mean()) * (min(want, about[i, cv2.CC_STAT_AREA]) / max(want, about[i, cv2.CC_STAT_AREA])) ** 0.5
        if same and max(same.values()) > 0.1:
            i = max(same, key=same.get)
            x, y, w, h, area = about[i]
            size = thing.long * (area * Q ** 2 / thing.area) ** 0.5
            size = float(np.clip(size, k * thing.long / 1.5, k * thing.long * 1.5)) if k else size
            pose = np.array([size, (x + w / 2) * Q, (y + h) * Q - size * thing.mask.shape[0] * thing.k / thing.long / 2])
            spots.remove(i)
        if pose is not None:
            out[n] = pose
    return out


def rival(name: str, sure: list[str], best: dict, places: dict, by: dict) -> str:
    """Of two things that are alike and look for one place, the one whose size on its image goes with it."""
    pose = best[name][1]
    for other in sure:
        if other != name and same(best[other][1], pose) and best[other][0]["speaks"] > best[name][0]["speaks"] - 0.5:
            next_ = {n: next((p for p in places[n] if not same(p, pose)), None) for n in (name, other)}
            if next_[name] is not None and next_[other] is not None:
                off = lambda here, there: abs(math.log(pose[0] / by[here].long / (next_[there][0] / by[there].long)))
                if off(other, name) < off(name, other) - 0.2:
                    name = other
    return name


# ---------- the scenes ----------

def far(a: Image.Image, b: Image.Image) -> float:
    return float(unlike(lit(a, 24), lit(b, 24)).mean())


def place(video: Path, sid: str) -> str | None:
    """Where a scene is: the place whose row names it, or the one whose image is most like the scene's."""
    places = {n: f for n, p in guides.pictures(video).items() if p.place and (f := guides.find(video, n))}
    own, whole = [n for n in places if guides.pictures(video)[n].scenes.get("") == sid], guides.find(video, sid)
    if own or not whole:
        return own[0] if own else None
    return min(places, key=lambda n: far(guides.fitted(whole), guides.fitted(places[n])), default=None)

def found(video: Path, sid: str, used: tuple[str, ...] = ()) -> dict[str, tuple[float, float, float]]:
    return sought(video, sid, used)[0]


@functools.cache
def sought(video: Path, sid: str, used: tuple[str, ...] = ()) -> tuple[dict, dict]:
    """How the things of a scene stand in its image: those whose rows are made from it, and what else its script uses. Of each that is surely
    there, what takes a pixel of its image to the frame, times the first and then as far as the other two; so it holds for the thing as it is
    cut and as it is drawn, and for what is in it. And the same of each of the others, where it most likely stands. Each is looked for once, and
    kept in images/cut/ until its image, the scene's or the place's is another."""
    names, whole = of_scene(video, sid, used), guides.find(video, sid)
    if not names or not whole:
        return {}, {}
    pictures = guides.pictures(video)
    places = [f for f in sources(video, sid, used)[1:] if f.stem in pictures and pictures[f.stem].place]
    now = hashlib.sha256("".join([Path(__file__).read_text(encoding="utf-8"), *(f"{f.stem} {guides.digest(f)}" for f in (whole, *places))]).encode()).hexdigest()
    keep, of = video / "images" / "cut" / f"{sid}-{now[:12]}.json", {n: f"{n} {guides.digest(guides.find(video, n.partition('.')[0]))}" for n in names}
    keep.parent.mkdir(exist_ok=True)
    with keep.with_suffix(".lock").open("w") as one:      # scenes are drawn side by side, and one that continues another looks for its things too
        fcntl.flock(one, fcntl.LOCK_EX)
        kept = json.loads(keep.read_text(encoding="utf-8")) if keep.is_file() else {}
        own = [n for n in names if n in of_scene(video, sid)]
        for some in (own, names):      # its own first: they are surely there
            if new := [n for n in some if of[n] not in kept]:
                kept |= {of[n]: at for n, at in looked_for(video, whole, places, new, {n: kept[of[n]] for n in names if of[n] in kept and kept[of[n]]["sure"]}).items()}
                paths.whole(keep, json.dumps(kept, indent=1))
    return tuple({n: tuple(kept[of[n]]["at"]) for n in names if of[n] in kept and kept[of[n]]["sure"] == sure} for sure in (True, False))


def looked_for(video: Path, whole: Path, places: list[Path], names: list[str], there: dict[str, dict]) -> dict[str, dict]:
    """Where these things stand in a scene's image beside what was found in it before: each as sought() has it, whether that is sure, and its size and
    middle on the frame."""
    fitted = guides.fitted(whole)
    scene, cut, corner = SceneImage(fitted, min((guides.fitted(f) for f in places), key=functools.partial(far, fitted), default=None)), {}, {}
    for name in (*names, *there):
        piece = things.cut(video, name.partition(".")[0]).pieces[name.partition(".")[2]]
        with Image.open(piece.file) as im:
            cut[name], corner[name] = CutOut(name, im.convert("RGBA")), (piece.corner, im.size)

    def said(name: str, pose, sure: bool) -> dict:
        (size, x, y), (left, top), (w, h) = pose, *corner[name]
        k = size / max(w, h)
        at = (k, x - Q * scene.shift[0] - k * (left + w / 2), y - Q * scene.shift[1] - k * (top + h / 2))
        return {"sure": sure, "at": [round(float(v), 4) for v in at], "pose": [round(float(v), 2) for v in pose]}
    found, likely = matched(scene, [cut[n] for n in names], [(cut[n], np.array(x["pose"])) for n, x in there.items()])
    return {name: said(name, pose, at is found) for at in (found, likely) for name, pose in at.items()}


def of_scene(video: Path, sid: str, used: tuple[str, ...] = ()) -> list[str]:
    """The things that are looked for in a scene's image, by their names: N02.man."""
    pictures = guides.pictures(video)
    own = [f"{n}.{t}" for n, p in pictures.items() if not p.place for t, of in p.scenes.items() if of == sid]
    more = [".".join(n.split(".")[:2]) for n in used if "." in n]
    return [n for n in dict.fromkeys([*own, *more]) if (p := pictures.get(n.partition(".")[0])) and n.partition(".")[2] in p.things and guides.find(video, n.partition(".")[0])]


def sources(video: Path, sid: str, used: tuple[str, ...] = ()) -> list[Path]:
    """The images that this is read from: the scene's, its place's, or every place's where its own is another scene's too, and its things'."""
    pictures = guides.pictures(video)
    places = {n: p.scenes.get("") for n, p in pictures.items() if p.place}
    return [f for name in dict.fromkeys([sid, *([n for n, of in places.items() if of == sid] or places), *(n.partition(".")[0] for n in of_scene(video, sid, used))]) if (f := guides.find(video, name))]


def stands(video: Path, sid: str, name: str, used: tuple[str, ...] = (), likely: bool = False) -> dict[str, float] | None:
    """Where the middle of a thing, or of what is in one, stands in its scene's image, and the px of its longer side there; None if it is
    not surely found. likely: where it most likely does, of those."""
    of, _, part = name.partition(".")
    if not (at := sought(video, sid, used)[likely].get(f"{of}.{part.partition('.')[0]}")):
        return None
    piece, (k, x, y) = things.held(video, of).pieces[part], at
    return {"x": k * piece.centre[0] + x, "y": k * piece.centre[1] + y, "size": k * max(piece.size)}


def said(video: Path, sid: str, names: list[str], used: tuple[str, ...] = ()) -> str:
    """A line of where these stand in a scene's image."""
    at = {name: stands(video, sid, name, used) for name in names}
    return "; ".join([*(f"{name} x {p['x']:.0f}, y {p['y']:.0f}, size {p['size']:.0f}" for name, p in at.items() if p),
                      *([f"not found: {', '.join(gone)}"] if (gone := [name for name, p in at.items() if not p]) else [])])
