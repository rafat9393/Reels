#!/usr/bin/env python3
"""Scenes in AniCraft, from the executor's scripts to their frames (stages 06 and 07, skills/anicraft-reels/SKILL.md).

    python3 tools/scene.py brief  <video> S03 [S04 ...]             # what they are built from, in one answer
    python3 tools/scene.py build  <video> S03 [S04 ...]             # builds, saves, checks, and draws each one's qa/look.png
    python3 tools/scene.py build  <video> S03 --look 1.2,3.4        # the same, with these moments at full size
    python3 tools/scene.py build  <video> S03 [S04 ...] --full      # the same, with every moment at full size (last round)
    python3 tools/scene.py export <video> [S03 ...] [--out <file.mp4>]   # full-size frames, then a preview with the voice

Several scenes are built in the reel's order, each from how the one before it ends now. A scene that cannot be built does not
stop the others; only one that continues it waits.

The script is scenes/S03/scene.jsonl, one JSON object a line (# starts a comment). Every value in it is the executor's.

    {"background": "#101828"}
    {"continue": "S02", "drop": ["N07"]}
    {"add": "N03", "without": ["cap"]}
    {"add": "N03.cap", "at": 2.4}
    {"move": "N03.lid", "at": 1.6, "for": 0.5, "from": {"rotation": 0}, "to": {"rotation": -70}, "ease": "BackOut"}
    {"move": "camera", "at": 2, "for": 1.2, "to": {"zoom": 130, "x": 600, "y": 800}, "ease": "CubicInOut"}
    {"swap": "N04", "to": "N05", "at": "L01-02"}
    {"remove": "N04", "at": 3.4}
    {"text": "L01-02", "until": 4.2}
    {"cmd": "layer.set_opacity", "params": {"layer": "@N04", "opacity": 60}}

Times are seconds from the scene's start, or a line of the voice: "L01-02" (it starts), "L01-02.end", "L01-02+0.3".
add     a need's drawing or photo (vectors/N03: every part of its rig on a layer of its own, N03.<part> and N03.static, turning
        about its pivot and following its parent), or a file of the video ("svg" or "image"). x, y: where its centre sits
        (default the frame's centre). "scale", or "size": the px of its longer side on the frame. "at", "until" (default
        the whole scene), "rotation", "alpha", "behind": a name it goes under. "depth": px behind the stage, so that it moves
        less under the camera; for a drawing with parts one number, or {"<part>": px}. "filters", "blend": as AniCraft takes
        them. The first one added is at the back, except that what has more depth is drawn behind what has less.
        "without": the parts not on the stage yet, with what follows them. {"add": "N03.cap"} brings one in, here or in a later
        scene the drawing is carried into, in its place in the drawing as it stands: no place or size is given.
continue the elements the scene before ended with, as they stood on its last frame, except "drop"; what a cmd changed there
        is not carried over.
move    x, y (px on the stage; for a part, where the centre of its drawing would be), scale (1 = as placed), rotation (degrees)
        and alpha (0–1); of the camera x, y, zoom (percent: 100 is the whole frame) and rotation. "to" is where it ends;
        "from" is where it starts, and where an element added in this scene stands until its first move. What ends at scale 0
        or alpha 0 has left the stage. "ease": a preset name or any easing AniCraft takes; without it the move is linear. A
        move of N03 carries a drawing with parts whole.
swap    the element shows another drawing in its place, at its scale. remove: it leaves the stage.
text    the line's card, typed from the start of the line in the voice, on top of everything and fixed to the screen, until
        "until" (default the scene's end), where text/cards-v<k>.json put it, or at "x", "y".
allow   {"allow": "static", "why": "<the scene card's reason>"} passes one check of rules/DESIGN.md §7.
cmd     any AniCraft command, its frames from 0. "@name" is the layer of an element, a text or the camera, "@name#symbol" its
        symbol; with "as": "x" its answer is kept, "@x#symbol" being one value of it. Those before the first move or swap run
        when everything is placed and nothing has moved yet, the others last.

build prints the lines to correct in every script before it starts AniCraft, then every step AniCraft refuses in a scene at once, each
with its message and the command's own parameters, and saves nothing of that scene. Otherwise it writes scene.anicraft, scene-run.json (every step and its answer), end.json (how the scene ends, for the next
one), qa/look.png (the last frame of the scene before, then this scene's moments) and qa/report.txt, and FAILs (exit 1):
- text outside the safe area, or gone before its line is spoken;
- ink or accent under 4.5:1 on what is really behind the card (rules/DESIGN.md §6);
- over 3 s with no visual event (static), or a scene that ends as it stood a quarter in (no-change): rules/DESIGN.md §7;
- a frame AniCraft drew in part (left_out), or a frame count that is not the voice's.
export skips a scene whose frames are newer than its scene.anicraft. Every run is written in time.log.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import record  # noqa: E402
from frame import CONTRAST, FPS, H, SAFE, W, find, hexc, in_repo, letters_mask, newest, rgb, worst  # noqa: E402
from PIL import Image, ImageDraw  # noqa: E402
from media_check import frame_key, look_checks, preview  # noqa: E402
from script_check import cells, parse_script  # noqa: E402

SMALL = 0.25        # the frames the checks and the look sheet read
TILE = (270, 480)
KEYS = {"background": set(), "continue": {"drop"}, "allow": {"why"}, "cmd": {"params", "as"},
        "add": {"svg", "image", "x", "y", "scale", "size", "at", "until", "rotation", "alpha", "depth", "behind", "filters", "blend", "without"},
        "move": {"at", "for", "from", "to", "ease"}, "swap": {"to", "at"}, "remove": {"at"}, "text": {"x", "y", "at", "until"}}
PROPS = {"x", "y", "scale", "rotation", "alpha"}
CAMERA = {"x", "y", "zoom", "rotation"}
REST = {"x": W / 2, "y": H / 2, "zoom": 100.0, "rotation": 0.0}
TIME = re.compile(r"(L\d{2}-\d{2})(\.end)?([+-]\d+(?:\.\d+)?)?")


def die(msg: str):
    sys.exit(f"scene: {msg}")


TURNS = "a drawing with parts turns by its parent part, or by the camera"
SWAPPING = "it moves then, and AniCraft holds a tween still when its drawing changes: swap before or after the move"


class Bad(Exception):
    """A line the scene cannot be built from, found before AniCraft starts."""


class Refused(Exception):
    """A step AniCraft refused."""

    def __init__(self, command, params, message):
        super().__init__(message)
        self.command, self.params, self.message = command, params, message


class AniCraft:
    """One AniCraft session (`anicraft-cli serve`): a request a line in, an answer a line out, the document kept open."""

    def __init__(self, *document: str):
        exe = find("anicraft-cli")
        if not exe:
            die("anicraft-cli not found (tools/install_tools.sh)")
        self.err = tempfile.TemporaryFile("w+", encoding="utf-8")
        self.proc = subprocess.Popen([exe, "serve", *document], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=self.err,
                                     text=True, encoding="utf-8", bufsize=1)
        self.steps, self.line, self.docs = [], 0, None
        if not self._read().get("ready"):
            die("anicraft-cli serve did not start")

    def _read(self) -> dict:
        raw = self.proc.stdout.readline()
        if not raw:
            self.err.seek(0)
            die(f"AniCraft stopped: {self.err.read().strip() or 'no message'}")
        return json.loads(raw)

    def ask(self, cmd: str, params: dict) -> dict:
        self.proc.stdin.write(json.dumps({"id": len(self.steps), "cmd": cmd, "params": params}, ensure_ascii=False) + "\n")
        self.proc.stdin.flush()
        return self._read()

    def run(self, cmd: str, **params) -> dict:
        began = time.time()
        answer = self.ask(cmd, params)
        self.steps.append({"line": self.line, "cmd": cmd, "params": params, "seconds": round(time.time() - began, 3),
                           **({"result": answer.get("result")} if answer.get("ok") else {"error": answer.get("error")})})
        if not answer.get("ok"):
            raise Refused(cmd, params, str(answer.get("error")))
        return answer.get("result") or {}

    def params_of(self, cmd: str) -> str:
        if self.docs is None:
            self.docs = {c["id"]: c.get("params", "") for c in self.ask("commands", {}).get("result") or []}
        return self.docs.get(cmd, "no such command")

    def close(self) -> None:
        self.proc.stdin.close()
        self.proc.wait(timeout=30)


# ---------- the video's files ----------

def cards_of(video: Path) -> dict[str, dict]:
    """Every line's text card in the newest text version that has it, with its folder."""
    out = {}
    for f in sorted((video / "text").glob("v*/cards.json"), key=lambda p: int(re.sub(r"\D", "", p.parent.name) or 0)):
        out.update({c["id"]: {**c, "dir": f.parent} for c in json.loads(f.read_text(encoding="utf-8"))["cards"]})
    return out


