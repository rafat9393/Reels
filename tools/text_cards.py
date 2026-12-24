#!/usr/bin/env python3
"""Render every on-screen line of the approved script as a transparent PNG text card, and look at all of them where they will
stand, on the scenes' own drawings (stage 05).

Arabic is shaped here alone, in Pillow with libraqm (rules/ARABIC-TEXT.md §1). The cards then go into AniCraft as
pictures (stages 06 and 07).

  python3 tools/text_cards.py <video>/text/cards-v1.json [--scenes S04,S07]      # writes <video>/text/v1/

The file is the executor's, and grows with the work: each scene, the drawing it stands on, and where each of its lines sits and
in which colours. --scenes makes only these; the cards made before stay as they are.

  {"S01": {"drawing": "N01", "ink": "#...", "accent": "#...", "lines": {"L01-01": {"x": 540, "y": 430}, "L01-02": {...}}},
   "S02": ...}

  x, y     the centre of the line's card on the 1080×1920 frame; tools/scene.py puts it there unless the scene's script moves it
  accent   the keyword's colour, when a line has one
  "type"   "word" (the default) or "letter", the typewriter's step; "align" "center" (the default) or "right"
  ink, accent, type and align are given for the scene, or for one line beside its x and y

The lines are read from «## 3. الاسكربت» of the newest script-v<k>.md:   | L01-03 | السطر {الكلمة} المفتاحية | t-body | نص | ... |
  {word}   the keyword: drawn in the accent colour, same weight (rules/ARABIC-TEXT.md §6)
  //       a forced line break at a phrase boundary; a line, or a part between two breaks, that does not fit the safe
           width is broken at the most balanced word boundaries, never leaving one word alone

Every line enters typed (rules/ARABIC-TEXT.md §6), so it also writes <line-id>.type/01.png, 02.png…: the line typed word by
word or letter by letter, each step shaped whole on the card's canvas (the letters already typed never move; the last letter
takes its final form until the next one joins it, as typing does), the last step equal to the card. Typing a line takes 0.8 s
at most, one frame at least per step at 30 fps.

Writes <line-id>.png (RGBA, straight alpha, trimmed with a margin), cards.json (place, colours, size, token, font and its
sha256, lines, words, seam columns, typing steps), report.txt, which ends with the script's lines that have no place yet, and
sheet.png (sheet-p2.png…): the drawing of every scene of this run at a third of its size with its lines in their places; lines
that would cover one another are on a frame each, since they show in turn.
FAIL (exit 1): ink or accent under 4.5:1 on what the drawing shows right behind the letters; letters outside the safe area
(rules/REELS-FORMAT.md §2); a line in two scenes, or that the script does not hold; more than 24 typing steps (type it word by word); a
seam at a letter join (rules/ARABIC-TEXT.md §1); letters touching the card's edge (cut off); a keyword that cannot be isolated;
a font whose sha256 is not the pinned one; Pillow without raqm.
"""
from __future__ import annotations

import argparse
import functools
import hashlib
import json
import math
import re
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import record  # noqa: E402
from frame import CONTRAST, FPS, H as FRAME_H, SAFE, W as FRAME_W, draw_safe, hexc, letters_mask, newest, reels_root, rgb, worst  # noqa: E402
from PIL import Image, ImageChops, ImageDraw, ImageFont, features  # noqa: E402
from script_check import cells, script_section  # noqa: E402
from vectors import scene_frame  # noqa: E402

TYPE_MAX_S = 0.8   # rules/ARABIC-TEXT.md §6: a line is typed in 0.8 s at most, one frame at least per step
FONTS = {"cairo": ("Cairo[slnt,wght].ttf", "667c987182391c91f4e57a2f455b1794fb5e3ee6ca4ef3383e86bb690fa9c964"),
         "readex": ("ReadexPro[HEXP,wght].ttf", "268bba7e1e8f3b14d798b3fb0e40ebaa3fc39308c9ac0020e2faf6df181cc30e")}
