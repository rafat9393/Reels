#!/usr/bin/env python3
"""Check a vector whose parts will move inside it (an SVG exported from VectorCraft) before it goes to AniCraft.

Method: skills/vectorcraft-editing/SKILL.md §5 (naming convention, export settings, gates) and
skills/anicraft-parts/SKILL.md. Standard library only; the optional pose sheet and part PNGs also need
cairosvg and Pillow. The SVG and every output stay outside the repository (in the video folder).

  python3 tools/vector_rig_check.py <video>/vectors/N03/edit/N03.svg --id N03-scale --size 640 \
      --min-size 180 --angle 15 --out <video>/vectors/N03/rig [--sheet] [--parts] \
      [--colors "#C9A27A,#8C6A4F"] [--split] \
      [--shared-pivot "hand-hour,hand-minute"] [--outside-pivot "pendulum"] [--walk]

  --size          largest on-screen width in px at 1080p, camera push-in included
  --min-size      smallest on-screen width in px (thin strokes are checked here)
  --angle         rotation tried on every part around its pivot (motion room test)
  --colors        optional: the reel's colours (from its style board); a colour outside them fails. Without it no
                  colour gate runs: the design is free (rules/DESIGN.md)
  --sheet         pose sheet PNG: rest pose, then every part at -angle and +angle (needs cairosvg)
  --parts         one PNG per part on the full element canvas (needs cairosvg)
  --split         the mandatory split before AniCraft: anicraft/<part>.svg, one clean SVG per part (its own
                  shapes only, no pivot circles, on the full element canvas) and anicraft/split.json
                  (layer order, parents, pivots in stage px). Written only when every gate passes
  --shared-pivot  parts that truly turn around one joint (clock hands): comma-separated, groups split by ';'.
                  Write each in the need's pick.json note; without it two pivots at one point fail
  --outside-pivot parts whose pivot is truly off the part (a pendulum, an orbit): comma-separated.
                  Write each in the need's pick.json note; without it a pivot off its part fails
  --walk          the element is a walking character: warn when its root part is not the hip or pelvis
                  (skills/anicraft-parts/SKILL.md §3)

Anatomical pivots (gates, skills/vectorcraft-editing/SKILL.md §5): a pivot sits at the part's own joint, so it fails when
  - two pivots share one position (a cosmetic pivot copied to every part),
  - it lies outside its part's own shapes (children not counted), or
  - a child part's pivot lies off its parent's own shapes (a joint is where the child meets its parent).

Convention (VectorCraft layer and object names; exported with SVG option objectIds: layerNames):
  part-<name>   a group that moves as one piece; a part nested in a part is its child
  pivot-<name>  a small circle inside part-<name>; its centre is the part's rotation and scale point
                (or object data {pivot: "x,y"} on the part group, exported as data-pivot, in SVG units)
  names: lower-case a-z, digits and hyphens, starting with a letter

Writes to --out: report.txt, rig.json (pivots, parents, order, sizes), <name>.clean.svg (pivots
removed, everything else untouched), rig.html (every part swings around its pivot in a browser,
pivots drawn as cross-hairs), and with the flags rig-sheet.png and parts/<part>.png.
Exit code 1 when a gate fails.
"""
import argparse
import copy
import hashlib
import json
import math
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

SVG_NS = "http://www.w3.org/2000/svg"
XLINK = "{http://www.w3.org/1999/xlink}href"
ET.register_namespace("", SVG_NS)
ET.register_namespace("xlink", "http://www.w3.org/1999/xlink")
NAME = r"[a-z][a-z0-9]*(?:-[a-z0-9]+)*"
SHAPES = {"path", "rect", "circle", "ellipse", "line", "polyline", "polygon"}
NAMED = {"black": "#000000", "white": "#FFFFFF", "red": "#FF0000", "blue": "#0000FF", "green": "#008000"}


def tag(el):
    return el.tag.split("}")[-1]


# ---------------------------------------------------------------- geometry
def mul(a, b):
    """2x3 affine matrices (a, b, c, d, e, f) as in SVG; returns a·b."""
    return (a[0] * b[0] + a[2] * b[1], a[1] * b[0] + a[3] * b[1],
            a[0] * b[2] + a[2] * b[3], a[1] * b[2] + a[3] * b[3],
            a[0] * b[4] + a[2] * b[5] + a[4], a[1] * b[4] + a[3] * b[5] + a[5])


IDENT = (1, 0, 0, 1, 0, 0)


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
    t = tag(el)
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


