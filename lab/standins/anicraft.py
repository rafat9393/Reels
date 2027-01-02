"""A stand-in for anicraft-cli, as far as the tools use it: one layer above another, a drawing on each, keys and the tweens between them, what
is carried by another, depths under a camera, and clips. It draws the scene from the steps that it was given alone, so a scene that it shows
otherwise than its plan (tools/lib/view.py) was built otherwise than it was planned. What it says of AniCraft is what the tools count on; that
AniCraft does so is not shown by it."""
from __future__ import annotations

import json
import math
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import hooks
from PIL import Image
from pictures import back, put, times

VERSION = "0.3.0"
FOCAL = 1000
# what each command takes, as the program's own `commands` lists it
COMMANDS = {"file.new": "{width, height, fps}", "file.save": "{path, confirm}", "file.export_png": "{path, frame, scale?, confirm}", "file.export_png_sequence": "{dir, scale?, confirm}",
            "file.import_to_library": "{path, name?}", "file.drop": "{paths, to}", "doc.set_stage": "{background}", "layer.new": "{name}", "layer.select": "{layer, select?}", "layer.delete": "{layer}",
            "layer.set_parent": "{layer, parent}", "layer.set_depth": "{layer, depth}", "layer.set_attached": "{layer, attached}", "layer.toggle_visible": "{layer, on}", "timeline.goto": "{frame}",
            "timeline.insert_frame": "{frame}", "timeline.insert_keyframe": "{layer?, frame?}", "timeline.insert_blank_keyframe": "{layer?, frame?}", "timeline.create_tween": "{layer?, frame?, easing?}",
            "library.place": "{symbol | bitmap, x, y}", "element.set_transform": "{x?, y?, sx?, sy?, rotation?}", "element.set_alpha": "{alpha}", "element.set_filters": "{filters}", "element.swap_symbol": "{symbol}",
            "modify.transformation_point": "{x, y}", "modify.convert_to_symbol": "{name, kind}", "symbol.edit": "{symbol}", "symbol.exit": "{all?}", "symbol.set_kind": "{kind, symbol?}",
            "camera.add": "{}", "camera.set": "{frame, x?, y?, zoom?, rotation?}", "ease.save": "{name, easing, replace?}", "ease.info": "{saved}", "ease.delete": "{name}"}
CURVES = json.loads((Path(__file__).parents[2] / "tools" / "lib" / "easings.json").read_text(encoding="utf-8"))      # as AniCraft 0.3.0 says them (ease.info)


def points(easing) -> list[tuple]:
    """An easing as the points of its curve, one after another: a start, then two controls and an end for every piece."""
    if isinstance(easing, dict):
        return [tuple(p) for p in easing["custom"]] if "custom" in easing else [(0, 0), tuple(easing["bezier"][:2]), tuple(easing["bezier"][2:]), (1, 1)]
    if not isinstance(easing, str) or easing not in CURVES:
        raise ValueError(f"no easing {easing!r}")
    return [tuple(p) for p in CURVES[easing]]


def eased(easing, t: float) -> float:
    if easing is None or t in (0, 1):
        return t
    p = points(easing)
    k = next((i for i in range(0, len(p) - 1, 3) if t <= p[i + 3][0]), len(p) - 4)
    at = lambda u, j: (1 - u) ** 3 * p[k][j] + 3 * (1 - u) ** 2 * u * p[k + 1][j] + 3 * (1 - u) * u * u * p[k + 2][j] + u ** 3 * p[k + 3][j]
    low, high = 0.0, 1.0
    for _ in range(30):
        u = (low + high) / 2
        low, high = (u, high) if at(u, 0) < t else (low, u)
    return at(low, 1)


def matrix(e: dict) -> tuple:
    c, s = math.cos(math.radians(e["rotation"])), math.sin(math.radians(e["rotation"]))
    return c * e["sx"], s * e["sx"], -s * e["sy"], c * e["sy"], e["x"], e["y"]


def on(m: tuple, p) -> tuple:
    return m[0] * p[0] + m[2] * p[1] + m[4], m[1] * p[0] + m[3] * p[1] + m[5]


