#!/usr/bin/env python3
"""The images the reel is made from: the four looks, every scene whole, and the scenes' elements, places and things that stand apart on one
ground (stage 02); and an image of elements as the drawing is made over it (stage 03). The choice is always made by looking.

  python3 tools/images.py ask   <video>                             # images/prompts.txt: the whole description of every image that stage 02 waits
        for now, and what goes to the generator with each: the four looks, then the scenes, then their elements. N04-N22 is one picture
        with the things of both; --names S03 N07 asks for these alone
  python3 tools/images.py sheet <video>                             # the four looks side by side; then the scenes' images; then, beside each
        of these, what was made from it, each thing outlined and named as its row names it
  python3 tools/images.py shapes <video> N01 N02                    # an image's flat shapes, each with its number, for the "part" lines of
        the drawing's script: the image beside its shapes, and the places where small ones crowd, larger. The parts that are found in
        it by the names its rows give them (tools/lib/named.py) are in their colours there; these and the joints that its rows name
        begin the script if there is none
  python3 tools/images.py shapes <video> N01 --at 320,900,400,500   # these parts of it larger instead: left, top, width, height
  python3 tools/images.py grid  <video> N01 --at 320,900,400,500    # a part of the image under a numbered grid, beside the same part of the
        drawing once it is built, and its outlines over the image; without --at, the whole image

The files, as the generator gives them (png, jpg or webp), in <video>/images/: look-1 … look-4, S01, S02 … by the scenes' names, and N01,
N02 … as «العناصر» lists them, or N04-N22. A scene and a place are seen at 1080×1920, filling the frame; an image of things, whole. sheet FAILs an image
that is missing, one of things whose ground is not one flat colour or is near a colour of their scenes, one on which fewer stand apart than
its rows name, and images of the scenes with no «الهوية» at the head of their file. Before the elements are there it says where in each scene's
image its lines of text are read, and FAILs one that holds none of its lines anywhere.
"""
from __future__ import annotations

import argparse
import os
from dataclasses import dataclass
from pathlib import Path

from lib import paths, record


ASKED = {
    "scenes": ("كل صورة وحدها أولًا: يُكتب في «الجولات» ما يُرى فيها، كل شيء بالاسم الذي يعطيه له من لم يقرأ الاسكربت. ثم تُقرأ بطاقتها: هل هو «ماذا نرى»؟\n"
               "هل هي مشهد واحد: بؤرة تسبق إليها العين وإطار ممتلئ حولها، وأبعاده كما في بطاقته، وكل من فيه وما فيه كامل في وضعية طبيعية وبحجمه من غيره، وما سينثني أو يتحرك ظاهر كله، وبعيد عما خلفه ما أمكن؟\n"
               "ثم معًا: هل يختلف كل مشهد عن جاره: من أين ننظر، وكم نقترب، وأين يقف النص؟ هل الشخص هو نفسه حيث عاد، والمعروف بعينه يُعرف من أول نظرة، وهل يد واحدة رسمتها كلها، "
               "بالألوان نفسها وحواف واضحة؟ وما خرج أصعب من أن يُرسم نظيفًا يُولَّد أبسط."),
    "elements": ("كل عنصر بجانب صورة مشهده: هل بقي كما هو فيها، بزاويته وضوئه، وبوضعيته إلا ما ابتعد منه ليتحرك، وكل ما هو داخله أو عليه في موضعه منه؟ وهل هو كامل، وعليه اسمه الصحيح؟\n"
                 "هل يُرى كل ما سيتحرك فيه كاملًا، غير ملتصق بما حوله ولا مختفٍ خلفه؟ ما يفصله الرسم أو يكمله بسهولة يكفي، وغيره يُولَّد ثانية.\n"
                 "هل المكان هو نفسه، وقد خلا من أشيائه واكتمل ما كان خلفها؟")}


