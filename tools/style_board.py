#!/usr/bin/env python3
"""Draw four genuinely different looks for a reel on one board, from the reel's own art, before any animation.

Rafat's idea (2026-12-19): instead of slow trial animations, one still board with four looks; the executor picks the
strongest, writes why, and animates only the winner (rules/DESIGN.md §8). Since 2026-12-21 the four looks are four
executions of the reel's one approved visual system (stage 02): the same idea and world, rendered with different light,
colour, texture, depth, camera distance and background. The looks are built from the vectors picked
in stages 03-04 and the text cards of stage 05, so the winner can be produced as it looks. No AI-generated picture, and no
preset: every colour, light, position and size is written by the executor in the spec.

  python3 tools/style_board.py draw --spec <video>/style/board-v1.json --out <video>/style/v1
  python3 tools/style_board.py pick --board <video>/style/v1/board.json --choose 3 \
      --why "..." --rejected "1: ...; 2: ...; 4: ..."

The spec (JSON), paths relative to the spec's folder or absolute:
  {"topic": "...", "scene": "S01", "looks": [ four of:
     {"name": "short name", "idea": "the look in one line: mood, light, why it fits",
      "background": {"top": "#..", "bottom": "#..", "angle": 0, "glow": "#..", "glow_at": [540, 900],
                     "glow_radius": 780, "glow_strength": 0.6, "floor": 1470, "vignette": 0.2, "grain": 2.4,
                     "particles": 30, "particle_colour": "#.."}            (tools/backgrounds.py layers)
                  or {"image": "path.png"}  (any picture or AniCraft render, filled to 1080×1920)
                  or {"colour": "#.."},
      "elements": [{"svg": "../vectors/N01/chosen.svg", "x": 540, "y": 900, "size": 760, "rotate": 0,
                    "ink": "#.."  (colour for currentColor icons), "opacity": 1,
                    "recolour": {"#old": "#new"}  (a drawing's own colours in this look; the winner's map is then applied
                                     to the drawing itself in VectorCraft with recolor.apply),
                    "crosses": "why"  (only for an element that leaves the safe area on purpose: atmosphere,
                                     or a hero that bleeds off the frame while its meaningful part stays inside)}, ...],
      "text": [{"png": "../text/v1/g1/L00-01.png", "x": 540, "y": 440}, ...],
      "ink": "#..", "accent": "#.."},
     ...]}
  or, for a look already built in AniCraft: {"name": ..., "idea": ..., "frame": "renders/look-2.png"}.

Writes look-1.png … look-4.png (full 1080×1920), board.png (the four side by side at 1/3, with the safe area, each
look's name and its numbers) and board.json. FAIL (exit 1): not four looks; two looks that are not genuinely
different (palette overlap and layout correlation both at least 0.85); a look that is flat or empty
(rules/DESIGN.md §7, measured on its still); text under 4.5:1 on the background right under its letters; an element
that carries meaning outside the safe area of rules/REELS-FORMAT.md §2. A failing look is
redrawn or replaced, so the choice is made among four that can work. Needs Pillow, numpy and an SVG renderer.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import backgrounds  # noqa: E402
from media_check import LOOK, look_metrics  # noqa: E402
from text_contrast import hexc, rgb, worst  # noqa: E402
from vectors import render_svg  # noqa: E402

REPO = HERE.parent
W, H = 1080, 1920


def resolve(base: Path, p: str) -> Path:
    q = Path(p).expanduser()
    return q if q.is_absolute() else (base / q).resolve()


def fill(im: Image.Image) -> Image.Image:
    """Scale and centre-crop a picture to cover 1080×1920."""
    r = max(W / im.width, H / im.height)
    im = im.convert("RGBA").resize((round(im.width * r), round(im.height * r)), Image.LANCZOS)
    x0, y0 = (im.width - W) // 2, (im.height - H) // 2
    return im.crop((x0, y0, x0 + W, y0 + H))


SAFE = (150, 220, 930, 1480)  # rules/REELS-FORMAT.md §2 (Rafat, 2026-12-21: both side margins, the button column flips with the app language)


def draw_look(look: dict, base: Path, outside: list | None = None) -> tuple[Image.Image, Image.Image, list]:
    """(frame without text, frame with text, a mask under each text card's letters) for one look. Elements that
    cross the safe area by more than 10% of their size, without a "crosses" reason, are added to `outside`; a drawing
    that fills the frame's width is the scene itself, and its meaning is judged against the safe area on the board."""
    if "frame" in look:
        fr = fill(Image.open(resolve(base, look["frame"])))
        return fr, fr, []
    bg = look.get("background", {})
    if "image" in bg:
        fr = fill(Image.open(resolve(base, bg["image"])))
    elif "colour" in bg:
        fr = Image.new("RGBA", (W, H), bg["colour"])
    else:
        lay = backgrounds.layers(bg["top"], bg["bottom"], bg.get("angle", 0), bg.get("glow"),
                                 tuple(bg.get("glow_at", (540, 960))), bg.get("glow_radius", 760),
                                 bg.get("glow_strength", 0.5), bg.get("floor"), bg.get("vignette", 0.0),
                                 bg.get("grain", 2.4), bg.get("particles", 0), bg.get("particle_colour"), 0.0,
                                 bg.get("seed", 1))
        fr = backgrounds.frame_of(lay)
    for el in look.get("elements", []):
        im = render_svg(resolve(base, el["svg"]), int(el["size"]), el.get("ink"), el.get("recolour"))
        if el.get("rotate"):
            im = im.rotate(el["rotate"], Image.BICUBIC, expand=True)
        if el.get("opacity", 1) < 1:
            im.putalpha(im.getchannel("A").point(lambda v, o=el["opacity"]: int(v * o)))
        x0, y0 = int(el["x"] - im.width / 2), int(el["y"] - im.height / 2)
        fr.alpha_composite(im, (x0, y0))
        tol = 0.10 * max(im.size)
        whole = x0 <= 0 and x0 + im.width >= W
        if outside is not None and not whole and len(str(el.get("crosses", "")).split()) < 3 and (
                x0 < SAFE[0] - tol or y0 < SAFE[1] - tol or x0 + im.width > SAFE[2] + tol or y0 + im.height > SAFE[3] + tol):
            outside.append(f"{Path(el['svg']).parent.name or el['svg']} spans x {x0}–{x0 + im.width}, y {y0}–{y0 + im.height}")
    plain = fr.copy()
    boxes = []
    for tx in look.get("text", []):
        card = Image.open(resolve(base, tx["png"])).convert("RGBA")
        x0, y0 = int(tx["x"] - card.width / 2), int(tx["y"] - card.height / 2)
        fr.alpha_composite(card, (x0, y0))
        mask = Image.new("L", (W, H), 0)
        mask.paste(card.getchannel("A").point(lambda v: 255 if v > 40 else 0).filter(ImageFilter.MaxFilter(13)), (x0, y0))
        boxes.append(mask)
    return plain, fr, boxes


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
    if out.resolve().is_relative_to(REPO.resolve()):
        sys.exit("style_board: the output stays outside the repository (WORKFLOW.md §2)")
    out.mkdir(parents=True, exist_ok=True)
    looks = spec.get("looks", [])
    fails = []
    if len(looks) != 4:
        fails.append(f"FAIL count: {len(looks)} looks, the board has four")
    rows, sigs = [], []
    for i, look in enumerate(looks, 1):
        outside: list = []
        plain, full, boxes = draw_look(look, spec_path.parent, outside)
        path = out / f"look-{i}.png"
        full.convert("RGB").save(path)
        m = look_metrics([path])
        row = {"n": i, "name": look.get("name", f"look {i}"), "idea": look.get("idea", ""), "file": path.name,
               "luma": round(m["luma"], 1), "flat": round(m["flat"], 3), "content": round(m["content"], 3), "fails": []}
        if m["flat"] > LOOK["flat"]:
            row["fails"].append(f"flat (one colour {m['flat']:.0%})")
        if m["content"] < LOOK["content"]:
            row["fails"].append(f"empty (content {m['content']:.0%})")
        for o in outside:
            row["fails"].append(f"outside the safe area: {o} (or say in \"crosses\" why its meaning stays inside)")
        if boxes and look.get("ink") and look.get("accent"):
            for label in ("ink", "accent"):
                c = min(worst(plain, None, rgb(look[label]), b)[0] for b in boxes)
                row[f"{label}_contrast"] = round(c, 2)
                if c < 4.5:
                    row["fails"].append(f"{label} {look[label]} contrast {c:.2f}:1")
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
        ImageDraw.Draw(im).rectangle([150 // 3, 220 // 3, 930 // 3, 1480 // 3], outline="#9A93A6")
        board.paste(im, (x0, pad))
        d.text((x0, pad + th + 8), f"{row['n']}  {row['name']}"[:34], fill="#F6C927", font=font)
        nums = f"luma {row['luma']:.0f}  colour {row['flat']:.0%}  content {row['content']:.0%}"
        d.text((x0, pad + th + 34), nums, fill="#FFFDF9", font=font)
        d.text((x0, pad + th + 60), ("FAIL: " + "; ".join(row["fails"]))[:40] if row["fails"] else "passes the guards",
               fill="#FF7A7A" if row["fails"] else "#8FD694", font=font)
    board.save(out / "board.png")
    meta = {"topic": spec.get("topic", spec.get("book", "")), "scene": spec.get("scene", ""), "spec": str(spec_path), "looks": rows,
            "fails": fails}
    (out / "board.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    for row in rows:
        print(f"{row['n']}  {row['name']}: luma {row['luma']}, one colour {row['flat']:.0%}, content {row['content']:.0%}"
              + (f", ink {row.get('ink_contrast')}:1, accent {row.get('accent_contrast')}:1" if 'ink_contrast' in row else ""))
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
    a.fn(a)


if __name__ == "__main__":
    main()
