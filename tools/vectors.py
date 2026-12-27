#!/usr/bin/env python3
"""The reel's drawings, built in VectorCraft from their scripts, each made from its image (stage 03).

  python3 tools/vectors.py draw  <video>                # every script newer than its drawing
  python3 tools/vectors.py draw  <video> N03 N07        # these, whatever their age
  python3 tools/vectors.py board <video> --version 1    # every drawing beside its image, with its text: vectors/board-v1.png, for gate 3

The script is vectors/N01/edit/N01.jsonl, a step a line (# starts a comment): {"command": ..., "params": {...}}. "as": "shape" names
what a step makes ("as": ["a", "b"] for several), and "@shape" is its id in any later step. draw exports each drawing, checks and splits
its moving parts (part-<name>, pivot-<name>), and draws it in AniCraft too. One that passes is vectors/N01/drawing.svg, which the
scenes are made on; what stops one drawing does not stop the others.
  {"part": "inner", "shapes": [6, 9]}   a line for each part, from back to front: skills/vectorcraft-drawing/SKILL.md §1
  Pictures as exported, in the drawing's folder: look.png (the image, the drawing, pink where it is not as the image, and the two at
  arm's length; under them the image and the drawing where they differ most, larger); rig/rig-sheet.png, the drawing without each
  part, and the part turned about its pivot, or in its colours on the drawing in grey where it has none, pink where nothing is drawn;
  drawing.png at full size. A drawing's line "open together" names what is not as it was when it last passed: look.png, and parts.png,
  the pictures of rig-sheet.png that changed. A part of the frame larger: tools/images.py grid --at.
  FAIL: a drawing with no image in images/ (tools/images.py), or with an image for a scene that its script does not name; a part that
  a scene's card names and the drawing has not; one with a shape that the image does not have, or that another part takes whole too; a
  step or parameter VectorCraft does not have; text, a raster image or a filter in the drawing; whatever AniCraft draws otherwise than
  VectorCraft, both side by side in arrived.png; two pivots at one point, a pivot off its part, a child with none or with one outside
  its parent.
  Lines that are no step:
    {"scene": "S05", "without": ["inner"], "x": 600, "y": 900, "zoom": 160}   one for each scene of a drawing that carries several,
        each with its picture: the parts not on the stage in it, and where the camera stands (as in tools/scene.py)
    {"shared-pivot": "one,two"}     parts that truly turn about one joint
    {"outside-pivot": "three"}      parts that turn about a point off themselves

board makes every text card again on the drawing itself (tools/text_cards.py), where text/cards-v<k>.json put it on the image.
  FAIL: a line that does not stand on its drawing; a drawing of the scenes that is not drawn, or is older than its script, or was made
  over another image than the one it has now, or has not every part that the cards name.
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
from pathlib import Path

from lib import paths, record

# a script's lines that are no step, and what each may hold beside its own value
SAID = {"scene": {"without", "x", "y", "zoom"}, "shared-pivot": set(), "outside-pivot": set()}
SAME = 0.0005      # of the frame: about 32×32 px of a drawing may differ between VectorCraft and AniCraft


class Script:
    """A drawing's script: the steps as VectorCraft takes them, each name turned into the number of the step that made it, the line
    each step stands on, and what the lines that are no step say."""

    def __init__(self, file: Path):
        from lib import craft
        self.file, self.steps, self.lines, self.said, names, bad, read = file, [], [], {k: [] for k in SAID}, {}, [], []

        def ids(v):
            if isinstance(v, dict):
                return {k: ids(x) for k, x in v.items()}
            if isinstance(v, list):
                return [ids(x) for x in v]
            if isinstance(v, str) and v.startswith("@"):
                if v[1:] not in names:
                    bad.append(f"line {n}: nothing before it is named {v[1:]}")
                return names.get(v[1:], v)
            return v
        for n, raw in enumerate(file.read_text(encoding="utf-8").splitlines(), 1):
            if raw.strip() and not raw.lstrip().startswith("#"):
                try:
                    read.append((n, dict(json.loads(raw))))
                except (ValueError, TypeError) as e:
                    bad.append(f"line {n}: not a line of JSON: {e}")
        for n, d in self.traced(read, bad):
            try:
                kind = next((k for k in SAID if k in d), None)
                step = None if kind else {"command": d["command"], "params": ids(d.get("params", {}))}
            except (KeyError, TypeError) as e:
                bad.append(f'line {n}: not a step {{"command": ..., "params": {{...}}}}: {type(e).__name__} {e}')
                continue
            if kind:
                if set(d) - {kind} - SAID[kind]:
                    bad.append(f"line {n}: a {kind} line takes only {', '.join(sorted(SAID[kind])) or 'its own value'} beside it")
                self.said[kind].append(d)
                continue
            if wrong := craft.unfit("vectorcraft", step["command"], step["params"]):
                bad.append(f"line {n}: {step['command']} {json.dumps(d.get('params', {}), ensure_ascii=False)}: {wrong}")
                self.refuse(step["command"], d.get("params", {}), wrong)
            where = craft.made(step["command"])
            for i, name in enumerate(d["as"] if isinstance(d.get("as"), list) else [d["as"]] if d.get("as") else []):
                names[name] = f"${len(self.steps)}." + (f"ids.{i}" if where.startswith("ids") else where)
            self.steps.append(step)
            self.lines.append(n)
        if not self.steps and not bad:
            bad.append("it has no steps")
        if bad:
            raise paths.Fail(f"{len(bad)} lines to correct in {file}; VectorCraft was not started\n" + "\n".join(bad))

    def traced(self, read: list[tuple[int, dict]], bad: list[str]) -> list[tuple[int, dict]]:
        """The script's lines, each part line turned into the steps that draw the part from the shapes of the drawing's image."""
        from lib import guides, shapes
        parts, made = {}, {}
        for n, d in read:
            if "part" in d:
                try:
                    parts[n] = shapes.part(d)
                except paths.Fail as e:
                    bad.append(f"line {n}: {e}")
        if any(p.shapes for p in parts.values()) and not bad:
            try:
                made, left = shapes.drawn(shapes.of(guides.of(paths.video(self.file), self.file.stem, None)), list(parts.values()))
            except paths.Fail as e:
                bad.append(str(e))
            else:
                if left:
                    print(f"{self.file.stem}: shapes in no part: {', '.join(map(str, left))}", flush=True)
        return [(n, one) for n, d in read if "part" not in d or n in parts for one in (shapes.steps(parts[n], made.get(parts[n].name, [])) if n in parts else [d])]

    def refuse(self, command: str, params, message: str) -> None:
        record.failed(paths.video(self.file), "VectorCraft", command, params, message, self.file.stem)

    def build(self) -> Path:
        """The drawing exported from VectorCraft, beside its script."""
        from lib import craft, svg
        out, video = self.file.with_suffix(".svg"), paths.video(self.file)
        try:
            craft.draw(self.steps, [out.with_suffix(".vectorcraft"), out], self.file.with_name(f"{self.file.stem}-run.jsonl"))
        except craft.Refused as e:
            if not 0 <= e.number < len(self.steps):
                raise paths.Fail(f"VectorCraft: {e.message}") from e
            step = self.steps[e.number]
            self.refuse(step["command"], step["params"], e.message)
            raise paths.Fail(f"line {self.lines[e.number]}: {step['command']} {json.dumps(step['params'], ensure_ascii=False)[:400]}\n    {e.message}\n"
                             f"    takes {craft.catalogue('vectorcraft').get(step['command'])}") from e
        out.write_bytes(svg.focused(out.read_bytes()))
        record.passed(video, "VectorCraft", self.file.stem, [(s["command"], s["params"]) for s in self.steps])
        return out


def as_animated(folder: Path) -> str:
    """What AniCraft draws otherwise than VectorCraft, or nothing. Both pictures are in arrived.png."""
    from PIL import Image
    from lib import craft, sheets
    from lib.anicraft import shown
    from lib.frame import unlike
    from lib.stage import rig_of
    rig, name = rig_of(folder), folder.name
    ours, theirs = folder / "edit" / "vectorcraft.png", folder / "edit" / "anicraft.png"
    craft.picture(folder / "edit" / f"{name}.vectorcraft", ours)
    left = shown([rig["folder"] / rig["parts"][p]["file"] for p in rig["order"]] if rig else [folder / "edit" / f"{name}.svg"], theirs)
    with Image.open(ours) as a, Image.open(theirs) as b:
        share, box = unlike(a, b)
        sheets.pages([sheets.Tile(sheets.framed(im, 2, safe=False), label) for im, label in ((a, "VectorCraft"), (b, "AniCraft"))], folder / "arrived.png", cols=2)
    ours.unlink()
    theirs.unlink()
    lost = "".join(f"; it did not take in: {', '.join(f'{k} ×{v}' for k, v in left.items())}" if left else "")
    return f"AniCraft draws it otherwise, at x {box[0]}–{box[2]}, y {box[1]}–{box[3]} ({share:.1%} of the frame), as in {folder / 'arrived.png'}{lost}" if share > SAME else ""


def parts_asked(video: Path) -> dict[str, set[str]]:
    """The parts that the scenes' cards name of each drawing, in its row and where they enter."""
    from lib.rig import NAME
    from lib.script import DRAWING, Scenes, Script as Words, table
    out: dict[str, set[str]] = {}
    for s in Scenes(paths.newest(video / "script", "scenes"), Words(paths.newest(video / "script", "script")).order).rows:
        for row in table(s.card or ""):
            if DRAWING.fullmatch(row[0]):
                out.setdefault(row[0], set()).update(re.findall(rf"(?<![\w.-]){NAME}(?![\w-])", " ".join(row[1:])))
        for name in (n for m in s.moments() for n in m.enters if "." in n):
            out.setdefault(name.partition(".")[0], set()).add(name.partition(".")[2])
    return out


