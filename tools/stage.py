#!/usr/bin/env python3
"""Opens a stage and hands it over, each in one step, and writes 00-state.md on the way (WORKFLOW.md §3 and §6).

  python3 tools/stage.py new   <video-id> <summary.txt>   # a new video: its folder and its state, and stage 01 opened
  python3 tools/stage.py open  <video>          # the work as it stands: the stage in hand, or the end block that waits for a reply
  python3 tools/stage.py open  <video-id>.zip   # the same from the video's one file, wherever its folder is gone or is older
  python3 tools/stage.py open  <video> 03       # back to a stage: notes on what was handed over, or a change after its approval
  python3 tools/stage.py close <video> 03       # the stage's checks, then the video's one file, <video>/<video-id>.zip, and its end block
  python3 tools/stage.py next  <video>          # «التالي»: what was handed over is approved, and the next stage opened
  python3 tools/stage.py next  <video> 05       # the same after a change that touched nothing before stage 05

An opening holds, every time, all that a stage goes on from: its card and what the card reads, the state, learned.md in a Craft stage, whether the stage's
tools answer, of the text, the script, the scenes and the voice what this stage uses, and what the stage has made so far; and before it all what
WORKFLOW.md says of every stage, or the whole of it with --workflow, as tools/start.sh opens it. It is kept as open.md in the video's folder.

close FAILs (exit 1), and hands nothing over, on whatever the stage's own checks fail, and on:
  any      a stage that is not the one in hand: a change to an earlier one starts with open <video> and its number
  04, 05   a scene that is not built as it is written now, or that is not exported; no scenes/model.md; no preview of these frames
  06       no renders/reel-v<k>.mp4 of these scenes and this edit/reel.jsonl that passed its check; no publish/package-v<k>.md
next FAILs when a stage that it is to pass over was not approved, or does not pass its checks as it was approved.
A state whose gates are not those of stages/01-script/state-template.md FAILs too: a stage would be taken for another.
"""
from __future__ import annotations

import argparse
import contextlib
import io
import re
import shutil
import subprocess
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

from lib import paths, record

STAGES = ("01", "02", "03", "04", "05", "06")
CRAFT = {"03": "VectorCraft", "04": "AniCraft", "05": "AniCraft", "06": "FilmCraft"}
TEMPLATE = paths.REPO / "stages" / "01-script" / "state-template.md"
END = "— آخر الفتح —"
AMMAN = timezone(timedelta(hours=3))
# what each stage makes, its rounds among it: an opening shows the newest of what is written, and names the rest
MADE = {"01": ("script/script-v*.md",), "02": ("script/scenes-v*.md", "text/cards-v*.json", "images/*"), "03": ("vectors/rounds.md",),
        "04": ("scenes/rounds.md", "scenes/model.md"), "05": ("scenes/rounds.md",), "06": ("edit/notes.md", "edit/reel.jsonl", "edit/music/*", "edit/sfx/*")}
# what the video's one file holds (WORKFLOW.md §2); the rest is built from it
KEPT = ("00-state.md", "learned.md", "time.log", "source/*", "script/*.md", "voice/*", "images/*", "text/cards-v*.json", "vectors/rounds.md", "vectors/N*/edit/N*[0-9].jsonl",
        "scenes/*.md", "scenes/S*/scene.jsonl", "edit/reel.jsonl", "edit/notes.md", "edit/music/*", "edit/sfx/*", "publish/*")
VOICE = ("بعد اعتماد الاسكربت سجّله بصوتك، وأرسل مع «التالي» ملفك الصوتي بعد هندسته، وملف توقيتات الأسطر المأخوذ منه (SRT أو VTT، أو جدول فيه بداية "
         "كل سطر ونهايته)؛ فالمشاهد تُبنى على توقيتك.\n\n")


# ---------- the state ----------

def gates(text: str) -> list[str]:
    return re.findall(r"^\|\s*\d+\s*:\s*([^|]+?)\s*\|", text, flags=re.M)