def rotate_about(p, c, deg):
    a = math.radians(deg)
    x, y = p[0] - c[0], p[1] - c[1]
    return (c[0] + x * math.cos(a) - y * math.sin(a), c[1] + x * math.sin(a) + y * math.cos(a))


# ---------------------------------------------------------------- styles
def style_of(el):
    st = {k: el.get(k) for k in ("fill", "stroke", "stroke-width", "opacity", "display", "visibility",
                                 "vector-effect", "filter", "mask", "clip-path") if el.get(k) is not None}
    for decl in (el.get("style") or "").split(";"):
        if ":" in decl:
            k, v = decl.split(":", 1)
            st[k.strip()] = v.strip()
    return st


def norm_colour(v):
    v = (v or "").strip()
    if v.lower() in NAMED:
        return NAMED[v.lower()]
    m = re.fullmatch(r"#([0-9a-fA-F]{3})", v)
    if m:
        return "#" + "".join(ch * 2 for ch in m.group(1)).upper()
    if re.fullmatch(r"#[0-9a-fA-F]{6}", v):
        return v.upper()
    m = re.fullmatch(r"rgb\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*\)", v)
    if m:
        return "#%02X%02X%02X" % tuple(int(x) for x in m.groups())
    return None


# ---------------------------------------------------------------- walk
def walk(svg):
    """Yield (element, matrix to root, inherited style, nearest part name, ancestors)."""
    out = []

    def rec(el, m, inh, part, anc):
        st = dict(inh)
        own = style_of(el)
        for k in ("display", "visibility", "opacity"):
            st.pop(k, None)
        st.update(own)
        m2 = mul(m, parse_transform(el.get("transform")))
        i = el.get("id") or ""
        p = part
        mm = re.fullmatch(r"part-(" + NAME + ")", i)
        if mm:
            p = mm.group(1)
        out.append((el, m2, st, p, anc))
        for ch in el:
            rec(ch, m2, st, p, anc + [el])

    rec(svg, IDENT, {"fill": "#000000"}, None, [])
    return out


def near_box(p, b, margin):
    return b[0] - margin <= p[0] <= b[2] + margin and b[1] - margin <= p[1] <= b[3] + margin


def name_list(s):
    return {x.strip().removeprefix("part-") for x in (s or "").replace(";", ",").split(",") if x.strip()}


def pivot_gates(parts, vw, vh, a, gate, warn, report):
    """Reject cosmetic pivots: shared positions, pivots off their part, child joints off their parent."""
    by = {p["name"]: p for p in parts}
    outside_ok = name_list(a.outside_pivot)
    groups = [name_list(g) for g in (a.shared_pivot or "").split(";") if g.strip()]
    for n in outside_ok | set().union(*groups) if groups else outside_ok:
        if n not in by:
            gate(f"--shared-pivot/--outside-pivot name {n!r} is not a part in this file")
    tol = 0.015 * max(vw, vh)   # closer than 1.5% of the canvas counts as the same point
    names = list(by)
    for i, n1 in enumerate(names):
        for n2 in names[i + 1:]:
            p1, p2 = by[n1]["pivot"], by[n2]["pivot"]
            if math.hypot(p1[0] - p2[0], p1[1] - p2[1]) < tol:
                if any(n1 in g and n2 in g for g in groups):
                    report.append(f"note  part-{n1} and part-{n2} share one pivot on purpose (--shared-pivot)")
                else:
                    gate(f"pivot-{n1} and pivot-{n2} sit at the same point ({p1[0]:g},{p1[1]:g}): a cosmetic pivot. "
                         "Put each at its own joint (shoulder, neck, hinge). If they truly turn around one joint, "
                         "like clock hands, write it in the pick.json note and pass --shared-pivot")
    for n, p in by.items():
        x, y = p["pivot"]
        ob = p["own_bbox"]
        w, h = ob[2] - ob[0], ob[3] - ob[1]
        margin = max(0.12 * math.hypot(w, h), 0.01 * max(vw, vh))
        if n in outside_ok:
            report.append(f"note  pivot-{n} may sit off its part (--outside-pivot)")
            continue
        if not near_box((x, y), ob, margin):
            gate(f"pivot-{n} at {x:g},{y:g} is outside part-{n}'s own shapes: a cosmetic pivot. Put it at the joint "
                 "where the part is attached. If the part truly turns around a point off itself (a pendulum, "
                 "an orbit), write it in the pick.json note and pass --outside-pivot")
            continue
        par = by.get(p["parent"]) if p["parent"] else None
        if par:
            pb = par["own_bbox"]
            pm = max(0.12 * math.hypot(pb[2] - pb[0], pb[3] - pb[1]), 0.01 * max(vw, vh))
            if not near_box((x, y), pb, pm):
                gate(f"pivot-{n} at {x:g},{y:g} is off its parent part-{p['parent']}: a joint is where the child "
                     "meets its parent, so the child would swing loose. Move the pivot to the joint, or un-nest "
                     "the part if it does not hang from that parent")
                continue
        long_, short = max(w, h), min(w, h)
        if short > 0 and long_ / short >= 2:
            cx, cy = (ob[0] + ob[2]) / 2, (ob[1] + ob[3]) / 2
            along = abs(x - cx) if w >= h else abs(y - cy)
            if along < 0.15 * long_:
                warn(f"pivot-{n} sits in the middle of a long part: limbs, hands and levers turn at one end. "
                     "Keep it only for a propeller, a needle or a seesaw")


