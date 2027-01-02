#!/usr/bin/env python3
"""The reel in FilmCraft, from its scenes, the voice and the executor's script to the checked file (stage 06).

  python3 tools/reel.py <video> [--look 12.4,30]         # builds edit/reel.fcproj, checks it, and draws the frames at these seconds
  python3 tools/reel.py <video> --version 1              # the same, then exports renders/reel-v1.mp4 and checks the file

It lays by itself every scene on V1 at its own time, the voice on A1 from 0, whole, and from A3 on every sound of edit/sfx, whose name
is its scene and its second in it: S02-1.6.wav. Then it runs edit/reel.jsonl, the executor's: music on A2, levels, transitions, and any
sound that has no such name. One FilmCraft command a line, as in §2 of the skill (python3 tools/commands.py filmcraft <word>; # starts a
comment). "as" names what a line makes (a list of names for an import of several files), and "@name" is its id in any later line.
"@S01" is the clip of a scene, "@scenes" all of them, "@voice" the voice's, "@S02-1.6" a sound's and "@sounds" all of theirs; a line
whose "clip" is several runs once for each. A file's path is absolute, or starts from the video's folder.

With --version it FAILs a moment to which a scene's script gives a sound, and no sound of its own that begins, or is loudest, within half a second
of it. The exported file is checked by its numbers, and by how far the voice stands in it over the music and the sounds: it FAILs a line that they come
within 10 dB of, or that a sound hides a word of. renders/qa/contact.png shows every join of two scenes, the safe area over it.
"""
from __future__ import annotations

import argparse
import json
import math
import re
from dataclasses import dataclass
from pathlib import Path

from lib import paths, record

LONGEST = 3 * 3600      # s: an export on a machine with no graphics card
NAMED = re.compile(r"(S\d{2,3})-(\d+(?:\.\d+)?)")
PRESET = "YouTube Shorts 1080×1920"
TITLE = 100            # characters
# The preset levels the reel to −14 LUFS under a peak of −1 dBTP, and the AAC encoding after it passed it by 0.7 dB on hard clicks.
SETTINGS = {"effects": {"loudness": {"true_peak_dbtp": -2.0}}}


class Refused(Exception):
    """A step FilmCraft refused."""

    def __init__(self, line: int, command: str, params: dict, message: str):
        super().__init__(message)
        self.line, self.command, self.params, self.message = line, command, params, message


class FilmCraft:
    """One FilmCraft session, its steps, and what their names stand for."""

    def __init__(self):
        from lib.mcp import Session
        self.names, self.items, self.steps = {}, {}, []
        self.session = Session([paths.program("filmcraft"), "mcp"], LONGEST)

    def __enter__(self) -> FilmCraft:
        return self

    def __exit__(self, *_) -> None:
        self.session.close()

    def run(self, command: str, params: dict, line: int = 0):
        from lib.mcp import flagged
        got = self.session.call("command_run", {"id": command, "params": params})
        result = got["value"] if got["value"] is not None else got["text"]
        wrong = [got["text"]] if got["isError"] else [*(map(str, result.get("errors") or []) if isinstance(result, dict) else []), *got["partial"]]
        if wrong:
            raise Refused(line, command, params, "; ".join(wrong))
        self.steps.append((line, command, params))
        if notes := flagged(result):
            print(f"line {line or '-'} {command} ({', '.join(notes)}): {json.dumps(result, ensure_ascii=False)}")
        return result


# ---------- before FilmCraft starts ----------

