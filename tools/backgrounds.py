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


def layers(top: str, bottom: str, angle: float = 0.0, glow: str | None = None, glow_at=(540.0, 960.0),
           glow_radius: int = 760, glow_strength: float = 0.5, floor: int | None = None, vignette: float = 0.0,
           grain: float = 2.4, particles: int = 0, particle_colour: str | None = None, margin: float = 0.14,
           seed: int = 1) -> dict:
    """Draw the layers; returns {"base", "glow", "particles"} as RGBA images (None when not asked) and the offset
    (ox, oy) of the 1080×1920 frame inside them. Used by main() and by tools/style_board.py."""
    bw, bh = round(W * (1 + margin)), round(H * (1 + margin))
    ox, oy = (bw - W) / 2, (bh - H) / 2
    rng = np.random.default_rng(seed)
    y, x = np.mgrid[0:bh, 0:bw].astype(np.float32)
    ang = np.deg2rad(angle)
    proj = (x - bw / 2) * np.sin(ang) + (y - bh / 2) * np.cos(ang)
    t = ((proj - proj.min()) / max(1e-6, proj.max() - proj.min()))[..., None]
    base = np.array(rgb(top), np.float32) * (1 - t) + np.array(rgb(bottom), np.float32) * t
    if vignette:
        vig = ((x - bw / 2) / (bw / 2)) ** 2 + ((y - bh / 2) / (bh / 2)) ** 2
        base *= (1 - vignette * np.clip(vig - 0.35, 0, 1))[..., None]
    if grain:
        base += rng.normal(0, grain, (bh, bw, 1)).astype(np.float32)
    out = {"base": Image.fromarray(np.clip(base, 0, 255).astype(np.uint8), "RGB").convert("RGBA"),
           "glow": None, "particles": None, "offset": (ox, oy), "size": (bw, bh)}
    if glow:
        gx, gy = (float(v) for v in glow_at)
        d = np.sqrt((x - gx - ox) ** 2 + (y - gy - oy) ** 2) / glow_radius
        g = np.zeros((bh, bw, 4), np.float32)
        g[..., :3] = rgb(glow)
        g[..., 3] = np.clip(1 - d, 0, 1) ** 1.8 * glow_strength * 255
        gim = Image.fromarray(np.clip(g, 0, 255).astype(np.uint8), "RGBA")
        if floor:
            fl = Image.new("L", (bw, bh), 0)
            ImageDraw.Draw(fl).ellipse([gx + ox - 380, floor + oy - 60, gx + ox + 380, floor + oy + 60], fill=130)
            shade = Image.new("RGBA", (bw, bh), tuple(int(v * 0.35) for v in rgb(bottom)) + (0,))
            shade.putalpha(fl.filter(ImageFilter.GaussianBlur(40)))
            gim = Image.alpha_composite(gim, shade)
        out["glow"] = gim
    if particles:
        ph = round(bh * 1.3)
        pc = rgb(particle_colour or glow or "#FFFFFF")
        pim = Image.new("RGBA", (bw, ph), (0, 0, 0, 0))
        pd = ImageDraw.Draw(pim)
        for _ in range(particles):
            r = float(rng.uniform(4, 16))
            px, py = float(rng.uniform(0, bw)), float(rng.uniform(0, ph))
            pd.ellipse([px - r, py - r, px + r, py + r], fill=pc + (int(rng.uniform(40, 130)),))
        out["particles"] = pim.filter(ImageFilter.GaussianBlur(3))
    return out


def frame_of(lay: dict, with_particles: bool = True) -> Image.Image:
    """The layers stacked and cut to the 1080×1920 frame."""
    st = lay["base"].copy()
    if lay["glow"] is not None:
        st = Image.alpha_composite(st, lay["glow"])
    if with_particles and lay["particles"] is not None:
        st = Image.alpha_composite(st, lay["particles"].crop((0, 0) + lay["size"]))
    ox, oy = lay["offset"]
    return st.crop((int(ox), int(oy), int(ox) + W, int(oy) + H))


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
    lay = layers(a.top, a.bottom, a.angle, a.glow, tuple(float(v) for v in a.glow_at.split(",")), a.glow_radius,
                 a.glow_strength, a.floor, a.vignette, a.grain, a.particles, a.particle_colour, a.margin, a.seed)
    bw, bh = lay["size"]
    lay["base"].convert("RGB").save(out / "base.png")
    made = ["base"]
    for name in ("glow", "particles"):
        if lay[name] is not None:
            lay[name].save(out / f"{name}.png")
            made.append(name)
    frame = frame_of(lay, with_particles=False)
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
    pv = frame_of(lay).convert("RGB").resize((W // 3, H // 3), Image.LANCZOS)
    ImageDraw.Draw(pv).rectangle([80 // 3, 288 // 3, 940 // 3, 1480 // 3], outline="#FFFFFF")
    pv.save(out / "preview.png")
    print(f"layers: {', '.join(made)} in {out} at {bw}×{bh}")
    print("\n".join(fails) or "Result: PASS")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