def joint_warnings(parts, vw, vh, a, warn):
    """Coarse joint checks from boxes only (skills/core/anicraft-part-animation/SKILL.md P3 and P5).
    The pose sheet and motion_check.py R5 are the real tests of a joint."""
    by = {p["name"]: p for p in parts}
    outside_ok = name_list(a.outside_pivot)
    inside = lambda pt, b: b[0] <= pt[0] <= b[2] and b[1] <= pt[1] <= b[3]
    for n, p in by.items():
        par = by.get(p["parent"]) if p["parent"] else None
        if not par or n in outside_ok:
            continue
        pv, ob, pb = p["pivot"], p["own_bbox"], par["own_bbox"]
        margin = lambda b: max(0.12 * math.hypot(b[2] - b[0], b[3] - b[1]), 0.01 * max(vw, vh))
        if not (near_box(pv, ob, margin(ob)) and near_box(pv, pb, margin(pb))):
            continue   # a pivot gate already failed for this joint
        if not (inside(pv, ob) and inside(pv, pb)):
            warn(f"joint of part-{n} on part-{p['parent']} is not inside both parts' shapes: draw a round overlap "
                 "around the pivot so a turn shows no gap (P5). A box check only: look at the pose sheet")
    if a.walk:
        roots = [n for n, p in by.items() if not p["parent"]]
        if not any(re.search(r"(^|-)(hip|hips|pelvis|waist)($|-)", n) for n in roots):
            warn(f"--walk: the root part is {', '.join('part-' + r for r in roots) or 'missing'}, not the hip or "
                 "pelvis. A walker's chains start at the hip: hip > torso > head, hip > thigh > shin > foot (P3)")