def missing(folder: Path, asked: dict[str, set[str]]) -> list[str]:
    """What the cards name of a drawing and it has not."""
    from lib.stage import own_name, rig_of
    rig = rig_of(folder)
    return [f"no part {p}, which its scene's card names; it has {', '.join(rig['order']) if rig else 'none'}" for p in sorted(asked.get(folder.name, ())) if not own_name(rig, p)]


def draw_one(folder: Path, frames: dict, parts: list) -> None:
    """A drawing's pictures beside its image, its parts checked and split, and the whole of it as AniCraft will draw it. One that
    fails is still drawn, so that it can be looked at, and does not become drawing.svg."""
    from lib import guides, rig, svg
    name, video = folder.name, folder.parent.parent
    script = Script(folder / "edit" / f"{name}.jsonl")
    scenes = script.said["scene"]
    views = [(view, guides.of(video, name, view and view["scene"])) for view in scenes or [None]]      # no image, no drawing
    if left := sorted({f.stem for f in (video / "images").glob(f"{name}-*")} - {f"{name}-{view['scene']}" for view in scenes}):
        raise paths.Fail(f'{", ".join(left)}: its script has no line {{"scene": ...}} for it')
    out = script.build()
    for old in (*folder.glob("drawing*.png"), *folder.glob("arrived.png"), *(folder / "edit").glob("N*.png")):
        old.unlink()
    for view, image in views:
        im = svg.frame(out, view)
        im.save(folder / (f"drawing-{view['scene']}.png" if view else "drawing.png"))
        frames[name + (f"  {view['scene']}" if view else "")] = (guides.seen(guides.fitted(image), view), im)
        if not (whole := folder / "edit" / f"{image.stem}.png").is_file():      # under the image's name, from where the image stands
            (svg.frame(out, {k: view[k] for k in ("scene", "without") if k in view}) if view else im).save(whole)
    group = lambda key: [{x.strip() for x in d[key].split(",")} for d in script.said[key]]
    fails, tiles = rig.check(out, folder / "rig", group("shared-pivot"), set().union(*group("outside-pivot")))
    parts += tiles
    if fails := fails or missing(folder, parts_asked(video)):
        raise paths.Fail("\n  ".join(fails))
    if other := as_animated(folder):
        raise paths.Fail(other)
    (folder / "views.json").write_text(json.dumps(scenes, ensure_ascii=False, indent=2), encoding="utf-8")
    (folder / "images.json").write_text(json.dumps({image.stem: guides.digest(image) for _, image in views}, indent=2), encoding="utf-8")
    shutil.copyfile(out, folder / "drawing.svg")


