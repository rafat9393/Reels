#!/usr/bin/env python3
"""The reel in FilmCraft, from its scenes, the voice and the executor's script to the checked file (stage 08,
skills/filmcraft-assembly/SKILL.md).

    python3 tools/reel.py <video> [--look 12.4,30]                       # builds edit/reel.fcproj, checks and saves it
    python3 tools/reel.py <video> --out <video>/renders/reel-v1.mp4      # the same, then exports the reel and checks the file

It makes what voice/timings.json already settles: a 1080×1920 sequence at 30 fps with every scene's frames on V1 at its own time,
and the voice on A1 from 0, whole. Then it runs edit/reel.jsonl, the executor's: transitions, grain, music on A2, sounds on A3 and
A4, levels. One FilmCraft command a line (# starts a comment):

    {"id": "file.import", "params": {"paths": ["<video>/edit/music/bed.wav"]}, "as": "bed"}
    {"id": "timeline.place", "params": {"item": "@bed", "track": "A2", "frame": 0, "duration": {"frame": 2590}}, "as": "music"}
    {"id": "effects.setParam", "params": {"clip": "@scenes", "effect": "noise", "param": "amount", "value": 3}}

"as" names what a line makes (a list of names for an import of several files), and "@name" is its id in any later line. "@S01" is
the clip of a scene, "@scenes" all of them, and "@voice" the voice's; a line whose "clip" is several runs once for each.

It stops at the first command FilmCraft refuses, with its message and the command's own parameters. Before anything is exported it
FAILs (exit 1):
- a scene whose frames are missing, not as many as the voice gives it, or older than its last build (scene.py export);
- scenes that do not stand on V1 in the voice's order, each at its own frame and length; a voice that is moved, cut or changed in
  speed; anything that runs past the last scene;
- a file FilmCraft could not import, or a clip whose media is missing.
--look draws the frames at these seconds into edit/renders. Every step and its answer is in edit/reel-run.jsonl.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import record  # noqa: E402
from craft_run import catalogue  # noqa: E402
from frame import FPS, H, W, find, in_repo  # noqa: E402
from mcp_call import McpError, Session, flagged, unpack  # noqa: E402
from media_check import frame_key  # noqa: E402

LONGEST = 3 * 3600      # s: an export on a machine with no graphics card


class Stop(Exception):
    """What keeps the reel from being built or exported, in full."""


class FilmCraft:
    """One FilmCraft session, its steps and what their names stand for."""

    def __init__(self, log: Path):
        self.log, self.names, self.steps = log, {}, []
        self.session = Session([find("filmcraft-cli") or "filmcraft-cli", "mcp"], LONGEST, log.with_suffix(".err"))
        self.session.initialize()
        log.write_text("", encoding="utf-8")

    def tool(self, name: str, arguments: dict, images: Path | None = None, stem: str = "") -> dict:
        return unpack(self.session.request("tools/call", {"name": name, "arguments": arguments}), images, stem)

    def run(self, command: str, params: dict, line: int = 0):
        got = self.tool("command_run", {"id": command, "params": params})
        try:
            result = json.loads(got["text"])
        except json.JSONDecodeError:
            result = got["text"]
        with self.log.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps({"line": line, "id": command, "params": params, "ok": not got["isError"], "result": result}, ensure_ascii=False) + "\n")
        wrong = [got["text"]] if got["isError"] else [str(e) for e in result.get("errors") or []] + got.get("partial", []) if isinstance(result, dict) else []
        if wrong:
            raise Refused(command, params, "; ".join(wrong), line)
        self.steps.append((line, command, params))
        if notes := flagged({"structured": result}):
            print(f"line {line or '-'} {command} ({', '.join(notes)}): {json.dumps(result, ensure_ascii=False)}")
        return result


class Refused(Exception):
    def __init__(self, command, params, message, line):
        super().__init__(message)
        self.command, self.params, self.message, self.line = command, params, message, line


def read(script: Path, known: set[str], commands: dict[str, str]) -> list[tuple[int, dict]]:
    """The executor's lines, with everything wrong in them found before FilmCraft starts."""
    lines, bad = [], []

    def used(v) -> set[str]:
        if isinstance(v, dict):
            return set().union(*map(used, v.values()))
        if isinstance(v, list):
            return set().union(*map(used, v))
        return {v[1:]} if isinstance(v, str) and v.startswith("@") else set()
    for n, raw in enumerate(script.read_text(encoding="utf-8").splitlines(), 1):
        if not raw.strip() or raw.lstrip().startswith("#"):
            continue
        try:
            d = json.loads(raw)
        except json.JSONDecodeError as e:
            bad.append(f"line {n}: not JSON: {e}")
            continue
        if not isinstance(d, dict) or set(d) - {"id", "params", "as"} or not isinstance(d.get("params", {}), dict):
            bad.append(f'line {n}: a line is {{"id": "<command>", "params": {{...}}}}, with "as" to name what it makes')
        elif d.get("id") not in commands:
            bad.append(f"line {n}: FilmCraft has no command {d.get('id')}")
        else:
            if missing := used(d.get("params", {})) - known:
                bad.append(f"line {n}: nothing before it is named {', '.join(sorted(missing))}")
            known |= set(d["as"]) if isinstance(d.get("as"), list) else {d["as"]} if d.get("as") else set()
            lines.append((n, d))
    if bad:
        raise Stop(f"{len(bad)} lines to correct in {script}; FilmCraft was not started\n" + "\n".join(bad))
    return lines