def check(svg_path, a):
    report, gates, warns = [], [], []
    gate = lambda msg: gates.append(msg)
    warn = lambda msg: warns.append(msg)
    raw = Path(svg_path).read_bytes()
    try:
        root = ET.fromstring(raw)
    except ET.ParseError as e:
        sys.exit(f"not valid XML: {e}")
    if tag(root) != "svg":
        sys.exit("root element is not <svg>")
    vb = nums(root.get("viewBox"))
    if len(vb) != 4:
        w, h = nums(root.get("width")), nums(root.get("height"))
        if w and h:
            vb = [0, 0, w[0], h[0]]
            warn("no viewBox: export with a viewBox so every tool scales the element the same way")
        else:
            gate("no viewBox and no width/height")
            vb = [0, 0, 1, 1]
    vx, vy, vw, vh = vb
    px = a.size / vw                       # output px per viewBox unit at the largest size
    pxmin = a.min_size / vw
    nodes = walk(root)

    # forbidden content
    for el, m, st, part, anc in nodes:
        t = tag(el)
        if t in ("text", "tspan", "textPath"):
            gate("text element found: outline all text (outlineText). Arabic text never lives in a vector element; "
                 "it comes from tools/text_cards.py (rules/ARABIC-TEXT.md §1)")
            break
    if any(tag(el) == "image" for el, *_ in nodes):
        gate("<image> found: a vector element holds no raster image (a photo is a need of its own, skills/vector-sourcing/SKILL.md §7)")
    if any(tag(el) in ("script", "foreignObject") for el, *_ in nodes):
        gate("<script> or <foreignObject> found")
    if any(tag(el) == "style" for el, *_ in nodes):
        gate("<style> block found: export with SVG option styling: presentation, so colours are attributes")
    for el, *_ in nodes:
        href = el.get("href") or el.get(XLINK) or ""
        if href and not href.startswith("#"):
            gate(f"external reference {href[:60]}: the element must be one self-contained file")
            break
    if any(st.get("filter") not in (None, "none") for _, _, st, _, _ in nodes):
        gate("filter in use (glow, blur, shadow): AniCraft may not draw it after the split; add glow and shadow in "
             "AniCraft instead (skills/anicraft-reels/SKILL.md §3)")

    # parts and pivots
    ids = [el.get("id") for el, *_ in nodes if el.get("id")]
    dup = sorted({i for i in ids if ids.count(i) > 1})
    if dup:
        gate("duplicate ids: " + ", ".join(dup[:8]))
    parts, pivots = {}, {}
    for el, m, st, part, anc in nodes:
        i = el.get("id") or ""
        dn = el.get("data-name") or ""
        if not i.startswith(("part-", "pivot-")) and re.match(r"(?i)\s*(part|pivot)\b", dn or i):
            gate(f"{dn or i!r} looks like a part or pivot but exports as id {i!r}: VectorCraft turns spaces and "
                 "other characters into '_' and keeps capitals. Rename it in lower case with hyphens only")
        if i.startswith("part-"):
            if not re.fullmatch(r"part-" + NAME, i):
                gate(f"bad part name {i!r}: lower-case a-z, digits, hyphens, starting with a letter")
                continue
            if tag(el) != "g":
                warn(f"{i} is a <{tag(el)}>, not a group: fine for one shape, but a group keeps the pivot inside it")
            parent = None
            for x in reversed(anc):
                mm = re.fullmatch(r"part-(" + NAME + ")", x.get("id") or "")
                if mm:
                    parent = mm.group(1)
                    break
            parts[i[5:]] = {"el": el, "m": m, "parent": parent, "depth": sum(
                1 for x in anc if (x.get("id") or "").startswith("part-"))}
        elif i.startswith("pivot-"):
            pivots[i[6:]] = (el, m, part)
    if not parts:
        gate("no part-<name> group: name every moving piece part-<name> in VectorCraft's Layers panel "
             "and export with objectIds: layerNames")
    for name, (el, m, inside) in pivots.items():
        if name not in parts:
            gate(f"pivot-{name} has no part-{name}")
        elif inside != name:
            gate(f"pivot-{name} sits inside part-{inside}, not inside part-{name}")
    rig_parts = []
    order = [el for el, *_ in nodes]
    for name, p in parts.items():
        dp = p["el"].get("data-pivot")  # VectorCraft object data {pivot: "x,y"} exports as data-pivot
        dpv = None
        if dp is not None:
            v = nums(dp)
            if len(v) != 2:
                gate(f"part-{name} data-pivot {dp!r} must be two numbers 'x,y' in the exported SVG's units")
                continue
            dpv = apply(p["m"], (float(v[0]), float(v[1])))
        if name not in pivots and dpv is None:
            gate(f"part-{name} has no pivot-{name}: draw a small circle at the joint and name it pivot-{name}")
            continue
        if name in pivots:
            pel, pm, _ = pivots[name]
            b = box([apply(pm, q) for q in shape_points(pel)])
            if b is None:
                gate(f"pivot-{name} is not a shape VectorCraft exports with geometry (use a small circle)")
                continue
            pv = ((b[0] + b[2]) / 2, (b[1] + b[3]) / 2)
            if dpv and math.hypot(pv[0] - dpv[0], pv[1] - dpv[1]) > 1:
                gate(f"part-{name}: pivot-{name} circle at {pv[0]:g},{pv[1]:g} and data-pivot at "
                     f"{dpv[0]:g},{dpv[1]:g} disagree: keep one, or move one onto the other")
                continue
        else:
            pv = dpv
        own, allp = [], []
        for el, m, st, part, anc in nodes:
            if tag(el) not in SHAPES or (el.get("id") or "").startswith("pivot-"):
                continue
            if p["el"] in anc or el is p["el"]:
                sw = float(nums(st.get("stroke-width", "1"))[0]) if st.get("stroke") not in (None, "none") else 0
                pts = [apply(m, q) for q in shape_points(el)]
                pts += [(x + dx, y + dy) for x, y in pts for dx, dy in ((sw / 2, sw / 2), (-sw / 2, -sw / 2))] if sw else []
                allp += pts
                if part == name:
                    own += pts
        pb = box(allp)
        if pb is None:
            gate(f"part-{name} draws nothing")
            continue
        ob = box(own) or pb   # the part's own shapes; a pure container part falls back to everything in it
        room = []
        for ang in (-a.angle, a.angle):
            rb = box([rotate_about(q, pv, ang) for q in allp])
            if rb[0] < vx or rb[1] < vy or rb[2] > vx + vw or rb[3] > vy + vh:
                room.append(ang)
        if room:
            warn(f"part-{name} leaves the canvas when turned {', '.join(f'{r:+g}°' for r in room)}: "
                 "add room around the artboard so the turned part stays inside the drawing box")
        rig_parts.append({
            "name": name, "id": f"part-{name}", "parent": p["parent"], "order": order.index(p["el"]),
            "pivot": [round(pv[0], 3), round(pv[1], 3)],
            "pivot_px": [round((pv[0] - vx) * px, 1), round((pv[1] - vy) * px, 1)],
            "pivot_frac": [round((pv[0] - vx) / vw, 4), round((pv[1] - vy) / vh, 4)],
            "bbox": [round(v, 3) for v in pb],
            "own_bbox": [round(v, 3) for v in ob],
            "first_shape": min((order.index(el) for el, m, st, part, anc in nodes
                                if part == name and tag(el) in SHAPES and not (el.get("id") or "").startswith("pivot-")),
                               default=order.index(p["el"])),
        })
        if p["depth"] > 3:
            warn(f"part-{name} is nested {p['depth'] + 1} parts deep: keep chains short (body > arm > forearm > hand)")

    notes = []
    pivot_gates(rig_parts, vw, vh, a, gate, warn, notes)
    joint_warnings(rig_parts, vw, vh, a, warn)

    # colours and strokes
    palette = {c.strip().upper() for c in (a.colors or "").split(",") if c.strip()}
    used, off, widths, defaults = set(), set(), [], 0
    grads = {el.get("id"): el for el, *_ in nodes if tag(el) in ("linearGradient", "radialGradient")}
    for el, m, st, part, anc in nodes:
        t = tag(el)
        if t == "stop":
            sc = st.get("stop-color") or el.get("stop-color")
            c = norm_colour(sc)
            if c:
                used.add(c)
            continue
        if t not in SHAPES or (el.get("id") or "").startswith("pivot-"):
            continue
        if any(tag(x) in ("defs", "clipPath", "mask") for x in anc):
            continue
        if "fill" not in style_of(el) and not any("fill" in style_of(x) for x in anc):
            defaults += 1
        for k in ("fill", "stroke"):
            v = st.get(k)
            if v in (None, "none", "transparent"):
                continue
            if v.startswith("url("):
                if v[5:-1] not in grads:
                    gate(f"{k} refers to {v}, which is not in the file")
                continue
            c = norm_colour(v)
            if c is None:
                gate(f"{k}={v!r} on {el.get('id') or t}: write colours as #RRGGBB (styling: presentation)")
            else:
                used.add(c)
        if st.get("stroke") not in (None, "none"):
            sw = nums(st.get("stroke-width", "1"))
            scale = math.sqrt(abs(m[0] * m[3] - m[1] * m[2])) or 1
            widths.append(round((sw[0] if sw else 1) * scale, 3))
        if st.get("vector-effect") == "non-scaling-stroke":
            warn("vector-effect: non-scaling-stroke: strokes would keep their width while the element scales, "
                 "and AniCraft may not read it the same way. Expand or drop it")
    if palette:
        off = sorted(used - palette)
        if off:
            gate("colours outside --colors: " + ", ".join(off) + " (recolour in VectorCraft, or add them to --colors)")
    if defaults:
        warn(f"{defaults} shape(s) with no fill set anywhere: SVG paints them black. Set the fill on purpose")
    if widths:
        ws = sorted(set(widths))
        thin = [w for w in ws if w * pxmin < 1.5]
        if thin:
            warn(f"stroke {thin[0]:g} becomes {thin[0] * pxmin:.2f} px at --min-size {a.min_size}px: thinner than "
                 "1.5 px flickers in motion. Thicken it or show the element larger")
        if len(ws) > 3:
            warn(f"{len(ws)} different stroke widths ({', '.join(map(str, ws[:6]))}): one drawing keeps one or two")
    for el, m, st, part, anc in nodes:
        if tag(el) in SHAPES and not (el.get("id") or "").startswith("pivot-"):
            if st.get("display") == "none" or st.get("visibility") == "hidden" or st.get("opacity") in ("0", "0.0"):
                warn(f"hidden shape {el.get('id') or tag(el)}: delete what is not used, or name it as a state part")
                break
    if any(st.get("mask") not in (None, "none") or st.get("clip-path") not in (None, "none")
           for _, _, st, _, _ in nodes):
        warn("mask or clip-path in use: check it in AniCraft (anicraft_render) after the split, before animating")

    # content against canvas
    allpts = []
    for el, m, st, part, anc in nodes:
        if tag(el) in SHAPES and not (el.get("id") or "").startswith("pivot-") and \
                not any(tag(x) in ("defs", "clipPath", "mask") for x in anc):
            allpts += [apply(m, q) for q in shape_points(el)]
    cb = box(allpts)
    if cb:
        cover = (cb[2] - cb[0]) * (cb[3] - cb[1]) / (vw * vh)
        if cover < 0.25:
            warn(f"art covers {cover:.0%} of the canvas: trim the artboard to the art plus motion room")
        if cb[0] < vx or cb[1] < vy or cb[2] > vx + vw or cb[3] > vy + vh:
            warn("art reaches past the canvas: it is clipped in every tool")

    rig = {
        "element": a.id or Path(svg_path).stem,
        "source_svg": Path(svg_path).name,
        "sha256": hashlib.sha256(raw).hexdigest(),
        "viewBox": vb,
        "size_px": a.size,
        "px_per_unit": round(px, 6),
        "parts": sorted(rig_parts, key=lambda r: r["order"]),
        "colours": sorted(used),
        "stroke_widths": sorted(set(widths)),
        "pivot_exceptions": {"shared": [sorted(name_list(g)) for g in (a.shared_pivot or "").split(";") if g.strip()],
                             "outside": sorted(name_list(a.outside_pivot))},
        "walk": bool(a.walk),
        "gates_failed": gates,
        "warnings": warns,
        "how_to_use": {
            "anicraft": "run --split; import each anicraft/<part>.svg as its own symbol on its own layer, "
                        "transformation point at pivot_px, layer.set_parent at frame 0 (skills/anicraft-parts/SKILL.md §2)",
        },
    }
    report.append(f"element {rig['element']}  viewBox {vb}  {len(rig_parts)} parts  sha256 {rig['sha256'][:12]}")
    for r in rig["parts"]:
        report.append(f"  part-{r['name']:<18} parent {r['parent'] or '-':<12} pivot {r['pivot']}  px {r['pivot_px']}")
    report.append(f"colours {', '.join(rig['colours']) or '-'}   strokes {rig['stroke_widths'] or '-'}")
    report += notes
    for g in gates:
        report.append("GATE  " + g)
    for w in warns:
        report.append("warn  " + w)
    report.append("PASS: all gates" if not gates else f"FAIL: {len(gates)} gate(s)")
    return root, rig, report