class State:
    """00-state.md: its fields, the approvals of its gates, and its log."""

    def __init__(self, video: Path):
        self.file = video / "00-state.md"
        if not self.file.is_file():
            raise paths.Fail(f"no {self.file} (WORKFLOW.md §6)")
        self.text = self.file.read_text(encoding="utf-8")
        ours = gates(TEMPLATE.read_text(encoding="utf-8"))
        if gates(self.text) != ours:
            raise paths.Fail(f"the gates of {self.file} are {', '.join(gates(self.text)) or 'missing'}; they are now {', '.join(ours)}. Write its table as "
                             f"{TEMPLATE} has it, each approval beside what it approved, and in stage_current the number that the stage in hand has now")

    def __getitem__(self, key: str) -> str:
        m = re.search(rf"^{key}:[ \t]*(.*)$", self.text, flags=re.M)
        return m.group(1).strip() if m else ""

    def __setitem__(self, key: str, value) -> None:
        self.text = re.sub(rf"^{key}:.*$", lambda _: f"{key}: {value}", self.text, count=1, flags=re.M)

    @property
    def stage(self) -> str:
        said = re.sub(r"\D", "", self["stage_current"]).zfill(2)
        if said not in STAGES:
            raise paths.Fail(f"{self.file}: stage_current is {self['stage_current']!r}, not one of {', '.join(STAGES)}")
        return said

    @property
    def version(self) -> int:
        return int(re.sub(r"\D", "", self["output_version"]) or 1)

    def approved(self, stage: str) -> int:
        """The version Rafat approved at a stage's gate, or 0."""
        m = re.search(rf"^\|\s*{int(stage)}\s*:[^|]*\|[^|]*?v(\d+)", self.text, flags=re.M)
        return int(m.group(1)) if m else 0

    def approve(self) -> None:
        name = gates(self.text)[int(self.stage) - 1]
        self.text = re.sub(rf"^\|\s*{int(self.stage)}\s*:.*$", f"| {int(self.stage)}: {name} | v{self.version} | {now():%Y-%m-%d} |", self.text, count=1, flags=re.M)
        self["stage_status"] = "approved"
        self.write(f"اعتُمدت v{self.version}")

    def begin(self, stage: str, version: int, status: str, event: str) -> None:
        self["stage_current"], self["stage_status"], self["output_version"] = stage, status, f"v{version}"
        self.write(event)

    def write(self, event: str) -> None:
        """The state with its next version, and what happened as a row of its log."""
        self["state_version"] = version = int(re.sub(r"\D", "", self["state_version"]) or 0) + 1
        self["updated_on"], self["repo"] = f"{now():%Y-%m-%d %H:%M} (Asia/Amman)", f"https://github.com/rafat9393/Reels @ {commit()}"
        self.text = f"{self.text.rstrip()}\n| {version} | {now():%Y-%m-%d %H:%M} | {self.stage} | {event} |\n"
        self.file.write_text(self.text, encoding="utf-8")


def now() -> datetime:
    return datetime.now(AMMAN)


def with_folders(video: Path) -> Path:
    for d in ("source", "script", "voice", "images", "text"):
        (video / d).mkdir(parents=True, exist_ok=True)
    return video


def packed(video: Path) -> Path:
    """The video's one file, made again: all that its folder is built from."""
    out = video / f"{video.name}.zip"
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, strict_timestamps=False) as z:
        for f in (f for pattern in KEPT for f in sorted(video.glob(pattern)) if f.is_file()):
            z.write(f, Path(video.name) / f.relative_to(video))
    return out


def unpacked(given: str) -> str | Path:
    """A video as an opening names it. Its one file is unpacked into videos/, and its text laid on its images again, unless its folder
    is there and has gone as far; an older folder is kept beside it, under the version of its state."""
    import text_cards
    if not zipfile.is_zipfile(file := Path(given).expanduser()):
        return given
    version = lambda text: int(re.search(r"^state_version:\s*(\d+)", text, flags=re.M)[1])
    with zipfile.ZipFile(file) as z:
        if not (state := next((n for n in z.namelist() if re.fullmatch(r"[\w-]+/00-state\.md", n)), None)):
            raise paths.Fail(f"{file} is no video's file: a close makes it, <video-id>.zip")
        video = paths.root() / "videos" / Path(state).parent
        if (video / "00-state.md").is_file():
            if (here := version((video / "00-state.md").read_text(encoding="utf-8"))) >= version(z.read(state).decode()):
                return video
            video.rename(video.with_name(f"{video.name}-{here}"))
        z.extractall(video.parent)
    if [*video.glob("text/cards-v*.json")]:
        heard(text_cards.lay, video, [])
    return with_folders(video)


def commit() -> str:
    ran = subprocess.run(["git", "-C", str(paths.REPO), "log", "-1", "--format=%h"], capture_output=True, text=True)
    return ran.stdout.strip() or "-"


# ---------- a stage's card ----------

