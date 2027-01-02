"""A scene as its script says it, worked out whole before AniCraft starts (tools/board.py --help and tools/scene.py --help give the script's lines)."""
from __future__ import annotations

import contextlib
import functools
import hashlib
import json
import math
import re
from collections import Counter
from pathlib import Path

from lib import cards, craft, easing, paths, placed, things, turning
from lib.frame import FPS, TYPED_S, H, W, unsafe
from lib.geometry import apply, inverse, mul
from lib.guides import pictures
from lib.script import COLOUR, DRAWING, TIME, Script, field
from lib.shapes import PAST
from lib.things import Held, Piece, held

KEYS = {"continue": {"drop"}, "sound": {"at"}, "cmd": {"params", "as"},
        "add": {"as", "x", "y", "scale", "size", "flip", "at", "each", "until", "rotation", "alpha", "depth", "on", "behind", "filters", "without", *COLOUR},
        "move": {"at", "each", "for", "from", "to", "by", "comes", "ease"}, "swap": {"to", "at", "each", "x", "y", "size"}, "remove": {"at", "each"},
        "text": {"x", "y", "ink", "accent", "at", "until", "align", "type"}}
PROPS, CAMERA = ("x", "y", "scale", "rotation", "alpha", *COLOUR), ("x", "y", "zoom", "rotation")
BENDS, LOOKS = PROPS[:4], PROPS[4:]      # what a joint takes, which shows nothing by itself; and how a thing looks, which its layer has alone
REST = {"x": W / 2, "y": H / 2, "zoom": 100.0, "rotation": 0.0}
FOCAL = 1000      # px: how far AniCraft's camera stands from the stage at 100% (its crates/doc, camera.rs)
NEAREST, DEEPEST = -500, 10000      # px behind the stage: the depths AniCraft takes
SWAPPING = "it moves then, and AniCraft holds a tween still when its drawing changes: swap where one of its moves ends and the next starts"


class Bad(Exception):
    """A line the scene cannot be built from."""


class Undrawn(Bad):
    """What moves by itself in a thing, by the name its row gives it, before the thing is drawn: its line waits until then."""


JOINT = "it is where a drawing bends, and nothing that is seen by itself: a joint only moves"


# ---------- what a scene is given ----------

@functools.cache
def timings(video: Path) -> dict:
    file = video / "voice" / "timings.json"
    said = json.loads(file.read_text(encoding="utf-8")) if file.is_file() else {}
    if not said.get("scenes"):
        raise paths.Fail(f"no scenes in {file}: python3 tools/script_check.py {video} --scenes")
    return said


class Scene:
    """A scene's folder, and its time in the voice."""

    def __init__(self, video: Path, sid: str):
        t = timings(video)
        self.video, self.sid, self.dir, self.order = video, sid, video / "scenes" / sid, list(t["scenes"])
        if sid not in self.order:
            raise paths.Fail(f"no {sid} in the voice's scenes: {', '.join(self.order)}")
        me = t["scenes"][sid]
        self.start, self.frames, self.length, self.lines = me["start"], me["frames"], me["frames"] / FPS, me["lines"]
        self.voice = {k: (v["start"] - self.start, v["end"] - self.start) for k, v in t["lines"].items()}      # every line of the reel, in this scene's seconds
        self.script, self.document, self.built = self.dir / "scene.jsonl", self.dir / "scene.anicraft", self.dir / "built.json"

    @property
    def before(self) -> Scene | None:
        i = self.order.index(self.sid)
        return Scene(self.video, self.order[i - 1]) if i else None

    def frame(self, value, what: str = "at") -> int:
        """A time of the script as a frame of the scene."""
        if isinstance(value, str) and (m := TIME.fullmatch(value.strip())):
            if m.group(1) not in self.voice:
                raise Bad(f'"{what}": no line {m.group(1)} in the voice')
            value = self.voice[m.group(1)][1 if m.group(2) else 0] + float(m.group(3) or 0)
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise Bad(f'"{what}" is seconds or a line of the voice ("L01-02", "L01-02.end", "L01-02+0.3"), not {value!r}')
        f = round(value * FPS)
        if not -1 <= f <= self.frames + 1:
            raise Bad(f'"{what}" is {value:.2f} s; the scene runs from 0 to {self.length:.2f} s')
        return min(max(f, 0), self.frames)

    # ---------- whether what is on disk is this scene as it is written now ----------

    def changed(self) -> list[str]:
        """What the scene was built from that says something else now."""
        was, script = json.loads(self.built.read_text(encoding="utf-8")) if self.built.is_file() else {}, newest_script(self.video)

        def now(name: str) -> str:
            if name in script.lines:
                return written(script.lines[name])
            try:
                return short(ended(self.video, name)) if name in self.order else digest(self.video / name)
            except (Bad, OSError):
                return ""
        return [name for name, said in was.items() if now(name) != said]

    def unbuilt(self) -> str:
        """Why the scene is to be built first, or nothing."""
        if not self.document.is_file():
            return f"{self.sid} is not built yet"
        if old := self.changed():
            return f"{self.sid}: build it again; since it was built these changed: {', '.join(old[:4])}{' …' if len(old) > 4 else ''}"
        report = self.dir / "qa" / "report.txt"
        return "" if report.is_file() and report.read_text(encoding="utf-8").startswith("ok") else f"{self.sid}: its last build did not pass: {report}"

    def drawn(self) -> list[Path]:
        """Its full-size frames, or none when one is missing or older than its last build."""
        from lib.media import frames_in
        files = frames_in(self.dir / "frames")
        return files if len(files) == self.frames and min(f.stat().st_mtime for f in files) >= self.document.stat().st_mtime else []


def digest(file: Path) -> str:
    """What a file says, short."""
    return hashlib.sha256(file.read_bytes()).hexdigest()[:16]


def short(said: dict) -> str:
    return hashlib.sha256(json.dumps(said, sort_keys=True).encode()).hexdigest()[:16]


def written(line) -> str:
    """What a line of the reel's script says on the screen, short."""
    return hashlib.sha256(f"{line.token} {line.text}".encode()).hexdigest()[:16]


@functools.cache
def newest_script(video: Path) -> Script:
    return Script(paths.newest(video / "script", "script"))


def scenes(video: Path, asked: list[str]) -> list[Scene]:
    """These scenes, or all of them, in the reel's order."""
    order = list(timings(video)["scenes"])
    return [Scene(video, sid) for sid in sorted(dict.fromkeys(asked), key=lambda s: order.index(s) if s in order else -1) or order]


def lines_of(scene: Scene) -> tuple[list[tuple[int, str, dict]], list[tuple[int, str]]]:
    """The lines of a scene's script, each with its number and what it does; and those that cannot be read, with why."""
    out, bad = [], []
    for n, raw in enumerate(scene.script.read_text(encoding="utf-8").splitlines(), 1):
        if not raw.strip() or raw.lstrip().startswith("#"):
            continue
        try:
            d = json.loads(raw)
        except json.JSONDecodeError as e:
            bad.append((n, f"not JSON: {e}"))
            continue
        kinds = [k for k in KEYS if isinstance(d, dict) and k in d]
        if len(kinds) != 1:
            bad.append((n, f"one of {', '.join(KEYS)} names what the line does"))
        elif unknown := set(d) - KEYS[kinds[0]] - {kinds[0]}:
            bad.append((n, f"{kinds[0]}: no {', '.join(sorted(unknown))}; it takes {', '.join(sorted(KEYS[kinds[0]])) or 'nothing else'}"))
        else:
            out.append((n, kinds[0], d))
    return out, bad


def text_file(scene: Scene) -> Path:
    """Where a scene keeps the places that the tool gives its lines of text (lib/words.py)."""
    return scene.dir / "text.json"


def text_put(scene: Scene) -> dict[str, dict]:
    return json.loads(file.read_text(encoding="utf-8")) if (file := text_file(scene)).is_file() else {}