def read(script: Path, video: Path, known: set[str]) -> list[tuple[int, dict]]:
    """The executor's lines, with everything wrong in them found at once."""
    from lib import craft
    if not script.is_file():
        raise paths.Fail(f"no {script}")
    lines, bad = [], []

    def used(v) -> set[str]:
        if isinstance(v, (dict, list)):
            return set().union(*map(used, v.values() if isinstance(v, dict) else v))
        return {v[1:]} if isinstance(v, str) and v.startswith("@") else set()
    for n, raw in enumerate(script.read_text(encoding="utf-8").splitlines(), 1):
        if not raw.strip() or raw.lstrip().startswith("#"):
            continue
        try:
            d = json.loads(raw)
        except json.JSONDecodeError as e:
            bad.append(f"line {n}: not JSON: {e}")
            continue
        if not isinstance(d, dict) or "id" not in d or set(d) - {"id", "params", "as"} or not isinstance(d.get("params", {}), dict):
            bad.append(f'line {n}: a line is {{"id": "<command>", "params": {{...}}}}, with "as" to name what it makes')
            continue
        params = d.setdefault("params", {})
        if wrong := craft.unfit("filmcraft", d["id"], params):
            bad.append(f"line {n}: {d['id']}: {wrong}")
            record.failed(video, "FilmCraft", d["id"], params, wrong, "reel")
        if d["id"] == "file.import":
            params["paths"] = [str(video / Path(p).expanduser()) for p in params.get("paths", [])]
            bad += [f"line {n}: no file {p}" for p in params["paths"] if not Path(p).exists()]
        if missing := used(params) - known:
            bad.append(f"line {n}: nothing before it is named {', '.join(sorted(missing))}")
        known |= set(d["as"]) if isinstance(d.get("as"), list) else {d["as"]} if d.get("as") else set()
        lines.append((n, d))
    if bad:
        raise paths.Fail(f"{len(bad)} lines to correct in {script}; FilmCraft was not started\n" + "\n".join(bad))
    return lines


def first_frames(scenes: list) -> list[str]:
    """The first frame of every scene, once all of them are as they were last built."""
    why = [sc.unbuilt() or ("" if sc.drawn() else f"{sc.sid}: its frames are missing, or older than its last build: scene.py export") for sc in scenes]
    if any(why):
        raise paths.Fail("the scenes are not ready\n" + "\n".join(filter(None, why)))
    return [str(sc.drawn()[0]) for sc in scenes]


@dataclass
class Sound:
    """A file of edit/sfx where its name puts it."""
    name: str
    file: Path
    frame: int
    frames: int
    cut: dict                # its length on the sequence, when the reel ends before it does
    track: int = 3


def sounds(video: Path, timings: dict, script: Path) -> list[Sound]:
    """Every sound by its scene and its second there, each on the first track from A3 that is free then. A file that the script names
    is placed by the script."""
    from lib import media
    from lib.frame import FPS
    found, bad, total = [], [], sum(s["frames"] for s in timings["scenes"].values())
    said = script.read_text(encoding="utf-8") if script.is_file() else ""
    for file in sorted((video / "edit" / "sfx").glob("*")):
        if not (m := NAMED.fullmatch(file.stem)) or file.name in said:
            continue
        sid, second = m.group(1), float(m.group(2))
        scene = timings["scenes"].get(sid)
        if not scene or second > scene["length"]:
            bad.append(f"{file.name}: " + (f"{sid} is {scene['length']:.2f} s long" if scene else f"the reel has no {sid}"))
            continue
        frame, frames = scene["start_frame"] + round(second * FPS), math.ceil(media.duration(file) * FPS)
        found.append(Sound(file.stem, file, frame, frames, {"duration": {"frame": total - frame}} if frame + frames > total else {}))
    if bad:
        raise paths.Fail("sounds with no place in the reel\n" + "\n".join(bad))
    free = {}
    for s in sorted(found, key=lambda s: s.frame):
        while free.get(s.track, 0) > s.frame:
            s.track += 1
        free[s.track] = s.frame + s.frames
    return found