def ask(video: Path, a) -> int:
    """Writes what the images are asked for with."""
    import stage
    from lib import asked, guides
    from lib.script import Script, scenes_of
    table, script = scenes_of(video), Script(paths.newest(video / "script", "script"))
    names = a.names or stage.due(video)
    if not names:
        raise paths.Fail("every image is there: images.py sheet")
    if strange := [n for n in names if n not in {*table.images, *(s.id for s in table.rows), *(f"look-{n}" for n in range(1, 5))}]:
        raise paths.Fail(f"{table.path.name} lists no {', '.join(strange)}")
    if table.model in names and guides.find(video, "look-1"):
        raise paths.Fail(f"{table.model} is the look that is chosen: it is copied to images/{table.model}, and its colours to «الهوية»")
    if empty := [n for n in names if n.startswith("look-") and not asked.colours(table, n)[0]]:
        raise paths.Fail(f"{table.path.name}: no colours at its head for {', '.join(empty)}")
    if names[0].startswith(("S", "N")) and not asked.colours(table)[0]:
        raise paths.Fail(f"{table.path.name}: «الهوية» is empty at its head: every image is described with these colours")
    out, file = asked.asked(video, table, script, names), video / "images" / "prompts.txt"
    file.write_text("\n\n\n".join(f"═══ {x.name}\n{f'يُرفق معه بالترتيب: {chr(1548).join(x.with_)}' if x.with_ else 'بلا مرفقات'}\n\n{x.text}" for x in out) + "\n", encoding="utf-8")
    print(f"to ask for, each with its whole description in {file}, and with what goes with it there, in its order: "
          + "; ".join(x.name + (f" ({', '.join(x.with_)})" if x.with_ else "") for x in out))
    return 0


def looks(video: Path, version: int) -> list[str]:
    """The board of the four looks, and which of them are not there."""
    from lib import guides, sheets
    files = {n: guides.find(video, f"look-{n}") for n in range(1, 5)}
    if missing := [f"look-{n}: no image in {video / 'images'}" for n, f in files.items() if not f]:
        return missing
    sheets.together("the four looks", sheets.pages([sheets.Tile(sheets.framed(guides.fitted(f), 2), str(n)) for n, f in files.items()],
                                                   video / "images" / f"looks-v{version}.png", cols=4))
    return []


def seen(video: Path, name: str):
    """An image as it is judged: a place as it is, or each thing outlined with its name on it."""
    import numpy as np
    from PIL import Image, ImageDraw
    from lib import guides, sheets, shapes, things
    im, apart = guides.fitted(guides.named(video, name)), things.whose(video, name)
    if not apart:
        return im
    names, whose = apart
    for i in range(1, len(names) + 1):
        mine = whose == i
        im.paste("#FFFFFF", (0, 0), Image.fromarray(shapes.spread(mine, 7) & ~shapes.spread(mine, 3)))
        im.paste("#000000", (0, 0), Image.fromarray(shapes.spread(mine, 3) & ~mine))
    draw, font = ImageDraw.Draw(im), sheets.font(44)
    for i, name in enumerate(names, 1):
        y, x = np.nonzero(whose == i)
        at = (float(np.clip(x.mean(), draw.textlength(name, font=font) / 2 + 20, im.width - draw.textlength(name, font=font) / 2 - 20)), float(y.min()) + 34)
        draw.rounded_rectangle(draw.textbbox(at, name, font=font, anchor="mm"), 8, fill=sheets.BACK, outline="#FFFFFF", width=2)
        draw.text(at, name, fill=sheets.NAME, font=font, anchor="mm")
    return im


