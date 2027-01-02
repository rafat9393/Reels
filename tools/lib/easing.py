"""How a move goes between its ends: AniCraft's presets by their names, or a curve of the script's own, as the points that AniCraft gives for it
(easings.json: its version 0.3.0, ease.info)."""
from __future__ import annotations

import functools
import json
from pathlib import Path

PRESETS = json.loads((Path(__file__).parent / "easings.json").read_text(encoding="utf-8"))


def points(ease) -> list[tuple]:
    """An easing as the points of its curve: a start, then two controls and an end for each piece of it, time across and the way gone up."""
    try:
        if isinstance(ease, str):
            return [tuple(p) for p in PRESETS[ease]]
        (kind, said), = ease.items()
        said = {"bezier": lambda: [(0, 0), said[:2], said[2:], (1, 1)], "custom": lambda: said}[kind]()
        out = [(float(x), float(y)) for x, y in said]
        if len(out) % 3 == 1 and out[0] == (0, 0) and out[-1] == (1, 1):
            return out
    except (AttributeError, KeyError, TypeError, ValueError):
        pass
    raise ValueError(f'no easing {json.dumps(ease)}: {", ".join(PRESETS)}, {{"bezier": [x1, y1, x2, y2]}} or {{"custom": [[0, 0], …, [1, 1]]}}')


def eased(ease, t: float) -> float:
    """How far a move is, so much of its time after it began; with no easing it goes evenly."""
    return along(json.dumps(ease), t) if ease and 0 < t < 1 else t


@functools.lru_cache(1 << 14)
def along(ease: str, t: float) -> float:
    p = points(json.loads(ease))
    k = next(k for k in range(0, len(p) - 1, 3) if t <= p[k + 3][0])
    at = lambda u, i: (1 - u) ** 3 * p[k][i] + 3 * (1 - u) ** 2 * u * p[k + 1][i] + 3 * (1 - u) * u * u * p[k + 2][i] + u ** 3 * p[k + 3][i]
    low, high = 0.0, 1.0
    for _ in range(30):
        u = (low + high) / 2
        low, high = (u, high) if at(u, 0) < t else (low, u)
    return at(low, 1)


def stretch(ease, a: float, b: float) -> dict:
    """The curve of an easing between two moments of it, as an easing of its own."""
    mix, p, out = lambda p, q, u: (p[0] + (q[0] - p[0]) * u, p[1] + (q[1] - p[1]) * u), points(ease), []
    for k in range(0, len(p) - 1, 3):
        curve = p[k:k + 4]
        for end, first in ((b, True), (a, False)):      # what lies past b is cut off, then what lies before a
            if not curve[0][0] < end < curve[3][0]:
                continue
            low, high = 0.0, 1.0
            for _ in range(40):
                u = (low + high) / 2
                one = [mix(x, y, u) for x, y in zip(curve, curve[1:])]
                two = [mix(x, y, u) for x, y in zip(one, one[1:])]
                at = mix(*two, u)
                low, high = (u, high) if at[0] < end else (low, u)
            curve = [curve[0], one[0], two[0], at] if first else [at, two[1], one[2], curve[3]]
        if curve[3][0] > a + 1e-9 and curve[0][0] < b - 1e-9:
            out += curve[bool(out):]
    (x0, y0), (x1, y1) = out[0], out[-1]
    return {"custom": [[round((x - x0) / (x1 - x0), 6), round((y - y0) / (y1 - y0), 6)] for x, y in out]}
