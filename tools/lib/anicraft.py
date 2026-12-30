"""A scene's plan carried out in AniCraft."""
from __future__ import annotations

import json
import subprocess
import tempfile
import time
from dataclasses import dataclass, replace
from pathlib import Path

import numpy as np

from lib import bend, rig, svg, turning
from lib.frame import FPS, H, W
from lib.geometry import apply, inverse, mul
from lib.paths import Fail, program
from lib.stage import NEAREST, REST, Element, Plan
from lib.things import Piece

LEAST, MOST = 20, 160      # degrees that one tween of a longer turn takes: AniCraft turns the short way round
TRANSFORM = ("x", "y", "sx", "sy", "rotation")


class Refused(Exception):
    """A step AniCraft refused."""

    def __init__(self, command: str, params: dict, message: str):
        super().__init__(message)
        self.command, self.params, self.message = command, params, message


class AniCraft:
    """One AniCraft session (`anicraft-cli serve`): a request a line in, an answer a line out, the document kept open."""

    def __init__(self, *document: str):
        self.err = tempfile.TemporaryFile("w+", encoding="utf-8")
        self.proc = subprocess.Popen([program("anicraft"), "serve", *document], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=self.err,
                                     text=True, encoding="utf-8", bufsize=1)
        self.steps, self.line, self.docs = [], 0, None      # line: the script's line whose steps run now, 0 when no one line asks for them
        if not self._read().get("ready"):
            raise Fail("anicraft-cli serve did not start")

    def __enter__(self) -> AniCraft:
        return self

    def __exit__(self, *_) -> None:
        self.proc.stdin.close()
        try:
            self.proc.wait(timeout=30)
        except subprocess.TimeoutExpired:
            self.proc.kill()

    def _read(self) -> dict:
        raw = self.proc.stdout.readline()
        if not raw:
            self.err.seek(0)
            raise Fail(f"AniCraft stopped: {self.err.read().strip() or 'no message'}")
        return json.loads(raw)

    def ask(self, command: str, params: dict) -> dict:
        self.proc.stdin.write(json.dumps({"id": len(self.steps), "cmd": command, "params": params}, ensure_ascii=False) + "\n")
        self.proc.stdin.flush()
        return self._read()

    def run(self, command: str, **params) -> dict:
        began, answer = time.time(), self.ask(command, params)
        self.steps.append({"line": self.line, "cmd": command, "params": params, "seconds": round(time.time() - began, 3),
                           **({"result": answer.get("result")} if answer.get("ok") else {"error": answer.get("error")})})
        if not answer.get("ok"):
            raise Refused(command, params, str(answer.get("error")))
        return answer.get("result") or {}

    def takes(self, command: str) -> str:
        if self.docs is None:
            self.docs = {c["id"]: c.get("params", "") for c in self.ask("commands", {}).get("result") or []}
        return self.docs.get(command, "no such command")


def shown(pieces: list[Piece], out: Path) -> dict[str, int]:
    """The pieces of a drawing, each where it lies in it, as AniCraft draws them. Answers with what it did not take in."""
    left, pieces = {}, [q for p in pieces for q in (p, *([replace(p, file=p.still)] if p.still else []))]
    with AniCraft() as a:
        a.run("file.new", width=W, height=H, fps=FPS)
        a.run("doc.set_stage", background="#FFFFFF")
        for n, p in enumerate(pieces):
            if n:
                a.run("layer.new", name=p.name)
            got = a.run("file.import_to_library", path=str(p.file), name=p.name)
            left.update({k: left.get(k, 0) + v for k, v in (got.get("skipped") or {}).items()})
            a.run("library.place", symbol=got["symbol"], x=p.centre[0], y=p.centre[1])
        a.run("file.export_png", path=str(out), frame=0, confirm=True)
    return left


def along(points: list[dict], t: float) -> float:
    """How far a move is, so much of its time after it began, by the points of its easing's curve (ease.info)."""
    a, b = next(((a, b) for a, b in zip(points, points[1:]) if t <= b["x"]), points[-2:])
    x, y = ((a[k], a["out"][i], b["in"][i], b[k]) for i, k in enumerate("xy"))
    at = lambda p, u: (1 - u) ** 3 * p[0] + 3 * (1 - u) ** 2 * u * p[1] + 3 * (1 - u) * u * u * p[2] + u ** 3 * p[3]
    low, high = 0.0, 1.0
    for _ in range(30):
        u = (low + high) / 2
        low, high = (u, high) if at(x, u) < t else (low, u)
    return at(y, low)