class Scene:
    def __init__(self, video: str, sid: str):
        self.video, self.sid = Path(video).expanduser().resolve(), sid
        if in_repo(self.video):
            die("a video's files stay outside the repository (WORKFLOW.md §2)")
        timings = self.video / "voice" / "timings.json"
        t = json.loads(timings.read_text(encoding="utf-8")) if timings.is_file() else {}
        if sid not in t.get("scenes", {}):
            die(f"no {sid} in {timings}: run voice_check.py --scenes (stages/02-scenes/STAGE.md §0)")
        self.dir = self.video / "scenes" / sid
        self.order, me = list(t["scenes"]), t["scenes"][sid]
        self.start, self.frames, self.audio = me["start"], me["frames"], t.get("audio", {}).get("file", "")
        self.length = self.frames / FPS
        self.voice = {k: (v["start"] - self.start, v["end"] - self.start) for k, v in t["lines"].items()}

    @property
    def before(self) -> str | None:
        i = self.order.index(self.sid)
        return self.order[i - 1] if i else None

    def frame(self, value, what="at") -> int:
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


# ---------- the plan: what the script says, worked out before AniCraft starts ----------

class Element:
    """One layer of the scene: a drawing, a part of one, or a picture."""

    def __init__(self, name, file, x, y, scale=1.0, size=None, offset=(0.0, 0.0), parent=None, group=None, start=None, **extra):
        self.name, self.file, self.home, self.scale, self.size = name, Path(file), (x, y), scale, size
        self.shows = self.file      # what it shows at the scene's end, after its swaps
        self.offset, self.parent, self.group, self.start, self.end = offset, parent, group, start, None
        self.rest = {"x": x, "y": y, "scale": 1.0, "rotation": 0.0, "alpha": 1.0}
        self.state, self.first, self.carried_over = dict(self.rest), dict(self.rest), False
        self.moves, self.swaps, self.busy, self.gone, self.extra = [], [], 0, False, extra
        self.layer = self.symbol = None

    def place(self, s: dict) -> dict:
        """The state as element.set_transform takes it: the element turns and grows about its pivot, and x, y carry it."""
        ox, oy = (v * self.scale for v in self.offset)
        a, k = math.radians(s["rotation"]), s["scale"]
        turned = (k * (ox * math.cos(a) - oy * math.sin(a)), k * (ox * math.sin(a) + oy * math.cos(a)))
        size = max(abs(self.scale * k), 0.001) * (-1 if self.scale * k < 0 else 1)   # AniCraft takes no scale of 0
        return {"x": round(s["x"] + ox - turned[0], 3), "y": round(s["y"] + oy - turned[1], 3),
                "sx": round(size, 5), "sy": round(size, 5), "rotation": round(s["rotation"], 3)}


