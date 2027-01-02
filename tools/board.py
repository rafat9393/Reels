#!/usr/bin/env python3
"""The scenes composed from their scripts, with their text, before AniCraft: from the images of their elements (stage 02), then from the
drawings that are made over these (stage 03); and the whole reel as it moves, with the voice. The choice is always made by looking.

  python3 tools/board.py <video>              # every scene
  python3 tools/board.py <video> S03 S04      # these

The script is scenes/S03/scene.jsonl, one JSON object a line (# starts a comment). Of a scene that has none the first is written here, from its rows
of «العناصر» and «الحركة», its image and the voice; from then on it is the executor's.

  {"add": "N01", "depth": {"N01": <px>, "floor": <px>}}
  {"add": "N02.man", "on": "N01.floor"}
  {"add": "N03.bird", "x": [120, 540, 900], "y": [300, 220, 410], "size": [90, 130, 80], "at": 0.4, "each": 0.1}
  {"text": "L01-01", "x": 540, "y": 420, "ink": "#rrggbb", "accent": "#rrggbb"}
  {"move": "N03.bird", "at": 1.6, "for": 0.5, "to": {"x": [300, 610, 720], "y": 900}}
  {"move": "N02.man", "at": "L01-02", "for": 0.3, "by": {"y": 60, "rotation": -8}}
  {"swap": "N02.man.head", "to": "N02.head-tense", "at": "L01-02"}
  {"move": "camera", "at": 0, "for": 2.8, "from": {"x": <px>, "zoom": <%>}, "to": {"x": <px>, "zoom": <%>}, "ease": "SineInOut"}
  {"sound": "<what is heard>", "at": 2.1}
  {"remove": "N03.bird", "at": 3.4}
  {"continue": "S02", "drop": ["N07.cup"]}

Times are seconds from the scene's start, or a line of the voice: "L01-02" (it starts), "L01-02.end", "L01-02+0.3".
add     a place, N01, which fills the frame, or a thing of an image, N02.man, with the joints and parts that its row names once it is drawn:
        until then what moves, swaps or covers with these waits. x, y: where its middle stands. "size": the px of its longer side on the
        frame, or "scale" (1 = as on its image). What a thing's line does not say of these is as the thing stands in the scene's image.
        "on": what it stands on, is in or is held by, on the stage already: it is as deep as that, and over it. A place, or a part of one; or a
        thing, a part of it or a joint, which carries it from then on: it moves, turns and grows with that.
        "at", "until" (default the whole scene), "rotation", "alpha", "flip": true turns it to face the other way.
        "behind": what it goes under; the first added is at the back. "as": a name of its own, for one more of the same thing.
        "depth": px behind the stage, 0 unless it is said, up to 10000; below 0, down to -500, it stands before the stage. While the camera
        rests everything is as it was placed; as it moves, what is deeper goes and grows less: at 1000 half as far as at 0, at -500 twice as
        far. The nearer covers the deeper. One number is for all of it; else each has its own by its name, and what is not named is as deep
        as what it is of. A place that is not drawn yet goes whole, behind the rest, with what of it is nearest the stage.
        A list gives as many copies as it has values: N03.bird:1, :2 … are their names, and N03.bird is all of them.
continue the scene starts with all that the one before ended with, as it stood on its last frame, but for "drop".
move    x, y (px on the stage), scale (1 = as it was placed), rotation (degrees, any number of turns) and alpha (0–1). "to" is where it ends,
        "by" how far it goes from where it is (scale and alpha times so much). "comes" is how far from its place it starts, and its place is where
        it ends. "from" is where it starts, and where an element added in this scene stands until its first move. What ends at scale 0 or alpha 0
        has left the stage. The numbers of what is on a thing are said as that thing was placed, wherever it has gone since. "ease": Quad, Cubic, Quart, Quint, Sine, Circ, Back, Elastic or Bounce with In,
        Out or InOut (CubicOut), {"bezier": [x1, y1, x2, y2]} or {"custom": [[0, 0], …, [1, 1]]}; without it the move goes evenly.
        The camera's: x, y (where on the stage it looks), zoom (percent: 100 is the whole frame) and rotation. The closer it is, the farther
        it can go within the place's image.
swap    it shows another thing from then on, in its place, pivot on pivot where both are drawn with one, at its scale and as it is turned, or
        at "x", "y", "size"; it keeps its name.
remove  it leaves the stage, with what it carries.
"each"  of an add, a move, a swap or a remove of several: how many seconds each comes after the one before it. A list in a move gives each
        its own value.
text    the line's card, typed from the start of the line in the voice, on top of everything and fixed to the screen, until "until" (default
        the scene's end, or a later line that takes its place). x, y: the middle of its card. "ink", "accent": its colour and its keyword's;
        they stay for the lines after it. "type": "letter" types it by letters, not words; "align": "right".
sound   what is heard then, for stage 06.

It draws scenes/S03/board.png: large, the scene's image (images/S03.png) beside the frame of the scene that is most like it, first as it was
placed where the camera has moved; then its other frames, how it starts, what has changed once each change has settled, and how it ends; over
what is said in it, what moves with it, and how far the camera takes what stands at each depth over the screen, the nearest first. And of several scenes, two to a
page, scenes/board.png, board-p2.png …
And it makes scenes/S03/clip.mp4, the scene as it moves, and of all of them, with the voice, scenes/preview.mp4.
It FAILs a line of a script that cannot be, a camera that sees past all that is drawn of a place, a scene without all its lines of text, one of
them outside the safe area, or under 4.5:1 on what is behind it at any moment while it is up, with the places where it stands; a row of «الحركة»
that does not happen with its line (from 0.3 s before it starts until the next one does); seconds in which nothing is seen to move: two or more
of them, and no corner of a thing goes 40 px, the camera and the text aside; and what no longer touches the thing that it is on, once it has come
there or one of its own moves has ended. What waits for its drawing counts as it will move. In a scene that passes, Gemini Decision looks at the
clip: it FAILs one in which someone or something stands on nothing, a broken piece is left in the air, a limb has no body or a large part of
something is missing.
"""
from __future__ import annotations

