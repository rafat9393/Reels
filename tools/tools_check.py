#!/usr/bin/env python3
"""Every tool the reel is made with, checked by a real call: at the start of a stage, and after an install.

  python3 tools/tools_check.py                 # all of them
  python3 tools/tools_check.py --stage 06      # what stage 06 needs

The Craft programs answer with their pinned version and start their MCP server; Pillow joins Arabic letters; an SVG is drawn; the fonts
are the pinned files; the icon libraries are at their pinned commits, and indexed; ffmpeg and ffprobe run.
FAIL (exit 1): one of them is missing or is not the pinned one, so the stage stops: bash tools/install_tools.sh.
"""
from __future__ import annotations

import argparse
import subprocess
import sys
import tempfile
from pathlib import Path

from lib import paths

STAGES = {"01": ["python"], "02": ["python", "pillow", "fonts", "ffmpeg"], "03": ["python", "pillow", "svg", "libraries", "vectorcraft"], "04": ["python", "pillow", "svg", "vectorcraft", "anicraft"],
          "05": ["python", "pillow", "svg", "fonts"], "06": ["python", "pillow", "anicraft", "ffmpeg"], "07": ["python", "pillow", "anicraft", "ffmpeg"],
          "08": ["python", "pillow", "filmcraft", "ffmpeg"]}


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
    if sys.version_info < (3, 12) or Path(sys.prefix).resolve() != (paths.root() / "tools" / "venv").resolve():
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


def libraries() -> str:
    from lib import libraries as libs
    if missing := [n for n in libs.LOCAL if not libs.at_its_commit(n)]:
        raise paths.Fail(f"not at their pinned commits: {', '.join(missing)}")
    if not libs.INDEX.is_file():
        raise paths.Fail("not indexed (vectors.py index)")
    return f"{len(libs.LOCAL)}, {sum(1 for _ in libs.INDEX.open(encoding='utf-8'))} icons"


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


CHECKS = {"python": python, "pillow": pillow, "svg": svg, "fonts": fonts, "libraries": libraries, "ffmpeg": ffmpeg,
          **{name: lambda name=name: craft(name) for name in ("vectorcraft", "anicraft", "filmcraft")}}


def run() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--stage", choices=sorted(STAGES))
    a = ap.parse_args()
    fails = 0
    for name in STAGES.get(a.stage, CHECKS):
        try:
            print(f"ok    {name}: {CHECKS[name]()}")
        except (paths.Fail, ImportError) as e:
            print(f"FAIL  {name}: {e}")
            fails += 1
    print(f"Result: {'FAIL' if fails else 'PASS'} ({fails} fail)" + (": bash tools/install_tools.sh" if fails else ""))
    return 1 if fails else 0


if __name__ == "__main__":
    paths.main(run)
