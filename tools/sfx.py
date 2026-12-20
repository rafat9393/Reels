#!/usr/bin/env python3
"""Generate a short sound effect as a WAV file (stage 05), when no web sound fits or none is reachable.

Sounds may also come from the web; skills/filmcraft-assembly/SKILL.md §4 says how to choose. This tool synthesises
one sound from its kind and from the values the executor gives. Nothing here is a preset: length, pitch, brightness,
level and timing come from the command line, chosen for the moment in the scene.

  python3 tools/sfx.py --kind whoosh --dur 0.6 --out <video>/edit/sfx/S02-cyclone-in.wav [--pitch 1.0] [--bright 0.5]
      [--gain -6] [--seed 1]
  python3 tools/sfx.py --kind key --times 0,0.14,0.31,0.45 --out <video>/edit/sfx/S02-typing.wav    # one tick per typed step
  python3 tools/sfx.py --list

Kinds:
  whoosh   air passing by, rising then falling: an element flies in
  swoosh   a falling whoosh: an element leaves
  pop      a short round pop: a small element appears
  click    a dry click: a detail lands, a counter steps
  key      typewriter key ticks, one at each time in --times (seconds): text typed step by step
  thud     a low soft impact: a heavy element lands, a statement lands
  riser    a rising swell into a moment: tension before a reveal
  chime    a bell-like tone: an idea lights up, a resolution
  sparkle  bright scattered pings: something shines or transforms

Writes 48 kHz stereo 16-bit WAV, peak at --gain dBFS (default -6), with a short fade at both ends so nothing clicks.
Needs numpy.
"""
from __future__ import annotations

import argparse
import sys
import wave
from pathlib import Path

RATE = 48000
KINDS = ("whoosh", "swoosh", "pop", "click", "key", "thud", "riser", "chime", "sparkle")


def noise(n, rng):
    return rng.standard_normal(n)


def lowpass(x, cutoff):
    """One-pole low pass with a cutoff that may move over time (an array of Hz)."""
    import numpy as np
    c = np.broadcast_to(np.asarray(cutoff, float), x.shape)
    a = 1 - np.exp(-2 * np.pi * c / RATE)
    y, acc = np.empty_like(x), 0.0
    for i in range(len(x)):
        acc += a[i] * (x[i] - acc)
        y[i] = acc
    return y


def env(n, attack, release):
    import numpy as np
    t = np.linspace(0, 1, n)
    a = np.clip(t / max(attack, 1e-4), 0, 1)
    r = np.clip((1 - t) / max(release, 1e-4), 0, 1)
    return a * r


def synth(kind, dur, pitch, bright, rng, times):
    import numpy as np
    n = max(1, int(dur * RATE))
    t = np.arange(n) / RATE
    if kind in ("whoosh", "swoosh", "riser"):
        shape = np.sin(np.pi * np.clip(t / dur, 0, 1)) ** 2 if kind == "whoosh" else (
            np.linspace(1, 0, n) ** 1.5 if kind == "swoosh" else np.linspace(0, 1, n) ** 2.2)
        cut = (300 + 5000 * bright * shape) * pitch
        x = lowpass(noise(n, rng), cut) * shape
        if kind == "riser":
            f = 110 * pitch * (1 + 3 * (t / dur) ** 2)
            x += 0.3 * np.sin(2 * np.pi * np.cumsum(f) / RATE) * shape
        return x
    if kind == "pop":
        f = 520 * pitch * np.exp(-t * 18)
        return np.sin(2 * np.pi * np.cumsum(f + 180 * pitch) / RATE) * np.exp(-t * 28)
    if kind == "click":
        return lowpass(noise(n, rng), 2500 + 6000 * bright) * np.exp(-t * 260)
    if kind == "key":
        x = np.zeros(n)
        for at in times:
            i = int(at * RATE)
            if i >= n:
                continue
            m = min(n - i, int(0.06 * RATE))
            tt = np.arange(m) / RATE
            tick = lowpass(noise(m, rng), 3000 + 5000 * bright) * np.exp(-tt * 180)
            tick += 0.4 * np.sin(2 * np.pi * (1800 * pitch * rng.uniform(0.9, 1.1)) * tt) * np.exp(-tt * 300)
            x[i:i + m] += tick * rng.uniform(0.7, 1.0)
        return x
    if kind == "thud":
        f = 90 * pitch * np.exp(-t * 6) + 40 * pitch
        body = np.sin(2 * np.pi * np.cumsum(f) / RATE) * np.exp(-t * 9)
        return body + 0.25 * lowpass(noise(n, rng), 400 + 1500 * bright) * np.exp(-t * 40)
    if kind == "chime":
        f0 = 880 * pitch
        return sum(a * np.sin(2 * np.pi * f0 * k * t) * np.exp(-t * d)
                   for k, a, d in ((1, 1, 2.5), (2.76, 0.45 * bright + 0.1, 4), (5.4, 0.25 * bright, 7)))
    if kind == "sparkle":
        x = np.zeros(n)
        for _ in range(max(3, int(dur * 14))):
            i = int(rng.uniform(0, max(1, n - 2400)))
            m = min(n - i, 2400)
            tt = np.arange(m) / RATE
            x[i:i + m] += np.sin(2 * np.pi * rng.uniform(2500, 6000) * pitch * tt) * np.exp(-tt * 60) * rng.uniform(0.3, 1)
        return lowpass(x, 4000 + 8000 * bright)
    raise ValueError(kind)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--kind", choices=KINDS)
    ap.add_argument("--out")
    ap.add_argument("--dur", type=float, help="seconds (key: the end of the last tick by default)")
    ap.add_argument("--pitch", type=float, default=1.0, help="multiplier: 0.5 an octave lower, 2 an octave higher")
    ap.add_argument("--bright", type=float, default=0.5, help="0 dark and soft, 1 bright and airy")
    ap.add_argument("--gain", type=float, default=-6.0, help="peak level in dBFS")
    ap.add_argument("--times", help="key: comma-separated seconds, one tick each")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--list", action="store_true")
    a = ap.parse_args()
    if a.list:
        print("\n".join(KINDS))
        return
    if not (a.kind and a.out):
        sys.exit("sfx: give --kind and --out (or --list)")
    import numpy as np
    times = [float(x) for x in (a.times or "0").split(",") if x.strip()]
    dur = a.dur or (max(times) + 0.15 if a.kind == "key" else {"pop": 0.25, "click": 0.08, "thud": 0.7, "chime": 1.6,
                                                                 "sparkle": 0.9, "riser": 1.5}.get(a.kind, 0.6))
    rng = np.random.default_rng(a.seed)
    mono = synth(a.kind, dur, a.pitch, min(1.0, max(0.0, a.bright)), rng, times)
    fade = min(len(mono) // 4, int(0.004 * RATE))
    if fade:
        mono[:fade] *= np.linspace(0, 1, fade)
        mono[-fade:] *= np.linspace(1, 0, fade)
    peak = float(np.max(np.abs(mono))) or 1.0
    mono = mono / peak * 10 ** (a.gain / 20)
    # a little width: the right channel a few samples later
    right = np.concatenate([np.zeros(12), mono[:-12]]) if len(mono) > 12 else mono
    pcm = (np.stack([mono, right], axis=1) * 32767).astype("<i2")
    out = Path(a.out).expanduser()
    out.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(out), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(pcm.tobytes())
    print(f"{out}: {a.kind}, {dur:.2f} s, peak {a.gain:g} dBFS, 48 kHz stereo")


if __name__ == "__main__":
    main()