import argparse
import os
import shutil
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from lib import paths, record

PAGE = 2      # scenes on a page, so that each is still seen
ASKED = ("المشهد بجانب صورته: هل كل شيء فيه في موضعه منها وبحجمه، على ما يقف عليه وداخل ما هو داخله؟\n"
         "ثم لحظاته: هل يبدأ فيها ما كُتب تحتها؟ وهل يسبق القريب البعيد بما يُرى على هاتف، ويبقى كل شيء على ما يقف عليه؟ وهل يزاحم سطر البؤرة، أو يمر تحته خط قوي؟")


def strip(plan):
    """The scene's image beside the frame most like it, and its other frames small, over what is said in it and what moves with it."""
    from PIL import ImageChops, ImageStat
    from lib import guides, sheets, view
    from lib.frame import FPS
    from lib.script import scenes_of, shown
    from lib.stage import REST, newest_script
    sc, small = plan.scene, lambda im, k: sheets.framed(im, k, safe=False)
    image, frames = guides.find(sc.video, sc.sid), {f: view.frame(plan, f) for f in plan.changes()}
    whole = guides.fitted(image) if image else frames[0]
    placed = {f: view.frame(plan, f, text=False, camera=False) for f in frames}
    near = min(frames, key=lambda f: sum(ImageStat.Stat(ImageChops.difference(small(placed[f], 8), small(whole, 8))).mean))
    large = [sheets.Tile(small(whole, 3), f"{sc.sid}, its image")] if image else []
    if plan.camera_at(near) != REST:
        large.append(sheets.Tile(small(placed[near], 3), "as it was placed"))
    large.append(sheets.Tile(small(frames.pop(near), 3), f"{sc.sid}  {near / FPS:.2f} s"))
    rows = [sheets.grid(large, cols=3, gap=10)]
    if frames:
        rows.append(sheets.grid([sheets.Tile(small(im, 6), f"{f / FPS:.2f} s") for f, im in frames.items()], cols=-(-len(frames) // 2) if len(frames) > 1 else 1, gap=10))
    said = [" ".join(shown(newest_script(sc.video).lines[x].text) for x in sc.lines), *scenes_of(sc.video).change(sc.sid)]
    if plan.camera_moves:
        said.append("الكاميرا تنقل على الشاشة: " + "؛ ".join(f"{'، '.join(names)} {plan.swept(px):.0f} px" for px, names in plan.distances().items()))
    return sheets.under(guides.row(rows, 0), said)


def composed(video: Path, sid: str) -> tuple[list[str], Path | None, bool, tuple | None]:
    """A scene drawn from its script: what fails in it, its picture, whether that is as it was, and how it moves."""
    from lib import motion, sheets, stage, view
    from lib.script import scenes_of
    sc = stage.Scene(video, sid)
    if not sc.script.is_file():
        return [f"{sid}: no {sc.script}"], None, False, None
    if (plan := stage.Plan(sc)).errors:
        return [f"{sid} line {n}: {why}" for n, why in plan.errors], None, False, None
    fails = [f"{sid}: no text line for {', '.join(silent)}"] if (silent := [lid for lid in sc.lines if lid not in {t["id"] for t in plan.texts}]) else []
    fails += [f"{sid} {why}" for why in view.unread(plan, lambda f: view.frame(plan, f, text=False))]
    if record.in_hand(video)[0] != "03":      # how it moves is the business of the stages before and after the drawings
        fails += [f"{sid}: {why}" for why in motion.faults(plan, scenes_of(video).moves(sid))]
    out = sheets.saved(strip(plan), sc.dir / "board.png")
    return fails, out, out in sheets.AS_BEFORE, moving(plan)


def moving(plan) -> tuple[str, str, Path]:
    """A scene's clip, its text typed with the voice, kept until something that it is made from is another; and all of that, and how it moves."""
    from lib import media, motion, view
    sc, (of, version) = plan.scene, motion.laid(plan)
    out, kept, now = sc.dir / "clip.mp4", sc.dir / "clip.txt", record.short(f"{of} {sc.start} {sc.frames} {sc.voice}")
    if not (out.is_file() and kept.is_file() and kept.read_text(encoding="utf-8") == now):
        twice = 1 + any(e.piece.file.suffix == ".svg" for e in plan.elements.values())      # drawings take longer: each of their frames stands for two
        media.film((im for f in range(0, sc.frames, twice) for im in [view.frame(plan, f, k=0.5, typed=True)] * min(twice, sc.frames - f)), out)
        kept.write_text(now, encoding="utf-8")
    return of, version, out


def pages(video: Path) -> dict[Path, list[str]]:
    """The scenes in the reel's order, PAGE on a page: the pages, and which scenes each holds."""
    from lib import stage
    order = [sc.sid for sc in stage.scenes(video, [])]
    return {video / "scenes" / (f"board-p{k // PAGE + 1}.png" if k else "board.png"): order[k:k + PAGE] for k in range(0, len(order), PAGE)}


def make(video: Path, names: list[str]) -> int:
    from PIL import Image
    from lib import first, guides, judge, media, sheets, stage, things
    asked = stage.scenes(video, names)
    if new := first.begin(video, names):
        print(f"written from their rows, their images and the voice, to go on from: {' '.join(f'scenes/{sid}/scene.jsonl' for sid in new)}")
        if unsure := [f"{sid} {', '.join(names_)}" for sid, names_ in new.items() if names_]:
            print(f"not surely found in their scene's image, so their numbers are to be set by eye: {'; '.join(unsure)}")
    things.side_by_side(video, [x.partition(".")[0] for sc in asked if sc.script.is_file() for x in stage.used(sc)], things.held)
    with ProcessPoolExecutor(min(len(asked), os.cpu_count() or 1)) as pool:
        done = list(pool.map(composed, [video] * len(asked), [sc.sid for sc in asked]))
    fails = [f for said, *_ in done for f in said]
    if record.in_hand(video)[0] in ("02", "03"):
        fails += judge.stops(video, [judge.Look(sc.sid, [], of, version, clip.read_bytes) for sc, (said, *_, now) in zip(asked, done) if not said for of, version, clip in [now]])
    if not names and all(now for *_, now in done):
        reel = video / "scenes" / "preview.mp4"
        length = media.joined([now[-1] for *_, now in done], reel, video / stage.timings(video)["audio"]["file"])
        print(f"the reel as it moves now, with the voice: {reel} ({length:.2f} s)")
    print("\n".join(f"FAIL {f}" for f in fails) or "every scene stands as its script says, and every line stands out in it")
    files = {sc.sid: file for sc, (_, file, *_) in zip(asked, done) if file}
    record.made(video, ("02",), "scenes", {sc.sid: stage.told_apart(sc) for sc in asked if sc.sid in files})
    sheets.AS_BEFORE.update(file for _, file, same, _ in done if same)
    seen = list(files.values())
    if len(files) > 1:
        seen = []
        for page, held in pages(video).items():
            if not files.keys() & set(held):
                continue
            rows = []
            for file in (video / "scenes" / sid / "board.png" for sid in held):
                if file.is_file():
                    with Image.open(file) as im:
                        rows.append(im.convert("RGB"))
            seen.append(sheets.saved(guides.column(rows, 24), page))
    if seen and sheets.together("the scenes composed", seen):
        print(ASKED)
    return 1 if fails else 0


def whole(video: Path, out: Path) -> int:
    """What a gate sees of the reel: every scene, on pages that stay as they were approved."""
    failed = make(video, [])
    for old in (out, *out.parent.glob(f"{out.stem}-p[0-9]*.png")):
        old.unlink(missing_ok=True)
    kept = [Path(shutil.copyfile(page, out.with_name(out.stem + page.stem.removeprefix("board") + ".png"))) for page in pages(video) if page.is_file()]
    if (reel := video / "scenes" / "preview.mp4").is_file():
        kept.append(Path(shutil.copyfile(reel, out.with_name(out.stem.replace("board", "preview").replace("scenes", "preview") + ".mp4"))))
    print(f"the reel's scenes, to hand over: {' '.join(str(f.relative_to(video)) for f in kept)}")
    return failed


def run() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("video")
    ap.add_argument("scenes", nargs="*", metavar="scene")
    a = ap.parse_args()
    video = paths.video(a.video)
    return record.timed(video, f"board.py {' '.join(a.scenes)}".strip(), make, video, a.scenes)


if __name__ == "__main__":
    paths.main(run)
