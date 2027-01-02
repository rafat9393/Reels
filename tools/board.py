#!/usr/bin/env python3
"""The scenes composed from their scripts, with their text, before AniCraft: from the images of their elements (stage 02), then from the
drawings that are made over these (stage 03); and the whole reel as it moves, with the voice.

  python3 tools/board.py <video>              # every scene
  python3 tools/board.py <video> S03 S04      # these

A scene's script is scenes/S03/scene.jsonl, one JSON object a line (# starts a comment). The first is written here, from its rows of «العناصر»
and «الحركة», its image and the voice; from then on it is the executor's.

  {"add": "N01", "depth": {"N01": <px>, "floor": <px>}}
  {"add": "N02.man", "on": "N01.floor"}
  {"add": "N03.bird", "x": [120, 540, 900], "y": [300, 220, 410], "size": [90, 130, 80], "at": 0.4, "each": 0.1}
  {"text": "L01-01"}
  {"move": "N02.man", "at": "L01-02", "for": 0.3, "by": {"y": 60, "rotation": -8}, "ease": "CubicOut"}
  {"move": "N02.man.arm", "at": 1.3, "for": [0.12, 0.3, 0.6], "by": [{"rotation": 14}, {"rotation": -6}, {}], "ease": ["CubicOut", "BackOut", "SineInOut"]}
  {"move": {"N02.man": [{"x": 30}, {}], "N02.man.arm": [{"rotation": -40}, {}], "camera": [{"zoom": 1.08}, {}]}, "at": "L01-02", "for": [0.1, 0.4]}
  {"move": "camera", "at": 0, "for": 2.8, "from": {"x": <px>, "zoom": <%>}, "to": {"x": <px>, "zoom": <%>}, "ease": "SineInOut"}
  {"swap": "N02.man.head", "to": "N02.head-tense", "at": "L01-02"}
  {"remove": "N03.bird", "at": 3.4}
  {"sound": "<what is heard>", "at": 2.1}
  {"continue": "S02", "drop": ["N07.cup"]}

Times are seconds from the scene's start, or a line of the voice: "L01-02" (it starts), "L01-02.end", "L01-02+0.3".
add     a place, which fills the frame, or a thing of an image with its joints and parts. x, y: where its middle stands. "size": the px of its
        longer side on the frame, or "scale" (1 = as on its image). What is left out of these is as the thing stands in the scene's image.
        "on": what it stands on, is in or is held by, on the stage already: a place or a part of one, or a thing, its part or its joint, which
        carries it from then on. "behind": what it goes under; the first added is at the back. "at", "until", "rotation", "alpha",
        "flip": true faces it the other way. "as": a name of its own, for one more of the same thing. "without": ["hat"], a part that does not
        come with it. Its colours, as in move. "filters": AniCraft's others, which the board does not draw. A list gives as many copies as it has values: N03.bird:1, :2 … are their names, and
        N03.bird is all of them.
        "depth": px behind the stage, 0 unless it is said, from -500 (before it) to 10000; one number, or each part its own. The nearer covers
        the deeper, and as the camera moves it goes and grows more: at 1000 half as much as at 0, at -500 twice as much.
move    of a thing, of a part about its axis, or of a joint, which bends the drawing there with all that lies beyond it: x, y (px), scale
        (1 = as it was placed), rotation (degrees, any number of turns), alpha (0–1), and its colours, 0 being its own: brightness, contrast,
        saturation (-100 to 100) and hue (degrees), which its parts take too. "by" is how far it goes from where it is, "to" where it
        ends, "from" where it starts; "comes" how far from its own place it starts, to end there. What ends at scale 0 or alpha 0 has left.
        "ease": Quad, Cubic, Quart, Quint, Sine, Circ, Back, Elastic or Bounce with In, Out or InOut, {"bezier": [x1, y1, x2, y2]} or
        {"custom": [[0, 0], …, [1, 1]]}; without it the move goes evenly.
        A list of states is a run, each from where the one before it ends, with one "for" and one "ease" for all or a list; in it "by" counts from
        where the line found the thing, so {} is back there. Several move in one line, each by its name with its own run.
        The camera's: x, y (where on the stage it looks), zoom (100 is the whole frame) and rotation. The closer it is, the farther it can go
        within the place's image.
swap    it shows another thing from then on, pivot on pivot, at its scale and as it is turned; it keeps its name. It may stand where one of its
        moves ends and the next starts.
text    a line, typed as it is spoken, over everything and fixed to the screen, where it is read best and clear of what passes there, until the next
        line; "x", "y" (the middle of its card), "ink", "accent" and "until" are for one that is to be otherwise. "type": "letter" types it by letters.
"each"  of several: how many seconds each comes after the one before it. A list in a move gives each its own value.
continue  the scene starts with all that the one before ended with, as it stood then, but for "drop".
cmd     {"cmd": "layer.select", "params": {"layer": "@N02.man", "select": true}}: any AniCraft command (tools/commands.py anicraft <word>), its
        frames from 0. "@name" is the layer of an element, a text or the camera, "@name#symbol" its symbol; "as": "x" keeps its answer.
—
It draws scenes/S03/board.png: large, the scene's image (images/S03.png) beside the frame of the scene that is most like it, first as it was
placed where the camera has moved; then its other frames, how it starts, what has changed once each change has settled, and how it ends; over
what is said in it, what moves with it, and how far the camera takes what stands at each depth over the screen, the nearest first. And of several
scenes, two to a page, scenes/board.png, board-p2.png … And scenes/S03/clip.mp4, the scene as it moves, and of all of them, with the voice,
scenes/preview.mp4. A place or a thing that is not drawn yet goes whole; what would move, swap or cover in it waits for its drawing.
It FAILs a line of a script that cannot be, a camera that sees past all that is drawn of a place, a scene without all its lines of text, one of
them outside the safe area, or under 4.5:1 on what is behind it at any moment while it is up, with the places where it stands; a row of «الحركة»
that does not happen with its line (from 0.3 s before it starts until the next one does), or that a phone does not show; a line, or two seconds, in
which nothing that moves with it goes 40 px where it goes farthest, the camera and the text aside; and what no longer touches the thing that it is
on, once it has come there or one of its own moves has ended. In a scene that passes, Gemini Decision looks at the clip: it FAILs one in which
someone or something stands on nothing, a broken piece is left in the air, a limb has no body or a large part of something is missing.
"""
from __future__ import annotations

