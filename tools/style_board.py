#!/usr/bin/env python3
"""Four genuinely different looks for the reel on one board, from its own drawings and lines, before any animation (stage 05).

  python3 tools/style_board.py draw <video>                # the newest style/board-v<k>.json, into style/v<k>/
  python3 tools/style_board.py pick <video> --choose 3 --why "..." --rejected "1: ...; 2: ...; 4: ..."

The executor writes the file; a path in it is absolute, or starts from style/:
  {"topic": "...", "scene": "S01", "looks": [four of:
     {"name": "short name", "idea": "the look in a line: mood, light, why it fits",
      "elements": [{"svg": "../vectors/N01/chosen.svg",   the scene's whole drawing with its background, or another version of it
                                                          exported from VectorCraft for this look
                    "scene": "S04",                       the scene it is seen as, when it carries several
                    "recolour": {"#old": "#new"}},        its colours in this look; the winner's map then goes to the drawing's script
                   {"svg": "../vectors/N05/chosen.png", "x": 540, "y": 900, "size": 240, "rotate": 0, "opacity": 1}, ...],
      "text": [{"line": "L01-01", "x": 540, "y": 440}, ...], "ink": "#..", "accent": "#.."},
     ...]}
  A look built in AniCraft: {"name": ..., "idea": ..., "frame": "<its picture>"}.

Writes look-1.png … look-4.png at full size, board.png (the four side by side) and board.json.
FAIL (exit 1): not four looks; two that are not genuinely different (palette and layout both at least 0.85 alike); text under 4.5:1 on
what is right behind its letters, or outside the safe area; part of the frame left undrawn. pick takes only a board that passes.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from lib import paths, record

ALIKE = 0.85


def draw_look(look: dict, base: Path, script, fails: list[str]):
    """One look's frame with its text. What it fails is added to `fails`."""
    from PIL import Image, ImageOps
    from lib import cards, svg
    from lib.frame import H, W
    at = lambda p: Path(p).expanduser() if Path(p).expanduser().is_absolute() else (base / p).resolve()
    if "frame" in look:
        if not at(look["frame"]).is_file():
            raise paths.Fail(f"no {at(look['frame'])}")
        return ImageOps.fit(Image.open(at(look["frame"])).convert("RGBA"), (W, H), Image.LANCZOS)
    frame = Image.new("RGBA", (W, H))
    for el in look.get("elements", []):
        if "size" in el:
            im = svg.trimmed(at(el["svg"]), int(el["size"]), None, el.get("recolour")).rotate(el.get("rotate", 0), Image.BICUBIC, expand=True)
        else:      # the scene's own drawing: its artboard is the frame
            im = svg.scene_frame(at(el["svg"]), el.get("scene"), el.get("recolour"))
        if el.get("opacity", 1) < 1:
            im.putalpha(im.getchannel("A").point(lambda v: int(v * el["opacity"])))
        cards.place(frame, im, el.get("x", W / 2), el.get("y", H / 2))
    if (empty := sum(frame.getchannel("A").histogram()[:128]) / (W * H)) > 0.001:
        fails.append(f"{empty:.0%} of the frame is not drawn: a look is the scene's whole drawing with its background")
    ground = frame.convert("RGB")
    for t in look.get("text", []):
        line = script.lines.get(t["line"])
        if not line:
            fails.append(f"no line {t['line']} in {script.path.name}")
            continue
        used = ("ink", "accent") if "{" in line.text else ("ink",)
        if missing := [k for k in used if k not in look]:
            fails.append(f"no {', '.join(missing)}")
            continue
        card = cards.make(line, look["ink"], look.get("accent"))
        wrong, _, _ = cards.stands(card.image, t["x"], t["y"], ground, {k: look[k] for k in used})
        fails += [f"{t['line']}: {w}" for w in card.fails + wrong]
        cards.place(frame, card.image, t["x"], t["y"])
    return frame


