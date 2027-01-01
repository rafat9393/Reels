#!/usr/bin/env python3
"""Scenes in AniCraft, from the executor's scripts to their frames (stages 04 and 05).

  python3 tools/scene.py build  <video> S03 [S04 ...]             # builds, checks, and draws each one's moments
  python3 tools/scene.py build  <video> S03 --look 1.2,3.4        # the same, with these moments too
  python3 tools/scene.py export <video> S03 [S04 ...]             # full-size frames, and a preview with the voice
  python3 tools/scene.py export <video> --version 1               # the whole reel: renders/preview-v1.mp4

The script is the scene's own, scenes/S03/scene.jsonl, as stage 02 wrote it (tools/board.py --help) and with what moves it:

  {"move": "N02.man.arm", "at": 0.4, "for": 0.4, "by": {"rotation": 35}, "ease": "BackOut"}
  {"move": "N02.man.head", "at": 1.3, "for": [0.12, 0.3, 0.6], "by": [{"rotation": 14}, {"rotation": -6}, {}], "ease": ["CubicOut", "BackOut", "SineInOut"]}
  {"move": {"N02.man": [{"x": 30}, {}], "N02.man.arm": [{"rotation": -40}, {}], "camera": [{"zoom": 1.08}, {}]}, "at": "L01-02", "for": [0.1, 0.4]}
  {"cmd": "layer.select", "params": {"layer": "@N02.man", "select": true}}

move    also of a joint, which bends the drawing there with all that lies beyond it, and of a part, about its axis, each by its name.
        A run of moves is one line: "by" or "to" is a list of states, taken one after another, with one "for" and one "ease" for all or a
        list of them; and one "at", from which each starts as the one before it ends, or a list. In a run "by" counts from where the line
        found the element, so {} is back there. A swap may stand where one of its moves ends and the next starts, in a line after it.
        An act of several is one line too: each by its name, with its own run of "by", on the times and easings of the line.
add     also "filters": as AniCraft takes them; "without": ["hat"], a part of it that does not come with it: {"add": "N02.man.hat", "at": 2}
        brings it in later, where it lies.
cmd     any AniCraft command (python3 tools/commands.py anicraft <word>), its frames from 0. "@name" is the layer of an element, a text or
        the camera, "@name#symbol" its symbol; with "as": "x" its answer is kept, "@x#symbol" being one value of it. Those before the first
        move or swap run when everything is placed and nothing has moved yet, the others last. What it changes is not carried over to a
        scene that continues this one.

With the scenes named, one that was built before and continues one of them is built again when its end has changed.

build draws, in the scene's folder, qa/look.png: large, how the scene before ended, how this one starts and how it ends, over what
«الحركة» says of it; then its other moments, never more than a second apart. And in renders/, at full size: every moment of the model scene; of
any other scene its start, its change (the moment least like the other two, the text aside) and its end. Those that are not as before are
named apart.
It FAILs a text gone before its line is spoken, and one outside the safe area or under 4.5:1 on what is behind it at any moment; and a row of
«الحركة» that the scene does less than, or not with its line: from 0.3 s before the line starts until the next one does. px: how far the middle
of a thing goes over the stage, of a joint or a part over the thing it is of; °: its own turn or bend; ×: its own growth.

export has Gemini Decision look at each scene that passes, by its clip without the voice: it FAILs one in which what a row of «الحركة» says is not
seen to happen, or in which someone or something stands on nothing, a broken piece is left in the air, a limb has no body or a large part of
something is missing. Its answer is a reason to look, and the same scene is not asked about twice.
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

def unread(plan, ani, folder: Path) -> list[str]:
    """Each line's colours on what AniCraft draws behind it at every moment while it is up."""
    from PIL import Image
    from lib import view
    for t in plan.texts:
        ani.run("layer.toggle_visible", layer=t["layer"], on=False)

    def shot(f: int) -> Image.Image:
        ani.run("file.export_png", path=str(folder / f"{f}.png"), frame=f, confirm=True)
        with Image.open(folder / f"{f}.png") as im:
            return im.convert("RGB")
    return view.unread(plan, shot)


def change(plan, small: list[Path]) -> list[int]:
    """The moment between a scene's start and its end that shows what neither of them does: the one least like both, the text aside."""
    from PIL import ImageChops, ImageStat
    from lib.motion import bare
    first, *between, last = plan.moments()
    ends = [bare(plan, small[f]) for f in (first, last)]
    return [max(between, key=lambda f: min(sum(ImageStat.Stat(ImageChops.difference(bare(plan, small[f]), end)).mean) for end in ends))] if between else []


