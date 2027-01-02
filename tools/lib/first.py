"""The first script of a scene, from its rows of «العناصر» and «الحركة», its image and its voice: its place, its things as they stand in the image,
what each does with its line, and its lines of text. The executor's work goes on from it."""
from __future__ import annotations

import json
import math
import os
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image

from lib import placed, shapes, stage, things, view
from lib.frame import FPS, H, W
from lib.script import COLOUR, Act, Scenes, scenes_of

K = 0.25      # of a frame's size, to tell which of two things stands before the other


def begin(video: Path, sids: list[str]) -> dict[str, list[str]]:
    """Writes the script of each of these scenes that has none and has its image, and answers with what of each is not surely found in its image."""
    from lib import guides
    new = [sc for sc in stage.scenes(video, sids) if not sc.script.is_file() and guides.find(video, sc.sid)]
    if not new or not scenes_of(video).images:
        return {}
    things.side_by_side(video, [n.partition(".")[0] for sc in new for n in placed.of_scene(video, sc.sid)])
    runs: list[list[str]] = []
    for sc in new:      # in one place, each may go on from the one before it
        if runs and sc.before and sc.before.sid == runs[-1][-1] and placed.place(video, sc.sid) == placed.place(video, runs[-1][-1]):
            runs[-1].append(sc.sid)
        else:
            runs.append([sc.sid])
    with ProcessPoolExecutor(min(len(runs), os.cpu_count() or 1)) as pool:
        list(pool.map(begun, [video] * len(runs), runs))
    return {sc.sid: [n for n in stage.used(sc) if n in placed.sought(video, sc.sid)[1]] for sc in new}


def begun(video: Path, sids: list[str]) -> None:
    table = scenes_of(video)
    for sc in (stage.Scene(video, sid) for sid in sids):
        sc.dir.mkdir(parents=True, exist_ok=True)
        lines = [*moving(sc, table, standing(sc, table)), *({"text": lid} for lid in sc.lines)]
        sc.script.write_text("".join(json.dumps(d, ensure_ascii=False) + "\n" for d in lines), encoding="utf-8")
        stage.ended.cache_clear()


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
