"""Where everything is: the repository, the installed tools, and a video's folder with its files.

A tool imports this module before any installed package: whichever python3 started it, it goes on in the tools' own Python, with the
packages installed there and no others."""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
ROOM = 45_000      # bytes: of a longer answer the executor's environment may cut the head
for threads in ("OPENBLAS_NUM_THREADS", "OPENCV_FOR_THREADS_NUM"):
    os.environ.setdefault(threads, "1")      # the scenes and the drawings are worked out side by side already


class Fail(Exception):
    """What stops the work, said in full to the executor."""


def root() -> Path:
    """Where tools/install_tools.sh put the programs and the fonts: REELS_ROOT, or the folder this repository
    was cloned into as tools/repo (WORKFLOW.md §2), whatever HOME is, or ~/reels."""
    if "REELS_ROOT" not in os.environ and (REPO.parent.name, REPO.name) == ("tools", "repo"):
        return REPO.parent.parent
    return Path(os.environ.get("REELS_ROOT", "~/reels")).expanduser()


def _own_python() -> None:
    venv = root() / "tools" / "venv"
    python = venv / "bin" / "python"
    others = os.environ.pop("PYTHONPATH", None)      # packages put before the tools' own
    if Path(sys.argv[0]).resolve().parent == REPO / "tools" and python.is_file() and (others or Path(sys.prefix).resolve() != venv.resolve()):
        os.execv(python, [str(python), *sys.argv])


_own_python()


def pins() -> dict[str, str]:
    """The versions and hashes of tools/pins.env."""
    lines = (REPO / "tools" / "pins.env").read_text(encoding="utf-8").splitlines()
    return dict(ln.split("=", 1) for ln in lines if "=" in ln and not ln.startswith("#"))


def program(name: str) -> str:
    """A Craft program (vectorcraft, anicraft or filmcraft) where tools/install_tools.sh put it, or in PATH."""
    exe = f"{name}-cli"
    installed = root() / "tools" / "bin" / exe
    found = str(installed) if installed.exists() else shutil.which(exe)
    if not found:
        raise Fail(f"{exe} is neither in {installed.parent} nor in PATH (tools/install_tools.sh)")
    return found


def commit() -> str:
    """The commit of this repository that its tools are at, or nothing where it is a copy without its history."""
    said = subprocess.run(["git", "-C", str(REPO), "rev-parse", "HEAD"], capture_output=True, text=True) if (REPO / ".git").exists() else None
    return said.stdout.strip() if said and not said.returncode else ""


def whole(file: Path, text: str) -> None:
    """Writes a file that the work goes on from, in one step: what stops the tool leaves the old one or the new one."""
    (part := file.with_name(f"{file.name}.part")).write_text(text, encoding="utf-8")
    part.replace(file)


# ---------- a video's folder (WORKFLOW.md §2) ----------

def video(path) -> Path:
    """The video folder a path lies in, or that has this name in videos/: the nearest one with its 00-state.md or its script/. Never
    in here."""
    p = Path(path).expanduser()
    p = next((x for x in (p, root() / p, root() / "videos" / p) if x.exists()), p).resolve()
    found = next((d for d in (p, *p.parents) if (d / "00-state.md").is_file() or (d / "script").is_dir()), None)
    if not found:
        raise Fail(f"{p} is in no video folder, the one with 00-state.md and script/ (WORKFLOW.md §2)")
    if found.is_relative_to(REPO):
        raise Fail(f"{found}: a video's files stay outside the repository (WORKFLOW.md §2)")
    return found


def version(path: Path) -> int:
    """The number of an output: 3 for script-v3.md or board-v3.png."""
    m = re.search(r"(?:^|-)v(\d+)$", path.stem)
    return int(m.group(1)) if m else 0


def newest(folder: Path, stem: str, suffix: str = ".md") -> Path:
    """The highest version of an output: script-v3.md over script-v2.md."""
    found = [p for p in folder.glob(f"{stem}-v*{suffix}") if re.fullmatch(rf"{re.escape(stem)}-v\d+", p.stem)]
    if not found:
        raise Fail(f"no {stem}-v<k>{suffix} in {folder}")
    return max(found, key=version)


def listed(text: str | None) -> list[str]:
    """What an option names between its commas: S04,S07."""
    return list(dict.fromkeys(x.strip() for x in (text or "").split(",") if x.strip()))


def main(run) -> None:
    """Runs a tool: what stops it is one line, and exit 1 says that it did not pass."""
    try:
        sys.exit(run() or 0)
    except Fail as e:
        sys.stdout.flush()
        sys.exit(f"FAIL {e}")
