#!/usr/bin/env python3
"""Check the script and the scene descriptions of stage 01 before gate 1: WORKFLOW.md §3 and
skills/script-and-scenes/SKILL.md §2. Adapted from book-summary-motion's tool for a vertical reel of 60–90 seconds.
The summary, the script and the report stay outside the repository (in the video folder). Standard library only, so it
also runs in a plain Python sandbox (Gemini web code execution) from this one file.

  python3 tools/script_check.py --source <video>/source/summary.txt --script <video>/script/script-v1.md \
      [--scenes <video>/script/scenes-v1.md] [--out <video>/script/check-v1.md]

Reads the script's line table rows   | L01-07 | <line> | t-body | نص | ... |   (id, line, size token, type نص/اقتباس)
and its header line                  - أسماء وعناوين: <phrase>؛ <phrase>
and the scene table rows             | S07 | <chapter> | L01-03..L01-07, L01-09 | 35 | ... |   (id, chapter, lines, seconds)

FAIL (binding, exit code 1):
  copy        a run of 5 normalised words shared with the summary (quote lines and declared names left out)
  words       more words than the line's size token allows on a vertical frame (rules/ARABIC-TEXT.md §3)
  marks       harakat other than shadda/tanween, Eastern digits, Latin , ; ? in an Arabic line
  number      a number (0–9 or ٠–٩) that is not in the summary: no exception (SKILL.md S3).
              Numbers written as words and facts without numbers are checked by reading, not by this tool
  ids         a malformed or repeated line id, an unknown size token or line type, an unclosed {keyword}
  scenes      a line in no scene or in two, a scene whose reading holds exceed its length,
              a reel outside 60–90 seconds (rules/REELS-FORMAT.md §1)
WARN (guideline, shown at the gate): shadda or tanween present, a scene outside 3–15 s, under 20% of a scene left
for picture alone, a hook scene longer than 4 s or whose first line needs more than 3 s to read, more than one
{keyword} in a line, "..." quotes instead of « », a declared word count or hold that differs from the computed one.
Holds are 0.5 + 0.45 × words seconds (rules/ARABIC-TEXT.md §5). {word} marks the keyword and // a forced line break
(tools/text_cards.py): both are left out before counting and comparing.
"""
import argparse
import math
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
N = 5                                   # shared run length that counts as copying
TOKENS = {"t-display": 5, "t-quote": 14, "t-body": 8, "t-label": 6, "t-min": 6}   # rules/ARABIC-TEXT.md §3
TYPES = {"نص", "اقتباس"}
VIDEO_MIN, VIDEO_MAX = 60, 90                       # rules/REELS-FORMAT.md §1
SCENE_MIN, SCENE_MAX, PICTURE_SHARE = 3, 15, 0.20
HOOK_SCENE_MAX, HOOK_LINE_MAX = 4.0, 3.0

HARAKAT = re.compile("[\u064e\u064f\u0650\u0652\u0670]")   # fatha, damma, kasra, sukun, dagger alef
TANWEEN = re.compile("[\u064b\u064c\u064d]")
SHADDA = "\u0651"
EASTERN = re.compile("[\u0660-\u0669\u06f0-\u06f9]")
LATIN_PUNCT = re.compile(r"[,;?]")
ID_LINE = re.compile(r"L\d{2}-\d{2}")
ID_SCENE = re.compile(r"S\d{2,3}")


def die(msg):
    sys.exit("script_check: " + msg)


def western(s):
    return s.translate({c: str(i) for i, c in enumerate(range(0x0660, 0x066A))} |
                       {c: str(i) for i, c in enumerate(range(0x06F0, 0x06FA))})


def norm_word(w):
    w = re.sub("[\u064b-\u0652\u0670\u0640]", "", w)            # harakat, dagger alef, tatweel
    w = re.sub("[أإآٱ]", "ا", w).replace("ى", "ي").replace("ة", "ه").replace("ؤ", "و").replace("ئ", "ي")
    w = re.sub(r"[^\w]", "", western(w))
    if len(w) > 3 and w[0] in "وف":                              # a joined و / ف does not hide a copied run
        w = w[1:]
    return w


def words(text):
    return [w for w in (norm_word(x) for x in text.split()) if w]


def count_words(text):
    return sum(1 for x in text.split() if re.search(r"\w", x))


def hold(n):
    # a minimum, so rounded up to the next tenth of a second
    return math.ceil(round((0.5 + 0.45 * n) * 10, 6)) / 10