def first_frames(video: Path, scenes: dict) -> list[str]:
    """The first frame of every scene, once all its frames are there."""
    out, bad = [], []
    for sid, s in scenes.items():
        folder = video / "scenes" / sid
        files, doc = sorted((folder / "frames").glob("*.png"), key=frame_key), folder / "scene.anicraft"
        if len(files) != s["frames"]:
            bad.append(f"{sid}: {len(files)} frames, the voice gives {s['frames']}")
        elif doc.is_file() and min(f.stat().st_mtime for f in files) < doc.stat().st_mtime:
            bad.append(f"{sid}: built again after its frames")
        else:
            out.append(str(files[0]))
    if bad:
        raise Stop("scenes to export first (scene.py export):\n" + "\n".join(bad))
    return out


def lay(fc: FilmCraft, video: Path, timings: dict, firsts: list[str]) -> None:
    """What the voice's timings settle: the sequence, the scenes and the voice."""
    scenes, total = timings["scenes"], sum(s["frames"] for s in timings["scenes"].values())
    fc.run("file.newSequence", {"name": video.name, "width": W, "height": H, "fps": FPS, "audio": 4})
    fc.run("prefs.set", {"key": "media.indeterminateTimebase", "value": str(FPS)})      # 29.97 otherwise
    got = fc.run("file.import", {"paths": firsts, "imageSequence": True})
    fc.items = dict(zip(got["items"], scenes))
    for q in got.get("imageSequences") or []:
        want = scenes[fc.items[q["item"]]]["frames"]
        if q["frames"] != want or q.get("missing"):
            raise Stop(f"{fc.items[q['item']]}: FilmCraft took in {q['frames']} frames of {want}, missing {q.get('missing')}")
    for item, (sid, s) in zip(got["items"], scenes.items()):
        fc.names[sid] = fc.run("timeline.place", {"item": item, "track": "V1", "frame": s["start_frame"], "duration": {"frame": s["frames"]}})["clips"][0]
    fc.names["scenes"] = [fc.names[sid] for sid in scenes]
    voice = Path(timings["audio"]["file"]).expanduser()
    voice = voice if voice.is_file() else video / "voice" / voice.name
    item = fc.run("file.import", {"paths": [str(voice)]})["items"][0]
    longer = {"duration": {"frame": total}} if timings["audio"]["length"] * FPS >= total else {}      # by a part of a frame, at most
    fc.names["voice"] = fc.run("timeline.place", {"item": item, "track": "A1", "frame": 0, **longer})["clips"][0]