def signature(im):
    """Palette (a 108-bin hue, saturation and value histogram) and layout (an 18 × 32 grey map, normalised) of a look, to tell two
    that differ only by a shade from genuinely different ones."""
    import numpy as np
    from PIL import Image
    im = im.convert("RGB")
    hsv = np.asarray(im.resize((135, 240), Image.BILINEAR).convert("HSV"), np.int32)
    key = (hsv[..., 0] * 12 // 256) * 9 + (hsv[..., 1] * 3 // 256) * 3 + hsv[..., 2] * 3 // 256
    palette = np.bincount(key.ravel(), minlength=108).astype(np.float64)
    grey = np.asarray(im.convert("L").resize((18, 32), Image.BILINEAR), np.float64).ravel()
    return palette / palette.sum(), (grey - grey.mean()) / (grey.std() + 1e-6)


def draw(video: Path, a) -> int:
    import numpy as np
    from lib import sheets
    from lib.script import Script
    file, script = paths.newest(video / "style", "board", ".json"), Script(paths.newest(video / "script", "script"))
    spec, out = json.loads(file.read_text(encoding="utf-8")), video / "style" / f"v{paths.version(file)}"
    out.mkdir(parents=True, exist_ok=True)
    rows, signs, tiles, fails = [], [], [], []
    for n, look in enumerate(spec.get("looks", []), 1):
        wrong, name = [], look.get("name", f"look {n}")
        try:
            frame = draw_look(look, file.parent, script, wrong)
        except paths.Fail as e:
            fails.append(f"look {n} ({name}): {e}")
            continue
        frame.convert("RGB").save(out / f"look-{n}.png")
        rows.append({"n": n, "name": name, "idea": look.get("idea", ""), "file": f"look-{n}.png", "fails": wrong})
        signs.append((n, *signature(frame)))
        tiles.append(sheets.Tile(sheets.framed(frame, 3), f"{n}  {name}", "; ".join(wrong) or look.get("idea", ""), not wrong))
        fails += [f"look {n} ({name}): {w}" for w in wrong]
    if len(spec.get("looks", [])) != 4:
        fails.append(f"{len(spec.get('looks', []))} looks; the board has four")
    for i, (n, palette, layout) in enumerate(signs):
        for m, other_palette, other_layout in signs[i + 1:]:
            same, laid = float(np.minimum(palette, other_palette).sum()), float((layout * other_layout).mean())
            if min(same, laid) >= ALIKE:
                fails.append(f"looks {n} and {m} are not genuinely different (palette {same:.2f}, layout {laid:.2f}): change light, colour or "
                             "composition, not a shade")
    board = sheets.pages(tiles, out / "board.png", cols=4) if tiles else []
    (out / "board.json").write_text(json.dumps({"topic": spec.get("topic", ""), "scene": spec.get("scene", ""), "spec": file.name, "looks": rows, "fails": fails},
                                               ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("\n".join([f"board: {', '.join(map(str, board)) or 'nothing was drawn'}", *(f"FAIL {f}" for f in fails), f"Result: {'FAIL' if fails else 'PASS'} ({len(fails)} fail)"]))
    return 1 if fails else 0


def pick(video: Path, a) -> int:
    file = video / "style" / f"v{paths.version(paths.newest(video / 'style', 'board', '.json'))}" / "board.json"
    if not file.is_file():
        raise paths.Fail(f"no {file}: draw the board first")
    board = json.loads(file.read_text(encoding="utf-8"))
    if board["fails"]:
        raise paths.Fail("the board has failures: draw it again before picking")
    look = next((r for r in board["looks"] if r["n"] == a.choose), None)
    if not look:
        raise paths.Fail(f"no look {a.choose} on the board")
    if len(a.why.split()) < 6 or not a.rejected.strip():
        raise paths.Fail("--why says in a sentence why it wins for this reel, --rejected why each other lost")
    board["chosen"] = {"n": a.choose, "name": look["name"], "why": a.why, "rejected": a.rejected}
    file.write_text(json.dumps(board, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"chosen: look {a.choose} ({look['name']}) -> {file}")
    return 0


def run() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name, fn in (("draw", draw), ("pick", pick)):
        p = sub.add_parser(name)
        p.add_argument("video")
        p.set_defaults(fn=fn)
    p.add_argument("--choose", type=int, required=True)
    p.add_argument("--why", required=True)
    p.add_argument("--rejected", required=True)
    a = ap.parse_args()
    video = paths.video(a.video)
    return record.timed(video, f"style_board.py {a.cmd}", a.fn, video, a)


if __name__ == "__main__":
    paths.main(run)
