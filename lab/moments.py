#!/usr/bin/env python3
"""Three moments of each scene of a reel side by side, always the same ones and the size that a phone shows, to count the scenes with a visible
fault: as it begins, past its middle, and as it ends.

  python3 lab/moments.py <preview or reel.mp4> <voice/timings.json> <out folder>

A scene has a fault when in one of its three someone or something
  1 stands on nothing, or is not where it can be     2 has left a piece of itself, or pulls one that is not its own
  3 is cut, holed or half seen through               4 is not of the size that its place gives it
  5 covers what is before it, or is covered by it    6 is where it was: its three moments show no change but the camera's and the text's"""
import io
import json
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageDraw

WIDE, TALL, ROW = 340, 604, 5
reel, timings, out = map(Path, sys.argv[1:])
scenes = [(sid, [s["start"] + 0.15, s["start"] + 0.55 * s["length"], s["end"] - 0.12]) for sid, s in json.loads(timings.read_text(encoding="utf-8"))["scenes"].items()]
out.mkdir(parents=True, exist_ok=True)
for k in range(0, len(scenes), ROW):
    some = scenes[k:k + ROW]
    page = Image.new("RGB", ((WIDE + 5) * len(some), (TALL + 5) * 3), "white")
    for i, (sid, when) in enumerate(some):
        for j, t in enumerate(when):
            shot = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{t:.2f}", "-i", str(reel), "-frames:v", "1", "-vf", f"scale={WIDE}:{TALL}", "-f", "image2pipe", "-c:v", "png", "-"], capture_output=True, check=True).stdout
            page.paste(Image.open(io.BytesIO(shot)), ((WIDE + 5) * i, (TALL + 5) * j))
            ImageDraw.Draw(page).text(((WIDE + 5) * i + 5, (TALL + 5) * j + 5), f"{sid} {t:.1f} s", fill="yellow")
    page.save(out / f"moments-{k // ROW + 1}.png")
print(out)