def told_apart(scene: Scene) -> dict[str, str]:
    """What a scene's script says of its text, of its camera and the depths that it goes among, and of all that stands and moves."""
    out, put = {"text": [], "camera": [], "motion": []}, text_put(scene)
    for _, kind, d in lines_of(scene)[0]:
        many = d[kind] if isinstance(d[kind], dict) else {}      # several moved at once, the camera among them
        if kind == "text" or d[kind] == "camera" or [*many] == ["camera"]:
            out["text" if kind == "text" else "camera"].append({**put.get(d["text"], {}), **d} if kind == "text" else d)
        elif kind != "sound":
            out["camera"] += [[d[kind], d["depth"]]] if "depth" in d else [{**d, kind: many["camera"]}] if "camera" in many else []
            out["motion"].append({**{k: v for k, v in d.items() if k != "depth"}, kind: {k: v for k, v in many.items() if k != "camera"} or d[kind]})
    return {what: json.dumps(said, sort_keys=True) for what, said in out.items()}


def heard(video: Path) -> list[tuple[Scene, float, str]]:
    """Every sound that the scenes' scripts ask for: its scene, its seconds in it, and what is heard."""
    return [(sc, round(sc.frame(d.get("at", 0)) / FPS, 2), str(d["sound"])) for sc in scenes(video, []) if sc.script.is_file() for _, kind, d in lines_of(sc)[0] if kind == "sound"]


def used(scene: Scene) -> list[str]:
    """What a scene's script takes from the reel's images: N01, N02.man, in the order it names them."""
    names = [str(d.get("to") if kind == "swap" else d["add"]) for _, kind, d in lines_of(scene)[0] if kind in ("swap", "add")]
    return list(dict.fromkeys(n for n in names if DRAWING.match(n)))


def as_in_image(scene: Scene) -> list[str]:
    """The things that a line of a scene's script adds as they stand in the scene's image, some of it or all."""
    return list(dict.fromkeys(str(d["add"]) for _, kind, d in lines_of(scene)[0]
                              if kind == "add" and re.fullmatch(rf"{DRAWING.pattern}\.[^.]+", str(d["add"])) and not ({"x", "y"} <= set(d) and {"size", "scale"} & set(d))))


def given(sc: Scene, table, others: set[str] = frozenset()) -> str:
    """What a scene is made from: its change, its lines on its own time with what moves with each, what bends or moves by itself in its things,
    how the one that it continues ended, unless that is one of these others, and its script."""
    script, title = newest_script(sc.video), table.card(sc.sid).partition("\n")[0]
    out = [title, f"التحول: {field(table.card(sc.sid), 'التحول')}", f"{sc.length:.2f} s; its lines, in its seconds, and what moves with each:"]
    for lid in sc.lines:
        out.append(f"{lid} {max(sc.voice[lid][0], 0):.2f}–{min(sc.voice[lid][1], sc.length):.2f}: {script.lines[lid].text}")
        out += [f"  {a.name}, {a.how}: {a.said}" for a in table.moves(sc.sid) if a.line == lid]
    for name in used(sc):
        of, _, part = name.partition(".")
        whole, *inner = things.held(sc.video, of).whole(part)
        if inner:
            out.append(f"in {name}: " + ", ".join(p.part[len(part):].lstrip(".") + (" (a joint)" if p.joint else "" if p.pivot == p.centre and not p.tilt else " (about its axis)") for p in inner))
    if left := as_in_image(sc):
        out.append(f"as it stands in the scene's image: {placed.said(sc.video, sc.sid, left, tuple(used(sc)))}")
    if (before := sc.before) and before.sid not in others and before.script.is_file():
        e = ended(sc.video, before.sid)
        show = lambda s: ", ".join(f"{k} {round(x, 2):g}" for k, x in s.items())
        out += [f"{before.sid} ended so: camera {show(e['camera'])}", *(f"{x['name']}: {show(x['state'])}" for x in e["elements"] if not x["root"])]
    return "\n".join([*out, f"scenes/{sc.sid}/scene.jsonl:", sc.script.read_text(encoding="utf-8").strip()])


def answered(asked: list[Scene], table, room: int) -> tuple[list[str], list[Scene]]:
    """What as many of these scenes are made from as so many bytes hold, one at least, and the scenes that these are."""
    out, told_ = [], []
    for sc in asked:
        said = given(sc, table, {x.sid for x in told_})
        if told_ and (room := room - len(said.encode())) < 0:
            break
        out.append(said)
        told_.append(sc)
    return out, told_


def in_place(video: Path) -> dict[str, str]:
    """What the scenes put in the place of a part of something, N02.head-tense, and that part, N02.man.head."""
    swaps = [(str(d["swap"]), str(d.get("to"))) for sc in scenes(video, []) if sc.script.is_file() for _, kind, d in lines_of(sc)[0] if kind == "swap"]
    return {to: of for of, to in swaps if "." in re.sub(rf"^{DRAWING.pattern}\.", "", of)}


# ---------- what stands on the stage ----------

def turned(v: tuple, degrees: float, k: float = 1.0) -> tuple:
    a = math.radians(degrees)
    return k * (v[0] * math.cos(a) - v[1] * math.sin(a)), k * (v[0] * math.sin(a) + v[1] * math.cos(a))


class Element:
    """One layer of the scene: a place, a thing or a part of one; or a joint, which moves as they do, and bends what it is in. What it is in
    carries it, so its states are said as that one stood when the scene took it in, and AniCraft does the rest."""

    def __init__(self, name: str, piece: Piece, at: tuple, scale: float, flip: bool = False, rotation: float = 0.0, parent: Element | None = None,
                 start: int = 0, root: Element | None = None, **extra):
        self.name, self.piece, self.first_piece, self.scale, self.flip, self.parent, self.root = name, piece, piece, scale, flip, parent, root      # root: what it is a part of
        self.home = (*at, rotation)      # where its middle was placed, and how it was turned
        self.rest = {**self.standing(at, 1.0, rotation), "scale": 1.0, "rotation": rotation, "alpha": 1.0, **dict.fromkeys(COLOUR, 0.0)}
        self.state, self.first, self.unit = dict(self.rest), dict(self.rest), 1.0      # unit: the scale that its moves call 1
        self.moves, self.swaps, self.busy, self.start, self.end, self.gone, self.extra, self.carried_over, self.on = [], [], 0, start, None, False, extra, False, None      # on: what it stands on

    @property
    def depth(self) -> float:
        """How far behind the stage it stands, in px; below 0, before it."""
        return self.extra.get("depth", 0)

    @property
    def turns(self) -> bool:
        """Whether something that it shows turns about its axis."""
        return bool(self.first_piece.tilt or any(w[2].tilt for w in self.swaps))

    def offset(self, piece: Piece | None = None) -> tuple:
        """From its middle to the point it turns about, as it was placed."""
        p = piece or self.piece
        return (p.pivot[0] - p.centre[0]) * self.scale * (-1 if self.flip else 1), (p.pivot[1] - p.centre[1]) * self.scale

    def tilt(self, piece: Piece | None = None) -> tuple | None:
        """How the stage shows the circle that it turns in (lib/turning.py, Circle: way and ratio): on what turns at a tilt, that one's; None
        where it faces us."""
        up = self.parent
        while up:
            if over := up.tilt(up.first_piece):
                return over
            up = up.parent
        if not (own := (piece or self.piece).tilt):
            return None
        return (180 - own[0] if self.flip else own[0]) + self.home[2], own[1]

    def spun(self, v: tuple, rotation: float, k: float = 1.0, piece: Piece | None = None) -> tuple:
        """An offset in it, turned as it stands at this rotation: from how it was placed on, in the circle that it turns in."""
        if not (tilt := self.tilt(piece)):
            return turned(v, rotation, k)
        return apply(turning.about((0, 0), rotation - self.home[2], tilt), turned(v, self.home[2], k))

    def standing(self, middle: tuple, scale: float, rotation: float) -> dict:
        """The x, y of the state in which its middle stands here."""
        o = self.offset()
        t = self.spun(o, rotation, scale)
        return {"x": middle[0] - o[0] + t[0], "y": middle[1] - o[1] + t[1]}

    def place(self, s: dict, piece: Piece | None = None) -> dict:
        """A state as element.set_transform takes it: the element turns and grows about its pivot, and x, y carry it."""
        o, k = self.offset(piece), self.scale * s["scale"]
        t, size = self.spun(o, s["rotation"], s["scale"], piece), max(abs(k), 0.001) * (-1 if k < 0 else 1)      # AniCraft takes no scale of 0
        return {"x": round(s["x"] + o[0] - t[0], 3), "y": round(s["y"] + o[1] - t[1], 3), "sx": round(-size if self.flip else size, 5), "sy": round(size, 5),
                "rotation": round(s["rotation"], 3)}

    def matrix(self, s: dict, piece: Piece | None = None) -> tuple:
        """The same as a matrix, from what it shows, about its middle, to the stage."""
        p = self.place(s, piece)
        (a, b), (c, d) = self.spun((1, 0), p["rotation"], p["sx"], piece), self.spun((0, 1), p["rotation"], p["sy"], piece)
        return a, b, c, d, p["x"], p["y"]

    def at(self, f: float) -> tuple[Piece, dict] | None:
        """What it shows on a frame, and how it stands; None while it is not on the stage."""
        if f < self.start or self.end is not None and f >= self.end:
            return None
        piece, s = self.first_piece, self.first
        for at, _, step in self.steps():
            if f < at:
                break
            if len(step) == 4:
                piece, s = step[2], step[3]
                continue
            _, f0, f1, start, end, ease = step
            t = easing.eased(ease, min((f - f0) / (f1 - f0), 1))
            s = {k: start[k] + (end[k] - start[k]) * t for k in start}
        return piece, s

    def steps(self) -> list[tuple[int, int, tuple]]:
        """Its moves and swaps in the order of their time; of the two on one frame, the swap first."""
        return sorted([(m[1], 1, m) for m in self.moves] + [(w[1], 0, w) for w in self.swaps], key=lambda x: x[:2])

    def leaves(self, f: int) -> None:
        """It is on the stage until this frame."""
        self.end = f if self.end is None else min(self.end, f)
        self.moves = [(n, f0, min(f1, self.end - 1), a, b, ease) for n, f0, f1, a, b, ease in self.moves]

    def kept(self) -> dict:
        """What is kept of it for the scene that continues this one."""
        return {"name": self.name, "of": self.piece.of, "part": self.piece.part, "home": self.home, "scale": self.scale, "flip": self.flip, "unit": self.unit,
                "parent": self.parent and self.parent.name, "root": self.root and self.root.name, "state": self.state, "extra": self.extra, "on": self.on and self.on.name}


