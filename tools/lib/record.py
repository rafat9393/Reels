"""What the tools write down for the executor, in the video's folder.

learned.md   every command a Craft program refused and what worked in its place: a tool adds a row when a command is refused,
             and fills its "ما نجح" when the same command next passes. The executor adds what it found by itself. It is read
             before any work in a Craft program (WORKFLOW.md §7), so a command refused once is not tried again. It is there
             from the first run: an empty table says that nothing was refused.
time.log     one line for every run of a tool on the video's files: when it started, how long it took and how it ended. The
             gaps between the lines are the executor's own time.
made.json    what each output of a stage said when a tool first showed it, or a check first passed it, and what it says now. From it the
             end block tells Rafat what was changed after it was seen, and what is as it was first made (tools/stage.py, facts)."""
from __future__ import annotations

import fcntl
import hashlib
import json
import re
import time
from pathlib import Path

from lib import paths

HEAD = ("# ما رُفض وما نجح مكانه\n\n"
        "تكتب الأدوات سطرًا لكل أمر رفضه برنامج Craft، ويضيف المنفذ بالأعمدة نفسها كل خطوة في مهارة أو بطاقة أو أداة لم تعمل كما كُتبت.\n\n"
        "| البرنامج | الأمر | ما رُفض | الرسالة | ما نجح | أين |\n|---|---|---|---|---|---|\n")
TOP = HEAD.splitlines()[-2]      # the tools' table; what the executor wrote around it, another table too, stays as it is
OPEN = "—"   # «ما نجح» until the command passes
LONG = 400


def log_time(video: Path, what: str, started: float, ok: bool) -> None:
    if not (video / "learned.md").is_file():
        (video / "learned.md").write_text(HEAD, encoding="utf-8")
    with (video / "time.log").open("a", encoding="utf-8") as fh:
        fh.write(f"{time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(started))}  {time.time() - started:6.1f} s  "
                 f"{'ok  ' if ok else 'FAIL'}  {what}\n")


def timed(video: Path, what: str, run, *args) -> int:
    """A tool's run on a video, as one line of time.log. `run` answers 0 when it passed."""
    began, code = time.time(), 1
    try:
        code = run(*args) or 0
        return code
    finally:
        log_time(video, what, began, not code)


def _cell(v) -> str:
    text = v if isinstance(v, str) else json.dumps(v, ensure_ascii=False, separators=(",", ":"))
    text = " ".join(text.split()).replace("|", "¦")
    return text if len(text) <= LONG else text[:LONG] + "…"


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
    paths.whole(video / "learned.md", "\n".join([*above, *("| " + " | ".join(r) + " |" for r in rows), *under]) + "\n")


def _same(message: str) -> str:
    return re.sub(r"[\d.]+", "#", message)


def failed(video: Path, program: str, command: str, params, message: str, where: str) -> None:
    """A command the program refused; the same command refused for the same reason has one row."""
    (above, rows, under), new = _rows(video), [program, command, _cell(params), _cell(message), OPEN, where]
    if not any(r[:2] == new[:2] and _same(r[3]) == _same(new[3]) for r in rows):
        _write(video, above, [*rows, new], under)


def passed(video: Path, program: str, where: str, steps: list[tuple[str, object]]) -> None:
    """A run that passed at `where`, with the commands it ran: each open row of that place takes the parameters its
    command passed with, and a row whose command the run no longer holds is closed too."""
    (above, rows, under), changed = _rows(video), False
    for r in rows:
        if (r[0], r[4], r[5]) != (program, OPEN, where):
            continue
        keys = set(re.findall(r'"(\w+)":', r[2]))
        missing = lambda p: keys - set(re.findall(r'"(\w+)":', p))
        same = sorted((_cell(p) for c, p in steps if c == r[1] and _cell(p) != r[2]), key=lambda p: len(missing(p)))      # the closest in shape first
        if same:
            gone = sorted(missing(same[0]))
            r[4], changed = (f"بلا {'، '.join(gone)}: " if gone else "") + same[0], True
        else:
            r[4], changed = "نجح العمل بلا هذا الأمر", True
    if changed:
        _write(video, above, rows, under)


# ---------- what was changed after it was seen ----------

def steps(file: Path) -> str:
    """A script of one line a step, without its comments."""
    return "\n".join(x.strip() for x in file.read_text(encoding="utf-8").splitlines() if x.strip() and not x.lstrip().startswith("#"))


def in_hand(video: Path) -> tuple[str, int]:
    """The stage in hand, and the version of its output, as the state says them."""
    file = video / "00-state.md"
    said = dict(re.findall(r"^(stage_current|output_version):\D*(\d+)", file.read_text(encoding="utf-8") if file.is_file() else "", flags=re.M))
    return said.get("stage_current", ""), int(said.get("output_version", 1))


def short(said: str | bytes) -> str:
    return hashlib.sha256(said.encode() if isinstance(said, str) else said).hexdigest()[:16]


def made(video: Path, stages: tuple[str, ...], kind: str, now: dict[str, dict[str, str | bytes]]) -> None:
    """Keeps what these outputs say now, each by its name and with what is told apart in it, {"S03": {"motion": …, "text": …}}, and what they
    said the first time in this version of the stage. In another stage than these it keeps nothing."""
    stage, version = in_hand(video)
    if stage not in stages:
        return
    with (video / "made.json").open("a+", encoding="utf-8") as fh:
        fcntl.flock(fh, fcntl.LOCK_EX)      # scenes may be built side by side
        fh.seek(0)
        whole = json.loads(fh.read() or "{}")
        kept = whole.setdefault(stage, {}).setdefault(str(version), {}).setdefault(kind, {})
        for name, ways in now.items():
            said = {way: short(x) for way, x in ways.items()}
            kept[name] = {"first": {**said, **kept.get(name, {}).get("first", {})}, "now": said}      # what it says of a thing for the first time is first too
        fh.seek(0)
        fh.truncate()
        fh.write(json.dumps(whole, ensure_ascii=False, indent=1))


def kept(video: Path, stage: str, version: int, kind: str) -> dict[str, dict]:
    """The outputs of a kind in a version of a stage, each with what it said first and what it said last, short."""
    file = video / "made.json"
    return json.loads(file.read_text(encoding="utf-8")).get(stage, {}).get(str(version), {}).get(kind, {}) if file.is_file() else {}


def changed(video: Path, stage: str, version: int, kind: str) -> dict[str, dict[str, bool]]:
    """Of the outputs of a kind that were kept, whether each thing told apart in them is not as it was: when it was first shown, or, in a later
    version, in the one before it, which Rafat saw."""
    now, before = (kept(video, stage, v, kind) for v in (version, version - 1))
    out = {}
    for name in {**before, **now}:
        old, new = before[name]["now"] if name in before else now[name]["first"], (now.get(name) or before[name])["now"]
        out[name] = {way: said not in old.values() for way, said in new.items()}      # a line of the script may only have another number
    return out