def card(stage: str) -> Path:
    return next((paths.REPO / "stages").glob(f"{stage}-*/STAGE.md"))


def title(stage: str) -> str:
    return card(stage).read_text(encoding="utf-8").splitlines()[0].partition(":")[2].strip()


def point(stage: str, label: str) -> str:
    """What a point of the card says: «- **يُسلَّم:** …»."""
    m = re.search(rf"^- \*\*{label}:\*\*(.*?)(?=^\S|\Z)", card(stage).read_text(encoding="utf-8"), flags=re.M | re.S)
    return " ".join(m.group(1).split()) if m else ""


def reads(stage: str) -> list[tuple[str, str]]:
    """The files that the card names, each with the sections of it that it names, as «§1 §2», or none for the whole."""
    return [(p, " ".join(re.findall(r"§\d", said))) for p, said in re.findall(r"`([^`]+)`((?:[ و،]*§\d)*)", point(stage, "اقرأ")) if (paths.REPO / p).is_file()]


def document(name: str, sections: str = "") -> str:
    """A file of the repository as it is read: a skill without its description, a tool as its --help, a rule in these sections alone."""
    text = (paths.REPO / name).read_text(encoding="utf-8")
    if name.endswith(".py"):
        return re.search(r'"""(.*?)"""', text, flags=re.S).group(1).strip()
    head, *parts = re.split(r"^(?=## )", re.sub(r"\A---\n.*?\n---\n", "", text, flags=re.S), flags=re.M)
    return (head + "".join(p for p in parts if not sections or p[3] in sections)).strip()


def refused(video: Path, stage: str) -> str:
    """learned.md, with what the tools wrote in it of this stage's program alone."""
    kept = (video / "learned.md").read_text(encoding="utf-8").strip() if (video / "learned.md").is_file() else ""
    lines = [ln for ln in kept.splitlines() if not (m := re.match(r"\| (\w+Craft) \|", ln)) or m[1] == CRAFT[stage]]
    return "nothing was refused yet" if "\n".join(lines) in ("", record.HEAD.strip()) else "\n".join(lines)


# ---------- what a stage starts from ----------

def heard(run, *args) -> tuple[bool, str]:
    """A tool's run inside this one: whether it passed, and what it printed."""
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        try:
            passed = not run(*args)
        except Exception as e:      # one part that stops must not hide the others
            print(f"FAIL {'' if isinstance(e, paths.Fail) else type(e).__name__ + ': '}{e}")
            passed = False
    return passed, out.getvalue().strip()


def scenes_of(video: Path):
    from lib.script import Scenes, Script
    return Scenes(paths.newest(video / "script", "scenes"), Script(paths.newest(video / "script", "script")).order)


def the_text(video: Path) -> str:
    return (video / "source" / "summary.txt").read_text(encoding="utf-8-sig").strip()


def the_voice(video: Path) -> str:
    """The script's plan, its lines on the voice's times once Rafat's two files are in voice/, and the room their letters take."""
    plan = re.search(r"^## 2\..*?(?=^## )", paths.newest(video / "script", "script").read_text(encoding="utf-8"), flags=re.M | re.S)
    return f"{plan.group().strip() if plan else ''}\n\n{lines_on(video)}\n\n{heard(lambda: print(rooms(video)))[1]}"


def rooms(video: Path) -> str:
    """The room that the letters of every line take on the frame."""
    from lib import cards
    from lib.script import Script
    sizes = ((line, cards.room(line)) for line in Script(paths.newest(video / "script", "script")).lines.values())
    return "مساحة حروف كل سطر على الإطار بالبكسل، عرض×ارتفاع: " + "، ".join(f"{line.id} {w}×{h}" for line, (w, h) in sizes)


def lines_on(video: Path) -> str:
    import voice_check
    report, own = video / "voice" / "voice-check.txt", ("timings.json", "voice-check.txt")
    given = [f.stat().st_mtime for f in (video / "voice").glob("*") if f.name not in own]
    if (video / "voice" / "timings.json").is_file() and report.is_file() and report.stat().st_mtime > max(given, default=0):
        return report.read_text(encoding="utf-8")
    return heard(voice_check.check, video, argparse.Namespace(audio=None, timings=None))[1]


def shared(table) -> str:
    from lib.script import field
    return f"الهوية: {field(table.head, 'الهوية')}"


