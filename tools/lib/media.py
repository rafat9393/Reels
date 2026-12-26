"""Moving pictures and sound by the numbers: what a scene's frames show, the preview, and the reel that leaves FilmCraft."""
from __future__ import annotations

import json
import os
import re
import subprocess
import tempfile
from pathlib import Path

from lib.frame import FPS, SECONDS, H, W
from lib.paths import Fail

# rules/DESIGN.md, "حدود الفشل": failure thresholds, not targets.
STILL = {"diff": 4.0, "seconds": 3}      # an event is a 120 px cell of the frame changing by over 4 levels
# A scene whose end differs from its state a quarter in by under 3 levels (mean change of a blurred, stretched small copy) has not
# transformed. Calibrated 2026-12-21 on synthetic 3 s scenes over a grained gradient: an element pulsing, swaying or held after its
# entrance scored 0.0-0.9, an element growing, splitting or moving to a new state 7.0-8.9.
CHANGE = 3.0
# A dim or low-contrast scene is measured stretched toward 200 levels, by at most 200 / 48 (grain alone is never blown up into
# detail). The whole scene has one stretch, so a light that changes over the frame stays a change.
REF_RANGE, MIN_RANGE = 200.0, 48.0
LOUDNESS, PEAK = -14, -1      # LUFS ±1, and the highest true peak in dBTP


def _tool(argv: list[str]) -> subprocess.CompletedProcess:
    try:
        return subprocess.run(argv, capture_output=True, text=True)
    except OSError as e:
        raise Fail(f"{argv[0]} did not start: {e}") from e


def probe(path: Path) -> dict:
    said = _tool(["ffprobe", "-v", "error", "-print_format", "json", "-show_streams", "-show_format", str(path)])
    if said.returncode:
        raise Fail(f"ffprobe cannot read {path}: {said.stderr.strip()[-300:]}")
    return json.loads(said.stdout)


def duration(path: Path) -> float:
    try:
        return float(probe(path)["format"]["duration"])
    except (KeyError, ValueError) as e:
        raise Fail(f"{path} has no length that ffprobe can read: WAV, MP3 and M4A do") from e


