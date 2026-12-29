"""A scene's plan carried out in AniCraft."""
from __future__ import annotations

import json
import subprocess
import tempfile
import time
from pathlib import Path

from lib import bend, svg
from lib.frame import FPS, H, W
from lib.paths import Fail, program
from lib.stage import NEAREST, REST, Element, Plan
from lib.things import Piece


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
    left: dict[str, int] = {}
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


class Builder:
    """Every step of a plan. A step AniCraft refuses ends its line or its element alone, so that one build shows every fault."""

    def __init__(self, plan: Plan, ani: AniCraft):
        self.p, self.a, self.s = plan, ani, plan.scene
        self.top = self.cam = None      # the layer made last, and the camera's
        self.refused: list[tuple[int, Refused]] = []
        self.lost: set[str] = set()      # elements a refused step left half made
        self.names: dict[str, dict] = {}
        self.library: dict[tuple, int] = {}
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
            self.guard(0, e.name, self.put, e)
        for e in sorted((e for e in els if e.parent), key=self.under):
            self.guard(0, e.name, self.follow, e)
        for t in p.texts:
            self.guard(t["n"], t["id"], self.text, t)
        if p.camera_moves or p.camera_first != REST or "@camera" in json.dumps([d for *_, d in p.commands]):
            self.guard(0, "camera", self.film)
        for n, early, d in p.commands:
            if early:
                self.guard(n, None, self.command, d)
        for e in sorted(els, key=self.under, reverse=True):      # a part before what it is in, which has not moved yet
            self.guard(0, e.name, self.settle, e)
            self.animate(e)
        for n, *shot in p.camera_moves:
            self.guard(n, "camera", self.shoot, *shot)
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

    def symbol(self, piece: Piece, bent: tuple = ()) -> int:
        """What a piece shows, as its joints stand, in AniCraft's library, once for all its copies."""
        if (piece.file, bent) not in self.library:
            file, name = piece.file, piece.name
            if piece.joint:
                file, name = self.poses / "joint.svg", "joint"      # AniCraft carries by something that is there: put() hides it
                file.write_text(f'<svg xmlns="{svg.NS}" viewBox="-5 -5 10 10" width="10" height="10"><path d="M-5 -5 L5 -5 L5 5 L-5 5 Z"/></svg>', encoding="utf-8")
            elif bent:
                file, name = self.poses / f"{len(self.library)}.svg", f"{name} {len(self.library)}"
                file.write_bytes(bend.of(piece.file, piece.file.stat().st_mtime).posed(dict(bent))[0])
            self.library[piece.file, bent] = self.a.run("file.import_to_library", path=str(file), name=name)["symbol"]
        return self.library[piece.file, bent]

    def eased(self, ease, t: float) -> float:
        """How far a move with this easing is, as AniCraft has it."""
        if not ease:
            return t
        if (key := json.dumps(ease)) not in self.eases:
            self.a.run("ease.save", name="asked", easing=ease, replace=True)
            self.eases[key] = self.a.run("ease.info", saved="asked")["points"]
            self.a.run("ease.delete", name="asked")
        return along(self.eases[key], t)

    def showing(self, e: Element, start: int) -> int:
        """What an element shows from a frame on, until it leaves or shows another drawing: the drawing, or, while its joints move, a clip of
        its own with the drawing as they stand on every frame."""
        a, end = self.a, min([w[1] for w in e.swaps if w[1] > start] + [e.end or self.s.frames])
        piece = e.at(start)[0]
        poses = [self.p.bent(e, f, self.eased) for f in range(start, end)]
        if not any(poses):
            return self.symbol(piece)
        shown = [self.symbol(piece, bent) for bent in poses]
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
        """The element on a layer of its own, from the frame it enters, where it was placed."""
        a, at = self.a, e.place(e.rest, e.first_piece)
        e.symbol = self.showing(e, e.start)
        e.layer = self.layer(e.name)
        if e.start:
            a.run("timeline.insert_blank_keyframe", layer=e.layer, frame=e.start)
        a.run("timeline.goto", frame=e.start)
        a.run("layer.select", layer=e.layer)
        a.run("library.place", symbol=e.symbol, x=at["x"], y=at["y"])
        if (at["sx"], at["sy"], at["rotation"]) != (1, 1, 0):
            a.run("element.set_transform", **at)
        self.pivot(e, e.rest, e.first_piece)
        if e.piece.joint:
            a.run("element.set_alpha", alpha=0)
        elif "filters" in e.extra:
            a.run("symbol.set_kind", kind="movie_clip")      # a graphic symbol takes none
            a.run("element.set_filters", filters=e.extra["filters"])
        if e.depth:
            a.run("layer.set_depth", layer=e.layer, depth=e.depth)

    def pivot(self, e: Element, s: dict, piece: Piece, always: bool = False) -> None:
        """The point it turns and grows about, where that stands in this state."""
        x, y = e.offset(piece)
        if always or x or y:
            self.a.run("modify.transformation_point", x=round(s["x"] + x, 3), y=round(s["y"] + y, 3))

    def follow(self, e: Element) -> None:
        self.a.run("timeline.goto", frame=e.start)      # its parent shows and has not moved yet, so its keys stay its own
        self.a.run("layer.set_parent", parent=e.parent.layer, layer=e.layer)

    def settle(self, e: Element) -> None:
        """How it stands until its first move, and the frame it leaves."""
        if e.first != e.rest:
            self.a.run("timeline.goto", frame=e.start)
            self.a.run("layer.select", layer=e.layer, select=True)
            self.set(e, e.first_piece, e.first, e.rest)
        if e.end is not None and e.end < self.s.frames:
            self.a.run("timeline.insert_blank_keyframe", layer=e.layer, frame=e.end)

    def set(self, e: Element, piece: Piece, state: dict, was: dict) -> None:
        if any(state[k] != was[k] for k in ("x", "y", "scale", "rotation")):
            self.a.run("element.set_transform", **e.place(state, piece))
        if state["alpha"] != was["alpha"]:
            self.a.run("element.set_alpha", alpha=state["alpha"])

    def animate(self, e: Element) -> None:
        """Its moves and swaps in the order of their time."""
        was, piece = e.first, e.first_piece
        for _, _, (n, *step) in e.steps():
            if len(step) == 3:
                self.guard(n, e.name, self.swap, e, *step, was, piece)
                piece, was = step[1:]
            else:
                self.guard(n, e.name, self.move, e, piece, *step, was)
                was = step[3]

    def move(self, e: Element, piece: Piece, f0: int, f1: int, start: dict, end: dict, ease, was: dict) -> None:
        self.key(e.layer, f0)
        self.set(e, piece, start, was)
        self.key(e.layer, f1)
        self.set(e, piece, end, start)
        self.a.run("timeline.create_tween", layer=e.layer, frame=f0, **({"easing": ease} if ease else {}))

    def swap(self, e: Element, frame: int, piece: Piece, state: dict, was: dict, before: Piece) -> None:
        symbol = self.showing(e, frame)
        self.key(e.layer, frame)
        self.a.run("element.swap_symbol", symbol=symbol)
        if e.place(state, piece) != e.place(was, before):
            self.a.run("element.set_transform", **e.place(state, piece))
        if e.offset(piece) != e.offset(before):
            self.pivot(e, state, piece, True)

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

    def shoot(self, f0: int, f1: int, start: dict | None, end: dict, ease) -> None:
        self.a.run("timeline.insert_keyframe", layer=self.cam, frame=f0)
        if start:
            self.a.run("camera.set", frame=f0, **start)
        self.a.run("timeline.insert_keyframe", layer=self.cam, frame=f1)
        self.a.run("camera.set", frame=f1, **end)
        self.a.run("timeline.create_tween", layer=self.cam, frame=f0, **({"easing": ease} if ease else {}))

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
        if e := self.p.elements.get(name):
            return e.symbol if what == "symbol" else e.layer
        if t := next((t for t in self.p.texts if t["id"] == name), None):
            return t.get("layer")
        got = self.names.get(name, {})
        return got.get(what) if what else next((got[k] for k in ("layer", "symbol", "bitmap") if k in got), None)
