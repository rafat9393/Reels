#!/usr/bin/env python3
"""Every on-screen line of the script as a transparent PNG card, in its colours and its place on its scene: on the scene's image
(stage 02), then on the drawing made over it (stage 03). The cards go into AniCraft as pictures (stages 04 and 05).

  python3 tools/text_cards.py <video>                      # the newest text/cards-v<k>.json, into text/v<k>/
  python3 tools/text_cards.py <video> --scenes S04,S07     # these scenes alone; the cards made before stay

The executor writes the file, and adds to it as the work grows:
  {"S01": {"drawing": "N01", "ink": "#...", "accent": "#...", "lines": {"L01-01": {"x": 540, "y": 430}, "L01-02": {...}}}, "S02": ...}
  x, y          the centre of the line's card on the frame; tools/scene.py puts it there unless the scene's script moves it
  ink, accent   the text's colour, and the keyword's where a line has one
  "type"        "word" (the default) or "letter": the typing's step. "align": "center" (the default) or "right"
  ink, accent, type and align are given for the scene, or for one line beside its x and y

In the script {word} is the keyword, and // breaks the line; what does not fit the safe width is broken at the most balanced place.

Writes <line>.png, <line>.type/01.png, 02.png… (the line as it is typed, the last step equal to the card), cards.json, report.txt, and
sheet.png (sheet-p2.png…): every scene with its lines in their places, on a frame each where they would cover one another. A scene
stands as its drawing shows it, and as its image does until the image is drawn. vectors.py board makes them all again on the drawings.

FAIL (exit 1): ink or accent under 4.5:1 on what is right behind the letters, or letters outside the safe area, each with the nearest
place where the line stands in its colours, or that the picture has none; a line in two scenes, in none, or not in the script; over 24
typing steps; a seam at a letter join; letters cut at the card's edge; a font that is not the pinned one.
"""
from __future__ import annotations

import argparse
import json
import shutil
from dataclasses import dataclass
from pathlib import Path

from lib import paths, record
from lib.frame import EDGE

LOOK = {"ink", "accent", "type", "align"}      # given for a scene, or for one line of it
SCENE, LINE = {"drawing", "lines"}, {"x", "y"}


def read(file: Path) -> dict:
    """The executor's file, with everything wrong in its form found at once."""
    spec, bad = json.loads(file.read_text(encoding="utf-8")), []
    for name, given, must in [(sid, scene, SCENE) for sid, scene in spec.items()] + \
            [(lid, own, LINE) for scene in spec.values() for lid, own in scene.get("lines", {}).items()]:
        if odd := set(given) - must - LOOK:
            bad.append(f"{name} takes no {', '.join(sorted(odd))}, only {', '.join(sorted(must | LOOK))}")
        if missing := must - set(given):
            bad.append(f"{name}: no {', '.join(sorted(missing))}")
    homes = {}
    for sid, scene in spec.items():
        for lid in scene.get("lines", {}):
            homes.setdefault(lid, []).append(sid)
    bad += [f"{lid} is in {' and '.join(at)}" for lid, at in homes.items() if len(at) > 1]
    if bad:
        raise paths.Fail(f"{file}\n" + "\n".join(bad))
    return spec


@dataclass
class Shown:
    """A scene's frame with lines in their places."""
    scene: str
    drawing: str
    on: str                  # what the lines were measured on: N03, or its image
    frame: object            # a picture
    boxes: list[tuple]
    labels: list[str]
    ok: bool = True


def ground(video: Path, drawing: str, sid: str) -> tuple:
    """What a scene's lines stand on: its drawing, or the image until it is drawn, or drawn again after the image changed."""
    from lib import guides, svg
    drawn, image = video / "vectors" / drawing / "drawing.svg", guides.find(video, f"{drawing}-{sid}") or guides.find(video, drawing)
    if drawn.is_file() and not (image and image.stat().st_mtime > drawn.stat().st_mtime):
        return svg.scene_frame(drawn.parent, sid), drawing
    if not image:
        raise paths.Fail(f"{drawing} has no image in {video / 'images'}, and is not drawn")
    return guides.fitted(image).convert("RGBA"), f"{image.stem}'s image"


def place_for(card, say: dict, plain, colours: list[str]) -> str:
    """Where a line that does not stand would, for the executor to choose from."""
    from lib import cards
    near = lambda colours: cards.nearest(card, say["x"], say["y"], plain, colours)
    if at := near(colours):
        return f"in these colours it stands at x {at[0]:g}, y {at[1]:g}, the nearest place"
    a, b, c, d = card.getchannel("A").getbbox()
    others = " and ".join(f"{colour} at x {at[0]:g}, y {at[1]:g}" for colour in ("#FFFFFF", "#000000") if (at := near([colour])))
    return (f"no place on it holds its {c - a + 2 * EDGE}×{d - b + 2 * EDGE} in these colours, " + (f"but {others} would" if others else "nor in white or black"))