class Timeline:
    """The layers of the scene, or of a clip, from the lowest up."""

    def __init__(self, length: int = 1):
        self.layers, self.length = [], length

    def layer(self, number: int) -> dict:
        if not (found := next((x for x in self.layers if x["id"] == number), None)):
            raise ValueError(f"no layer {number}")
        return found


class Document:
    def __init__(self, file: str | None = None):
        self.library, self.main, self.inside, self.frame, self.now, self.next, self.eases, self.size, self.back = {}, Timeline(), [], 0, None, 1, {}, (1080, 1920), "#FFFFFF"
        if file:
            d = json.loads(Path(file).read_text(encoding="utf-8"))
            self.size, self.back = tuple(d["size"]), d["background"]
            self.library = {int(k): v for k, v in d["library"].items()}
            self.main = self.opened(d["main"])
            for s in self.library.values():
                if "timeline" in s:
                    s["timeline"] = self.opened(s["timeline"])
                if "svg" in s:
                    s["svg"] = s["svg"].encode()

    @staticmethod
    def opened(d: dict) -> Timeline:
        t = Timeline(d["length"])
        t.layers = [{**x, "keys": {int(k): v for k, v in x["keys"].items()}} for x in d["layers"]]
        return t

    def said(self) -> dict:
        t = lambda x: {"length": x.length, "layers": x.layers}
        return {"size": self.size, "background": self.back, "main": t(self.main),
                "library": {k: {**v, **({"timeline": t(v["timeline"])} if "timeline" in v else {}), **({"svg": v["svg"].decode()} if "svg" in v else {})} for k, v in self.library.items()}}

    # ---------- what a frame holds ----------

    @property
    def time(self) -> Timeline:
        return self.library[self.inside[-1]]["timeline"] if self.inside else self.main

    def id(self) -> int:
        self.next += 1
        return self.next

    @staticmethod
    def key(layer: dict, f: int) -> int | None:
        return max((k for k in layer["keys"] if k <= f), default=None)

    def state(self, layer: dict, f: float, length: int) -> dict | None:
        """What a layer holds on a frame, between its keys as their tween has it."""
        if (a := self.key(layer, int(f))) is None or f >= length or not (one := layer["keys"][a]["element"]):
            return None
        b = min((k for k in layer["keys"] if k > a), default=None)
        if "tween" not in layer["keys"][a] or b is None or not (two := layer["keys"][b]["element"]):
            return one
        t = eased(layer["keys"][a]["tween"], (f - a) / (b - a))
        mix = lambda k: one[k] + (two[k] - one[k]) * t
        if "zoom" in one:
            return {**one, **{k: mix(k) for k in ("x", "y", "zoom", "rotation")}}
        turn = (two["rotation"] - one["rotation"] + 180) % 360 - 180      # the short way round
        out = {**one, "sx": mix("sx"), "sy": mix("sy"), "alpha": mix("alpha"), "rotation": one["rotation"] + turn * t, "x": 0, "y": 0}
        (x0, y0), (x1, y1) = on(matrix(one), one["pivot"]), on(matrix(two), two["pivot"])
        px, py = on(matrix(out), one["pivot"])
        return {**out, "x": x0 + (x1 - x0) * t - px, "y": y0 + (y1 - y0) * t - py}

    def placed(self, time: Timeline, layer: dict, f: float) -> tuple | None:
        """A layer's drawing to the stage, carried by what its layer hangs on."""
        mine = self.state(layer, f, time.length)
        if not mine:      # what has left still carries, as it last stood
            last = [k for k in layer["keys"] if layer["keys"][k]["element"] and k <= f] or [k for k in layer["keys"] if layer["keys"][k]["element"]]
            mine = last and layer["keys"][max(last) if max(last) <= f else min(last)]["element"]
            if not mine:
                return None
        m = matrix(mine)
        if layer.get("parent") is None:
            return m
        return times(times(self.placed(time, time.layer(layer["parent"]), f), back(tuple(layer["bound"]))), m)

    def draw(self, f: float, scale: float = 1.0) -> Image.Image:
        frame = Image.new("RGBA", tuple(round(v * scale) for v in self.size), self.back)
        for source, m, alpha, filters in self.shown(f):
            put(frame, source, times((scale, 0, 0, scale, 0, 0), m), alpha, coloured(filters))
        return frame.convert("RGB")

    def shown(self, f: float) -> list[tuple]:
        """All that a frame holds, the farthest first: what, from it to the stage, how opaque, and its filters."""
        camera = next((self.state(x, f, self.main.length) for x in self.main.layers if x.get("camera")), None)
        out = []
        for layer in sorted((x for x in self.main.layers if not x.get("camera") and x.get("visible", True)), key=lambda x: -x.get("depth", 0)):
            if not (e := self.state(layer, f, self.main.length)):
                continue
            m = self.placed(self.main, layer, f)
            if camera and not layer.get("attached"):
                if not (through := self.through(camera, layer.get("depth", 0))):
                    continue
                m = times(through, m)
            out += self.held(e, m, e["alpha"], f)
        return out

    def held(self, e: dict, m: tuple, alpha: float, f: float) -> list[tuple]:
        s = self.library[e["of"]]
        if "timeline" not in s:
            return [(s.get("svg") or s["file"], tuple(round(v, 4) for v in m), alpha, json.dumps(e.get("filters") or []))]
        inner, out = (f - e["since"]) % s["timeline"].length, []
        for layer in s["timeline"].layers:
            if x := self.state(layer, inner, s["timeline"].length):
                out += self.held(x, times(m, self.placed(s["timeline"], layer, inner)), alpha * x["alpha"], inner)
        return out

    def through(self, c: dict, depth: float) -> tuple | None:
        away = FOCAL * 100 / c["zoom"] + depth
        if away < 10:
            return None
        a, k, (w, h) = math.radians(-c["rotation"]), (FOCAL + depth) / away, self.size
        x, y = (-k * mid - FOCAL / away * (at - mid) for mid, at in ((w / 2, c["x"]), (h / 2, c["y"])))
        return times((math.cos(a), math.sin(a), -math.sin(a), math.cos(a), w / 2, h / 2), (k, 0, 0, k, x, y))

    # ---------- its commands ----------

    def selected(self) -> tuple[dict, dict]:
        layer = self.time.layer(self.now)
        k = self.key(layer, self.frame)
        if k is None or not layer["keys"][k]["element"]:
            raise ValueError("nothing is selected")
        if "tween" in layer["keys"][k] and k != self.frame:
            raise ValueError("between two keys of a tween nothing is changed: insert a keyframe")
        return layer, layer["keys"][k]["element"]

    def run(self, command: str, p: dict):
        if command not in COMMANDS:
            raise ValueError(f"unknown command {command}")
        return getattr(self, "on_" + command.replace(".", "_"))(p) or {}

    def on_file_new(self, p):
        self.__init__()
        self.size = p["width"], p["height"]
        self.on_layer_new({"name": "Layer 1"})

    def on_doc_set_stage(self, p):
        self.back = p["background"]

    def on_layer_new(self, p):
        new = {"id": self.id(), "name": p["name"], "keys": {0: {"element": None}}}
        at = next((i + 1 for i, x in enumerate(self.time.layers) if x["id"] == self.now), len(self.time.layers))
        self.time.layers.insert(at, new)
        self.now = new["id"]
        return {"layer": new["id"]}

    def on_layer_select(self, p):
        self.time.layer(p["layer"])
        self.now = p["layer"]

    def on_layer_delete(self, p):
        self.time.layers.remove(self.time.layer(p["layer"]))

    def on_layer_set_parent(self, p):
        layer, parent = self.time.layer(p["layer"]), self.time.layer(p["parent"])
        if not self.state(parent, self.frame, self.time.length):
            raise ValueError(f"{parent['name']} shows nothing on frame {self.frame}")
        layer["parent"], layer["bound"] = parent["id"], self.placed(self.time, parent, self.frame)

    def on_layer_set_depth(self, p):
        self.time.layer(p["layer"])["depth"] = p["depth"]

    def on_layer_set_attached(self, p):
        self.time.layer(p["layer"])["attached"] = p["attached"]

    def on_layer_toggle_visible(self, p):
        self.time.layer(p["layer"])["visible"] = p["on"]

    def on_timeline_goto(self, p):
        self.frame = p["frame"]

    def on_timeline_insert_frame(self, p):
        self.time.length = max(self.time.length, p["frame"] + 1)

    def keyed(self, p, element) -> None:
        layer, f = self.time.layer(p.get("layer", self.now)), p.get("frame", self.frame)
        if f >= self.time.length:
            raise ValueError(f"frame {f} is past the last")
        was = self.key(layer, f)
        if was == f and element == "same":
            return
        held = self.state(layer, f, self.time.length) if element == "same" else None
        tween = {k: v for k, v in layer["keys"][was].items() if k == "tween"} if was not in (None, f) and element == "same" else {}
        layer["keys"][f] = {"element": held and {**held}, **tween}
        layer["keys"] = dict(sorted(layer["keys"].items()))

    def on_timeline_insert_keyframe(self, p):
        self.keyed(p, "same")

    def on_timeline_insert_blank_keyframe(self, p):
        self.keyed(p, None)

    def on_timeline_create_tween(self, p):
        layer = self.time.layer(p.get("layer", self.now))
        easing = p.get("easing")
        if easing is not None:
            points(easing)
        layer["keys"][self.key(layer, p.get("frame", self.frame))]["tween"] = easing

    def on_file_import_to_library(self, p):
        file, n = Path(p["path"]), self.id()
        self.library[n] = {"name": p.get("name", file.stem), **({"svg": file.read_bytes()} if file.suffix == ".svg" else {"file": str(file)})}
        return {"symbol": n}

    def on_file_drop(self, p):
        if len(p["paths"]) > 64:
            raise ValueError("64 files at most")
        out = []
        for path in p["paths"]:
            if not Path(path).is_file():
                raise ValueError(f"no file {path}")
            n = self.id()
            self.library[n] = {"name": Path(path).stem, "file": str(path)}
            out.append({"bitmap": n})
        return {"items": out}

    def on_library_place(self, p):
        layer = self.time.layer(self.now)
        k = self.key(layer, self.frame)
        layer["keys"][k]["element"] = {"of": p.get("symbol", p.get("bitmap")), "x": p["x"], "y": p["y"], "sx": 1, "sy": 1, "rotation": 0, "alpha": 1, "pivot": [0, 0], "since": k}

    def on_element_set_transform(self, p):
        self.selected()[1].update(p)

    def on_element_set_alpha(self, p):
        self.selected()[1]["alpha"] = p["alpha"]

    def on_element_set_filters(self, p):
        self.selected()[1]["filters"] = p["filters"]

    def on_element_swap_symbol(self, p):
        if p["symbol"] not in self.library:
            raise ValueError(f"no symbol {p['symbol']}")
        self.selected()[1].update(of=p["symbol"], since=self.frame)

    def on_modify_transformation_point(self, p):
        e = self.selected()[1]
        e["pivot"] = list(on(back(matrix(e)), (p["x"], p["y"])))

    def on_modify_convert_to_symbol(self, p):
        _, e = self.selected()
        n, t = self.id(), Timeline(1)
        t.layers = [{"id": self.id(), "name": "Layer 1", "keys": {0: {"element": {**e, "x": 0, "y": 0, "since": 0}}}}]
        self.library[n] = {"name": p["name"], "kind": p["kind"], "timeline": t}
        e.update(of=n, since=self.frame)
        return {"symbol": n}

    def on_symbol_edit(self, p):
        self.inside.append(p["symbol"])
        self.now, self.frame = self.time.layers[-1]["id"], 0
        return {"layer": self.now}

    def on_symbol_exit(self, p):
        self.inside, self.now, self.frame = [], self.main.layers[-1]["id"], 0

    def on_symbol_set_kind(self, p):
        self.library[p["symbol"] if "symbol" in p else self.selected()[1]["of"]]["kind"] = p["kind"]

    def on_camera_add(self, p):
        w, h = self.size
        self.main.layers.append({"id": self.id(), "name": "Camera", "camera": True, "keys": {0: {"element": {"x": w / 2, "y": h / 2, "zoom": 100, "rotation": 0}}}})
        return {"layer": self.main.layers[-1]["id"]}

    def on_camera_set(self, p):
        layer = next(x for x in self.main.layers if x.get("camera"))
        if p["frame"] not in layer["keys"]:
            raise ValueError(f"the camera has no key on frame {p['frame']}")
        layer["keys"][p["frame"]]["element"].update({k: p[k] for k in ("x", "y", "zoom", "rotation") if k in p})

    def on_ease_save(self, p):
        points(p["easing"])
        self.eases[p["name"]] = p["easing"]

    def on_ease_info(self, p):
        c = points(self.eases[p["saved"]])
        return {"points": [{"x": c[i][0], "y": c[i][1], "in": list(c[i - 1] if i else c[i]), "out": list(c[i + 1] if i + 1 < len(c) else c[i])} for i in range(0, len(c), 3)]}

    def on_ease_delete(self, p):
        del self.eases[p["name"]]

    def on_file_save(self, p):
        Path(p["path"]).write_text(json.dumps(self.said()), encoding="utf-8")

    def on_file_export_png(self, p):
        self.draw(p["frame"], p.get("scale", 1)).save(p["path"], compress_level=1)

    def on_file_export_png_sequence(self, p):
        """Every frame that is unlike the one before it; of full-size frames, unless LAB_WHOLE is set, no more than three a second, for they are
        many and none of the tools' checks reads them one by one."""
        scale, out, last = p.get("scale", 1), Path(p["dir"]), None
        every = 1 if "scale" in p or os.environ.get("LAB_WHOLE") else 10
        drawn, same = [], {}
        for f in range(self.main.length):
            now = self.shown(f - f % every)
            if now != last:
                drawn.append(f)
            same[f], last = drawn[-1], now
        with ProcessPoolExecutor(os.cpu_count(), initializer=held_by, initargs=(self,)) as pool:
            list(pool.map(one, [(f - f % every, scale, str(out / f"f{f:04d}.png")) for f in drawn], chunksize=4))
        for f, g in same.items():
            if f != g:
                os.link(out / f"f{g:04d}.png", out / f"f{f:04d}.png")
        return {"frames": self.main.length}