def clean(root):
    r = copy.deepcopy(root)

    def rec(el):
        for ch in list(el):
            if (ch.get("id") or "").startswith("pivot-"):
                el.remove(ch)
            else:
                rec(ch)

    rec(r)
    return r


def posed(root, rig, name=None, deg=0.0, only=None):
    """A copy with one part turned around its pivot, or with every part but `only` hidden."""
    r = clean(root)
    pv = {p["name"]: p for p in rig["parts"]}
    for el in r.iter():
        i = el.get("id") or ""
        if name and i == f"part-{name}":
            x, y = pv[name]["pivot"]
            el.set("transform", f"rotate({deg} {x} {y}) " + (el.get("transform") or ""))
    if only:
        def hide(el, cur):
            for ch in el:
                mm = re.fullmatch(r"part-(" + NAME + ")", ch.get("id") or "")
                c = mm.group(1) if mm else cur
                if tag(ch) in SHAPES and c != only:
                    ch.set("display", "none")
                hide(ch, c)

        hide(r, None)
    return r


def html(root, rig, angle):
    svg = ET.tostring(clean(root), encoding="unicode")
    css, marks = [], []
    vb = rig["viewBox"]
    k = max(vb[2], vb[3]) / 60
    for n, p in enumerate(rig["parts"]):
        x, y = p["pivot"]
        css.append(f"#part-{p['name']}{{transform-box:view-box;transform-origin:{x}px {y}px;"
                   f"animation:swing 2.4s ease-in-out {n * 0.35:.2f}s infinite}}")
        marks.append(f'<g stroke="#E84A7F" stroke-width="{k / 4:.3f}"><line x1="{x - k}" y1="{y}" x2="{x + k}" y2="{y}"/>'
                     f'<line x1="{x}" y1="{y - k}" x2="{x}" y2="{y + k}"/></g>')
    svg = svg.replace("</svg>", "".join(marks) + "</svg>", 1)
    rows = "".join(f"<tr><td>part-{p['name']}</td><td>{p['parent'] or '-'}</td><td>{p['pivot']}</td></tr>"
                   for p in rig["parts"])
    issues = "".join(f"<li class=g>{g}</li>" for g in rig["gates_failed"]) + \
        "".join(f"<li>{w}</li>" for w in rig["warnings"])
    return f"""<!doctype html><meta charset=utf-8><title>{rig['element']} rig</title>
<style>body{{background:#1A1225;color:#FFFDF9;font:14px system-ui;margin:24px}}
.s{{display:inline-block;margin:8px;padding:12px;border-radius:12px}} .s svg{{width:{min(rig['size_px'], 520)}px;height:auto;overflow:visible}}
@keyframes swing{{0%,100%{{transform:rotate(0)}}25%{{transform:rotate({-angle}deg)}}75%{{transform:rotate({angle}deg)}}}}
{''.join(css)} td{{padding:2px 10px}} .g{{color:#E85358}}</style>
<h2>{rig['element']}: every part swings ±{angle}° around its pivot (pink cross)</h2>
<p>Look for: a joint that opens a gap, a part that turns around the wrong point, a child that does not follow its parent.</p>
<div class=s style="background:#0F071C">{svg}</div><div class=s style="background:#F2DEC8">{svg}</div>
<table><tr><th>part</th><th>parent</th><th>pivot (viewBox)</th></tr>{rows}</table><ul>{issues}</ul>"""


