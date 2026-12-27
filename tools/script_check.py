#!/usr/bin/env python3
"""Check the newest script (stage 01), and with --scenes the newest scene descriptions too (stage 02).

  python3 tools/script_check.py <video>                # script/script-v<k>.md against source/summary.txt
  python3 tools/script_check.py <video> --scenes       # and script/scenes-v<k>.md, on the voice's times

The report is printed and kept as script/check-v<k>.md, or script/check-scenes-v<k>.md. That of the script alone sets each line that says
a number over the sentence of the summary that says it, to be read together.

A scene starts where its first line starts in the voice (the first at 0) and ends where the next one starts (the last at the end of
the audio). --scenes adds each to voice/timings.json, with its start, length and frames at 30 fps, which meet with no gap and no
overlap. In a card's staging table a time is a line of the voice, L01-02 (it starts), L01-02.end or L01-02+0.3, or seconds from the
scene's start; what enters is N03, or its part N03.arm. The scene's own lines enter with the voice and need no row.

FAIL (exit 1). R1–R12 are the limits of skills/script-writing/SKILL.md:
  copy        a run of 5 normalised words shared with the summary (quote lines and declared names left out) (R1)
  number      a number that is not in the summary (R3). What the summary writes in Arabic words («خمسة وعشرون»، «سبع ساعات
              ونصف»، «عشرة أجزاء من مئة») counts as its digits
  marks       harakat or tanween, Eastern digits, Latin , ; ? or "..." in an Arabic line, more than one {keyword} in a line, or
              a {keyword} beside Latin letters or digits, with no // between them, which cannot be coloured (R4)
  total       the whole script outside 180–210 words (R9)
  length      a line over 12 words (R12)
  width       a line, or what // makes of it, wider in its size than the safe area (R4)
  ids         a malformed or repeated line id, an unknown size token or line type, a {keyword} unclosed or cut by //
With --scenes:
  scenes      a line in no scene or in two, or scenes out of the script's order
  reel        no «جولة الأفكار», «الهوية» or «النمط المختار» line at the head of the file, or no scene in its «المشهد النموذج» line
  picture     a scene card without its «ماذا نرى», «التحول» or «التكوين» line
  staging     a scene card without its staging table; a drawing that never enters; a part that is in no row of its drawing, or whose
              name the drawing does not take; a time outside the scene; or a scene over 4 s, or one whose entrances are all in its
              first 0.5 s, where nothing leaves or turns before its end
"""
from __future__ import annotations

import argparse
import json
import re

from lib import paths, record      # paths goes on in the tools' own Python, so it comes before what needs its packages
from lib import cards
from lib.frame import FPS, TOKENS
from lib.numerals import amounts, digits, spoken_numbers
from lib.script import LINE, MODEL, PART, REEL_FIELDS, SCENE_FIELDS, Scenes, Script, count_words, field, filled, shown, words

RUN = 5                    # R1: a shared run of this many words counts as copying
WORDS = (180, 210)         # R9: what a fast voice says in 60–90 s, once its breaths and pauses are trimmed
LINE_WORDS = 12            # R12: about 4 s of fast speech
TYPES = ("نص", "اقتباس")
MARKS = (("[\u064e\u064f\u0650\u0652\u0670]", "harakat on the screen"),
         ("[\u064b\u064c\u064d]", "tanween on the screen; only a selective shadda is kept"),
         ("[\u0660-\u0669\u06f0-\u06f9]", "Eastern digits; numbers on the screen are 0–9"),
         ('"', '" " quotation marks; use « »'))


