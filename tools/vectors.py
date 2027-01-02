#!/usr/bin/env python3
"""The reel's drawings, built in VectorCraft from their scripts, each made from its image (stage 03).

  python3 tools/vectors.py draw <video>                # every one whose script or image has changed since it was drawn
  python3 tools/vectors.py draw <video> N03 N07        # these, whatever their age

Each is built from an empty sheet of the frame's size by its script, vectors/N01/edit/N01.jsonl, one JSON object a line (# starts a
comment). What stops one drawing does not stop the others. Its lines:
  {"part": "outer", "shapes": "rest"}     one for each thing, and for each part that is drawn apart, from back to front, so that what stands
                                          behind what carries it comes before that: §1 of the skill
  {"joint": "outer.near", "at": [430, 610], "to": [560, 740]}   one for each place where a thing or a part bends, from back to front too
  {"command": ..., "params": {...}}       a step in VectorCraft. "as": "shape" names what it makes ("as": ["a", "b"] for several), and
                                          "@shape" is its id in any later step
  {"shared-pivot": "one,two"}     parts that truly turn about one axis
  {"outside-pivot": "three"}      parts that turn about a point off themselves

Its pictures, in the drawing's folder; of those in which no joint and no axis was set, and that came out as their images, the parts alone, together
in vectors/parts.png:
  look.png      the image, the drawing, pink where it is not as the image, and the two at arm's length; under them the image and the
                drawing where they differ most, larger
  parts.png     what bends, bent each way at each of its joints; and the drawing without each part that is in a thing or a place, pink where
                nothing is left behind it, and the part turned about its axis, or, where it has none, in its colours on the drawing in grey
  drawing.png   the drawing at full size
—
It FAILs a drawing that AniCraft draws otherwise than VectorCraft (arrived.png shows both), one without a thing, a joint or a part that its
image's rows name, a joint that does not part what it moves from the rest, a pivot off its part, and a part in another with no axis, or with
a pivot outside that other.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from lib import paths, record
from lib.frame import H, W

# a script's lines that are no step
SAID = {"shared-pivot", "outside-pivot"}
AS_IMAGE = 0.01    # of the frame: where no more of a drawing is unlike its image, nothing in it needs a look of its own
SAME = 0.0005      # of the frame: about 32×32 px of a drawing may differ between VectorCraft and AniCraft


class Drawing:
    """A drawing's script: the steps as VectorCraft takes them, each name turned into the number of the step that made it, the line
    each step stands on, and what the lines that are no step say."""

    def __init__(self, file: Path):
        from lib import craft
        self.file, self.steps, self.lines, self.said, self.joints, self.tilts, names, bad, read = file, [], [], {k: [] for k in SAID}, [], {}, {}, [], []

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
        if not any(d.get("command") == "file.new" for _, d in read):      # the sheet, and no black line round every shape
            read[:0] = [(0, {"command": "file.new", "params": {"width": W, "height": H}}), (0, {"command": "paint.setStroke", "params": {"none": True, "defaultsOnly": True}})]
        for n, d in self.traced(read, bad):
            try:
                kind = next((k for k in SAID if k in d), None)
                step = None if kind else {"command": d["command"], "params": ids(d.get("params", {}))}
            except (KeyError, TypeError) as e:
                bad.append(f'line {n}: not a step {{"command": ..., "params": {{...}}}}: {type(e).__name__} {e}')
                continue
            if kind:
                if set(d) - {kind}:
                    bad.append(f"line {n}: a {kind} line takes nothing beside it")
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
        if not any(self.lines) and not bad:
            bad.append("it has no steps")
        if bad:
            raise paths.Fail(f"{len(bad)} lines to correct in {file}; VectorCraft was not started\n" + "\n".join(bad))

    def traced(self, read: list[tuple[int, dict]], bad: list[str]) -> list[tuple[int, dict]]:
        """The script's lines, each part line turned into the steps that draw the part from the shapes of the drawing's image, and the joints
        taken out of them."""
        from lib import bend, guides, shapes, turning
        from lib.script import within
        parts, joints, made, there = {}, {}, {}, set()
        for n, d in read:
            try:
                if "part" in d:
                    parts[n] = shapes.part(d)
                elif "joint" in d:
                    joints[n] = bend.joint(d)
            except paths.Fail as e:
                bad.append(f"line {n}: {e}")
        drawn, bends, named = {p.name for p in parts.values()}, {j.name for j in joints.values()}, [x.name for x in (parts | joints).values()]
        for n, x in (parts | joints).items():
            up = x.name.rpartition(".")[0]
            if up and up not in drawn | bends or n in joints and not up:
                bad.append(f"line {n}: {x.name} is in {up or 'nothing'}, and no line is of that name: it begins with the name of what it is in")
            if named.count(x.name) > 1:
                bad.append(f"line {n}: another line is named {x.name} too: each part and each joint has a name of its own")
            if n in parts:
                x.parent = within(x.name, drawn)
        self.joints = [j._replace(on=up if (up := within(j.name, drawn | bends)) in bends else None) for j in joints.values()]
        held = [*parts.values()]
        if any(p.shapes or p.but is not None or p.turns for p in held) and not bad:
            try:
                found = shapes.of(guides.named(paths.video(self.file), self.file.stem))
                held = turning.parts(found, held)
                stack = shapes.Stack(found, held)
                made, left = stack.drawn(), stack.left
            except paths.Fail as e:
                bad.append(str(e))
            else:
                if left:
                    print(f"{self.file.stem}: shapes in no part: {'; '.join(map(found.said, left))}", flush=True)
        self.tilts, by, out, still = {p.name: p.circle.tilt for p in held if p.circle}, {p.name: p for p in held}, [], []

        def laid(n: int, p: shapes.Part) -> list[tuple[int, dict]]:
            new = shapes.opened(p, by, there)
            there.update(q.name for q in new)
            return [(n, one) for one in shapes.steps(p, made.get(p.name, []), new)]
        for n, d in read:
            if n in parts:
                out += still + laid(n, by[parts[n].name])
                still = laid(n, by[name]) if (name := parts[n].name + shapes.STILL) in by else []      # over all that is drawn on what turns
            elif not {"part", "joint"} & set(d):
                out.append((n, d))
        return out + still

    def refuse(self, command: str, params, message: str) -> None:
        record.failed(paths.video(self.file), "VectorCraft", command, params, message, self.file.stem)

    def build(self) -> Path:
        """The drawing exported from VectorCraft, beside its script."""
        from lib import craft, svg
        out, video = self.file.with_suffix(".svg"), paths.video(self.file)
        try:
            craft.draw(self.steps, [out.with_suffix(".vectorcraft"), out])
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
    from lib import craft, sheets, things
    from lib.anicraft import shown
    from lib.frame import unlike
    name = folder.name
    ours, theirs = folder / "edit" / "vectorcraft.png", folder / "edit" / "anicraft.png"
    craft.picture(folder / "edit" / f"{name}.vectorcraft", ours)
    left = shown([p for p in things.kept(folder / "rig", name, True).pieces.values() if not p.joint], theirs)
    with Image.open(ours) as a, Image.open(theirs) as b:
        a, b = (Image.alpha_composite(Image.new("RGBA", im.size, "white"), im.convert("RGBA")) for im in (a, b))      # around things apart is nothing
        share, box = unlike(a, b)
        sheets.pages([sheets.Tile(sheets.framed(im, 2, safe=False), label) for im, label in ((a, "VectorCraft"), (b, "AniCraft"))], folder / "arrived.png", cols=2)
    ours.unlink()
    theirs.unlink()
    lost = "".join(f"; it did not take in: {', '.join(f'{k} ×{v}' for k, v in left.items())}" if left else "")
    return f"AniCraft draws it otherwise, at x {box[0]}–{box[2]}, y {box[1]}–{box[3]} ({share:.1%} of the frame), as in {folder / 'arrived.png'}{lost}" if share > SAME else ""


def missing(video: Path, name: str, pieces) -> list[str]:
    """What an image's rows name in it and its drawing has not."""
    from lib import guides
    asked = guides.pictures(video)[name]
    return [f"no {p}, which its rows name; it has {', '.join(filter(None, pieces))}" for p in [*filter(None, asked.things), *asked.inner] if p not in pieces]


