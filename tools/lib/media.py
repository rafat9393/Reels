"""Moving pictures and sound by the numbers: the preview, and the reel that leaves FilmCraft."""
from __future__ import annotations

import json
import os
import re
import subprocess
import tempfile
from collections.abc import Iterable
from pathlib import Path

from lib.frame import FPS, SECONDS, H, W
from lib.paths import Fail

LOUDNESS, PEAK = -14, -1      # LUFS ±1, and the highest true peak in dBTP
HEARD = 16000                 # samples a second: enough to measure a voice by
OVER = 10                     # dB: how far the voice stands over all else through a line
WORD = 0.4                    # s: what is as loud as the voice for so long hides a word of it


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


def samples(path: Path):
    """A sound as one channel, HEARD numbers a second."""
    import numpy as np
    return np.frombuffer(subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-map", "0:a:0", "-ac", "1", "-ar", str(HEARD), "-f", "f32le", "-"], capture_output=True).stdout, np.float32)


def levels(heard, each: float):
    """The power of a sound in every stretch of so many seconds."""
    import numpy as np
    n = round(each * HEARD)
    return (np.pad(heard, (0, -len(heard) % n)).reshape(-1, n) ** 2).mean(axis=1)


def loudest(path: Path) -> float:
    """The second at which a sound first comes within 1 dB of its loudest twentieth of a second."""
    power = levels(samples(path), 0.05)
    return int((power >= power.max(initial=0) * 10 ** -0.1).argmax()) / 20 if len(power) else 0.0


def off_by(voice: Path, lines: dict[str, dict]) -> float:
    """How many seconds after the voice its lines are timed (before it, under 0), or 0 where they go with it: a voice falls between one line and the next."""
    import numpy as np
    quiet = np.convolve(np.maximum(10 * np.log10(levels(samples(voice), 0.01) + 1e-9), -60), np.ones(9) / 9, "same")
    told, shifts = [*lines.values()], np.arange(-300, 301, 5)
    between = np.array([50 * (a["end"] + b["start"]) for a, b in zip(told, told[1:])])
    if len(between) < 8 or not len(quiet):
        return 0.0
    fall = quiet[np.clip(np.rint(between + shifts[:, None]).astype(int), 0, len(quiet) - 1)].mean(1)
    return -shifts[fall.argmin()] / 100 if fall[abs(shifts) <= 40].min() - fall.min() > 5 else 0.0


def frames_in(folder: Path) -> list[Path]:
    """A folder's frames in the order of their number (frame2 before frame10), whatever the zero padding."""
    number = lambda p: int(m.group(1)) if (m := re.search(r"(\d+)\.png$", p.name, re.I)) else -1
    return sorted(folder.glob("*.png"), key=lambda p: (number(p), p.name))


def preview(frames: list[Path], out: Path, sound: Path | None = None, start: float = 0) -> float:
    """Full-size frames as an H.264 file at half size, with the voice under it or none, for reviewing motion and cuts; answers its length. It is
    never the reel, which is assembled and exported in FilmCraft alone (stage 06)."""
    out.parent.mkdir(parents=True, exist_ok=True)
    length = len(frames) / FPS      # every frame shows; the voice is cut to the pictures, never the pictures to the voice
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        for i, f in enumerate(frames, 1):
            os.symlink(f.resolve(), Path(tmp) / f"{i:07d}.png")
        voice, heard = (["-ss", f"{start:.3f}", "-i", str(sound)], ["-map", "1:a", "-c:a", "aac"]) if sound else ([], [])
        said = _tool(["ffmpeg", "-v", "error", "-y", "-framerate", str(FPS), "-i", str(Path(tmp) / "%07d.png"), *voice, "-map", "0:v",
                      "-vf", f"scale={W // 2}:{H // 2}:flags=bicubic,format=yuv420p", "-c:v", "libx264", "-crf", "23", *heard, "-t", f"{length:.3f}", str(out)])
    if said.returncode:
        raise Fail(f"ffmpeg made no preview: {said.stderr.strip()[-400:]}")
    return length


def film(pictures: Iterable, out: Path) -> Path:
    """Pictures of half the frame's size, one after another, as an H.264 file with no sound."""
    with tempfile.TemporaryFile() as err:
        try:
            p = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W // 2}x{H // 2}", "-r", str(FPS), "-i", "-",
                                  "-pix_fmt", "yuv420p", "-c:v", "libx264", "-preset", "veryfast", "-crf", "23", str(out)], stdin=subprocess.PIPE, stderr=err)
            with p.stdin:
                for im in pictures:
                    p.stdin.write(im.convert("RGB").tobytes())
        except OSError as e:
            raise Fail(f"ffmpeg made no {out.name}: {e}") from e
        if p.wait():
            err.seek(0)
            raise Fail(f"ffmpeg made no {out.name}: {err.read().decode(errors='replace').strip()[-400:]}")
    return out


