#!/usr/bin/env python3
"""Every on-screen line of the script as a transparent PNG card, in its colours and its place on its scene's own drawing (stage 04).
The cards go into AniCraft as pictures (stages 05 and 06).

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
sheet.png (sheet-p2.png…): every scene's drawing with its lines in their places, on a frame each where they would cover one another.
The report ends with the script's lines that have no card yet.

FAIL (exit 1): ink or accent under 4.5:1 on what the drawing shows right behind the letters; letters outside the safe area; a line in
two scenes, or not in the script; over 24 typing steps; a seam at a letter join; letters cut at the card's edge; a font that is not
the pinned one.
"""
from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path

from lib import paths, record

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


def scene_cards(video: Path, sid: str, scene: dict, script, out: Path, fails: list[str]) -> tuple[list[dict], list]:
    """The cards of one scene, and its drawing with them in their places."""
    from lib import cards, sheets, svg
    ground = svg.scene_frame(video / "vectors" / scene["drawing"], sid)
    plain, kept, shown = ground.convert("RGB"), [], []      # shown: [frame, the boxes taken on it, labels, whether they pass]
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
        fails += [f"{lid}: {w}" for w in card.fails + more]
        card.image.save(out / card.kept["file"])
        steps = out / card.kept["type"]["dir"]
        shutil.rmtree(steps, ignore_errors=True)
        steps.mkdir()
        for i, im in enumerate(card.steps, 1):
            im.save(steps / f"{i:02d}.png")
        kept.append({**card.kept, "scene": sid, "x": say["x"], "y": say["y"], "ink": say["ink"], "accent": say.get("accent"), "contrast": round(lowest, 2)})
        apart = lambda b: box[2] <= b[0] or b[2] <= box[0] or box[3] <= b[1] or b[3] <= box[1]
        at = next((s for s in shown if all(map(apart, s[1]))), None)
        if not at:
            at = [ground.copy(), [], [], True]
            shown.append(at)
        cards.place(at[0], card.image, say["x"], say["y"])
        at[1].append(box)
        at[2].append(f"{lid} {lowest:.1f}:1")
        at[3] = at[3] and not card.fails + more
    return kept, [sheets.Tile(sheets.framed(im, 3), f"{sid} on {scene['drawing']}", ", ".join(labels), ok) for im, _, labels, ok in shown]


def make(video: Path, only: list[str]) -> int:
    from lib import sheets
    from lib.script import Script
    file, script = paths.newest(video / "text", "cards", ".json"), Script(paths.newest(video / "script", "script"))
    spec, out = read(file), video / "text" / f"v{paths.version(file)}"
    if gone := [s for s in only if s not in spec]:
        raise paths.Fail(f"no {', '.join(gone)} in {file.name}")
    out.mkdir(parents=True, exist_ok=True)
    book, now = out / "cards.json", [s for s in spec if not only or s in only]
    before = json.loads(book.read_text(encoding="utf-8"))["cards"] if book.is_file() else []
    kept = [c for c in before if c["scene"] not in now and c["id"] in spec.get(c["scene"], {}).get("lines", {})]
    fails, tiles = [], []
    for sid in now:
        try:
            made, frames = scene_cards(video, sid, spec[sid], script, out, fails)
        except paths.Fail as e:      # one scene without its drawing must not hide the others
            fails.append(f"{sid}: {e}")
            continue
        kept += made
        tiles += frames
    kept.sort(key=lambda c: script.order.index(c["id"]) if c["id"] in script.lines else -1)
    book.write_text(json.dumps({"script": script.path.name, "cards": kept}, ensure_ascii=False, indent=2), encoding="utf-8")
    waiting = [lid for lid in script.order if lid not in {c["id"] for c in kept}]
    report = [f"cards: {len(kept)} of {len(script.order)} in {out}", *(f"FAIL {f}" for f in fails),
              f"sheet: {', '.join(map(str, sheets.pages(tiles, out / 'sheet.png', cols=4, per=8)))}",
              f"Result: {'FAIL' if fails else 'PASS'} ({len(fails)} fail)", *([f"no card yet: {', '.join(waiting)}"] if waiting else [])]
    (out / "report.txt").write_text("\n".join(report) + "\n", encoding="utf-8")
    print("\n".join(report))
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