def to_draw(video: Path) -> str:
    """Of every scene's card what is drawn, its images, and where its text will stand on them; and the shapes of every image that has no
    script yet, or is not the one its drawing was made over."""
    import images
    from lib import guides, stage
    table, cards = scenes_of(video), stage.cards_of(video)
    out, new = [shared(table)], []
    for s in table.rows:
        out += ["", table.card(s.id).partition("**تسلسل الظهور**")[0].strip()]
        for name in s.drawings:
            image = guides.find(video, f"{name}-{s.id}") or guides.find(video, name)
            folder = video / "vectors" / name
            done, same = (folder / "drawing.svg").is_file(), not image or guides.made_over(folder, image)
            out.append(f"{name}: {f'images/{image.name}' if image else 'no image'}" + (", drawn" if done else "") + ("" if same else " over another image"))
            new += [name] if guides.find(video, name) and not (same and (folder / "edit" / f"{name}.jsonl").is_file()) else []
        out += [f"{lid} on it at x {b[0]}–{b[2]}, y {b[1]}–{b[3]}" for lid in s.lines or [] if (b := cards.get(lid, {}).get("box"))]
    if new:
        out += ["", heard(images.shapes, video, argparse.Namespace(names=list(dict.fromkeys(new)), at=None))[1]]
    return "\n".join(out)


def to_model(video: Path) -> str:
    import scene
    table = scenes_of(video)
    if not table.model:
        raise paths.Fail(f"{table.path} names no scene in «المشهد النموذج»")
    return f"{shared(table)}\n\n{heard(scene.brief, video, argparse.Namespace(scenes=[table.model]))[1]}"


def to_animate(video: Path) -> str:
    """How far each scene is, and what those not built yet are built from."""
    import scene
    from lib import stage
    from lib.script import field
    table, out, new = scenes_of(video), [], []
    for sc, row in zip(stage.scenes(video, []), table.rows):
        out.append(f"{sc.sid} {sc.length:.2f} s, {' '.join(row.drawings)}: {unready(sc).removeprefix(f'{sc.sid}: ') or 'ready'}")
        if sc.document.is_file():
            out[-1] += f"\n    {field(row.card or '', 'التحول')}"
        else:
            new.append(sc.sid)
    return "\n\n".join([shared(table), (video / "scenes" / "model.md").read_text(encoding="utf-8").strip(), "\n".join(out),
                        *([heard(scene.brief, video, argparse.Namespace(scenes=new))[1]] if new else [])])


def to_assemble(video: Path) -> str:
    """The scenes on the reel's time, how each joins the one before it, and the name of the sound file of every moment that has one."""
    from lib import stage
    from lib.frame import FPS
    from lib.script import field
    table, sounds = scenes_of(video), stage.heard(video)
    scenes = stage.scenes(video, [])
    out = [f"جو الموسيقى: {field(table.head, 'جو الموسيقى')}", f"the reel: {sum(sc.frames for sc in scenes)} frames, {sum(sc.frames for sc in scenes) / FPS:.2f} s"]
    for sc, row in zip(scenes, table.rows):
        out += ["", f"{sc.sid} from {sc.start:.2f} s, frame {stage.timings(video)['scenes'][sc.sid]['start_frame']}: {field(row.card or '', 'التحول')}"]
        out += [f"edit/sfx/{sc.sid}-{t:g}.wav: {said}" for of, t, said in sounds if of.sid == sc.sid]
    return "\n".join(out)


STARTS = {"01": the_text, "02": the_voice, "03": to_draw, "04": to_model, "05": to_animate, "06": to_assemble}


def opening(video: Path, state: State, workflow: bool = False) -> int:
    """Prints all that the stage in hand goes on from, and keeps it in open.md."""
    import tools_check
    now_at = state.stage
    ok, tools = heard(tools_check.check, now_at)
    given = [("WORKFLOW.md", "" if workflow else "§3 §4 §7" if now_at in CRAFT else "§3 §4"), (str(card(now_at).relative_to(paths.REPO)), ""), *reads(now_at)]
    parts = [(f"{p} {said}".strip(), document(p, said)) for p, said in given]
    parts.append(("00-state.md", state.text.partition("\n## السجل")[0].strip()))
    if now_at in CRAFT:
        parts.append(("learned.md", refused(video, now_at)))
    parts.append(("tools", "all of them answer" if ok else tools))
    parts.append(("ما تبدأ منه المرحلة", heard(lambda: print(STARTS[now_at](video)))[1]))
    for pattern in MADE[now_at]:
        if files := sorted((f for f in video.glob(pattern) if f.is_file()), key=lambda f: (paths.version(f), f.name)):
            written = files[-1].suffix in (".md", ".json", ".jsonl")
            parts.append((f"{files[-1].relative_to(video) if written else pattern}، كما هو الآن",
                          files[-1].read_text(encoding="utf-8").strip() if written else "  ".join(f.name for f in files)))
    head = [f"# المرحلة {now_at}: {title(now_at)}، الإصدار v{state.version}", f"This answer ends with «{END}»; the whole of it is in {video / 'open.md'}"]
    text = "\n\n".join(["\n".join(head), *(f"═══ {what}\n\n{said}" for what, said in parts), END]) + "\n"
    (video / "open.md").write_text(text, encoding="utf-8")
    print(text, end="")
    return 0 if ok else 1


