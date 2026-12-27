"""A scene as its script says it, worked out whole before AniCraft starts (tools/scene.py --help gives the script's lines)."""
from __future__ import annotations

import functools
import hashlib
import json
import math
import os
import re
from pathlib import Path

from lib import craft, paths
from lib.frame import FPS, TYPED_S, H, W, unsafe
from lib.script import TIME, Scenes, Script

KEYS = {"background": set(), "continue": {"drop", "keep"}, "cmd": {"params", "as"},
        "add": {"svg", "x", "y", "scale", "size", "at", "until", "rotation", "alpha", "depth", "behind", "filters", "blend", "without"},
        "move": {"at", "for", "from", "to", "ease"}, "swap": {"to", "at"}, "remove": {"at"}, "text": {"x", "y", "at", "until"}}
PROPS, CAMERA = {"x", "y", "scale", "rotation", "alpha"}, {"x", "y", "zoom", "rotation"}
REST = {"x": W / 2, "y": H / 2, "zoom": 100.0, "rotation": 0.0}
TURNS = "a drawing with parts turns by its parent part, or by the camera"
SWAPPING = "it moves then, and AniCraft holds a tween still when its drawing changes: swap before or after the move"


class Bad(Exception):
    """A line the scene cannot be built from."""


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
        self.script, self.document, self.end = self.dir / "scene.jsonl", self.dir / "scene.anicraft", self.dir / "end.json"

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
        was, cards = json.loads(self.end.read_text(encoding="utf-8")).get("from", {}) if self.end.is_file() else {}, cards_of(self.video)
        now = lambda name: written(cards[name]) if name in cards else digest(self.video / name) if (self.video / name).is_file() else ""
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
    """What a file says, short. Of an end.json, how the scene ends alone, not what it was built from."""
    data = file.read_bytes()
    if file.name == "end.json":
        data = json.dumps({k: v for k, v in json.loads(data).items() if k != "from"}, sort_keys=True).encode()
    return hashlib.sha256(data).hexdigest()[:16]


def written(card: dict) -> str:
    """What a line's text card says, short: its letters, its colours and its place."""
    said = json.dumps({k: v for k, v in card.items() if k != "dir"}, sort_keys=True).encode()
    return hashlib.sha256(said + (card["dir"] / card["file"]).read_bytes()).hexdigest()[:16]


def scenes(video: Path, asked: list[str]) -> list[Scene]:
    """These scenes, or all of them, in the reel's order."""
    order = list(timings(video)["scenes"])
    return [Scene(video, sid) for sid in sorted(dict.fromkeys(asked), key=lambda s: order.index(s) if s in order else -1) or order]


def heard(video: Path) -> list[tuple[Scene, float, str]]:
    """Every moment the scene cards give a sound: its scene, its seconds in it, and what is heard."""
    table = Scenes(paths.newest(video / "script", "scenes"), Script(paths.newest(video / "script", "script")).order)
    return [(sc, round(sc.frame(m.at) / FPS, 2), m.sound) for sc, row in zip(scenes(video, []), table.rows) for m in row.moments() if m.sound]


def cards_of(video: Path) -> dict[str, dict]:
    """Every line's text card in the newest text version that has it, with its folder."""
    out = {}
    for f in sorted((video / "text").glob("v*/cards.json"), key=lambda p: paths.version(p.parent)):
        out.update({c["id"]: {**c, "dir": f.parent} for c in json.loads(f.read_text(encoding="utf-8"))["cards"]})
    return out


def rig_of(folder: Path) -> dict | None:
    """A drawing's parts as the parts check split them (lib/rig.py), in the order they were drawn, what lies in no part first."""
    f = folder / "rig" / "anicraft" / "split.json"
    if not f.is_file():
        return None
    s = json.loads(f.read_text(encoding="utf-8"))
    w, h = s["artboard"]["width"], s["artboard"]["height"]
    parts = ([{"part": "static", "file": s["static"], "parent": None, "pivot": [w / 2, h / 2]}] if s.get("static") else []) + s["layers_bottom_to_top"]
    return {"size": (w, h), "folder": f.parent, "order": [p["part"] for p in parts], "parts": {p["part"]: p for p in parts}}


