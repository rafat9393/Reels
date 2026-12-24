#!/usr/bin/env python3
"""Check the newest script (stage 01), and with --scenes the newest scene descriptions too (stage 02).

  python3 tools/script_check.py <video>                # script/script-v<k>.md against source/summary.txt
  python3 tools/script_check.py <video> --scenes       # and script/scenes-v<k>.md

The report is printed and kept as script/check-v<k>.md, or script/check-scenes-v<k>.md.

FAIL (exit 1). R1–R12 are the limits of skills/script-writing/SKILL.md:
  copy        a run of 5 normalised words shared with the summary (quote lines and declared names left out) (R1)
  number      a number that is not in the summary (R3). What the summary writes in Arabic words («خمسة وعشرون»، «سبع ساعات
              ونصف»، «عشرة أجزاء من مئة») counts as its digits
  marks       harakat or tanween, Eastern digits, Latin , ; ? or "..." in an Arabic line, more than one {keyword} in a line, or
              a {keyword} in a line with Latin letters or digits, which cannot be coloured (R4)
  hedges      the summary's cautious words (قد، احتمال، تشير، نحو…) under half as many in the script, unless the plan's
              «التحفظات المتروكة» line says which were left out and why (R7)
  total       the whole script outside 180–210 words (R9)
  length      a line over 12 words (R12)
  ids         a malformed or repeated line id, an unknown size token or line type, an unclosed {keyword}
With --scenes:
  scenes      a line in no scene or in two, or a reel outside 60–90 seconds by the scene table
  reel        no «الهوية» or «النمط المختار» line at the head of the file
  picture     a scene card without its «ماذا نرى», «التحول» or «التكوين» line
  needs       a need that is no «رسم», «أيقونة في N<nn>» or «صورة حقيقية», or an icon that no drawing of its scene carries
  staging     a scene card without its staging table; a drawing, a picture or a line that never enters; a time outside the
              scene; or a scene over 4 s, or one whose entrances are all in its first 0.5 s, where nothing leaves or turns
              before its end
"""
from __future__ import annotations

import argparse
import re

from lib import paths, record
from lib.frame import SECONDS, TOKENS
from lib.numerals import spoken_numbers
from lib.script import LINE, NEED, REEL_FIELDS, SCENE_FIELDS, Scenes, Script, count_words, field, filled, number, shown, table, western, words