def look(frames: dict, out: Path) -> list[Path]:
    """A drawing beside its image, as each of its scenes shows it: one at half its size, more at a third."""
    from lib import guides, sheets
    return sheets.pages([sheets.Tile(guides.beside(*pair, 3 if len(frames) > 1 else 2), name) for name, pair in frames.items()], out, cols=1, per=2)


def due(whole: Path) -> dict[str, bool]:
    """Every drawing that has a script, and whether it is still to be built from it as it is now: one whose last build failed, and one
    brought back from Drive, are too."""
    when = lambda p: p.stat().st_mtime if p.is_file() else 0
    scripts = [p for p in sorted(whole.glob("N*/edit/N*.jsonl")) if p.stem == p.parent.parent.name]
    return {p.stem: min(when(p.with_suffix(".svg")), when(whole / p.stem / "drawing.svg")) < when(p) for p in scripts}


ASKED = {"look": "أين الرسم أضعف من صورته؟ شيء ناقص، أو شيئان التصقا، أو خط شارد أو منقطع. ومن بعيد: هل تسبق العين إلى ما تسبق إليه في الصورة؟ وهل من خط قوي تحت مكان النص؟",
        "parts": "بلا كل جزء: هل بقي مكانه شيء منه؟ وهل يقف خلفه شيء مفهوم بقدر ما ستكشفه حركته؟ والجزء وحده: هل فيه كل ما هو منه، ولا شيء من غيره؟"}