HELD: list[Document] = []


def held_by(d: Document) -> None:
    HELD[:] = [d]


def one(asked: tuple) -> None:
    f, scale, out = asked
    HELD[0].draw(f, scale).save(out, compress_level=1)


def coloured(filters: str):
    """A change of colour, near enough to be seen."""
    said = next((x for x in json.loads(filters) if x.get("type") == "adjust_color"), None)
    if not said or not any(said.get(k) for k in ("brightness", "contrast", "saturation", "hue")):
        return None
    from PIL import ImageEnhance

    def change(im: Image.Image) -> Image.Image:
        out = im.convert("RGB")
        for what, by in ((ImageEnhance.Brightness, "brightness"), (ImageEnhance.Contrast, "contrast"), (ImageEnhance.Color, "saturation")):
            out = what(out).enhance(1 + said.get(by, 0) / 100) if said.get(by) else out
        return Image.merge("RGBA", (*out.split(), im.getchannel("A")))
    return change


def serve(document: str | None) -> None:
    d, steps, busy = Document(document), [], 0.0
    print(json.dumps({"ready": True}), flush=True)
    for raw in sys.stdin:
        at, asked = time.time(), json.loads(raw)
        if asked["cmd"] == "commands":
            said = {"ok": True, "result": [{"id": k, "params": v} for k, v in COMMANDS.items()]}
        else:
            steps.append([asked["cmd"], asked["params"]])
            try:
                said = {"ok": True, "result": d.run(asked["cmd"], asked["params"])}
            except (ValueError, KeyError, StopIteration, TypeError) as e:
                said = {"ok": False, "error": f"{type(e).__name__}: {e}"}
            if asked["cmd"] == "file.save":
                Path(asked["params"]["path"]).with_suffix(".steps.json").write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in steps), encoding="utf-8")
        print(json.dumps({"id": asked["id"], **said}), flush=True)
        busy += time.time() - at
    hooks.noted(program="AniCraft", steps=len(steps), seconds=round(busy, 2))


def mcp() -> None:
    for raw in sys.stdin:
        asked = json.loads(raw)
        if "id" in asked:
            print(json.dumps({"jsonrpc": "2.0", "id": asked["id"], "result": {"tools": [{"name": "command_run"}]}}), flush=True)


if __name__ == "__main__":
    what = sys.argv[1:] or ["--version"]
    if what[0] == "--version":
        print(f"anicraft {VERSION}")
    elif what[0] == "commands":
        print(json.dumps([{"id": k, "params": v} for k, v in COMMANDS.items()]))
    elif what[0] == "mcp":
        mcp()
    else:
        serve(what[1] if len(what) > 1 else None)
