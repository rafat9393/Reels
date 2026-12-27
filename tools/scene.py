#!/usr/bin/env python3
"""Scenes in AniCraft, from the executor's scripts to their frames (stages 04 and 05).

  python3 tools/scene.py build  <video> S03 [S04 ...]             # builds, checks, and draws each one's moments
  python3 tools/scene.py build  <video> S03 --look 1.2,3.4        # the same, with these moments too
  python3 tools/scene.py export <video> S03 [S04 ...]             # full-size frames, and a preview with the voice
  python3 tools/scene.py export <video> --version 1               # the whole reel: renders/preview-v1.mp4

Several scenes are built in the reel's order, each from how the one before it ends now, and with them a scene built before that
continues one whose end has changed.

The script is scenes/S03/scene.jsonl, one JSON object a line (# starts a comment). The opening of the stage begins it with what the
scene's card says: the scene it continues, each drawing and part when it enters, and the lines. What moves, turns and leaves is added
under it, and any line of it may be changed.

  {"background": "#101828"}
  {"continue": "S02", "drop": ["N07"]}
  {"add": "N03", "without": ["inner"]}
  {"add": "N03.inner", "at": 2.4}
  {"move": "N03.outer", "at": 1.6, "for": 0.5, "from": {"rotation": 0}, "to": {"rotation": -70}, "ease": "BackOut"}
  {"move": "camera", "at": 2, "for": 1.2, "to": {"zoom": 130, "x": 600, "y": 800}, "ease": "CubicInOut"}
  {"swap": "N04", "to": "N05", "at": "L01-02"}
  {"remove": "N04", "at": 3.4}
  {"text": "L01-02", "until": 4.2}
  {"cmd": "layer.set_opacity", "params": {"layer": "@N04", "opacity": 60}}

Times are seconds from the scene's start, or a line of the voice: "L01-02" (it starts), "L01-02.end", "L01-02+0.3".
add     a drawing (vectors/N03: every part on a layer of its own, N03.<part>, and what is in no part N03.static; each turns about
        its pivot and follows its parent), or another SVG of the video ("svg": its path). x, y: where its centre sits (default the
        frame's centre). "scale", or "size": the px of its longer side on the frame. "at", "until" (default the whole scene),
        "rotation", "alpha", "behind": a name it goes under. "depth": px behind the stage, so that it moves less under the camera;
        for a drawing with parts one number, or {"<part>": px}. "filters", "blend": as AniCraft takes them. The first one
        added is at the back, except that what has more depth is drawn behind what has less.
        "without": the parts not on the stage yet, with what follows them. {"add": "N03.inner"} brings one in, here or in a later
        scene the drawing is carried into, in its place in the drawing as it stands: no place or size is given.
continue the elements the scene before ended with, as they stood on its last frame, except "drop", or of its drawings those
        in "keep" alone; what a cmd changed there is not carried over.
move    x, y (px on the stage; for a part, where the centre of its drawing would be), scale (1 = as placed), rotation (degrees)
        and alpha (0–1); of the camera x, y, zoom (percent: 100 is the whole frame) and rotation. "to" is where it ends; "from" is
        where it starts, and where an element added in this scene stands until its first move. What ends at scale 0 or alpha 0
        has left the stage. "ease": a preset name or any easing AniCraft takes; without it the move is linear. A move of N03
        carries a drawing with parts whole. A part goes to where another stands by what is between their pivots, as the opening prints them.
swap    the element shows another drawing in its place, at its scale. remove: it leaves the stage.
text    the line's card, typed from the start of the line in the voice, on top of everything and fixed to the screen, until
        "until" (default the scene's end), where text/cards-v<k>.json put it, or at "x", "y".
cmd     any AniCraft command (python3 tools/commands.py anicraft <word>), its frames from 0. "@name" is the layer of an element, a
        text or the camera, "@name#symbol" its symbol; with "as": "x" its answer is kept, "@x#symbol" being one value of it. Those
        before the first move or swap run when everything is placed and nothing has moved yet, the others last.

build draws, in the scene's folder, qa/look.png: large, how the scene before ended, how this one starts and how it ends, over the change
its card says; then its other moments, never more than a second apart. And in renders/, at full size: every moment of the model scene;
of any other scene its start, its change (the moment least like the other two, the text aside) and its end. Those that are not as before
are named apart.
It FAILs a text gone before its line is spoken, and one outside the safe area or under 4.5:1 on what is behind it at any moment.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import sys
import time
from pathlib import Path

from lib import paths, record

SMALL = 0.25        # of a scene's frames, all of them: they are counted, and its moments are seen among them


# ---------- build ----------

def contrast(plan, ani, folder: Path) -> list[str]:
    """Each card's colours on what is really behind it at every moment of the scene while its line is up, the texts hidden."""
    from PIL import Image
    from lib import cards
    from lib.frame import CONTRAST, FPS, hexc, letters_mask, worst
    texts, shots, fails = [t for t in plan.texts if "layer" in t], {}, []
    for t in texts:
        ani.run("layer.toggle_visible", layer=t["layer"], on=False)
    for t in texts:
        c, found = t["card"], []
        with Image.open(c["dir"] / c["file"]) as im:
            card = im.convert("RGBA")
        mask = letters_mask(card, *cards.corner(card, t["x"], t["y"]))
        typed = min(t["start"] + len(t["steps"]) * t["each"], t["end"] - 1)
        for f in sorted({typed, t["end"] - 1, *(m for m in plan.moments() if typed < m < t["end"])}):
            if f not in shots:
                ani.run("file.export_png", path=str(folder / f"{f}.png"), frame=f, confirm=True)
                with Image.open(folder / f"{f}.png") as im:
                    shots[f] = im.convert("RGB")
            for label in ("ink", "accent") if "{" in c["text"] else ("ink",):
                found.append((*worst(shots[f], c[label], mask), label, f))
        ratio, behind, label, f = min(found)
        if ratio < CONTRAST:
            fails.append(f"contrast {t['id']}: {label} {c[label]} at worst {ratio:.2f}:1, on {hexc(behind)} at {f / FPS:.2f} s, under {CONTRAST}:1: "
                         "another place, or another colour in a new text/cards-v<k>.json")
    return fails