def stretch(points: list[dict], a: float, b: float) -> dict:
    """The curve of an easing between two moments of it, as an easing of its own."""
    mix = lambda p, q, u: (p[0] + (q[0] - p[0]) * u, p[1] + (q[1] - p[1]) * u)
    out = []
    for p, q in zip(points, points[1:]):
        curve = [(p["x"], p["y"]), tuple(p["out"]), tuple(q["in"]), (q["x"], q["y"])]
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


@dataclass
class Held:
    """An element on a layer of AniCraft's. One that turns at a tilt is on two: its axis, which has its place, its size and its tilt, with what
    stands still before it; and in that its face, which only turns there as if it faced us. What is on it is laid out so too, and the
    axis tilts it all."""
    e: Element
    axis: bool = False
    layer: int | None = None
    symbol: int | None = None

    @property
    def on(self) -> Element | None:
        """What tilts it: what it is on, or itself."""
        out, up = None, self.e
        while up:
            out, up = up if up.turns else out, up.parent
        return out

    def offset(self, piece: Piece) -> tuple:
        """From the middle of its drawing to what it turns about: a drawing on something tilted has that for its middle."""
        return (0, 0) if self.on else self.e.offset(piece)

    def drawing(self, piece: Piece) -> tuple | None:
        """What a piece's drawing goes through before it comes into the library, as a matrix: as it is placed, seen from the front."""
        e, on = self.e, self.on
        if not on or piece.joint:
            return None
        front = inverse(turning.plane(*(e.tilt(piece) or (0, 1))))
        return tuple(round(v, 6) for v in mul(mul(front, turning.about((0, 0), e.home[2])), mul((-1 if e.flip else 1, 0, 0, 1, 0, 0), (1, 0, 0, 1, *(-v for v in piece.pivot)))))

    def stands(self, s: dict, piece: Piece, rest: bool = False) -> dict:
        """A state as element.set_transform and element.set_alpha take it. rest: before the axis is tilted."""
        e, on = self.e, self.on
        shown = {"alpha": 0 if piece.joint or self.axis and not piece.still else s["alpha"]}
        if not on:
            return {**e.place(s, piece), **shown}
        about = lambda x, s, piece: tuple(v + o for v, o in zip((s["x"], s["y"]), x.offset(piece)))
        at, k, turned = about(e, s, piece), max(abs(e.scale * s["scale"]), 0.001), s["rotation"] - e.home[2]
        if e.turns and not self.axis:      # its axis carries it
            at, k = about(e, e.rest, e.first_piece), e.scale
        if on is not e:      # laid out as from the front, about the axis of what it is on
            mid = about(on, on.rest, on.first_piece)
            at = tuple(m + v for m, v in zip(mid, apply(inverse(turning.plane(*(on.tilt(on.first_piece) or (0, 1)))), tuple(v - m for v, m in zip(at, mid)))))
        way, ratio = (e.tilt(piece) or (0, 1)) if self.axis and on is e and not rest else (0, 1)
        return {"x": round(at[0], 3), "y": round(at[1], 3), "sx": round(k, 5), "sy": round(k * ratio, 5), "rotation": round(way if self.axis else turned, 3), **shown}