def render(tree, width):
    import cairosvg
    from io import BytesIO
    from PIL import Image
    png = cairosvg.svg2png(bytestring=ET.tostring(tree), output_width=width)
    return Image.open(BytesIO(png)).convert("RGBA")


def sheet(root, rig, angle, out):
    from PIL import Image, ImageDraw
    cell = min(360, rig["size_px"])
    poses = [("rest", None, 0)] + [(f"{p['name']} {s:+g}°", p["name"], s)
                                   for p in rig["parts"] for s in (-angle, angle)]
    cols = 4
    rows = math.ceil(len(poses) / cols)
    h = round(cell * rig["viewBox"][3] / rig["viewBox"][2])
    img = Image.new("RGBA", (cols * (cell + 16) + 16, rows * (h + 40) + 16), "#1A1225")
    d = ImageDraw.Draw(img)
    for n, (label, name, deg) in enumerate(poses):
        x, y = 16 + (n % cols) * (cell + 16), 16 + (n // cols) * (h + 40)
        d.rectangle([x, y, x + cell, y + h], fill="#0F071C")
        im = render(posed(root, rig, name, deg), cell)
        img.alpha_composite(im, (x, y))
        if name:
            p = next(p for p in rig["parts"] if p["name"] == name)
            px, py = x + p["pivot_frac"][0] * cell, y + p["pivot_frac"][1] * h
            d.line([px - 8, py, px + 8, py], fill="#E84A7F", width=2)
            d.line([px, py - 8, px, py + 8], fill="#E84A7F", width=2)
        d.text((x, y + h + 8), label, fill="#FFFDF9")
    img.save(out / "rig-sheet.png")


def parts_png(root, rig, out):
    (out / "parts").mkdir(exist_ok=True)
    for p in rig["parts"]:
        render(posed(root, rig, only=p["name"]), rig["size_px"]).save(out / "parts" / f"{p['name']}.png")


def split(root, rig, out):
    """The mandatory split before AniCraft (skills/anicraft-parts/SKILL.md §2): one clean SVG per part, own shapes only."""
    d = out / "anicraft"
    d.mkdir(exist_ok=True)
    vb = rig["viewBox"]
    px = rig["px_per_unit"]
    names = {p["name"] for p in rig["parts"]}

    def keep_only(target):
        r = clean(root)

        def rec(el, cur):
            for ch in list(el):
                mm = re.fullmatch(r"part-(" + NAME + ")", ch.get("id") or "")
                c = mm.group(1) if mm else cur
                if tag(ch) in SHAPES and c != target:
                    el.remove(ch)
                    continue
                if tag(ch) not in ("defs", "clipPath", "mask", "linearGradient", "radialGradient"):
                    rec(ch, c)

        rec(r, None)

        def prune(el):   # drop groups left empty, so AniCraft gets no hollow layers or symbols
            for ch in list(el):
                prune(ch)
                if tag(ch) == "g" and len(ch) == 0:
                    el.remove(ch)

        prune(r)
        return r

    def stage(pt):
        return [round((pt[0] - vb[0]) * px, 1), round((pt[1] - vb[1]) * px, 1)]

    layers = []
    for p in sorted(rig["parts"], key=lambda p: p["first_shape"]):   # bottom to top, as drawn
        ET.ElementTree(keep_only(p["name"])).write(d / f"{p['name']}.svg", encoding="utf-8", xml_declaration=True)
        ob = p["own_bbox"]
        layers.append({
            "part": p["name"], "file": f"{p['name']}.svg", "layer": f"part-{p['name']}", "symbol": f"part-{p['name']}",
            "parent": p["parent"], "pivot_px": p["pivot_px"], "pivot": p["pivot"],
            "own_bbox_px": stage(ob[:2]) + stage(ob[2:]),
            "own_center_px": stage(((ob[0] + ob[2]) / 2, (ob[1] + ob[3]) / 2)),
        })
    static = keep_only(None)
    has_static = any(tag(el) in SHAPES for el in static.iter())
    if has_static:
        ET.ElementTree(static).write(d / "static.svg", encoding="utf-8", xml_declaration=True)
    manifest = {
        "element": rig["element"], "source_sha256": rig["sha256"],
        "stage": {"width": round(vb[2] * px), "height": round(vb[3] * px), "fps": 30, "background": "transparent"},
        "layers_bottom_to_top": layers,
        "static": "static.svg" if has_static else None,
        "parts_known": sorted(names),
        "how": "skills/anicraft-parts/SKILL.md §2. Every file is the full "
               "element canvas: one part, no pivot circles. Import each as its own symbol on its own layer, set the "
               "transformation point to pivot_px, parent the layers as listed, then check placement with "
               "anicraft_render before animating",
    }
    (d / "split.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf8")
    return d


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("svg")
    ap.add_argument("--id", help="a name for the element, for example N03-scale")
    ap.add_argument("--size", type=int, default=600)
    ap.add_argument("--min-size", type=int, default=0)
    ap.add_argument("--angle", type=float, default=15)
    ap.add_argument("--colors", default="", help="optional: the reel's colours; a colour outside them fails")
    ap.add_argument("--out", required=True)
    ap.add_argument("--sheet", action="store_true")
    ap.add_argument("--parts", action="store_true")
    ap.add_argument("--split", action="store_true")
    ap.add_argument("--shared-pivot", default="")
    ap.add_argument("--outside-pivot", default="")
    ap.add_argument("--walk", action="store_true")
    a = ap.parse_args()
    a.min_size = a.min_size or a.size
    out = Path(a.out)
    repo = Path(__file__).resolve().parent.parent
    if out.resolve().is_relative_to(repo):
        sys.exit("--out is inside the repository: element files stay outside it, in the video folder (WORKFLOW.md §2)")
    out.mkdir(parents=True, exist_ok=True)
    root, rig, report = check(a.svg, a)
    stem = rig["element"].split(".")[-1]
    (out / "rig.json").write_text(json.dumps(rig, ensure_ascii=False, indent=2), encoding="utf8")
    ET.ElementTree(clean(root)).write(out / f"{stem}.clean.svg", encoding="utf-8", xml_declaration=True)
    (out / "rig.html").write_text(html(root, rig, a.angle), encoding="utf8")
    (out / "report.txt").write_text("\n".join(report) + "\n", encoding="utf8")
    if (a.sheet or a.parts) and rig["parts"]:
        try:
            if a.sheet:
                sheet(root, rig, a.angle, out)
            if a.parts:
                parts_png(root, rig, out)
        except ImportError:
            report.append("note  --sheet/--parts need cairosvg and Pillow: pip install cairosvg pillow")
    if a.split:
        if rig["gates_failed"]:
            report.append("note  --split skipped: a failed gate means the parts are not ready for AniCraft")
        elif rig["parts"]:
            report.append(f"split for AniCraft: {split(root, rig, out)}")
    print("\n".join(report))
    print(f"written to {out}")
    sys.exit(1 if rig["gates_failed"] else 0)


if __name__ == "__main__":
    main()
