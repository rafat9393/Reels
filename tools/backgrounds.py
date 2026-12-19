#!/usr/bin/env python3
"""An optional helper that draws background layers for a scene, from colours and choices the scene's design makes.

Nothing here is a preset: the executor designs each scene's background from its meaning (rules/DESIGN.md §1) and may
build it any other way (in AniCraft itself, from an open-licence illustration or photo, from shapes). This tool is
for when a lit gradient with depth is the idea; every colour and amount comes from the command line.

  python3 tools/backgrounds.py --out <video>/scenes/S01/bg --top "#2B1A55" --bottom "#0E0A24" \
      [--angle 0] [--glow "#9A6BFF" --glow-at 540,900 --glow-radius 780 --glow-strength 0.6] \
      [--floor 1470] [--vignette 0.25] [--grain 2.4] [--particles 40 --particle-colour "#FFD27A"] \
      [--margin 0.14] [--ink "#FFFDF9" --accent "#F6C927" --text-box 80,288,940,700] [--seed 1]

Writes, each (1 + margin) times the 1080×1920 frame so a camera move never shows an edge:
  base.png       a two-colour gradient at --angle (0 = top to bottom), an optional vignette and grain (the grain
                 dithers the gradient, so H.264 does not band it)
  glow.png       optional: a soft light at --glow-at (RGBA), with an optional floor shadow at --floor
  particles.png  optional: soft dots, taller than the frame, to drift
  bg.json        what was asked, and the worst text contrast found
  preview.png    the layers stacked at 1/3 with the safe area drawn

With --ink and --accent, FAIL (exit 1) if either is under 4.5:1 anywhere in --text-box, as tools/text_contrast.py
measures it. Needs Pillow and numpy. Output stays outside the repository.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

sys.path.insert(0, str(Path(__file__).resolve().parent))
from text_contrast import hexc, rgb, worst  # noqa: E402

REPO = Path(__file__).resolve().parent.parent
W, H = 1080, 1920


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", required=True)
    ap.add_argument("--top", required=True, help="gradient start colour")
    ap.add_argument("--bottom", required=True, help="gradient end colour")
    ap.add_argument("--angle", type=float, default=0.0, help="gradient direction in degrees, 0 = top to bottom")
    ap.add_argument("--glow", help="colour of a soft light; leave out for none")
    ap.add_argument("--glow-at", default="540,960", help="its centre on the 1080×1920 frame")
    ap.add_argument("--glow-radius", type=int, default=760)
    ap.add_argument("--glow-strength", type=float, default=0.5)
    ap.add_argument("--floor", type=int, help="y of a soft floor shadow under the light; leave out for none")
    ap.add_argument("--vignette", type=float, default=0.0)
    ap.add_argument("--grain", type=float, default=2.4, help="grain strength; keep some on any gradient")
    ap.add_argument("--particles", type=int, default=0)
    ap.add_argument("--particle-colour", help="defaults to the glow colour, else white")
    ap.add_argument("--margin", type=float, default=0.14)
    ap.add_argument("--ink"); ap.add_argument("--accent")
    ap.add_argument("--text-box", default="80,288,940,700")
    ap.add_argument("--seed", type=int, default=1)
    a = ap.parse_args()
    out = Path(a.out).expanduser()
    if out.resolve().is_relative_to(REPO.resolve()):
        sys.exit("backgrounds: the output stays outside the repository (WORKFLOW.md §2)")
    out.mkdir(parents=True, exist_ok=True)
    bw, bh = round(W * (1 + a.margin)), round(H * (1 + a.margin))
    ox, oy = (bw - W) / 2, (bh - H) / 2
    rng = np.random.default_rng(a.seed)
    y, x = np.mgrid[0:bh, 0:bw].astype(np.float32)

    # base: gradient along --angle, optional vignette, grain
    ang = np.deg2rad(a.angle)
    proj = (x - bw / 2) * np.sin(ang) + (y - bh / 2) * np.cos(ang)
    t = ((proj - proj.min()) / max(1e-6, proj.max() - proj.min()))[..., None]
    base = np.array(rgb(a.top), np.float32) * (1 - t) + np.array(rgb(a.bottom), np.float32) * t
    if a.vignette:
        vig = ((x - bw / 2) / (bw / 2)) ** 2 + ((y - bh / 2) / (bh / 2)) ** 2
        base *= (1 - a.vignette * np.clip(vig - 0.35, 0, 1))[..., None]
    if a.grain:
        base += rng.normal(0, a.grain, (bh, bw, 1)).astype(np.float32)
    stack = Image.fromarray(np.clip(base, 0, 255).astype(np.uint8), "RGB").convert("RGBA")
    stack.convert("RGB").save(out / "base.png")
    made = ["base"]

    if a.glow:
        gx, gy = (float(v) for v in a.glow_at.split(","))
        d = np.sqrt((x - gx - ox) ** 2 + (y - gy - oy) ** 2) / a.glow_radius
        g = np.zeros((bh, bw, 4), np.float32)
        g[..., :3] = rgb(a.glow)
        g[..., 3] = np.clip(1 - d, 0, 1) ** 1.8 * a.glow_strength * 255
        gim = Image.fromarray(np.clip(g, 0, 255).astype(np.uint8), "RGBA")
        if a.floor:
            fl = Image.new("L", (bw, bh), 0)
            ImageDraw.Draw(fl).ellipse([gx + ox - 380, a.floor + oy - 60, gx + ox + 380, a.floor + oy + 60], fill=130)
            shade = Image.new("RGBA", (bw, bh), tuple(int(v * 0.35) for v in rgb(a.bottom)) + (0,))
            shade.putalpha(fl.filter(ImageFilter.GaussianBlur(40)))
            gim = Image.alpha_composite(gim, shade)
        gim.save(out / "glow.png")
        stack = Image.alpha_composite(stack, gim)
        made.append("glow")

    if a.particles:
        ph = round(bh * 1.3)
        pc = rgb(a.particle_colour or a.glow or "#FFFFFF")
        pim = Image.new("RGBA", (bw, ph), (0, 0, 0, 0))
        pd = ImageDraw.Draw(pim)
        for _ in range(a.particles):
            r = float(rng.uniform(4, 16))
            px, py = float(rng.uniform(0, bw)), float(rng.uniform(0, ph))
            pd.ellipse([px - r, py - r, px + r, py + r], fill=pc + (int(rng.uniform(40, 130)),))
        pim = pim.filter(ImageFilter.GaussianBlur(3))
        pim.save(out / "particles.png")
        made.append("particles")
        stack_p = Image.alpha_composite(stack, pim.crop((0, 0, bw, bh)))
    else:
        stack_p = stack

    frame = stack.crop((int(ox), int(oy), int(ox) + W, int(oy) + H))
    meta = {k: v for k, v in vars(a).items() if k != "out"}
    meta.update({"frame": [W, H], "layer_size": [bw, bh], "layers": made})
    fails = []
    if a.ink and a.accent:
        box = tuple(int(v) for v in a.text_box.split(","))
        for label, col in (("ink", a.ink), ("accent", a.accent)):
            c, px = worst(frame, box, rgb(col))
            meta[f"{label}_worst_contrast"] = [round(c, 2), hexc(px)]
            if c < 4.5:
                fails.append(f"FAIL contrast: {label} {col} is {c:.2f}:1 against {hexc(px)} in the text box")
    (out / "bg.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    pv = stack_p.crop((int(ox), int(oy), int(ox) + W, int(oy) + H)).convert("RGB").resize((W // 3, H // 3), Image.LANCZOS)
    ImageDraw.Draw(pv).rectangle([80 // 3, 288 // 3, 940 // 3, 1480 // 3], outline="#FFFFFF")
    pv.save(out / "preview.png")
    print(f"layers: {', '.join(made)} in {out} at {bw}×{bh}")
    print("\n".join(fails) or "Result: PASS")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
