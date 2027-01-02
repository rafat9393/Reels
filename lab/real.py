"""The image tools on real images, and what they make of these beside what was approved. The folder (run.py images <folder>, or LAB_IMAGES) holds:

  parts/               images N<nn>.png and outlines.json, what SAM 3 answered for each: {"N01": {"head": [[how sure, its outlines], …]}}
  <video>/             a video's own folder with its images, its scene descriptions, and the scripts of its drawings and its scenes
  <video>/lab.json     {"scenes": {"S03": ["N05", "N06"]}}: the scenes to make again, each with the images it is made from

It takes the first scene of each video and the first two images of parts/, which is a minute or two; with LAB_WHOLE=1, all of them.

Of each part: its shapes and pixels. Of each drawing: whether it passes, its paths, and how far it is from its image. Of each scene: where its
things are found in its image, and whether its board and its build pass. A number that is worse than approved by more than NEAR is a FAIL."""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import video as made

FOLDER, WHOLE = os.environ.get("LAB_IMAGES", ""), bool(os.environ.get("LAB_WHOLE"))
NEAR = {"unlike": 0.1, "pixels": 0.02, "place": 6.0}      # of 255, of its pixels, px


def run(folder: Path, out: Path, root, approved: dict) -> tuple[dict, list[str]]:
    if not folder.name or not folder.is_dir():
        print("\nno folder of real images: LAB_IMAGES names none")
        return approved, []
    jobs = [(parts, folder / "parts", "parts")] if (folder / "parts").is_dir() else []
    for asked in sorted(folder.glob("*/lab.json")):
        jobs += [(scene, asked.parent, sid) for sid in list(json.loads(asked.read_text(encoding="utf-8"))["scenes"])[:None if WHOLE else 1]]
    with ThreadPoolExecutor(min(len(jobs), os.cpu_count() or 1)) as pool:
        got = dict(pair for found in pool.map(lambda j: j[0](j[1], j[2], out / "real", root), jobs) for pair in found.items())
    bad = [f"{name}: {said}" for name, now in got.items() for said in worse(approved.get(name, {}), now)]
    print()
    for name, now in got.items():
        print(f"{name}: " + ", ".join(f"{k} {v if k != 'places' else len(v)}" for k, v in now.items()))
    return got, bad


def worse(was: dict, now: dict) -> list[str]:
    """In what a result is worse than the approved one."""
    out = [f"{k} was ok, now {now.get(k)}" for k, v in was.items() if v == "ok" and now.get(k) != "ok"]
    if "unlike" in was and now["unlike"] > was["unlike"] + NEAR["unlike"]:
        out.append(f"{now['unlike']} of 255 from its image, {was['unlike']} approved")
    if "pixels" in was and abs(now["pixels"] - was["pixels"]) > NEAR["pixels"] * was["pixels"]:
        out.append(f"{now['pixels']} px, {was['pixels']} approved")
    for thing, at in was.get("places", {}).items():
        if not (here := now["places"].get(thing)):
            out.append(f"{thing} is not found in its scene's image")
        elif max(abs(a - b) for a, b in zip(at[1:], here[1:])) > NEAR["place"]:
            out.append(f"{thing} is found at {here}, {at} approved")
    return out


class Video:
    """A copy of a video's folder for one job alone, its images linked and not copied."""

    def __init__(self, of: Path, name: str, out: Path, root):
        self.folder, self.root, self.seconds, self.env = root.folder / "videos" / f"{of.name}-{name}", root, {}, {**root.env, "OPENBLAS_NUM_THREADS": "1"}      # several jobs at once
        self.said, self.env["LAB_LOG"] = out / f"{of.name}-{name}.txt", str(out / f"{name}.jsonl")
        shutil.rmtree(self.folder, ignore_errors=True)
        out.mkdir(parents=True, exist_ok=True)
        self.said.write_text("", encoding="utf-8")

    def run(self, tool: str, *argv: str) -> str:
        began = time.time()
        ran = subprocess.run(["python3", f"tools/{tool}", argv[0], *([str(self.folder)] if argv[0] != str(self.folder) else []), *argv[1:]], cwd=self.root.repo, env=self.env, capture_output=True, text=True, encoding="utf-8")
        self.seconds[" ".join([tool, argv[0] if argv[0] != str(self.folder) else "", *argv[1:]])] = round(time.time() - began, 1)
        with self.said.open("a", encoding="utf-8") as fh:
            fh.write(f"$ {tool} {' '.join(argv)}\n{ran.stdout}{ran.stderr}\n")
        return ran.stdout + ran.stderr