import argparse
import functools
import json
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
    from lib.planned import REST, newest_script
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


def composed(video: Path, sid: str) -> tuple[list[str], Path | None, bool, tuple | None, dict]:
    """A scene drawn from its script: what fails in it, its picture, whether that is as it was, how it moves, and the other places of its text. One
    that is as it was last drawn in this stage is not drawn again."""
    from lib import guides, motion, planned, sheets, view, words
    from lib.script import scenes_of
    sc, table, in_hand = planned.Scene(video, sid), scenes_of(video), record.in_hand(video)[0]
    out, clip, kept = sc.dir / "board.png", sc.dir / "clip.mp4", sc.dir / "board.json"
    if not sc.script.is_file():
        return [f"{sid}: no {sc.script}"], None, False, None, {}
    was, image = json.loads(kept.read_text(encoding="utf-8")) if kept.is_file() else {}, guides.find(video, sid)

    def now(plan) -> tuple[str, str, str]:
        """All that it is made from and shown beside; how it moves; and what it is drawn and checked by besides."""
        of, version = motion.laid(plan)
        beside = [table.moves(sid), table.change(sid), guides.digest(image) if image else "", in_hand, tools()]
        return of, version, record.short(f"{of} {sc.start} {sc.frames} {sc.voice} {beside}")
    plan = planned.Plan(sc)
    if was and out.is_file() and clip.is_file() and not plan.errors:
        of, version, made = now(plan)
        if made == was["made"]:
            return was["fails"], out, True, (of, version, clip), {}
    others = words.settle(sc)
    if (plan := planned.Plan(sc)).errors:
        return [f"{sid} line {n}: {why}" for n, why in plan.errors], None, False, None, {}
    fails = [f"{sid}: no text line for {', '.join(silent)}"] if (silent := [lid for lid in sc.lines if lid not in {t["id"] for t in plan.texts}]) else []
    fails += [f"{sid} {why}" for why in view.unread(plan, lambda f: view.frame(plan, f, text=False))]
    if in_hand != "03":      # how it moves is the business of the stages before and after the drawings
        fails += [f"{sid}: {why}" for why in motion.faults(plan, table.moves(sid))]
    sheets.saved(strip(plan), out)
    of, version, made = now(plan)
    drawn = record.short(f"{of} {sc.start} {sc.frames} {sc.voice}")
    if not (clip.is_file() and was.get("clip") == drawn):
        film(plan, clip)
    paths.whole(kept, json.dumps({"made": made, "clip": drawn, "fails": fails}, ensure_ascii=False, indent=1) + "\n")
    return fails, out, out in sheets.AS_BEFORE, (of, version, clip), others


