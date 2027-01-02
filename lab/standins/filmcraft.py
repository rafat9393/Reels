"""A stand-in for filmcraft-cli, as far as the tools use it: an MCP server with a sequence of picture and sound, exported by ffmpeg."""
from __future__ import annotations

import base64
import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import hooks

VERSION = "0.21.1"
COMMANDS = {"file.newSequence": "{name, width, height, fps, audio}", "prefs.set": "{key, value}", "file.import": "{paths, imageSequence?}", "timeline.place": "{item, track, frame | seconds, duration?}",
            "file.saveAs": "{path}", "file.exportMedia": "{path, preset, range, wait, settings}", "clip.audioGain": "{clips, mode: set | adjust, db}", "essentialSound.setType": "{clips, type}",
            "essentialSound.set": "{clips, values}", "essentialSound.generateDucking": "{clips}", "sequence.applyAudioTransition": "{clip, edge, frames}", "sequence.applyVideoTransition": "{clip, edge, frames, effect}"}


def seconds(file: str) -> float:
    return float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", file], capture_output=True, text=True, check=True).stdout)


class Film:
    def __init__(self):
        self.items, self.clips, self.sequence, self.gain = {}, {}, {}, {}

    def run(self, command: str, p: dict):
        if command not in COMMANDS:
            raise ValueError(f"unknown command {command}")
        if command == "file.newSequence":
            self.sequence = p
        elif command == "file.import":
            return self.take(p)
        elif command == "timeline.place":
            item, fps = self.items[p["item"]], self.sequence["fps"]
            n, whole = f"clip-{len(self.clips) + 1}", item["frames"]
            long = p.get("duration", {}).get("frame", whole)
            self.clips[n] = {"clip": n, "item": p["item"], "name": item["name"], "track": p["track"], "startFrame": p["frame"] if "frame" in p else round(p["seconds"] * fps), "durationFrames": long, "sourceIn": 0, "speed": 1}
            self.clips[n]["endFrame"] = self.clips[n]["startFrame"] + long
            return {"clips": [n]}
        elif command == "clip.audioGain":
            self.gain.update(dict.fromkeys(p["clips"], p["db"]))
        elif command == "file.saveAs":
            Path(p["path"]).write_text(json.dumps({"sequence": self.sequence, "items": self.items, "clips": self.clips}), encoding="utf-8")
        elif command == "file.exportMedia":
            self.export(Path(p["path"]))
        elif command.startswith("sequence."):
            return {"transition": "transition-1"}
        return {"ok": True}

    def take(self, p: dict) -> dict:
        out, runs = [], []
        for path in p["paths"]:
            n = f"item-{len(self.items) + 1}"
            if p.get("imageSequence"):
                files = sorted(str(x) for x in Path(path).parent.glob("*.png"))
                self.items[n] = {"name": Path(path).parent.parent.name, "files": files, "frames": len(files)}
                runs.append({"item": n, "frames": len(files), "missing": []})
            else:
                self.items[n] = {"name": Path(path).name, "file": path, "frames": int(seconds(path) * self.sequence["fps"])}
            out.append(n)
        return {"items": out, **({"imageSequences": runs} if runs else {})}

    def frames(self) -> list[str]:
        return [f for c in sorted((c for c in self.clips.values() if c["track"] == "V1"), key=lambda c: c["startFrame"]) for f in self.items[c["item"]]["files"][:c["durationFrames"]]]

    def export(self, out: Path) -> None:
        fps, files = self.sequence["fps"], self.frames()
        heard = [c for c in self.clips.values() if c["track"].startswith("A")]
        with tempfile.TemporaryDirectory() as tmp:
            (listed := Path(tmp) / "frames.txt").write_text("".join(f"file '{f}'\nduration {1 / fps:.9f}\n" for f in files), encoding="utf-8")
            into = [x for c in heard for x in ("-i", self.items[c["item"]]["file"])]
            laid = [f"[{i}:a]atrim=0:{c['durationFrames'] / fps:.3f},volume={self.gain.get(c['clip'], 0)}dB,adelay={round(1000 * c['startFrame'] / fps)}:all=1[s{i}]" for i, c in enumerate(heard, 1)]
            mix = ";".join([*laid, "".join(f"[s{i}]" for i in range(1, len(heard) + 1)) + f"amix=inputs={len(heard)}:normalize=0:duration=longest,apad,atrim=0:{len(files) / fps:.3f},loudnorm=I=-14:TP=-2:LRA=7,aresample=48000[a]"])
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-r", str(fps), "-i", str(listed), *into, "-filter_complex", f"[0:v]format=yuv420p,setparams=color_primaries=bt709:color_trc=bt709:colorspace=bt709[v];{mix}",
                            "-map", "[v]", "-map", "[a]", "-r", str(fps), "-frames:v", str(len(files)), "-c:v", "libx264", "-preset", "ultrafast", "-crf", "24", "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709",
                            "-c:a", "aac", "-b:a", "192k", str(out)], check=True)

    def inspect(self) -> dict:
        tracks = lambda kind: [{"name": t, "items": [c for c in self.clips.values() if c["track"] == t]} for t in sorted({c["track"] for c in self.clips.values() if c["track"][0] == kind})]
        return {"video": tracks("V"), "audio": tracks("A"), "durationFrames": max((c["endFrame"] for c in self.clips.values()), default=0)}

    def call(self, tool: str, p: dict) -> dict:
        if tool == "render_frame":
            f = self.frames()[round(p["seconds"] * self.sequence["fps"])]
            return {"content": [{"type": "image", "mimeType": "image/png", "data": base64.b64encode(Path(f).read_bytes()).decode()}]}
        value = self.inspect() if tool == "sequence_inspect" else self.run(p["id"], p["params"])
        return {"content": [{"type": "text", "text": json.dumps(value)}], "structuredContent": value}


def serve() -> None:
    film, steps, busy = Film(), 0, 0.0
    for raw in sys.stdin:
        asked, at = json.loads(raw), time.time()
        if "id" not in asked:
            continue
        said = {"result": {}}
        if asked["method"] == "tools/list":
            said = {"result": {"tools": [{"name": n} for n in ("command_run", "sequence_inspect", "render_frame")]}}
        elif asked["method"] == "tools/call":
            steps += 1
            try:
                said = {"result": film.call(asked["params"]["name"], asked["params"]["arguments"])}
            except (ValueError, KeyError, TypeError, IndexError, subprocess.CalledProcessError) as e:
                said = {"result": {"isError": True, "content": [{"type": "text", "text": f"{type(e).__name__}: {e}"}]}}
        print(json.dumps({"jsonrpc": "2.0", "id": asked["id"], **said}), flush=True)
        busy += time.time() - at
    hooks.noted(program="FilmCraft", steps=steps, seconds=round(busy, 2))


if __name__ == "__main__":
    what = sys.argv[1:] or ["--version"]
    if what[0] == "mcp":
        serve()
    else:
        print(f"filmcraft {VERSION}" if what[0] == "--version" else json.dumps([{"id": k, "params": v} for k, v in COMMANDS.items()]))