def sheet(video: Path, a) -> int:
    from lib import asked, guides, sheets, things
    from lib.script import scenes_of
    things.parted(video)
    table, small = scenes_of(video), lambda im: sheets.framed(im, 3, safe=False)
    version, fails = paths.version(table.path), looks(video, paths.version(table.path))
    if [*(video / "images").glob("[SN][0-9]*")]:      # the looks come first
        if not asked.colours(table)[0]:
            fails.append(f"{table.path.name}: «الهوية» is empty at the head of the file: every image is described with these colours")
        whole = {s.id: guides.fitted(file) for s in table.rows if (file := guides.find(video, s.id))}
        fails += [f"{s.id}: no image of the scene in {video / 'images'}" for s in table.rows if s.id not in whole]
        listed = {*table.images, *(s.id for s in table.rows)}
        fails += [f"{f.name}: neither «العناصر» nor the scenes' table lists it" for f in sorted((video / "images").glob("[SN][0-9]*")) if f.is_file() and f.stem not in listed]
        if whole:
            sheets.together("the scenes, each whole", sheets.pages([sheets.Tile(sheets.framed(im, 3), sid) for sid, im in whole.items()], video / "images" / f"scenes-v{version}.png", cols=3, per=6), ASKED["scenes"])
            if not [*(video / "images").glob("N[0-9]*")]:      # while an image of a scene is still asked for again at no cost to its elements
                fails += room(video, [*whole])
        fails += elements(video, table, {sid: small(im) for sid, im in whole.items()}, small)
    files = [f for f in (guides.find(video, name) for name in (*(f"look-{n}" for n in range(1, 5)), *(s.id for s in table.rows), *table.images)) if f]
    record.made(video, ("02",), "images", {f.stem: {"image": f.read_bytes()} for f in files if not any(why.startswith(f"{f.stem}:") for why in fails)})
    print("\n".join(f"FAIL {f}" for f in fails) or "every image that was asked for is there, and holds what its rows name")
    return 1 if fails else 0


def room(video: Path, sids: list[str]) -> list[str]:
    """Says how high in its scene's image each line of text is read best, and answers with the lines that no place there holds."""
    from concurrent.futures import ProcessPoolExecutor
    from lib import cards, planned, words
    asked, script = planned.scenes(video, sids), planned.newest_script(video)
    with ProcessPoolExecutor(min(len(asked), os.cpu_count() or 1)) as pool:
        held = dict(zip((sc.sid for sc in asked), pool.map(words.readable, asked)))
    print("where the text is read in each image, px from its top, the best place first: " + "; ".join(f"{sid} " + ", ".join(f"{lid} {' or '.join(map(str, at)) or 'nowhere'}" for lid, at in lines.items()) for sid, lines in held.items()))
    size = lambda lid: "×".join(map(str, cards.room(script.lines[lid])))
    return [f"{sid}: no place in its image holds {', '.join(f'{lid} ({size(lid)})' for lid in none)} in a light colour or a dark one" for sid, lines in held.items() if (none := [lid for lid, at in lines.items() if not at])]


def elements(video: Path, table, whole: dict, small) -> list[str]:
    """The board of every scene's image beside what was made from it, and what is wrong with that."""
    from lib import guides, sheets, things
    fails, shown, bad = [], {}, set()
    if gone := [name for name in table.images if not guides.find(video, name)]:
        fails.append(f"{', '.join(gone)}: no image of these elements in {video / 'images'}")
    things.side_by_side(video, [n for n in table.images if n not in gone])
    for name in (n for n in table.images if n not in gone):
        try:
            shown[name] = small(seen(video, name))
            why = things.near(video, name)
        except paths.Fail as e:
            why, shown[name] = str(e), small(guides.fitted(guides.named(video, name)))
        if why:
            fails.append(why)
            bad.add(name)
    rows = [([sid], [n for n, p in table.images.items() if n in shown and sid in p.scenes.values()]) for sid in whole]
    rows += [([], [n]) for n in shown if not any(n in made for _, made in rows)]
    tiles = [sheets.Tile(guides.row([*(whole[sid] for sid in of), *(shown[n] for n in made)]), "   ".join([*of, *made]), ok=not bad & {*made}) for of, made in rows if made]
    sheets.together("the scenes' elements, each beside the image it is made from",
                    sheets.pages(tiles, video / "images" / f"sheet-v{paths.version(table.path)}.png", cols=1, per=3), ASKED["elements"])
    return fails


def region(text: str) -> tuple[int, ...]:
    from lib.frame import H, W
    try:
        left, top, w, h = at = tuple(int(x) for x in text.split(","))
    except ValueError:
        raise paths.Fail(f"--at {text}: it takes left,top,width,height in the frame's pixels") from None
    if min(left, top) < 0 or min(w, h) < 40 or left + w > W or top + h > H:
        raise paths.Fail(f"--at {text} is no part of a {W}×{H} frame")
    return at