def perform(fc: FilmCraft, lines: list[tuple[int, dict]]) -> None:
    """The executor's lines, each name as the id FilmCraft gave."""
    def ids(v):
        if isinstance(v, dict):
            return {k: ids(x) for k, x in v.items()}
        if isinstance(v, list):
            flat = []
            for x in map(ids, v):
                flat += x if isinstance(x, list) else [x]
            return flat
        return fc.names[v[1:]] if isinstance(v, str) and v.startswith("@") else v
    for n, d in lines:
        params = ids(d.get("params", {}))
        for clip in params["clip"] if isinstance(params.get("clip"), list) else [None]:
            got = fc.run(d["id"], {**params, "clip": clip} if clip is not None else params, n)
        if name := d.get("as"):
            made = next((got[k] for k in ("clips", "items") if isinstance(got, dict) and got.get(k)), None) or [got.get("id") if isinstance(got, dict) else None]
            fc.names.update(zip(name if isinstance(name, list) else [name], made))


def standing(fc: FilmCraft, timings: dict) -> list[str]:
    """What in the finished sequence is not where the voice's timings put it."""
    q, scenes, bad = json.loads(fc.tool("sequence_inspect", {})["text"]), timings["scenes"], []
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


def make(video: Path, out: Path | None, looks: list[float]) -> None:
    edit, laps = video / "edit", [("", time.time())]
    timings = json.loads((video / "voice" / "timings.json").read_text(encoding="utf-8"))
    script, exe = edit / "reel.jsonl", find("filmcraft-cli")
    if not exe:
        raise Stop("filmcraft-cli not found (tools/install_tools.sh)")
    if not script.is_file():
        raise Stop(f"no {script}")
    firsts = first_frames(video, timings["scenes"])
    commands = catalogue(exe)
    lines = read(script, {*timings["scenes"], "scenes", "voice"}, commands)
    fc = FilmCraft(edit / "reel-run.jsonl")
    try:
        lay(fc, video, timings, firsts)
        perform(fc, lines)
        fc.run("file.saveAs", {"path": str(edit / "reel.fcproj")})
        for t in looks:
            got = fc.tool("render_frame", {"seconds": t, "max_side": H}, edit / "renders", f"at-{t:g}")
            print(f"{t:g} s: {', '.join(got['images']) or got['text']}")
        laps.append(("build", time.time()))
        if bad := standing(fc, timings):
            raise Stop("the sequence is not the reel yet; nothing was exported\n" + "\n".join(bad))
        print(f"ok {edit / 'reel.fcproj'}: {len(timings['scenes'])} scenes in the voice's order, the voice whole, {len(lines)} lines of {script.name}")
        if out:
            out.parent.mkdir(parents=True, exist_ok=True)
            got = fc.run("file.exportMedia", {"path": str(out), "preset": "YouTube Shorts 1080×1920", "range": "entire", "wait": True})
            laps.append(("export", time.time()))
            if not out.is_file():
                raise Stop(f"FilmCraft wrote no {out}: {json.dumps(got, ensure_ascii=False)}")
        record.passed(video, "filmcraft", "reel", [(c, p) for n, c, p in sorted(fc.steps, key=lambda s: not s[0])])      # the script's own first
    except Refused as e:
        record.failed(video, "filmcraft", e.command, e.params, e.message, "reel")
        raise Stop(f"{f'line {e.line} of {script.name}: ' if e.line else ''}{e.command} {json.dumps(e.params, ensure_ascii=False)}\n    {e.message}\n"
                   f"    takes {commands.get(e.command, 'nothing: there is no such command')}") from e
    finally:
        fc.session.close()
    if out:
        ran = subprocess.run([sys.executable, str(HERE / "media_check.py"), str(out), "--timings", str(video / "voice" / "timings.json")], capture_output=True, text=True)
        print((ran.stdout + ran.stderr).strip())
        if ran.returncode:
            raise Stop(f"{out.name} did not pass")
    print("took: " + ", ".join(f"{name} {b - a:.0f} s" for (_, a), (name, b) in zip(laps, laps[1:])))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("video")
    ap.add_argument("--out", type=Path, help="export the reel to this file")
    ap.add_argument("--look", default="", help="frames to see, in seconds of the reel: 12.4,30")
    a = ap.parse_args()
    video = record.video_root(Path(a.video))
    if in_repo(video):
        sys.exit("FAIL a video's files stay outside the repository (WORKFLOW.md §2)")
    with record.timed(video, "reel.py" + (f" {a.out.name}" if a.out else "")):
        try:
            make(video, a.out and a.out.expanduser().resolve(), [float(x) for x in a.look.split(",") if x.strip()])
        except (Stop, McpError) as e:
            sys.exit(f"FAIL {e}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
