"""The first script of a scene, from its rows of «العناصر» and «الحركة», its image and its voice: its place, its things as they stand in the image,
what each does with its line, and its lines of text where they are read best. The executor's work goes on from it."""
from __future__ import annotations

import json
import math
import os
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

from lib import cards, placed, shapes, stage, things, view
from lib.frame import CONTRAST, FPS, H, W, contrasts, hexc, letters_mask
from lib.script import COLOUR, Act, Scenes, scenes_of

K = 0.25      # of a frame's size, to tell which of two things stands before the other


def begin(video: Path, sids: list[str]) -> dict[str, list[str]]:
    """Writes the script of each of these scenes that has none and has its image, and answers with what of each is not surely found in its image."""
    from lib import guides
    new = [sc for sc in stage.scenes(video, sids) if not sc.script.is_file() and guides.find(video, sc.sid)]
    if not new or not (table := scenes_of(video)).images:
        return {}
    placed.all_of(video, [sc.sid for sc in new])
    for sc in new:      # one may go on from the one before it
        write(sc, moving(sc, table, standing(sc, table)))
        stage.ended.cache_clear()
    with ProcessPoolExecutor(min(len(new), os.cpu_count() or 1)) as pool:
        list(pool.map(worded, new))
    stage.ended.cache_clear()
    return {sc.sid: [n for n in stage.used(sc) if n in placed.sought(video, sc.sid)[1]] for sc in new}


def write(sc: stage.Scene, lines: list[dict | str]) -> None:
    sc.dir.mkdir(parents=True, exist_ok=True)
    sc.script.write_text("".join((d if isinstance(d, str) else json.dumps(d, ensure_ascii=False)) + "\n" for d in lines), encoding="utf-8")


# ---------- what stands in it ----------

def standing(sc: stage.Scene, table: Scenes) -> list[dict]:
    """The place and the things of a scene, or what the scene before ended with where that is in the same place; from the back to the front, each on
    what it stands on."""
    acts, out, there, again = table.moves(sc.sid), [], set(), []
    becomes = {to: a.name for a in table.acts for kind, to in a.far if kind == "to"}
    where = placed.place(sc.video, sc.sid)
    if (before := sc.before) and where == placed.place(sc.video, before.sid) and before.script.is_file():
        had = [n for n in stage.used(before) if "." in n]
        now, was = placed.found(sc.video, sc.sid, tuple(had)), placed.found(sc.video, before.sid)
        again = [n for n in had if n in now]
        if all(max(now[n][0], was[n][0]) < 1.1 * min(now[n][0], was[n][0]) and math.dist(now[n][1:], was[n][1:]) < 60 for n in again if n in was):      # as it was seen
            there, again = {where, *had}, []
            out.append({"continue": before.sid})
    if where and not there:
        away = table.images[where].away
        out.append({"add": where, **({"depth": {name or where: round(px) for name, px in away.items()}} if any(away.values()) else {})})
    own = [*(f"{n}.{t}" for n, p in table.images.items() if not p.place for t, of in p.scenes.items() if of == sc.sid), *again]
    names = [n for n in dict.fromkeys([*own, *(".".join(a.name.split(".")[:2]) for a in acts)]) if n not in there and n not in becomes and not table.images[n.partition(".")[0]].place]
    found, likely = placed.sought(sc.video, sc.sid, tuple(again))
    later = {of: to for to, of in becomes.items()}
    shape = {n: x for n in names if (x := next((x for at in (found, likely) for x in (n, later.get(n)) if x in at), None))}      # as it is there, or as it will be
    order, under = ranked(sc, shape, {**likely, **found})
    parts = {p: px for p, px in table.images[where].away.items() if p} if where else {}
    ground = f"{where}.{min(parts, key=lambda p: abs(parts[p]))}" if parts else None
    for n in [*(n for n in names if n not in shape), *order]:
        on = under[n] if n in under and {n, under[n]} <= set(found) else ground
        x = shape.get(n, n)
        at = {k: round(v) for k, v in (placed.stands(sc.video, sc.sid, x, tuple(again), x not in found) or {}).items()} if x != n or n not in found else {}
        out.append({"add": n, **at, **({"on": on} if on else {})})
    return out


