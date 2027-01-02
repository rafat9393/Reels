"""A stand-in for vectorcraft-cli, as far as the tools use it: layers, outlines and ellipses with a fill and a stroke, and their export as SVG and PNG."""
from __future__ import annotations

import json
import re
import sys
import time
import xml.etree.ElementTree as ET
from pathlib import Path

import hooks

VERSION, NS = "0.26.0", "http://www.w3.org/2000/svg"
COMMANDS = {"file.new": "{width: pt, height: pt}", "document.inspect": "{}", "layer.new": "{name?, top?: bool} → {id}", "layer.newSublayer": "{parent: id, name?} → {id}", "path.create": "{d, onLayer?: id} → {id}",
            "shape.ellipse": "{x, y, width, height, onLayer?: id} → {id}", "shape.rectangle": "{x, y, width, height, onLayer?: id} → {id}", "object.setProps": "{ids?: [id], name?, visible?: bool, opacity?}",
            "paint.setFill": "{color?|none?|gradient?: {type?, start, end, stops}, defaultsOnly?: bool}", "paint.setStroke": "{color?|none?, defaultsOnly?: bool}", "stroke.set": "{weight?: pt, cap?, join?}"}
ET.register_namespace("", NS)


class Document:
    def __init__(self):
        self.root = ET.Element(f"{{{NS}}}svg", {"width": "1080", "height": "1920", "viewBox": "0 0 1080 1920"})
        self.defs, self.made, self.now, self.fill, self.line = ET.SubElement(self.root, f"{{{NS}}}defs"), [], None, "#ffffff", {"stroke": "#000000", "stroke-width": "1"}

    def of(self, said):
        m = re.fullmatch(r"\$(\d+)\.id", str(said))
        return self.made[int(m.group(1))] if m else next(x for x in self.made if x is not None and x.get("n") == str(said))

    def run(self, command: str, p: dict) -> None:
        if command not in COMMANDS:
            raise ValueError(f"unknown command {command}")
        new = None
        if command == "file.new":
            self.root.attrib.update(width=str(p["width"]), height=str(p["height"]), viewBox=f"0 0 {p['width']} {p['height']}")
        elif command.startswith("layer."):
            new = ET.SubElement(self.of(p["parent"]) if "parent" in p else self.root, f"{{{NS}}}g", {"id": p.get("name", "")})
        elif command in ("path.create", "shape.ellipse", "shape.rectangle"):
            box = {k: float(p[k]) for k in ("x", "y", "width", "height") if k in p}
            kind, shape = {"path.create": ("path", {"d": p.get("d", "")}), "shape.rectangle": ("rect", {k: f"{v:g}" for k, v in box.items()}),
                           "shape.ellipse": ("ellipse", box and {"cx": f"{box['x'] + box['width'] / 2:g}", "cy": f"{box['y'] + box['height'] / 2:g}", "rx": f"{box['width'] / 2:g}", "ry": f"{box['height'] / 2:g}"})}[command]
            self.now = new = ET.SubElement(self.of(p["onLayer"]) if "onLayer" in p else self.root, f"{{{NS}}}{kind}", {**shape, "fill": self.fill, "fill-rule": "evenodd", **self.line})
        elif command == "object.setProps":
            for el in [self.of(i) for i in p["ids"]] if "ids" in p else [self.now]:
                el.attrib.update({**({"id": p["name"]} if "name" in p else {}), **({"display": "none"} if p.get("visible") is False else {})})
        elif command == "paint.setFill":
            self.fill = self.paint(p)
            if self.now is not None and not p.get("defaultsOnly"):
                self.now.set("fill", self.fill)
        elif command in ("paint.setStroke", "stroke.set"):
            said = {} if p.get("none") else {**self.line, **({"stroke": p["color"]} if "color" in p else {}), **{a: str(p[k]) for k, a in (("weight", "stroke-width"), ("cap", "stroke-linecap"), ("join", "stroke-linejoin")) if k in p}}
            self.line = said
            if self.now is not None and not p.get("defaultsOnly"):
                self.now.attrib.update(said)
        self.made.append(new)
        if new is not None:
            new.set("n", str(len(self.made)))

    def paint(self, p: dict) -> str:
        if p.get("none"):
            return "none"
        if "color" in p:
            return p["color"]
        g, name = p.get("gradient", p), f"gradient-{len(self.defs) + 1}"
        el = ET.SubElement(self.defs, f"{{{NS}}}linearGradient", {"id": name, "gradientUnits": "userSpaceOnUse", **{k: f"{v:g}" for k, v in zip(("x1", "y1", "x2", "y2"), (*g["start"], *g["end"]))}})
        for s in g["stops"]:
            ET.SubElement(el, f"{{{NS}}}stop", {"offset": str(s["offset"]), "stop-color": s["color"]})
        return f"url(#{name})"

    def nodes(self, el) -> list[dict]:
        return [{"id": int(x.get("n")), "name": x.get("id"), "children": self.nodes(x)} for x in el if x is not self.defs]

    def svg(self) -> bytes:
        out = ET.fromstring(ET.tostring(self.root))
        for el in out.iter():
            el.attrib.pop("n", None)
        return ET.tostring(out)


def run(argv: list[str]) -> int:
    began, steps, todo, outs = time.time(), [], [], []
    for flag, value in zip(argv[::2], argv[1::2]):
        if flag == "--commands":
            steps = [json.loads(x) for x in Path(value).read_text(encoding="utf-8").splitlines()]
        elif flag == "--in":
            steps = json.loads(Path(value).read_text(encoding="utf-8"))
        elif flag == "--cmd":
            todo.append({"command": value, "params": {}})
        elif flag == "--params":
            todo[-1]["params"] = json.loads(value)
        elif flag == "--export":
            outs.append(Path(value))
    d = Document()
    for n, s in enumerate([*steps, *todo]):
        try:
            d.run(s["command"], s["params"])
        except (ValueError, KeyError, IndexError, StopIteration, AttributeError) as e:
            print(f"step {n}: {type(e).__name__}: {e}", file=sys.stderr)
            return 1
        if s["command"] == "document.inspect":
            print(json.dumps({"command": "document.inspect", "result": {"layers": d.nodes(d.root)}}))
    for out in outs:
        if out.suffix == ".svg":
            out.write_bytes(d.svg())
        elif out.suffix == ".png":
            import cairosvg
            out.write_bytes(cairosvg.svg2png(bytestring=d.svg(), output_width=int(d.root.get("width"))))
        else:
            out.write_text(json.dumps([*steps, *todo]), encoding="utf-8")
    hooks.noted(program="VectorCraft", steps=len(steps), seconds=round(time.time() - began, 2))
    return 0


if __name__ == "__main__":
    what = sys.argv[1:] or ["--version"]
    if what[0] == "run":
        sys.exit(run(what[1:]))
    elif what[0] == "mcp":
        from anicraft import mcp
        mcp()
    else:
        print(f"vectorcraft {VERSION}" if what[0] == "--version" else json.dumps([{"id": k, "params": v} for k, v in COMMANDS.items()]))