def each_second(moments: list[int]) -> list[int]:
    """A scene's moments, and others between two that are more than a second apart: where nothing moves, the same picture comes again."""
    from lib.frame import FPS
    out = moments[:1]
    for a, b in zip(moments, moments[1:]):
        parts = -(-(b - a) // FPS)
        out += [a + (b - a) * i // parts for i in range(1, parts)] + [b]
    return out


def look_sheet(sc, moments: list[int], small: list[Path], first: Path) -> None:
    """How the scene before ended, how this one starts and how it ends, over what is to be seen in it; then its other moments, near the size a
    phone shows them."""
    from PIL import Image
    from lib import guides, sheets, view
    from lib.frame import FPS, H, W
    from lib.script import scenes_of
    from lib.stage import Plan

    def tile(label: str, file: Path, size: tuple[int, int]) -> sheets.Tile:
        with Image.open(file) as im:
            return sheets.Tile(im.convert("RGB").resize(size, Image.LANCZOS), label)
    large = [(f"{sc.sid} starts", first), (f"{sc.sid} ends", sc.dir / "qa" / "last.png")]
    if before := sc.before:
        if not (ended := before.dir / "qa" / "last.png").is_file():      # it is not built yet: as its script says it
            view.frame(Plan(before), before.frames - 1).save(ended := sc.dir / "tmp" / "before.png")
        large.insert(0, (f"{before.sid} ended", ended))
    rows = [sheets.under(sheets.grid([tile(*x, (W // 2, H // 2)) for x in large], cols=3), scenes_of(sc.video).change(sc.sid), 28)]
    if others := [tile(f"{f / FPS:.2f} s", small[f], (W // 4, H // 4)) for f in each_second(moments)[1:-1]]:
        rows.append(sheets.grid(others, cols=6))
    sheets.saved(guides.column(rows), sc.dir / "qa" / "look.png")


def refusals(sc, ani, refused: list) -> None:
    print(f"FAIL {sc.sid}: AniCraft refused {len(refused)} steps; nothing was saved")
    for line, e in refused:
        print(f"line {line or '-'}: {e.command} {json.dumps(e.params, ensure_ascii=False)}\n    {e.message}\n    takes {ani.takes(e.command)}")
        record.failed(sc.video, "AniCraft", e.command, e.params, e.message, sc.sid)


def build_one(sc, plan, looks: list[int]) -> bool:
    """One scene in AniCraft, and whether its checks passed."""
    from PIL import Image
    from lib import motion, sheets
    from lib.anicraft import AniCraft, Builder
    from lib.frame import H, W
    from lib.media import frames_in
    from lib.script import scenes_of
    from lib.stage import told_apart
    tmp, qa, renders = sc.dir / "tmp", sc.dir / "qa", sc.dir / "renders"
    shutil.rmtree(tmp, ignore_errors=True)      # the frames the checks read, gone when they are done
    for d in (qa, renders, tmp / "small", tmp / "text"):
        d.mkdir(parents=True, exist_ok=True)
    with AniCraft() as ani:
        b = Builder(plan, ani)
        b.build()
        if b.refused:
            refusals(sc, ani, b.refused)
            return False
        ani.run("file.save", path=str(sc.document), confirm=True)
        answers = [ani.run("file.export_png_sequence", dir=str(tmp / "small"), scale=SMALL, confirm=True)]
        frames, model = frames_in(tmp / "small"), scenes_of(sc.video).model == sc.sid
        moments = plan.moments() if model else [0, *(change(plan, frames) if len(frames) == sc.frames else []), sc.frames - 1]
        full = {f: tmp / f"f{f:03d}.png" for f in sorted({*moments, *looks})}
        answers += [ani.run("file.export_png", path=str(p), frame=f, confirm=True) for f, p in full.items()]
        fails = unread(plan, ani, tmp / "text")
    new = fresh(full, renders)
    fails += motion.short(plan, scenes_of(sc.video).moves(sc.sid))
    if any(a.get("left_out") for a in answers):
        fails.append("left_out: AniCraft drew a frame in part, past its work limit: unpack nested symbols, or repeat less")
    if len(frames) == sc.frames:
        with Image.open(full[sc.frames - 1]) as im:
            im.convert("RGB").resize((W // 2, H // 2), Image.LANCZOS).save(qa / "last.png")
        look_sheet(sc, plan.moments(), frames, full[0])
        sc.built.write_text(json.dumps(plan.sources(), ensure_ascii=False, indent=1), encoding="utf-8")
    else:
        fails.append(f"count: {len(frames)} frames, the voice gives {sc.frames}: a command made a layer longer")
    shutil.rmtree(tmp)
    report = [f"FAIL {sc.sid}: {f}" for f in fails] or [f"ok {sc.sid}"]
    (qa / "report.txt").write_text("\n".join(report) + "\n", encoding="utf-8")
    print("\n".join(report))
    if len(frames) == sc.frames:
        record.made(sc.video, ("04", "05"), "scenes", {sc.sid: {**told_apart(sc), "drawings": json.dumps({k: v for k, v in plan.sources().items() if k.startswith("vectors")})}})
    sheets.together(sc.sid, [f for f in (qa / "look.png", *(full[f] for f in looks)) if f.is_file()])
    named = [full[f] for f in moments]
    print(f"at full size, {'every moment' if model else 'its start, its change and its end'}, in <video>/{renders.relative_to(sc.video)}: " + " ".join(f.name for f in named) + (
        "" if new.issuperset(named) else f"; not as before: {' '.join(f.name for f in named if f in new) or 'none'}"))
    record.passed(sc.video, "AniCraft", sc.sid, [(s["cmd"], s["params"]) for s in ani.steps if "error" not in s])
    return not fails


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


ASKED = ("أول المشهد وآخره وحدهما: هل يُرى بينهما، بلا الكاميرا ولا النص، ما كُتب تحتهما؟ وهل بدأ كما انتهى ما قبله، أو كما في بطاقته؟ "
         "ثم لحظاته: هل كل معنى لحظة نطقه، والإطار ممتلئ؟")


def build(video: Path, a) -> int:
    from lib import sheets, stage
    from lib.anicraft import Refused
    if a.look and len(set(a.scenes)) > 1:
        raise paths.Fail("--look names moments of one scene")
    todo = stage.scenes(video, a.scenes)
    looks = moments_asked(todo[0], a.look)
    for sc in stage.scenes(video, []):
        if sc.sid not in {x.sid for x in todo} and any(x.sid in sc.changed() for x in todo):
            print(f"{sc.sid} too: it continues a scene whose end has changed")
            todo.append(sc)
    todo = stage.scenes(video, [sc.sid for sc in todo])

    def ready(sc) -> stage.Plan | None:
        """The scene's plan, or None once what stops it is printed."""
        if not sc.script.is_file():
            print(f"FAIL {sc.sid}: no {sc.script}")
            return None
        if not (plan := stage.Plan(sc)).errors:
            return plan
        print(f"FAIL {sc.sid}: {len(plan.errors)} lines to correct in {sc.script}; it was not built")
        print("\n".join(f"line {n}: {said}" for n, said in plan.errors))
        for refused in plan.unfit:
            record.failed(video, "AniCraft", *refused, sc.sid)
        record.log_time(video, f"scene.py build {sc.sid}: its script", time.time(), False)
        return None

    def one(sc, plan) -> int:
        try:
            passed = build_one(sc, plan, looks if sc.sid == a.scenes[0] else [])
        except (paths.Fail, Refused, OSError, ValueError, KeyError) as e:      # one scene that stops must not hide the others
            print(f"FAIL {sc.sid}: {e.command + ': ' if isinstance(e, Refused) else ''}{e}")
            passed = False
        sys.stdout.flush()
        return not passed
    plans = {sc.sid: ready(sc) for sc in todo}      # every script is read before AniCraft starts
    bad = [sc.sid for sc in todo if not plans[sc.sid] or record.timed(video, f"scene.py build {sc.sid}", one, sc, plans[sc.sid])]
    if len(todo) > 1:
        print(f"{len(todo) - len(bad)} of {len(todo)} scenes ok" + (f"; FAIL {', '.join(bad)}" if bad else ""))
    if stale := [sc.sid for sc in stage.scenes(video, []) if sc.sid not in plans and sc.changed()]:
        print(f"build again, for what they start from has changed: {', '.join(stale)}")
    if any(plans[sc.sid] and sc.dir / "qa" / "look.png" not in sheets.AS_BEFORE for sc in todo):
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
    from lib import guides, judge, media, sheets, stage
    from lib.anicraft import Refused
    from lib.script import scenes_of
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
    sound = video / stage.timings(video)["audio"]["file"]
    for run in runs:
        first, last = run[0][0], run[-1][0]
        out = video / "renders" / (f"preview-v{a.version}.mp4" if a.version else f"preview-{first.sid}-{last.sid}.mp4") if first is not last else first.dir / "qa" / "preview.mp4"
        length = media.preview([f for _, files in run for f in files], out, sound, first.start)
        print(f"preview: {out} ({length:.2f} s)")
    fails = judge.moving(video, asked, scenes_of(video).moves)
    if a.version:
        tiles = []
        for sc in asked:
            with Image.open(sc.dir / "renders" / "f000.png") as first, Image.open(sc.dir / "qa" / "last.png") as last:
                tiles.append(sheets.Tile(guides.row([sheets.framed(im, 5, safe=False) for im in (first, last)]), sc.sid))
        sheets.together("every scene as it starts and as it ends", sheets.pages(tiles, video / "renders" / f"board-v{a.version}.png", cols=4),
                        "الريل متتاليًا: هل يختلف كل مشهد عن جاره؟ وهل يبدأ من حيث انتهى ما قبله، أو ينتقل بما في بطاقته؟")
    print("\n".join(f"FAIL {f}" for f in fails), end="\n" if fails else "")
    return 1 if fails else 0


# ---------- what the opening of a stage gives ----------

def brief(video: Path, names: list[str]) -> int:
    """What each scene is built from: its card, its lines on its own time with what moves with each, the joints and parts of its things, and its
    script."""
    import board
    from lib import sheets, stage
    from lib.script import scenes_of
    asked, table = stage.scenes(video, names), scenes_of(video)
    print("\n\n".join("\n".join(of_scene(sc, table, {x.sid for x in asked})) for sc in asked))
    if len(asked) > 1:
        shown = [page for page, held in board.pages(video).items() if {sc.sid for sc in asked} & set(held)]
    else:      # what moves by itself in its things too, for the scene that the others are made after
        used = stage.used(asked[0]) if asked[0].script.is_file() else []
        shown = [asked[0].dir / "board.png", *(video / "vectors" / name / "parts.png" for name in dict.fromkeys(x.partition(".")[0] for x in used))]
    print()
    sheets.together("as composed", [f for f in shown if f.is_file()])
    return 0


def of_scene(sc, table, asked: set[str]) -> list[str]:
    from lib import placed, stage, things
    script = stage.newest_script(sc.video)
    out = [table.card(sc.sid), "", f"{sc.sid} is {sc.length:.2f} s; its lines, in its seconds, and what moves with each:"]
    for lid in sc.lines:
        out.append(f"{lid} {max(sc.voice[lid][0], 0):.2f}–{min(sc.voice[lid][1], sc.length):.2f}: {script.lines[lid].text}")
        out += [f"  {a.name}, {a.how}: {a.said}" for a in table.moves(sc.sid) if a.line == lid]
    for name in stage.used(sc) if sc.script.is_file() else []:
        of, _, part = name.partition(".")
        whole, *inner = things.held(sc.video, of).whole(part)
        if inner:
            out.append(f"in {name}: " + ", ".join(p.part[len(part):].lstrip(".") + (" (a joint)" if p.joint else "" if p.pivot == p.centre and not p.tilt else " (about its axis)") for p in inner))
    if left := stage.as_in_image(sc) if sc.script.is_file() else []:
        out.append(f"as it stands in the scene's image: {placed.said(sc.video, sc.sid, left, tuple(stage.used(sc)))}")
    if (before := sc.before) and before.sid not in asked and before.script.is_file():
        e = stage.ended(sc.video, before.sid)
        show = lambda s: ", ".join(f"{k} {round(x, 2):g}" for k, x in s.items())
        out += [f"{before.sid} ended so: camera {show(e['camera'])}", *(f"{x['name']}: {show(x['state'])}" for x in e["elements"] if not x["root"])]
    return [*out, f"scenes/{sc.sid}/scene.jsonl:", sc.script.read_text(encoding="utf-8").strip() if sc.script.is_file() else "not written yet"]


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
