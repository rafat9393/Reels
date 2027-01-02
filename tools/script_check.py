#!/usr/bin/env python3
"""Check the newest script (stage 01), and with --scenes the newest scene descriptions too (stage 02).

  python3 tools/script_check.py <video>                # script/script-v<k>.md against source/summary.txt
  python3 tools/script_check.py <video> --scenes       # and script/scenes-v<k>.md, on the voice's times

That of the script alone sets each line that says a number over the sentence of the summary that says it, to be read together.

A scene starts where its first line starts in the voice (the first at 0) and ends where the next one starts (the last at the end of
the audio). --scenes adds each to voice/timings.json, with its start, length and frames at 30 fps, which meet with no gap and no
overlap. Of each image of things it gives the background to ask for: the plain colour farthest from all that their scenes have.

FAIL (exit 1). R1–R10 are the limits of skills/script-writing/SKILL.md, §1 and §2 those of rules/ARABIC-TEXT.md:
  copy        a run of 5 normalised words shared with the summary (quote lines and declared names left out) (R1)
  number      a number that is not in the summary (R3). What the summary writes in Arabic words («خمسة وعشرون»، «سبع ساعات
              ونصف»، «عشرة أجزاء من مئة») counts as its digits
  keyword     more than one {keyword} in a line, one unclosed or cut by //, or one beside Latin letters or digits with no // between
              them, which cannot be coloured (§2)
  total       the whole script under 180 words, or over 225: 210 and the margin that R10 gives (R7)
  length      a line over 15 words: 12 and that margin (R10)
  width       a line, or what // makes of it, wider in its size than the safe area (§1)
  ids         a malformed or repeated line id, an unknown size token or line type
With --scenes:
  scenes      a line in no scene or in two, or scenes out of the script's order
  picture     a scene card without its «ماذا نرى», «التحول» or «التكوين» line
and once «العناصر» is written:
  reel        no scene in the «المشهد النموذج» line at the head of the file
  elements    a row that does not say what its place or thing is, its joints and its parts, or which scene's image it is made from; a name
              that is not small Latin letters and digits, with - or _ between them, or stands twice in its image, or lies in what its row
              does not name; an image that is a place and holds things too
  motion      a line of the voice with which nothing goes, turns, bends, grows or changes colour; a row of «الحركة» that names no thing, joint or
              part of «العناصر», that does not say what is seen, or that says how far in no way that is measured, or less than a phone shows:
              40 px, 8°, ×1.1 or ×0.9, 20 of a colour; a joint or a part of a thing with no row that says what it does
"""
from __future__ import annotations

import argparse
import json
import re

from lib import paths, record      # paths goes on in the tools' own Python, so it comes before what needs its packages
from lib import cards
from lib.frame import FPS, TOKENS
from lib.numerals import amounts, digits, spoken_numbers
from lib.script import COLOUR, LEAST, LINE, MODEL, NAME, PART, SCENE_FIELDS, Scenes, Script, count_words, field, filled, shown, words

RUN = 5                    # R1: a shared run of this many words counts as copying
WORDS = (180, 210, 225)    # R7: what a fast voice says in 60–90 s, once its breaths and pauses are trimmed, and in 100 with the margin of R10
LINE_WORDS = (12, 15)      # R10: about 5 s of it, and 6.5 with the margin
TYPES = ("نص", "اقتباس")
ASKED = ("الأفكار متتالية كما سيراها المشاهد: هل نرى في كل منها ما يدور عنه الكلام، هو نفسه لا رمزًا له، فيُفهم من نظرة، ويبقى يحدث له ما يُرى ما دام الكلام؟ وهل يختلف كل مشهد عن جاره: من أين ننظر، وكم نقترب، وأين يقف النص؟ "
         "وهل لكل منها أبعاد تتحرك الكاميرا بينها؟ وهل يُرسم كل منها نظيفًا؟")