RUN = 5                    # R1: a shared run of this many words counts as copying
WORDS = (180, 210)         # R9: what a fast voice says in 60–90 s, once its breaths and pauses are trimmed
LINE_WORDS = 12            # R12: about 4 s of fast speech
TYPES = ("نص", "اقتباس")
HEDGES = ("قد", "ربما", "يحتمل", "احتمال", "يُحتمل", "خطر", "يرجح", "يُرجَّح", "يرجّح", "غالبا", "غالبًا", "أحيانا", "أحيانًا",
          "نحو", "حوالي", "تقريبا", "تقريبًا", "يبدو", "تشير", "يشير", "يرتبط", "مرتبط", "بعض", "معظم", "أغلب", "أكثر من", "أقل من")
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
        if raw.count("{") != raw.count("}"):
            self.fail("ids", f"{lid}: an unclosed {{keyword}} mark")
        if raw.count("{") > 1:
            self.fail("marks", f"{lid}: more than one {{keyword}} in a line")
        if "{" in raw and re.search(r"[A-Za-z0-9\u0660-\u0669]", raw):
            self.fail("marks", f"{lid}: a {{keyword}} in a line with Latin letters or digits cannot be coloured: leave this line without one")
        for pattern, message in MARKS:
            if re.search(pattern, text):
                self.fail("marks", f"{lid}: {message}")
        if re.search("[\u0600-\u06ff]", text) and re.search("[,;?]", text):
            self.fail("marks", f"{lid}: Latin , ; ? in an Arabic line; use ، ؛ ؟")
        if (n := count_words(raw)) > LINE_WORDS:
            self.fail("length", f"{lid}: {n} words, a line has {LINE_WORDS} at most: split it into lines that each stand alone")

    def against(self, script: Script, summary: str) -> None:
        """The script against its one source."""
        def unnamed(text):      # names and titles are no copying
            for name in sorted(script.names, key=len, reverse=True):
                text = re.sub(r"\s+".join(map(re.escape, name.split())), " ", text)
            return words(text)
        runs = lambda ws: [tuple(ws[i:i + RUN]) for i in range(len(ws) - RUN + 1)]
        numbers = lambda text: re.findall(r"\d+(?:\.\d+)?", western(text))
        same = lambda n: f"{float(n):.12g}"
        copied = set(runs(unnamed(summary)))
        known = {same(n) for n in numbers(summary)} | spoken_numbers(summary)
        for line in script.rows:
            if not line.whole:
                continue
            for n in numbers(shown(line.text)):
                if same(n) not in known:
                    self.fail("number", f"{line.id}: {n} is not in the summary; every number comes from it alone")
            if line.type != "اقتباس":
                for run in sorted({" ".join(r) for r in runs(unnamed(shown(line.text))) if r in copied}):
                    self.fail("copy", f"{line.id}: «{run}» is in the summary: rewrite it, or mark the line اقتباس if it is a quotation")
        self.hedges(script, summary)

    def hedges(self, script: Script, summary: str) -> None:
        find = {h: re.compile(r"(?:^|(?<=[\s،؛.«(]))[وفبل]?(?:ال)?" + re.escape(h) + r"(?=$|[\s،؛.»):؟])") for h in HEDGES}
        count = lambda text: sum(len(p.findall(text)) for p in find.values())
        theirs, ours = count(summary), count(" ".join(line.text for line in script.rows))
        self.report.append(f"hedges in the summary: {theirs} ({'، '.join(sorted(h for h, p in find.items() if p.search(summary))) or '-'}); in the script: {ours}")
        if theirs and ours < theirs / 2:
            dropped = field(script.text, "التحفظات المتروكة")
            if filled(dropped):
                self.report.append(f"hedges left out, and why: {dropped}")
            else:
                self.fail("hedges", f"the summary has {theirs} hedges and the script {ours}: keep each claim's caution in its line, or write "
                                    "in the plan's «التحفظات المتروكة» line which were left out and why")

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

    def scenes(self, scenes: Scenes, script: Script) -> None:
        if not scenes.rows:
            raise paths.Fail(f"no scene rows in {scenes.path}: a row looks like | S07 | <part> | L01-03..L01-07 | 6.4 | N03 | <change> |")
        for f in REEL_FIELDS:
            if not filled(field(scenes.head, f)):
                self.fail("reel", f"«{f}» is missing or empty at the head of the file")
        owner, reel = {}, 0.0
        for s in scenes.rows:
            if not s.whole:
                self.fail("scenes", f"{s.id}: a row needs id, part, lines and seconds")
            elif s.lines is None:
                self.fail("scenes", f"{s.id}: line range {s.said!r} does not run forward through existing ids")
            elif s.seconds is None:
                self.fail("scenes", f"{s.id}: seconds {s.declared!r} is not a number")
            for lid in s.lines or []:
                if lid not in script.lines:
                    self.fail("scenes", f"{s.id}: {lid} is not a line of the script")
                elif lid in owner:
                    self.fail("scenes", f"{lid}: in {owner[lid]} and {s.id}")
                owner[lid] = s.id
            reel += s.seconds or 0
        for lid in script.order:
            if lid not in owner:
                self.fail("scenes", f"{lid}: in no scene")
        if not SECONDS[0] <= reel <= SECONDS[1]:
            self.fail("scenes", f"the reel is {reel:g} s; a reel is {SECONDS[0]}–{SECONDS[1]} s")
        self.report += [f"reel length from the scene table: {reel:g} s",
                        "\n| scene | seconds | lines | words | needs | moments | an entrance after 0.5 s | leaves or turns before the end |\n|---|---|---|---|---|---|---|---|"]
        for s in scenes.rows:
            moments, late, turns = self.card(s)
            yes = lambda b: "yes" if b else "no"
            self.report.append(f"| {s.id} | {s.declared} | {len(s.lines or [])} | {sum(count_words(script.lines[x].text) for x in s.lines or [] if x in script.lines)} "
                               f"| {len(s.needs)} | {moments} | {yes(late)} | {yes(turns)} |")

    def card(self, s) -> tuple[int, bool, bool]:
        """One scene's card: its lines, its needs and its staging table."""
        if s.card is None:
            self.fail("staging", f"{s.id}: no scene card (### {s.id}: ...)")
            return 0, False, False
        for f in SCENE_FIELDS:
            if not filled(field(s.card, f)):
                self.fail("picture", f"{s.id}: «{f}» is missing or empty")
        for n, kind in s.needs.items():
            if n not in [*s.drawings, *s.icons] and "صورة" not in kind:
                self.fail("needs", f"{s.id}: {n} is «{kind}»: a need is «رسم», «أيقونة في N<nn>» or «صورة حقيقية»")
        for n in sorted(s.icons):
            if not set(NEED.findall(s.needs[n])) & (set(s.needs) - s.icons):
                self.fail("needs", f"{s.id}: {n} is an icon that no drawing carries; it is placed on a thing in the scene's drawing: «أيقونة في N<nn>»")
        moments = [(number(c[0]), c) for c in table(s.card) if len(c) > 2 and number(c[0]) is not None]
        if not moments:
            self.fail("staging", f"{s.id}: no staging table (time | enters | leaves or turns | with which meaning | sound)")
            return 0, False, False
        enters, turns, length = {}, False, s.seconds or 0.0
        for t, c in moments:
            if t > length + 0.01:
                self.fail("staging", f"{s.id}: a moment at {t:g} s, after the scene's {length:g} s")
            for name in re.findall(rf"\b(?:{NEED.pattern}|{LINE.pattern})\b", c[1]):
                enters.setdefault(name, t)
            turns = turns or (bool(words(c[2])) and t < length - 0.05)
        for name in sorted((set(s.needs) - s.icons) | set(s.lines or [])):
            if name not in enters:
                self.fail("staging", f"{s.id}: {name} never enters in the staging table")
        late = any(t > 0.5 for t in enters.values())
        if not turns and (length > 4 or not late):
            self.fail("staging", f"{s.id}: nothing leaves or turns before the scene ends: write in the «يخرج أو يتحول» column what does, at its time")
        return len(moments), late, turns


def check(video, with_scenes: bool) -> int:
    script, found = Script(paths.newest(video / "script", "script")), Check()
    summary = video / "source" / "summary.txt"
    if not summary.is_file():
        raise paths.Fail(f"no {summary}: the text the script is made from")
    checked = [script.path.name]
    found.script(script, summary.read_text(encoding="utf-8"))
    out = video / "script" / f"check-v{paths.version(script.path)}.md"
    if with_scenes:
        scenes = Scenes(paths.newest(video / "script", "scenes"), script.order)
        found.scenes(scenes, script)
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
