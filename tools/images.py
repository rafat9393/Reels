#!/usr/bin/env python3
"""The images the reel is drawn over: the four looks and the image of every drawing (stage 02), and an image as the drawing
is made over it (stage 03). The choice is always made by looking.

  python3 tools/images.py sheet <video>                             # the four looks side by side; then every scene as its image, what
        the voice says over it, and its change
  python3 tools/images.py shapes <video> N01 N02                    # an image's flat shapes, each with its number, for the "part" lines of
        the drawing's script: the image beside its shapes, and the places where small ones crowd, larger
  python3 tools/images.py shapes <video> N01 --at 320,900,400,500   # these parts of it larger instead: left, top, width, height
  python3 tools/images.py grid  <video> N01 --at 320,900,400,500    # a part of the image under a numbered grid, beside the same part of the
        drawing once it is built, and its outlines over the image; without --at, the whole image

The files, as the generator gives them (png, jpg or webp), in <video>/images/:
  look-1 … look-4   the same scene in four looks
  N01               a drawing's image: its whole artboard, as its first scene shows it
  N01-S04           the same place from the same camera, for a later scene of that drawing that shows it otherwise
  bare-N01          and any other name but these: a help for the drawing, as the same place with nothing in front of it
Every one is seen at 1080×1920, filling the frame.
"""
from __future__ import annotations

import argparse
from pathlib import Path

from lib import paths, record


ASKED = ("الصورة وحدها أولًا: يُكتب في «الجولات» ما يُرى فيها، كل شيء بالاسم الذي يعطيه له من لم يقرأ الاسكربت. ثم يُقرأ ما تحتها: هل هي المشهد قبل أن يقع "
        "تحوله، وفيها كل ما يحتاجه ليقع؟ وما نقص، أو قال معنى آخر، يُولَّد بوصف أوضح أو تُغيَّر فكرته.\n"
        "هل الشخص هو نفسه، وهل يد واحدة رسمتها كلها، بحواف واضحة لكل شيء فيها؟ وهل يختلف كل مشهد عن جاره؟ وهل في كل صورة مكان هادئ لأسطرها، فاتح بوضوح أو داكن بوضوح؟")


def looks(video: Path, version: int) -> list[str]:
    """The board of the four looks, and which of them are not there."""
    from lib import guides, sheets
    files = {n: guides.find(video, f"look-{n}") for n in range(1, 5)}
    if missing := [f"look-{n}: no image in {video / 'images'}" for n, f in files.items() if not f]:
        return missing
    sheets.together("the four looks", sheets.pages([sheets.Tile(sheets.framed(guides.fitted(f), 2), str(n)) for n, f in files.items()],
                                                   video / "images" / f"looks-v{version}.png", cols=4))
    return []


def sheet(video: Path, a) -> int:
    from lib import guides, sheets
    from lib.script import Scenes, Script, field, shown
    script = Script(paths.newest(video / "script", "script"))
    scenes = Scenes(paths.newest(video / "script", "scenes"), script.order)
    fails = looks(video, paths.version(scenes.path))
    if not [*(video / "images").glob("N*")]:      # the looks come first
        print("\n".join(f"FAIL {f}" for f in fails))
        return 1 if fails else 0
    tiles, begun, names, missing = [], set(), set(), []
    for s in scenes.rows:
        said = [*(shown(script.lines[x].text) for x in s.lines or [] if x in script.lines), f"التحول: {field(s.card or '', 'التحول') or ''}"]
        for drawing in s.drawings:
            own = f"{drawing}-{s.id}"
            name = own if drawing in begun and guides.find(video, own) else drawing
            begun.add(drawing)
            names.add(name)
            if file := guides.find(video, name):
                tiles.append(sheets.Tile(sheets.under(sheets.framed(guides.fitted(file), 3), said), f"{s.id}  {name}"))
            else:
                missing.append(name)
    fails += [f"{name}: no image in {video / 'images'}" for name in dict.fromkeys(missing)]
    fails += [f"{f.name}: the scenes have no such drawing, or no such later scene of it" for f in sorted((video / "images").glob("N*")) if f.stem not in names]
    print("\n".join(f"FAIL {f}" for f in fails) or "every drawing has its image")
    if tiles:
        sheets.together("the images, the safe area drawn on each", sheets.pages(tiles, video / "images" / f"sheet-v{paths.version(scenes.path)}.png", cols=4, per=8), ASKED)
    return 1 if fails else 0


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
        views, built = [guides.fitted(guides.named(video, name))], video / "vectors" / name.partition("-")[0] / "edit" / f"{name}.png"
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


def shapes(video: Path, a) -> int:
    from lib import guides, sheets
    from lib import shapes as flat
    from lib.frame import H, W
    folder, made = video / "images" / "grid", []
    folder.mkdir(exist_ok=True)
    files = [guides.named(video, name) for name in a.names]
    for name, file, found in zip(a.names, files, flat.of_all(files)):
        places, large, near = [region(x) for x in a.at or []] or flat.crowded(found), set(), []
        if places:
            tiles = []
            for at in places:
                im, numbers = flat.numbered(found, at, 760)
                large |= {n for n in numbers if all(at[k] <= found.boxes[n - 1][k] and found.boxes[n - 1][k + 2] <= at[k] + at[k + 2] for k in (0, 1))}
                tiles.append(guides.ruled(im, at))
            near = [folder / f"{name}-shapes-at.png"]
            guides.column([guides.row(tiles[k:k + 2]) for k in range(0, len(tiles), 2)]).save(near[0])
        if not a.at:
            whole = (0, 0, W, H)
            made.append(folder / f"{name}-shapes.png")
            guides.row([guides.ruled(im, whole) for im in (guides.part(guides.fitted(file), whole, 760), flat.numbered(found, whole, 760, large)[0])]).save(made[-1])
            (folder / f"{name}-shapes.txt").write_text("".join(f"{found.said(n + 1)}\n" for n in range(len(found.sizes))), encoding="utf-8")
        made += near
    sheets.together(f"the shapes of {' '.join(a.names)}", made)
    if not a.at:
        print(f"the colour, size and middle of each shape: {folder / 'N<nn>-shapes.txt'}")
    return 0


def run() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name, fn in (("sheet", sheet), ("shapes", shapes), ("grid", grid)):
        p = sub.add_parser(name)
        p.add_argument("video")
        p.set_defaults(fn=fn, names=[])
        if name in ("grid", "shapes"):
            p.add_argument("names", nargs="+", metavar="image")
            p.add_argument("--at", action="append", help="a part of it, in the frame's pixels: left,top,width,height; as many as asked")
    a = ap.parse_args()
    video = paths.video(a.video)
    return record.timed(video, " ".join(["images.py", a.cmd, *a.names]), a.fn, video, a)


if __name__ == "__main__":
    paths.main(run)