def table_of(video: Path):
    from lib.script import Scenes, Script
    return Scenes(paths.newest(video / "script", "scenes"), Script(paths.newest(video / "script", "script")).order)


def change(plan, small: list[Path]) -> list[int]:
    """The moment between a scene's start and its end that shows what neither of them does: the one least like both, the text aside."""
    from PIL import Image, ImageChops, ImageDraw, ImageStat

    def seen(f: int) -> Image.Image:
        with Image.open(small[f]) as file:
            im = file.convert("RGB")
        for t in plan.texts:
            w, h = t["card"]["size"]
            ImageDraw.Draw(im).rectangle([SMALL * v for v in (t["x"] - w / 2, t["y"] - h / 2, t["x"] + w / 2, t["y"] + h / 2)], fill="black")
        return im
    first, *between, last = plan.moments()
    ends = [seen(first), seen(last)]
    return [max(between, key=lambda f: min(sum(ImageStat.Stat(ImageChops.difference(seen(f), end)).mean) for end in ends))] if between else []


def each_second(moments: list[int]) -> list[int]:
    """A scene's moments, and others between two that are more than a second apart: where nothing moves, the same picture comes again."""
    from lib.frame import FPS
    out = moments[:1]
    for a, b in zip(moments, moments[1:]):
        parts = -(-(b - a) // FPS)
        out += [a + (b - a) * i // parts for i in range(1, parts)] + [b]
    return out


def look_sheet(sc, moments: list[int], small: list[Path], first: Path) -> None:
    """How the scene before ended, how this one starts and how it ends, over the change its card says; then its other moments, near
    the size a phone shows them."""
    from PIL import Image
    from lib import guides, sheets
    from lib.frame import FPS, H, W
    from lib.script import field

    def tile(label: str, file: Path, size: tuple[int, int]) -> sheets.Tile:
        with Image.open(file) as im:
            return sheets.Tile(im.convert("RGB").resize(size, Image.LANCZOS), label)
    large, ended = [(f"{sc.sid} starts", first), (f"{sc.sid} ends", sc.dir / "qa" / "last.png")], sc.before and sc.before.dir / "qa" / "last.png"
    if ended and ended.is_file():
        large.insert(0, (f"{sc.before.sid} ended", ended))
    rows = [sheets.under(sheets.grid([tile(*x, (W // 2, H // 2)) for x in large], cols=3), [field(table_of(sc.video).card(sc.sid), "التحول") or ""], 28)]
    if others := [tile(f"{f / FPS:.2f} s", small[f], (W // 4, H // 4)) for f in each_second(moments)[1:-1]]:
        rows.append(sheets.grid(others, cols=6))
    sheets.saved(guides.column(rows), sc.dir / "qa" / "look.png")


def refusals(sc, ani, refused: list) -> None:
    print(f"FAIL {sc.sid}: AniCraft refused {len(refused)} steps; nothing was saved")
    for line, e in refused:
        print(f"line {line or '-'}: {e.command} {json.dumps(e.params, ensure_ascii=False)}\n    {e.message}\n    takes {ani.takes(e.command)}")
        record.failed(sc.video, "AniCraft", e.command, e.params, e.message, sc.sid)


def build_one(sc, plan, looks: list[int]) -> tuple[bool, bool]:
    """One scene in AniCraft: whether it was built, so that the next can continue it, and whether its checks passed."""
    from PIL import Image
    from lib import sheets
    from lib.anicraft import AniCraft, Builder
    from lib.frame import H, W
    from lib.media import frames_in
    tmp, qa, renders = sc.dir / "tmp", sc.dir / "qa", sc.dir / "renders"
    shutil.rmtree(tmp, ignore_errors=True)      # the frames the checks read, gone when they are done
    for d in (qa, renders, tmp / "small", tmp / "text"):
        d.mkdir(parents=True, exist_ok=True)
    with AniCraft() as ani:
        b = Builder(plan, ani)
        b.build()
        if b.refused:
            refusals(sc, ani, b.refused)
            return False, False
        ani.run("file.save", path=str(sc.document), confirm=True)
        answers = [ani.run("file.export_png_sequence", dir=str(tmp / "small"), scale=SMALL, confirm=True)]
        frames, model = frames_in(tmp / "small"), table_of(sc.video).model == sc.sid
        moments = plan.moments() if model else [0, *(change(plan, frames) if len(frames) == sc.frames else []), sc.frames - 1]
        full = {f: tmp / f"f{f:03d}.png" for f in sorted({*moments, *looks})}
        answers += [ani.run("file.export_png", path=str(p), frame=f, confirm=True) for f, p in full.items()]
        fails = contrast(plan, ani, tmp / "text")
    new = fresh(full, renders)
    if any(a.get("left_out") for a in answers):
        fails.append("left_out: AniCraft drew a frame in part, past its work limit: unpack nested symbols, or repeat less")
    if built := len(frames) == sc.frames:
        with Image.open(full[sc.frames - 1]) as im:
            im.convert("RGB").resize((W // 2, H // 2), Image.LANCZOS).save(qa / "last.png")
        look_sheet(sc, plan.moments(), frames, full[0])
        sc.end.write_text(json.dumps({**plan.ends_as(), "from": plan.sources()}, ensure_ascii=False, indent=1), encoding="utf-8")
    else:
        fails.append(f"count: {len(frames)} frames, the voice gives {sc.frames}: a command made a layer longer")
    shutil.rmtree(tmp)
    report = [f"{'FAIL' if fails else 'ok'} {sc.sid}", *(f"FAIL {f}" for f in fails)]
    (qa / "report.txt").write_text("\n".join(report) + "\n", encoding="utf-8")
    print("\n".join(report))
    sheets.together(sc.sid, [qa / "look.png", *(full[f] for f in looks)])
    named = [full[f] for f in moments]
    print(f"at full size, {'every moment' if model else 'its start, its change and its end'}, in <video>/{renders.relative_to(sc.video)}: " + " ".join(f.name for f in named) + (
        "" if new.issuperset(named) else f"; not as before: {' '.join(f.name for f in named if f in new) or 'none'}"))
    record.passed(sc.video, "AniCraft", sc.sid, [(s["cmd"], s["params"]) for s in ani.steps if "error" not in s])
    return built, not fails


def fresh(full: dict[int, Path], renders: Path) -> set[Path]:
    """Moves a scene's moments into renders/ in place of those of its last build, and answers with the ones that none of those was."""
    from PIL import Image

    def seen(file: Path) -> str:
        with Image.open(file) as im:
            return hashlib.sha256(im.convert("RGB").tobytes()).hexdigest()
    old, now, new = [*renders.glob("f[0-9]*.png")], {f: seen(file) for f, file in full.items()}, set()
    before = set(map(seen, old))
    for file in old:
        file.unlink()
    for f, file in full.items():
        full[f] = Path(shutil.move(file, renders / file.name))
        if now[f] not in before:
            new.add(full[f])
    return new


def moments_asked(sc, text: str | None) -> list[int]:
    from lib.stage import Bad
    try:
        return [min(sc.frame(float(x) if re.fullmatch(r"[\d.]+", x) else x, "--look"), sc.frames - 1) for x in paths.listed(text)]
    except Bad as e:
        raise paths.Fail(str(e)) from None


ASKED = ("أول المشهد وآخره وحدهما: هل يُرى بينهما، بلا الكاميرا ولا النص، «التحول» المكتوب تحتهما؟ وهل بدأ كما انتهى ما قبله، أو كما في بطاقته؟ "
         "ثم لحظاته، بلا الكاميرا ولا النص: هل يتغير ما يُرى من كل لحظة إلى التي بعدها، وكل معنى لحظة نطقه، والإطار ممتلئ؟")


def build(video: Path, a) -> int:
    from lib import sheets, stage
    from lib.anicraft import Refused
    if a.look and len(set(a.scenes)) > 1:
        raise paths.Fail("--look names moments of one scene")
    todo, ends, stopped, failed = stage.scenes(video, a.scenes), {}, set(), set()
    looks = moments_asked(todo[0], a.look)

    def ready(sc) -> stage.Plan | None:
        """The scene's plan, or None once what stops it is printed."""
        began = time.time()
        if not sc.script.is_file():
            print(f"FAIL {sc.sid}: no {sc.script}")
        else:
            plan = stage.Plan(sc, ends)
            ends[sc.sid] = plan.ends_as()
            if plan.continued in stopped:
                print(f"FAIL {sc.sid} waits: it continues {plan.continued}, which was not built")
            elif plan.errors:
                print(f"FAIL {sc.sid}: {len(plan.errors)} lines to correct in {sc.script}; it was not built")
                print("\n".join(f"line {n}: {said}" for n, said in plan.errors))
                for refused in plan.unfit:
                    record.failed(video, "AniCraft", *refused, sc.sid)
            else:
                return plan
        stopped.add(sc.sid)
        record.log_time(video, f"scene.py build {sc.sid}: its script", began, False)

    def one(sc) -> int:
        ends.clear()      # from how the scene before it was built just now
        if not (plan := ready(sc)):
            return 1
        try:
            built, passed = build_one(sc, plan, looks if sc.sid == todo[0].sid else [])
        except (paths.Fail, Refused, OSError, ValueError, KeyError) as e:      # one scene that stops must not hide the others
            print(f"FAIL {sc.sid}: {e.command + ': ' if isinstance(e, Refused) else ''}{e}")
            built = passed = False
        sys.stdout.flush()
        (failed if built else stopped).update([] if passed else [sc.sid])
        return not passed
    asked = {sc.sid: ready(sc) for sc in todo}      # every script is read before AniCraft starts
    for sc in stage.scenes(video, []):
        if sc.sid not in asked and sc.before and sc.before.sid in asked and str(sc.before.end.relative_to(video)) in sc.changed():
            print(f"{sc.sid} too: it continues {sc.before.sid}, whose end has changed")
            asked[sc.sid] = True
        if asked.get(sc.sid):
            record.timed(video, f"scene.py build {sc.sid}", one, sc)
    bad = [sid for sid in asked if sid in stopped | failed]
    if len(asked) > 1:
        print(f"{len(asked) - len(bad)} of {len(asked)} scenes ok" + (f"; FAIL {', '.join(bad)}" if bad else ""))
    if stale := [sc.sid for sc in stage.scenes(video, []) if sc.sid not in asked and sc.changed()]:
        print(f"build again, for what they start from has changed: {', '.join(stale)}")
    if any(asked[sc.sid] and sc.dir / "qa" / "look.png" not in sheets.AS_BEFORE for sc in stage.scenes(video, list(asked)) if sc.sid not in stopped):
        print(ASKED)
    return 1 if bad else 0


# ---------- export ----------

def draw_frames(sc) -> list[Path]:
    """The scene's full-size frames, drawn when it was built after them."""
    from PIL import Image
    from lib.anicraft import AniCraft
    from lib.frame import H, W
    if why := sc.unbuilt():
        raise paths.Fail(why)
    out = sc.dir / "frames"
    if not (files := sc.drawn()):
        shutil.rmtree(out, ignore_errors=True)
        out.mkdir()
        with AniCraft(str(sc.document)) as ani:
            if ani.run("file.export_png_sequence", dir=str(out), confirm=True).get("left_out"):
                raise paths.Fail(f"{sc.sid}: AniCraft drew a frame in part (left_out)")
        if not (files := sc.drawn()):
            raise paths.Fail(f"{sc.sid}: {len(list(out.glob('*.png')))} frames, the voice gives {sc.frames}")
    if sizes := {Image.open(f).size for f in files} - {(W, H)}:
        raise paths.Fail(f"{sc.sid}: frames of {sorted(sizes)}, not {W}×{H}")
    return files


def export(video: Path, a) -> int:
    from PIL import Image
    from lib import guides, media, sheets, stage
    from lib.anicraft import Refused
    if bool(a.scenes) == bool(a.version):
        raise paths.Fail("export takes scenes, or --version for the whole reel")
    asked, runs, bad = stage.scenes(video, a.scenes), [], []      # runs: scenes that follow each other are seen in one preview
    for sc in asked:
        try:
            files = draw_frames(sc)
        except (paths.Fail, Refused) as e:
            bad.append(f"FAIL {e}")
            continue
        if runs and runs[-1][-1][0].sid == getattr(sc.before, "sid", None):
            runs[-1].append((sc, files))
        else:
            runs.append([(sc, files)])
    if bad:
        print("\n".join(bad))
        return 1
    sound = media.voice(video, stage.timings(video))
    for run in runs:
        first, last = run[0][0], run[-1][0]
        out = video / "renders" / (f"preview-v{a.version}.mp4" if a.version else f"preview-{first.sid}-{last.sid}.mp4") if first is not last else first.dir / "qa" / "preview.mp4"
        length = media.preview([f for _, files in run for f in files], out, sound, first.start)
        print(f"preview: {out} ({length:.2f} s)")
    if a.version:
        tiles = []
        for sc in asked:
            with Image.open(sc.dir / "renders" / "f000.png") as first, Image.open(sc.dir / "qa" / "last.png") as last:
                tiles.append(sheets.Tile(guides.row([sheets.framed(im, 5, safe=False) for im in (first, last)]), sc.sid))
        sheets.together("every scene as it starts and as it ends", sheets.pages(tiles, video / "renders" / f"board-v{a.version}.png", cols=4),
                        "الريل متتاليًا: هل يختلف كل مشهد عن جاره؟ وهل يبدأ من حيث انتهى ما قبله، أو ينتقل بما في بطاقته؟")
    return 0


# ---------- what the opening of a stage gives ----------

def brief(video: Path, names: list[str]) -> int:
    """What each scene is built from, and its script begun from its card."""
    from PIL import Image
    from lib import sheets, stage
    from lib.script import Scenes, Script
    asked, script = stage.scenes(video, names), Script(paths.newest(video / "script", "script"))
    table, cards = Scenes(paths.newest(video / "script", "scenes"), script.order), stage.cards_of(video)
    pictures = {}
    for sc in asked:
        print("\n".join(of_scene(sc, table, script, cards, {x.sid for x in asked}, pictures)) + "\n")
    if len(asked) == 1:      # its parts too, for the scene that the others are made after
        sheets.together(asked[0].sid, [f for file in pictures for f in (file, file.with_name("parts.png")) if f.is_file()])
    else:
        tiles = []
        for file, said in pictures.items():
            with Image.open(file) as im:
                tiles.append(sheets.Tile(sheets.framed(im, 2, safe=False), said))
        sheets.together("the scenes' drawings", sheets.pages(tiles, video / "scenes" / "drawings.png", cols=4, per=4))
    return 0


def begun(sc, table, cards: dict) -> list[dict]:
    """The lines of a scene's script that its card already says. A text leaves when a later one takes its place."""
    from lib.stage import own_name, rig_of
    own = lambda drawing, part: own_name(rig_of(sc.video / "vectors" / drawing), part) or part
    order = [r.id for r in table.rows]
    now = order.index(sc.sid)
    row, on = table.rows[now], set(table.rows[now - 1].drawings) if now else set()      # on: what is on the stage
    stays = sorted(on & set(row.drawings))
    out, first = [{"continue": order[now - 1], **({"keep": stays} if on - set(stays) else {})}] if stays else [], {}
    there = {x["name"] for x in json.loads(sc.before.end.read_text(encoding="utf-8"))["elements"]} if stays and sc.before.end.is_file() else set()
    for i, r in enumerate(table.rows):      # a part stands with its drawing, unless a card brings it in later
        for m in r.moments():
            for name in m.enters:
                first.setdefault(name, (i, sc.frame(m.at) if i == now else 0))
    for m in sorted(row.moments(), key=lambda m: sc.frame(m.at)):
        f = sc.frame(m.at)
        at = {"at": m.at} if f else {}
        for name in m.enters:
            drawing, _, part = name.partition(".")
            if not part and drawing not in on:
                late = [x.partition(".")[2] for x, when in first.items() if x.startswith(f"{drawing}.") and when > (now, f)]
                on |= {drawing, *(x for x in first if x.startswith(f"{drawing}.") and x.partition(".")[2] not in late)}
                out.append({"add": drawing, **at, **({"without": [own(drawing, x) for x in late]} if late else {})})
            elif part and name not in on and first[name] == (now, f):
                on.add(name)
                out += [{"add": put, **at}] if (put := f"{drawing}.{own(drawing, part)}") not in there else []
    box = lambda lid: cards.get(lid, {}).get("box") or (0, 0, 0, 0)
    meet = lambda a, b: a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]
    for i, lid in enumerate(sc.lines):
        after = next((x for x in sc.lines[i + 1:] if meet(box(lid), box(x))), None)
        until = after if after and sc.voice[after][0] >= sc.voice[lid][1] else f"{lid}.end"      # a line may start just before the one before it ends
        out.append({"text": lid, **({"until": until} if after else {})})
    return out


def of_scene(sc, table, script, cards: dict, asked: set[str], pictures: dict[Path, str]) -> list[str]:
    row = next((r for r in table.rows if r.id == sc.sid), None)
    out = [re.sub(r"^\| الرسم \|.*?\n\n", "", table.card(sc.sid), flags=re.M | re.S), "", f"{sc.sid} is {sc.length:.2f} s; its lines, in its seconds:"]
    for lid in sc.lines:
        (b, e), c = sc.voice[lid], cards.get(lid)
        out.append(f"{lid} {max(b, 0):.2f}–{min(e, sc.length):.2f}: {script.lines[lid].text}" + (
            f" [{c['size'][0]}×{c['size'][1]} at {c['x']:g},{c['y']:g}]" if c else " [no card]"))
    for name in sorted(row.drawings) if row else []:
        out += of_drawing(sc, name, pictures)
    if (before := sc.before) and before.sid not in asked:
        if before.end.is_file():
            e = json.loads(before.end.read_text(encoding="utf-8"))
            show = lambda s: ", ".join(f"{k} {round(x, 2):g}" for k, x in s.items())
            out += [f"{before.sid} ended so: background {e['background']}; camera {show(e['camera'])}", *(f"{x['name']}: {show(x['state'])}" for x in e["elements"])]
            pictures[before.dir / "qa" / "last.png"] = f"{before.sid} ended"
        else:
            out.append(f"{before.sid} is not built yet")
    if row and not sc.script.is_file():
        sc.dir.mkdir(parents=True, exist_ok=True)
        sc.script.write_text("".join(json.dumps(d, ensure_ascii=False) + "\n" for d in begun(sc, table, cards)), encoding="utf-8")
    return [*out, f"scenes/{sc.sid}/scene.jsonl:", sc.script.read_text(encoding="utf-8").strip()]


def of_drawing(sc, name: str, pictures: dict[Path, str]) -> list[str]:
    from lib import stage, svg
    d = sc.video / "vectors" / name
    if rig := stage.rig_of(d):
        said = lambda p: f"{name}.{p['part']}" + ("" if p["part"] == "static" else f" (pivot {p['pivot'][0]:g},{p['pivot'][1]:g}" + (f", follows {p['parent']})" if p["parent"] else ")"))
        out = [f"{name}, bottom to top: " + ", ".join(said(rig["parts"][p]) for p in rig["order"])]
    else:
        out = [f"{name}: one piece" if (d / "drawing.svg").is_file() else f"{name}: not drawn yet: vectors.py draw"]
    if file := next((p for p in (d / f"drawing-{sc.sid}.png", d / "drawing.png") if p.is_file()), None):
        pictures.setdefault(file, f"{sc.sid} {name}")
    for view in svg.views(d) if (d / "views.json").is_file() else []:
        if view["scene"] == sc.sid and len(view) > 1:
            out.append("  drawn for this scene: " + json.dumps({k: x for k, x in view.items() if k != "scene"}, ensure_ascii=False))
    return out


def run() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name, fn in (("build", build), ("export", export)):
        p = sub.add_parser(name)
        p.add_argument("video")
        p.add_argument("scenes", nargs="*" if name == "export" else "+", metavar="scene")
        p.set_defaults(fn=fn)
        if name == "build":
            p.add_argument("--look", help="more moments to see at full size: 1.2,3.4")
        if name == "export":
            p.add_argument("--version", type=int, help="the whole reel, as renders/preview-v<version>.mp4")
    a = ap.parse_args()
    video = paths.video(a.video)
    if a.cmd == "build":      # a line of time.log for each scene
        return build(video, a)
    return record.timed(video, f"scene.py {a.cmd} {' '.join(a.scenes) or f'--version {a.version}'}", a.fn, video, a)


if __name__ == "__main__":
    paths.main(run)