def bends(joint: Element) -> Element:
    """What a joint is in, through the joints that carry it."""
    return bends(joint.parent) if joint.parent.piece.joint else joint.parent


def numbers(said, allowed: tuple, what: str) -> dict:
    """The properties that a move names, each a number."""
    if said is None:
        return {}
    if not isinstance(said, dict):
        raise Bad(f'"{what}" is an object of {", ".join(allowed)}')
    for k, v in said.items():
        if k not in allowed:
            raise Bad(f"no {k}; it moves {', '.join(allowed)}")
        if isinstance(v, bool) or not isinstance(v, (int, float)):
            raise Bad(f"{k} is a number, not {v!r}")
    return said


def run(d: dict) -> list[dict]:
    """A move of one line as the moves it is made of. "to" or "by" may be a list of states, taken one after another, and "at", "for" and "ease"
    then a list too, with one for each; where "at" is one time, each starts as the one before it ends. In such a list "by" counts from
    where the line finds the element, so that {} is back there."""
    if not (said := [k for k in ("to", "by") if isinstance(d.get(k), list)]):
        return [d]
    if {"to", "by"} <= set(d):
        raise Bad('states one after another are a list in "to" or in "by", not in both')
    key, states = said[0], d[said[0]]
    if not states:
        raise Bad(f'"{key}" is an empty list')
    own = {k: d[k] for k in ("at", "for", "ease") if isinstance(d.get(k), list)}
    if wrong := [k for k, v in own.items() if len(v) != len(states)]:
        raise Bad(f'"{wrong[0]}" is a list of {len(own[wrong[0]])} for {len(states)} states')
    if any(isinstance(v, bool) or not isinstance(v, (int, float)) or v <= 0 for v in own.get("for", [d.get("for")])):
        raise Bad('"for" is the length of each move in seconds')
    out = []
    for i, state in enumerate(states):
        one = {**{k: v for k, v in d.items() if k != "from" or not i}, **{k: v[i] for k, v in own.items()}, key: state}
        if "at" not in own and i:
            one["after"] = sum(own["for"][:i]) if "for" in own else d["for"] * i      # seconds since the first
        out.append(one)
    return out


@contextlib.contextmanager
def told(i: int, steps: list):
    """What is wrong in a run says in which of its states."""
    try:
        yield
    except Undrawn:
        raise
    except Bad as e:
        raise Bad(f"state {i + 1}: {e}" if len(steps) > 1 else str(e)) from None


def by_and_to(start: dict, d: dict, allowed: tuple, back: bool = False) -> dict:
    """Where a move ends: "to" says it, "by" how far from where it starts. back: that it may say nothing, and be there."""
    to, by, end = numbers(d.get("to"), allowed, "to"), numbers(d.get("by"), allowed, "by"), dict(start)
    if not {*to, *by} and not back or {*to} & {*by}:
        raise Bad('a move says where it ends with "to", how far it goes with "by", and each property in one of them')
    end.update(to)
    for k, v in by.items():
        end[k] = start[k] * v if k in ("scale", "zoom", "alpha") else start[k] + v
    return end


# ---------- the plan ----------