class Plan:
    def __init__(self, scene: Scene, script: Path, ends: dict[str, dict] | None = None):
        self.scene, self.script, self.errors = scene, script, []
        self.ends = ends or {}      # how scenes that are not built yet will end
        self.elements: dict[str, Element] = {}
        self.groups: dict[str, dict] = {}          # a drawing with parts: where the whole of it stands
        self.texts, self.commands, self.allow, self.names = [], [], {}, {}
        self.background, self.continued = None, None
        self.camera, self.camera_first, self.camera_moves, self.camera_busy = dict(REST), dict(REST), [], 0
        self.cards = cards_of(scene.video)
        lines = self.read()
        first_move = min((n for n, kind, _ in lines if kind in ("move", "swap")), default=0)
        for kinds in (("background", "allow", "continue"), ("add",), ("text",), ("move", "swap", "remove")):
            for n, kind, d in lines:
                if kind in kinds:
                    self.attempt(n, kind, d)
        for n, kind, d in lines:
            if kind == "cmd":
                self.attempt(n, kind, d, n < first_move)
        self.leave()

    def attempt(self, n, kind, d, *more):
        try:
            getattr(self, "on_" + kind)(n, d, *more)
        except Bad as e:
            self.errors.append(f"line {n} ({kind} {d[kind]}): {e}")
        except (TypeError, ValueError, AttributeError) as e:
            self.errors.append(f"line {n} ({kind} {d[kind]}): a value of the wrong kind: {e}")

    def read(self) -> list[tuple[int, str, dict]]:
        out = []
        for n, raw in enumerate(self.script.read_text(encoding="utf-8").splitlines(), 1):
            if not raw.strip() or raw.lstrip().startswith("#"):
                continue
            try:
                d = json.loads(raw)
            except json.JSONDecodeError as e:
                self.errors.append(f"line {n}: not JSON: {e}")
                continue
            kinds = [k for k in KEYS if isinstance(d, dict) and k in d]
            if len(kinds) != 1:
                self.errors.append(f"line {n}: one of {', '.join(KEYS)} names what the line does")
                continue
            unknown = set(d) - KEYS[kinds[0]] - {kinds[0]}
            if unknown:
                self.errors.append(f"line {n} ({kinds[0]}): no {', '.join(sorted(unknown))}; it takes {', '.join(sorted(KEYS[kinds[0]])) or 'nothing else'}")
                continue
            out.append((n, kinds[0], d))
        return out

    # what each line says

    def on_background(self, n, d):
        self.background = d["background"]

    def on_allow(self, n, d):
        if d["allow"] not in ("static", "no-change") or len(str(d.get("why", "")).split()) < 3:
            raise Bad('allow is "static" or "no-change", with the scene card\'s reason in "why"')
        self.allow[d["allow"]] = d["why"]

    def on_continue(self, n, d):
        end = self.scene.video / "scenes" / str(d["continue"]) / "end.json"
        if d["continue"] not in self.ends and not end.is_file():
            raise Bad(f"no {end}: build that scene first")
        e = self.ends.get(d["continue"]) or json.loads(end.read_text(encoding="utf-8"))
        drop = set(d.get("drop") or [])
        known = {x["name"] for x in e["elements"]} | set(e["groups"])
        if drop - known:
            raise Bad(f"{', '.join(sorted(drop - known))} did not end {d['continue']}; it ended with {', '.join(sorted(known))}")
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
        self.groups.update({k: v for k, v in e["groups"].items() if k not in drop})

    def file(self, path: str) -> Path:
        p = Path(path).expanduser()
        p = p if p.is_absolute() else self.scene.video / p
        if not p.is_file():
            raise Bad(f"no file {p}")
        return p

    def need(self, name: str) -> Path:
        """What was chosen for a need: its drawing, or the photo of a real subject."""
        photo = self.scene.video / "vectors" / name / "chosen.png"
        return photo if photo.is_file() else self.file(f"vectors/{name}/chosen.svg")

    def rig(self, name: str) -> dict | None:
        """A drawing's parts as tools/vector_rig_check.py split them, in the order they were drawn, what lies in no part first."""
        f = self.scene.video / "vectors" / name / "rig" / "anicraft" / "split.json"
        if not f.is_file():
            return None
        s = json.loads(f.read_text(encoding="utf-8"))
        w, h = s["artboard"]["width"], s["artboard"]["height"]
        parts = ([{"part": "static", "file": s["static"], "parent": None, "pivot": [w / 2, h / 2]}] if s.get("static") else []) + s["layers_bottom_to_top"]
        return {"size": (w, h), "folder": f.parent, "order": [p["part"] for p in parts], "parts": {p["part"]: p for p in parts}}

    @staticmethod
    def part(name, part, rig, x, y, scale, start, extra) -> Element:
        p, (w, h) = rig["parts"][part], rig["size"]
        return Element(f"{name}.{part}", rig["folder"] / p["file"], x, y, scale, offset=(p["pivot"][0] - w / 2, p["pivot"][1] - h / 2),
                       parent=p["parent"] and f"{name}.{p['parent']}", group=name, start=start, **extra)

    def on_part(self, name: str, part: str, d: dict):
        """A part joins its drawing, which is on the stage, where the drawing stands now."""
        rig, whole = self.rig(name), self.groups[name]
        if not rig or part not in rig["parts"]:
            raise Bad(f"{name} has no part {part}" + (f"; it has {', '.join(rig['order'])}" if rig else ""))
        if set(d) - {"add", "at", "until", "alpha", "depth", "filters", "blend"}:
            raise Bad("a part stands where it is in its drawing: it takes at, until, alpha, depth, filters and blend")
        here = {e.name.partition(".")[2]: e for e in self.targets(name)}
        parent = rig["parts"][part]["parent"]
        if parent and parent not in here:
            raise Bad(f"it follows {name}.{parent}, which is not on the stage: add that first")
        start, end = self.scene.frame(d.get("at", 0)), self.scene.frame(d["until"], "until") if "until" in d else None
        if end is not None and end <= start:
            raise Bad("it leaves before it enters")
        some = next(iter(here.values()))
        e = self.part(name, part, rig, *some.home, some.scale, start, {k: d[k] for k in ("filters", "blend", "depth") if d.get(k)})
        if not parent:      # what follows a part is carried by it
            e.state = self.carried(e, e.state, {"x": some.home[0], "y": some.home[1], "scale": 1.0}, whole)
        e.state["alpha"] = float(d.get("alpha", 1))
        e.first, e.end = dict(e.state), end
        order = list(self.elements.items())
        over = [p for p in rig["order"][:rig["order"].index(part)] if p in here]
        under = [p for p in rig["order"][rig["order"].index(part):] if p in here]
        names = [k for k, _ in order]
        at = names.index(here[over[-1]].name) + 1 if over else names.index(here[under[0]].name)
        self.elements = dict([*order[:at], (e.name, e), *order[at:]])

    def on_add(self, n, d):
        name = str(d["add"])
        if name in self.elements or name in self.groups or name == "camera":
            raise Bad("the name is taken (what came with continue is on the stage already)")
        drawing, _, part = name.partition(".")
        if part and drawing in self.groups:
            return self.on_part(drawing, part, d)
        if part and self.rig(drawing):
            raise Bad(f"{drawing} is not on the stage: add it first")
        if "scale" in d and "size" in d:
            raise Bad("give scale or size, not both")
        behind = d.get("behind")
        if behind is not None and not self.targets(behind):
            raise Bad(f"behind: nothing on the stage is called {behind}")
        extra, depth = {k: d[k] for k in ("filters", "blend") if k in d}, d.get("depth")
        x, y = float(d.get("x", W / 2)), float(d.get("y", H / 2))
        start, end = self.scene.frame(d.get("at", 0)), self.scene.frame(d["until"], "until") if "until" in d else None
        if end is not None and end <= start:
            raise Bad("it leaves before it enters")
        rig = self.rig(name)
        without = set(d.get("without") or [])
        if unknown := without - set(rig["order"] if rig else []):
            raise Bad(f"without: {name} has no part {', '.join(sorted(unknown))}")
        if "svg" in d or "image" in d:
            made = [Element(name, self.file(d.get("svg") or d["image"]), x, y, float(d.get("scale", 1)), d.get("size"), start=start, **extra)]
        elif rig:
            scale = d["size"] / max(rig["size"]) if "size" in d else float(d.get("scale", 1))
            while more := {p for p in rig["order"] if rig["parts"][p]["parent"] in without} - without:
                without |= more
            made = [self.part(name, p, rig, x, y, scale, start, extra) for p in rig["order"] if p not in without]
            self.groups[name] = {"x": x, "y": y, "scale": 1.0}
        else:
            made = [Element(name, self.need(name), x, y, float(d.get("scale", 1)), d.get("size"), start=start, **extra)]
        parts = {el.name.partition(".")[2] or name: el for el in made}
        if isinstance(depth, dict) and set(depth) - set(parts):
            raise Bad(f"depth: no part {', '.join(sorted(set(depth) - set(parts)))}; it has {', '.join(parts)}")
        for part, el in parts.items():
            px = depth.get(part) if isinstance(depth, dict) else depth
            if px:
                el.extra["depth"] = px
        if name in self.groups and "rotation" in d:
            raise Bad(TURNS)
        for el in made:
            el.end = end
            for k in ("rotation", "alpha"):
                if k in d:
                    el.state[k] = el.first[k] = float(d[k])
        order = list(self.elements.items())      # from the back to the front
        at = next((i for i, (_, e) in enumerate(order) if behind in (e.name, e.group)), len(order)) if behind is not None else len(order)
        self.elements = dict([*order[:at], *((el.name, el) for el in made), *order[at:]])

    def targets(self, name) -> list[Element]:
        return [e for e in self.elements.values() if e.name == name or e.group == name]

    def span(self, d, busy) -> tuple[int, int]:
        f0 = self.scene.frame(d.get("at", 0))
        if not isinstance(d.get("for"), (int, float)) or d["for"] <= 0:
            raise Bad('"for" is the move\'s length in seconds')
        f1 = min(f0 + max(1, round(d["for"] * FPS)), self.scene.frames - 1)
        if f1 <= f0:
            raise Bad("it starts on the scene's last frame")
        if f0 < busy:
            raise Bad(f"it starts at {f0 / FPS:.2f} s, before the element's move until {busy / FPS:.2f} s ends: write an element's moves in "
                      "the order of their time, and two at once as one move")
        return f0, f1

    def on_move(self, n, d):
        name, to, frm = d["move"], d.get("to"), d.get("from")
        allowed = CAMERA if name == "camera" else PROPS
        if not isinstance(to, dict) or not to or not isinstance(frm or {}, dict):
            raise Bad(f'"to" (and "from") is an object of {", ".join(sorted(allowed))}')
        for k, val in [*to.items(), *(frm or {}).items()]:
            if k not in allowed:
                raise Bad(f"no {k}; it moves {', '.join(sorted(allowed))}")
            if isinstance(val, bool) or not isinstance(val, (int, float)):
                raise Bad(f"{k} is a number, not {val!r}")
            if k == "zoom" and not 5 <= val <= 2000:
                raise Bad(f"zoom is a percentage from 5 to 2000, 100 being the whole frame, not {val:g}")
        if name == "camera":
            f0, f1 = self.span(d, self.camera_busy)
            start = {**self.camera, **(frm or {})}
            end = {**start, **to}
            self.turn(start, end)
            if frm and self.camera_moves and f0 == self.camera_busy and start != self.camera:
                raise Bad("the camera's move before ends on that frame elsewhere: leave out from")
            if frm and not self.camera_moves and not self.continued:
                self.camera_first = dict(start)
            self.camera_moves.append((n, f0, f1, start if start != self.camera else None, end, d.get("ease")))
            self.camera, self.camera_busy = end, f1
            return
        els = self.targets(name)
        if not els:
            raise Bad(f"nothing on the stage is called {name}: {', '.join([*self.groups, *self.elements]) or 'nothing is placed'}")
        whole = self.groups.get(name)
        if whole and "rotation" in {*to, *(frm or {})}:
            raise Bad(TURNS)
        if whole and not whole["scale"]:
            raise Bad("it left the stage at scale 0")
        if whole:      # what has left the drawing by then stays out of its move
            els = [e for e in els if e.end is None or self.scene.frame(d.get("at", 0)) < e.end]
        f0, f1 = self.span(d, max((e.busy for e in els), default=0))
        begin = {**whole, **{k: v for k, v in (frm or {}).items() if k in whole}} if whole else None
        finish = {**begin, **{k: v for k, v in to.items() if k in whole}} if whole else None
        for e in els:
            if whole and e.start > f0:      # it joins later, where the drawing will stand
                if e.start < f1 or e.moves:
                    raise Bad(f"{e.name} enters at {e.start / FPS:.2f} s: bring it in before the drawing moves or after, and write the lines in the "
                              "order of their time")
                if e.parent is None:
                    e.state = {**self.carried(e, e.state, whole, finish), "alpha": e.state["alpha"]}
                    e.first = dict(e.state)
                continue
            if f0 < e.start or (e.end is not None and f0 >= e.end):
                raise Bad(f"{e.name} is not on the stage at {f0 / FPS:.2f} s")
            if any(f0 < f <= f1 for _, f, _ in e.swaps):
                raise Bad(SWAPPING)
            if whole and e.parent is None:
                start, end = self.carried(e, e.state, whole, begin), self.carried(e, e.state, whole, finish)
            elif whole:
                start, end = dict(e.state), dict(e.state)
            else:
                start = {**e.state, **(frm or {})}
                end = {**start, **to}
            start["alpha"] = (frm or {}).get("alpha", start["alpha"])
            end["alpha"] = to.get("alpha", start["alpha"])
            self.turn(start, end)
            if frm and not e.moves and not e.carried_over:      # it stands where its first move starts
                e.first = {**start, "alpha": start["alpha"] if start["scale"] else 0.0}
            elif start != e.state and e.moves and f0 == e.busy:
                raise Bad("its move before ends on that frame elsewhere: leave out from")
            stop = min(f1, e.end - 1) if e.end is not None else f1
            if start != end or start != e.state:
                e.moves.append((n, f0, max(stop, f0 + 1), start, end, d.get("ease")))
            e.state, e.busy = end, f1
        if whole:
            self.groups[name] = finish

    @staticmethod
    def turn(a, b):
        if abs(b["rotation"] - a["rotation"]) >= 180:
            raise Bad("AniCraft turns the short way round: write a turn of 180° or more as two moves")

    @staticmethod
    def carried(e: Element, s: dict, a: dict, b: dict) -> dict:
        """The state of a part when the whole drawing goes from a to b."""
        k = b["scale"] / a["scale"] if a["scale"] else b["scale"]
        ox, oy = (v * e.scale for v in e.offset)
        return {**s, "x": b["x"] + k * (s["x"] + ox - a["x"]) - ox, "y": b["y"] + k * (s["y"] + oy - a["y"]) - oy, "scale": s["scale"] * k}

    def on_swap(self, n, d):
        els = self.targets(d["swap"])
        if len(els) != 1:
            raise Bad(f"one element or part is swapped at a time: {', '.join(e.name for e in els) or 'nothing has that name'}")
        e, f = els[0], self.scene.frame(d.get("at"))
        to = str(d.get("to"))
        file = self.file(to) if to.endswith(".svg") else self.need(to)
        if file.suffix.lower() != ".svg":
            raise Bad("a drawing is swapped for a drawing (SVG)")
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

    def followed(self, els) -> list[Element]:
        """These and every part that follows one of them."""
        names = {e.name for e in els}
        while more := {e.name for e in self.elements.values() if e.parent in names} - names:
            names |= more
        return [self.elements[x] for x in names]

    def leave(self):
        """What ended at scale 0 or alpha 0 is taken off the stage, with what follows it."""
        for e in self.elements.values():
            if e.end is None and e.moves and not (e.state["scale"] and e.state["alpha"]):
                family = self.followed([e])      # a part faded out leaves what follows it where it is, seen
                if (len(family) == 1 or not e.state["scale"]) and all(x.busy <= e.busy and not any(f > e.busy for _, f, _ in x.swaps) for x in family):
                    for x in family:
                        x.end, x.gone = min(x.end or self.scene.frames, e.busy + 1), True

    def on_cmd(self, n, d, early):
        if not isinstance(d.get("params", {}), dict):
            raise Bad('"params" is an object')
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

    def on_text(self, n, d):
        lid, sc = str(d["text"]), self.scene
        card = self.cards.get(lid)
        if not card or not card.get("type"):
            raise Bad(f"no typed card for {lid} under {sc.video / 'text'} (tools/text_cards.py)")
        if lid not in sc.voice:
            raise Bad(f"no {lid} in the voice")
        w, h = card["size"]
        # a card's corner on a whole pixel, or its letters blur
        x = round(float(d.get("x", card["x"])) - w / 2) + w / 2
        y = round(float(d.get("y", card["y"])) - h / 2) + h / 2
        box = Image.open(card["dir"] / card["file"]).getchannel("A").getbbox() or (0, 0, w, h)
        left, top = x - w / 2, y - h / 2
        if left + box[0] < SAFE[0] or top + box[1] < SAFE[1] or left + box[2] > SAFE[2] or top + box[3] > SAFE[3]:
            raise Bad(f"its letters lie at x {left + box[0]:.0f}–{left + box[2]:.0f}, y {top + box[1]:.0f}–{top + box[3]:.0f}, outside the safe area "
                      f"x {SAFE[0]}–{SAFE[2]}, y {SAFE[1]}–{SAFE[3]} (rules/REELS-FORMAT.md §2)")
        begin = sc.frame(d.get("at", max(0.0, sc.voice[lid][0])))
        spoken = min(sc.frames, round(sc.voice[lid][1] * FPS))
        end = sc.frame(d["until"], "until") if "until" in d else sc.frames
        if end < spoken - 1:
            raise Bad(f"it leaves at {end / FPS:.2f} s, while its line is spoken until {spoken / FPS:.2f} s (rules/ARABIC-TEXT.md §5)")
        steps = sorted((card["dir"] / card["type"]["dir"]).glob("*.png"))
        room = max(1, min(round(card["type"].get("max_type_s", 0.8) * FPS), spoken - begin))
        if len(steps) > room:      # a line spoken faster than its steps: the typing ends with the voice
            steps = [steps[round((i + 1) * len(steps) / room) - 1] for i in range(room)]
        self.texts.append({"n": n, "id": lid, "x": x, "y": y, "start": begin, "end": end, "steps": steps, "card": card,
                           "each": max(1, min(card["type"]["max_frames_per_step"], room // len(steps)))})

    # what is looked at

    def moments(self) -> list[int]:
        last, found = self.scene.frames - 1, {0, self.scene.frames - 1}
        for e in self.elements.values():
            found |= {e.start} | {f for _, f, _ in e.swaps}
            for _, f0, f1, *_ in e.moves:
                found |= {(f0 + f1) // 2, f1}
        for _, f0, f1, *_ in self.camera_moves:
            found |= {(f0 + f1) // 2, f1}
        for t in self.texts:
            found.add(t["start"] + len(t["steps"]) * t["each"])
        kept: list[int] = []
        for f in sorted(min(f, last) for f in found):
            if kept and f - kept[-1] < 5 and kept[-1] != 0:
                kept[-1] = f
            elif not kept or f != kept[-1]:
                kept.append(f)
        return kept


# ---------- carrying it out ----------

class Builder:
    def __init__(self, plan: Plan, ani: AniCraft):
        self.p, self.a, self.s = plan, ani, plan.scene
        self.top = None
        self.refused: list[tuple[int, Refused]] = []
        self.lost: set[str] = set()      # elements a refused step left half made
        self.notes: list[str] = []
        self.names: dict[str, dict] = {}

    def guard(self, line: int, name: str | None, fn, *args):
        """Runs one line's steps; a refused step ends that line, and the others go on, so one build shows every fault."""
        if name in self.lost:
            return
        self.a.line = line
        try:
            fn(*args)
        except Refused as e:
            self.refused.append((line, e))
            if name:
                self.lost.add(name)

    def layer(self, name: str) -> int:
        if self.top is not None:
            self.a.run("layer.select", layer=self.top)
        self.top = self.a.run("layer.new", name=name)["layer"]
        return self.top

    def key(self, layer: int, frame: int):
        self.a.run("timeline.goto", frame=frame)
        self.a.run("timeline.insert_keyframe", layer=layer, frame=frame)
        self.a.run("layer.select", layer=layer, select=True)

    def put(self, e: Element):
        a = self.a
        e.layer = self.layer(e.name)
        got = a.run("file.import_to_library", path=str(e.file), name=e.name) if e.file.suffix.lower() == ".svg" \
            else a.run("file.import_to_library", path=str(e.file))
        if got.get("skipped"):
            self.notes.append(f"{e.name}: AniCraft did not take in from the drawing: " + ", ".join(f"{k} ×{v}" for k, v in got["skipped"].items()))
        if e.start:
            a.run("timeline.insert_blank_keyframe", layer=e.layer, frame=e.start)
        a.run("timeline.goto", frame=e.start)
        a.run("layer.select", layer=e.layer)
        if e.size:
            e.scale = e.size / max(got["width"], got["height"])
        if "symbol" in got:
            e.symbol = got["symbol"]
            a.run("library.place", symbol=e.symbol, x=e.home[0], y=e.home[1])
        else:      # a picture becomes a symbol, so that it turns, grows and moves about its centre
            a.run("library.place", bitmap=got["bitmap"], x=e.home[0], y=e.home[1])
            e.symbol = a.run("modify.convert_to_symbol", name=e.name)["symbol"]
        if e.scale != 1:
            a.run("element.set_transform", sx=e.scale, sy=e.scale)
        if any(e.offset):
            a.run("modify.transformation_point", x=e.home[0] + e.offset[0] * e.scale, y=e.home[1] + e.offset[1] * e.scale)
        if "filters" in e.extra or "blend" in e.extra:
            a.run("symbol.set_kind", kind="movie_clip")      # a graphic symbol takes neither
            if "filters" in e.extra:
                a.run("element.set_filters", filters=e.extra["filters"])
            if "blend" in e.extra:
                a.run("element.set_blend", mode=e.extra["blend"])
        if "depth" in e.extra:
            a.run("layer.set_depth", layer=e.layer, depth=e.extra["depth"])

    def set(self, e: Element, state: dict, was: dict):
        if any(state[k] != was[k] for k in ("x", "y", "scale", "rotation")):
            self.a.run("element.set_transform", **e.place(state))
        if state["alpha"] != was["alpha"]:
            self.a.run("element.set_alpha", alpha=state["alpha"])

    def follow(self, e: Element):
        self.a.run("timeline.goto", frame=e.start)      # its parent shows and has not moved yet, so its keys stay its own
        self.a.run("layer.set_parent", parent=self.p.elements[e.parent].layer, layer=e.layer)

    def settle(self, e: Element):
        if e.first != e.rest:
            self.a.run("timeline.goto", frame=e.start)
            self.a.run("layer.select", layer=e.layer, select=True)
            self.set(e, e.first, e.rest)
        if e.end is not None and e.end < self.s.frames:
            self.a.run("timeline.insert_blank_keyframe", layer=e.layer, frame=e.end)

    def move(self, e: Element, f0: int, f1: int, start: dict, end: dict, ease, was: dict):
        self.key(e.layer, f0)
        self.set(e, start, was)
        self.key(e.layer, f1)
        self.set(e, end, start)
        self.a.run("timeline.create_tween", layer=e.layer, frame=f0, **({"easing": ease} if ease else {}))

    def swap(self, e: Element, frame: int, file: Path):
        symbol = self.a.run("file.import_to_library", path=str(file), name=file.parent.name)["symbol"]
        self.key(e.layer, frame)
        self.a.run("element.swap_symbol", symbol=symbol)

    def text(self, t: dict):
        a = self.a
        t["layer"] = self.layer(t["id"])
        items = []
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

    def film(self):
        """The camera layer, its first state, and the texts fixed to the screen."""
        self.a.run("layer.select", layer=self.top)
        self.cam = self.a.run("camera.add")["layer"]
        if self.p.camera_first != REST:
            self.a.run("camera.set", frame=0, **self.p.camera_first)
        for t in self.p.texts:
            if "layer" in t:
                self.a.run("layer.set_attached", layer=t["layer"], attached=True)

    def shoot(self, f0, f1, start, end, ease):
        self.a.run("timeline.insert_keyframe", layer=self.cam, frame=f0)
        if start:
            self.a.run("camera.set", frame=f0, **start)
        self.a.run("timeline.insert_keyframe", layer=self.cam, frame=f1)
        self.a.run("camera.set", frame=f1, **end)
        self.a.run("timeline.create_tween", layer=self.cam, frame=f0, **({"easing": ease} if ease else {}))

    def names_in(self, v):
        if isinstance(v, dict):
            return {k: self.names_in(x) for k, x in v.items()}
        if isinstance(v, list):
            return [self.names_in(x) for x in v]
        if isinstance(v, str) and v.startswith("@"):
            name, _, what = v[1:].partition("#")
            e = self.p.elements.get(name) or next((t for t in self.p.texts if t["id"] == name), None)
            if name == "camera":
                return self.cam
            if e is None:
                got = self.names.get(name, {})
                return got.get(what) if what else next((got[k] for k in ("layer", "symbol", "bitmap") if k in got), None)
            return e.symbol if what == "symbol" else e.layer if isinstance(e, Element) else e.get("layer")
        return v

    def command(self, d: dict):
        got = self.a.run(d["cmd"], **self.names_in(d.get("params") or {}))
        if d.get("as"):
            self.names[d["as"]] = got

    def build(self):
        p, a, frames = self.p, self.a, self.s.frames
        a.run("file.new", width=W, height=H, fps=FPS)
        if p.background:
            self.guard(0, None, lambda: a.run("doc.set_stage", background=p.background))
        a.run("timeline.insert_frame", frame=frames - 1)      # every layer made after this one is as long as the scene
        els = list(p.elements.values())
        depth = lambda e: 1 + depth(p.elements[e.parent]) if e.parent else 0
        for e in els:
            self.guard(0, e.name, self.put, e)
        for e in sorted((e for e in els if e.parent), key=depth):
            self.guard(0, e.name, self.follow, e)
        for t in p.texts:
            self.guard(t["n"], t["id"], self.text, t)
        if p.camera_moves or p.camera_first != REST or "@camera" in json.dumps([d for *_, d in p.commands]):
            self.guard(0, "camera", self.film)
        for n, early, d in p.commands:
            if early:
                self.guard(n, None, self.command, d)
        for e in sorted(els, key=depth, reverse=True):      # a part before the part it follows, which has not moved yet
            self.guard(0, e.name, self.settle, e)
            was = e.first
            for f0, (n, *step) in sorted([(m[1], m) for m in e.moves] + [(w[1], w) for w in e.swaps], key=lambda x: (x[0], len(x[1]))):
                if len(step) == 2:
                    self.guard(n, e.name, self.swap, e, *step)
                else:
                    _, f1, start, end, ease = step
                    self.guard(n, e.name, self.move, e, f0, f1, start, end, ease, was)
                    was = end
        for n, f0, f1, start, end, ease in p.camera_moves:
            self.guard(n, "camera", self.shoot, f0, f1, start, end, ease)
        for n, early, d in p.commands:
            if not early:
                self.guard(n, None, self.command, d)


# ---------- looking at it ----------

def end_state(plan: Plan) -> dict:
    """What is on the stage on the last frame, for the scene that follows."""
    video = plan.scene.video
    shown = [e for e in plan.elements.values() if not e.gone and (e.end is None or e.end >= plan.scene.frames)]
    return {"scene": plan.scene.sid, "background": plan.background, "camera": plan.camera,
            "groups": {k: v for k, v in plan.groups.items() if any(e.group == k for e in shown)},
            "elements": [{"name": e.name, "file": os.path.relpath(e.shows, video), "home": e.home, "scale": e.scale, "offset": e.offset,
                          "parent": e.parent, "group": e.group, "state": e.state, "extra": e.extra}
                         for e in shown]}


def look_sheet(plan: Plan, small: list[Path], out: Path) -> list[int]:
    """The last frame of the scene before, then this scene's moments, at the size a phone shows them."""
    picks = [(f"{f / FPS:.2f} s (f{f})", small[f]) for f in plan.moments()]
    before = plan.scene.before and plan.scene.video / "scenes" / plan.scene.before / "qa" / "last.png"
    if before and before.is_file():
        picks.insert(0, (f"{plan.scene.before} ended", before))
    cols = min(6, len(picks))
    rows = math.ceil(len(picks) / cols)
    sheet = Image.new("RGB", (cols * (TILE[0] + 12) + 12, rows * (TILE[1] + 34) + 12), "#1A1225")
    d = ImageDraw.Draw(sheet)
    for i, (label, p) in enumerate(picks):
        x, y = 12 + (i % cols) * (TILE[0] + 12), 12 + (i // cols) * (TILE[1] + 34)
        with Image.open(p) as im:
            sheet.paste(im.convert("RGB").resize(TILE, Image.LANCZOS), (x, y))
        d.text((x, y + TILE[1] + 8), label, fill="#FFFDF9")
    sheet.save(out)
    return plan.moments()


def contrast(plan: Plan, ani: AniCraft, folder: Path) -> tuple[list[str], list[str]]:
    """Each card's colours on what is really behind it at every moment of the scene while its line is up, the texts hidden."""
    texts = [t for t in plan.texts if "layer" in t]
    for t in texts:
        ani.run("layer.toggle_visible", layer=t["layer"], on=False)
    shots: dict[int, Image.Image] = {}
    lines, fails = [], []
    for t in texts:
        c, found = t["card"], []
        card = Image.open(c["dir"] / c["file"]).convert("RGBA")
        x, y = round(t["x"] - card.width / 2), round(t["y"] - card.height / 2)
        mask = letters_mask(card, x, y)
        box = mask.getbbox()
        typed = min(t["start"] + len(t["steps"]) * t["each"], t["end"] - 1)
        for f in sorted({typed, t["end"] - 1, *(m for m in plan.moments() if typed < m < t["end"])}):
            if f not in shots:
                ani.run("file.export_png", path=str(folder / f"{f}.png"), frame=f, confirm=True)
                with Image.open(folder / f"{f}.png") as im:
                    shots[f] = im.convert("RGB")
            for label in ("ink", "accent") if "{" in c["text"] else ("ink",):
                found.append((*worst(shots[f].crop(box), None, rgb(c[label]), mask.crop(box)), label, f))
        ratio, behind, label, f = min(found)
        line = f"{t['id']}: {label} {c[label]} at worst {ratio:.2f}:1, on {hexc(behind)} at {f / FPS:.2f} s"
        if ratio < CONTRAST:
            fails.append(f"FAIL contrast {line}, under {CONTRAST}:1: another place, or another colour in text/cards-v<k>.json")
        else:
            lines.append(line)
    return lines, fails


def cmd_build(a) -> int:
    if a.look and len(a.scenes) > 1:
        die("--look names moments of one scene")
    order = Scene(a.video, a.scenes[0]).order
    todo = [Scene(a.video, sid) for sid in sorted(dict.fromkeys(a.scenes), key=lambda s: order.index(s) if s in order else -1)]
    try:
        looks = [todo[0].frame(float(x) if re.fullmatch(r"[\d.]+", x) else x, "--look") for x in a.look.split(",")] if a.look else []
    except Bad as e:
        die(str(e))
    ends, stopped, failed = {}, set(), []

    def ready(sc: Scene) -> Plan | None:
        """The scene's plan, or None once what stops it is printed."""
        began, script = time.time(), sc.dir / "scene.jsonl"
        if not script.is_file():
            print(f"FAIL {sc.sid}: no {script}")
        else:
            plan = Plan(sc, script, ends)
            ends[sc.sid] = end_state(plan)
            if plan.continued in stopped:
                print(f"FAIL {sc.sid} waits: it continues {plan.continued}, which was not built")
            elif plan.errors:
                print(f"FAIL {sc.sid}: {len(plan.errors)} lines to correct in {script}; it was not built")
                print("\n".join(sorted(plan.errors, key=lambda e: int(re.match(r"line (\d+)", e).group(1)))))
                record.log_time(sc.video, f"scene.py build {sc.sid}: the script", began, False)
            else:
                return plan
        stopped.add(sc.sid)

    for sc in [sc for sc in todo if ready(sc)]:      # every script is read before AniCraft starts, then each again
        ends.clear()                                 # from how the scene before it was built just now
        if not (plan := ready(sc)):
            continue
        try:
            built, passed = build(sc, plan, looks, a.full)
        except (SystemExit, Exception) as e:  # noqa: BLE001 - one scene that stops must not hide the others
            print(e if isinstance(e, SystemExit) else f"{type(e).__name__}: {e}")
            built = passed = False
        sys.stdout.flush()
        if not built:
            stopped.add(sc.sid)
        elif not passed:
            failed.append(sc.sid)
    bad = [sc.sid for sc in todo if sc.sid in stopped or sc.sid in failed]
    if len(todo) > 1:
        print(f"{len(todo) - len(bad)} of {len(todo)} scenes ok" + (f"; FAIL {', '.join(bad)}" if bad else ""))
    return 1 if bad else 0


def build(sc: Scene, plan: Plan, looks: list[int], everything: bool) -> tuple[bool, bool]:
    """One scene in AniCraft: whether it was built, so that the next can continue it, and whether its checks passed."""
    began = time.time()
    for d in ("qa", "renders"):
        (sc.dir / d).mkdir(parents=True, exist_ok=True)
    ani = AniCraft()
    b = Builder(plan, ani)
    b.build()
    run = sc.dir / "scene-run.json"
    if b.refused:
        print(f"FAIL {sc.sid}: AniCraft refused {len(b.refused)} steps; nothing was saved")
        for line, e in b.refused:
            print(f"line {line or '-'}: {e.command} {json.dumps(e.params, ensure_ascii=False)}\n    {e.message}\n    takes {ani.params_of(e.command)}")
            record.failed(sc.video, "AniCraft", e.command, e.params, e.message, sc.sid)
        run.write_text(json.dumps(ani.steps, ensure_ascii=False, indent=1), encoding="utf-8")
        ani.close()
        record.log_time(sc.video, f"scene.py build {sc.sid}: {len(b.refused)} steps refused", began, False)
        return False, False

    ani.line = 0
    ani.run("file.save", path=str(sc.dir / "scene.anicraft"), confirm=True)
    built, laps = len(ani.steps), [time.time()]
    tmp = sc.dir / "tmp"      # the frames the checks read, gone when they are done
    shutil.rmtree(tmp, ignore_errors=True)
    small, shots = tmp / "small", tmp / "text"
    for folder in (small, shots):
        folder.mkdir(parents=True)
    results = [ani.run("file.export_png_sequence", dir=str(small), scale=SMALL, confirm=True)]
    laps.append(time.time())
    moments = plan.moments()
    wanted = moments if everything else [min(f, sc.frames - 1) for f in looks]
    for old in (sc.dir / "renders").glob("f[0-9]*.png"):
        old.unlink()
    full = [sc.dir / "renders" / f"f{f:03d}.png" for f in wanted]
    results += [ani.run("file.export_png", path=str(p), frame=f, confirm=True) for f, p in zip(wanted, full)]
    laps.append(time.time())
    lines, fails = contrast(plan, ani, shots)
    ani.close()
    run.write_text(json.dumps(ani.steps, ensure_ascii=False, indent=1), encoding="utf-8")

    frames = sorted(small.glob("*.png"), key=frame_key)
    if any(r.get("left_out") for r in results):
        fails.append("FAIL left_out: AniCraft drew a frame in part, past its work limit: unpack nested symbols, or repeat less")
    if len(frames) != sc.frames:
        fails.append(f"FAIL count: {len(frames)} frames, the voice gives {sc.frames}: a command made a layer longer")
    else:
        found, measured = look_checks(frames)
        lines.append(measured)
        lines += [f"ALLOWED {key} ({plan.allow[key]}): {msg}" for key, msg in found if key in plan.allow]
        fails += [f"FAIL {key}: {msg}" for key, msg in found if key not in plan.allow]
        look_sheet(plan, frames, sc.dir / "qa" / "look.png")
        with Image.open(frames[-1]) as im:
            im.convert("RGB").save(sc.dir / "qa" / "last.png")
        (sc.dir / "end.json").write_text(json.dumps(end_state(plan), ensure_ascii=False, indent=1), encoding="utf-8")
    shutil.rmtree(tmp)
    laps = [began, *laps, time.time()]
    took = ", ".join(f"{name} {b - a:.1f} s" for name, a, b in zip(("build", "small frames", "full-size moments", "checks"), laps, laps[1:]))
    report = [f"{'FAIL' if fails else 'ok'} {sc.sid}: {sc.frames} frames, {len(plan.elements)} elements, {len(plan.texts)} texts, {built} steps", *b.notes, *lines, *fails, f"look: {sc.dir / 'qa' / 'look.png'} ({len(moments)} moments: "
              + ", ".join(f"{f / FPS:.2f}" for f in moments) + ")", *(f"full size: {p}" for p in full), f"took: {took}"]
    (sc.dir / "qa" / "report.txt").write_text("\n".join(report) + "\n", encoding="utf-8")
    print("\n".join(report))
    record.passed(sc.video, "AniCraft", sc.sid, [(s["cmd"], s["params"]) for s in ani.steps if "error" not in s])
    record.log_time(sc.video, f"scene.py build {sc.sid}{' --full' if everything else ''}: " + (f"{len(fails)} fail" if fails else "ok"), began, not fails)
    return len(frames) == sc.frames, not fails


def cmd_export(a) -> int:
    began, video = time.time(), Path(a.video).expanduser().resolve()
    timings = json.loads((video / "voice" / "timings.json").read_text(encoding="utf-8"))
    order, bad = list(timings["scenes"]), []
    names = [s for s in order if s in a.scenes] if a.scenes else order
    if gone := [s for s in a.scenes if s not in order] + [s for s in names if not (video / "scenes" / s / "scene.anicraft").is_file()]:
        die(f"not built yet: {', '.join(gone)}")
    runs = []      # neighbours are seen in one preview, as the reel plays them
    for sid in names:
        if runs and order.index(sid) == order.index(runs[-1][-1]) + 1:
            runs[-1].append(sid)
        else:
            runs.append([sid])
    if a.out and len(runs) > 1:
        die("--out is one preview, of scenes that follow each other")
    for sid in names:
        sc = Scene(a.video, sid)
        doc, out = sc.dir / "scene.anicraft", sc.dir / "frames"
        out.mkdir(exist_ok=True)
        files = sorted(out.glob("*.png"), key=frame_key)
        if len(files) != sc.frames or min(f.stat().st_mtime for f in files) < doc.stat().st_mtime:
            for old in files:
                old.unlink()
            ani = AniCraft(str(doc))
            left_out = ani.run("file.export_png_sequence", dir=str(out), confirm=True).get("left_out")
            ani.close()
            files = sorted(out.glob("*.png"), key=frame_key)
            if left_out:
                bad.append(f"FAIL {sid}: AniCraft drew a frame in part (left_out)")
        sizes = {Image.open(f).size for f in files}
        if len(files) != sc.frames or sizes != {(W, H)}:
            bad.append(f"FAIL {sid}: {len(files)} frames of {sorted(sizes)}, the voice gives {sc.frames} of {W}×{H}")
        else:
            print(f"ok {sid}: {len(files)} frames in {out}")
    for run in runs if not bad else []:
        first = Scene(a.video, run[0])
        default = first.dir / "qa" / "preview.mp4" if len(run) == 1 else \
            video / "renders" / ("preview.mp4" if run == order else f"preview-{run[0]}-{run[-1]}.mp4")
        sound = Path(first.audio).expanduser()
        sound = sound if sound.is_file() else video / "voice" / sound.name
        print(preview(video, run, Path(a.out).expanduser() if a.out else default, sound, first.start))
    print("\n".join(bad) or f"ok in {time.time() - began:.0f} s")
    record.log_time(video, "scene.py export " + " ".join(a.scenes or ["(all)"]), began, not bad)
    return 1 if bad else 0


# ---------- what a scene is built from ----------

def cmd_brief(a) -> int:
    began, asked = time.time(), [Scene(a.video, sid) for sid in dict.fromkeys(a.scenes)]
    v = asked[0].video
    scenes, script = newest(v / "script", "scenes"), newest(v / "script", "script")
    text = scenes.read_text(encoding="utf-8") if scenes else ""
    words = {c[0]: c[1] for c in parse_script(script.read_text(encoding="utf-8"))[0]} if script else {}
    head = re.split(r"^###\s+S\d{2,3}\b", text, maxsplit=1, flags=re.M)[0]
    out = [ln.strip() for ln in head.splitlines() if re.match(r"\s*-\s*\*\*(النظام المختار|الهوية)\*\*", ln)]      # what the scenes share, once
    for name in ("scenes/model.md", "learned.md"):
        f = v / name
        if f.is_file():
            kept = f.read_text(encoding="utf-8").strip()
            out += ["", f"## {name}", "nothing was refused yet" if kept == record.HEAD.strip() else kept]
    cards = cards_of(v)
    icons = set(re.findall(r"^\|\s*(N\d{2,3})\s*\|[^|]*أيقونة", text, flags=re.M))      # an icon is in its drawing
    for sc in asked:
        out += ["", *of_scene(sc, text, words, cards, icons, {x.sid for x in asked})]
    print("\n".join(out).strip())
    record.log_time(v, f"scene.py brief {' '.join(sc.sid for sc in asked)}", began, True)
    return 0


def of_scene(sc: Scene, text: str, words: dict, cards: dict, icons: set, asked: set) -> list[str]:
    """What one scene is built from."""
    v, sid = sc.video, sc.sid
    out = [f"# {sid}: {sc.frames} frames, {sc.length:.2f} s, from {sc.start:.2f} s of the reel; script: {sc.dir / 'scene.jsonl'}"]
    m = re.search(rf"^###\s+{sid}\b.*?(?=^#{{1,3}}\s|\Z)", text, flags=re.M | re.S)
    card = m.group(0).strip() if m else ""
    out += [card, "", f"## {sid}: lines (seconds of the scene)"]
    for lid, (b, e) in sc.voice.items():
        if -0.02 <= b < sc.length - 0.02:
            c = cards.get(lid)
            out.append(f"{lid} {max(b, 0):.2f}–{min(e, sc.length):.2f}: {words.get(lid, '')}"
                       + (f" [card {c['size'][0]}×{c['size'][1]}, at {c['x']:g},{c['y']:g}, ink {c['ink']}, accent {c['accent']}]" if c else " [no card]"))
    out += ["", f"## {sid}: drawings"]
    for need in sorted(set(re.findall(r"\bN\d{2,3}\b", card)) - icons):
        d = v / "vectors" / need
        rig = d / "rig" / "anicraft" / "split.json"
        if rig.is_file():
            s = json.loads(rig.read_text(encoding="utf-8"))
            parts = [f"{need}.{p['part']} (pivot {p['pivot'][0]:g},{p['pivot'][1]:g}" + (f", follows {p['parent']})" if p["parent"] else ")") for p in s["layers_bottom_to_top"]]
            out.append(f"{need}: {s['artboard']['width']:g}×{s['artboard']['height']:g}, bottom to top: "
                       + ", ".join(([f"{need}.static"] if s.get("static") else []) + parts))
        else:
            out.append(f"{need}: one piece" if any(d.glob("chosen.*")) else f"{need}: no drawing yet in {d}")
        picture = next((p for p in (d / f"drawing-{sid}.png", d / "drawing.png", d / "chosen.png") if p.is_file()), None)
        if picture:
            out.append(f"  picture: {picture}")
        pick = d / "pick.json"
        for view in json.loads(pick.read_text(encoding="utf-8")).get("scenes", []) if pick.is_file() else []:
            if view["scene"] == sid:
                out.append("  drawn for this scene: " + json.dumps({k: x for k, x in view.items() if k != "scene"}, ensure_ascii=False))
    if sc.before:
        end = v / "scenes" / sc.before / "end.json"
        out += ["", f"## {sid}: how {sc.before} ended"]
        if end.is_file():
            e = json.loads(end.read_text(encoding="utf-8"))
            show = lambda s: ", ".join(f"{k} {round(x, 2):g}" for k, x in s.items())
            out += [f"background {e['background']}; camera {show(e['camera'])}; last frame: {end.parent / 'qa' / 'last.png'}",
                    *(f"{x['name']}: {show(x['state'])}" for x in e["elements"])]
        else:
            out.append("as its script, written with this one, leaves it" if sc.before in asked else f"no {end}: it is not built yet")
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name, fn in (("brief", cmd_brief), ("build", cmd_build)):
        p = sub.add_parser(name)
        p.add_argument("video"); p.add_argument("scenes", nargs="+", metavar="scene")
        p.set_defaults(fn=fn)
    p.add_argument("--full", action="store_true", help="every moment at full size, in renders/ (the last round)")
    p.add_argument("--look", help="moments to see at full size, in seconds: 1.2,3.4")
    p = sub.add_parser("export")
    p.add_argument("video"); p.add_argument("scenes", nargs="*"); p.add_argument("--out", help="the preview's file")
    p.set_defaults(fn=cmd_export)
    a = ap.parse_args()
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