def draw_one(folder: Path, pair: list, parts: list) -> bool:
    """A drawing beside its image, its parts checked and split, and the whole of it as AniCraft will draw it. One that fails is still
    drawn, so that it can be looked at, and does not become drawing.svg. Answers with whether nothing in it was set by hand, neither a joint nor an
    axis, and it came out as its image."""
    from lib import guides, rig, svg, things
    name, video = folder.name, folder.parent.parent
    image = guides.named(video, name)      # no image, no drawing
    apart = None if guides.pictures(video)[name].place else things.cut(video, name).pieces
    script = Drawing(folder / "edit" / f"{name}.jsonl")
    out = script.build()
    for old in (*folder.glob("arrived.png"), *(folder / "edit").glob("N*.png")):
        old.unlink()
    under = guides.fitted(image)
    im = svg.frame(out, apart and guides.ground(under)[0])
    im.save(folder / "drawing.png")
    pair += [under, im]
    group = lambda key: [{x.strip() for x in d[key].split(",")} for d in script.said[key]]
    box = lambda p: (p.centre[0] - p.size[0] / 2, p.centre[1] - p.size[1] / 2, p.centre[0] + p.size[0] / 2, p.centre[1] + p.size[1] / 2)
    fails, tiles = rig.check(out, folder / "rig", group("shared-pivot"), set().union(*group("outside-pivot")), script.joints, apart and {n: box(p) for n, p in apart.items()}, script.tilts)
    parts += tiles
    pieces = things.kept(folder / "rig", name, True).pieces if not fails else {}
    if fails := fails or missing(video, name, pieces):
        raise paths.Fail("\n  ".join(fails))
    if other := as_animated(folder):
        raise paths.Fail(other)
    paths.whole(folder / "images.json", json.dumps({name: guides.digest(image)}))
    shutil.copyfile(out, folder / "drawing.svg")
    by_hand = any(p.joint or p.pivot != p.centre or p.tilt for p in pieces.values())
    return not by_hand and guides.strays(im, under).histogram()[255] < AS_IMAGE * W * H