class Check:
    """What a check finds, and what it measured."""

    def __init__(self):
        self.fails, self.report = [], []

    def fail(self, kind: str, message: str) -> None:
        self.fails.append(f"FAIL {kind}: {message}")

    # ---------- the script ----------

    def line(self, line, seen: set) -> None:
        """One row by itself."""
        lid, raw = line.id, line.text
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
            self.fail("keyword", f"{lid}: an unclosed {{keyword}} mark, or one that a // cuts")
        if raw.count("{") > 1:
            self.fail("keyword", f"{lid}: more than one {{keyword}} in a line")
        if cards.mixed(raw):
            self.fail("keyword", f"{lid}: a {{keyword}} cannot be coloured beside Latin letters or digits: put a // between them, or leave the line without one")
        if line.token in TOKENS:
            for part, w in cards.wide(line):
                self.fail("width", f"{lid}: «{part}» is {w} px wide in {line.token}, of {cards.PART_W} at most: break it with // where the phrase ends, or give it another size")
        if (n := count_words(raw)) > LINE_WORDS[1]:
            self.fail("length", f"{lid}: {n} words, a line has {LINE_WORDS[0]}, and up to {LINE_WORDS[1]} for a number, a condition or a hedge that its meaning needs: "
                                "split it into lines that each stand alone")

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
        out = []
        for line in script.rows:
            ours, best = set(words(shown(line.text))), {}
            for n in amounts(shown(line.text)):
                if holds := [s for s in said if n in s[1]]:
                    best[max(holds, key=lambda s: len(s[2] & ours))[0]] = None
            if best:
                out += [f"{line.id} {shown(line.text)}", *(f"    ← {s}" for s in sorted(best, key=summary.index))]
        if out:
            self.report += ["the lines with a number, each over what the summary says of it:", *out]

    def script(self, script: Script, summary: str) -> None:
        if not script.found:
            raise paths.Fail(f"no «## 3. الاسكربت» heading in {script.path}: the script's lines are read from that section alone")
        if not script.rows:
            raise paths.Fail(f"no lines under «## 3. الاسكربت» in {script.path}: a row looks like | L01-07 | <line> | t-body | نص |")
        total, seen = sum(count_words(line.text) for line in script.rows), set()
        self.report.append(f"{total} words in {len(script.rows)} lines")
        for line in script.rows:
            self.line(line, seen)
            seen.add(line.id)
        if not WORDS[0] <= total <= WORDS[2]:
            self.fail("total", f"the script has {total} words; a reel's script has {WORDS[0]}–{WORDS[1]}, and up to {WORDS[2]} with the margin that R10 gives")
        self.against(script, summary)

    # ---------- the scenes ----------

    def scenes(self, scenes: Scenes, script: Script, video) -> None:
        if not scenes.rows:
            raise paths.Fail(f"no scene rows in {scenes.path}: a row looks like | S07 | L01-03..L01-07 |")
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
        self.report.append("the scenes in seconds: " + ", ".join(f"{s.id} {stage.Scene(video, s.id).length:.2f}" for s in scenes.rows))
        for s in scenes.rows:
            for f in SCENE_FIELDS if s.card is not None else ():
                if not filled(field(s.card, f)):
                    self.fail("picture", f"{s.id}: «{f}» is missing or empty")
            if s.card is None:
                self.fail("picture", f"{s.id}: no scene card (### {s.id}: ...)")
        self.elements(scenes, video)

    def elements(self, scenes: Scenes, video) -> None:
        """What the scenes are composed of, each image a place or things apart; before it is listed, the ideas are what there is to read."""
        if not scenes.images:
            self.report.append(ASKED)
            return
        before = len(self.fails)
        if scenes.model not in {s.id for s in scenes.rows}:
            self.fail("reel", f"«{MODEL}» at the head of the file names no scene")
        for name, p in scenes.images.items():
            if p.place and any(p.things):
                self.fail("elements", f"{name} is a place, in the row that names no thing, and holds {', '.join(filter(None, p.things))}: things stand on an image of their own")
            for thing in p.twice:
                self.fail("elements", f"{name}: {thing} has two rows")
            for said in [x for x in p.things if x and not re.fullmatch(NAME, x)] + [x for x in p.inner if not re.fullmatch(PART, x)]:
                self.fail("elements", f"{name}: {said}: a name is small Latin letters and digits, with - or _ between them, and starts with a letter")
            for thing, said in p.said.items():
                for cell, what in zip((said, *p.moves[thing]), ("what it is", "its joints, where it bends, by their names, or «لا شيء»", "its parts, what is drawn apart in it, by their names, or «لا شيء»")):
                    if not words(re.sub(r"<[^>]*>", "", cell)):
                        self.fail("elements", f"{name}{'.' if thing else ''}{thing}: its row does not say {what}")
                for x in (*p.joints[thing], *p.things[thing]):
                    if (up := x.rpartition(".")[0]) not in {thing, *p.joints[thing], *p.things[thing]} or not up and x in p.joints[thing]:
                        self.fail("elements", f"{name}: {x} lies in {up or 'the place itself, which does not bend'}: its row names no such joint or part")
            for thing, sid in p.scenes.items():
                if sid not in {s.id for s in scenes.rows}:
                    self.fail("elements", f"{name}{'.' if thing else ''}{thing}: its row does not say which scene's image it is made from")
            if p.things.get("") and (near := [x or name for x in ("", *p.things[""]) if x not in p.away]):
                self.fail("elements", f"{name}: its row does not say how far behind the stage it is, with its parts ({', '.join(near)}): 900 px beside what the place is, and beside each part its own")
        self.motion(scenes)
        held = lambda p: "a place" if p.place else f"{len(p.things)} things"
        self.report.append(f"the scenes' elements on {len(scenes.images)} images: " + ", ".join(f"{name} {held(p)}" for name, p in scenes.images.items()))
        if len(self.fails) == before and (apart := [name for name, p in scenes.images.items() if not p.place]):
            from lib import things
            on = {}
            for name in apart:
                on.setdefault(things.ground(video, name), []).append(name)
            self.report.append("the background that each image of things is asked for on: " + "; ".join(f"{colour}: {', '.join(names)}" for colour, names in on.items()))

    def motion(self, scenes: Scenes) -> None:
        """What moves with each line of the voice, and how far."""
        things, inner, asked = set(), set(), set()
        for of, p in scenes.images.items():
            things |= set() if p.place else {f"{of}.{x}" for x in p.things}
            inner |= {f"{of}.{x}" for x in p.inner}
            asked |= {f"{of}.{x}" for x in (sum(p.joints.values(), []) if p.place else p.inner)}      # a place's parts are its distances
        lines, real = [lid for s in scenes.rows for lid in s.lines], set()
        for a in scenes.acts:
            at, far = f"{a.line} {a.name or 'a row with no name'}", a.far
            if a.line not in lines:
                self.fail("motion", f"{at}: {a.line} is not a line of the script")
            if a.name not in things | inner:
                self.fail("motion", f"{at}: no thing, joint or part of «العناصر» has this name; what goes about in a place is a thing, with a row of its own there")
            if len(words(a.said)) < 2:
                self.fail("motion", f"{at}: its row does not say what is seen")
            if not far:
                self.fail("motion", f"{at}: «{a.how}» does not say how far: x 300, y -120, 40° (clockwise; -40° the other way), ×1.5, {COLOUR[0]} -40 (or {', '.join(COLOUR[1:])}), or the name of what it becomes")
            for kind, v in far:
                if kind == "to" and v not in things:
                    self.fail("motion", f"{at}: it becomes {v}, which is no thing of «العناصر»")
            if any(v < LEAST[kind] for kind, v in a.size.items()):
                self.fail("motion", f"{at}: a phone does not show «{a.how}»")
            if any(kind != "to" for kind, _ in far):
                real.add(a.line)
        if still := [lid for lid in lines if lid not in real]:
            self.fail("motion", f"{', '.join(still)}: nothing goes, turns, bends, grows or changes colour with it; what enters, leaves or is swapped, and the camera, are not enough")
        named = {a.name for a in scenes.acts} | {v for a in scenes.acts for kind, v in a.far if kind == "to"}
        if idle := [x for x in sorted(asked) if not any(f"{n}.".startswith(f"{x}.") for n in named)]:
            self.fail("motion", f"{', '.join(idle)}: a joint or a part that no row says what it does")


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


