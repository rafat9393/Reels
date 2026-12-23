#!/usr/bin/env python3
"""Tool check by real calls (WORKFLOW.md §3.1): one row per tool, ready to paste into the state file.

    python3 tools/tools_check.py                      # every tool
    python3 tools/tools_check.py --stage 06           # only the tools stage 06 needs
    python3 tools/tools_check.py --root ~/reels       # where tools/install_tools.sh put them

Each check is a real call, never a guess: AniCraft's and FilmCraft's MCP servers are started and answer initialize and
tools/list through tools/mcp_call.py (--headless only for VectorCraft; AniCraft and FilmCraft reject it); Pillow shapes Arabic with libraqm; an SVG is rendered; each font is hashed against
rules/ARABIC-TEXT.md §2; the vector libraries are counted; ffmpeg and ffprobe print their versions.
Exit code 0 when every checked tool is there, 1 otherwise: a stage whose tool is missing stops.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
FONTS = {"Cairo[slnt,wght].ttf": "667c987182391c91f4e57a2f455b1794fb5e3ee6ca4ef3383e86bb690fa9c964",
         "ReadexPro[HEXP,wght].ttf": "268bba7e1e8f3b14d798b3fb0e40ebaa3fc39308c9ac0020e2faf6df181cc30e"}
STAGES = {"01": ["python", "git"], "02": ["python", "ffmpeg"], "03": ["python", "svg", "pillow", "libraries", "git"],
          "04": ["vectorcraft", "python", "svg", "pillow"], "05": ["pillow", "fonts", "svg", "numpy"],
          "06": ["anicraft", "pillow", "svg", "numpy", "ffmpeg"], "07": ["anicraft", "pillow", "svg", "numpy", "ffmpeg"],
          "08": ["filmcraft", "ffmpeg", "numpy"]}
ORDER = ["python", "git", "pillow", "numpy", "svg", "fonts", "libraries", "vectorcraft", "anicraft", "filmcraft", "ffmpeg"]


def run(argv, timeout=120):
    try:
        r = subprocess.run(argv, capture_output=True, text=True, timeout=timeout)
        return r.returncode == 0, (r.stdout + r.stderr).strip()
    except (OSError, subprocess.TimeoutExpired) as e:
        return False, str(e)


def find(exe, root):
    cand = root / "tools" / "bin" / exe
    return str(cand) if cand.exists() else shutil.which(exe)


def mcp_check(server):
    ok, out = run([sys.executable, str(HERE / "mcp_call.py"), "check", "--server", server], timeout=180)
    first = out.splitlines()[-1] if out else ""
    return ok, first[:160]


def check(tool, root):
    if tool == "python":
        ok = sys.version_info >= (3, 12)
        return ok, sys.version.split()[0] + ("" if ok else ": the tools run in tools/venv, Python 3.12 or newer (WORKFLOW.md §6)")
    if tool == "git":
        ok, out = run(["git", "--version"])
        return ok, out
    if tool == "pillow":
        try:
            from PIL import Image, ImageDraw, ImageFont, features, __version__
        except ImportError:
            return False, "Pillow not installed"
        if not features.check("raqm"):
            return False, f"Pillow {__version__} without libraqm: Arabic would be unjoined"
        return True, f"Pillow {__version__} with raqm {features.version('raqm')}"
    if tool == "numpy":  # tools/backgrounds.py, and the look and cut checks of tools/media_check.py
        try:
            import numpy  # type: ignore
        except ImportError:
            return False, "numpy not installed (tools/install_tools.sh)"
        return True, f"numpy {numpy.__version__}"
    if tool == "svg":
        svg = b'<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10"><rect width="10" height="10" fill="#f00"/></svg>'
        try:
            import cairosvg  # type: ignore
            png = cairosvg.svg2png(bytestring=svg)
            return png[:4] == b"\x89PNG", f"cairosvg {cairosvg.__version__}: rendered a test SVG"
        except ImportError:
            exe = shutil.which("rsvg-convert")
            if not exe:
                return False, "no cairosvg and no rsvg-convert"
            r = subprocess.run([exe], input=svg, capture_output=True)
            return r.returncode == 0 and r.stdout[:4] == b"\x89PNG", "rsvg-convert: rendered a test SVG"
    if tool == "fonts":
        d = root / "tools" / "fonts"
        rows = []
        for name, sha in FONTS.items():
            p = d / name
            if not p.is_file():
                return False, f"missing {p}"
            if hashlib.sha256(p.read_bytes()).hexdigest() != sha:
                return False, f"{name}: sha256 differs from rules/ARABIC-TEXT.md §2"
            rows.append(name.split("[")[0])
        return True, f"{', '.join(rows)} in {d}, sha256 match"
    if tool == "libraries":
        base = root / "library-src"
        idx = base / "index.jsonl"
        libs = json.loads((HERE / "libraries.json").read_text())["local"]
        missing = [n for n, l in libs.items() if not (base / n / ".reels-commit").is_file()
                   or (base / n / ".reels-commit").read_text().strip() != l["commit"]]
        if missing:
            return False, f"not fetched at the pinned commit: {', '.join(missing)} (vectors.py fetch-libs)"
        if not idx.is_file():
            return False, "no index (vectors.py index)"
        n = sum(1 for _ in idx.open(encoding="utf-8"))
        return True, f"{len(libs)} libraries at their pinned commits, {n} indexed entries"
    if tool in ("vectorcraft", "anicraft", "filmcraft"):
        exe = find(f"{tool}-cli", root)
        if not exe:
            return False, f"{tool}-cli not found (tools/install_tools.sh)"
        ok, ver = run([exe, "--version"])
        if not ok:
            return False, f"{exe} --version failed: {ver[:120]}"
        tmp = Path(tempfile.mkdtemp(prefix=f"{tool}-check-"))
        # Only VectorCraft takes --headless; AniCraft and FilmCraft run without a window by default and reject the flag.
        headless = " --headless" if tool == "vectorcraft" else ""
        roots = f" --automation-read-root {tmp} --automation-write-root {tmp}" if tool in ("vectorcraft", "anicraft") else ""
        server = f"{exe} mcp{headless}{roots}"
        ok, out = mcp_check(server)
        shutil.rmtree(tmp, ignore_errors=True)
        return ok, f"{ver.splitlines()[0]}; MCP: {out}"
    if tool == "ffmpeg":
        a, va = run(["ffmpeg", "-version"])
        b, vb = run(["ffprobe", "-version"])
        return a and b, (va.splitlines()[0] if a else "ffmpeg missing") + "; " + (vb.splitlines()[0] if b else "ffprobe missing")
    return False, "unknown tool"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--stage", choices=sorted(STAGES))
    ap.add_argument("--root", default=os.environ.get("REELS_ROOT", "~/reels"))
    a = ap.parse_args()
    root = Path(a.root).expanduser()
    tools = STAGES[a.stage] if a.stage else ORDER
    stamp = time.strftime("%Y-%m-%d %H:%M")
    bad = 0
    print("| الأداة | النتيجة | التفاصيل | التاريخ |\n|---|---|---|---|")
    for t in tools:
        ok, msg = check(t, root)
        bad += not ok
        print(f"| {t} | {'متاحة' if ok else 'غائبة'} | {msg} | {stamp} |")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