class Plan:
    """The scene's script: every element with its moves, the camera's, the texts and the commands, and every line at fault."""

    def __init__(self, scene: Scene, put: bool = True):
        """put: with the lines of text that the script puts nowhere, where the tool put them; else these are only named, with when each is up."""
        self.scene, self.put, self.unput = scene, text_put(scene) if put else None, []
        self.elements: dict[str, Element] = {}      # from the back to the front
        self.texts, self.commands, self.names, self.continued, self.colours = [], [], {}, None, {}
        self.camera, self.camera_first, self.camera_moves, self.camera_busy = dict(REST), dict(REST), [], 0
        self.later = {}      # while a place or a thing is not drawn, the depth of it and of its parts, by their names: until then it goes whole, with the nearest to the stage
        self.unsure = []      # what its line does not say of things that are not surely found in the scene's image
        self.waiting = []      # what moves or is swapped once it is drawn: its name as its row has it, from which frame to which, and how far its end goes, px
        self.used, self.as_placed = tuple(used(scene)), False      # whether something stands as the scene's image has it
        self.unfit = []      # commands AniCraft would not carry out as they are written: (command, params, why)
        self.lines, self.errors = lines_of(scene)      # errors: (line, what is wrong with it)
        first_move = min((n for n, kind, _ in self.lines if kind in ("move", "swap")), default=0)
        for kinds in (("continue",), ("add",), ("text", "sound"), ("move", "swap", "remove")):
            for n, kind, d in self.lines:
                if kind in kinds:
                    self.attempt(n, kind, d)
        for n, kind, d in self.lines:
            if kind == "cmd":
                self.attempt(n, kind, d, n < first_move)
        self.leave()
        self.errors += self.uncovered()
        self.errors.sort(key=lambda e: e[0])

    def attempt(self, n: int, kind: str, d: dict, *more) -> None:
        what = f"{kind} {', '.join(d[kind]) if isinstance(d[kind], dict) else d[kind]}"
        try:
            getattr(self, "on_" + kind)(n, d, *more)
        except Undrawn:
            pass
        except (Bad, paths.Fail) as e:
            self.errors.append((n, f"{what}: {e}"))
        except (TypeError, ValueError, AttributeError) as e:
            self.errors.append((n, f"{what}: a value of the wrong kind: {e}"))

    def held(self, name: str) -> tuple[Held, str]:
        """An image of the reel by the name of what it holds, and that part of it."""
        of, _, part = name.partition(".")
        if not DRAWING.fullmatch(of):
            raise Bad(f"{name} names nothing of the reel's images: N01 for a place, N02.man for a thing")
        h = held(self.scene.video, of)
        if part not in h.pieces:
            raise Bad(f"{of} holds {', '.join(f'{of}.{p}' if p else of for p in h.pieces)}" + ("" if h.drawn else ", and what moves by itself in them once it is drawn"))
        return h, part

    def targets(self, name: str) -> list[Element]:
        """An element by its name, or all the copies that share it."""
        if name in self.elements:
            return [self.elements[name]]
        return [e for e in self.elements.values() if re.sub(r":\d+", "", e.name) == name]

    def named(self, name, seen: bool = False) -> list[Element]:
        """seen: they are to be something that is seen by itself."""
        if els := self.targets(str(name)):
            if seen and els[0].piece.joint:
                raise Bad(JOINT)
            return els
        if self.undrawn_in(str(name)):
            raise Undrawn(str(name))
        raise Bad(f"nothing on the stage is called {name}: {', '.join(self.elements) or 'nothing is placed'}")

    def undrawn_in(self, name: str) -> list[Element]:
        """The things on the stage whose row names this part of them, while they are not drawn."""
        on, _, part = name.rpartition(".")
        while on and not self.targets(on):
            on, _, more = on.rpartition(".")
            part = f"{more}.{part}"
        return [e for e in self.targets(on) if DRAWING.fullmatch(e.piece.of) and not held(self.scene.video, e.piece.of).drawn
                and f"{e.piece.part}.{part}".lstrip(".") in pictures(self.scene.video)[e.piece.of].inner] if on else []

    def followed(self, els: list[Element]) -> list[Element]:
        """These, and every one that is in one of them."""
        out = list(els)
        for e in out:
            out += [x for x in self.elements.values() if x.parent is e]
        return out

    def own(self, e: Element) -> list[Element]:
        """What moves by itself in what an element shows, and not what else was put in it."""
        top = lambda x: top(x.root) if x.root else x
        return [x for x in self.followed([e])[1:] if top(x) is top(e)]

    # ---------- the scene's own lines ----------

    def on_sound(self, n, d):
        self.scene.frame(d.get("at", 0))

    def on_continue(self, n, d):
        order = self.scene.order
        if d["continue"] not in order[:order.index(self.scene.sid)]:
            raise Bad("it names no scene before this one")
        e, drop = ended(self.scene.video, d["continue"]), {str(x) for x in d.get("drop") or []}
        bare = lambda name: re.sub(r":\d+", "", name)
        if unknown := {x for x in drop if not any(x in (k["name"], bare(k["name"])) for k in e["elements"])}:
            raise Bad(f"{', '.join(sorted(unknown))} did not end {d['continue']}; it ended with {', '.join(k['name'] for k in e['elements'])}")
        gone = {k["name"] for k in e["elements"] if {k["name"], bare(k["name"])} & drop}
        while more := {k["name"] for k in e["elements"] if k["parent"] in gone} - gone:      # what is in it leaves with it
            gone |= more
        self.continued, self.camera, self.camera_first = d["continue"], dict(e["camera"]), dict(e["camera"])
        stays = [k for k in e["elements"] if k["name"] not in gone]
        self.later = {name: px for name, px in e.get("later", {}).items() if any(f"{name}.".startswith(f"{k['name']}.") for k in stays)}
        for k in stays:
            el = Element(k["name"], self.piece(k["of"], k["part"]), tuple(k["home"][:2]), k["scale"], k["flip"], k["home"][2], **k["extra"])
            el.state, el.first, el.unit, el.carried_over = dict(k["state"]), dict(k["state"]), k["unit"], True
            self.elements[el.name] = el
        for k in stays:
            e = self.elements[k["name"]]
            e.parent, e.root, e.on = (self.elements.get(k[x]) for x in ("parent", "root", "on"))

    def piece(self, of: str, part: str) -> Piece:
        h, part = self.held(f"{of}.{part}" if part else of)
        return h.pieces[part]

    # ---------- add ----------

    def stay(self, d: dict, late: int) -> tuple[int, int | None]:
        """When a line's element enters, and leaves if it says so."""
        start, end = min(self.scene.frame(d.get("at", 0)) + late, self.scene.frames - 1), self.scene.frame(d["until"], "until") if "until" in d else None
        if end is not None and end <= start:
            raise Bad("it leaves before it enters")
        return start, end

    @staticmethod
    def each(d: dict, count: int = 0) -> list[dict]:
        """A line for each of its copies: a list gives each its own value, and "each" makes it later than the one before it."""
        whole = {"filters", "without"} | {k for k in ("ease",) if isinstance(d.get(k), dict)}      # a list of their own
        lists = [v for x in (d, *(v for k, v in d.items() if isinstance(v, dict) and k not in whole)) for k, v in x.items() if isinstance(v, list) and k not in whole]
        count = count or max(map(len, lists), default=1)
        if wrong := {len(v) for v in lists} - {count}:
            raise Bad(f"a list of {min(wrong)} for {count} of it")
        one = lambda v, i: {k: one(x, i) for k, x in v.items()} if isinstance(v, dict) else v[i] if isinstance(v, list) else v
        return [{k: v if k in whole else one(v, i) for k, v in d.items()} for i in range(count)]

    def on_add(self, n, d):
        base, copies = str(d.get("as") or d["add"]), self.each(d)
        if base == "camera" or re.search(r"[:@#]", base):
            raise Bad("a name of its own is none of these: camera, or one with : @ or #")
        if self.targets(base):
            raise Bad("the name is taken" + (' (what came with continue is on the stage already)' if self.continued else "") + ': another of it takes a name of its own with "as"')
        behind = d.get("behind")
        before = None
        if behind is not None and not ((under := self.undrawn_in(str(behind))) and not under[0].piece.part):      # until a place is drawn, no part of it stands before the rest
            before = (under or self.named(behind, True))[0].name
        if not {"x", "y", "on", "as"} & set(d) and (whole := self.targets(base.rpartition(".")[0])):
            for e in whole:
                self.join(e, base.rpartition(".")[2], d)
            return
        for i, one in enumerate(copies):
            self.add_one(f"{base}:{i + 1}" if len(copies) > 1 else base, one, round(i * float(d.get("each", 0)) * FPS), before)

    def add_one(self, name: str, d: dict, late: int, before: str | None) -> None:
        h, part = self.held(str(d["add"]))
        pieces = h.whole(part)
        top, (start, end) = pieces[0], self.stay(d, late)
        if top.joint:
            raise Bad(JOINT)
        if "scale" in d and "size" in d:
            raise Bad("give scale or size, not both")
        d = self.placed(str(d["add"]), d) if top.part else d
        scale = d["size"] / max(top.size) if "size" in d else float(d.get("scale", 1))
        if not scale > 0:
            raise Bad(f"it stands at a size above 0, not {d.get('size', scale)}: what grows from nothing moves from a scale of 0")
        parent = ground = None
        if "on" in d:
            if len(under := self.undrawn_in(str(d["on"])) or self.named(d["on"])) > 1:
                raise Bad(f"{d['on']} is several: {', '.join(e.name for e in under)}")
            ground = under[0]
            if start < ground.start or ground.end is not None and start >= ground.end:
                raise Bad(f"{ground.name} is not on the stage at {start / FPS:.2f} s")
            if not held(self.scene.video, ground.piece.of).place:      # a thing carries what stands on it
                parent = ground
                end = parent.end if end is None else min(end, parent.end or end)
        without = {str(x) for x in d.get("without") or []}
        inside = {p.part: p.part[len(top.part):].lstrip(".") for p in pieces[1:]}
        if unknown := {w for w in without - set(inside.values()) if h.drawn or f"{top.part}.{w}".lstrip(".") not in pictures(self.scene.video)[top.of].inner}:
            raise Bad(f"without: it has no part {', '.join(sorted(unknown))}; it has {', '.join(inside.values()) or 'none'}")
        e = Element(name, top, (float(d.get("x", W / 2)), float(d.get("y", H / 2))), scale, bool(d.get("flip")), float(d.get("rotation", 0)), parent, start)
        e.on = ground if ground and ground.piece.part and ground.piece.name == str(d["on"]) else None      # all of a place is under everything
        family = self.with_parts(e, pieces, lambda part: any(inside[part] == w or inside[part].startswith(f"{w}.") for w in without))
        self.dress(family, d)
        for x in family:
            x.end = end
            self.looks(x, d)
        self.insert(family, self.foot(self.elements[before]) if before else len(self.elements))

    def placed(self, name: str, d: dict) -> dict:
        """What a thing's line does not say of where it stands and how large it is, as it is in the scene's image."""
        if not (left := {"x", "y", "size"} - set(d) - ({"size"} if "scale" in d else set())):
            return d
        sid, asked = self.scene.sid, [k for k in ("x", "y", "size") if k in left]
        if not (at := placed.stands(self.scene.video, sid, name, self.used)):
            if not (at := placed.stands(self.scene.video, sid, name, self.used, likely=True)):
                raise Bad(f"it is not found in the image of {sid}: its line gives its {', '.join(asked)} (images.py grid <video> {sid})")
            self.unsure.append(f"{name} is not surely found in the image of {sid}, and is shown at {', '.join(f'{k} {at[k]:.0f}' for k in asked)}: its line says where it stands and how large (images.py grid <video> {sid})")
        self.as_placed = True
        return {**d, **{k: at[k] for k in left}}

    def with_parts(self, e: Element, pieces: list[Piece], left_out=lambda part: False, start: int | None = None) -> list[Element]:
        """An element and the parts of what it shows, each where it lies in it, from back to front."""
        made, order = {pieces[0].part: e}, list(held(self.scene.video, pieces[0].of).pieces)
        for p in sorted(pieces[1:], key=lambda p: p.part.count(".")):      # what a part is in, before it
            if p.parent in made and not left_out(p.part):
                made[p.part] = self.part(e, pieces[0], made[p.parent], p, e.start if start is None else start)
        return [made[part] for part in sorted(made, key=order.index)]

    def foot(self, e: Element) -> int:
        """The place of an element among all, or of the part of it that stands farthest behind it."""
        return min(map(list(self.elements.values()).index, [e, *self.own(e)]))

    @staticmethod
    def part(e: Element, whole: Piece, parent: Element, p: Piece, start: int) -> Element:
        """A part of what an element shows, as it lies in it. AniCraft measures it from where the element was placed."""
        at = apply(e.matrix(e.rest, e.first_piece), (p.centre[0] - whole.centre[0], p.centre[1] - whole.centre[1]))
        made = Element(f"{e.name}.{p.part[len(whole.part):].lstrip('.')}", p, at, e.scale, e.flip, e.home[2], parent, start, e, **{**e.extra, "depth": parent.depth})
        for state in (made.first, made.state):
            state.update({k: e.state[k] for k in LOOKS})
        return made

    @staticmethod
    def looks(e: Element, d: dict) -> None:
        """How a line says that something looks as it comes in."""
        said = {k: float(v) for k, v in numbers({k: d[k] for k in LOOKS if k in d}, LOOKS, "add").items()}
        e.first.update(said)
        e.state.update(said)

    def dress(self, family: list[Element], d: dict) -> None:
        """What a line gives a thing with its parts: filters to each, and its depth, one for all or one for each that is named; what is not
        named is as deep as what carries it."""
        top = next(e for e in family if e.parent not in family)
        own, waits = {e.name[len(top.name):].lstrip(".") or top.name: e for e in family}, set()
        if not held(self.scene.video, top.piece.of).drawn:
            waits = {x[len(top.piece.part):].lstrip(".") for x in pictures(self.scene.video)[top.piece.of].inner if x.startswith(f"{top.piece.part}." if top.piece.part else "")}
        said = self.under(top, d) if "on" in d else d.get("depth")
        depths = said if isinstance(said, dict) else {} if said is None else {top.name: said}
        if unknown := set(depths) - set(own) - waits:
            raise Bad(f"depth: no {', '.join(sorted(unknown))}; it has {', '.join([*own, *sorted(waits)])}")
        for px in depths.values():
            if isinstance(px, bool) or not isinstance(px, (int, float)) or not NEAREST <= px <= DEEPEST:
                raise Bad(f"depth is px behind the stage, from {NEAREST} to {DEEPEST}, not {px!r}")
        if waits & set(depths):
            depths = {top.name: top.parent.depth if top.parent else 0, **depths}
            self.later |= {top.name if name == top.name else f"{top.name}.{name}": px for name, px in depths.items()}
            depths = {top.name: min(depths.values(), key=abs)}
        for name, e in own.items():
            if "filters" in d:
                e.extra["filters"] = d["filters"]
            e.extra.pop("depth", None)
            if px := depths.get(name, e.parent.depth if e.parent else 0):
                e.extra["depth"] = px

    def under(self, top: Element, d: dict) -> float:
        """The depth of what a thing stands on, which is the thing's: drawn after that, it is never covered by it. While that is in a place that
        is not drawn, the thing goes with the whole place."""
        if "depth" in d:
            raise Bad('it is as deep as what it stands on: "on" or "depth", not both')
        name = str(d["on"])
        ground = (self.undrawn_in(name) or self.named(name))[0]
        order = list(self.elements.values())
        if any(self.foot(e) <= order.index(ground) for e in self.targets(str(d.get("behind")))):
            raise Bad(f"it stands on {name}, and {d['behind']}, which it is to go under, lies below that")
        while name not in self.later and "." in name:      # what is not named is as deep as what it is in
            name = name.rpartition(".")[0]
        if name in self.later and ground.name in self.later:
            self.later[top.name] = self.later[name]
        return ground.depth

    def insert(self, made: list[Element], at: int) -> None:
        order = list(self.elements.items())
        self.elements = dict([*order[:at], *((e.name, e) for e in made), *order[at:]])

    def join(self, e: Element, part: str, d: dict) -> None:
        """A part comes into what it is of, which is on the stage, where it lies in it."""
        if set(d) - {"add", "at", "until", "depth", "filters", *LOOKS}:
            raise Bad("a part comes in where it lies: it takes at, until, alpha, its colours, depth and filters; with x and y it stands by itself")
        top = e.root or e
        h, _ = self.held(e.piece.name)
        name = f"{e.piece.part}.{part}" if e.piece.part else part
        if name not in h.pieces:
            raise Undrawn(f"{e.name}.{part}") if self.undrawn_in(f"{e.name}.{part}") else Bad(f"{e.name} has no part {part}")
        (start, end), p = self.stay(d, 0), h.pieces[name]
        if start < e.start:
            raise Bad(f"{e.name} is not on the stage at {start / FPS:.2f} s")
        made = self.part(top, top.first_piece, e, p, start)
        self.dress([made], d)
        made.end = e.end if end is None else end
        self.looks(made, {"alpha": 1, **d})
        here = {x.piece.part: x.name for x in self.elements.values() if x is top or x.root is top}
        under = [here[q] for q in list(h.pieces)[:list(h.pieces).index(name)] if q in here]      # over what lies under it there
        self.insert([made], list(self.elements).index(under[-1]) + 1 if under else self.foot(top))

    # ---------- move, swap, remove ----------

    def span(self, d: dict, busy: int, late: int = 0) -> tuple[int, int]:
        first = self.scene.frame(d.get("at", 0)) + late
        if isinstance(d.get("for"), bool) or not isinstance(d.get("for"), (int, float)) or d["for"] <= 0:
            raise Bad('"for" is the move\'s length in seconds')
        easing.points(d.get("ease") or "Linear")
        after = d.get("after", 0)      # in a run, what goes on from the state before it starts on that one's last frame
        f0, f1 = first + round(after * FPS), min(first + max(1, round((after + d["for"]) * FPS)), self.scene.frames - 1)
        if busy - 2 <= f0 < busy < f1:      # seconds that round to a frame or two before the move before it ends
            f0 = busy
        if f1 <= f0:
            raise Bad("it starts on the scene's last frame")
        if f0 < busy:
            raise Bad(f"it starts at {f0 / FPS:.2f} s, before the element's move until {busy / FPS:.2f} s ends: write an element's moves in "
                      "the order of their time, and two at once as one move")
        return f0, f1

    def on_move(self, n, d):
        if not isinstance(d["move"], dict):
            return self.moved(n, str(d["move"]), d)
        if {"from", "to", "by"} & set(d):
            raise Bad('several are moved by how far each goes, said beside its name: the line takes at, for, ease and each')
        most = max((len(v) for v in d["move"].values() if isinstance(v, list)), default=1)
        for name, states in d["move"].items():
            states = states if isinstance(states, list) else [states]
            timed = {k: v[:len(states)] if k in ("at", "for", "ease") and isinstance(v, list) and len(v) == most else v for k, v in d.items()}      # one with fewer states stops there
            try:
                self.moved(n, name, {**timed, "move": name, "by": states})
            except Undrawn:
                pass
            except (Bad, paths.Fail) as e:
                self.errors.append((n, f"move {name}: {e}"))

    def moved(self, n: int, name: str, d: dict) -> None:
        """One element, or its copies, or the camera, through a line's moves."""
        steps = run(d)
        if name == "camera":
            found = dict(self.camera)
            for i, one in enumerate(steps):
                with told(i, steps):
                    self.move_camera(n, one, found if isinstance(d.get("by"), list) else None)
            return
        if waits := not self.targets(name) and self.undrawn_in(name):
            was = {}
            for one in steps:
                now = next((one[k] for k in ("by", "to", "comes") if isinstance(one.get(k), dict)), {})
                by = {k: now.get(k, 0) - was.get(k, 0) for k in ("x", "y", "rotation")} | {"scale": now.get("scale", 1) / was.get("scale", 1) - 1}
                self.wait(waits, name, *self.span(one, 0), lambda e: math.hypot(by["x"], by["y"]) + (math.radians(abs(by["rotation"])) + abs(by["scale"])) * e.scale * max(e.piece.size) / 2)
                was = now
        els = self.named(name)
        found = {e.name: dict(e.state) for e in els}
        for i, one in enumerate(steps):
            with told(i, steps):
                for k, (e, own) in enumerate(zip(els, self.each(one, len(els)))):
                    self.move_element(n, e, own, round(k * float(d.get("each", 0)) * FPS), found[e.name] if isinstance(d.get("by"), list) else None)

    def wait(self, things: list[Element], name: str, f0: int, f1: int, goes) -> None:
        for e in things:
            own = name[len(re.sub(r":\d+", "", e.name)):] if not name.startswith(e.name) else name[len(e.name):]
            self.waiting.append((e.piece.name + own, f0, max(f1, f0 + 1), goes(e)))

    def move_element(self, n: int, e: Element, d: dict, late: int, base: dict | None) -> None:
        """base: the state that "by" counts from, where that is not the one the move starts from."""
        f0, f1 = self.span(d, e.busy, late)
        sized = lambda said: {k: v * e.unit if k == "scale" else v for k, v in said.items()} if isinstance(said, dict) else said
        moves = BENDS if e.piece.joint else PROPS
        if "comes" in d:
            if {"from", "to", "by"} & set(d):
                raise Bad('"comes" says how far from its place it starts, and its place is where it ends: no from, to or by')
            far = numbers(d["comes"], moves, "comes")
            d = {"ease": d.get("ease"), "from": {k: (e.state[k] * v if k in ("scale", "alpha") else e.state[k] + v) / (e.unit if k == "scale" else 1) for k, v in far.items()},
                 "to": {k: e.state[k] / (e.unit if k == "scale" else 1) for k in far}}
        frm = numbers(sized(d.get("from")), moves, "from")
        start = {**e.state, **frm}
        end = by_and_to(base or start, {"to": sized(d.get("to")), "by": d.get("by")}, moves, base is not None)
        self.move_one(e, n, f0, f1, start, end, d.get("ease"), bool(frm))
        if looks := [k for k in LOOKS if start[k] != end[k] or k in frm]:      # what is in it fades with it, and its parts take its colour
            for x in (x for x in (self.followed([e])[1:] if "alpha" in looks else self.own(e)) if not x.piece.joint and x.start <= f0 and (x.end is None or x.end > f0)):
                if f0 < x.busy:
                    raise Bad(f"{x.name}, which is in it, moves until {x.busy / FPS:.2f} s: it fades or changes colour after that")
                mine = [k for k in looks if k == "alpha" or x.root is (e.root or e)]
                now = {**x.state, **{k: frm[k] for k in mine if k in frm}}
                self.move_one(x, n, f0, f1, now, {**now, **{k: end[k] for k in mine}}, d.get("ease"), any(k in frm for k in mine))

    def move_camera(self, n, d, base: dict | None = None) -> None:
        f0, f1 = self.span(d, self.camera_busy)
        frm = numbers(d.get("from"), CAMERA, "from")
        start = {**self.camera, **frm}
        end = by_and_to(base or start, d, CAMERA, base is not None)
        if not all(5 <= s["zoom"] <= 2000 for s in (start, end)):
            raise Bad(f"zoom is a percentage from 5 to 2000, 100 being the whole frame, not {end['zoom']:g}")
        if frm and self.camera_moves and f0 == self.camera_busy and start != self.camera:
            raise Bad("the camera's move before ends on that frame elsewhere: leave out from")
        if frm and not self.camera_moves and not self.continued:
            self.camera_first = dict(start)
        self.camera_moves.append((n, f0, f1, start if start != self.camera else None, end, d.get("ease")))
        self.camera, self.camera_busy = end, f1

    def move_one(self, e: Element, n: int, f0: int, f1: int, start: dict, end: dict, ease, placed: bool) -> None:
        if f0 < e.start or (e.end is not None and f0 >= e.end):
            raise Bad(f"{e.name} is not on the stage at {f0 / FPS:.2f} s")
        if any(f0 < w[1] <= f1 for w in e.swaps):
            raise Bad(SWAPPING)
        if placed and not e.moves and not e.swaps and not e.carried_over:      # it stands where its first move starts
            e.first = {**start, "alpha": start["alpha"] if start["scale"] else 0.0}
        elif start != e.state and e.moves and f0 == e.busy:
            raise Bad("its move before ends on that frame elsewhere: leave out from")
        stop = min(f1, e.end - 1) if e.end is not None else f1
        if start != end or start != e.state:
            e.moves.append((n, f0, max(stop, f0 + 1), start, end, ease))
        e.state, e.busy = end, f1

    def on_swap(self, n, d):
        if waits := not self.targets(str(d["swap"])) and self.undrawn_in(str(d["swap"])):
            self.wait(waits, str(d["swap"]), *[self.scene.frame(d.get("at") if not isinstance(d.get("at"), list) else d["at"][0])] * 2, lambda _: 0)
        els = self.named(d["swap"], True)
        for i, (e, one) in enumerate(zip(els, self.each(d, len(els)))):
            f = self.scene.frame(one.get("at")) + round(i * float(d.get("each", 0)) * FPS)
            self.swap_one(e, n, f, one, *self.held(str(one.get("to"))))

    def swap_one(self, e: Element, n: int, f: int, d: dict, h: Held, part: str) -> None:
        """The element shows another thing at its scale and as it is turned, unless the line says otherwise: its pivot where that of the last
        one stood, or its middle where one of them has none. The parts of the last leave with it, and the new one's come. The moves of a run
        that goes on past it are the new one's."""
        self.swappable(e, f, d, h, part)
        pieces, old, was = h.whole(part), self.own(e), e.at(f)[1] if f < e.busy else e.state
        now = e.place(was)
        k, at = d["size"] / max(pieces[0].size) / e.scale if "size" in d else was["scale"], (float(d.get("x", now["x"])), float(d.get("y", now["y"])))
        (x0, y0), pivots = e.offset(), all(p.pivot != p.centre for p in (e.piece, pieces[0]))
        e.piece, e.unit = pieces[0], k if "size" in d else e.unit
        x1, y1 = e.offset()
        new = {**was, "scale": k, **({"x": was["x"] + x0 - x1, "y": was["y"] + y0 - y1} if pivots and not {"x", "y"} & set(d) else e.standing(at, k, was["rotation"]))}
        on = lambda s: {**s, "x": s["x"] + new["x"] - was["x"], "y": s["y"] + new["y"] - was["y"]}
        e.moves = [(*m[:2], m[2] - (m[2] == f), *m[3:]) if m[1] < f else (*m[:3], on(m[3]), on(m[4]), m[5]) for m in e.moves]      # one that ends there ends a frame sooner, in its own drawing
        e.state = new if f >= e.busy else on(e.state)
        e.swaps.append((n, f, e.piece, new))
        for x in old:
            x.leaves(f)
        self.elements = {f"{name}~{f}" if x in old else name: x for name, x in self.elements.items()}      # the name is the new part's from now on
        new, there = self.with_parts(e, pieces, start=f), [i for i, x in enumerate(self.elements.values()) if x is e or x in old]
        for x in new:
            x.end = e.end
        self.insert(new[new.index(e) + 1:], max(there) + 1)
        self.insert(new[:new.index(e)], min(there))

    def swappable(self, e: Element, f: int, d: dict, h: Held, part: str) -> None:
        """Refuses a swap that cannot be made then."""
        if h.place and not part:
            raise Bad("a place is no thing: it leaves with remove, and the other is added")
        if h.pieces[part].joint:
            raise Bad(JOINT)
        if f <= e.start or e.end is not None and f >= e.end:
            raise Bad(f"{e.name} is on the stage {f'from {e.start / FPS:.2f} s' if f <= e.start else f'until {e.end / FPS:.2f} s'}, and it is swapped at {f / FPS:.2f} s")
        if e.swaps and f <= e.swaps[-1][1]:
            raise Bad("write its swaps in the order of their time")
        if any(m[1] < f < m[2] or m[2] == f == m[1] + 1 for m in e.moves):
            raise Bad(SWAPPING)
        if f < e.busy and {"x", "y", "size"} & set(d):
            raise Bad("it goes on moving past that: x, y and size are for one that has come to rest")
        for x in (old := self.own(e)):
            if stays := [y for y in self.elements.values() if y.parent is x and y not in old]:
                raise Bad(f"{stays[0].name} is in {x.name}, which leaves with the swap: put it in {e.name}")
            if x.busy > f or x.start >= f:
                raise Bad(f"{x.name} enters or moves until {max(x.start, x.busy) / FPS:.2f} s")
        if (on := [x for x in self.followed([e])[1:] if x not in old]) and ((new := h.whole(part)[0]).tilt or (0, 1)) != (e.first_piece.tilt or (0, 1)):
            raise Bad(f"{on[0].name} is in it, and turns at its tilt, which is not that of {new.name}: it leaves first")

    def on_remove(self, n, d):
        for i, e in enumerate(self.named(d["remove"], True)):
            f = self.scene.frame(d.get("at")) + round(i * float(d.get("each", 0)) * FPS)
            for x in (x for x in self.followed([e]) if x.end is None or x.end > f):
                if f <= x.start or f < x.busy:
                    raise Bad(f"{x.name} enters or moves until {max(x.start, x.busy) / FPS:.2f} s")
                x.leaves(f)

    def leave(self) -> None:
        """What ended at scale 0 or alpha 0 is taken off the stage, with what is in it."""
        for e in self.elements.values():
            if e.end is None and e.moves and not e.piece.joint and not (e.state["scale"] and e.state["alpha"]):
                family = self.followed([e])
                if all(max(x.start, x.busy) <= e.busy and not any(w[1] > e.busy for w in x.swaps) for x in family):
                    for x in family:
                        x.end, x.gone = min(e.busy + 1, self.scene.frames) if x.end is None else x.end, True

    # ---------- texts and AniCraft's own commands ----------

    def on_text(self, n, d):
        lid, sc = str(d["text"]), self.scene
        if lid not in sc.voice or lid not in newest_script(sc.video).lines:
            raise Bad(f"no line {lid} in the voice and the script")
        line, begin, spoken = newest_script(sc.video).lines[lid], sc.frame(d.get("at", max(0.0, sc.voice[lid][0]))), min(sc.frames, round(sc.voice[lid][1] * FPS))
        if {"x", "y"} & set(d) and not {"x", "y"} <= set(d):
            raise Bad("x and y together say where the middle of its card stands")
        if "x" not in d:
            later = [sc.frame(x) for x in sc.lines[sc.lines.index(lid) + 1:][:1]] if lid in sc.lines else []
            end = sc.frame(d["until"], "until") if "until" in d else max(*later, spoken) if later else sc.frames
            if self.put is None:
                self.unput.append((d, begin, end))
                return
            if lid not in self.put:
                raise Bad("it has no place yet: board.py gives it one, or its x and y do")
            at = self.put[lid]
            d = {**{k: at[k] for k in ("x", "y", "ink", "accent") if k in at}, "until": end / FPS, **d}
        self.colours.update({k: str(d[k]) for k in ("ink", "accent") if k in d})      # they stay for the lines after it
        if missing := [k for k in ("ink", "accent") if k not in self.colours and (k == "ink" or "{" in line.text)]:
            raise Bad(f"no {' and no '.join(missing)}: its colour, and that of its keyword")
        card = cards.kept(sc.video / "text", line, self.colours["ink"], self.colours["accent"] if "{" in line.text else None, str(d.get("align", "center")), str(d.get("type", "word")))
        w, h = card["size"]
        # a card's corner on a whole pixel, or its letters blur
        x, y = round(float(d["x"]) - w / 2) + w / 2, round(float(d["y"]) - h / 2) + h / 2
        a, b, c, e = card["letters"]
        box = (x - w / 2 + a, y - h / 2 + b, x - w / 2 + c, y - h / 2 + e)
        if outside := unsafe(*box):
            raise Bad(outside)
        end = sc.frame(d["until"], "until") if "until" in d else sc.frames
        if end < spoken - 1:
            raise Bad(f"it leaves at {end / FPS:.2f} s, while its line is spoken until {spoken / FPS:.2f} s")
        for t in self.texts:      # one that says no "until" leaves when another takes its place
            if t["open"] and t["start"] < begin < t["end"] and box[0] < t["box"][2] and t["box"][0] < box[2] and box[1] < t["box"][3] and t["box"][1] < box[3]:
                t["end"] = max(begin, min(t["spoken"], sc.frames))
        steps = sorted((card["dir"] / "type").glob("*.png"))
        room = max(1, min(round(TYPED_S * FPS), spoken - begin))
        if len(steps) > room:      # a line spoken faster than its steps: the typing ends with the voice
            steps = [steps[round((i + 1) * len(steps) / room) - 1] for i in range(room)]
        self.texts.append({"n": n, "id": lid, "x": x, "y": y, "start": begin, "end": end, "spoken": spoken, "open": "until" not in d, "box": box, "steps": steps, "card": card,
                           "each": max(1, min(card["each"], room // len(steps)))})

    def on_cmd(self, n, d, early: bool):
        if not isinstance(d.get("params", {}), dict):
            raise Bad('"params" is an object')
        if wrong := craft.unfit("anicraft", str(d["cmd"]), d.get("params", {})):
            self.unfit.append((d["cmd"], d.get("params", {}), wrong))
            raise Bad(wrong)

        def names(v):
            for x in v.values() if isinstance(v, dict) else v if isinstance(v, list) else ():
                yield from names(x)
            if isinstance(v, str) and v.startswith("@"):
                yield v[1:].partition("#")[0]
        for name in names(d.get("params", {})):
            if name in self.elements and self.elements[name].piece.joint:
                raise Bad(f"{name}: {JOINT}")
            if name not in {*self.elements, *self.names, *(t["id"] for t in self.texts), "camera"}:
                raise Undrawn(name) if self.undrawn_in(name) else Bad(f"nothing is called {name}")
        if d.get("as"):
            self.names[d["as"]] = n
        self.commands.append((n, early, d))

    # ---------- the camera among what stands near and far ----------

    def uncovered(self) -> list[tuple[int, str]]:
        """The camera's moves that take it past a place: its image ends at the frame's edge, and what it cuts there goes on by PAST."""
        out, frame = [], [(x, y) for x in (0, W) for y in (0, H)]
        for n, f0, f1, *_ in self.camera_moves:
            past = {}
            for f, e in ((f, e) for f in (f0, f1) for e in self.elements.values()):
                carrier = e
                while carrier and not carrier.moves:      # what moves by itself is looked at
                    carrier = carrier.parent
                if carrier or e.piece.joint or not held(self.scene.video, e.piece.of).place or not (m := self.matrix(e, f)):
                    continue
                piece = e.at(f)[0]
                seen = [tuple(v + c for v, c in zip(apply(inverse(m), p), piece.centre)) for p in frame]
                for k, end in enumerate((W, H)):
                    low, high = (piece.centre[k] + s * piece.size[k] / 2 for s in (-1, 1))
                    past[max(-PAST - min(p[k] for p in seen) if low <= 0 else 0, max(p[k] for p in seen) - end - PAST if high >= end else 0)] = f, e
            if past and (px := max(past)) > 1:
                (f, e), c = past[px], self.camera_at(past[px][0])
                z = c["zoom"] / 100
                within = ("zoom in, or turn less" if c["rotation"] else "at zoom 100 the frame is all of its image" if z < 1 else
                          f"at this zoom x {W / 2 / z:.0f}–{W - W / 2 / z:.0f}, y {H / 2 / z:.0f}–{H - H / 2 / z:.0f} is in its image")
                out.append((n, f"move camera: at {f / FPS:.2f} s it sees {px:.0f} px past all that is drawn of {e.name}: {within}"))
        return out

    def distances(self) -> dict[float, list[str]]:
        """What stands at each depth, the nearest first: things and places, and the parts of them that stand nearer or farther."""
        stands, out = [(e.name, e.depth) for e in self.elements.values() if not e.piece.joint and not (e.parent and e.parent.depth == e.depth) and e.name not in self.later], {}
        for name, px in [*stands, *self.later.items()]:
            out.setdefault(px, {})[re.sub(r"[:~]\d+", "", name)] = None
        return {px: list(out[px]) for px in sorted(out)}

    def carried(self, depth: float, f0: int, f1: int) -> float:
        """How far the camera takes what stands at this depth over the screen between two frames, in px: the frame's corners, on average."""
        a, b = self.through(f0, depth), self.through(f1, depth)
        return sum(math.dist(apply(a, p), apply(b, p)) for p in ((x, y) for x in (0, W) for y in (0, H))) / 4 if a and b else 0.0

    def swept(self, depth: float) -> float:
        """The farthest that it takes it in the scene, from one end of its moves to another."""
        ends = sorted({f for _, f0, f1, *_ in self.camera_moves for f in (f0, f1)})
        return max((self.carried(depth, a, b) for i, a in enumerate(ends) for b in ends[i + 1:]), default=0.0)

    # ---------- what is looked at, and what the next scene starts from ----------

    def camera_at(self, f: float) -> dict:
        c = self.camera_first
        for _, f0, f1, start, end, ease in self.camera_moves:
            if f < f0:
                break
            t, a = easing.eased(ease, min((f - f0) / (f1 - f0), 1)), start or c
            c = {k: a[k] + (end[k] - a[k]) * t for k in a}
        return c

    def matrix(self, e: Element, f: float, camera: bool = True, still: bool = False) -> tuple | None:
        """From what an element shows on a frame, about its middle, to the frame, through the camera or as it stands on the stage; None when
        nothing of it is there. still: of what stands still before it while it turns."""
        if not (now := e.at(f)):
            return None
        m, p = e.matrix({**now[1], "rotation": e.home[2]} if still else now[1], now[0]), e.parent
        while p:
            there = p.at(f) or (p.piece, p.state)
            m, p = mul(mul(p.matrix(there[1], there[0]), inverse(p.matrix(p.rest, p.first_piece))), m), p.parent
        return m if not camera else (through := self.through(f, e.depth)) and mul(through, m)

    def bent(self, e: Element, f: float) -> tuple:
        """How far each joint of what an element shows has carried what it moves by a frame, as matrices in that drawing's own numbers; nothing
        while it is as it was drawn."""
        if not (now := e.at(f)):
            return ()
        stands = lambda x: (x.at(f) or (x.piece, x.rest))[1]
        joints = [x for x in self.elements.values() if x.piece.joint and bends(x) is e and x.at(f)]
        if all(stands(x)[k] == x.rest[k] for x in joints for k in BENDS):
            return ()
        home, out = mul(e.matrix(e.rest, e.first_piece), (1, 0, 0, 1, *(-v for v in now[0].centre))), []      # from the drawing to the stage
        for x in joints:
            m, p = (1, 0, 0, 1, 0, 0), x
            while p is not e:
                m, p = mul(mul(p.matrix(stands(p)), inverse(p.matrix(p.rest))), m), p.parent
            out.append((x.piece.part, tuple(round(v, 5) for v in mul(mul(inverse(home), m), home))))
        return tuple(out)

    def through(self, f: float, depth: float = 0) -> tuple | None:
        """From the stage to the frame, as AniCraft's camera has it: what is deeper moves less under it."""
        c = self.camera_at(f)
        away = FOCAL * 100 / c["zoom"] + depth
        if away < 10:
            return None
        (a, b), (c0, d), k = turned((1, 0), -c["rotation"]), turned((0, 1), -c["rotation"]), (FOCAL + depth) / away
        x, y = (-k * mid - FOCAL / away * (at - mid) for mid, at in ((W / 2, c["x"]), (H / 2, c["y"])))
        return mul((a, b, c0, d, W / 2, H / 2), (k, 0, 0, k, x, y))

    def moments(self) -> list[int]:
        """The frames worth a look, about sixteen at most: every entrance, the middle and end of every move, every line of text fully typed, the last."""
        last, found, lines = self.scene.frames - 1, {0, self.scene.frames - 1}, {}
        for e in self.elements.values():
            lines.setdefault(("in", e.start), []).append((e.start, e.start))
            for n, f, *_ in e.swaps:
                lines.setdefault((n, "swap"), []).append((f, f))
        for moves in (*(e.moves for e in self.elements.values()), self.camera_moves):
            turns = Counter()
            for n, f0, f1, *_ in moves:
                lines.setdefault((n, turns[n]), []).append((f0, f1))
                turns[n] += 1
        for spans in lines.values():      # what a line moves at once, copies or parts, is one change
            f0, f1 = min(a for a, _ in spans), max(b for _, b in spans)
            found |= {(f0 + f1) // 2, f1}
        found |= {start + round(TYPED_S * FPS) for start in (*(t["start"] for t in self.texts), *(begin for _, begin, _ in self.unput))}
        return spaced(sorted({min(f, last) for f in found}), max(FPS // 4, self.scene.frames // 16))

    def seen(self, e: Element, f: int) -> bool:
        """Whether any of an element is on the frame then."""
        if not (m := self.matrix(e, f)):
            return False
        piece, s = e.at(f)
        w, h = piece.size[0] / 2, piece.size[1] / 2
        ends = [apply(m, (x, y)) for x in (-w, w) for y in (-h, h)]
        return bool(s["scale"] and s["alpha"]) and all(min(p[k] for p in ends) < whole and max(p[k] for p in ends) > 0 for k, whole in ((0, W), (1, H)))

    def changes(self, most: int = 7) -> list[int]:
        """The frames that tell the scene in a few pictures: how it starts, what has changed once each change has settled, or half way where
        it takes a thing off the frame, how it ends, and every line of text."""
        last = self.scene.frames - 1
        found = {0, last} | {m[2] for m in self.camera_moves}
        for e in self.elements.values():
            found |= {e.start} if all(m[1] > e.start for m in e.moves) else set()
            found |= {w[1] for w in e.swaps} | {f1 if self.seen(e, min(f1, last)) else (f0 + f1) // 2 for _, f0, f1, *_ in e.moves} | ({e.end} if e.end else set())
        kept = spaced(sorted({min(f, last) for f in found}), FPS // 3)
        while len(kept) > most:      # of the two nearest, the later tells what both do
            i = min(range(1, len(kept) - 1), key=lambda i: kept[i + 1] - kept[i])
            kept.pop(i)
        for t in self.texts:
            typed = min(t["start"] + len(t["steps"]) * t["each"], t["end"] - 1)
            if not any(typed <= f < t["end"] for f in kept):
                kept = [f for f in kept if f in (0, last) or not typed - FPS // 3 < f < typed] + [typed]
        return sorted(kept)

    def ends_as(self) -> dict:
        """What is on the stage on the last frame."""
        shown = [e for e in self.elements.values() if not e.gone and (e.end is None or e.end >= self.scene.frames)]
        return {"scene": self.scene.sid, "camera": self.camera, "elements": [e.kept() for e in shown], **({"later": self.later} if self.later else {})}

    def sources(self) -> dict[str, str]:
        """Every file, line of text and end of a scene that this one is built from, with what it says now."""
        sc = self.scene
        files = [sc.script, *([text_file(sc)] if any(kind == "text" and "x" not in d for _, kind, d in self.lines) and text_file(sc).is_file() else []), *(file for e in self.elements.values() for p in (e.first_piece, *(w[2] for w in e.swaps)) for file in (p.file, p.still) if file),
                 *(placed.sources(sc.video, sc.sid, self.used) if self.as_placed else ())]
        return {**{str(f.relative_to(sc.video)): digest(f) for f in files},
                **({self.continued: short(ended(sc.video, self.continued))} if self.continued else {}),
                **{t["id"]: written(newest_script(sc.video).lines[t["id"]]) for t in self.texts}}


@functools.cache
def ended(video: Path, sid: str) -> dict:
    """How a scene ends, as its script says now."""
    scene = Scene(video, sid)
    if not scene.script.is_file():
        raise Bad(f"{sid} has no script")
    if (plan := Plan(scene, put=False)).errors:
        raise Bad(f"{sid} has lines to correct first")
    return plan.ends_as()


def spaced(frames: list[int], least: int) -> list[int]:
    """Frames none of which is nearer than this to the one before it: of those that are, the latest stays, and the first and the last
    of all."""
    kept, since = frames[:1], frames[0]      # since: the first of those that the last one kept stands for
    for f in frames[1:]:
        if f - kept[-1] >= least or f == frames[-1] and len(kept) == 1:
            kept.append(f)
            since = f
        elif len(kept) > 1 and (f - since < least or f == frames[-1]):
            kept[-1] = f
    return kept