# ---------- handing it over ----------

def unready(sc) -> str:
    """Why a scene cannot be handed over, or nothing."""
    return sc.unbuilt() or ("" if sc.drawn() else f"{sc.sid}: built, and not exported since: scene.py export")


def animated(video: Path, version: int | None) -> int:
    """The scenes as they are handed over with the preview of this version, or the model scene alone."""
    from lib import stage
    scenes = stage.scenes(video, [] if version else [scenes_of(video).model])
    out = video / "renders" / f"preview-v{version}.mp4" if version else scenes[0].dir / "qa" / "preview.mp4"
    fails = [why for sc in scenes if (why := unready(sc))]
    if not fails and not (out.is_file() and out.stat().st_mtime >= max(sc.drawn()[-1].stat().st_mtime for sc in scenes)):
        fails.append(f"no {out} of these frames: scene.py export")
    if not (video / "scenes" / "model.md").is_file():
        fails.append(f"no {video / 'scenes' / 'model.md'}")
    print("\n".join(f"FAIL {f}" for f in fails))
    return 1 if fails else 0


def assembled(video: Path, version: int) -> int:
    from lib import stage
    reel, check = video / "renders" / f"reel-v{version}.mp4", video / "renders" / "qa" / "video-check.txt"
    package, made = video / "publish" / f"package-v{version}.md", [video / "edit" / "reel.jsonl", *(sc.document for sc in stage.scenes(video, []))]
    said, fails = check.read_text(encoding="utf-8") if check.is_file() else "", []
    if not reel.is_file() or any(f.is_file() and f.stat().st_mtime > reel.stat().st_mtime for f in made):
        fails.append(f"no {reel} of the scenes and {made[0].name} as they are now: reel.py {video} --version {version}")
    elif not said.startswith(f"{reel.name}:") or "Result: PASS" not in said:
        fails.append(f"{reel.name} did not pass its check: {check}")
    if not package.is_file():
        fails.append(f"no {package}")
    print("\n".join(f"FAIL {f}" for f in fails))
    return 1 if fails else 0


def checks(video: Path, stage: str, version: int):
    """The stage's own checks, each a call that answers 0 when it passes."""
    import images
    import script_check
    import text_cards
    import vectors
    given = argparse.Namespace(version=version)
    return {"01": [(script_check.check, video, False)],
            "02": [(images.looks, video, given), (script_check.check, video, True), (images.sheet, video, given), (text_cards.make, video, [])],
            "03": [(vectors.board, video, given)], "04": [(animated, video, None)], "05": [(animated, video, version)], "06": [(assembled, video, version)]}[stage]


def block(video: Path, state: State) -> str:
    """What the message that hands a stage over ends with."""
    at = state.stage
    after = title(STAGES[STAGES.index(at) + 1]) if at != STAGES[-1] else "اكتمل الريل"
    return (f"{VOICE if at == '01' else ''}— انتهت المرحلة {at}: {title(at)}، الإصدار {state.version}.\n"
            f"يُكمَل الفيديو من أي مكان بملف واحد: {video.name}.zip\n"
            f"هذه بوابة اعتماد: «التالي» يعني اعتماد {gates(state.text)[int(at) - 1]}.\n\n"
            f"ردّ بكلمة واحدة:\n• تعديل — واكتب ملاحظاتك بعدها في الرسالة نفسها\n• التالي — {after}")


