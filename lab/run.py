#!/usr/bin/env python3
"""The lab: for whoever develops these tools, never for the executor, and no opening names it.

  python3 lab/run.py                    # a small made-up video through the six stages, then the image tools on real images, where these are
  python3 lab/run.py walk               # the stages alone
  python3 lab/run.py walk --from 03     # from where the last walk stood before that stage; --to 04, no further than this one
  python3 lab/run.py walk --at-once     # every stage from where the last walk stood before it, side by side: for while only the tools change
  python3 lab/run.py beside 58a38c9     # the same walk with the tools as they were at a commit, and what differs: each output, drawing and scene
  python3 lab/run.py images <folder>    # the image tools alone, on a folder of real images (lab/real.py)
  --out <folder>                        # where it all goes, default /tmp/reels-lab
  --approve                             # what this run measured becomes lab/approved.json

The tools run as the executor runs them, each command a process of its own. VectorCraft, AniCraft, FilmCraft, SAM 3 and Gemini Decision are stood in
for (lab/standins/), so a walk shows that the tools' parts fit each other, and nothing about these programs. It FAILs a command that ends otherwise
than it should, a state that is not as it should be after a stage, and a scene that the steps given to AniCraft draw otherwise than its plan.

Of every command it writes down the time that is its own, how much it prints, and the pictures that it has the executor open; it FAILs an answer
that is so long that an executor's environment may cut its head. Of each stage, the requests that it takes at least: one for each command with what is written for it, and one to look at the pictures that it shows.
It needs the tools' own packages in the Python that runs it, ffmpeg, and the two fonts, which it fetches as tools/install_tools.sh does."""
from __future__ import annotations

import argparse
import contextlib
import json
import os
import re
import shutil
import site
import subprocess
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

LAB = Path(__file__).resolve().parent
sys.path.insert(0, str(LAB))
import video as made  # noqa: E402

NAME = "2026-windmill"
STAGES = ("01", "02", "03", "04", "05", "06")
CUT = 48 * 1024      # bytes: of a longer answer the executor is shown the end alone


class Root:
    """A place as install_tools.sh leaves it, with the stand-ins in place of the programs."""

    def __init__(self, folder: Path, repo: Path):
        self.folder, self.repo, self.log = folder, repo, folder / "stand-ins.jsonl"
        tools = folder / "tools"
        if not (tools / "venv" / "bin" / "python").exists():
            subprocess.run([sys.executable, "-m", "venv", "--without-pip", str(tools / "venv")], check=True)
            here = next((tools / "venv" / "lib").glob("python3.*/site-packages"))
            (here / "lab.pth").write_text("\n".join([*site.getsitepackages(), str(LAB / "standins"), "import hooks"]) + "\n", encoding="utf-8")
        (tools / "bin").mkdir(exist_ok=True)
        for app in ("vectorcraft", "anicraft", "filmcraft"):
            (exe := tools / "bin" / f"{app}-cli").write_text(f'#!/bin/sh\nexec "{tools}/venv/bin/python" "{LAB}/standins/{app}.py" "$@"\n', encoding="utf-8")
            exe.chmod(0o755)
        self.fonts(tools / "fonts")
        self.env = {**{k: v for k, v in os.environ.items() if k != "PYTHONPATH"}, "REELS_ROOT": str(folder), "LAB_LOG": str(self.log), "GEMINI_API_KEY": "lab", "ROBOFLOW_API_KEY": "lab", "PYTHONDONTWRITEBYTECODE": "1"}

    def fonts(self, folder: Path) -> None:
        folder.mkdir(exist_ok=True)
        pins = dict(ln.split("=", 1) for ln in (self.repo / "tools" / "pins.env").read_text(encoding="utf-8").splitlines() if "=" in ln and ln[0] != "#")
        for path in ("ofl/cairo/Cairo[slnt,wght].ttf", "ofl/readexpro/ReadexPro[HEXP,wght].ttf"):
            file = folder / path.rpartition("/")[2]
            if not file.is_file():
                if (had := Path("~/reels/tools/fonts").expanduser() / file.name).is_file():
                    shutil.copyfile(had, file)
                else:
                    url = f"https://raw.githubusercontent.com/google/fonts/{pins['FONTS_COMMIT']}/{path}".replace("[", "%5B").replace("]", "%5D")
                    with urllib.request.urlopen(url, timeout=60) as got:
                        file.write_bytes(got.read())