def grid(video: Path, a) -> int:
    from PIL import Image
    from lib import guides, sheets
    from lib.frame import H, W
    regions, made = [region(x) for x in a.at or []], []
    for name in a.names:
        views, built = [guides.fitted(guides.named(video, name))], video / "vectors" / name / "drawing.png"
        if regions and built.is_file():
            with Image.open(built) as im:
                views.append(im.convert("RGB"))
        for at in regions or [(0, 0, W, H)]:
            cut = [guides.part(im, at, 560 if len(views) > 1 else 1080) for im in views]
            if len(cut) > 1:
                cut.append(guides.outlined(cut[1], cut[0]))
            out = video / "images" / "grid" / (name + ("-at-" + "-".join(map(str, at)) if regions else "") + ".png")
            out.parent.mkdir(exist_ok=True)
            guides.row([guides.ruled(im, at) for im in cut]).save(out)
            made.append(out)
    sheets.together("under the grid", made)
    return 0


def around(video: Path, name: str, thing: str) -> tuple[int, ...]:
    """The part of an image that a thing takes, with a little of the ground around it."""
    from lib import things
    from lib.frame import H, W
    p = things.cut(video, name).pieces[thing]
    left, top = (max(int(p.centre[k] - p.size[k] / 2) - 20, 0) for k in (0, 1))
    return left, top, min(int(p.size[0]) + 40, W - left), min(int(p.size[1]) + 40, H - top)


@dataclass
class Shown:
    """What of an image its shapes are shown for: its scripts' parts, and which shape each of them holds (lib/shapes.py, where)."""
    name: str
    of: object                 # lib/script.py, Picture
    image: Path
    found: object              # lib/shapes.py, Shapes; None for one in which nothing is set apart
    lines: list[dict]
    parts: list
    at: dict | None

    @property
    def to_write(self) -> list[str]:
        """The parts that its rows name and no line has yet."""
        return sorted({x for inner in self.of.things.values() for x in inner} - {p.name for p in self.parts}) if self.lines else []


def shapes(video: Path, a, opening: bool = False) -> int:
    """opening: every drawing's script begins, and the images alone are shown in which something is to be set by hand: under a grid, and with
    their shapes where a part is made of these."""
    import vectors
    from lib import guides, named, sheets
    from lib import shapes as flat
    folder, pictures = video / "images" / "grid", guides.pictures(video)
    folder.mkdir(exist_ok=True)
    if strange := [n for n in a.names if n not in pictures]:
        raise paths.Fail(f"«العناصر» lists no {', '.join(strange)}")
    images = {name: guides.named(video, name) for name in a.names}
    asked = [name for name in images if pictures[name].inner or not opening]
    cut = [name for name in asked if any(pictures[name].things.values()) or not opening]
    seen = dict(zip(cut, flat.of_all([images[n] for n in cut])))
    begun = named.begin(video, images, seen, pictures) if not a.at else {}
    shown, by_name, made = [], [], []
    for name in asked:
        lines, found = begun.get(name, []), seen.get(name)
        parts = [flat.part(d) for d in lines if d.get("shapes", "rest") != "rest"]
        x = Shown(name, pictures[name], images[name], found, lines, parts, flat.where(found, parts) if parts else None)
        if found:
            (folder / f"{name}-shapes.txt").write_text("".join(f"{found.said(n + 1)}\n" for n in range(len(found.sizes))), encoding="utf-8")
        shown.append(x)
        if opening and x.of.place and not x.to_write and not any(v == [] for d in lines for v in d.values()):
            by_name.append(name)
        elif opening and not x.of.place:
            made.append(things_shown(video, x, folder))
        else:
            made += whole_shown(x, [region(at) for at in a.at or []], folder)
    of_shapes = any(d.get("shapes", "rest") != "rest" for lines in begun.values() for d in lines)
    sheets.together(f"the shapes of {' '.join(x.name for x in shown if x.name not in by_name)}", made, vectors.WHOLE if of_shapes else "")
    if cut and not a.at:
        print(f"the colour, size and middle of each shape: {folder / 'N<nn>-shapes.txt'}")
    if begun:
        print(to_fill(video, shown, by_name, begun, images))
    return 0