def close(video: Path, a) -> int:
    state, passed = State(video), True
    if a.stage != state.stage:
        raise paths.Fail(f"stage {state.stage} is the one in hand, not {a.stage}: python3 tools/stage.py open {video} {a.stage}")
    for run_, *args in checks(video, state.stage, state.version):
        ok, said = heard(run_, *args)
        passed = passed and ok
        if shown := said if not ok else "".join(said.partition("open together")[1:]):
            print(shown)
    if not passed:
        print(f"stage {state.stage} is not handed over")
        return 1
    if state["stage_status"] != "delivered":
        state["stage_status"] = "delivered"
        state.write(f"سُلّمت v{state.version}")
    print(f"the video's one file, to hand over with it: {packed(video)}\n\n{block(video, state)}")
    return 0


# ---------- the commands ----------

def open_(video: Path, a) -> int:
    state = State(video)
    status = state["stage_status"]
    if a.stage and (a.stage != state.stage or status == "delivered"):
        given = state.version if a.stage == state.stage else state.approved(a.stage)      # the last version of it that Rafat saw
        state.begin(a.stage, given + 1, "changes_requested" if given else "in_progress", "أُعيدت" if given else "فُتحت")
    elif status == "delivered":
        print("\n\n".join([document("WORKFLOW.md", "" if a.workflow else "§4"), f"stage {state.stage} was handed over, and waits for Rafat's reply", block(video, state)]))
        return 0
    elif status == "approved":
        return next_(video, argparse.Namespace(stage=None, workflow=a.workflow))
    return opening(video, state, a.workflow)


def next_(video: Path, a) -> int:
    state = State(video)
    if state["stage_status"] not in ("delivered", "approved"):
        raise paths.Fail(f"stage {state.stage} is {state['stage_status']}: python3 tools/stage.py close {video} {state.stage} hands it over, and Rafat's reply approves it")
    later = STAGES[STAGES.index(state.stage) + 1:]
    if a.stage and a.stage not in later:
        raise paths.Fail(f"stage {a.stage} does not come after stage {state.stage}, which waits for its approval")
    for stage in later[:later.index(a.stage)] if a.stage else ():
        said = [f"FAIL stage {stage} was not approved yet"] if not state.approved(stage) else \
            [out for run_, *args in checks(video, stage, state.approved(stage)) for ok, out in [heard(run_, *args)] if not ok]
        if said:
            print("\n".join(said))
            raise paths.Fail(f"stage {stage} is the one to open: python3 tools/stage.py next {video} {stage}")
    if state["stage_status"] == "delivered":
        state.approve()
    if not later:
        print("the reel is approved; nothing is left to open")
        return 0
    after = a.stage or later[0]
    state.begin(after, state.approved(after) + 1, "in_progress", "فُتحت")
    return opening(video, state, a.workflow)


def new(video_id: str, summary: Path) -> Path:
    """A new video's folder, with the text as Rafat sent it and its state; or the one that this text has already."""
    video = paths.root() / "videos" / video_id
    if not summary.is_file():
        raise paths.Fail(f"no {summary}")
    if (video / "00-state.md").exists():
        if (video / "source" / "summary.txt").read_bytes() != summary.read_bytes():
            raise paths.Fail(f"{video} is there already, from another text: a new video takes another name")
        return video
    shutil.copyfile(summary, with_folders(video) / "source" / "summary.txt")
    (video / "00-state.md").write_text(TEMPLATE.read_text(encoding="utf-8"), encoding="utf-8")
    state = State(video)
    state["video_id"] = video_id
    state["source"] = f"source/summary.txt ({len(summary.read_text(encoding='utf-8-sig').split())} كلمة)"
    state.begin("01", 1, "in_progress", "فُتحت")
    return video


def run() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("new")
    p.add_argument("video_id", metavar="video-id")
    p.add_argument("summary", type=Path)
    p.add_argument("--workflow", action="store_true", help="WORKFLOW.md before it")
    p.set_defaults(fn=open_, stage=None)
    for name, fn in (("open", open_), ("close", close), ("next", next_)):
        p = sub.add_parser(name)
        p.add_argument("video")
        p.set_defaults(fn=fn)
        p.add_argument("stage", nargs=None if name == "close" else "?", choices=STAGES)
        p.set_defaults(workflow=False)
        if name == "open":
            p.add_argument("--workflow", action="store_true", help="WORKFLOW.md before it")
    a = ap.parse_args()
    video = new(a.video_id, a.summary.expanduser()) if a.cmd == "new" else paths.video(unpacked(a.video) if a.cmd == "open" else a.video)
    return record.timed(video, f"stage.py {a.cmd}" + (f" {a.stage}" if getattr(a, "stage", None) else ""), a.fn, video, a)


if __name__ == "__main__":
    paths.main(run)