class Builder:
    """Every step of a plan. A step AniCraft refuses ends its line or its element alone, so that one build shows every fault."""

    def __init__(self, plan: Plan, ani: AniCraft):
        self.p, self.a, self.s = plan, ani, plan.scene
        self.top = self.cam = None      # the layer made last, and the camera's
        self.refused: list[tuple[int, Refused]] = []
        self.lost: set[str] = set()      # elements a refused step left half made
        self.names: dict[str, dict] = {}
        self.held: dict[str, list[Held]] = {}
        self.library: dict[tuple | str, int] = {}
        self.eases: dict[str, list] = {}
        self.poses = self.s.dir / "tmp" / "poses"      # of what bends, a file each until they are in the library
        self.poses.mkdir(parents=True, exist_ok=True)

    def guard(self, line: int, name: str | None, step, *args) -> None:
        if name in self.lost:
            return
        self.a.line = line
        try:
            step(*args)
        except Refused as e:
            self.refused.append((line, e))
            if name:
                self.lost.add(name)
        finally:
            self.a.line = 0

    def build(self) -> None:
        p, a = self.p, self.a
        a.run("file.new", width=W, height=H, fps=FPS)
        a.run("timeline.insert_frame", frame=self.s.frames - 1)      # every layer made after this one is as long as the scene
        # a joint has a layer only where something lies on it, and goes with it
        els = [e for e in p.elements.values() if not e.piece.joint or any(not x.piece.joint for x in p.followed([e]))]
        for e in els:
            self.held[e.name] = [Held(e), *([Held(e, True)] if e.turns else [])]
            self.guard(0, e.name, self.put, e)
        for e in sorted(els, key=self.under):
            self.guard(0, e.name, self.follow, e)
        for t in p.texts:
            self.guard(t["n"], t["id"], self.text, t)
        if p.camera_moves or p.camera_first != REST or "@camera" in json.dumps([d for *_, d in p.commands]):
            self.guard(0, "camera", self.film)
        for n, early, d in p.commands:
            if early:
                self.guard(n, None, self.command, d)
        for e in sorted(els, key=self.under, reverse=True):      # a part before what it is in, which has not moved yet
            for h in self.held[e.name]:
                self.guard(0, e.name, self.settle, h)
                self.animate(h)
        was = p.camera_first
        for n, f0, f1, start, end, ease in p.camera_moves:
            self.guard(n, "camera", self.shoot, f0, f1, start or was, end, ease, bool(start))
            was = end
        for n, early, d in p.commands:
            if not early:
                self.guard(n, None, self.command, d)

    def under(self, e: Element) -> int:
        """How many it is in, one through another."""
        return 1 + self.under(e.parent) if e.parent else 0

    # ---------- elements ----------

    def layer(self, name: str) -> int:
        if self.top is not None:
            self.a.run("layer.select", layer=self.top)
        self.top = self.a.run("layer.new", name=name)["layer"]
        return self.top

    def key(self, layer: int, frame: int) -> None:
        self.a.run("timeline.goto", frame=frame)
        self.a.run("timeline.insert_keyframe", layer=layer, frame=frame)
        self.a.run("layer.select", layer=layer, select=True)

    def symbol(self, piece: Piece, bent: tuple = (), through: tuple | None = None) -> int:
        """What a piece shows, as its joints stand, in AniCraft's library, once for all its copies. through: Held.drawing."""
        if (key := "joint" if piece.joint else (piece.file, bent, through)) not in self.library:
            file, name = piece.file, piece.name
            if piece.joint:
                file, name = self.poses / "joint.svg", "joint"      # AniCraft carries by something that is there, though it is not seen
                file.write_text(f'<svg xmlns="{svg.NS}" viewBox="-5 -5 10 10" width="10" height="10"><path d="M-5 -5 L5 -5 L5 5 L-5 5 Z"/></svg>', encoding="utf-8")
            elif bent or through:
                data = bend.of(file, file.stat().st_mtime).posed(dict(bent))[0] if bent else file.read_bytes()
                file, name = self.poses / f"{len(self.library)}.svg", f"{name} {len(self.library)}"
                file.write_bytes(rig.moved(data, through, True) if through else data)
            self.library[key] = self.a.run("file.import_to_library", path=str(file), name=name)["symbol"]
        return self.library[key]

    def eased(self, ease, t: float) -> float:
        """How far a move with this easing is, as AniCraft has it."""
        return along(self.curve(ease), t) if ease else t

    def curve(self, ease) -> list[dict]:
        """The points of an easing's curve."""
        if (key := json.dumps(ease)) not in self.eases:
            self.a.run("ease.save", name="asked", easing=ease, replace=True)
            self.eases[key] = self.a.run("ease.info", saved="asked")["points"]
            self.a.run("ease.delete", name="asked")
        return self.eases[key]

    def legs(self, f0: int, f1: int, turn: float, ease) -> list[tuple]:
        """The tweens that a move is made of: the frames each goes between, how far the move is at both, and its easing. A turn of half way
        round or more takes several, as few as go the way it goes."""
        if abs(turn) < 180:
            return [(f0, f1, 0.0, 1.0, ease)]
        last = f1 - f0
        far = np.array([0.0, *(self.eased(ease, i / last) for i in range(1, last)), 1.0])
        since, some = {0: 0}, [0]
        while last not in since:
            i = some.pop(0)
            by = np.abs(far[i + 1:] - far[i]) * abs(turn)
            for j in [*(np.nonzero((by >= LEAST) & (by <= MOST))[0][::-1] + i + 1).tolist(), i + 1]:
                if j not in since:
                    since[j] = i
                    some.append(j)
        ends = [last]
        while ends[0]:
            ends.insert(0, since[ends[0]])
        return [(f0 + i, f0 + j, far[i], far[j], stretch(self.curve(ease), i / last, j / last) if ease and j - i > 1 else None) for i, j in zip(ends, ends[1:])]

    def showing(self, h: Held, start: int) -> int:
        """What an element shows from a frame on, until it leaves or shows another drawing: the drawing, or, while its joints move, a clip of
        its own with the drawing as they stand on every frame."""
        a, e, end = self.a, h.e, min([w[1] for w in h.e.swaps if w[1] > start] + [h.e.end or self.s.frames])
        piece = e.at(start)[0]
        if h.axis:
            return self.symbol(*((replace(piece, file=piece.still), (), h.drawing(piece)) if piece.still else (replace(piece, joint=True),)))
        poses = [self.p.bent(e, f, self.eased) for f in range(start, end)]
        if not any(poses):
            return self.symbol(piece, (), h.drawing(piece))
        shown = [self.symbol(piece, bent, h.drawing(piece)) for bent in poses]
        a.run("timeline.goto", frame=0)
        scratch = a.run("layer.new", name="scratch")["layer"]
        a.run("library.place", symbol=shown[0], x=0, y=0)
        clip = a.run("modify.convert_to_symbol", name=f"{e.name} from {start}", kind="movie_clip")["symbol"]
        inner = a.run("symbol.edit", symbol=clip)["layer"]
        a.run("layer.select", layer=inner, select=True)
        a.run("element.set_transform", x=0, y=0)      # the drawing's middle at the clip's own
        if len(shown) > 1:
            a.run("timeline.insert_frame", frame=len(shown) - 1)
        for f, (was, now) in enumerate(zip(shown, shown[1:]), 1):
            if now != was:
                self.key(inner, f)
                a.run("element.swap_symbol", symbol=now)
        a.run("symbol.exit", all=True)
        a.run("layer.delete", layer=scratch)
        return clip

    def put(self, e: Element) -> None:
        """The element on a layer of its own, or two, from the frame it enters, where it was placed."""
        for h in self.held[e.name]:
            a, at = self.a, h.stands(e.rest, e.first_piece, True)
            h.symbol = self.showing(h, e.start)
            h.layer = self.layer(f"{e.name} axis" if h.axis else e.name)
            if e.start:
                a.run("timeline.insert_blank_keyframe", layer=h.layer, frame=e.start)
            a.run("timeline.goto", frame=e.start)
            a.run("layer.select", layer=h.layer)
            a.run("library.place", symbol=h.symbol, x=at["x"], y=at["y"])
            if (at["sx"], at["sy"], at["rotation"]) != (1, 1, 0):
                a.run("element.set_transform", **{k: at[k] for k in TRANSFORM})
            self.pivot(h, e.rest, e.first_piece)
            if not at["alpha"]:
                a.run("element.set_alpha", alpha=0)
            elif "filters" in e.extra:
                a.run("symbol.set_kind", kind="movie_clip")      # a graphic symbol takes none
                a.run("element.set_filters", filters=e.extra["filters"])
            if e.depth:
                a.run("layer.set_depth", layer=h.layer, depth=e.depth)

    def pivot(self, h: Held, s: dict, piece: Piece, always: bool = False) -> None:
        """The point it turns and grows about, where that stands in this state."""
        x, y = h.offset(piece)
        if always or x or y:
            self.a.run("modify.transformation_point", x=round(s["x"] + x, 3), y=round(s["y"] + y, 3))

    def follow(self, e: Element) -> None:
        """An element after what it is in, and its face after its axis."""
        chain = [h.layer for h in self.held[e.name]] + ([self.held[e.parent.name][0].layer] if e.parent else [])
        if len(chain) > 1:
            self.a.run("timeline.goto", frame=e.start)      # its parent shows and has not moved yet, so its keys stay its own
        for layer, parent in [*zip(chain, chain[1:])][::-1]:
            self.a.run("layer.set_parent", parent=parent, layer=layer)

    def settle(self, h: Held) -> None:
        """How it stands until its first move, and the frame it leaves."""
        e = h.e
        if h.stands(e.first, e.first_piece) != h.stands(e.rest, e.first_piece, True):
            self.a.run("timeline.goto", frame=e.start)
            self.a.run("layer.select", layer=h.layer, select=True)
            self.set(h.stands(e.first, e.first_piece), h.stands(e.rest, e.first_piece, True))
        if e.end is not None and e.end < self.s.frames:
            self.a.run("timeline.insert_blank_keyframe", layer=h.layer, frame=e.end)

    def set(self, now: dict, was: dict) -> None:
        if any(now[k] != was[k] for k in TRANSFORM):
            self.a.run("element.set_transform", **{k: now[k] for k in TRANSFORM})
        if now["alpha"] != was["alpha"]:
            self.a.run("element.set_alpha", alpha=now["alpha"])

    def animate(self, h: Held) -> None:
        """Its moves and swaps in the order of their time."""
        was, piece = h.e.first, h.e.first_piece
        for _, _, (n, *step) in h.e.steps():
            if len(step) == 3:
                self.guard(n, h.e.name, self.swap, h, *step, was, piece)
                piece, was = step[1:]
            else:
                self.guard(n, h.e.name, self.move, h, piece, *step, was)
                was = step[3]

    def move(self, h: Held, piece: Piece, f0: int, f1: int, start: dict, end: dict, ease, was: dict) -> None:
        was, last = h.stands(was, piece), h.stands(end, piece)
        if h.e.turns and was == h.stands(start, piece) == last:      # the other of its two layers goes
            return
        for g0, g1, a, b, part in self.legs(f0, f1, end["rotation"] - start["rotation"], ease):
            for g, t in ((g0, a), (g1, b)):
                now = last if t == 1 else h.stands({k: start[k] + (end[k] - start[k]) * t for k in start}, piece)
                self.key(h.layer, g)
                self.set(now, was)
                was = now
            self.a.run("timeline.create_tween", layer=h.layer, frame=g0, **({"easing": part} if part else {}))

    def swap(self, h: Held, frame: int, piece: Piece, state: dict, was: dict, before: Piece) -> None:
        symbol = self.showing(h, frame)
        self.key(h.layer, frame)
        self.a.run("element.swap_symbol", symbol=symbol)
        self.set(h.stands(state, piece), h.stands(was, before))
        if h.offset(piece) != h.offset(before):
            self.pivot(h, state, piece, True)

    # ---------- texts and the camera ----------

    def text(self, t: dict) -> None:
        a, items = self.a, []
        t["layer"] = self.layer(t["id"])
        for i in range(0, len(t["steps"]), 64):      # file.drop takes 64 files at most
            items += a.run("file.drop", paths=[str(p) for p in t["steps"][i:i + 64]], to="library")["items"]
        for i, it in enumerate(items):
            f = t["start"] + i * t["each"]
            a.run("timeline.insert_blank_keyframe", layer=t["layer"], frame=f)
            a.run("timeline.goto", frame=f)
            a.run("layer.select", layer=t["layer"])
            a.run("library.place", bitmap=it["bitmap"], x=t["x"], y=t["y"])
        if t["end"] < self.s.frames:
            a.run("timeline.insert_blank_keyframe", layer=t["layer"], frame=t["end"])
        if any(e.depth < 0 for e in self.p.elements.values()):
            a.run("layer.set_depth", layer=t["layer"], depth=NEAREST)      # AniCraft draws by depth what is fixed to the screen too

    def film(self) -> None:
        """The camera's layer, its first state, and the texts fixed to the screen."""
        self.a.run("layer.select", layer=self.top)
        self.cam = self.a.run("camera.add")["layer"]
        if self.p.camera_first != REST:
            self.a.run("camera.set", frame=0, **self.p.camera_first)
        for t in self.p.texts:
            if "layer" in t:
                self.a.run("layer.set_attached", layer=t["layer"], attached=True)

    def shoot(self, f0: int, f1: int, start: dict, end: dict, ease, elsewhere: bool) -> None:
        """elsewhere: that it starts where the move before did not end."""
        for g0, g1, a, b, part in self.legs(f0, f1, end["rotation"] - start["rotation"], ease):
            self.a.run("timeline.insert_keyframe", layer=self.cam, frame=g0)
            if elsewhere and not a:
                self.a.run("camera.set", frame=g0, **start)
            self.a.run("timeline.insert_keyframe", layer=self.cam, frame=g1)
            self.a.run("camera.set", frame=g1, **(end if b == 1 else {k: start[k] + (end[k] - start[k]) * b for k in start}))
            self.a.run("timeline.create_tween", layer=self.cam, frame=g0, **({"easing": part} if part else {}))

    # ---------- the script's own commands ----------

    def command(self, d: dict) -> None:
        got = self.a.run(d["cmd"], **self.named(d.get("params") or {}))
        if d.get("as"):
            self.names[d["as"]] = got

    def named(self, v):
        """Parameters with every "@name" as the layer or symbol it stands for."""
        if isinstance(v, dict):
            return {k: self.named(x) for k, x in v.items()}
        if isinstance(v, list):
            return [self.named(x) for x in v]
        if not isinstance(v, str) or not v.startswith("@"):
            return v
        name, _, what = v[1:].partition("#")
        if name == "camera":
            return self.cam
        if name in self.p.elements:
            return getattr(self.held[name][0], "symbol" if what == "symbol" else "layer")
        if t := next((t for t in self.p.texts if t["id"] == name), None):
            return t.get("layer")
        got = self.names.get(name, {})
        return got.get(what) if what else next((got[k] for k in ("layer", "symbol", "bitmap") if k in got), None)