def tried(folder: Path) -> tuple[str, bool, list, list]:
    """Why a drawing fails, or nothing; whether none of it was set by hand and it came out as its image; its image and itself; and its parts."""
    pair, parts = [], []
    try:
        return "", draw_one(folder, pair, parts), pair, parts
    except paths.Fail as e:
        return str(e), False, pair, parts


def due(video: Path) -> dict[str, bool]:
    """Every image of the reel whose drawing has a script, and whether it is still to be built from both as they are now, as one whose last
    build failed is."""
    from lib import guides
    when, whole, out = lambda p: p.stat().st_mtime if p.is_file() else 0, video / "vectors", {}
    for name in guides.pictures(video):
        folder, image = whole / name, guides.find(video, name)
        if (script := folder / "edit" / f"{name}.jsonl").is_file():
            out[name] = min(when(script.with_suffix(".svg")), when(folder / "drawing.svg")) < when(script) or bool(image and not guides.made_over(folder, image))
    return out


WHOLE = "هل في كل جزء كل ما هو منه، ولا شيء من غيره؟"
BENT = "عند كل مفصل: هل تحرك ما بعده كله وحده، وبقي ما حوله كما رُسم؟"
ASKED = {"look": "أين الرسم أضعف من صورته: شيء ناقص، أو شيئان التصقا، أو خط شارد أو منقطع؟ ومن بعيد: هل يُعرف كل شيء فيه كما في صورته، وتسبق العين إلى ما تسبق إليه فيها؟",
         "parts": f"{BENT} {WHOLE} وما يدور حول محوره: هل بقي داخل ميله؟ وبلا الجزء: هل بقي مكانه شيء منه، وهل يقف خلفه ما ستكشفه حركته أو حركة الكاميرا؟\n"
                  "وهل يفعل كل منها ما تطلبه منه «الحركة» كما يتحرك في الحقيقة، وهو بألوان الصورة ويدها؟ وإلا يُعدَّل رسمه."}


