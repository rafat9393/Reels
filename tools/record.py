"""What the tools write down for the executor, in the video's folder. Not a command.

learned.md   every command a Craft program refused and what worked in its place: craft_run.py, scene.py and mcp_call.py add
             a row when a command is refused, and fill its "ما نجح" when the same command next passes. The executor adds
             what it found by itself. It is read before any work in a Craft program (WORKFLOW.md §3.2), so a command
             refused in one scene is not tried again in the next. It is there from the first run: an empty table says that
             nothing was refused.
time.log     one line for every run of a tool on the video's files: when it started, how long it took and how it ended. The
             gaps between the lines are the executor's own time.
A tool that is given no file of a video stops and says so: nothing goes unwritten in silence.
"""
from __future__ import annotations

import contextlib
import json
import re
import sys
import time
from pathlib import Path

HEAD = ("# ما رُفض وما نجح مكانه\n\n"
        "تكتب الأدوات سطرًا لكل أمر رفضه برنامج Craft، ويضيف المنفذ بالأعمدة نفسها كل خطوة في مهارة أو بطاقة أو أداة لم تعمل كما كُتبت.\n\n"
        "| البرنامج | الأمر | ما رُفض | الرسالة | ما نجح | أين |\n|---|---|---|---|---|---|\n")
OPEN = "—"   # «ما نجح» until the command passes
LONG = 400
NAMES = {"anicraft": "AniCraft", "vectorcraft": "VectorCraft", "filmcraft": "FilmCraft"}


def _program(name: str) -> str:
    """One name for a program, whichever tool ran it."""
    return next((v for k, v in NAMES.items() if name.lower().startswith(k)), name)


def video_root(path: Path) -> Path:
    """The video folder a path lies in: the nearest one above it that holds .video-id, or the script every video has."""
    p = Path(path).expanduser().resolve()
    found = next((d for d in (p, *p.parents) if (d / ".video-id").is_file() or (d / "script").is_dir()), None)
    if not found:
        sys.exit(f"FAIL {p} is in no video folder, the one that holds .video-id and script/ (WORKFLOW.md §2)")
    return found


def log_time(video: Path, what: str, started: float, ok: bool) -> None:
    if not (video / "learned.md").is_file():
        (video / "learned.md").write_text(HEAD, encoding="utf-8")
    with (video / "time.log").open("a", encoding="utf-8") as fh:
        fh.write(f"{time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(started))}  {time.time() - started:6.1f} s  "
                 f"{'ok  ' if ok else 'FAIL'}  {what}\n")


@contextlib.contextmanager
def timed(path: Path, what: str):
    """A tool's run on the files of the video `path` lies in, as one line of time.log."""
    video, began, ok = video_root(path), time.time(), False
    try:
        yield
        ok = True
    except SystemExit as e:
        ok = not e.code
        raise
    finally:
        log_time(video, what, began, ok)


def _cell(v) -> str:
    text = v if isinstance(v, str) else json.dumps(v, ensure_ascii=False, separators=(",", ":"))
    text = " ".join(text.split()).replace("|", "¦")
    return text if len(text) <= LONG else text[:LONG] + "…"


TOP = HEAD.splitlines()[-2]      # the tools' table; what the executor wrote around it, another table too, stays as it is


def _rows(video: Path) -> tuple[list[str], list[list[str]], list[str]]:
    """learned.md as the lines up to the tools' table, that table's rows, and the lines after it."""
    f = video / "learned.md"
    lines = (f.read_text(encoding="utf-8") if f.is_file() else HEAD).splitlines()
    if TOP not in lines:
        lines += ["", *HEAD.splitlines()[-2:]]
    first = lines.index(TOP) + 2
    last = next((i for i in range(first, len(lines)) if not lines[i].startswith("|")), len(lines))
    cells = [[c.strip() for c in ln.strip().strip("|").split("|")] for ln in lines[first:last]]
    return lines[:first], [(c + [""] * 6)[:6] for c in cells], lines[last:]


def _write(video: Path, above: list[str], rows: list[list[str]], under: list[str]) -> None:
    (video / "learned.md").write_text("\n".join([*above, *("| " + " | ".join(r) + " |" for r in rows), *under]) + "\n", encoding="utf-8")


def _same(message: str) -> str:
    return re.sub(r"[\d.]+", "#", message)


def failed(video: Path, program: str, command: str, params, message: str, where: str) -> None:
    """A command the program refused; the same command refused for the same reason has one row."""
    (above, rows, under), new = _rows(video), [_program(program), command, _cell(params), _cell(message), OPEN, where]
    if not any(r[0] == new[0] and r[1] == command and _same(r[3]) == _same(new[3]) for r in rows):
        _write(video, above, [*rows, new], under)


def passed(video: Path, program: str, where: str, steps: list[tuple[str, object]], whole: bool = True) -> None:
    """A run that passed at `where`, with the commands it ran: each open row of that place takes the parameters its
    command passed with, and a row whose command the run no longer holds is closed too, unless the run is not the whole
    work of that place (one call over MCP)."""
    (above, rows, under), changed = _rows(video), False
    for r in rows:
        if r[0] == _program(program) and r[4] == OPEN and r[5] == where:
            same = [_cell(p) for c, p in steps if c == r[1] and _cell(p) != r[2]]
            keys = set(re.findall(r'"(\w+)":', r[2]))
            missing = lambda p: keys - set(re.findall(r'"(\w+)":', p))
            same.sort(key=lambda p: len(missing(p)))      # the closest in shape first
            if same and missing(same[0]):
                same[0] = f"بلا {'، '.join(sorted(missing(same[0])))}: {same[0]}"
            if same or whole:
                r[4], changed = (same[0] if same else "نجح العمل بلا هذا الأمر"), True
    if changed:
        _write(video, above, rows, under)
