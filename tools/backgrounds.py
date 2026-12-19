#!/usr/bin/env python3
"""Make the background layers of one reel scene (stage 04): a lit surface instead of a flat colour.

rules/DESIGN.md §1 holds the surface sets; this tool draws them. AniCraft imports the layers as bitmaps on the bottom
layers of the scene (skills/anicraft-reels/SKILL.md §2) and moves them with the camera (§3).

  python3 tools/backgrounds.py --set hub --out <video>/scenes/S01/bg [--glow 540,980] [--glow-radius 760] \
      [--floor 1330] [--margin 0.14] [--seed 1]

Writes, each (1 + margin) times the 1080×1920 frame so a push-in or a drift never shows an edge:
  base.png       the surface: a vertical two-colour gradient, a vignette and fine grain (the grain dithers the
                 gradient, so H.264 does not band it)
  glow.png       a soft light behind the hero (RGBA), with an optional floor ellipse under it: its own layer, so it
                 can pulse
  particles.png  soft dots in the glow colour (RGBA), taller than the frame, to drift slowly upward
  bg.json        the set, the sizes, and the darkest and lightest colour under the text area of
                 rules/REELS-FORMAT.md §2 with the glow at full strength; text_cards.py takes the worst of the two
                 as --surface
  preview.png    the three layers stacked, at 1/3, with the safe area drawn

FAIL (exit 1): ink or accent under contrast 4.5:1 anywhere in the text area (y 288–700 by default, --text-band);
move the glow down or make it smaller. Needs Pillow and numpy. Output stays outside the repository.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

REPO = Path(__file__).resolve().parent.parent
W, H = 1080, 1920
# rules/DESIGN.md §1: set -> top, bottom, glow, glow strength, vignette, ink, accent
SETS = {
    "hub":      ("#43207E", "#1A0B38", "#9A6BFF", 0.60, 0.28, "#FFFDF9", "#F6C927"),
    "metaphor": ("#123F78", "#0B2550", "#56C8FA", 0.55, 0.28, "#FFFDF9", "#F6C927"),
    "alert":    ("#86203F", "#2E0816", "#FF6B5A", 0.50, 0.28, "#FFFDF9", "#F6C927"),
    "daylight": ("#FFF3E2", "#EFCDA2", "#FFFFFF", 0.70, 0.10, "#1C1421", "#6E35AE"),
}


def rgb(h: str) -> np.ndarray:
    h = h.lstrip("#")
    return np.array([int(h[i:i + 2], 16) for i in (0, 2, 4)], dtype=np.float32)


def lum(c) -> float:
    def ch(v):
        v = v / 255
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    r, g, b = (ch(float(x)) for x in c)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a, b) -> float:
    la, lb = sorted((lum(a), lum(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def radial(w, h, cx, cy, r) -> np.ndarray:
    y, x = np.mgrid[0:h, 0:w].astype(np.float32)
    d = np.sqrt((x - cx) ** 2 + (y - cy) ** 2) / r
    return np.clip(1 - d, 0, 1) ** 1.8  # soft falloff, no visible edge


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--set", required=True, choices=sorted(SETS))
    ap.add_argument("--out", required=True)
    ap.add_argument("--glow", default="540,980", help="glow centre on the 1080×1920 frame (the hero's centre)")
    ap.add_argument("--glow-radius", type=int, default=760)
    ap.add_argument("--floor", type=int, help="y of a soft floor ellipse under the hero (its feet or base)")
    ap.add_argument("--margin", type=float, default=0.14)
    ap.add_argument("--text-band", default="288,700", help="y range of the text area to check contrast in")
    ap.add_argument("--seed", type=int, default=1)
    a = ap.parse_args()
    out = Path(a.out).expanduser()
    if out.resolve().is_relative_to(REPO.resolve()):
        sys.exit("backgrounds: the output stays outside the repository (WORKFLOW.md §2)")
    out.mkdir(parents=True, exist_ok=True)
    top, bot, glow_c, strength, vignette, ink, accent = SETS[a.set]
    bw, bh = round(W * (1 + a.margin)), round(H * (1 + a.margin))
    ox, oy = (bw - W) / 2, (bh - H) / 2
    rng = np.random.default_rng(a.seed)

    # base: gradient + vignette + grain
    t = np.linspace(0, 1, bh, dtype=np.float32)[:, None, None]
    base = rgb(top) * (1 - t) + rgb(bot) * t
    base = np.broadcast_to(base, (bh, bw, 3)).copy()
    y, x = np.mgrid[0:bh, 0:bw].astype(np.float32)
    vig = ((x - bw / 2) / (bw / 2)) ** 2 + ((y - bh / 2) / (bh / 2)) ** 2
    base *= (1 - vignette * np.clip(vig - 0.35, 0, 1))[..., None]
    base += rng.normal(0, 2.4, (bh, bw, 1)).astype(np.float32)
    Image.fromarray(np.clip(base, 0, 255).astype(np.uint8), "RGB").save(out / "base.png")

    # glow: radial light behind the hero, optional floor ellipse
    gx, gy = (float(v) for v in a.glow.split(","))
    g = radial(bw, bh, gx + ox, gy + oy, a.glow_radius) * strength
    glow = np.zeros((bh, bw, 4), np.float32)
    glow[..., :3] = rgb(glow_c)
    glow[..., 3] = g * 255
    gim = Image.fromarray(np.clip(glow, 0, 255).astype(np.uint8), "RGBA")
    if a.floor:
        fl = Image.new("L", (bw, bh), 0)
        ImageDraw.Draw(fl).ellipse([gx + ox - 380, a.floor + oy - 60, gx + ox + 380, a.floor + oy + 60], fill=150)
        fl = fl.filter(ImageFilter.GaussianBlur(40))
        shade = Image.new("RGBA", (bw, bh), tuple(int(v * 0.35) for v in rgb(bot)) + (0,))
        shade.putalpha(fl)
        gim = Image.alpha_composite(gim, shade)
    gim.save(out / "glow.png")

    # particles: soft dots, 1.3× taller than the base so they can drift up for a whole scene
    ph = round(bh * 1.3)
    pim = Image.new("RGBA", (bw, ph), (0, 0, 0, 0))
    pd = ImageDraw.Draw(pim)
    for _ in range(46):
        r = float(rng.uniform(4, 16))
        px, py = float(rng.uniform(0, bw)), float(rng.uniform(0, ph))
        al = int(rng.uniform(40, 130))
        pd.ellipse([px - r, py - r, px + r, py + r], fill=tuple(int(v) for v in rgb(glow_c)) + (al,))
    pim = pim.filter(ImageFilter.GaussianBlur(3))
    pim.save(out / "particles.png")

    # contrast in the text area, glow at full strength
    stack = Image.alpha_composite(Image.open(out / "base.png").convert("RGBA"), gim)
    t0, t1 = (int(v) for v in a.text_band.split(","))
    crop = np.asarray(stack.crop((int(ox + 80), int(oy + t0), int(ox + 940), int(oy + t1))).convert("RGB")
                      .filter(ImageFilter.GaussianBlur(6)), dtype=np.float32).reshape(-1, 3)
    ls = np.array([lum(c) for c in crop[:: 97]])
    darkest, lightest = crop[:: 97][ls.argmin()], crop[:: 97][ls.argmax()]
    worst = lightest if lum(rgb(ink)) > lum(lightest) else darkest
    fails = []
    for label, col in (("ink", ink), ("accent", accent)):
        c = contrast(rgb(col), worst)
        if c < 4.5:
            fails.append(f"FAIL contrast: {label} {col} on {'#%02X%02X%02X' % tuple(int(v) for v in worst)} in the text area "
                         f"is {c:.2f}:1; move --glow down or make --glow-radius smaller")
    hexc = lambda c: "#%02X%02X%02X" % tuple(int(round(v)) for v in c)
    meta = {"set": a.set, "frame": [W, H], "layer_size": [bw, bh], "particles_size": [bw, ph], "margin": a.margin,
            "glow": [gx, gy], "glow_radius": a.glow_radius, "floor": a.floor, "ink": ink, "accent": accent,
            "text_area_darkest": hexc(darkest), "text_area_lightest": hexc(lightest), "text_surface": hexc(worst)}
    (out / "bg.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")

    # preview: frame crop at 1/3 with the safe area
    pv = Image.alpha_composite(stack, pim.crop((0, 0, bw, bh))).crop((int(ox), int(oy), int(ox) + W, int(oy) + H))
    pv = pv.convert("RGB").resize((W // 3, H // 3), Image.LANCZOS)
    ImageDraw.Draw(pv).rectangle([80 // 3, 288 // 3, 940 // 3, 1480 // 3], outline="#FFFFFF")
    pv.save(out / "preview.png")
    print(f"layers: {out} (base, glow, particles at {bw}×{bh}); text surface {meta['text_surface']}")
    print("\n".join(fails) or "Result: PASS")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