def cells(row):
    return [c.strip() for c in row.strip().strip("|").split("|")]


def parse_script(text):
    lines, names = [], []
    for raw in text.splitlines():
        s = raw.strip()
        m = re.match(r"^[-*]\s*أسماء وعناوين\s*:(.*)$", s)
        if m:
            names += [x.strip() for x in re.split("[؛;]", m.group(1)) if x.strip() and "<" not in x]
            continue
        if s.startswith("|"):
            c = cells(s)
            if c and re.fullmatch(r"L[\d-]+", c[0]):
                lines.append(c)
    return lines, names


def expand(spec, order):
    out = []
    for part in re.split("[,،]", spec):
        part = part.strip()
        if not part:
            continue
        if ".." in part:
            a, b = (x.strip() for x in part.split("..", 1))
            if a not in order or b not in order or order.index(a) > order.index(b):
                return None
            out += order[order.index(a):order.index(b) + 1]
        else:
            out.append(part)
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--source", required=True)
    ap.add_argument("--script", required=True)
    ap.add_argument("--scenes")
    ap.add_argument("--out")
    a = ap.parse_args()
    paths = [Path(p) for p in (a.source, a.script, a.scenes, a.out) if p]
    if (REPO / "WORKFLOW.md").is_file() and any(p.resolve().is_relative_to(REPO) for p in paths):
        die("the summary, the script and the report stay outside the repository (WORKFLOW.md §2)")
    src = Path(a.source).read_text(encoding="utf-8")
    rows, names = parse_script(Path(a.script).read_text(encoding="utf-8"))
    if not rows:
        die("no line rows found: script rows look like | L01-07 | <line> | t-body | نص | ... |")

    fails, warns, report = [], [], []
    F = lambda kind, msg: fails.append(f"FAIL {kind}: {msg}")
    W = lambda msg: warns.append(f"WARN {msg}")

    # names and titles are removed from both texts before looking for copied runs
    def strip_names(t):
        for nm in sorted(names, key=len, reverse=True):
            t = re.sub(r"\s+".join(map(re.escape, nm.split())), " ", t)
        return t
    src_w = words(strip_names(src))
    src_grams = {tuple(src_w[i:i + N]) for i in range(len(src_w) - N + 1)}
    src_numbers = set(re.findall(r"\d+(?:\.\d+)?", western(src)))

    seen, order, info = set(), [], {}
    total_hold = 0.0
    for c in rows:
        lid = c[0]
        if len(c) < 4:
            F("ids", f"{lid}: a row needs id, line, size token and type")
            continue
        raw_line, tok, typ = c[1], c[2].strip("` "), c[3]
        if raw_line.count("{") != raw_line.count("}"):
            F("ids", f"{lid}: an unclosed {{keyword}} mark")
        if raw_line.count("{") > 1:
            W(f"{lid}: more than one {{keyword}}; one keyword per line")
        line = re.sub(r"\s+", " ", raw_line.replace("{", "").replace("}", "").replace("//", " ")).strip()
        if not ID_LINE.fullmatch(lid):
            F("ids", f"{lid}: line ids look like L01-07 (chapter, line)")
        if lid in seen:
            F("ids", f"{lid}: repeated")
        seen.add(lid)
        order.append(lid)
        if tok not in TOKENS:
            F("ids", f"{lid}: size token {tok!r} is not one of {', '.join(TOKENS)}")
        if typ not in TYPES:
            F("ids", f"{lid}: type {typ!r} is not نص or اقتباس")
        n = count_words(line)
        h = hold(n)
        info[lid] = h
        total_hold += h
        if tok in TOKENS and n > TOKENS[tok]:
            F("words", f"{lid}: {n} words, {tok} allows {TOKENS[tok]}")
        if tok == "t-display" and n < 2:
            W(f"{lid}: t-display usually carries 2–5 words")
        if not order[:-1] and h > HOOK_LINE_MAX:
            W(f"{lid}: the first line needs {h} s to read; the hook is read in 3 s (rules/REELS-FORMAT.md §3)")
        if len(c) >= 6:
            dw, dh = western(c[4]), western(c[5])
            if re.fullmatch(r"\d+", dw) and int(dw) != n:
                W(f"{lid}: declared {dw} words, counted {n}")
            if re.fullmatch(r"\d+(\.\d+)?", dh) and abs(float(dh) - h) > 0.05:
                W(f"{lid}: declared hold {dh} s, computed {h} s")
        if HARAKAT.search(line):
            F("marks", f"{lid}: harakat on screen (rules/ARABIC-TEXT.md §4)")
        if SHADDA in line or TANWEEN.search(line):
            W(f"{lid}: shadda or tanween: keep only where it separates two meanings")
        if EASTERN.search(line):
            F("marks", f"{lid}: Eastern digits; numbers on screen are 0–9")
        if re.search("[\u0600-\u06ff]", line) and LATIN_PUNCT.search(line):
            F("marks", f"{lid}: Latin , ; ? in an Arabic line; use ، ؛ ؟")
        if '"' in line:
            W(f"{lid}: use « » for quotation marks")
        for num in re.findall(r"\d+(?:\.\d+)?", western(line)):
            if num not in src_numbers:
                F("number", f"{lid}: {num} is not in the summary; every number comes from the txt alone")
        if typ != "اقتباس":
            lw = words(strip_names(line))
            hits = {" ".join(g) for g in (tuple(lw[i:i + N]) for i in range(len(lw) - N + 1)) if g in src_grams}
            for g in sorted(hits):
                F("copy", f"{lid}: «{g}» is in the summary (rewrite it, or mark the line اقتباس if it is the author's words)")

    report.append(f"lines: {len(order)}   total reading hold: {total_hold:.1f} s")
    report.append(f"declared names left out of the copy check: {len(names)}")

    if a.scenes:
        srows = [cells(r) for r in Path(a.scenes).read_text(encoding="utf-8").splitlines() if r.strip().startswith("|")]
        srows = [c for c in srows if c and ID_SCENE.fullmatch(c[0])]
        if not srows:
            F("scenes", "no scene rows found: | S07 | <chapter> | L01-03..L01-07 | 35 | ... |")
        owner, video = {}, 0.0
        report.append("\n| scene | seconds | lines | reading hold | picture share |\n|---|---|---|---|---|")
        for c in srows:
            sid = c[0]
            if len(c) < 4:
                F("scenes", f"{sid}: a row needs id, chapter, lines and seconds")
                continue
            ids = expand(c[2], order)
            dur = western(c[3])
            if ids is None:
                F("scenes", f"{sid}: line range {c[2]!r} does not run forward through existing ids")
                continue
            if not re.fullmatch(r"\d+(\.\d+)?", dur):
                F("scenes", f"{sid}: seconds {c[3]!r} is not a number")
                continue
            dur = float(dur)
            video += dur
            hsum = 0.0
            for i in ids:
                if i not in info:
                    F("scenes", f"{sid}: {i} is not a line of the script")
                    continue
                if i in owner:
                    F("scenes", f"{i}: in {owner[i]} and {sid}")
                owner[i] = sid
                hsum += info[i]
            share = (dur - hsum) / dur if dur else 0
            report.append(f"| {sid} | {dur:g} | {len(ids)} | {hsum:.1f} | {share:.0%} |")
            if hsum > dur:
                F("scenes", f"{sid}: reading holds {hsum:.1f} s exceed the scene's {dur:g} s")
            elif share < PICTURE_SHARE:
                W(f"{sid}: only {share:.0%} of the scene is left for picture alone (guideline ≥ 20%)")
            if not SCENE_MIN <= dur <= SCENE_MAX:
                W(f"{sid}: {dur:g} s is outside 3–15 s (guideline, rules/REELS-FORMAT.md §3)")
            if c is srows[0] and dur > HOOK_SCENE_MAX:
                W(f"{sid}: the hook scene is {dur:g} s; the hook lands within 4 s (rules/REELS-FORMAT.md §3)")
        for i in order:
            if i not in owner:
                F("scenes", f"{i}: in no scene")
        report.insert(1, f"reel length from the scene table: {video:g} s")
        if not VIDEO_MIN <= video <= VIDEO_MAX:
            F("scenes", f"the reel is {video:g} s; a reel is 60–90 s (rules/REELS-FORMAT.md §1)")

    out = ["# Script check", "", *report, "", f"Result: {'FAIL' if fails else 'PASS'} ({len(fails)} fail, {len(warns)} warn)", ""]
    out += fails + warns
    text = "\n".join(out) + "\n"
    print(text)
    if a.out:
        Path(a.out).parent.mkdir(parents=True, exist_ok=True)
        Path(a.out).write_text(text, encoding="utf-8")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
