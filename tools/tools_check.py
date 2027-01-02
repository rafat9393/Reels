#!/usr/bin/env python3
"""Every tool the reel is made with, checked by a real call after an install, and by stage.py when it opens a stage.

  python3 tools/tools_check.py                 # all that is installed
  python3 tools/tools_check.py --stage 04      # what stage 04 needs

The Craft programs answer with their pinned version and start their MCP server; the packages are those of packages.txt; the fonts are the
pinned files; ffmpeg and ffprobe run. Stages 02 to 05 need GEMINI_API_KEY in the environment too.
FAIL (exit 1): one of them is missing or is not the pinned one, so the stage stops: bash tools/install_tools.sh. Only Rafat has the key.
"""
from __future__ import annotations

import argparse
import functools
import re
import subprocess
import sys
import tempfile
from importlib import metadata
from pathlib import Path

from lib import judge, paths

CRAFT = {"03": ("vectorcraft", "anicraft"), "04": ("anicraft",), "05": ("anicraft",), "06": ("filmcraft",)}      # what each stage starts of these; all the rest is checked always


def first_line(*argv: str) -> str:
    try:
        ran = subprocess.run(argv, capture_output=True, text=True, timeout=120)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise paths.Fail(f"{argv[0]}: {e}") from e
    if ran.returncode:
        raise paths.Fail(f"{' '.join(argv)}: {ran.stderr.strip()[:200]}")
    return (ran.stdout.splitlines() or [""])[0]


def python() -> str:
    if sys.version_info < (3, 11) or Path(sys.prefix).resolve() != (paths.root() / "tools" / "venv").resolve():
        raise paths.Fail(f"the tools' own Python is not in {paths.root() / 'tools' / 'venv'}")
    return sys.version.split()[0]


def packages() -> str:
    """Each of packages.txt, at its version; and what two of them do: Arabic letters joined, and an SVG drawn."""
    from PIL import features
    from lib.svg import draw
    want = dict(re.findall(r"^([\w.-]+)==([^\s;]+)", (paths.REPO / "tools" / "packages.txt").read_text(encoding="utf-8"), flags=re.M))
    if other := [f"{name} {found or 'is missing'}, not the pinned {at}" for name, at in want.items() if (found := installed(name)) != at]:
        raise paths.Fail("; ".join(other))
    if not features.check("raqm"):
        raise paths.Fail("Pillow without libraqm: Arabic would come out unjoined")
    red = draw(b'<svg xmlns="http://www.w3.org/2000/svg" width="4" height="4"><rect width="4" height="4" fill="#f00"/></svg>', 4).getpixel((2, 2))
    if red != (255, 0, 0, 255):
        raise paths.Fail(f"cairosvg drew {red} for red")
    return f"{len(want)} of packages.txt"


def installed(package: str) -> str | None:
    try:
        return metadata.version(package)
    except metadata.PackageNotFoundError:
        return None


def fonts() -> str:
    from lib.cards import FILES, font_file
    return ", ".join(font_file(family).name for family in FILES)


def craft(name: str) -> str:
    from lib.mcp import Session
    exe = paths.program(name)
    said, want = first_line(exe, "--version").split()[-1], paths.pins()[f"{name.upper()}_VERSION"]
    if said != want:
        raise paths.Fail(f"{name} {said}, not the pinned {want}")
    with tempfile.TemporaryDirectory() as tmp:
        roots = ["--automation-read-root", tmp, "--automation-write-root", tmp]
        session = Session([exe, "mcp", *{"vectorcraft": ["--headless", *roots], "anicraft": roots, "filmcraft": []}[name]], 120)
        try:
            return f"{name} {said}, its MCP server answers with {len(session.tools())} tools"
        finally:
            session.close()


def ffmpeg() -> str:
    return "; ".join(first_line(x, "-version").split(" Copyright")[0] for x in ("ffmpeg", "ffprobe"))


def key() -> str:
    if not judge.key():
        raise paths.Fail(judge.NO_KEY)
    return f"{judge.KEY} is there"


def check(stage: str | None = None) -> int:
    asked = [("python", python), ("packages", packages), ("fonts", fonts), ("ffmpeg", ffmpeg)]
    asked += [(name, functools.partial(craft, name)) for name in (CRAFT.get(stage, ()) if stage else ("vectorcraft", "anicraft", "filmcraft"))]
    asked += [("judge", key)] if stage in ("02", "03", "04", "05") else []
    fails = []
    for name, one in asked:
        try:
            print(f"ok {name}: {one()}")
        except (paths.Fail, ImportError) as e:
            print(f"FAIL {name}: {e}")
            fails.append(name)
    print(f"Result: {'FAIL' if fails else 'PASS'} ({len(fails)} fail)" + (": bash tools/install_tools.sh" if fails not in ([], ["judge"]) else ""))
    return 1 if fails else 0


def run() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--stage", choices=("01", "02", "03", "04", "05", "06"))
    return check(ap.parse_args().stage)


if __name__ == "__main__":
    paths.main(run)
