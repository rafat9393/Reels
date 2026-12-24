#!/usr/bin/env python3
"""Compare candidate raster images (a photo of a real thing the text names) side by side.

Used when a scene needs a real subject that no vector library holds (skills/vector-sourcing/SKILL.md §5). Needs Pillow.
Candidate files and the output stay outside the repository.

  python3 tools/image_candidates.py --size 420 --surface "#241A3A,#EFE6D8" --out <video>/vectors/N05 \
      cand1.png cand2.png cand3.jpg

  --size     largest on-screen side in px on the 1080×1920 frame, the closest camera included
  --surface  the scene's surfaces to preview on, #RRGGBB separated by commas

Draws every candidate at its real size on those surfaces, plus a 3x zoom of an edge, and prints what it measured: its
pixels, whether it is a cut-out, and the brightness gap between its edge and its inside (far from 0: a halo left from the
old background). The choice is made on the sheet; look there and in the full-size file for a watermark or a logo.
FAIL (exit 1): a candidate with fewer pixels than the size it is shown at.
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import frame  # noqa: E402,F401
from PIL import Image, ImageDraw, ImageFilter, ImageFont  # noqa: E402

LABEL = "#FFFDF9"
SHEET_BG = "#1A1225"


def measure(path, size):
    im = Image.open(path)
    r = {"file": str(path), "format": im.format, "mode": im.mode, "px": list(im.size)}
    r["needed_px"] = size
    has_alpha = im.mode in ("RGBA", "LA", "PA") or (im.mode == "P" and "transparency" in im.info)
    r["has_alpha"] = has_alpha
    im = im.convert("RGBA")
    a = im.getchannel("A")
    w, h = im.size
    border = [a.getpixel((x, 0)) for x in range(w)] + [a.getpixel((x, h - 1)) for x in range(w)] + \
             [a.getpixel((0, y)) for y in range(h)] + [a.getpixel((w - 1, y)) for y in range(h)]
    r["border_transparent_pct"] = round(100 * sum(v == 0 for v in border) / len(border), 1)
    r["is_cutout"] = has_alpha and r["border_transparent_pct"] > 0
    bbox = a.getbbox()
    r["trimmed_px"] = [bbox[2] - bbox[0], bbox[3] - bbox[1]] if bbox else [0, 0]
    # Fringe = partly transparent pixels; compare their brightness with the opaque pixels beside them.
    # A large gap means a halo left over from the old background (light halo > 0, dark halo < 0).
    fringe = a.point(lambda v: 255 if 0 < v < 250 else 0)
    opaque = a.point(lambda v: 255 if v >= 250 else 0)
    near = Image.composite(opaque, Image.new("L", a.size, 0), fringe.filter(ImageFilter.MaxFilter(5)))
    lum = im.convert("L")
    def mean(mask):
        hist = lum.histogram(mask)
        n = sum(hist)
        return (sum(i * c for i, c in enumerate(hist)) / n, n) if n else (None, 0)
    mf, nf = mean(fringe)
    mo, _ = mean(near)
    r["fringe_px"] = nf
    r["halo_luma_gap"] = round(mf - mo, 1) if mf is not None and mo is not None else None
    r["too_small"] = max(r["trimmed_px"]) < size
    return r, im


def fit(im, box):
    bbox = im.getchannel("A").getbbox() or (0, 0, *im.size)
    im = im.crop(bbox)
    k = box / max(im.size)
    return im.resize((max(1, round(im.width * k)), max(1, round(im.height * k))), Image.LANCZOS)


def edge_zoom(im, tile):
    a = im.getchannel("A")
    bbox = a.getbbox() or (0, 0, *im.size)
    y = (bbox[1] + bbox[3]) // 2
    xs = [x for x in range(im.width) if a.getpixel((x, y)) > 0]
    x = xs[0] if xs else im.width // 2
    c = tile // 3
    crop = im.crop((x - c // 2, y - c // 2, x + c // 2, y + c // 2))
    return crop.resize((tile, tile), Image.NEAREST)


def sheet(items, size, surfaces, out):
    font = ImageFont.load_default(size=18)
    small = ImageFont.load_default(size=14)
    box = min(size, 360)
    pad = 20
    col_w = box + 2 * pad
    rows = len(surfaces) + 1
    H = 60 + rows * (box + pad) + 90
    W = 140 + len(items) * col_w
    s = Image.new("RGB", (W, H), SHEET_BG)
    d = ImageDraw.Draw(s)
    d.text((20, 20), f"size {size}px (shown at {box}px)" + (" - scaled down to fit" if box < size else ""), fill=LABEL, font=font)
    for r_i, tok in enumerate(surfaces + ["edge x3"]):
        y = 60 + r_i * (box + pad)
        d.text((20, y + box // 2), tok, fill=LABEL, font=small)
    for i, (r, im) in enumerate(items):
        x = 140 + i * col_w + pad
        f = fit(im, box)
        for r_i, tok in enumerate(surfaces):
            y = 60 + r_i * (box + pad)
            tile = Image.new("RGBA", (box, box), tok)
            tile.alpha_composite(f, ((box - f.width) // 2, (box - f.height) // 2))
            s.paste(tile.convert("RGB"), (x, y))
        y = 60 + len(surfaces) * (box + pad)
        z = Image.new("RGBA", (box, box), surfaces[0])
        z.alpha_composite(edge_zoom(im, box))
        s.paste(z.convert("RGB"), (x, y))
        ty = 60 + rows * (box + pad)
        d.text((x, ty), f"{i + 1}. {Path(r['file']).name[:28]}", fill=LABEL, font=font)
        d.text((x, ty + 24), f"{r['px'][0]}x{r['px'][1]}  need {r['needed_px']}", fill=LABEL, font=small)
        d.text((x, ty + 44), "FAIL: too small" if r["too_small"] else f"cut-out {r['is_cutout']}, edge gap {r['halo_luma_gap']}",
               fill="#F6C927" if r["too_small"] else LABEL, font=small)
    s.save(out / "sheet.png")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("files", nargs="+")
    ap.add_argument("--size", type=int, required=True)
    ap.add_argument("--surface", required=True)
    ap.add_argument("--out", required=True)
    o = ap.parse_args()
    out = Path(o.out)
    out.mkdir(parents=True, exist_ok=True)
    items = [measure(Path(f), o.size) for f in o.files]
    for i, (r, _) in enumerate(items, 1):
        print(f"{i}. {r['file']}: {r['px'][0]}x{r['px'][1]} {r['mode']}, cut-out {r['is_cutout']}, "
              f"edge gap {r['halo_luma_gap']}" + (f"  FAIL too small: {max(r['trimmed_px'])} px, needs {o.size}" if r["too_small"] else ""))
    (out / "report.json").write_text(json.dumps([r for r, _ in items], ensure_ascii=False, indent=2), encoding="utf8")
    sheet(items, o.size, [t.strip() for t in o.surface.split(",")], out)
    print(f"sheet: {out / 'sheet.png'}")
    raise SystemExit(1 if any(r["too_small"] for r, _ in items) else 0)


if __name__ == "__main__":
    main()