def ranked(sc: stage.Scene, shape: dict[str, str], where: dict[str, tuple]) -> tuple[list[str], dict[str, str]]:
    """These things from the back to the front, and which of them another stands on. Where two lie over each other in the scene's image, the one whose
    colours are seen there is before the other; else the one whose foot is lower."""
    from lib import guides
    whole = placed.lit(guides.fitted(guides.find(sc.video, sc.sid)), round(1 / K))
    seen = {}
    for n, x in shape.items():
        piece, (k, left, top) = things.cut(sc.video, x.partition(".")[0]).pieces[x.partition(".")[2]], where[x]
        im = Image.new("RGBA", (round(W * K), round(H * K)))
        view.put(im, piece, (k * K, 0, 0, k * K, (k * piece.centre[0] + left) * K, (k * piece.centre[1] + top) * K), 1)
        a = np.asarray(im)
        seen[n] = a[..., 3] > 127, placed.unlike(whole, shapes.even(a[..., :3]).astype(np.float32))
    foot = {n: int(np.nonzero(mask.any(1))[0].max(initial=0)) for n, (mask, _) in seen.items()}
    behind = {n: set() for n in seen}      # what is surely behind each
    for a in seen:
        for b in seen:
            both = seen[a][0] & seen[b][0]
            if a != b and both.sum() > 12 and seen[a][1][both].mean() < seen[b][1][both].mean() - 0.05:
                behind[a].add(b)
    order, left = [], sorted(seen, key=foot.get)
    while left:
        n = next((n for n in left if not behind[n] & set(left)), left[0])
        order.append(n)
        left.remove(n)
    under = {}
    for a in seen:
        low = seen[a][0].copy()
        low[:max(foot[a] - 4, 0)] = False      # its lowest 20 px
        on = [b for b in order[:order.index(a)] if foot[b] > foot[a] + 4 and (low & seen[b][0]).sum() > 0.5 * low.sum()]
        under |= {a: on[-1]} if on else {}
    return order, under


# ---------- what it does ----------

def moving(sc: stage.Scene, table: Scenes, adds: list[dict]) -> list[dict]:
    """The rows of «الحركة» as lines of the script. What is in one row, and what is of one thing, moves together; what follows it in the same line of
    the voice comes after it; and the last ends as the line does. adds: the lines that
    place its things, to which the time is given of what comes in."""
    out, enters, acts = [], {}, table.moves(sc.sid)
    starts = [*(sc.frame(lid) for lid in sc.lines), sc.frames]
    for lid, a, b in zip(sc.lines, starts, starts[1:]):
        together: list[list[Act]] = []
        for act in (x for x in acts if x.line == lid):
            thing = lambda x: x.name.split(".")[:2]
            same = [g for g in together if any(x.row == act.row or thing(x) == thing(act) for x in g)]
            together = [g for g in together if g not in same] + [[*sum(same, []), act]]
        goes = lambda g: any(kind != "to" for x in g for kind, _ in x.far)
        together.sort(key=lambda g: g[0].row)
        long = (b - a) / FPS / max(sum(map(goes, together)), 1)
        for k, group in enumerate(together):
            i = sum(map(goes, together[:k]))      # what is swapped takes no time
            at, by = f"{lid}+{i * long:.2f}" if i else lid, {}
            timed = {"at": at, "for": round(long - 0.05, 2), "ease": "SineInOut"}
            for act in group:
                out += [{"swap": act.name, "to": to, "at": at} for kind, to in act.far if kind == "to"]
                one = {{"°": "rotation", "×": "scale"}.get(kind, kind): int(v) if v == int(v) else v for kind, v in act.far if kind in ("x", "y", "°", "×")}
                if act.comes and one:
                    enters[act.name] = at
                    out.append({"move": act.name, **timed, "comes": one})
                elif one:
                    by |= {act.name: {**by.get(act.name, {}), **one}}
                out += coloured(act, a + round(i * long * FPS), round(long * FPS))
            if len(by) == 1:
                out += [{"move": name, **timed, "by": one} for name, one in by.items()]
            elif by:
                out.append({"move": by, **timed})
    for d in adds:
        if (name := d.get("add")) in enters:
            d["at"] = enters[name]
        elif d.get("on") in enters:      # it is there before what it would stand on
            del d["on"]
    return [*adds, *out]


