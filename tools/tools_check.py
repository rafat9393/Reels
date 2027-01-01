#!/usr/bin/env python3
"""Every tool the reel is made with, checked by a real call after an install, and by stage.py when it opens a stage.

  python3 tools/tools_check.py                 # all that is installed
  python3 tools/tools_check.py --stage 04      # what stage 04 needs

The Craft programs answer with their pinned version and start their MCP server; Pillow joins Arabic letters; an SVG is drawn; the fonts
are the pinned files; ffmpeg and ffprobe run. Stages 02 to 05 need GEMINI_API_KEY in the environment too.
FAIL (exit 1): one of them is missing or is not the pinned one, so the stage stops: bash tools/install_tools.sh. Only Rafat has the key.
"""
from __future__ import annotations

import argparse
import subprocess
import sys
import tempfile
from pathlib import Path

from lib import judge, paths

STAGES = {"01": ["python", "pillow", "fonts"], "02": ["python", "pillow", "svg", "fonts", "ffmpeg", "judge"],
          "03": ["python", "pillow", "svg", "fonts", "vectorcraft", "anicraft", "judge"], "04": ["python", "pillow", "anicraft", "ffmpeg", "judge"],
          "05": ["python", "pillow", "anicraft", "ffmpeg", "judge"], "06": ["python", "pillow", "filmcraft", "ffmpeg"]}


def first_line(*argv: str) -> str:
    try:
        ran = subprocess.run(argv, capture_output=True, text=True, timeout=120)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise paths.Fail(f"{argv[0]}: {e}") from e
    if ran.returncode:
        raise paths.Fail(f"{' '.join(argv)}: {ran.stderr.strip()[:200]}")
    return (ran.stdout.splitlines() or [""])[0]


def pinned(package: str, found: str, name: str) -> str:
    want = paths.pins()[name]
    if found != want:
        raise paths.Fail(f"{package} {found}, not the pinned {want}")
    return f"{package} {found}"


def python() -> str:
    if sys.version_info < (3, 11) or Path(sys.prefix).resolve() != (paths.root() / "tools" / "venv").resolve():
        raise paths.Fail(f"the tools' own Python is not in {paths.root() / 'tools' / 'venv'}")
    return sys.version.split()[0]


def pillow() -> str:
    import numpy
    import PIL
    from PIL import features
    if not features.check("raqm"):
        raise paths.Fail("Pillow without libraqm: Arabic would come out unjoined")
    return f"{pinned('Pillow', PIL.__version__, 'PILLOW_VERSION')} with raqm, {pinned('numpy', numpy.__version__, 'NUMPY_VERSION')}"


def svg() -> str:
    import cairosvg
    from lib.svg import draw
    red = draw(b'<svg xmlns="http://www.w3.org/2000/svg" width="4" height="4"><rect width="4" height="4" fill="#f00"/></svg>', 4).getpixel((2, 2))
    if red != (255, 0, 0, 255):
        raise paths.Fail(f"cairosvg drew {red} for red")
    return pinned("cairosvg", cairosvg.__version__, "CAIROSVG_VERSION")


def fonts() -> str:
    from lib.cards import FILES, font_file
    return ", ".join(font_file(family).name for family in FILES)


def craft(name: str) -> str:
    from lib.mcp import Session
    exe = paths.program(name)
    said = pinned(name, first_line(exe, "--version").split()[-1], f"{name.upper()}_VERSION")
    with tempfile.TemporaryDirectory() as tmp:
        roots = ["--automation-read-root", tmp, "--automation-write-root", tmp]
        session = Session([exe, "mcp", *{"vectorcraft": ["--headless", *roots], "anicraft": roots, "filmcraft": []}[name]], 120)
        try:
            return f"{said}, its MCP server answers with {len(session.tools())} tools"
        finally:
            session.close()


def ffmpeg() -> str:
    return "; ".join(first_line(x, "-version").split(" Copyright")[0] for x in ("ffmpeg", "ffprobe"))


def key() -> str:
    if not judge.key():
        raise paths.Fail(judge.NO_KEY)
    return f"{judge.KEY} is there"


CHECKS = {"python": python, "pillow": pillow, "svg": svg, "fonts": fonts, "ffmpeg": ffmpeg,
          **{name: lambda name=name: craft(name) for name in ("vectorcraft", "anicraft", "filmcraft")}}


def check(stage: str | None = None) -> int:
    fails = []
    for name in STAGES.get(stage, CHECKS):
        try:
            print(f"ok {name}: {key() if name == 'judge' else CHECKS[name]()}")
        except (paths.Fail, ImportError) as e:
            print(f"FAIL {name}: {e}")
            fails.append(name)
    print(f"Result: {'FAIL' if fails else 'PASS'} ({len(fails)} fail)" + (": bash tools/install_tools.sh" if fails not in ([], ["judge"]) else ""))
    return 1 if fails else 0


def run() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--stage", choices=sorted(STAGES))
    return check(ap.parse_args().stage)


if __name__ == "__main__":
    paths.main(run)
