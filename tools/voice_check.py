#!/usr/bin/env python3
"""Take in Rafat's voice-over and its timing file, both as he sent them to <video>/voice/, and work out when each line and each
scene starts and ends (stage 02).

  python3 tools/voice_check.py <video>                # the lines' times, before the scenes are written
  python3 tools/voice_check.py <video> --scenes       # and each scene's length, frames, and its lines' times from its own start

  --audio, --timings   which files of voice/ to read, when it holds more than one of a kind

The timing file: SRT or WebVTT; or a CSV, TSV or markdown table with a header, holding start and end (seconds, mm:ss.ms or
hh:mm:ss.ms) and a line id or the text (id/المعرف، start/البداية، end/النهاية، text/النص). A cue that starts with a line id
(L01-02) is matched by it; otherwise the cues follow the script, one a line, each checked by the words it shares with its line.

A scene starts where its first line starts in the voice (the first at 0) and ends where the next one starts (the last at the end
of the audio). The voice is never cut, stretched or re-timed.

Writes voice/timings.json when everything passes (lines, and scenes with their start, length and frames at 30 fps, which meet with
no gap and no overlap), and voice/voice-check.txt.

FAIL (exit 1; there is no timings.json then): a line with no cue, or cues without ids that are not as many as the lines; a cue
that shares under a third of its line's words; a cue that ends before it starts, comes out of order, overlaps the next by over
0.1 s, or ends after the audio; a voice outside 60–90 s; with --scenes, a scene whose seconds in the scene table are over 0.05 s
off its length in the voice.
"""
from __future__ import annotations

import argparse
import csv
import json
import re
from collections import Counter
from pathlib import Path

from lib import paths, record
from lib.frame import FPS, SECONDS
from lib.media import duration
from lib.script import LINE, Scenes, Script, cells, shown, words

AUDIO = (".wav", ".mp3", ".m4a", ".aac", ".flac", ".ogg", ".opus", ".aif", ".aiff")
TIMINGS = (".srt", ".vtt", ".csv", ".tsv", ".md", ".txt")
COLUMNS = {"id": "id", "المعرف": "id", "المعرّف": "id", "line": "id", "start": "start", "البداية": "start", "from": "start",
           "end": "end", "النهاية": "end", "to": "end", "text": "text", "النص": "text"}


def the_one(folder: Path, kinds: tuple, named: str | None, what: str) -> Path:
    if named:
        found = [p for p in (folder / named, Path(named).expanduser()) if p.is_file()][:1]
    else:
        found = [p for p in sorted(folder.glob("*")) if p.suffix.lower() in kinds and p.name != "voice-check.txt"]
    if len(found) != 1:
        raise paths.Fail(f"{folder} holds {'several' if found else 'no'} {what} ({', '.join(p.name for p in found) or ', '.join(kinds)})"
                         + (": name the one to read" if found else ""))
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


def scene_times(scenes: Scenes, timed: dict[str, dict], length: float, fails: list[str]) -> dict[str, dict]:
    """Each scene from its first line to the next scene's, against its seconds in the scene table."""
    known = [(s, [x for x in s.lines or [] if x in timed]) for s in scenes.rows]
    if any(not lines for _, lines in known) or not known:
        fails.append(f"a scene with no timed line in {scenes.path.name}: {', '.join(s.id for s, lines in known if not lines) or 'there are no scenes'}")
    known = [(s, lines, min(timed[x]["start"] for x in lines) if k else 0.0) for k, (s, lines) in enumerate(x for x in known if x[1])]
    out = {}
    for k, (s, lines, start) in enumerate(known):
        end = known[k + 1][2] if k + 1 < len(known) else length
        first = round(start * FPS)
        out[s.id] = {"start": round(start, 3), "end": round(end, 3), "length": round(end - start, 3), "start_frame": first,
                     "frames": round(end * FPS) - first, "lines": lines}
        if s.seconds is None or abs(s.seconds - (end - start)) > 0.05:
            fails.append(f"{s.id}: the scene table says {s.declared or 'nothing'}, the voice gives {end - start:.2f} s: write the voice's length")
    return out


def check(video: Path, a) -> int:
    folder, fails = video / "voice", []
    script = Script(paths.newest(video / "script", "script"))
    audio = the_one(folder, AUDIO, a.audio, "audio file")
    cues = read_cues(the_one(folder, TIMINGS, a.timings, "timing file"))
    timed = match(cues, script, fails)
    in_order(timed, script, fails)
    length, end = duration(audio), max((c["end"] for c in timed.values()), default=0.0)
    if end > length + 0.2:
        fails.append(f"the last cue ends at {end:.2f} s, after the audio's {length:.2f} s")
    if not SECONDS[0] <= length <= SECONDS[1]:
        fails.append(f"the voice is {length:.2f} s; a reel is {SECONDS[0]}–{SECONDS[1]} s")
    report = [f"{audio.name}: {length:.2f} s; {len(cues)} timed cues for {len(script.order)} lines, the last ends at {end:.2f} s", ""]
    data = {"audio": {"file": str(audio.relative_to(video)) if audio.is_relative_to(video) else str(audio), "length": round(length, 3)},
            "lines": {lid: {"start": round(c["start"], 3), "end": round(c["end"], 3)} for lid, c in timed.items()}}
    said = lambda lid, start: f"{lid} {timed[lid]['start'] - start:.2f}–{timed[lid]['end'] - start:.2f}"
    if a.scenes and timed:
        data["scenes"] = scene_times(Scenes(paths.newest(video / "script", "scenes"), script.order), timed, length, fails)
        report += ["| scene | start | length (s) | frames | its lines, from its own start |", "|---|---|---|---|---|"]
        report += [f"| {sid} | {s['start']:.2f} | {s['length']:.2f} | {s['frames']} | {', '.join(said(x, s['start']) for x in s['lines'])} |"
                   for sid, s in data["scenes"].items()]
    else:
        report += [said(lid, 0.0) for lid in timed]
    out = folder / "timings.json"
    out.unlink(missing_ok=True)      # times that do not pass never serve a later stage
    if not fails:
        out.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    text = "\n".join([*report, "", f"Result: {'FAIL' if fails else 'PASS'} ({len(fails)} fail)", *(f"FAIL {f}" for f in fails)]) + "\n"
    (folder / "voice-check.txt").write_text(text, encoding="utf-8")
    print(text, end="")
    return 1 if fails else 0


def run() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("video")
    ap.add_argument("--scenes", action="store_true", help="the scenes' times too, against the scene table")
    ap.add_argument("--audio")
    ap.add_argument("--timings")
    a = ap.parse_args()
    video = paths.video(a.video)
    return record.timed(video, "voice_check.py" + (" --scenes" if a.scenes else ""), check, video, a)


if __name__ == "__main__":
    paths.main(run)