# rules/ARABIC-TEXT.md §3: token -> (family, weight, px at 1080×1920, line height). No word cap: a card fits the safe area.
TOKENS = {"t-display": ("cairo", 900, 96, 1.30), "t-quote": ("cairo", 700, 72, 1.35),
          "t-body": ("readex", 500, 62, 1.40), "t-label": ("readex", 600, 50, 1.40),
          "t-min": ("readex", 500, 42, 1.40)}
SAFE_W = SAFE[2] - SAFE[0]
LTR = re.compile(r"[A-Za-z0-9]")
LOOK = {"ink", "accent", "type", "align"}      # given for a scene, or for one line of it
SS = 8  # Pillow with raqm already draws a line as one mask, yet at 1x it leaves thin semi-transparent seams where
        # Arabic letters join (Cairo 900 at 96 px: 45 seam columns, alpha down to 132; Cairo 700 at 72: 40, down to 59;
        # measured 2026-12-19). Drawing at 4x alone left faint ones (Cairo 700: 11, alpha 225). Drawing at 8x, closing
        # the mask with a 3 px max filter and reducing leaves none in any token, and widths move by 2 px at most.


def die(msg):
    sys.exit("text_cards: " + msg)


@functools.cache
def load_font(family, weight, px):
    name, sha = FONTS[family]
    path = reels_root() / "tools" / "fonts" / name
    if not path.is_file():
        die(f"font missing: {path} (tools/install_tools.sh puts it there)")
    got = hashlib.sha256(path.read_bytes()).hexdigest()
    if got != sha:
        die(f"{name}: sha256 {got[:12]}… differs from the pinned font (tools/install_tools.sh)")
    f = ImageFont.truetype(str(path), px * SS, layout_engine=ImageFont.Layout.RAQM)
    axes = [x["name"].decode() if isinstance(x["name"], bytes) else x["name"] for x in f.get_variation_axes()]
    vals = []
    for ax in axes:  # the axis order is read from the file, never assumed
        vals.append(weight if ax.lower() == "weight" else 0)
    f.set_variation_by_axes(vals)
    return f, name, sha


def width(font, text):
    """Width in final pixels of text shaped with a font loaded at SS times the size."""
    if not text:
        return 0
    l, t, r, b = font.getbbox(text, direction="rtl", language="ar")
    return (r - l) / SS


def parse_rows(text):
    section, found = script_section(text)
    if not found:
        die("no «## 3. الاسكربت» heading: the script's lines are read from that section alone "
            "(stages/01-script/script-template.md)")
    rows = []
    for raw in section:
        if raw.strip().startswith("|"):
            c = cells(raw)
            if c and re.fullmatch(r"L\d{2}-\d{2}", c[0]) and len(c) >= 4:
                rows.append({"id": c[0], "text": c[1], "token": c[2].strip("` "), "type": c[3]})
    return rows


def split_lines(font, text):
    if "//" in text:
        return [line for p in text.split("//") if p.strip() for line in split_lines(font, p.strip())]
    plain = text.replace("{", "").replace("}", "")
    if width(font, plain) <= SAFE_W:
        return [text]
    words = text.split()
    n = len(words)
    wd = lambda i, j: width(font, " ".join(words[i:j]).replace("{", "").replace("}", ""))
    # fewest lines that fit the safe width, then the most balanced breaks; never one word alone on a line when avoidable
    for k in range(2, n + 1):
        for min_words in ((2, 1) if n >= 2 * k else (1,)):
            best = {(0, 0): (0.0, [])}   # (words used, lines) -> (widest line so far, break points)
            for used in range(n):
                for lines_done in range(k):
                    cur = best.get((used, lines_done))
                    if cur is None:
                        continue
                    for j in range(used + min_words, n + 1):
                        w = wd(used, j)
                        if w > SAFE_W:
                            break
                        cost = max(cur[0], w)
                        key = (j, lines_done + 1)
                        if key not in best or cost < best[key][0]:
                            best[key] = (cost, cur[1] + [j])
            if (n, k) in best:
                cuts = [0] + best[(n, k)][1]
                return [" ".join(words[a:b]) for a, b in zip(cuts, cuts[1:])]
    return [text]