@functools.cache
def tools() -> str:
    return record.short(b"".join(f.read_bytes() for f in sorted((paths.REPO / "tools").rglob("*.py"))))


def film(plan, out: Path) -> None:
    """A scene's clip, its text typed with the voice."""
    from lib import media, view
    frames, twice = plan.scene.frames, 1 + any(e.piece.file.suffix == ".svg" for e in plan.elements.values())      # drawings take longer: each of their frames stands for two
    media.film((im for f in range(0, frames, twice) for im in [view.frame(plan, f, k=0.5, typed=True)] * min(twice, frames - f)), out)


def pages(video: Path) -> dict[Path, list[str]]:
    """The scenes in the reel's order, PAGE on a page: the pages, and which scenes each holds."""
    from lib import planned
    order = [sc.sid for sc in planned.scenes(video, [])]
    return {video / "scenes" / (f"board-p{k // PAGE + 1}.png" if k else "board.png"): order[k:k + PAGE] for k in range(0, len(order), PAGE)}


def make(video: Path, names: list[str]) -> int:
    from lib import first, judge, media, planned, sheets, things
    from lib.script import scenes_of
    asked = planned.scenes(video, names)
    if new := first.begin(video, names):
        said, shown = planned.answered(begun := [sc for sc in asked if sc.sid in new], scenes_of(video), paths.ROOM * 4 // 5)
        later = "".join(f", {sc.script.relative_to(video)}" for sc in begun[len(shown):])
        print("\n\n".join([f"written from their rows, their images and the voice, to go on from{later}:", *said, ""]))
    things.side_by_side(video, [x.partition(".")[0] for sc in asked if sc.script.is_file() for x in planned.used(sc)], things.held)
    with ProcessPoolExecutor(min(len(asked), os.cpu_count() or 1)) as pool:
        done = list(pool.map(composed, [video] * len(asked), [sc.sid for sc in asked]))
    fails = [f for said, *_ in done for f in said]
    if record.in_hand(video)[0] in ("02", "03"):
        fails += judge.stops(video, [judge.Look(sc.sid, [], of, version, clip.read_bytes) for sc, (said, _, _, now, _) in zip(asked, done) if not said for of, version, clip in [now]])
    if not names and all(now for *_, now, _ in done):
        reel = video / "scenes" / "preview.mp4"
        length = media.joined([now[-1] for *_, now, _ in done], reel, video / planned.timings(video)["audio"]["file"])
        print(f"the reel as it moves now, with the voice: {reel} ({length:.2f} s)")
    if others := "; ".join(f"{lid} at {' or '.join(at)}" for *_, more in done for lid, at in more.items()):
        print(f"where the text is read too: {others}")
    print("\n".join(f"FAIL {f}" for f in fails) or "every scene stands as its script says, and every line stands out in it")
    files = {sc.sid: file for sc, (_, file, *_) in zip(asked, done) if file}
    record.made(video, ("02",), "scenes", {sc.sid: planned.told_apart(sc) for sc in asked if sc.sid in files})
    sheets.AS_BEFORE.update(file for _, file, same, *_ in done if same)
    if files and sheets.together("the scenes composed", paged(video, {*files}) if len(files) > 1 else [*files.values()]):
        print(ASKED)
    return 1 if fails else 0


def paged(video: Path, sids: set[str]) -> list[Path]:
    """The pages that hold these scenes, made again."""
    from PIL import Image
    from lib import guides, sheets
    out = []
    for page, held in pages(video).items():
        if sids & set(held):
            rows = []
            for file in (video / "scenes" / sid / "board.png" for sid in held):
                if file.is_file():
                    with Image.open(file) as im:
                        rows.append(im.convert("RGB"))
            out.append(sheets.saved(guides.column(rows, 24), page))
    return out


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
