#!/usr/bin/env python3
"""Take in Rafat's voice-over and its timing file, both as he sent them to <video>/voice/, and work out when each line starts and
ends (stage 02).

  python3 tools/voice_check.py <video>

  --audio, --timings   which files of voice/ to read, when it holds more than one of a kind; kept until another file comes

The timing file: SRT or WebVTT; or a CSV, TSV or markdown table with a header, holding start and end (seconds, mm:ss.ms or
hh:mm:ss.ms) and a line id or the text (id/المعرف، start/البداية، end/النهاية، text/النص). A cue that starts with a line id
(L01-02) is matched by it; otherwise the cues follow the script, one a line, each checked by the words it shares with its line.

The voice is never cut, stretched or re-timed.

Writes voice/timings.json when everything passes, to which script_check.py --scenes adds the scenes, and voice/voice-check.txt.

FAIL (exit 1; there is no timings.json then): a line with no cue, or cues without ids that are not as many as the lines; a cue
that shares under a third of its line's words; a cue that ends before it starts, comes out of order, overlaps the next by over
0.1 s, or ends after the audio; times that are not where the lines are heard; a voice outside 60–100 s.
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import shlex
from collections import Counter
from pathlib import Path

from lib import paths, record      # paths goes on in the tools' own Python, so it comes before what needs its packages
from lib import cards
from lib.frame import SECONDS
from lib.media import duration, off_by
from lib.script import LINE, Script, cells, shown, words

AUDIO = (".wav", ".mp3", ".m4a", ".aac", ".flac", ".ogg", ".opus", ".aif", ".aiff")
TIMINGS = (".srt", ".vtt", ".csv", ".tsv", ".md", ".txt")
OWN = ("timings.json", "voice-check.txt")      # what this writes
COLUMNS = {"id": "id", "المعرف": "id", "المعرّف": "id", "line": "id", "start": "start", "البداية": "start", "from": "start",
           "end": "end", "النهاية": "end", "to": "end", "text": "text", "النص": "text"}


def the_one(folder: Path, kinds: tuple, named: str | None, what: str, command: str) -> Path:
    if named:
        found = [p for p in [folder / Path(named).name] if p.is_file()]
    else:
        found = [p for p in sorted(folder.glob("*")) if p.suffix.lower() in kinds and p.name not in OWN]
    if len(found) != 1:
        raise paths.Fail(f"{folder} holds {'several' if found else 'no'} {what}s" + ("; the one of this recording:" if found else f" ({', '.join(kinds)})")
                         + "".join(f"\npython3 tools/voice_check.py {folder.parent}{command} {shlex.quote(p.name)}" for p in found))
    return found[0]


# ---------- the timing file ----------

def seconds(t: str, where: str) -> float:
    parts = t.strip().replace(",", ".").split(":")
    if len(parts) > 3 or not all(re.fullmatch(r"\d+(\.\d+)?", p) for p in parts):
        raise paths.Fail(f"{where}: {t.strip()!r} is not a time (seconds, mm:ss.ms or hh:mm:ss.ms)")
    total = 0.0
    for p in parts:
        total = total * 60 + float(p)
    return total


def subtitles(raw: str) -> list[dict]:
    cues, cur = [], None
    for n, line in enumerate(raw.splitlines(), 1):
        if m := re.match(r"\s*([\d:.,]+)\s*-->\s*([\d:.,]+)", line):
            cur = {"start": seconds(m.group(1), f"line {n}"), "end": seconds(m.group(2), f"line {n}"), "id": "", "text": ""}
            cues.append(cur)
        elif not line.strip():
            cur = None
        elif cur and not (line.strip().isdigit() and cur["text"]):      # the next cue's number
            cur["text"] = f"{cur['text']} {line.strip()}".strip()
    return cues


def rows(raw: str) -> list[dict]:
    if raw.lstrip().startswith("|"):
        found = [r for r in (cells(x) for x in raw.splitlines() if x.strip().startswith("|")) if not all(re.fullmatch(r":?-+:?", c) for c in r if c)]
    else:
        first = raw.lstrip().splitlines()[0] if raw.strip() else ""
        found = list(csv.reader(raw.splitlines(), delimiter=max("\t;,", key=first.count)))
    head = [COLUMNS.get(c.strip().lower(), "") for c in found[0]] if found else []
    if "start" not in head or "end" not in head:
        raise paths.Fail("the timing table needs start and end columns (start/end or البداية/النهاية) under a header")
    cues = []
    for n, r in enumerate(found[1:], 2):
        if any(c.strip() for c in r):
            said = {"id": "", "text": "", "start": "", "end": "", **{h: r[i].strip() for i, h in enumerate(head) if h and i < len(r)}}
            cues.append({**said, "start": seconds(said["start"], f"row {n}"), "end": seconds(said["end"], f"row {n}")})
    return cues


def read_cues(file: Path) -> list[dict]:
    raw = file.read_text(encoding="utf-8-sig")
    try:
        cues = subtitles(raw) if "-->" in raw else rows(raw)
    except paths.Fail as e:
        raise paths.Fail(f"{file.name}: {e}") from e
    if not cues:
        raise paths.Fail(f"{file.name}: no timed cues in it")
    for c in cues:
        if m := LINE.match(c["id"] or c["text"]):
            c["text"] = c["text"] if c["id"] else c["text"][m.end():].strip(" :-–")
        c["id"] = m.group(0) if m else ""
    return cues


def shares(cue: str, line: str) -> float:
    """How much of a line's words its cue holds."""
    theirs, ours = Counter(words(re.sub(r"<[^>]+>", " ", shown(cue)))), Counter(words(shown(line)))
    return sum((theirs & ours).values()) / max(1, sum(ours.values()))