class Walk:
    """The executor's part of a video, every time the same."""

    def __init__(self, out: Path, repo: Path, stood: Path | None = None):
        self.out, self.repo, self.root, self.stood, self.alone = out, repo, Root(out / "root", repo), stood or out / "stood", bool(stood)      # stood: how the video stands before each stage; alone: a walk of one stage, which leaves that as it is
        self.video, self.stage, self.steps, self.fails = self.root.folder / "videos" / NAME, "01", [], []

    def run(self, *argv: str, code: int | None = 0, aside: bool = False, cut: str = "") -> str:
        """One command as the executor gives it. code: how it ends, None for either way. aside: it only tries the tool, and no executor gives it.
        cut: the service that does not answer then."""
        self.root.log.write_text("", encoding="utf-8")
        argv, began = [str(self.video) if x == "VIDEO" else x for x in argv], time.time()
        ran = subprocess.run(["python3", f"tools/{argv[0]}", *argv[1:]], cwd=self.repo, env={**self.root.env, "LAB_CUT": cut}, capture_output=True, text=True, encoding="utf-8")
        took, said = time.time() - began, ran.stdout + ran.stderr
        asked = [json.loads(x) for x in self.root.log.read_text(encoding="utf-8").splitlines()]
        what = " ".join(Path(x).name if "/" in x else x for x in argv)
        new, same = (pictures(said, kind) for kind in ("open together", "as before"))
        step = {"stage": self.stage, "command": what, "exit": ran.returncode, "seconds": round(took - sum(x.get("seconds", 0) for x in asked), 1), "characters": len(said), "pictures": new, "as before": len(same),
                           "sections": {m[1]: len(m[2]) for m in re.finditer(r"^═══ ([^\n]*)\n(.*?)(?=^═══ |\Z)", said, flags=re.M | re.S)}, "judged": sum(x["program"] == "Gemini Decision" for x in asked)}
        if not aside:
            self.steps.append(step)
        n = len(self.steps)
        (self.out / "said").mkdir(exist_ok=True)
        (self.out / "said" / f"{n:02d}{' aside' if aside else ''} {what.replace('/', '-')[:80]}.txt").write_text(said, encoding="utf-8")
        code = ran.returncode if code is None and ran.returncode in (0, 1) else code or 0
        print(f"{'ok  ' if ran.returncode == code else 'FAIL'} {self.stage} {step['seconds']:6.1f} s {len(said):6} characters {len(new):2} pictures  {what}", flush=True)
        if len(said.encode()) > CUT:
            self.fails.append(f"{self.stage} {what}: {len(said.encode())} bytes, which may be cut")
        if ran.returncode != code:
            self.fails.append(f"{self.stage} {what}: exit {ran.returncode}, not {code}")
            print("    " + "\n    ".join(said.strip().splitlines()[-12:]))
        return said

    def write(self, name: str, text: str) -> None:
        file = self.video / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(text, encoding="utf-8")

    def state(self, **wants: str) -> None:
        said = dict(re.findall(r"^(stage_\w+|output_version): (\S+)", (self.video / "00-state.md").read_text(encoding="utf-8"), flags=re.M))
        self.fails += [f"after {self.steps[-1]['command']}: {k} is {said.get(k)}, not {v}" for k, v in wants.items() if said.get(k) != v]

    # ---------- the stages ----------

    def stage_01(self) -> None:
        (text := self.out / "summary.txt").write_text(made.SUMMARY, encoding="utf-8")
        shutil.rmtree(self.video, ignore_errors=True)
        self.run("stage.py", "new", NAME, str(text))
        self.write("script/script-v1.md", made.script().replace("هذه الآلة // البسيطة", "هذه الآلة البسيطة"))      # a line that is too wide
        self.run("script_check.py", "VIDEO", code=1)
        self.write("script/script-v1.md", made.script())
        self.run("script_check.py", "VIDEO")
        self.run("stage.py", "close", "VIDEO", "01")
        self.state(stage_status="delivered")
        self.run("stage.py", "next", "VIDEO")
        self.state(stage_status="approved")

    def stage_02(self) -> None:
        made.voice(self.video / "voice", late=1)
        self.run("voice_check.py", "VIDEO", code=1, aside=True)
        made.voice(self.video / "voice")
        shutil.copyfile(self.video / "voice" / "voice.wav", self.video / "voice" / "take-1.wav")      # two of them, and the one that is chosen stays so
        self.run("voice_check.py", "VIDEO", "--audio", "voice.wav", aside=True)
        os.utime(self.video / "script" / "script-v1.md")
        pictures_ = made.images()

        def put(names, folder: Path = self.video / "images") -> None:
            shutil.rmtree(folder, ignore_errors=True) if folder.parent == self.out else None
            folder.mkdir(exist_ok=True)
            for n in names:
                pictures_[n].save(folder / f"{n}.png", compress_level=1)
        if "Result: PASS" not in self.run("stage.py", "next", "VIDEO"):
            self.fails.append("02 stage.py next: the voice that was chosen is not the one that is read")
        self.state(stage_current="02", stage_status="in_progress", output_version="v1")
        self.write("script/scenes-v1.md", made.scenes(False))
        self.run("script_check.py", "VIDEO", "--scenes")
        put(["look-1", "look-2", "look-3", "look-4"])
        self.run("images.py", "sheet", "VIDEO")
        put(made.SCENES)
        self.run("images.py", "sheet", "VIDEO")
        self.write("script/scenes-v1.md", made.scenes(True).replace("| x -170 |", "| x -5 |"))      # a way that nobody sees
        self.run("script_check.py", "VIDEO", "--scenes", code=1, aside=True)
        self.write("script/scenes-v1.md", made.scenes(True))
        self.run("script_check.py", "VIDEO", "--scenes")
        self.run("stage.py", "wait", "VIDEO")
        put([*made.PLACES, made.JOINED], given := self.out / "given")      # they come later, to one who goes on from the video's file
        self.run("stage.py", "open", "VIDEO", "--images", *map(str, sorted(given.iterdir())))
        self.run("images.py", "sheet", "VIDEO")
        self.run("board.py", "VIDEO", code=None)      # the first scripts, from the rows
        for sid in made.SCENES:
            self.write(f"scenes/{sid}/scene.jsonl", made.scene(sid))
        self.write("scenes/S02/scene.jsonl", made.scene("S02").replace('"y": 350, "ink"', '"y": 180, "ink"'))      # a line outside the safe area
        self.write("scenes/S05/scene.jsonl", made.scene("S05").replace('"y": 1312', '"y": 1100'))      # a sack over the cart that it is on
        self.run("board.py", "VIDEO", code=1)
        self.write("script/scenes-v1.md", made.scenes(True).replace("| x 170 |", "| 3° |"))      # and a turn that is seen on a large thing alone
        self.write("scenes/S05/scene.jsonl", made.scene("S05").replace('"by": {"x": 170}', '"by": {"rotation": 3}'))
        if "a phone does not show it" not in self.run("board.py", "VIDEO", "S05", code=1, aside=True):
            self.fails.append("02 board.py: a turn of 3° passed")
        self.write("script/scenes-v1.md", made.scenes(True))
        self.write("scenes/S02/scene.jsonl", made.scene("S02"))
        self.write("scenes/S05/scene.jsonl", made.scene("S05"))
        self.run("board.py", "VIDEO", "S02", "S05")
        said = (held := self.video / "judged.json").read_bytes()
        held.unlink()
        if "the same command asks about it again" not in self.run("board.py", "VIDEO", "S02", code=1, aside=True, cut="/decisions"):
            self.fails.append("02 board.py: a cut network is not said")
        held.write_bytes(said)
        self.run("stage.py", "close", "VIDEO", "02")
        self.state(stage_status="delivered")

    def stage_03(self) -> None:
        self.run("stage.py", "next", "VIDEO")
        if "asks again and prints the lines" not in self.run("images.py", "shapes", "VIDEO", "N02", aside=True, cut="/sam3/"):
            self.fails.append("03 images.py: a cut network is not said")
        script = lambda name: self.video / "vectors" / name / "edit" / f"{name}.jsonl"
        for name in ("N02", "N04"):
            script(name).write_text(made.drawing(name, script(name).read_text(encoding="utf-8")), encoding="utf-8")
        good = script("N02").read_text(encoding="utf-8")
        script("N02").write_text(re.sub(r'("part": "man.head".*"pivot": )\[.*?\]', r"\1[500, 100]", good), encoding="utf-8")      # an axis that is off its part
        self.run("vectors.py", "draw", "VIDEO", code=1)
        script("N02").write_text(re.sub(r'("joint": "man.arm", "at": )\[.*?\]', r"\1[500, 560]", good), encoding="utf-8")      # an arm that would take the body with it
        if "is a part of its own" not in self.run("vectors.py", "draw", "VIDEO", "N02", code=1, aside=True):
            self.fails.append("03 vectors.py: an arm that takes the body with it passed")
        script("N02").write_text(good, encoding="utf-8")
        self.write("vectors/rounds.md", "N02، الجولة 1: محور الرأس خارج الجسد ← نُقل إلى العنق\n")
        self.run("vectors.py", "draw", "VIDEO")
        self.run("stage.py", "close", "VIDEO", "03")
        self.state(stage_status="delivered")

    def stage_04(self) -> None:
        self.run("stage.py", "next", "VIDEO")
        self.write("scenes/S01/scene.jsonl", made.scene("S01").replace('"rotation": 90', '"rotation": 4'))      # what its row says is not seen
        self.run("scene.py", "build", "VIDEO", "S01", code=1)
        self.write("scenes/S01/scene.jsonl", made.scene("S01"))
        self.write("scenes/rounds.md", "S01، الجولة 1: الأذرع لا تدور مع السطر الثالث ← زادت\n")
        self.run("scene.py", "build", "VIDEO", "S01", "--look", "1.2,L01-02")
        self.run("scene.py", "export", "VIDEO", "S01")
        self.run("stage.py", "close", "VIDEO", "04")
        self.state(stage_status="delivered")

    def stage_05(self) -> None:
        self.run("stage.py", "next", "VIDEO")
        self.run("scene.py", "build", "VIDEO", "S02", "S03", "S04", "S05")
        self.write("scenes/S03/scene.jsonl", made.scene("S03").replace('"rotation": 220', '"rotation": 260'))
        self.run("scene.py", "build", "VIDEO", "S03")      # S04 goes on from it, so it is built too
        self.run("scene.py", "export", "VIDEO", "--version", "1")
        self.run("stage.py", "close", "VIDEO", "05")
        self.state(stage_status="delivered")

    def stage_06(self) -> None:
        said = self.run("stage.py", "next", "VIDEO")
        sound = lambda at, name, long: subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"sine={at}:duration={long}", str(self.video / name)], check=True)
        sound(110, "edit/music/bed.wav", made.LENGTH)
        for name in re.findall(r"^(edit/sfx/S[^:]*): ", said, flags=re.M):
            sound(880, name, 0.3)
        self.write("edit/reel.jsonl", "".join(json.dumps(d) + "\n" for d in made.REEL))
        self.run("reel.py", "VIDEO", "--look", "2,20")
        good = (self.video / "edit/reel.jsonl").read_text(encoding="utf-8")
        self.write("edit/reel.jsonl", good.replace('"db": -18', '"db": 0'))      # music as loud as the voice
        self.run("reel.py", "VIDEO", "--version", "1", code=1, aside=True)
        self.write("edit/reel.jsonl", good)
        self.write("publish/package-v1.md", made.PACKAGE.replace("- 50: البرج والعربة\n", ""))
        self.run("reel.py", "VIDEO", "--version", "1")
        self.run("stage.py", "close", "VIDEO", "06", code=1, aside=True)
        self.write("publish/package-v1.md", made.PACKAGE)
        self.run("stage.py", "close", "VIDEO", "06")
        self.state(stage_status="delivered")
        self.run("stage.py", "next", "VIDEO")
        self.state(stage_status="approved")
        self.run("stage.py", "open", "VIDEO", "06", aside=True)      # a note after all was approved
        self.state(stage_status="changes_requested", output_version="v2")

    def whole(self, first: str, last: str) -> None:
        if first != "01":
            shutil.rmtree(self.video, ignore_errors=True)
            shutil.copytree(self.stood / first, self.video)
            self.steps = [] if self.alone else [s for s in json.loads((self.out / "walk.json").read_text(encoding="utf-8")) if s["stage"] < first]
        drawn = None
        for self.stage in STAGES[STAGES.index(first):STAGES.index(last) + 1]:
            getattr(self, f"stage_{self.stage}")()
            (self.out / "walk.json").write_text(json.dumps(self.steps, ensure_ascii=False, indent=1), encoding="utf-8")
            if self.fails:
                break
            if (after := f"{int(self.stage) + 1:02d}") in STAGES and not self.alone:
                shutil.rmtree(self.stood / after, ignore_errors=True)
                shutil.copytree(self.video, self.stood / after)
            if self.stage == "05":      # whether the steps given to AniCraft draw each scene as its plan has it, while 06 goes on
                drawn = subprocess.Popen([str(self.root.folder / "tools/venv/bin/python"), str(LAB / "as_planned.py"), str(self.repo), str(self.video)], env=self.root.env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8")
        if drawn:
            print(said := drawn.communicate()[0], end="")
            self.fails += [ln[5:] for ln in said.splitlines() if ln.startswith("FAIL")] or ([] if not drawn.returncode else ["as_planned.py stopped"])


def at_once(out: Path, repo: Path) -> Walk:
    """Every stage by itself, each from where the last whole walk stood before it, no more of them together than there are cores."""
    walks = [Walk(out / "at-once" / stage, repo, out / "stood") for stage in STAGES]
    for w in walks:
        w.root.env["OPENBLAS_NUM_THREADS"] = "1"
    longest = ("03", "05", "02", "04", "06", "01")
    with ThreadPoolExecutor(min(len(STAGES), os.cpu_count() or 1)) as pool:
        list(pool.map(lambda stage: walks[STAGES.index(stage)].whole(stage, stage), longest))
    all_ = walks[0]
    all_.steps, all_.fails = (sum((getattr(w, what) for w in walks), []) for what in ("steps", "fails"))
    return all_


def pictures(said: str, kind: str) -> list[list[int]]:
    """The size of every picture that an answer names after these words."""
    from PIL import Image
    out = []
    for m in re.finditer(rf"^{kind}, .*?(?:, in (/\S+): (.*)|: (/\S+))$", said, flags=re.M):
        for name in (m[2] or "").split() or [m[3]]:
            with contextlib.suppress(OSError), Image.open(Path(m[1] or "/") / name) as im:
                out.append([*im.size])
    return out


def table(steps: list[dict]) -> list[dict]:
    """What each stage takes."""
    out = []
    for stage in STAGES:
        mine = [s for s in steps if s["stage"] == stage]
        out.append({"stage": stage, "requests": len(mine) + sum(bool(s["pictures"]) for s in mine), "seconds": round(sum(s["seconds"] for s in mine), 1), "characters": sum(s["characters"] for s in mine),
                    "the longest": max((s["characters"] for s in mine), default=0), "pictures": sum(len(s["pictures"]) for s in mine)})
    return out


def report(steps: list[dict]) -> None:
    file = LAB / "approved.json"
    was = {s["stage"]: s for s in json.loads(file.read_text(encoding="utf-8")).get("walk") or []} if file.is_file() else {}
    print("\nstage  requests  own seconds  characters  the longest answer  pictures    (as approved)")
    for s in table(steps):
        b = was.get(s["stage"], {})
        print(f"{s['stage']:5}" + "".join(f"  {s[k]:>{n}}{f' ({b[k]})' if k in b else ''}" for k, n in (("requests", 6), ("seconds", 8), ("characters", 9), ("the longest", 9), ("pictures", 6))))


def beside(out: Path, ref: str) -> int:
    """The walk as it is now and with the tools of a commit, and what differs in all that they make."""
    import difflib
    import io
    import tarfile
    repo, other = LAB.parent, out / "other" / "repo"
    shutil.rmtree(other, ignore_errors=True)
    with tarfile.open(fileobj=io.BytesIO(subprocess.run(["git", "-C", str(repo), "archive", ref], check=True, capture_output=True).stdout)) as held:
        held.extractall(other, filter="data")
    walks = [Walk(out, repo), Walk(out / "other", other)]
    with ThreadPoolExecutor(2) as pool:      # what each makes is compared, not its time
        list(pool.map(lambda w: w.whole("01", "06"), walks))
    for w in walks:
        print(f"{w.repo}: {'; '.join(w.fails) or 'every step as it should be'}")
    clean = lambda text, w: re.sub(r"\d+\.\d+ s\b", "… s", text.replace(str(w.out), "").replace(str(w.repo), ""))
    (shown := out / "beside.diff").write_text("", encoding="utf-8")
    for pattern, root in (("said/*.txt", lambda w: w.out), ("vectors/N*/drawing.svg", lambda w: w.video), ("scenes/S*/scene.steps.json", lambda w: w.video), ("scenes/S*/board.png", lambda w: w.video), ("vectors/N*/*.png", lambda w: w.video), ("scenes/S*/qa/*.png", lambda w: w.video)):
        a, b = ({f.relative_to(root(w)): f for f in sorted(root(w).glob(pattern))} for w in walks)
        unlike = [n for n in {**a, **b} if n not in a or n not in b or (clean(a[n].read_text(encoding="utf-8"), walks[0]) != clean(b[n].read_text(encoding="utf-8"), walks[1]) if n.suffix != ".png" else a[n].read_bytes() != b[n].read_bytes())]
        print(f"{pattern}: {len({**a, **b}) - len(unlike)} the same" + (f", otherwise: {', '.join(map(str, unlike))}" if unlike else ""))
        with shown.open("a", encoding="utf-8") as fh:
            for n in (n for n in unlike if n.suffix == ".txt" and n in a and n in b):
                fh.writelines(x + "\n" for x in difflib.unified_diff(clean(b[n].read_text(encoding="utf-8"), walks[1]).splitlines(), clean(a[n].read_text(encoding="utf-8"), walks[0]).splitlines(), f"{ref} {n}", f"now {n}", lineterm="", n=1))
    print(f"what the answers say otherwise: {shown}")
    return 1 if any(w.fails for w in walks) else 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("what", nargs="?", default="all", choices=("all", "walk", "beside", "images"))
    ap.add_argument("named", nargs="?")
    ap.add_argument("--from", dest="first", default="01", choices=STAGES)
    ap.add_argument("--to", dest="last", default="06", choices=STAGES)
    ap.add_argument("--at-once", action="store_true")
    ap.add_argument("--out", type=Path, default=Path("/tmp/reels-lab"))
    ap.add_argument("--approve", action="store_true")
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    if a.what == "beside":
        return beside(a.out, a.named or "origin/main")
    fails, file = [], LAB / "approved.json"
    kept = json.loads(file.read_text(encoding="utf-8")) if file.is_file() else {}
    if a.what in ("all", "walk"):
        if a.at_once:
            w = at_once(a.out, LAB.parent)
        else:
            w = Walk(a.out, LAB.parent)
            w.whole(a.first, a.last)
        report(w.steps)
        fails += w.fails
        kept["walk"] = table(w.steps) if a.approve else kept.get("walk")
    if a.what in ("all", "images"):
        import real
        got, bad = real.run(Path(a.named or real.FOLDER), a.out, Root(a.out / "root", LAB.parent), {} if a.approve else kept.get("images", {}))
        fails += bad
        kept["images"] = {**kept.get("images", {}), **got} if a.approve else kept.get("images")
    if a.approve and not fails:
        file.write_text(json.dumps(kept, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print("\n" + "\n".join([*(f"FAIL {f}" for f in fails), f"Result: {'FAIL' if fails else 'PASS'} ({len(fails)} fail)"]))
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
