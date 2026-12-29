"""Where the shapes of an SVG lie: its transforms, its paths, and the box of what they draw."""
from __future__ import annotations

import math
import re

SHAPES = {"path", "rect", "circle", "ellipse", "line", "polyline", "polygon"}


def mul(a, b):
    """2x3 affine matrices (a, b, c, d, e, f) as in SVG; returns a·b."""
    return (a[0] * b[0] + a[2] * b[1], a[1] * b[0] + a[3] * b[1],
            a[0] * b[2] + a[2] * b[3], a[1] * b[2] + a[3] * b[3],
            a[0] * b[4] + a[2] * b[5] + a[4], a[1] * b[4] + a[3] * b[5] + a[5])


IDENT = (1, 0, 0, 1, 0, 0)


def inverse(m: tuple) -> tuple:
    a, b, c, d, e, f = m
    det = a * d - b * c
    return d / det, -b / det, -c / det, a / det, (c * f - d * e) / det, (b * e - a * f) / det


def apply(m, p):
    return (m[0] * p[0] + m[2] * p[1] + m[4], m[1] * p[0] + m[3] * p[1] + m[5])


def nums(s):
    return [float(x) for x in re.findall(r"[-+]?(?:\d*\.\d+|\d+\.?)(?:[eE][-+]?\d+)?", s or "")]


def parse_transform(s):
    m = IDENT
    for name, args in re.findall(r"(\w+)\s*\(([^)]*)\)", s or ""):
        v = nums(args)
        if name == "matrix" and len(v) == 6:
            t = tuple(v)
        elif name == "translate":
            t = (1, 0, 0, 1, v[0], v[1] if len(v) > 1 else 0)
        elif name == "scale":
            t = (v[0], 0, 0, v[1] if len(v) > 1 else v[0], 0, 0)
        elif name == "rotate":
            a = math.radians(v[0])
            r = (math.cos(a), math.sin(a), -math.sin(a), math.cos(a), 0, 0)
            if len(v) == 3:
                t = mul(mul((1, 0, 0, 1, v[1], v[2]), r), (1, 0, 0, 1, -v[1], -v[2]))
            else:
                t = r
        elif name == "skewX":
            t = (1, 0, math.tan(math.radians(v[0])), 1, 0, 0)
        elif name == "skewY":
            t = (1, math.tan(math.radians(v[0])), 0, 1, 0, 0)
        else:
            continue
        m = mul(m, t)
    return m


def arc_points(x1, y1, rx, ry, phi, large, sweep, x2, y2, n=16):
    """Sample an SVG arc (endpoint parameterisation, SVG 1.1 F.6.5)."""
    if rx == 0 or ry == 0:
        return [(x2, y2)]
    rx, ry = abs(rx), abs(ry)
    c, s = math.cos(math.radians(phi)), math.sin(math.radians(phi))
    dx, dy = (x1 - x2) / 2, (y1 - y2) / 2
    xp, yp = c * dx + s * dy, -s * dx + c * dy
    lam = xp * xp / (rx * rx) + yp * yp / (ry * ry)
    if lam > 1:
        rx, ry = rx * math.sqrt(lam), ry * math.sqrt(lam)
    num = rx * rx * ry * ry - rx * rx * yp * yp - ry * ry * xp * xp
    den = rx * rx * yp * yp + ry * ry * xp * xp
    k = math.sqrt(max(0, num / den)) if den else 0
    if large == sweep:
        k = -k
    cxp, cyp = k * rx * yp / ry, -k * ry * xp / rx
    cx, cy = c * cxp - s * cyp + (x1 + x2) / 2, s * cxp + c * cyp + (y1 + y2) / 2

    def ang(u, v):
        return math.atan2(u[0] * v[1] - u[1] * v[0], u[0] * v[0] + u[1] * v[1])

    t1 = ang((1, 0), ((xp - cxp) / rx, (yp - cyp) / ry))
    dt = ang(((xp - cxp) / rx, (yp - cyp) / ry), ((-xp - cxp) / rx, (-yp - cyp) / ry))
    if not sweep and dt > 0:
        dt -= 2 * math.pi
    elif sweep and dt < 0:
        dt += 2 * math.pi
    out = []
    for i in range(1, n + 1):
        t = t1 + dt * i / n
        out.append((cx + rx * math.cos(t) * c - ry * math.sin(t) * s, cy + rx * math.cos(t) * s + ry * math.sin(t) * c))
    return out


def path_points(d):
    """End and control points of a path: their box contains the curve (exact for lines and arcs)."""
    toks = re.findall(r"[MmLlHhVvCcSsQqTtAaZz]|[-+]?(?:\d*\.\d+|\d+\.?)(?:[eE][-+]?\d+)?", d or "")
    pts, i, cmd, cur, start = [], 0, None, (0.0, 0.0), (0.0, 0.0)
    counts = {"M": 2, "L": 2, "H": 1, "V": 1, "C": 6, "S": 4, "Q": 4, "T": 2, "A": 7}
    while i < len(toks):
        t = toks[i]
        if re.fullmatch(r"[A-Za-z]", t):
            cmd, i = t, i + 1
            if cmd in "Zz":
                cur = start
                continue
        if cmd is None:
            break
        n = counts[cmd.upper()]
        v = [float(x) for x in toks[i:i + n]]
        if len(v) < n:
            break
        i += n
        rel = cmd.islower()
        ox, oy = cur if rel else (0.0, 0.0)
        u = cmd.upper()
        if u == "H":
            cur = (v[0] + (cur[0] if rel else 0), cur[1])
            pts.append(cur)
        elif u == "V":
            cur = (cur[0], v[0] + (cur[1] if rel else 0))
            pts.append(cur)
        elif u == "A":
            end = (v[5] + ox, v[6] + oy)
            pts += arc_points(cur[0], cur[1], v[0], v[1], v[2], int(v[3]), int(v[4]), end[0], end[1])
            cur = end
        else:
            pairs = [(v[j] + ox, v[j + 1] + oy) for j in range(0, n, 2)]
            pts += pairs
            cur = pairs[-1]
            if u == "M":
                start = cur
                cmd = "l" if rel else "L"   # extra pairs after M are line-tos
    return pts


def shape_points(el):
    g = lambda k, d=0.0: float(nums(el.get(k))[0]) if nums(el.get(k)) else d
    t = el.tag.split("}")[-1]
    if t == "path":
        return path_points(el.get("d"))
    if t == "rect":
        x, y, w, h = g("x"), g("y"), g("width"), g("height")
        return [(x, y), (x + w, y), (x, y + h), (x + w, y + h)]
    if t in ("circle", "ellipse"):
        cx, cy = g("cx"), g("cy")
        rx = g("r") if t == "circle" else g("rx")
        ry = g("r") if t == "circle" else g("ry")
        return [(cx + rx * math.cos(a), cy + ry * math.sin(a)) for a in [k * math.pi / 8 for k in range(16)]]
    if t == "line":
        return [(g("x1"), g("y1")), (g("x2"), g("y2"))]
    if t in ("polyline", "polygon"):
        v = nums(el.get("points"))
        return list(zip(v[0::2], v[1::2]))
    return []


def box(pts):
    if not pts:
        return None
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    return [min(xs), min(ys), max(xs), max(ys)]
