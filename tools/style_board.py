#!/usr/bin/env python3
"""Draw four genuinely different looks for a reel on one board, from the reel's own art, before any animation.

Four executions of the reel's one approved visual system on one moment of the model scene (stages/05-style/STAGE.md §1),
built from the approved drawings and the script's own lines, so the winner can be produced as it looks. Every colour, light,
position and size is written by the executor in the spec.

  python3 tools/style_board.py draw --spec <video>/style/board-v1.json --out <video>/style/v1
  python3 tools/style_board.py pick --board <video>/style/v1/board.json --choose 3 \
      --why "..." --rejected "1: ...; 2: ...; 4: ..."

The spec (JSON), paths relative to the spec's folder or absolute:
  {"topic": "...", "scene": "S01", "looks": [ four of:
     {"name": "short name", "idea": "the look in one line: mood, light, why it fits",
      "elements": [{"svg": "../vectors/N01/chosen.svg",  (the scene's drawing, whole on its artboard with its own background, or
                                     another version of it exported from VectorCraft for this look)
                    "scene": "S04"  (for a drawing that carries several scenes: the one its script calls S04),
                    "recolour": {"#old": "#new"}  (its own colours in this look; the winner's map is then applied to the
                                     drawing itself in VectorCraft with recolor.apply)},
                   {"svg": "../vectors/N05/chosen.png", "x": 540, "y": 900, "size": 240, "rotate": 0, "opacity": 1}, ...],
                                    (the photo of a real subject)
      "text": [{"line": "L01-01", "x": 540, "y": 440}, ...],  (lines of the script, drawn here in this look's colours)
      "ink": "#..", "accent": "#.."},
     ...]}
  or, for a look already built in AniCraft: {"name": ..., "idea": ..., "frame": "renders/look-2.png"}.

Writes look-1.png … look-4.png (full 1080×1920), board.png (the four side by side at 1/3, with the safe area, each
look's name and its failures) and board.json. FAIL (exit 1): not four looks; two looks that are not genuinely
different (palette overlap and layout correlation both at least 0.85); text under 4.5:1 on what is right under its letters, or
outside the safe area; a look that leaves part of the frame undrawn. A failing look is redrawn or replaced, so the choice is made among four that
can work. Needs Pillow, numpy and an SVG renderer.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import record  # noqa: E402
from frame import H, W, draw_safe, newest  # noqa: E402
from PIL import Image, ImageDraw, ImageFont, ImageOps  # noqa: E402
from text_cards import make_card, parse_rows, stands  # noqa: E402
from vectors import render_svg, scene_frame  # noqa: E402


def resolve(base: Path, p: str) -> Path:
    q = Path(p).expanduser()
    return q if q.is_absolute() else (base / q).resolve()


def draw_look(look: dict, base: Path, rows: dict, fails: list) -> tuple[Image.Image, float | None]:
    """The frame of one look with its text, and the text's lowest contrast. What it fails is added to `fails`."""
    if "frame" in look:
        return ImageOps.fit(Image.open(resolve(base, look["frame"])).convert("RGBA"), (W, H), Image.LANCZOS), None
    fr = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    for el in look.get("elements", []):
        if "size" not in el:   # the scene's own drawing: the artboard is the frame
            im = scene_frame(resolve(base, el["svg"]), el.get("scene"), el.get("recolour"))
            if el.get("opacity", 1) < 1:
                im.putalpha(im.getchannel("A").point(lambda v, o=el["opacity"]: int(v * o)))
            fr.alpha_composite(im)
            continue
        im = render_svg(resolve(base, el["svg"]), int(el["size"]), None, el.get("recolour"))
        if el.get("rotate"):
            im = im.rotate(el["rotate"], Image.BICUBIC, expand=True)
        if el.get("opacity", 1) < 1:
            im.putalpha(im.getchannel("A").point(lambda v, o=el["opacity"]: int(v * o)))
        placed = Image.new("RGBA", (W, H))
        placed.paste(im, (int(el["x"] - im.width / 2), int(el["y"] - im.height / 2)))      # an edge of the frame may cut it
        fr.alpha_composite(placed)
    empty = sum(fr.getchannel("A").histogram()[:128]) / (W * H)
    if empty > 0.001:
        fails.append(f"{empty:.0%} of the frame is not drawn: a look is the scene's whole drawing with its background")
    plain, lowest = fr.convert("RGB"), []
    for tx in look.get("text", []):
        row = rows.get(tx["line"])
        if not row:
            fails.append(f"no line {tx['line']} in the script")
            continue
        card, _, _, wrong = make_card(row, look["ink"], look.get("accent"))
        more, ratio, _ = stands(card, tx["x"], tx["y"], plain, {k: look[k] for k in ("ink", *(["accent"] if "{" in row["text"] else []))})
        fails += [f"{tx['line']}: {w}" for w in wrong + more]
        lowest.append(ratio)
        fr.alpha_composite(card, (max(0, round(tx["x"] - card.width / 2)), max(0, round(tx["y"] - card.height / 2))))
    return fr, min(lowest, default=None)


