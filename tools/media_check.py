#!/usr/bin/env python3
"""Check what leaves AniCraft (a PNG sequence) and what leaves FilmCraft (the reel), by the numbers.

  python3 tools/media_check.py seq <video>/scenes/S03/frames --frames 270 [--size 1080x1920] [--out <qa folder>]
  python3 tools/media_check.py video <video>/renders/reel-v1.mp4 [--out <qa folder>]

seq   (stage 04, skills/anicraft-reels/SKILL.md §6): the frame count, numbering without gaps, one size, RGBA with a
      real alpha range when --alpha is given, and frozen runs (more than --freeze identical frames in a row: a moving
      hold is never frozen). Writes contact.png: 8 frames spread over the sequence, on a dark and a light surface.
video (stage 05, rules/REELS-FORMAT.md §1 and §5): 1080×1920, 30 fps, 60–90 s, H.264 yuv420p, bt709 where tagged,
      AAC audio, integrated loudness -14 LUFS ±1 and true peak ≤ -1 dBTP when there is sound. Writes contact.png:
      a frame every 5 s with the safe area of rules/REELS-FORMAT.md §2 drawn over it.
FAIL exits 1. Needs Pillow; video also needs ffprobe and ffmpeg.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw

SAFE = (80, 288, 940, 1480)  # rules/REELS-FORMAT.md §2


def out_dir(a, default: Path) -> Path:
    o = Path(a.out).expanduser() if a.out else default
    o.mkdir(parents=True, exist_ok=True)
    return o


def cmd_seq(a):
    d = Path(a.dir).expanduser()
    files = sorted(p for p in d.iterdir() if p.suffix.lower() == ".png")
    fails, warns = [], []
    if not files:
        sys.exit(f"media_check: no PNG in {d}")
    nums = [int(m.group(1)) for m in (re.search(r"(\d+)\.png$", p.name) for p in files) if m]
    if len(nums) != len(files) or nums != list(range(nums[0], nums[0] + len(nums))):
        fails.append("FAIL numbering: frames are not numbered one after another without gaps")
    if a.frames and len(files) != a.frames:
        fails.append(f"FAIL count: {len(files)} frames, the scene needs {a.frames}")
    want = tuple(int(x) for x in a.size.lower().split("x"))
    sizes, modes, digests = set(), set(), []
    lo, hi = 255, 0
    for p in files:
        with Image.open(p) as im:
            sizes.add(im.size)
            modes.add(im.mode)
            if im.mode == "RGBA":
                mn, mx = im.getchannel("A").getextrema()
                lo, hi = min(lo, mn), max(hi, mx)
            digests.append(hashlib.sha1(im.tobytes()).hexdigest())
    if sizes != {want}:
        fails.append(f"FAIL size: {sorted(sizes)}, the frame is {want[0]}×{want[1]}")
    if a.alpha:
        if modes != {"RGBA"}:
            fails.append(f"FAIL alpha: modes {sorted(modes)}; export with background false")
        elif not (lo == 0 and hi == 255):
            fails.append(f"FAIL alpha: range {lo}–{hi}; a transparent layer has both 0 and 255")
    run, worst = 1, (1, 0)
    for i in range(1, len(digests)):
        run = run + 1 if digests[i] == digests[i - 1] else 1
        if run > worst[0]:
            worst = (run, i - run + 1)
    if worst[0] > a.freeze:
        warns.append(f"WARN frozen: {worst[0]} identical frames from frame index {worst[1]} (allowed {a.freeze}); "
                     "a still element keeps a moving hold unless the scene card names this hold")
    o = out_dir(a, d.parent / "qa")
    picks = [files[round(i * (len(files) - 1) / 7)] for i in range(8)] if len(files) >= 8 else files
    tw, th = want[0] // 6, want[1] // 6
    sheet = Image.new("RGB", (len(picks) * (tw + 10) + 10, 2 * (th + 10) + 10), "#1A1225")
    for i, p in enumerate(picks):
        im = Image.open(p).convert("RGBA").resize((tw, th), Image.LANCZOS)
        for row, col in enumerate(("#0F071C", "#F2DEC8")):
            bg = Image.new("RGBA", (tw, th), col)
            bg.alpha_composite(im)
            sheet.paste(bg.convert("RGB"), (10 + i * (tw + 10), 10 + row * (th + 10)))
    sheet.save(o / "contact.png")
    rep = [f"frames: {len(files)} in {d}", f"modes: {sorted(modes)}  alpha range: {lo}–{hi}", *fails, *warns,
           f"contact sheet: {o / 'contact.png'}", f"Result: {'FAIL' if fails else 'PASS'} ({len(fails)} fail, {len(warns)} warn)"]
    print("\n".join(rep))
    (o / "seq-check.txt").write_text("\n".join(rep) + "\n", encoding="utf-8")
    sys.exit(1 if fails else 0)


def probe(path: Path) -> dict:
    r = subprocess.run(["ffprobe", "-v", "error", "-print_format", "json", "-show_streams", "-show_format", str(path)],
                       capture_output=True, text=True)
    if r.returncode:
        sys.exit("media_check: ffprobe failed: " + r.stderr.strip()[-300:])
    return json.loads(r.stdout)


def loudness(path: Path) -> tuple[float | None, float | None]:
    r = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(path), "-af", "ebur128=peak=true", "-f", "null", "-"],
                       capture_output=True, text=True)
    txt = r.stderr
    i = re.findall(r"I:\s+(-?\d+(?:\.\d+)?) LUFS", txt)
    p = re.findall(r"Peak:\s+(-?\d+(?:\.\d+)?) dBFS", txt)
    return (float(i[-1]) if i else None, float(p[-1]) if p else None)


def cmd_video(a):
    f = Path(a.file).expanduser()
    info = probe(f)
    fails, warns = [], []
    v = next((s for s in info["streams"] if s["codec_type"] == "video"), None)
    au = next((s for s in info["streams"] if s["codec_type"] == "audio"), None)
    if not v:
        sys.exit("media_check: no video stream")
    dur = float(info["format"].get("duration", 0))
    num, den = (int(x) for x in v.get("r_frame_rate", "0/1").split("/"))
    fps = num / den if den else 0
    if (v.get("width"), v.get("height")) != (1080, 1920):
        fails.append(f"FAIL size: {v.get('width')}×{v.get('height')}, a reel is 1080×1920")
    if abs(fps - 30) > 0.01:
        fails.append(f"FAIL fps: {fps:.3f}, the series runs at 30")
    if not 60 <= dur <= 90.5:
        fails.append(f"FAIL length: {dur:.2f} s, a reel is 60–90 s")
    if v.get("codec_name") != "h264":
        fails.append(f"FAIL codec: {v.get('codec_name')}, deliver H.264")
    if v.get("pix_fmt") != "yuv420p":
        fails.append(f"FAIL pixel format: {v.get('pix_fmt')}, deliver yuv420p")
    prim = v.get("color_primaries")
    if prim and prim != "bt709":
        fails.append(f"FAIL colour: primaries {prim}, deliver bt709")
    elif not prim:
        warns.append("WARN colour: no colour primaries tagged; check the export preset tags bt709")
    lufs = peak = None
    if au:
        if au.get("codec_name") != "aac":
            fails.append(f"FAIL audio codec: {au.get('codec_name')}, deliver AAC")
        lufs, peak = loudness(f)
        if lufs is None:
            warns.append("WARN loudness: ffmpeg gave no reading")
        else:
            if abs(lufs + 14) > 1:
                fails.append(f"FAIL loudness: {lufs} LUFS integrated, the target is -14 ±1 (stages/05-filmcraft/STAGE.md)")
            if peak is not None and peak > -1:
                fails.append(f"FAIL true peak: {peak} dBFS, keep it at -1 or below")
    else:
        warns.append("WARN no audio stream: a silent reel is allowed; say so at the gate")
    o = out_dir(a, f.parent / "qa")
    times = [t for t in range(0, int(dur), 5)] or [0]
    tw, th = 216, 384
    sheet = Image.new("RGB", (len(times) * (tw + 10) + 10, th + 40), "#1A1225")
    dr = ImageDraw.Draw(sheet)
    with tempfile.TemporaryDirectory() as tmp:
        for i, t in enumerate(times):
            png = Path(tmp) / f"{i}.png"
            subprocess.run(["ffmpeg", "-v", "error", "-ss", str(t), "-i", str(f), "-frames:v", "1", str(png)], check=False)
            if not png.is_file():
                continue
            im = Image.open(png).convert("RGB").resize((tw, th), Image.LANCZOS)
            ImageDraw.Draw(im).rectangle([SAFE[0] * tw // 1080, SAFE[1] * th // 1920, SAFE[2] * tw // 1080, SAFE[3] * th // 1920],
                                         outline="#F6C927")
            sheet.paste(im, (10 + i * (tw + 10), 10))
            dr.text((10 + i * (tw + 10), th + 16), f"{t}s", fill="#FFFDF9")
    sheet.save(o / "contact.png")
    rep = [f"file: {f}", f"{v.get('width')}×{v.get('height')}  {fps:.2f} fps  {dur:.2f} s  {v.get('codec_name')} {v.get('pix_fmt')} "
           f"primaries {prim or '-'}", f"audio: {au.get('codec_name') if au else 'none'}  loudness {lufs} LUFS  peak {peak} dBFS",
           *fails, *warns, f"contact sheet: {o / 'contact.png'}", f"Result: {'FAIL' if fails else 'PASS'} ({len(fails)} fail, {len(warns)} warn)"]
    print("\n".join(rep))
    (o / "video-check.txt").write_text("\n".join(rep) + "\n", encoding="utf-8")
    sys.exit(1 if fails else 0)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("seq")
    p.add_argument("dir"); p.add_argument("--frames", type=int); p.add_argument("--size", default="1080x1920")
    p.add_argument("--alpha", action="store_true", help="the layer must be transparent (RGBA, alpha 0 and 255)")
    p.add_argument("--freeze", type=int, default=15); p.add_argument("--out"); p.set_defaults(fn=cmd_seq)
    p = sub.add_parser("video")
    p.add_argument("file"); p.add_argument("--out"); p.set_defaults(fn=cmd_video)
    a = ap.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()