def things_shown(video: Path, x: Shown, folder: Path) -> Path:
    """Of things apart, those alone in which something moves, each under a grid, and with its shapes where it has parts."""
    from lib import guides
    from lib import shapes as flat
    rows = []
    for thing, inner in x.of.things.items():
        if inner or x.of.joints[thing]:
            box = around(video, x.name, thing)
            views = [guides.part(guides.fitted(x.image), box, 700), *([flat.numbered(x.found, box, 700, parts=x.at)[0]] if inner else [])]
            rows.append(guides.row([guides.ruled(im, box) for im in views]))
    guides.column(rows).save(out := folder / f"{x.name}-shapes.png")
    return out


def whole_shown(x: Shown, asked: list[tuple], folder: Path) -> list[Path]:
    """An image beside its numbered shapes; and, larger, the parts of it that were asked for, or those where its shapes are crowded."""
    from lib import guides
    from lib import shapes as flat
    from lib.frame import H, W
    whole, out, large, tiles = (0, 0, W, H), [], set(), []
    for place in asked or flat.crowded(x.found, {n for p in x.parts for n in p.shapes if n not in p.inside}):
        im, numbers = flat.numbered(x.found, place, 760, parts=x.at)
        large |= {n for n in numbers if all(place[k] <= x.found.boxes[n - 1][k] and x.found.boxes[n - 1][k + 2] <= place[k] + place[k + 2] for k in (0, 1))}
        tiles.append(guides.ruled(im, place))
    if not asked:
        out.append(folder / f"{x.name}-shapes.png")
        guides.row([guides.ruled(im, whole) for im in (guides.part(guides.fitted(x.image), whole, 760), flat.numbered(x.found, whole, 760, large, x.at)[0])]).save(out[-1])
    if tiles:
        out.append(folder / f"{x.name}-shapes-at.png")
        guides.column([guides.row(tiles[k:k + 2]) for k in range(0, len(tiles), 2)]).save(out[-1])
    return out


def to_fill(video: Path, shown: list[Shown], by_name: list[str], begun: dict[str, list[dict]], images: dict[str, Path]) -> str:
    """What the drawings' scripts hold as they begin, and what is to be written in them."""
    from lib import named, planned
    out = [f"every drawing has its script, {video / 'vectors' / 'N<nn>' / 'edit' / 'N<nn>.jsonl'}: a line for its place, or for each of its things, that takes all "
           "its shapes; and for each of their joints, to be filled in, and of their parts:"]
    if by_name:
        out.append(f"the parts of {' '.join(by_name)} were all found by their names, and are written: vectors.py draw shows each of them alone")
    found = {name: [d for d in lines if d.get("shapes") != "rest"] for name, lines in begun.items() if name not in by_name}
    rest = [f"{name}:\n{''.join(map(named.line, lines))}" for name, lines in found.items() if lines]
    rest += [f"{x.name}, to be written now, a line each for {', '.join(gone)}: an outline drawn around it on the picture{', and its axis' if any('.' in y for y in gone) else ''}\n"
             for x in shown if (gone := x.to_write)]
    rest += [f"{new} takes the place of {old} in a scene: \"pivot\" in its line too, at the same place\n" for new, old in planned.in_place(video).items() if new.partition(".")[0] in images]
    return "\n".join([*out, "".join(rest).rstrip("\n") or "nothing"])


def run() -> int:
    import stage
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name, fn in (("ask", ask), ("sheet", sheet), ("shapes", shapes), ("grid", grid)):
        p = sub.add_parser(name)
        p.add_argument("video")
        p.set_defaults(fn=fn, names=[])
        if name == "ask":
            p.add_argument("--names", nargs="+", metavar="image", default=[])
        if name in ("grid", "shapes"):
            p.add_argument("names", nargs="+", metavar="image")
            p.add_argument("--at", action="append", help="a part of it, in the frame's pixels: left,top,width,height; as many as asked")
    a = ap.parse_args()
    video = paths.video(a.video)
    code = record.timed(video, " ".join(["images.py", a.cmd, *a.names]), a.fn, video, a)
    if a.cmd == "sheet" and not code:
        stage.goes_on(video)
    return code


if __name__ == "__main__":
    paths.main(run)