class Check:
    """What a check finds, and what it measured."""

    def __init__(self):
        self.fails, self.report = [], []

    def fail(self, kind: str, message: str) -> None:
        self.fails.append(f"FAIL {kind}: {message}")

    # ---------- the script ----------

    def line(self, line, seen: set) -> None:
        """One row by itself."""
        lid, raw, text = line.id, line.text, shown(line.text)
        if not line.whole:
            return self.fail("ids", f"{lid}: a row needs id, line, size token and type")
        if not LINE.fullmatch(lid):
            self.fail("ids", f"{lid}: line ids look like L01-07 (part, line)")
        if lid in seen:
            self.fail("ids", f"{lid}: repeated")
        if line.token not in TOKENS:
            self.fail("ids", f"{lid}: size token {line.token!r} is not one of {', '.join(TOKENS)}")
        if line.type not in TYPES:
            self.fail("ids", f"{lid}: type {line.type!r} is not نص or اقتباس")
        if any(part.count("{") != part.count("}") for part in raw.split("//")):
            self.fail("ids", f"{lid}: an unclosed {{keyword}} mark, or one that a // cuts")
        if raw.count("{") > 1:
            self.fail("marks", f"{lid}: more than one {{keyword}} in a line")
        if cards.mixed(raw):
            self.fail("marks", f"{lid}: a {{keyword}} cannot be coloured beside Latin letters or digits: put a // between them, or leave the line without one")
        for pattern, message in MARKS:
            if re.search(pattern, text):
                self.fail("marks", f"{lid}: {message}")
        if re.search("[\u0600-\u06ff]", text) and re.search("[,;?]", text):
            self.fail("marks", f"{lid}: Latin , ; ? in an Arabic line; use ، ؛ ؟")
        if line.token in TOKENS:
            for part, w in cards.wide(line):
                self.fail("width", f"{lid}: «{part}» is {w} px wide in {line.token}, of {cards.PART_W} at most: break it with // where the phrase ends, or give it another size")
        if (n := count_words(raw)) > LINE_WORDS:
            self.fail("length", f"{lid}: {n} words, a line has {LINE_WORDS} at most: split it into lines that each stand alone")

    def against(self, script: Script, summary: str) -> None:
        """The script against its one source."""
        def unnamed(text):      # names and titles are no copying
            for name in sorted(script.names, key=len, reverse=True):
                text = re.sub(r"\s+".join(map(re.escape, name.split())), " ", text)
            return words(text)
        runs = lambda ws: [tuple(ws[i:i + RUN]) for i in range(len(ws) - RUN + 1)]
        copied = set(runs(unnamed(summary)))
        known = digits(summary) | spoken_numbers(summary)
        for line in script.rows:
            if not line.whole:
                continue
            for n in sorted(digits(shown(line.text)) - known):
                self.fail("number", f"{line.id}: {n} is not in the summary; every number comes from it alone")
            if line.type != "اقتباس":
                for run in sorted({" ".join(r) for r in runs(unnamed(shown(line.text))) if r in copied}):
                    self.fail("copy", f"{line.id}: «{run}» is in the summary: rewrite it, or mark the line اقتباس if it is a quotation")

    def sources(self, script: Script, summary: str) -> None:
        """Every line that says a number, over the sentences of the summary that say it: for each number, the one that shares most of the
        line's words."""
        said = [(x.strip(), amounts(x), set(words(x))) for x in re.split(r"(?<=[.!؟?])\s+|\n+", summary) if x.strip()]
        self.report.append("\nthe lines with a number, each over what the summary says of it:")
        for line in script.rows:
            ours, best = set(words(shown(line.text))), {}
            for n in amounts(shown(line.text)):
                if holds := [s for s in said if n in s[1]]:
                    best[max(holds, key=lambda s: len(s[2] & ours))[0]] = None
            if best:
                self.report += [f"{line.id} {shown(line.text)}", *(f"    ← {s}" for s in sorted(best, key=summary.index))]

    def script(self, script: Script, summary: str) -> None:
        if not script.found:
            raise paths.Fail(f"no «## 3. الاسكربت» heading in {script.path}: the script's lines are read from that section alone")
        if not script.rows:
            raise paths.Fail(f"no lines under «## 3. الاسكربت» in {script.path}: a row looks like | L01-07 | <line> | t-body | نص |")
        total, seen = sum(count_words(line.text) for line in script.rows), set()
        self.report += [f"words: {total} (a script has {WORDS[0]}–{WORDS[1]})", f"lines: {len(script.rows)}",
                        f"declared names left out of the copy check: {len(script.names)}"]
        for line in script.rows:
            self.line(line, seen)
            seen.add(line.id)
        if not WORDS[0] <= total <= WORDS[1]:
            self.fail("total", f"the script has {total} words; a reel's script has {WORDS[0]}–{WORDS[1]}")
        self.against(script, summary)

    # ---------- the scenes ----------

    def scenes(self, scenes: Scenes, script: Script, video) -> None:
        if not scenes.rows:
            raise paths.Fail(f"no scene rows in {scenes.path}: a row looks like | S07 | L01-03..L01-07 |")
        for f in REEL_FIELDS:
            if not filled(field(scenes.head, f)):
                self.fail("reel", f"«{f}» is missing or empty at the head of the file")
        if scenes.model not in {s.id for s in scenes.rows}:
            self.fail("reel", f"«{MODEL}» at the head of the file names no scene")
        owner, before = {}, len(self.fails)
        for s in scenes.rows:
            if not s.lines:
                self.fail("scenes", f"{s.id}: {s.said!r} is no line of the script, nor a range that runs forward through it")
            for lid in s.lines or []:
                if lid not in script.lines:
                    self.fail("scenes", f"{s.id}: {lid} is not a line of the script")
                elif lid in owner:
                    self.fail("scenes", f"{lid}: in {owner[lid]} and {s.id}")
                owner[lid] = s.id
        for lid in script.order:
            if lid not in owner:
                self.fail("scenes", f"{lid}: in no scene")
        if len(self.fails) == before and list(owner) != script.order:
            self.fail("scenes", "their lines are not in the script's order")
        if len(self.fails) > before:
            return      # their times come from their lines
        from lib import stage
        time_scenes(video, scenes)
        parts = {}      # what the cards say of each drawing's parts
        for s in scenes.rows:
            for name, own in s.parts().items():
                parts.setdefault(name, []).extend(own)
                for part in (p for p in own if not re.fullmatch(PART, p)):
                    self.fail("staging", f"{s.id}: {name} has a part {part}: a part's name is small Latin letters and digits, with - or _ between them, and starts with a letter")
        self.report += ["\n| scene | starts | seconds | words | drawings | moments | an entrance after 0.5 s | leaves or turns before the end |\n|---|---|---|---|---|---|---|---|"]
        for s in scenes.rows:
            timed, yes = stage.Scene(video, s.id), lambda b: "yes" if b else "no"
            moments, late, turns = self.card(s, timed, parts)
            self.report.append(f"| {s.id} | {timed.start:.2f} | {timed.length:.2f} | {sum(count_words(script.lines[x].text) for x in s.lines)} "
                               f"| {len(s.drawings)} | {moments} | {yes(late)} | {yes(turns)} |")

    def card(self, s, timed, parts: dict[str, list[str]]) -> tuple[int, bool, bool]:
        """One scene's card: its picture and its staging table."""
        from lib.stage import Bad, own_name
        if s.card is None:
            self.fail("staging", f"{s.id}: no scene card (### {s.id}: ...)")
            return 0, False, False
        for f in SCENE_FIELDS:
            if not filled(field(s.card, f)):
                self.fail("picture", f"{s.id}: «{f}» is missing or empty")
        if not (moments := s.moments()):
            self.fail("staging", f"{s.id}: no staging table (time | enters | leaves or turns | sound)")
            return 0, False, False
        enters, turns = {x: timed.voice[x][0] for x in s.lines}, False
        for m in moments:
            try:
                t = timed.frame(m.at, "الزمن") / FPS
            except Bad as e:
                self.fail("staging", f"{s.id}: {e}")
                continue
            for name in m.enters:
                enters.setdefault(name, t)
                drawing, _, part = name.partition(".")
                if drawing not in s.drawings:
                    self.fail("staging", f"{s.id}: {name} enters, and {drawing} has no row among the scene's drawings")
                elif part and not own_name({"order": parts[drawing]}, part):
                    self.fail("staging", f"{s.id}: {name} enters, and no row of {drawing} names a part {part}")
            turns = turns or (bool(words(m.leaves)) and t < timed.length - 0.05)
        for name in sorted(set(s.drawings) - {x.partition(".")[0] for x in enters}):
            self.fail("staging", f"{s.id}: {name} never enters in the staging table")
        late = any(t > 0.5 for t in enters.values())
        if not turns and (timed.length > 4 or not late):
            self.fail("staging", f"{s.id}: nothing leaves or turns before the scene ends: write in the «يخرج أو يتحول» column what does, at its time")
        return len(moments), late, turns


