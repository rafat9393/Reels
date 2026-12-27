#!/usr/bin/env python3
"""The scenes composed from their scripts, with their text, before AniCraft: from the reel's images (stage 02), then from the drawings
that are made over them (stage 03). The choice is always made by looking.

  python3 tools/board.py <video>              # every scene
  python3 tools/board.py <video> S03 S04      # these

The script is scenes/S03/scene.jsonl, one JSON object a line (# starts a comment). It is written once, and gains its motion in AniCraft.

  {"add": "N01"}
  {"add": "N02.man", "x": 560, "y": 1180, "size": 1300}
  {"add": "N03.bird", "x": [120, 540, 900], "y": [300, 220, 410], "size": [90, 130, 80], "at": 0.4, "each": 0.1}
  {"text": "L01-01", "x": 540, "y": 420, "ink": "#rrggbb", "accent": "#rrggbb"}
  {"move": "N03.bird", "at": 1.6, "for": 0.5, "to": {"x": [300, 610, 720], "y": 900}, "ease": "CubicIn"}
  {"swap": "N02.man", "to": "N02.man-bent", "at": "L01-02"}
  {"move": "N02.man", "at": "L01-02", "for": 0.3, "by": {"y": 60, "rotation": -8}, "ease": "BackOut"}
  {"move": "camera", "at": 2, "for": 1.2, "to": {"zoom": 130, "x": 600, "y": 800}, "ease": "CubicInOut"}
  {"sound": "<what is heard>", "at": 2.1}
  {"remove": "N03.bird", "at": 3.4}
  {"continue": "S02", "drop": ["N07.cup"]}

Times are seconds from the scene's start, or a line of the voice: "L01-02" (it starts), "L01-02.end", "L01-02+0.3".
add     a place, N01, which fills the frame, or a thing of an image, N02.man. x, y: where its middle stands. "size": the px of its longer
        side on the frame, or "scale" (1 = as on its image). "at", "until" (default the whole scene), "rotation", "alpha", "flip": true turns
        it to face the other way. "behind": what it goes under; the first added is at the back. "depth": px behind the stage, so that it
        moves less under the camera, and is drawn behind what has less. "in": what carries it from then on: it moves, turns and grows with
        that. "as": a name of its own, for one more of the same thing. "filters", "blend": as AniCraft takes them. "svg": the path of
        another SVG of the video, in place of a thing.
        A list gives as many copies as it has values: N03.bird:1, :2 … are their names, and N03.bird is all of them.
        What moves by itself in a thing or a place comes with it, but for what "without" names: ["hat"]; {"add": "N02.man.hat", "at": 2}
        brings it in later, where it lies.
continue the scene starts with all that the one before ended with, as it stood on its last frame, but for "drop"; what a cmd changed there
        is not carried over.
move    x, y (px on the stage), scale (1 = as it was placed), rotation (degrees) and alpha (0–1); of the camera x, y, zoom (percent: 100 is
        the whole frame) and rotation. "to" is where it ends, "by" how far it goes from where it is (scale, zoom and alpha times so much).
        "from" is where it starts, and where an element added in this scene stands until its first move. What ends at scale 0 or alpha 0
        has left the stage. "ease": a preset name or any easing AniCraft takes; without it the move is linear. The numbers of what is in
        another are said as that one was placed, wherever it has gone since.
swap    it shows another thing from then on, in its place, at its scale and as it is turned, or at "x", "y", "size"; it keeps its name.
remove  it leaves the stage, with what is in it.
"each"  of an add, a move, a swap or a remove of several: how many seconds each comes after the one before it. A list in a move gives each
        its own value.
text    the line's card, typed from the start of the line in the voice, on top of everything and fixed to the screen, until "until" (default
        the scene's end, or a later line that takes its place). x, y: the middle of its card. "ink", "accent": its colour and its keyword's;
        they stay for the lines after it. "type": "letter" types it by letters, not words; "align": "right".
sound   what is heard then, for stage 06.
cmd     {"cmd": "layer.set_opacity", "params": {"layer": "@N02.man", "opacity": 60}}: any AniCraft command (python3 tools/commands.py anicraft
        <word>), its frames from 0; the pictures of this tool do not show it. "@name" is the layer of an element, a text or the camera,
        "@name#symbol" its symbol; with "as": "x" its answer is kept, "@x#symbol" being one value of it. Those before the first move or swap
        run when everything is placed and nothing has moved yet, the others last.

It draws scenes/S03/board.png: how the scene starts, what has changed once each change has settled, and how it ends, over what its card
says; and of several scenes, three to a page, scenes/board.png, board-p2.png …
It FAILs a line of a script that cannot be, a scene without all its lines of text, one of them outside the safe area, or under 4.5:1 on what
is behind it at any moment while it is up, with the nearest place where it stands.
"""
from __future__ import annotations