def draw(video: Path, a) -> int:
    whole = video / "vectors"
    scripts = due(whole)
    asked = list(dict.fromkeys(a.names)) or [name for name, still in scripts.items() if still]
    if gone := [name for name in asked if name not in scripts]:
        raise paths.Fail("no script " + ", ".join(str(whole / name / "edit" / f"{name}.jsonl") for name in gone))
    if not scripts:
        raise paths.Fail(f"no script yet: {whole / 'N01' / 'edit' / 'N01.jsonl'} is the first")
    if not asked:
        print("every drawing is as its script makes it")
        return 0
    import numpy as np
    from PIL import Image
    from lib import guides, sheets
    failed, opened = 0, set()
    for name in asked:
        frames, parts, folder, passed = {}, [], whole / name, True
        try:
            draw_one(folder, frames, parts)
            print(f"{name}: PASS", flush=True)
        except paths.Fail as e:
            print(f"FAIL {name}: {e}", flush=True)
            passed, failed = False, 1
        # each picture as it was when the drawing last passed: one that has not changed is not opened again
        kept, was, now = folder / "edit" / "seen.npz", {}, {}
        if kept.is_file():
            with np.load(kept) as file:
                was = dict(file)

        def changed(key: str, im: Image.Image) -> bool:
            now[key] = np.asarray(im.convert("RGB"))
            return key not in was or was[key].shape != now[key].shape or bool(guides.strays(im, Image.fromarray(was[key]), 12).getbbox())
        seen = [f for f in (look(frames, folder / "look.png") if frames else []) if changed(f.name, Image.open(f))]
        if new := [t for t in parts if changed(t.name, t.picture)]:
            seen += sheets.pages(new, folder / "parts.png", cols=6, per=18)
        if passed:
            np.savez_compressed(kept, **now)
        if seen:
            sheets.together(f"{name} beside its image, and its parts", seen)
            opened |= {f.stem.partition("-")[0] for f in seen}
    if opened:
        print("\n".join([*(f"{of}.png: {said}" for of, said in ASKED.items() if of in opened), "ويُصلح أولًا ما يضعف الفكرة."]))
    return failed


def board(video: Path, a) -> int:
    """Every drawing of the reel beside its image, for every scene it carries, with the scene's text on it."""
    import text_cards
    from lib import guides, sheets, svg
    from lib.script import Scenes, Script as Words
    whole, tiles = video / "vectors", []
    drawn = [p.parent.name for p in sorted(whole.glob("N*/drawing.svg"))]
    if not drawn:
        raise paths.Fail(f"nothing is drawn yet in {whole}")
    report, fails, shown, _ = text_cards.lay(video, [])
    wanted = Scenes(paths.newest(video / "script", "scenes"), Words(paths.newest(video / "script", "script")).order)
    old = {s.drawing for s in shown if s.on != s.drawing and s.drawing in drawn}
    more = [f"{name}: not drawn yet" for name in sorted({x for s in wanted.rows for x in s.drawings} - set(drawn))]
    more += [f"{name}: its image is not the one it was drawn over: vectors.py draw {video} {name}" for name in sorted(old)]
    late, asked = {name for name, still in due(whole).items() if still}, parts_asked(video)
    more += [f"{name}: its script did not become its drawing: vectors.py draw {video} {name}" for name in drawn if name in late]
    more += [f"{name}: {why}" for name in drawn if name not in late for why in missing(whole / name, asked)]
    frame = lambda im, *said: tiles.append(sheets.Tile(sheets.framed(im, 3, safe=False), *said))
    for name in drawn:
        before = None
        for view in svg.views(whole / name) or [None]:
            image = guides.of(video, name, view and view["scene"])
            if (seen := (image, {k: v for k, v in (view or {}).items() if k not in ("scene", "without")})) != before:      # once for scenes that see the same
                frame(guides.seen(guides.fitted(image), view), f"{image.stem}: its image")
            before, text = seen, [s for s in shown if s.drawing == s.on == name and (not view or view["scene"] == s.scene)]
            for s in text:
                frame(s.frame, f"{name}  {s.scene}", ", ".join(s.labels), s.ok)
            if not text:
                frame(svg.frame(whole / name / "drawing.svg", view), name + (f"  {view['scene']}" if view else ""))
    print("\n".join([*report, *(f"FAIL {f}" for f in more), f"Result: {'FAIL' if fails or more else 'PASS'} ({len(fails) + len(more)} fail)"]))
    sheets.together(f"{len(drawn)} drawings with their text", sheets.pages(tiles, whole / f"board-v{a.version}.png", cols=6, per=12), text_cards.ASKED)
    return 1 if fails or more else 0


def run() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name, fn in (("draw", draw), ("board", board)):
        p = sub.add_parser(name)
        p.add_argument("video")
        p.set_defaults(fn=fn, names=[])
        if name == "draw":
            p.add_argument("names", nargs="*", metavar="drawing")
        else:
            p.add_argument("--version", type=int, required=True, help="the board's number: vectors/board-v<version>.png")
    a = ap.parse_args()
    video = paths.video(a.video)
    return record.timed(video, " ".join(["vectors.py", a.cmd, *a.names]), a.fn, video, a)


if __name__ == "__main__":
    paths.main(run)
