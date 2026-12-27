"""The outline of an area of pixels as path data: true corners, straight lines, and as few smooth curves as follow it."""
from __future__ import annotations

import numpy as np

CLOSE = 0.55       # px: how far a curve passes from the edge it follows, at most
ARM = 7            # px on each side of a point, over which its turn is measured
CORNER = 38        # degrees: a turn this sharp, taken at one point, is a corner


def loops(inside: np.ndarray, reach: np.ndarray) -> list[np.ndarray]:
    """The closed lines around an area, holes the other way round, a point for every pixel's edge they pass. reach holds, for the edge
    above, right of, below and left of every pixel, how far towards the next pixel's middle the area goes (0 to 1)."""
    m = np.pad(inside, 1)
    h, w = m.shape
    starts, ends, points, pixels = [], [], [], []
    # each edge runs with the area on its right: along the top, down the right, back along the bottom, up the left
    for side, (dy, dx, y0, x0, y1, x1) in enumerate(((-1, 0, 0, 0, 0, 1), (0, 1, 0, 1, 1, 1), (1, 0, 1, 1, 1, 0), (0, -1, 1, 0, 0, 0))):
        y, x = np.nonzero(m & ~np.roll(m, (-dy, -dx), (0, 1)))
        far = reach[side][y - 1, x - 1]
        starts.append((y + y0) * (w + 1) + x + x0)
        ends.append((y + y1) * (w + 1) + x + x1)
        points.append(np.stack([x - 0.5 + dx * far, y - 0.5 + dy * far], 1))
        pixels.append(y * w + x)
    start, end, at, pixel = map(np.concatenate, (starts, ends, points, pixels))
    order = np.argsort(start, kind="stable")
    first = np.searchsorted(start[order], end)
    after = order[first]
    other = order[np.minimum(first + 1, len(order) - 1)]
    after = np.where((start[other] == end) & (pixel[other] == pixel), other, after).tolist()      # two areas that touch at a corner stay two
    seen, out = bytearray(len(start)), []
    for i in range(len(after)):
        loop = []
        while not seen[i]:
            seen[i] = 1
            loop.append(i)
            i = after[i]
        if loop:
            out.append(at[loop])
    return out


def turn(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    return np.degrees(np.abs(np.arctan2(a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0], (a * b).sum(1))))


def even(line: np.ndarray) -> np.ndarray:
    """A closed line with its pixel steps smoothed, a point about every pixel of its length."""
    for _ in range(4):
        line = (np.roll(line, 1, 0) + 2 * line + np.roll(line, -1, 0)) / 4
    whole = np.concatenate([line, line[:1]])
    along = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(whole, axis=0).T))])
    n = max(8, round(along[-1]))
    t = np.linspace(0, along[-1], n, endpoint=False)
    return np.stack([np.interp(t, along, whole[:, k]) for k in (0, 1)], 1)