import argparse
import contextlib
import os
import shutil
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from lib import paths, record

PAGE = 3      # scenes on a page, so that each is still seen
ASKED = ("المشهد وحده أولًا: يُكتب في «الجولات» ما يُرى فيه، كل شيء بالاسم الذي يعطيه له من لم يقرأ الاسكربت. ثم يُقرأ ما تحته: هل هو «التحول» الذي في بطاقته؟\n"
         "هل صار ما فيه مشهدًا واحدًا: بؤرة تسبق إليها العين وإطار ممتلئ حولها، وكل شيء بحجمه من غيره وعلى أرضه وفي ضوئه؟ وهل يزاحم سطر البؤرة، أو يمر تحته خط قوي؟\n"
         "وبجانب جاريه: هل يختلف من أين ننظر، وكم نقترب، وأين يقف النص؟")


def strip(plan, k: int):
    """The scene in a few frames side by side, each at 1/k, over what is said in it and the change its card says."""
    from lib import sheets, view
    from lib.frame import FPS
    from lib.script import field, scenes_of, shown
    from lib.stage import newest_script
    sc = plan.scene
    tiles = [sheets.Tile(sheets.framed(view.frame(plan, f), k, safe=False), f"{sc.sid}  {f / FPS:.2f} s") for f in plan.changes()]
    said = [" ".join(shown(newest_script(sc.video).lines[x].text) for x in sc.lines), f"التحول: {field(scenes_of(sc.video).card(sc.sid), 'التحول') or ''}"]
    return sheets.under(sheets.grid(tiles, cols=7, gap=10), said)


def composed(video: Path, sid: str) -> tuple[list[str], Path | None, bool]:
    """A scene drawn from its script: what fails in it, its picture, and whether that is as it was."""
    from lib import sheets, stage, view
    sc = stage.Scene(video, sid)
    if not sc.script.is_file():
        return [f"{sid}: no {sc.script}"], None, False
    if (plan := stage.Plan(sc)).errors:
        return [f"{sid} line {n}: {why}" for n, why in plan.errors], None, False
    fails = [f"{sid}: no text line for {', '.join(silent)}"] if (silent := [lid for lid in sc.lines if lid not in {t["id"] for t in plan.texts}]) else []
    fails += [f"{sid} {why}" for why in view.unread(plan, lambda f: view.frame(plan, f, text=False))]
    out = sheets.saved(strip(plan, 3), sc.dir / "board.png")
    return fails, out, out in sheets.AS_BEFORE


def pages(video: Path) -> dict[Path, list[str]]:
    """The scenes in the reel's order, three on a page: the pages, and which scenes each holds."""
    from lib import stage
    order = [sc.sid for sc in stage.scenes(video, [])]
    return {video / "scenes" / (f"board-p{k // PAGE + 1}.png" if k else "board.png"): order[k:k + PAGE] for k in range(0, len(order), PAGE)}


def make(video: Path, names: list[str]) -> int:
    from PIL import Image
    from lib import guides, sheets, stage, things
    asked = stage.scenes(video, names)
    for name in dict.fromkeys(x.partition(".")[0] for sc in asked if sc.script.is_file() for x in stage.used(sc)):
        with contextlib.suppress(paths.Fail):      # each image is cut once, before the scenes are drawn side by side
            things.held(video, name)
    with ProcessPoolExecutor(min(len(asked), os.cpu_count() or 1)) as pool:
        done = list(pool.map(composed, [video] * len(asked), [sc.sid for sc in asked]))
    fails = [f for said, *_ in done for f in said]
    print("\n".join(f"FAIL {f}" for f in fails) or "every scene stands as its script says, and every line stands out in it")
    files = {sc.sid: file for sc, (_, file, _) in zip(asked, done) if file}
    sheets.AS_BEFORE.update(file for _, file, same in done if same)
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
                        rows.append(im.convert("RGB").resize((round(im.width * 0.7), round(im.height * 0.7)), Image.LANCZOS))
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