def silent(moments: list, starts: dict[str, float], folder: Path) -> list[str]:
    """The moments of the scenes' scripts with no sound of their own: a file that begins within half a second of the moment, or is loudest there."""
    from lib import media
    named = [(starts[m[1]] + float(m[2]), f) for f in sorted(folder.glob("*")) if (m := NAMED.fullmatch(f.stem)) and m[1] in starts]
    points, taken = [(at, at + media.loudest(f)) for at, f in named], {}

    def own(i: int, tried: set) -> bool:      # a file that another moment took is freed when that one has another
        for k in range(len(points)):
            if k not in tried and any(round(abs(p - starts[moments[i][0].sid] - moments[i][1]), 3) <= 0.5 for p in points[k]):
                tried.add(k)
                if k not in taken or own(taken[k], tried):
                    taken[k] = i
                    return True
        return False
    return [f"{sc.sid}-{t:g}: {said}" for i, (sc, t, said) in enumerate(moments) if not own(i, set())]


# ---------- the sequence ----------

def lay(fc: FilmCraft, video: Path, timings: dict, firsts: list[str], voice: Path, heard: list[Sound]) -> None:
    """What the timings settle: the sequence, the scenes, the voice and the sounds."""
    from lib.frame import FPS, H, W
    scenes, total = timings["scenes"], sum(s["frames"] for s in timings["scenes"].values())
    fc.run("file.newSequence", {"name": video.name, "width": W, "height": H, "fps": FPS, "audio": max([4, *(s.track for s in heard)])})
    fc.run("prefs.set", {"key": "media.indeterminateTimebase", "value": str(FPS)})      # 29.97 otherwise
    got = fc.run("file.import", {"paths": firsts, "imageSequence": True})
    fc.items = dict(zip(got["items"], scenes))
    for q in got.get("imageSequences") or []:
        sid = fc.items[q["item"]]
        if q["frames"] != scenes[sid]["frames"] or q.get("missing"):
            raise paths.Fail(f"{sid}: FilmCraft took in {q['frames']} frames of {scenes[sid]['frames']}, missing {q.get('missing')}")
    for item, (sid, s) in zip(got["items"], scenes.items()):
        fc.names[sid] = fc.run("timeline.place", {"item": item, "track": "V1", "frame": s["start_frame"], "duration": {"frame": s["frames"]}})["clips"][0]
    fc.names["scenes"] = [fc.names[sid] for sid in scenes]
    item = fc.run("file.import", {"paths": [str(voice)]})["items"][0]
    longer = {"duration": {"frame": total}} if timings["audio"]["length"] * FPS >= total else {}      # by a part of a frame, at most
    fc.names["voice"] = fc.run("timeline.place", {"item": item, "track": "A1", "frame": 0, **longer})["clips"][0]
    items = fc.run("file.import", {"paths": [str(s.file) for s in heard]})["items"] if heard else []
    for s, item in zip(heard, items):
        fc.names[s.name] = fc.run("timeline.place", {"item": item, "track": f"A{s.track}", "frame": s.frame, **s.cut})["clips"][0]
    fc.names["sounds"] = [fc.names[s.name] for s in heard]


def perform(fc: FilmCraft, lines: list[tuple[int, dict]]) -> None:
    """The executor's lines, each name as the id FilmCraft gave."""
    def ids(v):
        if isinstance(v, dict):
            return {k: ids(x) for k, x in v.items()}
        if isinstance(v, list):
            return [y for x in map(ids, v) for y in (x if isinstance(x, list) else [x])]
        return fc.names[v[1:]] if isinstance(v, str) and v.startswith("@") else v
    for n, d in lines:
        params, made = ids(d["params"]), []
        for clip in params["clip"] if isinstance(params.get("clip"), list) else [None]:
            got = fc.run(d["id"], params if clip is None else {**params, "clip": clip}, n)
            found = next((got[k] for k in ("clips", "items", "transition", "id") if got.get(k) not in (None, [])), None) if isinstance(got, dict) else None
            made += found if isinstance(found, list) else [found]
        if name := d.get("as"):
            if None in made:
                raise Refused(n, d["id"], params, f'it answers with no id that "{name}" could name: {json.dumps(got, ensure_ascii=False)}')
            fc.names.update(zip(name, made) if isinstance(name, list) else {name: made[0] if len(made) == 1 else made}.items())