def own_name(rig: dict | None, part: str) -> str | None:
    """A part of a drawing as the drawing calls it, whether a card writes it with - or _ ; None when the drawing has none such."""
    return next((p for p in (rig or {"order": []})["order"] if p.replace("_", "-") == part.replace("_", "-")), None)


# ---------- what stands on the stage ----------

class Element:
    """One layer of the scene: a drawing, or a part of one."""

    def __init__(self, name, file, x, y, scale=1.0, size=None, offset=(0.0, 0.0), parent=None, group=None, start=None, **extra):
        self.name, self.file, self.home, self.scale, self.size = name, Path(file), (x, y), scale, size
        self.shows = self.file      # what it shows at the scene's end, after its swaps
        self.offset, self.parent, self.group, self.start, self.end = offset, parent, group, start, None
        self.rest = {"x": x, "y": y, "scale": 1.0, "rotation": 0.0, "alpha": 1.0}
        self.state, self.first, self.carried_over = dict(self.rest), dict(self.rest), False
        self.moves, self.swaps, self.busy, self.gone, self.extra = [], [], 0, False, extra
        self.layer = self.symbol = None

    def place(self, s: dict) -> dict:
        """A state as element.set_transform takes it: the element turns and grows about its pivot, and x, y carry it."""
        ox, oy = (v * self.scale for v in self.offset)
        a, k = math.radians(s["rotation"]), s["scale"]
        turned = (k * (ox * math.cos(a) - oy * math.sin(a)), k * (ox * math.sin(a) + oy * math.cos(a)))
        size = max(abs(self.scale * k), 0.001) * (-1 if self.scale * k < 0 else 1)   # AniCraft takes no scale of 0
        return {"x": round(s["x"] + ox - turned[0], 3), "y": round(s["y"] + oy - turned[1], 3),
                "sx": round(size, 5), "sy": round(size, 5), "rotation": round(s["rotation"], 3)}

    def carried(self, a: dict, b: dict, state: dict | None = None) -> dict:
        """The state of this part once the whole drawing goes from a to b."""
        s, k = state or self.state, b["scale"] / a["scale"] if a["scale"] else b["scale"]
        ox, oy = (v * self.scale for v in self.offset)
        return {**s, "x": b["x"] + k * (s["x"] + ox - a["x"]) - ox, "y": b["y"] + k * (s["y"] + oy - a["y"]) - oy, "scale": s["scale"] * k}

    def kept(self, video: Path) -> dict:
        """What end.json keeps of it."""
        return {"name": self.name, "file": os.path.relpath(self.shows, video), "home": self.home, "scale": self.scale, "offset": self.offset,
                "parent": self.parent, "group": self.group, "state": self.state, "extra": self.extra}


def turn(a: dict, b: dict) -> None:
    if abs(b["rotation"] - a["rotation"]) >= 180:
        raise Bad("AniCraft turns the short way round: write a turn of 180° or more as two moves")


# ---------- the plan ----------