# ---------- the check ----------

def match(cues: list[dict], script: Script, fails: list[str]) -> dict[str, dict]:
    """Each line's cue, by its id or by its place."""
    order = script.order
    timed: dict[str, dict] = {}
    if all(c["id"] for c in cues):
        for c in cues:
            if c["id"] not in script.lines:
                fails.append(f"cue {c['id']}: no such line in the script")
            elif c["id"] in timed:
                fails.append(f"cue {c['id']}: timed twice")
            else:
                timed[c["id"]] = c
    elif len(cues) == len(order):
        timed = dict(zip(order, cues))
    else:
        fails.append(f"{len(cues)} cues for {len(order)} lines, and not every cue has a line id: one cue a line, in order, or ids")
        return {}
    fails += [f"{lid}: no cue in the timing file" for lid in order if lid not in timed]
    return {lid: timed[lid] for lid in order if lid in timed}


def in_order(timed: dict[str, dict], script: Script, fails: list[str]) -> None:
    for lid, c in timed.items():
        if c["end"] <= c["start"]:
            fails.append(f"{lid}: ends at {c['end']:.2f} s, before it starts at {c['start']:.2f} s")
        if c["text"] and (part := shares(c["text"], script.lines[lid].text)) < 1 / 3:
            fails.append(f"{lid}: the cue «{c['text'][:40]}» shares {part:.0%} of the line's words: wrong order or wrong line")
    for (a, x), (b, y) in zip(list(timed.items()), list(timed.items())[1:]):
        if y["start"] < x["start"]:
            fails.append(f"{b} starts before {a}: cues out of the script's order")
        elif y["start"] < x["end"] - 0.1:
            fails.append(f"{b} starts {x['end'] - y['start']:.2f} s before {a} ends")


def check(video: Path, a) -> int:
    folder, fails = video / "voice", []
    script = Script(paths.newest(video / "script", "script"))
    out, there = folder / "timings.json", sorted(p.name for p in folder.glob("*") if p.name not in OWN)
    was = json.loads(out.read_text(encoding="utf-8")).get("from", {}) if out.is_file() else {}
    sound, times = (a.audio, a.timings) if a.audio or a.timings or was.get("there") != there else (was["audio"], was["timings"])
    chosen = lambda option, name: f" {option} {shlex.quote(name)}" if name else ""
    audio = the_one(folder, AUDIO, sound, "audio file", chosen("--timings", times) + " --audio")
    cues = read_cues(timing := the_one(folder, TIMINGS, times, "timing file", chosen("--audio", sound) + " --timings"))
    timed = match(cues, script, fails)
    in_order(timed, script, fails)
    length, end = duration(audio), max((c["end"] for c in timed.values()), default=0.0)
    if end > length + 0.2:
        fails.append(f"the last cue ends at {end:.2f} s, after the audio's {length:.2f} s")
    if not fails and (late := off_by(audio, timed)):
        fails.append(f"the lines are heard about {abs(late):.1f} s {'before' if late > 0 else 'after'} their times: the timing file is of another version of this voice")
    if not SECONDS[0] <= length <= SECONDS[1]:
        fails.append(f"the voice is {length:.2f} s; a reel is {SECONDS[0]}–{SECONDS[1]} s")
    report = [f"{audio.name}: {length:.2f} s; {len(cues)} timed cues for {len(script.order)} lines, the last ends at {end:.2f} s", ""]
    data = {"audio": {"file": str(audio.relative_to(video)), "length": round(length, 3)},
            "lines": {lid: {"start": round(c["start"], 3), "end": round(c["end"], 3)} for lid, c in timed.items()},
            "from": {"audio": audio.name, "timings": timing.name, "there": there}}
    report += [f"{lid} {c['start']:.2f}–{c['end']:.2f}: {script.lines[lid].text} [{'×'.join(map(str, cards.room(script.lines[lid])))}]" for lid, c in timed.items()]
    out.unlink(missing_ok=True)      # times that do not pass never serve a later stage
    if not fails:
        out.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    text = "\n".join([*report, "", f"Result: {'FAIL' if fails else 'PASS'} ({len(fails)} fail)", *(f"FAIL {f}" for f in fails),
                      *(["the voice and its times are Rafat's: tell him in a line what does not pass, and wait for a mended file"] if fails else [])]) + "\n"
    (folder / "voice-check.txt").write_text(text, encoding="utf-8")
    print(text, end="")
    return 1 if fails else 0


def run() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("video")
    ap.add_argument("--audio")
    ap.add_argument("--timings")
    a = ap.parse_args()
    video = paths.video(a.video)
    return record.timed(video, "voice_check.py", check, video, a)


if __name__ == "__main__":
    paths.main(run)
