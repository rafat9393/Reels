#!/usr/bin/env python3
"""Check the reel that leaves FilmCraft, by the numbers (stage 08, rules/REELS-FORMAT.md §1).

  python3 tools/media_check.py <video>/renders/reel-v1.mp4 --timings <video>/voice/timings.json [--out <qa folder>]

1080×1920, 30 fps, 60–90 s, H.264 yuv420p, bt709 where tagged, an AAC audio stream, integrated loudness -14 LUFS ±1 and
true peak ≤ -1 dBTP; the scene lengths in voice/timings.json add up to the reel's length within 2 frames, and the reel does
not end before the voice's last line. A check that cannot run (no colour primaries tagged, no loudness reading) FAILs: an
unmeasured reel does not pass. Writes contact.png: a frame every 5 s with the safe area of rules/REELS-FORMAT.md §2 drawn
over it. FAIL exits 1. Needs Pillow, ffprobe and ffmpeg.

look_checks() and preview() below are used by tools/scene.py, which checks a scene's frames as it builds them.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import record  # noqa: E402
from frame import FPS, H, W, draw_safe  # noqa: E402
from PIL import Image, ImageDraw, ImageFilter  # noqa: E402
from script_check import VIDEO_MAX, VIDEO_MIN  # noqa: E402

# rules/DESIGN.md §7: failure thresholds, not targets. An event is a 120 px cell of the frame changing by over 4 levels; 90
# frames are the 3 s of rules/REELS-FORMAT.md §3.
STILL = {"diff": 4.0, "run": 90}
# rules/DESIGN.md §4: a scene whose end differs from its state a quarter in by under 3 levels (mean change of a blurred,
# stretched small copy) has not transformed. Calibrated 2026-12-21 on synthetic 3 s scenes over a grained gradient: an
# element pulsing, swaying or held after its entrance scored 0.0-0.9, an element growing, splitting or moving to a new
# state 7.0-8.9.
SYSTEM = {"change": 3.0}
# A dim or low-contrast scene is measured stretched toward REF_RANGE levels, by at most REF_RANGE / MIN_RANGE (grain alone is
# never blown up into detail). The whole scene has one stretch, so a light that changes over the frame stays a change.
REF_RANGE, MIN_RANGE = 200.0, 48.0


def look_checks(files: list[Path]) -> tuple[list[tuple[str, str]], str]:
    """What a scene's frames fail (rules/DESIGN.md §7), as (check, message), and a line of what was measured. The frames are
    read at 270×480, so a quarter-size export gets the verdict the full one would."""
    import numpy as np
    weights = np.array([0.299, 0.587, 0.114], np.float32)
    luma = []
    for p in files:
        with Image.open(p) as im:
            small = im.convert("RGB")
            luma.append(np.asarray(small if small.size == (270, 480) else small.resize((270, 480), Image.BILINEAR), np.float32) @ weights)
    lo, hi = np.percentile(np.stack(luma[::3]), (2, 98), axis=(1, 2))
    k = max(1.0, REF_RANGE / max(float(np.median(hi - lo)), MIN_RANGE))
    anchor, since, still = None, 0, 0
    for i, y in enumerate(luma):
        grid = y.reshape(16, 30, 9, 30).mean(axis=(1, 3)) * k
        if anchor is None or np.abs(grid - anchor).max() > STILL["diff"]:   # an event: the count starts again here
            anchor, since = grid, i
        still = max(still, i - since)

    def state(at):      # the scene's state at its end against its state a quarter in
        im = Image.fromarray(luma[round((len(luma) - 1) * at)]).resize((135, 240), Image.BILINEAR)
        return np.asarray(im.convert("L").filter(ImageFilter.GaussianBlur(1)), np.float32) * k
    change = float(np.abs(state(0.97) - state(0.25)).mean())
    found = []
    if still > STILL["run"]:
        found.append(("static", f"{still / FPS:.1f} s pass with no visual event (at most {STILL['run'] / FPS:g}; rules/REELS-FORMAT.md §3)"))
    if change < SYSTEM["change"]:
        found.append(("no-change", f"the scene ends as it stood a quarter in (change {change:.1f}, at least {SYSTEM['change']}): entrances, pulses, "
                                   "sways and camera drift are not a transformation (rules/DESIGN.md §4)"))
    return found, f"longest stretch with no event {still / FPS:.1f} s, end against a quarter in {change:.1f}"


def frame_key(p: Path):
    """Frames in the order of their number (frame2 before frame10), whatever the zero padding."""
    m = re.search(r"(\d+)\.png$", p.name, re.I)
    return (int(m.group(1)) if m else -1, p.name)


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


def length_check(timings: Path, dur: float, fails: list):
    """The scenes of voice/timings.json against the reel, and the reel against the voice's last line. The order of the clips
    on the timeline is read in FilmCraft itself (sequence_inspect, skills/filmcraft-assembly/SKILL.md §2), not here."""
    t = json.loads(timings.expanduser().read_text(encoding="utf-8"))
    total = max((float(v["end"]) for v in t.get("scenes", {}).values()), default=0.0)
    last_line = max((float(v["end"]) for v in t.get("lines", {}).values()), default=0.0)
    if not total:
        fails.append(f"FAIL scenes: no scenes in {timings}: run voice_check.py --scenes (stages/02-scenes/STAGE.md §0)")
    elif abs(total - dur) > 2 / FPS:
        fails.append(f"FAIL scenes: the scenes add up to {total:.2f} s, the reel is {dur:.2f} s: a scene was cut, stretched "
                     "or left out (skills/filmcraft-assembly/SKILL.md §2)")
    if dur + 1 / FPS < last_line:
        fails.append(f"FAIL voice: the reel ends at {dur:.2f} s, before the voice's last line ends at {last_line:.2f} s")


def check(a):
    f = Path(a.file).expanduser()
    info = probe(f)
    fails = []
    v = next((s for s in info["streams"] if s["codec_type"] == "video"), None)
    au = next((s for s in info["streams"] if s["codec_type"] == "audio"), None)
    if not v:
        sys.exit("media_check: no video stream")
    dur = float(info["format"].get("duration", 0))
    num, den = (int(x) for x in v.get("r_frame_rate", "0/1").split("/"))
    fps = num / den if den else 0
    if (v.get("width"), v.get("height")) != (W, H):
        fails.append(f"FAIL size: {v.get('width')}×{v.get('height')}, a reel is 1080×1920")
    if abs(fps - FPS) > 0.01:
        fails.append(f"FAIL fps: {fps:.3f}, a reel runs at {FPS}")
    if not VIDEO_MIN <= dur <= VIDEO_MAX + 0.5:
        fails.append(f"FAIL length: {dur:.2f} s, a reel is {VIDEO_MIN}–{VIDEO_MAX} s")
    if v.get("codec_name") != "h264":
        fails.append(f"FAIL codec: {v.get('codec_name')}, deliver H.264")
    if v.get("pix_fmt") != "yuv420p":
        fails.append(f"FAIL pixel format: {v.get('pix_fmt')}, deliver yuv420p")
    prim = v.get("color_primaries")
    if prim and prim != "bt709":
        fails.append(f"FAIL colour: primaries {prim}, deliver bt709")
    elif not prim:
        fails.append("FAIL colour: no colour primaries tagged; export with the preset that tags bt709")
    lufs = peak = None
    if au:
        if au.get("codec_name") != "aac":
            fails.append(f"FAIL audio codec: {au.get('codec_name')}, deliver AAC")
        lufs, peak = loudness(f)
        if lufs is None:
            fails.append("FAIL loudness: ffmpeg gave no reading, so the loudness is unmeasured")
        else:
            if abs(lufs + 14) > 1:
                fails.append(f"FAIL loudness: {lufs} LUFS integrated, the target is -14 ±1 (rules/REELS-FORMAT.md §1)")
            if peak is not None and peak > -1:
                fails.append(f"FAIL true peak: {peak} dBFS, keep it at -1 or below")
    else:
        fails.append("FAIL audio: no audio stream (rules/REELS-FORMAT.md §1)")
    length_check(Path(a.timings), dur, fails)
    o = Path(a.out).expanduser() if a.out else f.parent / "qa"
    o.mkdir(parents=True, exist_ok=True)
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
            draw_safe(im, k=W // tw, colour="#F6C927")
            sheet.paste(im, (10 + i * (tw + 10), 10))
            dr.text((10 + i * (tw + 10), th + 16), f"{t}s", fill="#FFFDF9")
    sheet.save(o / "contact.png")
    rep = [f"file: {f}", f"{v.get('width')}×{v.get('height')}  {fps:.2f} fps  {dur:.2f} s  {v.get('codec_name')} {v.get('pix_fmt')} "
           f"primaries {prim or '-'}", f"audio: {au.get('codec_name') if au else 'none'}  loudness {lufs} LUFS  peak {peak} dBFS",
           *fails, f"contact sheet: {o / 'contact.png'}", f"Result: {'FAIL' if fails else 'PASS'} ({len(fails)} fail)"]
    print("\n".join(rep))
    (o / "video-check.txt").write_text("\n".join(rep) + "\n", encoding="utf-8")
    sys.exit(1 if fails else 0)


def preview(video: Path, names: list[str], out: Path, voice: Path, start: float) -> str:
    """The scenes' full-size frames one after another as an H.264 file at half size with the voice under it, for reviewing
    motion and cuts at a gate. It is never the reel, which is assembled and exported in FilmCraft alone (stage 08)."""
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        frames = [f for n in names for f in sorted((video / "scenes" / n / "frames").glob("*.png"), key=frame_key)]
        for i, f in enumerate(frames, 1):
            os.symlink(f.resolve(), Path(tmp) / f"{i:07d}.png")
        length = len(frames) / FPS      # every frame shows; the voice is cut to the pictures, never the pictures to the voice
        r = subprocess.run(["ffmpeg", "-v", "error", "-y", "-framerate", str(FPS), "-i", str(Path(tmp) / "%07d.png"),
                            "-ss", f"{start:.3f}", "-i", str(voice), "-vf", f"scale={W // 2}:{H // 2}:flags=bicubic,format=yuv420p",
                            "-c:v", "libx264", "-crf", "23", "-map", "0:v", "-map", "1:a", "-c:a", "aac", "-t", f"{length:.3f}", str(out)],
                           capture_output=True, text=True)
    if r.returncode:
        sys.exit(f"FAIL ffmpeg: {r.stderr.strip()[-400:]}")
    return f"preview {out}: {', '.join(names)}, {length:.2f} s, with the voice from {start:g} s"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("file")
    ap.add_argument("--timings", required=True, help="voice/timings.json: the scenes and the voice's lines")
    ap.add_argument("--out")
    a = ap.parse_args()
    with record.timed(a.file, "media_check.py"):
        check(a)


if __name__ == "__main__":
    main()