def draw(video: Path, a) -> int:
    whole = video / "vectors"
    scripts = due(video)
    asked = list(dict.fromkeys(a.names)) or [name for name, still in scripts.items() if still]
    if gone := [name for name in asked if name not in scripts]:
        raise paths.Fail("no script " + ", ".join(str(whole / name / "edit" / f"{name}.jsonl") for name in gone))
    if not scripts:
        raise paths.Fail(f"no script yet: {whole / 'N01' / 'edit' / 'N01.jsonl'} is the first")
    if not asked:
        print("every drawing is as its script makes it")
        return 0
    from lib import guides, sheets
    failed, opened, traced, apart = 0, set(), [], []
    with ProcessPoolExecutor(min(len(asked), os.cpu_count() or 1)) as pool:
        for name, (why, as_image, pair, parts) in zip(asked, pool.map(tried, [whole / name for name in asked])):
            folder = whole / name
            if why:
                print(f"FAIL {name}: {why}", flush=True)
                failed = 1
            else:
                print(f"ok {name}", flush=True)
                record.made(video, ("03",), "drawings", {name: {"drawing": guides.digest(guides.named(video, name)) + record.steps(folder / "edit" / f"{name}.jsonl")}})
            seen = [sheets.saved(guides.beside(*pair, 2), folder / "look.png")] if pair else []
            if as_image:
                traced.append(name)
                apart += [sheets.Tile(t.picture, f"{name} {t.name}") for t in parts]
                continue
            if parts:
                seen += sheets.pages(parts, folder / "parts.png", cols=6, per=18)
            opened |= {f.stem.partition("-")[0] for f in sheets.together(f"{name} beside its image, and what moves in it", seen)}
    if apart:
        opened |= {"parts" for _ in sheets.together("what of these goes at its own depth, or moves, by itself", sheets.pages(apart, whole / "parts.png", cols=6, per=18))}
    if traced:
        print(f"as their images, and seen beside these at the close: {' '.join(traced)}")
    if opened:
        print("\n".join(f"{of}.png: {said}" for of, said in ASKED.items() if of in opened))
    return failed


def board(video: Path, a) -> int:
    """Every drawing of the reel beside its image."""
    from PIL import Image
    from lib import guides, sheets, things
    whole, scripts, tiles, fails = video / "vectors", due(video), [], []
    for name in guides.pictures(video):
        if name not in scripts or scripts[name]:
            fails.append(f"{name}: " + ("not drawn yet" if name not in scripts else f"not as its script and its image are now: vectors.py draw {video} {name}"))
        else:
            fails += [f"{name}: {why}" for why in missing(video, name, things.kept(whole / name / "rig", name, True).pieces)]
            with Image.open(whole / name / "drawing.png") as im:
                pair = guides.row([sheets.framed(x, 4, safe=False) for x in (guides.fitted(guides.named(video, name)), im)], 4)
            tiles.append(sheets.Tile(pair, name))
    print("\n".join(f"FAIL {f}" for f in fails) or "every image is drawn")
    if tiles:
        sheets.together(f"{len(tiles)} images, each beside its drawing", sheets.pages(tiles, whole / f"board-v{a.version}.png", cols=4, per=12))
    return 1 if fails else 0


def run() -> int:
    import stage
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("draw")
    p.add_argument("video")
    p.add_argument("names", nargs="*", metavar="drawing")
    a = ap.parse_args()
    video = paths.video(a.video)
    code = record.timed(video, " ".join(["vectors.py", a.cmd, *a.names]), draw, video, a)
    stage.goes_on(video)
    return code


if __name__ == "__main__":
    paths.main(run)