def loudest(path: Path) -> float:
    """The second at which a sound first comes within 1 dB of its loudest twentieth of a second."""
    import numpy as np
    heard = np.frombuffer(subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-ac", "2", "-ar", "8000", "-f", "f32le", "-"], capture_output=True).stdout, np.float32)
    power = (np.pad(heard, (0, -len(heard) % 800)).reshape(-1, 800) ** 2).mean(axis=1)
    return int((power >= power.max(initial=0) * 10 ** -0.1).argmax()) / 20 if len(power) else 0.0


def voice(video: Path, timings: dict) -> Path:
    """The voice's file, where voice/timings.json says or beside it."""
    said = video / timings["audio"]["file"]
    return said if said.is_file() else video / "voice" / said.name


def frames_in(folder: Path) -> list[Path]:
    """A folder's frames in the order of their number (frame2 before frame10), whatever the zero padding."""
    number = lambda p: int(m.group(1)) if (m := re.search(r"(\d+)\.png$", p.name, re.I)) else -1
    return sorted(folder.glob("*.png"), key=lambda p: (number(p), p.name))


# ---------- a scene's frames ----------

def look_checks(files: list[Path]) -> tuple[list[tuple[str, str]], str]:
    """What a scene's frames fail (rules/DESIGN.md), as (check, message), and a line of what was measured. The frames are read
    at 270×480, so a quarter-size export gets the verdict the full one would."""
    import numpy as np
    from PIL import Image, ImageFilter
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
    if still > STILL["seconds"] * FPS:
        found.append(("static", f"{still / FPS:.1f} s pass with no visual event (at most {STILL['seconds']})"))
    if change < CHANGE:
        found.append(("no-change", f"the scene ends as it stood a quarter in (change {change:.1f}, at least {CHANGE}): entrances, pulses, "
                                   "sways and camera drift are not a transformation"))
    return found, f"longest stretch with no event {still / FPS:.1f} s, end against a quarter in {change:.1f}"


def preview(frames: list[Path], out: Path, sound: Path, start: float) -> float:
    """Full-size frames as an H.264 file at half size with the voice under it, for reviewing motion and cuts at a gate; answers
    its length. It is never the reel, which is assembled and exported in FilmCraft alone (stage 06)."""
    out.parent.mkdir(parents=True, exist_ok=True)
    length = len(frames) / FPS      # every frame shows; the voice is cut to the pictures, never the pictures to the voice
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        for i, f in enumerate(frames, 1):
            os.symlink(f.resolve(), Path(tmp) / f"{i:07d}.png")
        said = _tool(["ffmpeg", "-v", "error", "-y", "-framerate", str(FPS), "-i", str(Path(tmp) / "%07d.png"), "-ss", f"{start:.3f}", "-i", str(sound),
                      "-vf", f"scale={W // 2}:{H // 2}:flags=bicubic,format=yuv420p", "-c:v", "libx264", "-crf", "23", "-map", "0:v", "-map", "1:a",
                      "-c:a", "aac", "-t", f"{length:.3f}", str(out)])
    if said.returncode:
        raise Fail(f"ffmpeg made no preview: {said.stderr.strip()[-400:]}")
    return length


# ---------- the reel ----------

def loudness(path: Path) -> tuple[float | None, float | None]:
    said = _tool(["ffmpeg", "-hide_banner", "-nostats", "-i", str(path), "-af", "ebur128=peak=true", "-f", "null", "-"]).stderr
    last = lambda pattern: next((float(x) for x in reversed(re.findall(pattern, said))), None)
    return last(r"I:\s+(-?\d+(?:\.\d+)?) LUFS"), last(r"Peak:\s+(-?\d+(?:\.\d+)?) dBFS")


def picture_fails(v: dict, length: float) -> list[str]:
    num, den = (int(x) for x in v.get("r_frame_rate", "0/1").split("/"))
    fps = num / den if den else 0
    wants = [("size", f"{v.get('width')}×{v.get('height')}", f"{W}×{H}", (v.get("width"), v.get("height")) == (W, H)),
             ("frame rate", f"{fps:.3f}", f"{FPS}", abs(fps - FPS) <= 0.01),
             ("length", f"{length:.2f} s", f"{SECONDS[0]}–{SECONDS[1]} s", SECONDS[0] <= length <= SECONDS[1] + 0.5),
             ("codec", v.get("codec_name"), "h264", v.get("codec_name") == "h264"),
             ("pixel format", v.get("pix_fmt"), "yuv420p", v.get("pix_fmt") == "yuv420p"),
             ("colour primaries", v.get("color_primaries") or "none tagged", "bt709", v.get("color_primaries") == "bt709")]
    return [f"{what}: {got}, a reel has {want}" for what, got, want, ok in wants if not ok]


def sound_fails(au: dict | None, lufs: float | None, peak: float | None) -> list[str]:
    if not au:
        return ["audio: there is none"]
    fails = [] if au.get("codec_name") == "aac" else [f"audio codec: {au.get('codec_name')}, a reel has aac"]
    if lufs is None or peak is None:
        return [*fails, "loudness: ffmpeg gave no reading, so it is unmeasured"]
    if abs(lufs - LOUDNESS) > 1:
        fails.append(f"loudness: {lufs} LUFS, a reel has {LOUDNESS} ±1")
    if peak > PEAK:
        fails.append(f"true peak: {peak} dBTP, a reel has {PEAK} at most")
    return fails


def length_fails(timings: dict, length: float) -> list[str]:
    """The scenes of voice/timings.json against the reel, and the reel against the voice's last line."""
    total = max(s["end"] for s in timings["scenes"].values())
    last = max(s["end"] for s in timings["lines"].values())
    fails = []
    if abs(total - length) > 2 / FPS:
        fails.append(f"scenes: they add up to {total:.2f} s, the reel is {length:.2f} s")
    if length + 1 / FPS < last:
        fails.append(f"voice: the reel ends at {length:.2f} s, before its last line ends at {last:.2f} s")
    return fails


def check_reel(reel: Path, timings: dict, qa: Path) -> list[str]:
    """The exported file by its numbers, and a frame every 5 s with the safe area over it (contact.png). What it fails."""
    from PIL import Image
    from lib import sheets
    info = probe(reel)
    kinds = {s["codec_type"]: s for s in reversed(info["streams"])}
    v, au, length = kinds.get("video"), kinds.get("audio"), float(info["format"].get("duration", 0))
    if not v:
        raise Fail(f"{reel} holds no picture")
    lufs, peak = loudness(reel) if au else (None, None)
    fails = [*picture_fails(v, length), *sound_fails(au, lufs, peak), *length_fails(timings, length)]
    qa.mkdir(parents=True, exist_ok=True)
    tiles = []
    with tempfile.TemporaryDirectory() as tmp:
        for t in range(0, max(1, int(length)), 5):
            png = Path(tmp) / f"{t}.png"
            _tool(["ffmpeg", "-v", "error", "-ss", str(t), "-i", str(reel), "-frames:v", "1", str(png)])
            if png.is_file():
                with Image.open(png) as im:
                    tiles.append(sheets.Tile(sheets.framed(im, 5), f"{t} s"))
        sheets.pages(tiles, qa / "contact.png", cols=9)
    said = [f"{reel.name}: {v.get('width')}×{v.get('height')}, {length:.2f} s, {v.get('codec_name')} {v.get('pix_fmt')}, "
            f"{au.get('codec_name') if au else 'no audio'}, {lufs} LUFS, peak {peak} dBTP", *(f"FAIL {f}" for f in fails),
            f"a frame every 5 s: {qa / 'contact.png'}", f"Result: {'FAIL' if fails else 'PASS'} ({len(fails)} fail)"]
    (qa / "video-check.txt").write_text("\n".join(said) + "\n", encoding="utf-8")
    print("\n".join(said))
    return fails