def draw_line(font, text, ink, accent, px, frame=None):
    """One shaped line, drawn as one coverage mask at SS times its size, closed at the joins and reduced; the {keyword}
    takes the accent colour inside its word box. The line hangs from its right edge (where Arabic starts), so a
    prefix of it drawn with frame=<the whole line's box> lands exactly where those letters sit in the whole line
    (the typewriter steps). Returns (RGBA image, note or None)."""
    plain = text.replace("{", "").replace("}", "")
    big = px * SS
    l, t, r, b = frame or font.getbbox(plain, anchor="ra", direction="rtl", language="ar")
    pad = math.ceil(big * 0.25)                             # margin for marks and descending tails
    W, H = r - l + 2 * pad, b - t + 2 * pad
    mask = Image.new("L", (W, H), 0)
    if plain:
        ImageDraw.Draw(mask).text((pad - l, pad - t), plain, font=font, fill=255, anchor="ra", direction="rtl", language="ar")
    for x, y in ((1, 0), (0, 1)):      # a 3 px max filter, which closes the join seams and grows each edge by 1/SS px
        mask = ImageChops.lighter(ImageChops.lighter(mask, ImageChops.offset(mask, x, y)), ImageChops.offset(mask, -x, -y))
    colour = Image.new("RGB", (W, H), ink)
    note = None
    m = re.search(r"\{([^}]+)\}", text)
    if m and LTR.search(plain):
        note = ("keyword not coloured: the line mixes Latin letters or digits, so word positions move; mark as keyword a "
                "line without them, or leave this line without one")
    elif m:
        # the word alone, measured from the line's right edge; the marks around it (، ؟ « ») keep the ink colour
        lead, word, _ = re.fullmatch(r"(\W*)(.*?)(\W*)", m.group(1), re.S).groups()
        before = text[: m.start()] + lead
        after = plain[len(before) + len(word):]
        at = lambda t: pad - l - font.getlength(t, direction="rtl", language="ar")
        gap = max(2, big // 10)      # room for a letter that reaches past its own width, into the space beside it
        right = at(before) + (gap if not before or before[-1].isspace() else 0)
        left = at(before + word) - (gap if not after or after[0].isspace() else 0)
        colour.paste(accent, (max(0, int(left)), 0, min(W, int(right)), H))
    w, h = max(1, round(W / SS)), max(1, round(H / SS))
    out = colour.resize((w, h), Image.BOX).convert("RGBA")
    out.putalpha(mask.resize((w, h), Image.LANCZOS))
    return out, note


def prefix_marked(line, n):
    """The first n characters of a line, counted without the keyword braces, with the braces kept around them."""
    out, k, inside = [], 0, False
    for ch in line:
        if ch in "{}":
            inside = ch == "{"
            out.append(ch)
            continue
        if k == n:
            break
        out.append(ch)
        k += 1
    return "".join(out) + ("}" if inside else "")


def type_cuts(lines, unit):
    """Typewriter steps: for each step, how many characters of each line show. A word step ends at a word's end; a
    letter step ends after a letter and its marks (shadda, tanween), so a letter never shows without its marks."""
    import unicodedata
    plains = [ln.replace("{", "").replace("}", "") for ln in lines]
    cuts = []
    for i, pl in enumerate(plains):
        for j, ch in enumerate(pl):
            nxt = pl[j + 1] if j + 1 < len(pl) else " "
            if ch.isspace() or unicodedata.combining(nxt):
                continue
            if unit == "letter" or nxt.isspace():
                cuts.append([len(p) if q < i else (j + 1 if q == i else 0) for q, p in enumerate(plains)])
    return cuts


def seam_columns(alpha, run=3, thr=235):
    """Join seams: columns where a pixel under thr sits between two opaque ones for run rows or more in a row.
    Two dots touching at a corner make one such row, a seam at a letter join makes a vertical line of them."""
    w, h = alpha.size
    px = alpha.load()
    cols, worst = 0, 255
    for x in range(1, w - 1):
        cur = best = 0
        low = 255
        for y in range(h):
            v = px[x, y]
            if v < thr and px[x - 1, y] >= 250 and px[x + 1, y] >= 250:
                cur += 1
                best = max(best, cur)
                low = min(low, v)
            else:
                cur = 0
        if best >= run:
            cols += 1
            worst = min(worst, low)
    return cols, worst


def make_card(row, ink, accent, align="center", unit=None):
    """One line as (its card, its typing steps, what cards.json keeps of it, its failures)."""
    fam, wgt, px, lh = TOKENS[row["token"]]
    font, fname, sha = load_font(fam, wgt, px)
    lines, fails = split_lines(font, row["text"]), []
    # one top and one bottom for every line of the card (the highest mark and the deepest tail of any line), so each
    # line keeps its whole height and all lines sit on baselines one step apart
    boxes = [font.getbbox(ln.replace("{", "").replace("}", ""), anchor="ra", direction="rtl", language="ar") for ln in lines]
    top, bottom = min(b[1] for b in boxes), max(b[3] for b in boxes)
    frames = [(b[0], top, b[2], bottom) for b in boxes]
    drawn = [draw_line(font, ln, ink, accent, px, frame=fr) for ln, fr in zip(lines, frames)]
    fails += [note for _, note in drawn if note]
    step = round(px * lh)
    w, h = max(im.width for im, _ in drawn), drawn[0][0].height + step * (len(drawn) - 1)
    xs = [(w - im.width) // 2 if align == "center" else w - im.width for im, _ in drawn]

    def canvas(images):
        out = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        for k, im in enumerate(images):
            if im:
                out.alpha_composite(im, (xs[k], k * step))
        return out
    card = canvas([im for im, _ in drawn])
    typed = []
    for cut in type_cuts(lines, unit) if unit else []:
        typed.append(canvas([im if n == len(ln.replace("{", "").replace("}", "")) else
                             draw_line(font, prefix_marked(ln, n), ink, accent, px, frame=fr)[0] if n else None
                             for (im, _), ln, fr, n in zip(drawn, lines, frames, cut)]))
    budget = round(TYPE_MAX_S * FPS)
    if typed and typed[-1].tobytes() != card.tobytes():
        fails.append("the last typewriter step differs from the card")
    if len(typed) > budget:
        fails.append(f"{len(typed)} typing steps; a line is typed in {TYPE_MAX_S} s ({budget} frames) at one frame a step at most: type it "
                     "word by word (rules/ARABIC-TEXT.md §6)")
    alpha = card.getchannel("A")
    if max(alpha.crop(b).getextrema()[1] for b in ((0, 0, w, 1), (0, h - 1, w, h), (0, 0, 1, h), (w - 1, 0, w, h))):
        fails.append("letters touch the card's edge, so part of a letter or a mark is cut off")
    seams, low = seam_columns(alpha)
    if seams:
        fails.append(f"{seams} seam column(s) at letter joins, alpha down to {low} (rules/ARABIC-TEXT.md §1)")
    words = len([x for x in row["text"].replace("//", " ").replace("{", "").replace("}", "").split() if re.search(r"\w", x)])
    kept = {"id": row["id"], "text": row["text"], "token": row["token"], "font": fname, "font_sha256": sha, "weight": wgt, "px": px,
            "lines": lines, "words": words, "size": [w, h], "seam_columns": seams, "file": f"{row['id']}.png"}
    if unit:
        kept["type"] = {"unit": unit, "steps": len(typed), "dir": f"{row['id']}.type",
                        "max_frames_per_step": max(1, budget // max(1, len(typed))), "max_type_s": TYPE_MAX_S}
    return card, typed, kept, fails


def stands(card, x, y, ground, colours):
    """What is wrong with a card at a place on a drawing, and its lowest contrast there."""
    x0, y0 = round(x - card.width / 2), round(y - card.height / 2)
    a, b, c, d = card.getchannel("A").getbbox()
    fails = []
    if x0 + a < SAFE[0] or y0 + b < SAFE[1] or x0 + c > SAFE[2] or y0 + d > SAFE[3]:
        fails.append(f"its letters lie at x {x0 + a}–{x0 + c}, y {y0 + b}–{y0 + d}, outside the safe area x {SAFE[0]}–{SAFE[2]}, "
                     f"y {SAFE[1]}–{SAFE[3]} (rules/REELS-FORMAT.md §2)")
    mask, lowest = letters_mask(card, x0, y0), 99.0
    for label, colour in colours.items():
        ratio, behind = worst(ground, None, rgb(colour), mask)
        lowest = min(lowest, ratio)
        if ratio < CONTRAST:
            fails.append(f"{label} {colour} at worst {ratio:.2f}:1, on {hexc(behind)} of the drawing behind it, under {CONTRAST}:1")
    return fails, lowest, mask.getbbox()


def sheets(frames, out):
    """The frames at a third of their size, eight a page: [(label, picture, whether it passes)]."""
    fw, fh, cols, per = FRAME_W // 3, FRAME_H // 3, 4, 8
    for old in out.glob("sheet*.png"):
        old.unlink()
    pages = []
    for p in range(0, len(frames), per):
        page = frames[p:p + per]
        sheet = Image.new("RGB", (min(cols, len(page)) * (fw + 16) + 16, -(-len(page) // cols) * (fh + 40) + 16), "#1A1225")
        d = ImageDraw.Draw(sheet)
        for i, (label, im, ok) in enumerate(page):
            x, y = 16 + i % cols * (fw + 16), 16 + i // cols * (fh + 40)
            small = im.convert("RGB").resize((fw, fh), Image.LANCZOS)
            draw_safe(small)
            sheet.paste(small, (x, y))
            d.text((x, y + fh + 8), label, fill="#FFFDF9" if ok else "#FF7A7A")
        pages.append(out / ("sheet.png" if not p else f"sheet-p{p // per + 1}.png"))
        sheet.save(pages[-1])
    return pages


def make(spec_file, only):
    video = record.video_root(spec_file)
    version = re.fullmatch(r"cards-(v\d+)\.json", spec_file.name)
    if not version:
        die(f"{spec_file.name}: the file is text/cards-v<k>.json")
    spec, out = json.loads(spec_file.read_text(encoding="utf-8")), spec_file.resolve().parent / version.group(1)
    script = newest(video / "script", "script")
    rows = {r["id"]: r for r in parse_rows(script.read_text(encoding="utf-8"))} if script else {}
    if not rows:
        die(f"no script rows found under {video / 'script'} (| L01-03 | line | t-body | نص | ...)")
    for name, given, may in [(sid, scene, {"drawing", "lines", *LOOK}) for sid, scene in spec.items()] + [
            (lid, own, {"x", "y", *LOOK}) for scene in spec.values() for lid, own in scene.get("lines", {}).items()]:
        if odd := set(given) - may:
            die(f"{name} takes no {', '.join(sorted(odd))}, only {', '.join(sorted(may))}")
        if missing := may - LOOK - set(given):
            die(f"{name}: no {', '.join(sorted(missing))}")
    if gone := [s for s in only if s not in spec]:
        die(f"no {', '.join(gone)} in {spec_file.name}")
    out.mkdir(parents=True, exist_ok=True)
    homes = {}      # line -> the scenes it is written in
    for sid, scene in spec.items():
        for lid in scene["lines"]:
            homes.setdefault(lid, []).append(sid)
    now = [s for s in spec if not only or s in only]
    book = out / "cards.json"
    before = json.loads(book.read_text(encoding="utf-8"))["cards"] if book.is_file() else []
    fails, kept, frames = [], [c for c in before if c["scene"] not in now and c["scene"] in homes.get(c["id"], [])], []
    for sid in now:
        scene = spec[sid]
        ground = scene_frame(video / "vectors" / scene["drawing"], sid).convert("RGB")
        shown = []      # frames of this scene: [picture, boxes taken, labels, passes]
        for lid, own in scene["lines"].items():
            say = {"align": "center", "type": "word", **{k: v for k, v in scene.items() if k in LOOK}, **own}
            row = rows.get(lid)
            wrong = [f"in {' and '.join(homes[lid])}"] if len(homes[lid]) > 1 else [] if row else [f"no such line in {script.name}"]
            keyed = bool(row) and "{" in row["text"]
            wrong += [f"unknown token {row['token']!r}"] if row and row["token"] not in TOKENS else []
            wrong += [f"no {k}" for k in ("ink", *(["accent"] if keyed else [])) if k not in say]
            if wrong:
                fails += [f"FAIL {lid}: {w}" for w in wrong]
                continue
            card, typed, info, wrong = make_card(row, say["ink"], say.get("accent"), say["align"], say["type"])
            more, lowest, box = stands(card, say["x"], say["y"], ground, {k: say[k] for k in ("ink", *(["accent"] if keyed else []))})
            wrong += more
            fails += [f"FAIL {lid}: {w}" for w in wrong]
            card.save(out / info["file"])
            steps = out / info["type"]["dir"]
            shutil.rmtree(steps, ignore_errors=True)
            steps.mkdir()
            for i, im in enumerate(typed, 1):
                im.save(steps / f"{i:02d}.png")
            kept.append({**info, "scene": sid, "x": say["x"], "y": say["y"], "ink": say["ink"], "accent": say.get("accent"), "contrast": round(lowest, 2)})
            box = box or (0, 0, 0, 0)
            on = next((f for f in shown if all(box[2] <= b[0] or b[2] <= box[0] or box[3] <= b[1] or b[3] <= box[1] for b in f[1])), None)
            if not on:
                on = [ground.convert("RGBA"), [], [], True]
                shown.append(on)
            on[0].alpha_composite(card, (max(0, round(say["x"] - card.width / 2)), max(0, round(say["y"] - card.height / 2))))
            on[1].append(box)
            on[2].append(f"{lid} {lowest:.1f}:1")
            on[3] = on[3] and not wrong
        frames += [(f"{sid} on {scene['drawing']}: {', '.join(labels)}", im, ok) for im, _, labels, ok in shown]
    kept.sort(key=lambda c: list(rows).index(c["id"]) if c["id"] in rows else -1)
    book.write_text(json.dumps({"script": script.name, "cards": kept}, ensure_ascii=False, indent=2), encoding="utf-8")
    pages, waiting = sheets(frames, out), [lid for lid in rows if lid not in {c["id"] for c in kept}]
    report = [f"cards: {len(kept)} of {len(rows)} in {out}", *fails, f"sheet: {', '.join(map(str, pages))}",
              f"Result: {'FAIL' if fails else 'PASS'} ({len(fails)} fail)", *([f"no card yet: {', '.join(waiting)}"] if waiting else [])]
    (out / "report.txt").write_text("\n".join(report) + "\n", encoding="utf-8")
    print("\n".join(report))
    sys.exit(1 if fails else 0)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cards", type=Path, help="<video>/text/cards-v<k>.json")
    ap.add_argument("--scenes", default="", help="only these, comma-separated: S04,S07")
    a = ap.parse_args()
    if not features.check("raqm"):
        die("Pillow without libraqm: Arabic would come out unjoined (rules/ARABIC-TEXT.md §1)")
    with record.timed(a.cards, "text_cards.py"):
        make(a.cards.expanduser(), [x.strip() for x in a.scenes.split(",") if x.strip()])


if __name__ == "__main__":
    main()