def time_scenes(video, scenes: Scenes) -> None:
    """Adds the scenes to voice/timings.json, each from its first line to the next one's."""
    from lib import stage
    file = video / "voice" / "timings.json"
    if not file.is_file():
        raise paths.Fail(f"no {file}: python3 tools/voice_check.py {video}")
    said = json.loads(file.read_text(encoding="utf-8"))
    starts = [0.0, *(said["lines"][s.lines[0]]["start"] for s in scenes.rows[1:]), said["audio"]["length"]]
    said["scenes"] = {}
    for s, start, end in zip(scenes.rows, starts, starts[1:]):
        first = round(start * FPS)
        said["scenes"][s.id] = {"start": round(start, 3), "end": round(end, 3), "length": round(end - start, 3), "start_frame": first,
                                "frames": round(end * FPS) - first, "lines": s.lines}
    file.write_text(json.dumps(said, ensure_ascii=False, indent=2), encoding="utf-8")
    stage.timings.cache_clear()


def check(video, with_scenes: bool) -> int:
    script, found = Script(paths.newest(video / "script", "script")), Check()
    summary = video / "source" / "summary.txt"
    if not summary.is_file():
        raise paths.Fail(f"no {summary}: the text the script is made from")
    checked = [script.path.name]
    found.script(script, summary.read_text(encoding="utf-8"))
    if not with_scenes:
        found.sources(script, summary.read_text(encoding="utf-8"))
    out = video / "script" / f"check-v{paths.version(script.path)}.md"
    if with_scenes:
        scenes = Scenes(paths.newest(video / "script", "scenes"), script.order)
        found.scenes(scenes, script, video)
        checked.append(scenes.path.name)
        out = out.with_name(f"check-scenes-v{paths.version(scenes.path)}.md")
    result = f"Result: {'FAIL' if found.fails else 'PASS'} ({len(found.fails)} fail)"
    text = "\n".join([f"# {' and '.join(checked)}", "", *found.report, "", result, "", *found.fails]).rstrip() + "\n"
    out.write_text(text, encoding="utf-8")
    print(text, end="")
    return 1 if found.fails else 0


def run() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("video")
    ap.add_argument("--scenes", action="store_true", help="check the scene descriptions too")
    a = ap.parse_args()
    video = paths.video(a.video)
    return record.timed(video, "script_check.py" + (" --scenes" if a.scenes else ""), check, video, a.scenes)


if __name__ == "__main__":
    paths.main(run)