def standing(fc: FilmCraft, timings: dict) -> list[str]:
    """What in the finished sequence is not where the voice's timings put it."""
    from lib.frame import FPS
    q, scenes, bad = fc.session.call("sequence_inspect", {})["value"], timings["scenes"], []
    clips = sorted((c for t in q["video"] for c in t["items"] if c["item"] in fc.items), key=lambda c: c["startFrame"])
    at = [(fc.items[c["item"]], c["startFrame"], c["durationFrames"]) for c in clips]
    want = [(sid, s["start_frame"], s["frames"]) for sid, s in scenes.items()]
    if [a[0] for a in at] != [w[0] for w in want]:
        bad.append(f"the scenes stand in the order {', '.join(a[0] for a in at)}; the voice's is {', '.join(scenes)}")
    else:
        bad += [f"{sid} starts at frame {b} and lasts {n}; the voice gives {b0} and {n0}" for (sid, b, n), (_, b0, n0) in zip(at, want) if (b, n) != (b0, n0)]
    voice = next((c for t in q["audio"] for c in t["items"] if c["clip"] == fc.names["voice"]), None)
    if not voice:
        bad.append("the voice is not on the sequence")
    elif voice["startFrame"] or voice["sourceIn"] or voice["speed"] != 1 or voice["durationFrames"] < int(timings["audio"]["length"] * FPS) - 1:
        bad.append(f"the voice starts at frame {voice['startFrame']} and lasts {voice['durationFrames']}, at speed {voice['speed']}: it stands whole from 0")
    total = sum(s["frames"] for s in scenes.values())
    if q["durationFrames"] != total:
        late = [c["name"] for t in q["video"] + q["audio"] for c in t["items"] if c["endFrame"] > total]
        bad.append(f"the reel is {q['durationFrames']} frames long, its scenes {total}" + (f": {', '.join(late)} run past the last scene" if late else ""))
    return bad


def make(video: Path, version: int | None, looks: list[float]) -> int:
    from lib import craft, media, sheets, stage
    from lib.frame import H
    edit, script = video / "edit", video / "edit" / "reel.jsonl"
    timings, scenes = stage.timings(video), stage.scenes(video, [])
    heard = sounds(video, timings, script)
    firsts, lines = first_frames(scenes), read(script, video, {*timings["scenes"], "scenes", "voice", "sounds", *(s.name for s in heard)})
    if version and (none := silent(stage.heard(video), {sc.sid: sc.start for sc in scenes}, edit / "sfx")):
        raise paths.Fail(f"moments to which a scene's script gives a sound, with none of their own in {edit / 'sfx'}\n" + "\n".join(none))
    out, seen = video / "renders" / f"reel-v{version}.mp4" if version else None, []
    with FilmCraft() as fc:
        try:
            lay(fc, video, timings, firsts, video / timings["audio"]["file"], heard)
            perform(fc, lines)
            fc.run("file.saveAs", {"path": str(edit / "reel.fcproj")})
            for t in looks:
                got = fc.session.call("render_frame", {"seconds": t, "max_side": H}, edit / "renders", f"at-{t:g}")
                seen += got["images"]
                if not got["images"]:
                    print(f"{t:g} s: {got['text']}")
            if bad := standing(fc, timings):
                raise paths.Fail("the sequence is not the reel yet; nothing was exported\n" + "\n".join(bad))
            print(f"built: {len(scenes)} scenes, the voice, {len(heard)} sounds, {len(lines)} lines of {script.name}", flush=True)
            if out:
                out.parent.mkdir(parents=True, exist_ok=True)
                got = fc.run("file.exportMedia", {"path": str(out), "preset": PRESET, "range": "entire", "wait": True, "settings": SETTINGS})
                if not out.is_file():
                    raise paths.Fail(f"FilmCraft wrote no {out}: {json.dumps(got, ensure_ascii=False)}")
        except Refused as e:
            record.failed(video, "FilmCraft", e.command, e.params, e.message, "reel")
            raise paths.Fail(f"{f'line {e.line} of {script.name}: ' if e.line else ''}{e.command} {json.dumps(e.params, ensure_ascii=False)}\n    {e.message}\n"
                             f"    takes {craft.catalogue('filmcraft').get(e.command)}") from e
    record.passed(video, "FilmCraft", "reel", [(c, p) for n, c, p in sorted(fc.steps, key=lambda s: not s[0])])      # the script's own first
    given = lambda kind: b"".join(f.name.encode() + f.read_bytes() for f in sorted((edit / kind).glob("*")) if f.is_file())
    record.made(video, ("06",), "reel", {"reel": {"المستويات والوصلات": record.steps(script), "الموسيقى": given("music"), "المؤثرات": given("sfx")}})
    melted = {str(d["params"].get("clip")).lstrip("@"): int(d["params"].get("frames", 1)) for _, d in lines if d["id"] == "sequence.applyVideoTransition"}
    fails = media.check_reel(out, video, timings, out.parent / "qa", melted) if out else []
    if out or seen:
        sheets.together("the reel", [*seen, *([out.parent / "qa" / "contact.png"] if out else [])])
    return 1 if fails else 0