def look_signature(path: Path):
    """Palette (a 108-bin hue, saturation and value histogram) and layout (an 18 x 32 grey map, normalised) of one look,
    to tell two looks that differ only by a shade from four genuinely different ones."""
    import numpy as np
    with Image.open(path) as im:
        rgb = im.convert("RGB")
    hsv = np.asarray(rgb.resize((135, 240), Image.BILINEAR).convert("HSV"), np.int32)
    key = (hsv[..., 0] * 12 // 256) * 9 + (hsv[..., 1] * 3 // 256) * 3 + hsv[..., 2] * 3 // 256
    hist = np.bincount(key.ravel(), minlength=108).astype(np.float64)
    grey = np.asarray(rgb.convert("L").resize((18, 32), Image.BILINEAR), np.float64).ravel()
    return hist / hist.sum(), (grey - grey.mean()) / (grey.std() + 1e-6)


def cmd_draw(a):
    spec_path = Path(a.spec).expanduser()
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    out = Path(a.out).expanduser()
    script = newest(record.video_root(spec_path) / "script", "script")
    lines = {r["id"]: r for r in parse_rows(script.read_text(encoding="utf-8"))} if script else {}
    out.mkdir(parents=True, exist_ok=True)
    looks = spec.get("looks", [])
    fails = []
    if len(looks) != 4:
        fails.append(f"FAIL count: {len(looks)} looks, the board has four")
    rows, sigs = [], []
    for i, look in enumerate(looks, 1):
        row = {"n": i, "name": look.get("name", f"look {i}"), "idea": look.get("idea", ""), "file": f"look-{i}.png", "fails": []}
        full, contrast = draw_look(look, spec_path.parent, lines, row["fails"])
        path = out / f"look-{i}.png"
        full.convert("RGB").save(path)
        if contrast is not None:
            row["contrast"] = round(contrast, 2)
        for f in row["fails"]:
            fails.append(f"FAIL look {i} ({row['name']}): {f}")
        rows.append(row)
        sigs.append(look_signature(path))
    import numpy as np
    for i in range(len(sigs)):
        for j in range(i + 1, len(sigs)):
            pal = float(np.minimum(sigs[i][0], sigs[j][0]).sum())
            lay = float((sigs[i][1] * sigs[j][1]).mean())
            if pal >= 0.85 and lay >= 0.85:
                fails.append(f"FAIL looks {i + 1} and {j + 1} are not genuinely different "
                             f"(palette {pal:.2f}, layout {lay:.2f}): change light, colour or composition, not a shade")
    # the board: four looks side by side at 1/3, labelled
    tw, th, pad, lab = W // 3, H // 3, 24, 120
    board = Image.new("RGB", (pad + len(rows) * (tw + pad), pad + th + lab), "#141018")
    d = ImageDraw.Draw(board)
    try:
        font = ImageFont.truetype("DejaVuSans.ttf", 18)
    except OSError:
        font = ImageFont.load_default()
    for k, row in enumerate(rows):
        x0 = pad + k * (tw + pad)
        im = Image.open(out / row["file"]).convert("RGB").resize((tw, th), Image.LANCZOS)
        draw_safe(im, colour="#9A93A6")
        board.paste(im, (x0, pad))
        d.text((x0, pad + th + 8), (row["name"] if row["name"].startswith(str(row["n"])) else f"{row['n']}  {row['name']}")[:34], fill="#F6C927", font=font)
        d.text((x0, pad + th + 34), ("FAIL: " + "; ".join(row["fails"]))[:40] if row["fails"] else "passes the guards",
               fill="#FF7A7A" if row["fails"] else "#8FD694", font=font)
    board.save(out / "board.png")
    meta = {"topic": spec.get("topic", ""), "scene": spec.get("scene", ""), "spec": str(spec_path), "looks": rows,
            "fails": fails}
    (out / "board.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    for row in rows:
        print(f"{row['n']}  {row['name']}"
              + (f", text at worst {row['contrast']}:1" if "contrast" in row else ""))
    print(f"board: {out / 'board.png'}")
    print("\n".join(fails) or "Result: PASS")
    sys.exit(1 if fails else 0)


def cmd_pick(a):
    p = Path(a.board).expanduser()
    meta = json.loads(p.read_text(encoding="utf-8"))
    if meta.get("fails"):
        sys.exit("style_board: the board has failures; redraw it before picking")
    by_n = {r["n"]: r for r in meta["looks"]}
    if a.choose not in by_n:
        sys.exit(f"style_board: no look {a.choose}; the board has {sorted(by_n)}")
    if len(a.why.split()) < 6 or not a.rejected.strip():
        sys.exit("style_board: --why says in a sentence why it wins for this reel, --rejected why each other lost")
    meta["chosen"] = {"n": a.choose, "name": by_n[a.choose]["name"], "why": a.why, "rejected": a.rejected}
    p.write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"chosen: look {a.choose} ({by_n[a.choose]['name']}) -> {p}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("draw"); p.add_argument("--spec", required=True); p.add_argument("--out", required=True)
    p.set_defaults(fn=cmd_draw)
    p = sub.add_parser("pick"); p.add_argument("--board", required=True); p.add_argument("--choose", type=int, required=True)
    p.add_argument("--why", required=True); p.add_argument("--rejected", required=True); p.set_defaults(fn=cmd_pick)
    a = ap.parse_args()
    with record.timed(getattr(a, "spec", None) or a.board, f"style_board.py {a.cmd}"):
        a.fn(a)


if __name__ == "__main__":
    main()