class Plan:
    """The scene's script: every element with its moves, the camera's, the texts and the commands, and every line at fault."""

    def __init__(self, scene: Scene, ends: dict[str, dict] | None = None):
        self.scene, self.errors = scene, []      # errors: (line, what is wrong with it)
        self.ends = ends or {}      # how scenes that are not built yet will end
        self.elements: dict[str, Element] = {}
        self.groups: dict[str, dict] = {}          # a drawing with parts: where the whole of it stands
        self.texts, self.commands, self.names = [], [], {}
        self.background, self.continued = None, None
        self.camera, self.camera_first, self.camera_moves, self.camera_busy = dict(REST), dict(REST), [], 0
        self.unfit = []      # commands AniCraft would not carry out as they are written: (command, params, why)
        self.cards = cards_of(scene.video)
        lines = self.read()
        first_move = min((n for n, kind, _ in lines if kind in ("move", "swap")), default=0)
        for kinds in (("background", "continue"), ("add",), ("text",), ("move", "swap", "remove")):
            for n, kind, d in lines:
                if kind in kinds:
                    self.attempt(n, kind, d)
        for n, kind, d in lines:
            if kind == "cmd":
                self.attempt(n, kind, d, n < first_move)
        self.leave()
        self.errors.sort(key=lambda e: e[0])

    def attempt(self, n: int, kind: str, d: dict, *more) -> None:
        try:
            getattr(self, "on_" + kind)(n, d, *more)
        except Bad as e:
            self.errors.append((n, f"{kind} {d[kind]}: {e}"))
        except (TypeError, ValueError, AttributeError) as e:
            self.errors.append((n, f"{kind} {d[kind]}: a value of the wrong kind: {e}"))

    def read(self) -> list[tuple[int, str, dict]]:
        out = []
        for n, raw in enumerate(self.scene.script.read_text(encoding="utf-8").splitlines(), 1):
            if not raw.strip() or raw.lstrip().startswith("#"):
                continue
            try:
                d = json.loads(raw)
            except json.JSONDecodeError as e:
                self.errors.append((n, f"not JSON: {e}"))
                continue
            kinds = [k for k in KEYS if isinstance(d, dict) and k in d]
            if len(kinds) != 1:
                self.errors.append((n, f"one of {', '.join(KEYS)} names what the line does"))
            elif unknown := set(d) - KEYS[kinds[0]] - {kinds[0]}:
                self.errors.append((n, f"{kinds[0]}: no {', '.join(sorted(unknown))}; it takes {', '.join(sorted(KEYS[kinds[0]])) or 'nothing else'}"))
            else:
                out.append((n, kinds[0], d))
        return out

    def targets(self, name) -> list[Element]:
        return [e for e in self.elements.values() if name in (e.name, e.group)]

    def followed(self, els: list[Element]) -> list[Element]:
        """These and every part that follows one of them."""
        names = {e.name for e in els}
        while more := {e.name for e in self.elements.values() if e.parent in names} - names:
            names |= more
        return [self.elements[x] for x in names]

    # ---------- the scene's own lines ----------

    def on_background(self, n, d):
        self.background = d["background"]

    def on_continue(self, n, d):
        end = self.scene.video / "scenes" / str(d["continue"]) / "end.json"
        if d["continue"] not in self.ends and not end.is_file():
            raise Bad(f"no {end}: build that scene first")
        e, drop = self.ends.get(d["continue"]) or json.loads(end.read_text(encoding="utf-8")), set(d.get("drop") or [])
        known = {x["name"] for x in e["elements"]} | set(e["groups"])
        if drop - known:
            raise Bad(f"{', '.join(sorted(drop - known))} did not end {d['continue']}; it ended with {', '.join(sorted(known))}")
        if "keep" in d:      # of the drawings, by what each shows now: one that was swapped is the one it became
            now = lambda x: {x["name"], x["group"], *re.findall(r"^vectors/(N\d+)/", x["file"])}
            drop |= {x["name"] for x in e["elements"] if x["file"].startswith("vectors/") and not now(x) & set(d["keep"])}
        while more := {x["name"] for x in e["elements"] if x["parent"] in drop} - drop:      # what follows a part leaves with it
            drop |= more
        self.background, self.continued = self.background or e.get("background"), d["continue"]
        self.camera, self.camera_first = dict(e["camera"]), dict(e["camera"])
        for x in e["elements"]:
            if x["name"] in drop or x["group"] in drop:
                continue
            el = Element(x["name"], self.scene.video / x["file"], *x["home"], scale=x["scale"], offset=tuple(x["offset"]),
                         parent=x["parent"], group=x["group"], start=0, **x["extra"])
            el.state, el.first, el.carried_over = dict(x["state"]), dict(x["state"]), True
            self.elements[el.name] = el
        self.groups.update({k: v for k, v in e["groups"].items() if k not in drop and self.targets(k)})

    # ---------- add ----------

    def file(self, path: str) -> Path:
        p = Path(path).expanduser()
        p = p if p.is_absolute() else self.scene.video / p
        if not p.is_file():
            raise Bad(f"no file {p}")
        return p

    def drawing(self, said: str) -> Path:
        """A drawing by its name, or another SVG of the video by its path."""
        return self.file(said if said.endswith(".svg") else f"vectors/{said}/drawing.svg")

    def stay(self, d: dict) -> tuple[int, int | None]:
        """When a line's element enters, and leaves if it says so."""
        start, end = self.scene.frame(d.get("at", 0)), self.scene.frame(d["until"], "until") if "until" in d else None
        if end is not None and end <= start:
            raise Bad("it leaves before it enters")
        return start, end

    @staticmethod
    def part(name: str, part: str, rig: dict, x, y, scale, start, extra: dict) -> Element:
        p, (w, h) = rig["parts"][part], rig["size"]
        return Element(f"{name}.{part}", rig["folder"] / p["file"], x, y, scale, offset=(p["pivot"][0] - w / 2, p["pivot"][1] - h / 2),
                       parent=p["parent"] and f"{name}.{p['parent']}", group=name, start=start, **extra)

    def insert(self, made: list[Element], at: int) -> None:
        order = list(self.elements.items())      # from the back to the front
        self.elements = dict([*order[:at], *((e.name, e) for e in made), *order[at:]])

    def on_add(self, n, d):
        name = str(d["add"])
        if name in self.elements or name in self.groups or name == "camera":
            raise Bad("the name is taken (what came with continue is on the stage already)")
        drawing, _, part = name.partition(".")
        if part and drawing in self.groups:
            return self.add_part(drawing, part, d)
        rig = rig_of(self.scene.video / "vectors" / name)
        if part and rig_of(self.scene.video / "vectors" / drawing):
            raise Bad(f"{drawing} is not on the stage: add it first")
        if "scale" in d and "size" in d:
            raise Bad("give scale or size, not both")
        behind = d.get("behind")
        if behind is not None and not self.targets(behind):
            raise Bad(f"behind: nothing on the stage is called {behind}")
        x, y, (start, end) = float(d.get("x", W / 2)), float(d.get("y", H / 2)), self.stay(d)
        extra, without = {k: d[k] for k in ("filters", "blend") if k in d}, set(d.get("without") or [])
        if "svg" in d:
            rig = None
            if not str(d["svg"]).endswith(".svg"):
                raise Bad(f"svg is the path of an SVG, not {d['svg']}")
        if unknown := without - set(rig["order"] if rig else []):
            raise Bad(f"without: {name} has no part {', '.join(sorted(unknown))}")
        if not rig:
            made = [Element(name, self.drawing(str(d.get("svg", name))), x, y, float(d.get("scale", 1)), d.get("size"), start=start, **extra)]
        elif "rotation" in d:
            raise Bad(TURNS)
        else:
            scale = d["size"] / max(rig["size"]) if "size" in d else float(d.get("scale", 1))
            while more := {p for p in rig["order"] if rig["parts"][p]["parent"] in without} - without:
                without |= more
            made = [self.part(name, p, rig, x, y, scale, start, extra) for p in rig["order"] if p not in without]
            if not made:
                raise Bad("without leaves nothing of it")
        self.sink(name, made, d.get("depth"))
        for el in made:
            el.end = end
            for k in ("rotation", "alpha"):
                if k in d:
                    el.state[k] = el.first[k] = float(d[k])
        if rig:
            self.groups[name] = {"x": x, "y": y, "scale": 1.0}
        els = list(self.elements.values())
        self.insert(made, next((i for i, e in enumerate(els) if behind is not None and behind in (e.name, e.group)), len(els)))

    @staticmethod
    def sink(name: str, made: list[Element], depth) -> None:
        """Gives each its depth: one for all of them, or one for each part named."""
        parts = {el.name.partition(".")[2] or name: el for el in made}
        if isinstance(depth, dict) and set(depth) - set(parts):
            raise Bad(f"depth: no part {', '.join(sorted(set(depth) - set(parts)))}; it has {', '.join(parts)}")
        for part, el in parts.items():
            if px := depth.get(part) if isinstance(depth, dict) else depth:
                el.extra["depth"] = px

    def add_part(self, name: str, part: str, d: dict) -> None:
        """A part joins its drawing, which is on the stage, where the drawing stands now."""
        rig, whole = rig_of(self.scene.video / "vectors" / name), self.groups[name]
        if not rig or part not in rig["parts"]:
            raise Bad(f"{name} has no part {part}" + (f"; it has {', '.join(rig['order'])}" if rig else ""))
        if set(d) - {"add", "at", "until", "alpha", "depth", "filters", "blend"}:
            raise Bad("a part stands where it is in its drawing: it takes at, until, alpha, depth, filters and blend")
        here = {e.name.partition(".")[2]: e for e in self.targets(name)}
        parent = rig["parts"][part]["parent"]
        if parent and parent not in here:
            raise Bad(f"it follows {name}.{parent}, which is not on the stage: add that first")
        (start, end), some = self.stay(d), next(iter(here.values()))
        e = self.part(name, part, rig, *some.home, some.scale, start, {k: d[k] for k in ("filters", "blend", "depth") if d.get(k)})
        if not parent:      # what follows a part is carried by it
            e.state = e.carried({"x": some.home[0], "y": some.home[1], "scale": 1.0}, whole)
        e.state["alpha"] = float(d.get("alpha", 1))
        e.first, e.end = dict(e.state), end
        place, names = rig["order"].index(part), list(self.elements)
        under = [p for p in rig["order"][:place] if p in here]
        self.insert([e], names.index(here[under[-1]].name) + 1 if under else names.index(next(here[p].name for p in rig["order"][place:] if p in here)))

    # ---------- move, swap, remove ----------

    def span(self, d: dict, busy: int) -> tuple[int, int]:
        f0 = self.scene.frame(d.get("at", 0))
        if isinstance(d.get("for"), bool) or not isinstance(d.get("for"), (int, float)) or d["for"] <= 0:
            raise Bad('"for" is the move\'s length in seconds')
        f1 = min(f0 + max(1, round(d["for"] * FPS)), self.scene.frames - 1)
        if busy - 2 <= f0 < busy < f1:      # seconds that round to a frame or two before the move before it ends
            f0 = busy
        if f1 <= f0:
            raise Bad("it starts on the scene's last frame")
        if f0 < busy:
            raise Bad(f"it starts at {f0 / FPS:.2f} s, before the element's move until {busy / FPS:.2f} s ends: write an element's moves in "
                      "the order of their time, and two at once as one move")
        return f0, f1

    def on_move(self, n, d):
        name, to, frm = d["move"], d.get("to"), {} if d.get("from") is None else d["from"]
        allowed = CAMERA if name == "camera" else PROPS
        if not isinstance(to, dict) or not to or not isinstance(frm, dict):
            raise Bad(f'"to" (and "from") is an object of {", ".join(sorted(allowed))}')
        for k, val in [*to.items(), *frm.items()]:
            if k not in allowed:
                raise Bad(f"no {k}; it moves {', '.join(sorted(allowed))}")
            if isinstance(val, bool) or not isinstance(val, (int, float)):
                raise Bad(f"{k} is a number, not {val!r}")
            if k == "zoom" and not 5 <= val <= 2000:
                raise Bad(f"zoom is a percentage from 5 to 2000, 100 being the whole frame, not {val:g}")
        if name == "camera":
            self.move_camera(n, d, to, frm)
        elif name in self.groups:
            self.move_whole(n, d, to, frm)
        elif els := self.targets(name):
            f0, f1 = self.span(d, els[0].busy)
            start = {**els[0].state, **frm}
            self.move_one(els[0], n, f0, f1, start, {**start, **to}, d.get("ease"), bool(frm))
        else:
            raise Bad(f"nothing on the stage is called {name}: {', '.join([*self.groups, *self.elements]) or 'nothing is placed'}")

    def move_camera(self, n, d, to: dict, frm: dict) -> None:
        f0, f1 = self.span(d, self.camera_busy)
        start = {**self.camera, **frm}
        end = {**start, **to}
        turn(start, end)
        if frm and self.camera_moves and f0 == self.camera_busy and start != self.camera:
            raise Bad("the camera's move before ends on that frame elsewhere: leave out from")
        if frm and not self.camera_moves and not self.continued:
            self.camera_first = dict(start)
        self.camera_moves.append((n, f0, f1, start if start != self.camera else None, end, d.get("ease")))
        self.camera, self.camera_busy = end, f1

    def move_whole(self, n, d, to: dict, frm: dict) -> None:
        """A drawing with parts moves whole: the parts that follow none are carried, and the others follow theirs."""
        name, whole = d["move"], self.groups[d["move"]]
        if "rotation" in {*to, *frm}:
            raise Bad(TURNS)
        if not whole["scale"]:
            raise Bad("it left the stage at scale 0")
        at = self.scene.frame(d.get("at", 0))
        els = [e for e in self.targets(name) if e.end is None or at < e.end]      # what has left the drawing by then stays out of its move
        f0, f1 = self.span(d, max((e.busy for e in els), default=0))
        begin = {**whole, **{k: v for k, v in frm.items() if k in whole}}
        finish = {**begin, **{k: v for k, v in to.items() if k in whole}}
        for e in els:
            if e.start > f0:      # it joins later, where the drawing will stand
                if e.start < f1 or e.moves:
                    raise Bad(f"{e.name} enters at {e.start / FPS:.2f} s: bring it in before the drawing moves or after, and write the lines in the "
                              "order of their time")
                if e.parent is None:
                    e.state = e.carried(whole, finish)
                    e.first = dict(e.state)
                continue
            start, end = (e.carried(whole, begin), e.carried(whole, finish)) if e.parent is None else (dict(e.state), dict(e.state))
            start["alpha"] = frm.get("alpha", start["alpha"])
            end["alpha"] = to.get("alpha", start["alpha"])
            self.move_one(e, n, f0, f1, start, end, d.get("ease"), bool(frm))
        self.groups[name] = finish

    def move_one(self, e: Element, n: int, f0: int, f1: int, start: dict, end: dict, ease, placed: bool) -> None:
        if f0 < e.start or (e.end is not None and f0 >= e.end):
            raise Bad(f"{e.name} is not on the stage at {f0 / FPS:.2f} s")
        if any(f0 < f <= f1 for _, f, _ in e.swaps):
            raise Bad(SWAPPING)
        turn(start, end)
        if placed and not e.moves and not e.carried_over:      # it stands where its first move starts
            e.first = {**start, "alpha": start["alpha"] if start["scale"] else 0.0}
        elif start != e.state and e.moves and f0 == e.busy:
            raise Bad("its move before ends on that frame elsewhere: leave out from")
        stop = min(f1, e.end - 1) if e.end is not None else f1
        if start != end or start != e.state:
            e.moves.append((n, f0, max(stop, f0 + 1), start, end, ease))
        e.state, e.busy = end, f1

    def on_swap(self, n, d):
        els = self.targets(d["swap"])
        if len(els) != 1:
            raise Bad(f"one element or part is swapped at a time: {', '.join(e.name for e in els) or 'nothing has that name'}")
        e, f, to = els[0], self.scene.frame(d.get("at")), str(d.get("to"))
        file = self.drawing(to)
        if any(f0 < f <= f1 for _, f0, f1, *_ in e.moves):
            raise Bad(SWAPPING)
        e.swaps.append((n, f, file))
        e.shows = file

    def on_remove(self, n, d):
        els = self.targets(d["remove"])
        if not els:
            raise Bad('nothing on the stage has that name (a text leaves at its "until")')
        f = self.scene.frame(d.get("at"))
        for e in self.followed(els):
            if f <= e.start or f < e.busy:
                raise Bad(f"{e.name} enters or moves until {max(e.start, e.busy) / FPS:.2f} s")
            e.end = f
            e.moves = [(m, a, min(b, f - 1), s, t, z) for m, a, b, s, t, z in e.moves]

    def leave(self) -> None:
        """What ended at scale 0 or alpha 0 is taken off the stage, with what follows it."""
        for e in self.elements.values():
            if e.end is None and e.moves and not (e.state["scale"] and e.state["alpha"]):
                family = self.followed([e])      # a part faded out leaves what follows it where it is, seen
                if (len(family) == 1 or not e.state["scale"]) and all(x.busy <= e.busy and not any(f > e.busy for _, f, _ in x.swaps) for x in family):
                    for x in family:
                        x.end, x.gone = min(x.end or self.scene.frames, e.busy + 1), True

    # ---------- text and commands ----------

    def on_text(self, n, d):
        lid, sc = str(d["text"]), self.scene
        card = self.cards.get(lid)
        if not card:
            raise Bad(f"no card for {lid} under {sc.video / 'text'} (tools/text_cards.py)")
        if lid not in sc.voice:
            raise Bad(f"no {lid} in the voice")
        from PIL import Image
        w, h = card["size"]
        # a card's corner on a whole pixel, or its letters blur
        x = round(float(d.get("x", card["x"])) - w / 2) + w / 2
        y = round(float(d.get("y", card["y"])) - h / 2) + h / 2
        with Image.open(card["dir"] / card["file"]) as im:
            a, b, c, e = im.getchannel("A").getbbox() or (0, 0, w, h)
        if outside := unsafe(x - w / 2 + a, y - h / 2 + b, x - w / 2 + c, y - h / 2 + e):
            raise Bad(outside)
        begin = sc.frame(d.get("at", max(0.0, sc.voice[lid][0])))
        spoken = min(sc.frames, round(sc.voice[lid][1] * FPS))
        end = sc.frame(d["until"], "until") if "until" in d else sc.frames
        if end < spoken - 1:
            raise Bad(f"it leaves at {end / FPS:.2f} s, while its line is spoken until {spoken / FPS:.2f} s")
        steps = sorted((card["dir"] / card["type"]["dir"]).glob("*.png"))
        room = max(1, min(round(TYPED_S * FPS), spoken - begin))
        if len(steps) > room:      # a line spoken faster than its steps: the typing ends with the voice
            steps = [steps[round((i + 1) * len(steps) / room) - 1] for i in range(room)]
        self.texts.append({"n": n, "id": lid, "x": x, "y": y, "start": begin, "end": end, "steps": steps, "card": card,
                           "each": max(1, min(card["type"]["max_frames_per_step"], room // len(steps)))})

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
            if name in self.groups:
                raise Bad(f"@{name} has several layers: {', '.join('@' + e.name for e in self.targets(name))}")
            if name not in {*self.elements, *self.names, *(t["id"] for t in self.texts), "camera"}:
                raise Bad(f"nothing is called {name}")
        if d.get("as"):
            self.names[d["as"]] = n
        self.commands.append((n, early, d))

    # ---------- what is looked at, and what the next scene starts from ----------

    def moments(self) -> list[int]:
        """The frames worth a look: every entrance, the middle and end of every move, every line fully typed, the last frame."""
        last, found = self.scene.frames - 1, {0, self.scene.frames - 1}
        for e in self.elements.values():
            found |= {e.start} | {f for _, f, _ in e.swaps}
            for _, f0, f1, *_ in e.moves:
                found |= {(f0 + f1) // 2, f1}
        for _, f0, f1, *_ in self.camera_moves:
            found |= {(f0 + f1) // 2, f1}
        found |= {t["start"] + len(t["steps"]) * t["each"] for t in self.texts}
        kept: list[int] = []
        for f in sorted({min(f, last) for f in found}):
            if kept and f - kept[-1] < 5 and kept[-1] != 0:
                kept[-1] = f
            else:
                kept.append(f)
        return kept

    def ends_as(self) -> dict:
        """What is on the stage on the last frame."""
        shown = [e for e in self.elements.values() if not e.gone and (e.end is None or e.end >= self.scene.frames)]
        return {"scene": self.scene.sid, "background": self.background, "camera": self.camera,
                "groups": {k: v for k, v in self.groups.items() if any(e.group == k for e in shown)},
                "elements": [e.kept(self.scene.video) for e in shown]}

    def sources(self) -> dict[str, str]:
        """Every file and text card the scene is built from, with what it says now."""
        sc = self.scene
        files = [sc.script, *(f for e in self.elements.values() for f in (e.file, *(s[2] for s in e.swaps))), *([sc.video / "scenes" / self.continued / "end.json"] if self.continued else [])]
        return {**{str(f.relative_to(sc.video) if f.is_relative_to(sc.video) else f): digest(f) for f in files},
                **{t["id"]: written(t["card"]) for t in self.texts}}