def corners(p: np.ndarray) -> list[int]:
    """Where a line turns at one point. A round turn, however tight, is spread along the line, so near the point it turns less."""
    n, arm = len(p), min(ARM, len(p) // 4)
    if arm < 4:
        return []
    wide, near = (turn(p - np.roll(p, k, 0), np.roll(p, -k, 0) - p) for k in (arm, 4))
    peak = np.max([np.roll(wide, k) for k in range(-arm, arm + 1)], 0)
    out = []
    for i in np.nonzero((wide > CORNER) & (wide >= peak - 1e-9))[0]:
        if max(near[(i + k) % n] for k in (-1, 0, 1)) > 0.76 * wide[i] and (not out or i - out[-1] > arm // 2):
            out.append(int(i))
    return out


def unit(v: np.ndarray) -> np.ndarray:
    return v / (np.hypot(*v) or 1)


def point(p: np.ndarray, i: int, back: int, on: int) -> np.ndarray:
    """A corner as it was before pixels rounded it off: where the lines on either side of it meet. A thin end is narrower than a
    pixel before it ends, so its lines meet farther out. back, on: how many points the line runs to the corners beside it."""
    ring = lambda a, b: p[np.arange(i + a, i + b + 1) % len(p)]
    if min(back, on) < 5:
        return p[i]
    sharp = min(back, on) > 13 and turn((p[i] - p[i - ARM])[None], (p[(i + ARM) % len(p)] - p[i])[None])[0] > 130
    before, past = (ring(-12, -4), ring(4, 12)) if sharp and len(p) > 40 else (ring(1 - min(back, ARM + 1), -2), ring(2, min(on, ARM + 1) - 1))
    u, v = unit(before[-1] - before[0]), unit(past[0] - past[-1])
    across, way = u[0] * v[1] - u[1] * v[0], past[0] - before[-1]
    if abs(across) < (0.05 if sharp else 0.2):
        return p[i]
    first, last = (way[0] * v[1] - way[1] * v[0]) / across, (way[0] * u[1] - way[1] * u[0]) / across
    there = before[-1] + u * first
    return there if min(first, last) > 0 and np.hypot(*(there - p[i])) < (10 if sharp else 3.5) else p[i]


def bezier(q: np.ndarray, t: np.ndarray) -> np.ndarray:
    t = t[:, None]
    return (1 - t) ** 3 * q[0] + 3 * (1 - t) ** 2 * t * q[1] + 3 * (1 - t) * t * t * q[2] + t ** 3 * q[3]


def curves(p: np.ndarray, leaves: np.ndarray, comes: np.ndarray, close: float) -> list[np.ndarray]:
    """As few cubic curves as pass by the points: one if it is close enough, or two that meet smoothly where it is farthest."""
    chord = p[-1] - p[0]
    long = np.hypot(*chord)
    if len(p) < 3 or long and np.abs((p - p[0]) @ np.array([-chord[1], chord[0]]) / long).max() < close and max(turn(leaves[None], chord[None])[0], turn(-comes[None], chord[None])[0]) < 4:
        return [np.array([p[0], p[-1]])]
    u = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(p, axis=0).T))])
    u /= u[-1]
    for _ in range(5):
        b = (1 - u) ** 3, 3 * u * (1 - u) ** 2, 3 * u * u * (1 - u), u ** 3
        one, two = b[1][:, None] * leaves, b[2][:, None] * comes
        rest = p - ((b[0] + b[1])[:, None] * p[0] + (b[2] + b[3])[:, None] * p[-1])
        c = np.array([[(one * one).sum(), (one * two).sum()], [(one * two).sum(), (two * two).sum()]])
        length = np.linalg.lstsq(c, np.array([(one * rest).sum(), (two * rest).sum()]), rcond=None)[0]
        if length.min() < 0.05 * long or length.max() > 1.5 * max(long, 1):
            length = np.full(2, max(long, 1) / 3)
        q = np.array([p[0], p[0] + leaves * length[0], p[-1] + comes * length[1], p[-1]])
        off = bezier(q, u) - p
        away = np.hypot(*off.T)
        if away.max() < close:
            return [q]
        d1 = 3 * ((1 - u) ** 2)[:, None] * (q[1] - q[0]) + 6 * (u * (1 - u))[:, None] * (q[2] - q[1]) + 3 * (u * u)[:, None] * (q[3] - q[2])
        d2 = 6 * (1 - u)[:, None] * (q[2] - 2 * q[1] + q[0]) + 6 * u[:, None] * (q[3] - 2 * q[2] + q[1])
        down = (d1 * d1).sum(1) + (off * d2).sum(1)
        u = np.maximum.accumulate(np.clip(u - np.where(np.abs(down) > 1e-9, (off * d1).sum(1) / np.where(np.abs(down) > 1e-9, down, 1), 0), 0, 1))
        u[0], u[-1] = 0, 1
    k = int(np.clip(away.argmax(), 1, len(p) - 2))
    along = unit(p[max(k - 6, 0)] - p[min(k + 6, len(p) - 1)])
    return curves(p[:k + 1], leaves, along, close) + curves(p[k:], -along, comes, close)


def fitted(line: np.ndarray, close: float) -> list[np.ndarray]:
    """A closed line as straight pieces and curves, broken only at its corners."""
    p = even(line)
    n, at = len(p), corners(p)
    if not at:
        along = unit(p[6 % n] - p[-6])
        return curves(np.concatenate([p, p[:1]]), along, -along, close)
    ring = lambda i, j: p[np.arange(i, j + 1) % n]
    true, out = {i: point(p, i, (i - h - 1) % n + 1, (j - i - 1) % n + 1) for h, i, j in zip([at[-1], *at], at, [*at[1:], at[0]])}, []
    for i, j in zip(at, [*at[1:], at[0] + n]):
        middle = ring(i + 2, j - 2) if j - i > 5 else ring(i + 1, j - 1) if j - i > 2 else p[:0]
        q = np.concatenate([[true[i]], middle, [true[j % n]]])
        k = min(5, len(q) - 1)
        out += curves(q, unit(q[k] - q[0]), unit(q[-1 - k] - q[-1]), close)
    return out


def path(inside: np.ndarray, reach: np.ndarray, left: float = 0, top: float = 0, close: float = CLOSE) -> str:
    """An area's outline as path data, its first pixel standing at left, top; close: how far a curve may pass from it."""
    said = lambda v: f"{v[0] + left:.1f} {v[1] + top:.1f}"
    out = []
    for line in loops(inside, reach):
        if len(line) < 12:
            continue
        pieces = fitted(line, close)
        out.append("M" + said(pieces[0][0]))
        out += [f"L{said(q[1])}" if len(q) == 2 else "C" + " ".join(map(said, q[1:])) for q in pieces]
        out.append("Z")
    return " ".join(out)