def planned(scenes: Scenes, sid: str) -> str:
    """What «الحركة» says of a scene, to be told from what it says later."""
    return json.dumps([(a.line, a.name, a.said, a.far) for a in scenes.moves(sid)], ensure_ascii=False)


def check(video, with_scenes: bool) -> int:
    script, found = Script(paths.newest(video / "script", "script")), Check()
    summary = video / "source" / "summary.txt"
    if not summary.is_file():
        raise paths.Fail(f"no {summary}: the text the script is made from")
    text = summary.read_text(encoding="utf-8")
    found.script(script, text)
    if with_scenes:
        scenes = Scenes(paths.newest(video / "script", "scenes"), script.order)
        found.scenes(scenes, script, video)
    else:
        found.sources(script, text)
    print("\n".join([*found.report, *found.fails, f"Result: {'FAIL' if found.fails else 'PASS'} ({len(found.fails)} fail)"]))
    if not found.fails:
        record.made(video, ("01",), "script", {"script": {lid: f"{line.token} {line.text}" for lid, line in script.lines.items()}})
        if with_scenes:
            record.made(video, ("02",), "cards", {s.id: {"card": scenes.card(s.id), "motion": planned(scenes, s.id)} for s in scenes.rows})
    return 1 if found.fails else 0


def run() -> int:
    import stage
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("video")
    ap.add_argument("--scenes", action="store_true", help="check the scene descriptions too")
    a = ap.parse_args()
    video = paths.video(a.video)
    code = record.timed(video, "script_check.py" + (" --scenes" if a.scenes else ""), check, video, a.scenes)
    if a.scenes and not code:
        stage.goes_on(video)
    return code


if __name__ == "__main__":
    paths.main(run)