def coloured(act: Act, f: int, long: int) -> list[dict]:
    """A change of colour, as AniCraft's own commands."""
    layer, by = f"@{act.name}", {kind: round(v) for kind, v in act.far if kind in COLOUR}
    if not by:
        return []
    said = lambda by: {"cmd": "element.set_filters", "params": {"filters": [{"type": "adjust_color", **by}]}}
    key = lambda f: [{"cmd": "timeline.insert_keyframe", "params": {"layer": layer, "frame": f}}] if f else []
    to = lambda f: [*key(f), {"cmd": "timeline.goto", "params": {"frame": f}}, {"cmd": "layer.select", "params": {"layer": layer, "select": True}}]
    return [{"cmd": "symbol.set_kind", "params": {"symbol": f"{layer}#symbol", "kind": "movie_clip"}}, *to(f), said(dict.fromkeys(by, 0)), *to(f + long - 2), said(by)]


# ---------- its text ----------

def worded(sc: stage.Scene) -> None:
    """Adds each line of text where it is read best, all the time that it is up: clear of what stands in the scene and of its detail, in the colours of
    the scene's own image; and, beside it, the other places where it is read."""
    from lib import guides
    plan, script = stage.Plan(sc), stage.newest_script(sc.video)
    light, dark, vivid = colours(guides.fitted(guides.find(sc.video, sc.sid)))
    starts, lines, last = [*(sc.frame(lid) for lid in sc.lines), sc.frames], [], None
    for lid, a, b in zip(sc.lines, starts, starts[1:]):
        frames = [view.frame(plan, f, text=False, k=0.5) for f in sorted({a, (a + b) // 2, b - 1, *(m for m in plan.moments() if a < m < b)})]
        card = cards.make(script.lines[lid], light, light).image
        low, high, drawn = seen(frames)
        (_, (x, y), last), *others = spots(card, low, high, crowd(plan, a, b - 1) + drawn, (light, dark), last) or [(0.0, (W / 2, 420.0), light)]      # with none, its line says so when it is drawn
        under = np.asarray(letters_mask(card, *cards.corner(card, x, y))) > 0
        accent = next((c for c in vivid(last) if read(c, low[under].min(), high[under].max()) >= CONTRAST), last)
        lines.append({"text": lid, "x": x, "y": y, "ink": last, **({"accent": accent} if "{" in script.lines[lid].text else {})})
        lines += [f"# {lid} يُقرأ أيضًا: " + "؛ ".join(f"x {x:g}، y {y:g}، {ink}" for _, (x, y), ink in others)] if others else []
    with sc.script.open("a", encoding="utf-8") as f:
        f.write("".join((d if isinstance(d, str) else json.dumps(d)) + "\n" for d in lines))


def seen(frames: list[Image.Image]) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Of pictures half as large as the frame: how dark and how bright each point of it gets, and how much detail lies about it."""
    lit, whole = [bright(im) for im in frames], lambda half: half.repeat(2, 0).repeat(2, 1)
    return whole(np.min(lit, 0)), whole(np.max(lit, 0)), whole(np.mean([detail(im) for im in frames], 0))


def spots(card: Image.Image, low: np.ndarray, high: np.ndarray, busy: np.ndarray, inks: tuple, last: str | None = None, spare: float = 0.5) -> list[tuple[float, tuple, str]]:
    """Where a card is read in one of these colours, three places at most, the best first: what speaks against each, its middle and its colour. last:
    the colour of the line before it, which it keeps where it can. spare: of contrast, over the least."""
    found = []
    for ink in inks:
        cost = lambda x, y: against(busy, card, x, y) - 0.1 * (ink == last)
        found += [(float(cost(x, y)[0, 0]), (x, y), ink) for x, y in cards.places(card, read(ink, low, high) < CONTRAST + spare, cost)]
    found.sort()
    return [p for i, p in enumerate(found) if not any(abs(p[1][0] - q[1][0]) < card.width and abs(p[1][1] - q[1][1]) < card.height for q in found[:i])][:3]


def readable(sc: stage.Scene) -> dict[str, list[int]]:
    """How high in a scene's image each of its lines would be read, in px from its top."""
    from lib import guides
    whole, script = guides.fitted(guides.find(sc.video, sc.sid)), stage.newest_script(sc.video)
    light, dark, _ = colours(whole)
    low, high, busy = seen([whole.reduce(2)])
    return {lid: [round(y) for _, (_, y), _ in spots(cards.make(script.lines[lid], light, light).image, low, high, busy, (light, dark), spare=0)] for lid in sc.lines}


def bright(im: Image.Image) -> np.ndarray:
    """How bright each point of a picture is, 0 to 1, as contrast is measured."""
    return 1.05 / contrasts(im, "#FFFFFF")[0] - 0.05


def read(ink: str, low, high):
    """The contrast of a colour, at its worst, on what goes from so dark to so bright."""
    own = float(bright(Image.new("RGB", (1, 1), ink))[0, 0])
    ratio = lambda a, b: (np.maximum(a, b) + 0.05) / (np.minimum(a, b) + 0.05)
    return np.where((low <= own) & (own <= high), 1.0, np.minimum(ratio(own, low), ratio(own, high)))


def against(busy: np.ndarray, card: Image.Image, x, y) -> np.ndarray:
    """What speaks against a place of a card: how much lies under it and close about it, and then how far it is from the middle."""
    total = np.pad(busy.cumsum(0).cumsum(1), ((1, 0), (1, 0)))
    x, y = np.atleast_1d(x), np.atleast_2d(y)

    def mean(by: int) -> np.ndarray:
        x0, x1, y0, y1 = (np.clip(v, 0, m).astype(int) for v, m in ((x - card.width / 2 - by, W), (x + card.width / 2 + by, W), (y - card.height / 2 - by, H), (y + card.height / 2 + by, H)))
        return (total[y1, x1] - total[y0, x1] - total[y1, x0] + total[y0, x0]) / ((x1 - x0) * (y1 - y0))
    return mean(0) + 0.5 * mean(80) + abs(x - W / 2) / 4000


def detail(im: Image.Image) -> np.ndarray:
    """How much changes about each point of a frame, 0 to 1."""
    a = np.asarray(im.convert("L").filter(ImageFilter.GaussianBlur(2)), np.float32)
    return np.minimum(np.abs(np.gradient(a, axis=0)) + np.abs(np.gradient(a, axis=1)), 12) / 12


def crowd(plan: stage.Plan, a: int, b: int) -> np.ndarray:
    """Where the scene's things stand or pass between two frames."""
    out = Image.new("RGBA", (round(W * K), round(H * K)))
    for f in range(a, b + 1, FPS // 3):
        for e in plan.elements.values():
            if not e.piece.joint and not things.held(plan.scene.video, e.piece.of).place and (m := plan.matrix(e, f)):
                view.put(out, e.at(f)[0], (*(K * v for v in m),), 1, plan.bent(e, f))
    return np.asarray(out.getchannel("A").resize((W, H)), np.float32) / 255


def colours(im: Image.Image):
    """An image's lightest and darkest colour, each light and dark enough for text, and what gives its most vivid ones, made to stand out as one of
    these does."""
    px = np.asarray(im.reduce(8)).reshape(-1, 3).astype(float)
    bright = px[np.argsort(px.min(1) - px.max(1))[:len(px) // 50]]      # its most vivid fiftieth

    def few(px: np.ndarray, n: int) -> list[tuple]:
        small = Image.fromarray(np.uint8(px)[None]).quantize(n, Image.Quantize.MEDIANCUT)
        return [tuple(small.getpalette()[3 * i:3 * i + 3]) for _, i in small.getcolors()]
    held, strong = few(px, 24), few(bright, 6)
    lum = lambda c: 0.2126 * (c[0] / 255) ** 2.2 + 0.7152 * (c[1] / 255) ** 2.2 + 0.0722 * (c[2] / 255) ** 2.2
    mix = lambda c, to, t: tuple(v + (to - v) * t for v in c)
    light = next(c for t in np.arange(0, 1.01, 0.1) if lum(c := mix(max(held, key=lum), 255, t)) >= 0.8)
    dark = next(c for t in np.arange(0, 1.01, 0.1) if lum(c := mix(min(held, key=lum), 0, t)) <= 0.02)

    def vivid(ink: str) -> list[str]:
        up = ink == hexc(light)
        own = light if up else dark
        out = [mix(c, 255 if up else 0, t) for t in np.arange(0, 0.71, 0.1) for c in sorted(strong, key=lambda c: min(c) - max(c))]
        return [hexc(c) for c in out if sum(abs(a - b) for a, b in zip(c, own)) > 120]      # told from the rest of its line
    return hexc(light), hexc(dark), vivid