def scene_cards(video: Path, sid: str, scene: dict, script, out: Path, fails: list[str]) -> tuple[list[dict], list[Shown]]:
    """The cards of one scene, and its frames with them in their places."""
    from lib import cards
    under, on = ground(video, scene["drawing"], sid)
    plain, kept, shown = under.convert("RGB"), [], []
    for lid, own in scene["lines"].items():
        line, say = script.lines.get(lid), {**{k: v for k, v in scene.items() if k in LOOK}, **own}
        used = ("ink", "accent") if line and "{" in line.text else ("ink",)
        wrong = [f"no such line in {script.path.name}"] if not line else [f"no {k}" for k in used if k not in say]
        if line and line.token not in cards.TOKENS:
            wrong.append(f"unknown size {line.token!r}")
        if wrong:
            fails += [f"{lid}: {w}" for w in wrong]
            continue
        card = cards.make(line, say["ink"], say.get("accent"), say.get("align", "center"), say.get("type", "word"))
        more, lowest, box = cards.stands(card.image, say["x"], say["y"], plain, {k: say[k] for k in used})
        if more:
            more[-1] += f"; {place_for(card.image, say, plain, [say[k] for k in used])}"
        fails += [f"{lid} on {on}: {w}" for w in card.fails + more]
        card.image.save(out / card.kept["file"])
        steps = out / card.kept["type"]["dir"]
        shutil.rmtree(steps, ignore_errors=True)
        steps.mkdir()
        for i, im in enumerate(card.steps, 1):
            im.save(steps / f"{i:02d}.png")
        kept.append({**card.kept, "scene": sid, "x": say["x"], "y": say["y"], "box": box, "ink": say["ink"], "accent": say.get("accent")})
        apart = lambda b: box[2] <= b[0] or b[2] <= box[0] or box[3] <= b[1] or b[3] <= box[1]
        at = next((s for s in shown if all(map(apart, s.boxes))), None)
        if not at:
            at = Shown(sid, scene["drawing"], on, under.copy(), [], [])
            shown.append(at)
        cards.place(at.frame, card.image, say["x"], say["y"])
        at.boxes.append(box)
        at.labels.append(f"{lid} {lowest:.1f}:1")
        at.ok = at.ok and not card.fails + more
    return kept, shown


def lay(video: Path, only: list[str]) -> tuple[list[str], list[str], list[Shown], Path]:
    """Makes the cards of these scenes, or of all. Its report, what fails, every scene's frames with its lines, and the cards' folder."""
    from lib.script import Script
    file, script = paths.newest(video / "text", "cards", ".json"), Script(paths.newest(video / "script", "script"))
    spec, out = read(file), video / "text" / f"v{paths.version(file)}"
    if gone := [s for s in only if s not in spec]:
        raise paths.Fail(f"no {', '.join(gone)} in {file.name}")
    out.mkdir(parents=True, exist_ok=True)
    book, now = out / "cards.json", [s for s in spec if not only or s in only]
    before = json.loads(book.read_text(encoding="utf-8"))["cards"] if book.is_file() else []
    kept = [c for c in before if c["scene"] not in now and c["id"] in spec.get(c["scene"], {}).get("lines", {})]
    fails, shown = [], []
    for sid in now:
        try:
            made, frames = scene_cards(video, sid, spec[sid], script, out, fails)
        except paths.Fail as e:      # one scene that cannot be measured must not hide the others
            fails.append(f"{sid}: {e}")
            continue
        kept += made
        shown += frames
    kept.sort(key=lambda c: script.order.index(c["id"]) if c["id"] in script.lines else -1)
    book.write_text(json.dumps({"script": script.path.name, "cards": kept}, ensure_ascii=False, indent=2), encoding="utf-8")
    if not only and (waiting := [lid for lid in script.order if not any(lid in scene["lines"] for scene in spec.values())]):
        fails.append(f"{', '.join(waiting)}: in no scene of {file.name}")
    return [f"cards: {len(kept)} of {len(script.order)} in {out}", *(f"FAIL {f}" for f in fails)], fails, shown, out


ASKED = "هل يزاحم سطر بؤرة المشهد؟ وهل كسر السطر عند حد العبارة؟ وهل الرقم وعلامة `%` في موضعهما من السطر العربي؟"


def make(video: Path, only: list[str]) -> int:
    from lib import sheets
    report, fails, shown, out = lay(video, only)
    report.append(f"Result: {'FAIL' if fails else 'PASS'} ({len(fails)} fail)")
    (out / "report.txt").write_text("\n".join(report) + "\n", encoding="utf-8")
    print("\n".join(report))
    if shown:
        sheets.together("the scenes with their lines", sheets.pages(
            [sheets.Tile(sheets.framed(s.frame, 3), f"{s.scene} on {s.on}", ", ".join(s.labels), s.ok) for s in shown], out / "sheet.png", cols=4, per=8), ASKED)
    return 1 if fails else 0


def run() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("video")
    ap.add_argument("--scenes", help="only these: S04,S07")
    a = ap.parse_args()
    video = paths.video(a.video)
    return record.timed(video, "text_cards.py" + (f" {a.scenes}" if a.scenes else ""), make, video, paths.listed(a.scenes))


if __name__ == "__main__":
    paths.main(run)