def package(video: Path, version: int) -> list[str]:
    """What the publishing package lacks (stages/06-assembly/package-template.md); and the covers, made of the moments that it names."""
    from lib import media, sheets
    from PIL import Image
    file, reel = video / "publish" / f"package-v{version}.md", video / "renders" / f"reel-v{version}.mp4"
    if not file.is_file():
        return [f"no {file}"]
    said = re.sub(r"<[^>]*>", "", file.read_text(encoding="utf-8"))
    part = {name.strip(): text for name, text in re.findall(r"^## (.*)\n((?:(?!## ).*\n?)*)", said, flags=re.M)}
    titles = [x.strip() for x in re.findall(r"^\d+[.)][ \t]*(.*)$", part.get("العناوين", ""), flags=re.M) if x.strip()]
    moments = [float(x) for x in re.findall(r"^-[ \t]*(\d+(?:\.\d+)?)\b", part.get("الغلاف", ""), flags=re.M)]
    fails = [] if len(titles) == 3 else [f"{len(titles)} titles under «العناوين», not 3"]
    fails += [f"«{x}»: {len(x)} characters, a title has {TITLE}" for x in titles if len(x) > TITLE]
    fails += [] if part.get("الوصف", "").strip() else ["nothing under «الوصف»"]
    fails += [] if len(moments) == 3 else [f"{len(moments)} moments under «الغلاف», each the second of the reel that it is taken from, not 3"]
    fails += [f"no {t:g} s in the reel" for t in moments if reel.is_file() and t > media.duration(reel)]
    if fails or not reel.is_file():
        return [f"{file.name}: {x}" for x in fails]
    tiles = []
    for n, t in enumerate(moments, 1):
        media.frame_of(reel, t, out := file.with_name(f"cover-v{version}-{n}.png"))
        with Image.open(out) as im:
            tiles.append(sheets.Tile(sheets.framed(im, 3, safe=False), out.name, f"{t:g} s"))
    sheets.together("the covers", sheets.pages(tiles, video / "renders" / "qa" / "covers.png", cols=3))
    return []


def run() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("video")
    ap.add_argument("--version", type=int, help="export the reel as renders/reel-v<version>.mp4, and check the file")
    ap.add_argument("--look", default="", help="frames to see, in seconds of the reel: 12.4,30")
    a = ap.parse_args()
    try:
        looks = [float(x) for x in paths.listed(a.look)]
    except ValueError:
        raise paths.Fail("--look takes seconds of the reel: 12.4,30") from None
    video = paths.video(a.video)
    return record.timed(video, "reel.py" + (f" --version {a.version}" if a.version else ""), make, video, a.version, looks)


if __name__ == "__main__":
    paths.main(run)