def parts(of: Path, name: str, out: Path, root) -> dict:
    """Which shapes of its image each part takes, by the outlines that SAM 3 gave."""
    v, known = Video(of, name, out, root), dict(list(json.loads((of / "outlines.json").read_text(encoding="utf-8")).items())[:None if WHOLE else 2])
    names = {n: [w.replace(" ", "-") + (f"-{i}" if len(found) > 1 else "") for w, found in words.items() for i, _ in enumerate(found, 1)] for n, words in known.items()}
    rows = "\n".join(f"| {n} | | صورة كاملة | لا شيء | {'، و'.join(f'`{p}` جزء' for p in of_)} | S01 |" for n, of_ in names.items())
    for file, text in (("script/script-v1.md", made.script()), ("script/scenes-v1.md", made.scenes(True).replace(made.ELEMENTS, rows).replace(made.MOTION, ""))):
        (v.folder / file).parent.mkdir(parents=True, exist_ok=True)
        (v.folder / file).write_text(text, encoding="utf-8")
    (v.folder / "images").mkdir()
    for image in (of / f"{n}.png" for n in known):
        os.symlink(image, v.folder / "images" / image.name)
    v.env["LAB_OUTLINES"] = str(of / "outlines.json")
    v.run("images.py", "shapes", *names)
    got = {}
    for n in names:
        sizes = {int(m[1]): int(m[2]) for m in re.finditer(r"^(\d+) \S+ (\d+) px", read(v.folder / "images" / "grid" / f"{n}-shapes.txt"), flags=re.M)}
        for d in map(json.loads, read(v.folder / "vectors" / n / "edit" / f"{n}.jsonl").splitlines()):
            if isinstance(d.get("shapes"), list):
                own = [k for k in d["shapes"] if str(k) not in d.get("inside", {})]
                got[f"part {n}.{d['part']}"] = {"shapes": len(own), "shared": len(d["shapes"]) - len(own), "pixels": sum(sizes[k] for k in own)}
        got[f"parts of {n}"] = {"shapes": len(sizes), "parts": f"{sum(k.startswith(f'part {n}.') for k in got)} of {len(names[n])}"}
    return {**got, "parts": {"seconds": v.seconds}}


def scene(of: Path, sid: str, out: Path, root) -> dict:
    """A scene made again from its images: its drawings, its board, and its build."""
    v, used = Video(of, sid, out, root), json.loads((of / "lab.json").read_text(encoding="utf-8"))["scenes"][sid]
    shutil.copytree(of, v.folder, ignore=shutil.ignore_patterns("images", "vectors"))
    (v.folder / "images").mkdir()
    for image in of.glob("images/*.png"):
        os.symlink(image, v.folder / "images" / image.name)
    for n in used:
        shutil.copytree(of / "vectors" / n, v.folder / "vectors" / n)
    v.run("script_check.py", str(v.folder), "--scenes")
    script, got = v.folder / "scenes" / sid / "scene.jsonl", {}
    numbered = script.read_text(encoding="utf-8")
    script.write_text(re.sub(r'(?m)^(\{"add": "N\d+\..*)$', lambda m: re.sub(r', "(?:x|y|size|scale)": [\d.]+', "", m[1]), numbered), encoding="utf-8")      # as they stand in the scene's image
    board = v.run("board.py", str(v.folder), sid)
    script.write_text(numbered, encoding="utf-8")
    with ThreadPoolExecutor(len(used)) as pool:
        drawn = "".join(pool.map(lambda n: v.run("vectors.py", "draw", n), used))
    for n in used:
        svg = read(v.folder / "vectors" / n / "edit" / f"{n}.svg")
        got[n] = {"drawing": verdict(drawn, n), "paths": svg.count("<path"), "unlike": unlike(v.folder / "vectors" / n / "drawing.png", v.folder / "images" / f"{n}.png")}
    places = next(map(read, sorted((v.folder / "images" / "cut").glob(f"{sid}-*.json"), key=lambda f: f.stat().st_mtime, reverse=True)), "")
    got[sid] = {"board": verdict(board, sid), "build": verdict(v.run("scene.py", "build", sid), sid), "places": {n.partition(" ")[0]: x["at"] for n, x in json.loads(places or "{}").items() if x["sure"]}, "seconds": v.seconds}
    return got


def read(file: Path) -> str:
    return file.read_text(encoding="utf-8") if file.is_file() else ""


def verdict(said: str, name: str) -> str:
    """ok, or the first thing that a command says against it."""
    return next((ln for ln in said.splitlines() if ln.startswith(("FAIL", "Traceback"))), "ok")[:200] if re.search(rf"^FAIL.*\b{name}\b|^Traceback", said, flags=re.M) else "ok"


def unlike(drawing: Path, image: Path) -> float | None:
    """How far a drawing is from its image: of 255, on average."""
    if not drawing.is_file():
        return None
    from PIL import Image, ImageChops, ImageStat
    a, b = (Image.open(f).convert("RGB").resize((540, 960)) for f in (drawing, image))
    return round(sum(ImageStat.Stat(ImageChops.difference(a, b)).mean) / 3, 2)