def joined(films: list[Path], out: Path, sound: Path) -> float:
    """Films one after another, with the voice under them; answers with their length."""
    with tempfile.NamedTemporaryFile("w", suffix=".txt", encoding="utf-8") as fh:
        fh.write("".join(f"file '{f.resolve()}'\n" for f in films))
        fh.flush()
        said = _tool(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", fh.name, "-i", str(sound), "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac", "-shortest", str(out)])
    if said.returncode:
        raise Fail(f"ffmpeg made no {out.name}: {said.stderr.strip()[-400:]}")
    return duration(out)


# ---------- the reel ----------

def frame_of(film: Path, second: float, out: Path) -> bool:
    """A frame of a film as a picture. ffmpeg gives the first one that starts no earlier, so it is asked for half a frame before."""
    _tool(["ffmpeg", "-v", "error", "-y", "-ss", f"{max(second - 0.5 / FPS, 0):.4f}", "-i", str(film), "-frames:v", "1", str(out)])
    return out.is_file()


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


def covered(reel: Path, voice: Path, lines: dict[str, dict]) -> tuple[list[float], list[str]]:
    """How many dB the voice stands over the music and the sounds in each line; and the lines that these come too near to, or hide a word of. What of
    the reel's sound is the voice, as the export passed it on, is fitted to the voice's own file; the rest is all that is under it."""
    import numpy as np
    whole, own = samples(reel), samples(voice)
    n = max(len(whole), len(own))
    size = 2 ** (n + HEARD).bit_length()
    near, far = np.fft.rfft(own, size), np.fft.rfft(whole, size)
    like = np.fft.irfft(far * near.conj(), size)      # the voice may have come out some samples later, and its tone a little otherwise
    late = int(np.r_[like[:HEARD // 10], like[-HEARD // 10:]].argmax())
    late -= 2 * (HEARD // 10) if late >= HEARD // 10 else 0
    taps = np.arange(late - 32, late + 33)
    self_like = np.fft.irfft(near * near.conj(), size)
    by = self_like[np.abs(taps[:, None] - taps)]
    passed = np.linalg.solve(by + np.eye(len(taps)) * (self_like[0] * 1e-6 + 1e-9), like[taps])
    kernel = np.zeros(size)
    kernel[taps] = passed
    heard = np.fft.irfft(near * np.fft.rfft(kernel), size)[:len(whole)]
    each, bit = round(WORD / 2 * HEARD), round(WORD / 16 * HEARD)
    a, b = (np.pad(x, (0, -len(whole) % each)).reshape(-1, bit) for x in (heard, whole))
    a = a * np.maximum((a * b).sum(1) / ((a * a).sum(1) + 1e-9), 0)[:, None]      # and louder here and softer there
    speech, rest = ((x ** 2).reshape(-1, each).mean(1) for x in (a, b - a))
    speaks, fails = speech > speech.max(initial=0) * 1e-3, []
    stands = {}
    db = lambda x, y: 10 * float(np.log10((x + 1e-12) / (y + 1e-12)))
    for lid, line in lines.items():
        at = [i for i in range(round(line["start"] * HEARD / each), min(round(line["end"] * HEARD / each), len(speaks))) if speaks[i]]
        if not at:
            continue
        over = db(speech[at].mean(), rest[at].mean())
        hidden = [i for i in at if i + 1 in at and speech[at].mean() / 10 < speech[i:i + 2].mean() < rest[i:i + 2].mean()]
        stands[lid] = over
        if hidden and over >= OVER:
            fails.append(f"{lid}: something at {hidden[0] * each / HEARD:.1f} s is louder than the voice")
    if near := [f"{lid} {over:.1f}" for lid, over in stands.items() if over < OVER]:
        fails.append(f"the voice stands less than {OVER} dB over the music and the sounds in {', '.join(near)}")
    return [*stands.values()], fails


def check_reel(reel: Path, video: Path, timings: dict, qa: Path, melted: dict[str, int]) -> list[str]:
    """The exported file by its numbers, and every join of two scenes with the safe area over it (contact.png). melted: how many frames a scene takes to
    come in over the one before it, of those that do not with a cut. What it fails."""
    from PIL import Image
    from lib import sheets
    info = probe(reel)
    kinds = {s["codec_type"]: s for s in reversed(info["streams"])}
    v, au, length = kinds.get("video"), kinds.get("audio"), float(info["format"].get("duration", 0))
    if not v:
        raise Fail(f"{reel} holds no picture")
    lufs, peak = loudness(reel) if au else (None, None)
    fails = [*picture_fails(v, length), *sound_fails(au, lufs, peak), *length_fails(timings, length)]
    stands, hides = covered(reel, video / timings["audio"]["file"], timings["lines"]) if au else ([], [])
    fails += hides
    qa.mkdir(parents=True, exist_ok=True)
    tiles = []
    with tempfile.TemporaryDirectory() as tmp:
        for sid, s in timings["scenes"].items():
            f, by = s["start_frame"], melted.get(sid, 1)
            for at in sorted({max(f - by, 0), f, *((f + by,) if sid in melted else ())}):
                if frame_of(reel, at / FPS, png := Path(tmp) / f"{at}.png"):
                    with Image.open(png) as im:
                        tiles.append(sheets.Tile(sheets.framed(im, 5), f"{at / FPS:.2f} s", f"to {sid}" if at < f else sid))
        sheets.pages(tiles, qa / "contact.png", cols=8)
    said = [f"{reel.name}: {v.get('width')}×{v.get('height')}, {length:.2f} s, {v.get('codec_name')} {v.get('pix_fmt')}, "
            f"{au.get('codec_name') if au else 'no audio'}, {lufs} LUFS, peak {peak} dBTP"
            + (f", the voice {min(stands):.0f} to {max(stands):.0f} dB over the rest" if stands else ""), *(f"FAIL {f}" for f in fails),
            f"Result: {'FAIL' if fails else 'PASS'} ({len(fails)} fail)"]
    (qa / "video-check.txt").write_text("\n".join(said) + "\n", encoding="utf-8")
    print("\n".join(said))
    return fails
