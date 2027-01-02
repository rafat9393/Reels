#!/usr/bin/env python3
"""Opens a stage and hands it over, each in one step, and writes 00-state.md on the way (WORKFLOW.md §3 and §6).

  python3 tools/stage.py new   <video-id> <summary.txt>   # a new video: its folder and its state, and stage 01 opened
  python3 tools/stage.py open  <video>          # the work as it stands: the stage in hand, or the end block that waits for a reply
  python3 tools/stage.py open  <video-id>.zip   # the same from the video's one file, wherever its folder is gone or is older
  python3 tools/stage.py open  <video> --images <file> ...      # the same, once these images are put among its own, each under its name
  python3 tools/stage.py open  <video> 03       # back to a stage: notes on what was handed over, or a change after its approval
  python3 tools/stage.py close <video> 03       # the stage's checks, then the video's one file, <video>/<video-id>.zip, and its end block
  python3 tools/stage.py wait  <video>          # stage 02 stands until images come that are made elsewhere: its file, and the block that says which
  python3 tools/stage.py next  <video>          # «التالي»: what was handed over is approved, and the next stage opened
  python3 tools/stage.py next  <video> 05       # the same after a change that touched nothing before stage 05

An opening holds, every time, all that the work goes on from: what WORKFLOW.md says of every stage, the stage's card, what READS names
for the job that its files show to be in hand, learned.md in a Craft stage, and what the stage has made so far. After notes on a stage it
holds every job's. The command that ends a job prints what the next one needs and has not been printed since the opening. All of it is
kept as open.md in the video's folder. What has nothing to say is not in it: tools that answer, a table with no row.

close FAILs (exit 1), and hands nothing over, on whatever the stage's own checks fail, and on:
  any      a stage that is not the one in hand: a change to an earlier one starts with open <video> and its number
  02, 03   a composed scene in which Gemini Decision sees a large fault (tools/lib/judge.py)
  04, 05   a scene that is not built as it is written now, or that is not exported; no preview of these frames; a row of «الحركة» that is not
           as it was approved with stage 02; a scene that does not move as it should (board.py --help); a scene that Gemini Decision stops
  06       no renders/reel-v<k>.mp4 of these scenes and this edit/reel.jsonl that passed its check; a publish/package-v<k>.md that lacks what its template asks
The end block says, from what the tools kept of each output (tools/lib/record.py, made.json), what was changed after it was first shown, or in
a later version since the one before it, and what was not; what «الحركة» asks less of than it was approved with; and which scenes went on without
Gemini Decision's yes.
next FAILs when a stage that it is to pass over was not approved, or does not pass its checks as it was approved.
"""
from __future__ import annotations

import argparse
import contextlib
import io
import re
import shlex
import shutil
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

from lib import paths, record
from lib.script import Scenes, field, scenes_of

STAGES = ("01", "02", "03", "04", "05", "06")
CRAFT = {"03": "VectorCraft", "04": "AniCraft", "05": "AniCraft", "06": "FilmCraft"}
TEMPLATE = paths.REPO / "stages" / "01-script" / "state-template.md"
END = "— آخر الفتح —"
GOES_ON = "الأمر التالي:"
AMMAN = timezone(timedelta(hours=3))
# what each job of a stage reads, in the order of its jobs: a skill without its description, a rule in these sections alone, a tool as its
# --help, and START, what of the video the stage starts from
START = "ما تبدأ منه المرحلة"
MOTION = (("skills/anicraft-animation/SKILL.md", ""), ("rules/DESIGN.md", "§4"), ("tools/board.py", ""), ("tools/scene.py", ""), (START, ""))
READS = {"01": ((("skills/script-writing/SKILL.md", ""), ("rules/ARABIC-TEXT.md", "§1 §2"), ("stages/01-script/script-template.md", ""), (START, "")),),
         "02": ((("skills/scene-design/SKILL.md", "§0 §1"), ("rules/DESIGN.md", ""), ("stages/02-scenes/scenes-template.md", ""), (START, "")),
                (("skills/scene-design/SKILL.md", "§0 §2"), ("rules/DESIGN.md", "§3"), (START, "")),
                (("skills/scene-design/SKILL.md", "§0 §2 §3"),),
                (("skills/scene-design/SKILL.md", "§4"), ("rules/DESIGN.md", "§3 §4"), ("rules/ARABIC-TEXT.md", "§3"), ("tools/board.py", ""), (START, ""))),
         "03": ((("skills/vectorcraft-drawing/SKILL.md", "§1"), ("tools/vectors.py", ""), (START, "")),
                (("skills/vectorcraft-drawing/SKILL.md", "§1 §2"), ("tools/vectors.py", ""), (START, ""))),
         "04": (MOTION,), "05": (MOTION,), "06": ((("skills/filmcraft-assembly/SKILL.md", ""), ("tools/reel.py", ""), ("stages/06-assembly/package-template.md", ""), (START, "")),)}
# what each stage makes, its rounds among it: an opening shows the newest of what is written, and names the rest
MADE = {"01": ("script/script-v*.md",), "02": ("script/scenes-v*.md", "images/*", "scenes/S*/scene.jsonl"), "03": ("vectors/rounds.md",),
        "04": ("scenes/rounds.md",), "05": ("scenes/rounds.md",), "06": ("publish/package-v*.md", "edit/reel.jsonl", "edit/music/*", "edit/sfx/*")}
# what the video's one file holds (WORKFLOW.md §2), but for the boards among the images; the rest is built from it
KEPT = ("00-state.md", "learned.md", "time.log", "made.json", "judged.json", "source/*", "script/*.md", "voice/*", "images/*", "vectors/rounds.md", "vectors/N*/edit/N*[0-9].jsonl",
        "scenes/*.md", "scenes/S*/scene.jsonl", "scenes/S*/text.json", "edit/reel.jsonl", "edit/music/*", "edit/sfx/*", "publish/*")
VOICE = ("بعد اعتماد الاسكربت سجّله بصوتك، وأرسل مع «التالي» ملفك الصوتي بعد هندسته، وملف توقيتات الأسطر المأخوذ منه (SRT أو VTT، أو جدول فيه بداية "
         "كل سطر ونهايته)؛ فالمشاهد تُبنى على توقيتك.\n\n")


# ---------- the state ----------

def gates(text: str) -> list[str]:
    return re.findall(r"^\|\s*\d+\s*:\s*([^|]+?)\s*\|", text, flags=re.M)


class State:
    """00-state.md: its fields, and the approvals of its gates."""

    def __init__(self, video: Path):
        self.file = video / "00-state.md"
        if not self.file.is_file():
            raise paths.Fail(f"no {self.file} (WORKFLOW.md §6)")
        self.text = self.file.read_text(encoding="utf-8")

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
        self.text = re.sub(rf"^\|\s*{int(self.stage)}\s*:.*$", f"| {int(self.stage)}: {name} | v{self.version} | {datetime.now(AMMAN):%Y-%m-%d} |", self.text, count=1, flags=re.M)
        self["stage_status"] = "approved"
        self.write()

    def begin(self, stage: str, version: int, status: str) -> None:
        self["stage_current"], self["stage_status"], self["output_version"] = stage, status, f"v{version}"
        self.write()

    def write(self) -> None:
        """The state with its next version, and the command that the work goes on with from it."""
        self["state_version"] = int(re.sub(r"\D", "", self["state_version"]) or 0) + 1
        run_ = lambda what, then="": f"`python3 {shlex.quote(str(paths.REPO / 'tools' / 'stage.py'))} {what} {self.file.parent.name}{then}`"
        on = (f"بعد رد رافت، «التالي» {run_('next')}، أو ملاحظة {run_('open', f' {self.stage}')}" if self["stage_status"] == "delivered" else run_("next" if self["stage_status"] == "approved" else "open"))
        self.text = re.sub(rf"\n*^{GOES_ON}.*", "", self.text, flags=re.M | re.S).rstrip() + f"\n\n{GOES_ON} {on}\n"
        paths.whole(self.file, self.text)


def with_folders(video: Path) -> Path:
    for d in ("source", "script", "voice", "images", "scenes", "text", "vectors", "edit/music", "edit/sfx", "renders", "publish"):
        (video / d).mkdir(parents=True, exist_ok=True)
    return video


def packed(video: Path) -> Path:
    """The video's one file, made again: all that its folder is built from."""
    out = video / f"{video.name}.zip"
    with zipfile.ZipFile(part := out.with_suffix(".part"), "w", zipfile.ZIP_DEFLATED, strict_timestamps=False) as z:
        for f in (f for pattern in KEPT for f in sorted(video.glob(pattern)) if f.is_file() and not re.fullmatch(r"images/(looks|scenes|sheet)-v.*", str(f.relative_to(video)))):
            z.write(f, Path(video.name) / f.relative_to(video))
    return part.replace(out)      # so that the one before it is there until this one is whole


def unpacked(given: str) -> str | Path:
    """A video as an opening names it. Its one file is unpacked into videos/, unless its folder is there and has gone as far; an older
    folder is kept beside it, under the version of its state."""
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
    if [*video.glob("vectors/N*/edit/N*[0-9].jsonl")]:
        print(f"{video} is made again from its one file. What its stage goes on from is built in it first, in this order: vectors.py draw, board.py, "
              "scene.py build of its scenes, scene.py export\n")
    return with_folders(video)


# ---------- a stage's card ----------

def card(stage: str) -> Path:
    return next((paths.REPO / "stages").glob(f"{stage}-*/STAGE.md"))


def title(stage: str) -> str:
    return card(stage).read_text(encoding="utf-8").splitlines()[0].partition(":")[2].strip()


def document(name: str, sections: str = "", first: bool = True) -> str:
    """A file of the repository as an opening prints it, a tool's help as far as its line of —. first: with what stands ahead of its sections."""
    text = (paths.REPO / name).read_text(encoding="utf-8")
    if name.endswith(".py"):
        return re.search(r'"""(.*?)"""', text, flags=re.S).group(1).split("\n—\n")[0].strip()
    head, *parts = re.split(r"^(?=## )", re.sub(r"\A---\n.*?\n---\n", "", text, flags=re.S), flags=re.M)
    return ((head if first else "") + "".join(p for p in parts if not sections or p[3] in sections)).strip()


def refused(video: Path, stage: str) -> str:
    """learned.md, with what the tools wrote in it of this stage's program alone, or nothing while it has no row."""
    kept = (video / "learned.md").read_text(encoding="utf-8").strip() if (video / "learned.md").is_file() else ""
    lines = [ln for ln in kept.splitlines() if not (m := re.match(r"\| (\w+Craft) \|", ln)) or m[1] == CRAFT[stage]]
    return "" if "\n".join(lines) in ("", record.HEAD.strip()) else "\n".join(lines)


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


def the_text(video: Path) -> str:
    return (video / "source" / "summary.txt").read_text(encoding="utf-8-sig").strip()


def the_voice(video: Path) -> str:
    """The script's plan, and its lines as they are written, on the voice's times."""
    import script_check
    import voice_check
    script = paths.newest(video / "script", "script")
    plan, report = re.search(r"^## 2\..*?(?=^## )", script.read_text(encoding="utf-8"), flags=re.M | re.S), video / "voice" / "voice-check.txt"
    given = [f.stat().st_mtime for f in (script, *(f for f in (video / "voice").glob("*") if f.name not in voice_check.OWN))]
    if (video / "voice" / "timings.json").is_file() and report.is_file() and report.stat().st_mtime > max(given):
        said = report.read_text(encoding="utf-8")
    else:
        said = heard(voice_check.check, video, argparse.Namespace(audio=None, timings=None))[1]
        if [*video.glob("script/scenes-v*.md")]:
            heard(script_check.check, video, True)      # the scenes' times stand on the voice's
    return f"{plan.group().strip() if plan else ''}\n\n{said}"


def shared(table) -> str:
    return f"الهوية: {field(table.head, 'الهوية')}"


def to_draw(video: Path) -> str:
    """What of the reel's images a hand is needed for: the joints and the parts of each, and what the scenes ask of these; how far each drawing is, and
    how those begin that are not drawn as they are now."""
    import images
    import vectors
    from lib import guides
    table, due, asked = scenes_of(video), vectors.due(video), {}
    for a in table.acts:
        asked.setdefault(a.name, []).append(f"{a.line} {a.said}، {a.how}")
    out = [shared(table), "", "what bends or moves by itself in the images, and what it does; all the rest of them is drawn whole:"]
    for name, p in table.images.items():
        for thing in (x for x in p.things if p.joints[x] or p.things[x]):
            full = f"{name}.{thing}" if thing else name
            out.append(f"{full}, {p.said[thing]}")
            out += [f"  {x[len(thing):].lstrip('.')} ({what}): {'؛ '.join(asked.get(f'{name}.{x}', [])) or f'{p.away.get(x, 0):g} px'}" for what, some in (("a joint", p.joints[thing]), ("a part", p.things[thing])) for x in some]
    new = [name for name in table.images if name not in due]
    if done := [name for name, still in due.items() if not still]:
        out += ["", f"drawn: {', '.join(done)}"]
    if again := [name for name, still in due.items() if still]:
        out += ["", f"to be drawn from its script and its image as they are now: {', '.join(again)}"]
    if gone := [name for name in new if not guides.find(video, name)]:
        out += ["", f"no image: {', '.join(gone)}"]
    if new := [name for name in new if name not in gone]:
        out += ["", heard(images.shapes, video, argparse.Namespace(names=new, at=None), True)[1]]
    return "\n".join(out)


def to_model(video: Path) -> str:
    """What the scene that the others are made after is built from, and its picture, with those of what moves by itself in its things."""
    from lib import planned, sheets
    table = scenes_of(video)
    if not table.model:
        raise paths.Fail(f"{table.path} names no scene in «المشهد النموذج»")
    sc, = planned.scenes(video, [table.model])
    shown = [sc.dir / "board.png", *(video / "vectors" / name / "parts.png" for name in dict.fromkeys(x.partition(".")[0] for x in planned.used(sc)))]
    return "\n\n".join([shared(table), planned.given(sc, table), heard(lambda: sheets.together("as composed", [f for f in shown if f.is_file()]))[1]])


def to_animate(video: Path, before: str = "") -> str:
    """How far each scene that was built is, and what the next of the others are built from: as many as an answer holds, and none that was told
    before."""
    import board
    from lib import planned, sheets
    table, built, new = scenes_of(video), [], []
    for sc in planned.scenes(video, []):
        if sc.document.is_file():
            built.append(f"{sc.sid} {sc.length:.2f} s: {unready(sc).removeprefix(f'{sc.sid}: ') or 'ready'}")
        elif f"\n### {sc.sid}" not in before:
            new.append(sc)
    said, told_ = planned.answered(new, table, paths.ROOM * 2 // 3)
    out = [*([] if before else [shared(table), "\n".join(built)]), *said]
    if told_:
        shown = [page for page, held in board.pages(video).items() if {sc.sid for sc in told_} & set(held) and page.is_file()]
        out.append(heard(lambda: sheets.together("as composed", shown))[1])
    if later := new[len(told_):]:
        out.append(f"what {' '.join(sc.sid for sc in later)} are built from comes with the build of these")
    return "\n\n".join(filter(None, out))


def to_assemble(video: Path) -> str:
    """Where each scene starts on the reel's time, its change, which says how it is joined to the one before, and the name of the sound
    file of every moment that has one."""
    from lib import planned
    from lib.frame import FPS
    table, sounds = scenes_of(video), planned.heard(video)
    scenes = planned.scenes(video, [])
    out = [f"جو الموسيقى: {field(table.head, 'جو الموسيقى')}", f"the reel: {sum(sc.frames for sc in scenes)} frames, {sum(sc.frames for sc in scenes) / FPS:.2f} s"]
    for sc in scenes:
        out.append(f"{sc.sid} from {sc.start:.2f} s: {field(table.card(sc.sid), 'التحول')}")
        out += [f"edit/sfx/{sc.sid}-{t:g}.wav: {said}" for of, t, said in sounds if of.sid == sc.sid]
    return "\n".join(out)


STARTS = {"01": the_text, "02": the_voice, "03": to_draw, "04": to_model, "05": to_animate, "06": to_assemble}


def in_hand(video: Path, stage: str) -> int:
    """Which of its jobs a stage is at, as its files show it."""
    from lib import guides
    if stage == "02":
        import script_check
        table, there = scenes_of(video) if [*video.glob(MADE["02"][0])] else None, lambda names: all(guides.find(video, name) for name in names)
        if not table or not table.images and not heard(script_check.check, video, True)[0]:
            return 0      # the ideas of the scenes, until each is whole
        if not there(s.id for s in table.rows):
            return 1      # every scene in one image, then its elements out of it, until all of them are there to compose it
        return 3 if table.images and there(table.images) else 2
    if stage == "03":
        return int(any(video.glob("vectors/N*/look.png")))      # from the shapes of an image to its drawing, then what is mended in it
    return 0


def due(video: Path) -> list[str]:
    """The images that stage 02 goes on with, of those that are not there: the looks, then every scene, then their elements."""
    from lib import guides
    table, looks = scenes_of(video), [f"look-{n}" for n in range(1, 5)]
    left = lambda names: [name for name in names if not guides.find(video, name)]
    return (left(looks) if left(looks) == looks else []) or left(s.id for s in table.rows) or left(table.images)


def titled(name: str, sections: str = "") -> str:
    return f"{name} --help" if name.endswith(".py") else f"{name} {sections}".strip()


def told(video: Path, stage: str, reads, printed=()) -> list[tuple[str, str]]:
    """What a job reads, each under its title, but for what stands under one of these titles already."""
    out, had = [], {}
    for title_ in printed:
        name, _, sections = title_.partition(" ")
        had.setdefault(name, set()).update(re.findall(r"§\d", sections) or [""])
    for name, sections in reads:
        if name == START:
            if name not in printed and (said := heard(lambda: print(STARTS[stage](video)))[1]):
                out.append((name, said))
        elif "" not in had.get(name, ()) and not (name.endswith("-template.md") and [*video.glob(MADE[stage][0])]):      # once written, the file itself is shown
            if left := [x for x in sections.split() or [""] if x not in had.get(name, ())]:
                out.append((titled(name, " ".join(left)), document(name, " ".join(left), name not in had)))
    return out


def goes_on(video: Path) -> None:
    """What a command that ended a job of the stage in hand prints: what the next job reads and was not printed since the opening."""
    if not (video / "00-state.md").is_file() or not (video / "open.md").is_file():
        return
    stage, kept = State(video).stage, video / "open.md"
    before, new = kept.read_text(encoding="utf-8"), []
    if stage == "02":
        print(f"the video's one file, as it stands: {packed(video)}")      # its images may be made elsewhere, and the work wait for them
    if stage == "05":      # the scenes that the opening had no room for
        new = [(f"{START}، تتمتها", said)] if (said := heard(lambda: print(to_animate(video, before)))[1]) else []
    else:
        new = told(video, stage, READS[stage][in_hand(video, stage)], re.findall(r"^═══ (.*)$", before, flags=re.M))
    if new:
        text = "\n\n".join([*(f"═══ {what}\n\n{x}" for what, x in new), END]) + "\n"
        kept.write_text(f"{before}\n{text}", encoding="utf-8")
        print(f"\nthe next step goes on from this, to «{END}»; it is in {kept} too\n\n{text}", end="")


def opening(video: Path, state: State) -> int:
    """Prints all that the job in hand goes on from, and keeps it in open.md. Notes may touch any job, so they bring them all."""
    import tools_check
    now_at = state.stage
    ok, tools = heard(tools_check.check, now_at)
    jobs, job = READS[now_at], in_hand(video, now_at) if state["stage_status"] == "in_progress" else None
    parts = [(titled(p, s), document(p, s)) for p, s in (("WORKFLOW.md", "§3 §4 §7" if now_at in CRAFT else "§3 §4"), (str(card(now_at).relative_to(paths.REPO)), ""))]
    for reads in jobs if job is None else [jobs[job]]:
        parts += told(video, now_at, reads, [what for what, _ in parts])
    if now_at in CRAFT and (rows := refused(video, now_at)):
        parts.append(("learned.md", rows))
    if not ok:
        parts.append(("tools", tools))
    for pattern in MADE[now_at]:
        if files := sorted((f for f in video.glob(pattern) if f.is_file()), key=lambda f: (paths.version(f), str(f))):
            written = files[-1].suffix in (".md", ".jsonl") and "S*" not in pattern
            text = files[-1].read_text(encoding="utf-8").strip() if written else ""
            if now_at == "02" and job == 3 and written:      # of the cards, what the scenes' scripts are written from; its tables are in these
                table = scenes_of(video)
                text = "\n".join(f"{s.id}: {field(table.card(s.id), 'التحول')}" for s in table.rows)
            parts.append((f"{files[-1].relative_to(video) if written else pattern}، كما هو الآن",
                          text if written else "  ".join(str(f.relative_to(video)) if "S*" in pattern else f.name for f in files)))
    head = [f"# المرحلة {now_at}: {title(now_at)}، الإصدار v{state.version}", f"This answer ends with «{END}»; the whole of it is in {video / 'open.md'}"]
    text = "\n\n".join(["\n".join(head), *(f"═══ {what}\n\n{said}" for what, said in parts), END]) + "\n"
    (video / "open.md").write_text(text, encoding="utf-8")
    lines, room, n = text.splitlines(keepends=True), paths.ROOM, 0
    while n < len(lines) and (room := room - len(lines[n].encode())) > 0:
        n += 1
    print("".join(lines[:n]), end="")
    if lines[n:]:
        print(f"the rest of it: sed -n '{n + 1},$p' {video / 'open.md'}")
    return 0 if ok else 1


# ---------- handing it over ----------

def unready(sc) -> str:
    """Why a scene cannot be handed over, or nothing."""
    return sc.unbuilt() or ("" if sc.drawn() else f"{sc.sid}: built, and not exported since: scene.py export")


def animated(video: Path, version: int | None) -> int:
    """The scenes as they are handed over with the preview of this version, or the model scene alone."""
    from lib import judge, motion, planned
    from script_check import motion_said
    table = scenes_of(video)
    scenes, approved = planned.scenes(video, [] if version else [table.model]), record.kept(video, "02", State(video).approved("02"), "cards")
    out = video / "renders" / f"preview-v{version}.mp4" if version else scenes[0].dir / "qa" / "preview.mp4"
    fails = [why for sc in scenes if (why := unready(sc))]
    if not fails and not (out.is_file() and out.stat().st_mtime >= max(sc.drawn()[-1].stat().st_mtime for sc in scenes)):
        fails.append(f"no {out} of these frames: scene.py export")
    said = {sc.sid: approved.get(sc.sid, {"now": {}})["now"].get("motion") for sc in scenes}
    if other := [sid for sid, motion_ in said.items() if motion_ and motion_ != record.short(motion_said(table, sid))]:
        fails.append(f"{', '.join(other)}: «الحركة» is not as Rafat approved it: a change to it is a new version of stage 02 (WORKFLOW.md §5)")
    fails += [f"{sc.sid}: {why}" for sc in scenes if not sc.unbuilt() for why in motion.faults(planned.Plan(sc), table.moves(sc.sid))]
    if not fails:
        fails += judge.drawn(video, scenes, table.moves)
    print("\n".join(f"FAIL {f}" for f in fails))
    return 1 if fails else 0


def assembled(video: Path, version: int) -> int:
    import reel as assembly
    from lib import planned
    reel, check = video / "renders" / f"reel-v{version}.mp4", video / "renders" / "qa" / "video-check.txt"
    made = [video / "edit" / "reel.jsonl", *(sc.document for sc in planned.scenes(video, []))]
    said, fails = check.read_text(encoding="utf-8") if check.is_file() else "", []
    if not reel.is_file() or any(f.is_file() and f.stat().st_mtime > reel.stat().st_mtime for f in made):
        fails.append(f"no {reel} of the scenes and {made[0].name} as they are now: reel.py {video} --version {version}")
    elif not said.startswith(f"{reel.name}:") or "Result: PASS" not in said:
        fails.append(f"{reel.name} did not pass its check: {check}")
    fails += assembly.package(video, version)
    print("\n".join(f"FAIL {f}" for f in fails))
    return 1 if fails else 0


def checks(video: Path, stage: str, version: int):
    """The stage's own checks, each a call that answers 0 when it passes."""
    import board
    import images
    import script_check
    import vectors
    given = argparse.Namespace(version=version)
    return {"01": [(script_check.check, video, False)],
            "02": [(script_check.check, video, True), (images.sheet, video, given), (board.whole, video, video / "scenes" / f"board-v{version}.png")],
            "03": [(vectors.board, video, given), (board.whole, video, video / "vectors" / f"scenes-v{version}.png")],
            "04": [(animated, video, None)], "05": [(animated, video, version)], "06": [(assembled, video, version)]}[stage]


# what the tools keep of a stage's outputs (tools/lib/record.py, made): its kind there, what it is called, since when it is watched, and what in
# it is told apart from the rest, with its name
TEXT, ASIDE = {"text": "النص وحده"}, {"text": "النص أو الكاميرا وحدهما", "camera": "النص أو الكاميرا وحدهما"}
WATCHED = {"01": (("script", "أسطر الاسكربت", "بعد أن اجتازت الفحص أول مرة", {}),),
           "02": (("cards", "بطاقات المشاهد", "بعد أن اجتازت الفحص أول مرة", {}), ("images", "الصور", "بعد أن عُرضت أول مرة", {}),
                  ("scenes", "المشاهد المركّبة", "بعد أن رُكّبت أول مرة", TEXT)),
           "03": (("drawings", "الرسوم", "بعد أن اجتازت الفحص أول مرة", {}),),
           "04": (("scenes", "حركة المشاهد", "بعد أول بناء", ASIDE),), "05": (("scenes", "حركة المشاهد", "بعد أول بناء", ASIDE),),
           "06": (("reel", "أجزاء المونتاج", "بعد أول تجميع", {}),)}


def facts(video: Path, stage: str, version: int) -> list[str]:
    """What the tools themselves saw of a stage's outputs, for Rafat: what was changed after it was first shown, and what was not; the motion that
    is planned for less than he approved; and the scenes that went on without Gemini Decision's yes."""
    from lib.planned import newest_script
    out, order = [], "، ".join
    for kind, what, since, aside in WATCHED[stage]:
        kept = record.changed(video, stage, version, kind)
        if kind in kept:      # one output, by what is in it
            kept = {name: {name: new} for name, new in kept[kind].items()}
        else:
            table = scenes_of(video)
            kept = {name: kept[name] for name in (*(f"look-{n}" for n in range(1, 5)), *(s.id for s in table.rows), *table.images) if name in kept}
        if not kept:
            continue
        new = [name for name, ways in kept.items() if any(is_new for way, is_new in ways.items() if way not in aside)]
        only = [name for name, ways in kept.items() if name not in new and any(ways.values())]
        since = f"منذ الإصدار {version - 1}" if version > 1 else since
        out.append(f"{what} ({len(kept)}): " + (f"تغيّر منها {since}: {order(new)}" if new else f"لم يتغير منها شيء {since}")
                   + (f"؛ وتغيّر {next(iter(aside.values()))} في {order(only)}" if only else "") + ("؛ والباقي كما كان" if new and len(new) + len(only) < len(kept) else ""))
    if stage == "02" and (approved := video / "script" / f"scenes-v{State(video).approved('02')}.md").is_file() and (
            less := scenes_of(video).lowered(Scenes(approved, newest_script(video).order))):
        out.append(f"أقل مما اعتمدته من الحركة: {order(less)}")
    if "02" <= stage <= "05":
        from lib import judge
        table = scenes_of(video)
        for sid, questions in judge.unsettled(video, [table.model] if stage == "04" else [s.id for s in table.rows]).items():
            out.append(f"{sid}: " + (f"لم يوافق عليه Gemini Decision في {judge.VERSIONS} صور متتالية مختلفة منه: {' '.join(questions)}" if questions else "لم يقبل Gemini Decision أن ينظر فيه"))
    return out


def block(video: Path, state: State) -> str:
    """What the message that hands a stage over ends with."""
    at = state.stage
    after = title(STAGES[STAGES.index(at) + 1]) if at != STAGES[-1] else "اكتمل الريل"
    seen = "".join(f"• {said}\n" for said in facts(video, at, state.version))
    seen = f"من سجل الأدوات، لا من كلام المنفذ:\n{seen}\n" if seen else ""
    return (f"{VOICE if at == '01' else ''}— انتهت المرحلة {at}: {title(at)}، الإصدار {state.version}.\n"
            f"يُكمَل الفيديو من أي مكان بملف واحد: {video.name}.zip\n\n"
            f"{seen}"
            f"ردّ بكلمة واحدة:\n• تعديل — واكتب ملاحظاتك بعدها في الرسالة نفسها\n• التالي — يعني اعتماد {gates(state.text)[int(at) - 1]}، ثم: {after}")


def wait(video: Path, a) -> int:
    """Hands over stage 02 as it stands until its images come: nothing is approved, and its next opening goes on from there."""
    import images
    import script_check
    state = State(video)
    if state.stage != "02" or state["stage_status"] == "delivered":
        raise paths.Fail(f"stage {state.stage} is {state['stage_status']}: only stage 02 waits for images")
    if not due(video):
        raise paths.Fail(f"every image is there: python3 tools/stage.py open {video} goes on")
    for run_, *args in ((script_check.check, video, True), (images.ask, video, argparse.Namespace(names=[]))):
        passed, said = heard(run_, *args)
        if not passed:
            print(said)
            return 1
    names = re.findall(r"^═══ (.*)$", (video / "images" / "prompts.txt").read_text(encoding="utf-8"), flags=re.M)
    print(f"to hand over with it: {packed(video)}\nand every image's description, ready to copy: {video / 'images' / 'prompts.txt'}\n\n"
          f"— المرحلة 02: {title('02')}، الإصدار {state.version}، وقفت حتى تصل صورها ({len(names)}): {'، '.join(names)}.\n"
          f"يُكمَل الفيديو من أي مكان بملف واحد ومعه الصور، كل منها باسمها: {video.name}.zip")
    return 0


def close(video: Path, a) -> int:
    state, passed = State(video), True
    if a.stage != state.stage:
        raise paths.Fail(f"stage {state.stage} is the one in hand, not {a.stage}: python3 tools/stage.py open {video} {a.stage}")
    for run_, *args in checks(video, state.stage, state.version):
        ok, said = heard(run_, *args)
        passed = passed and ok
        if shown := said if not ok else (m := re.search(r"^(open together|as before), .*", said, flags=re.M | re.S)) and m[0]:
            print(shown)
    if not passed:
        print(f"stage {state.stage} is not handed over")
        return 1
    if state["stage_status"] != "delivered":
        state["stage_status"] = "delivered"
        state.write()
    print(f"to hand over with it: {packed(video)}\n\n{block(video, state)}")
    return 0


# ---------- the commands ----------

def open_(video: Path, a) -> int:
    from lib import guides
    from lib.script import DRAWING, SCENE
    state, several = State(video), rf"{DRAWING.pattern}(-{DRAWING.pattern})*"
    for f in (given := [f.expanduser() for f in getattr(a, "images", None) or []]):
        if not f.is_file():
            raise paths.Fail(f"{f}: no such file")
        if f.suffix.lower() not in guides.KINDS or not re.fullmatch(rf"look-[1-4]|{SCENE.pattern}|{several}", f.stem):
            raise paths.Fail(f"{f}: not an image by one of the names that the stage waits for: look-1, S02, N03, N04-N22, as png, jpg or webp")
    for f in given:
        to = video / "images" / f"{f.stem}{f.suffix.lower()}"
        if f.resolve() != to.resolve():
            shutil.copyfile(f, to)
        for old in (video / "images").glob(f"{f.stem}.*"):
            if old != to:
                old.unlink()
    if state.stage == "02":
        from lib import things
        things.parted(video)
    status = state["stage_status"]
    if a.stage and (a.stage != state.stage or status in ("delivered", "approved")):
        given = state.version if a.stage == state.stage else state.approved(a.stage)      # the last version of it that Rafat saw
        state.begin(a.stage, given + 1, "changes_requested" if given else "in_progress")
    elif status == "delivered":
        print("\n\n".join([document("WORKFLOW.md", "§4"), f"stage {state.stage} was handed over, and waits for Rafat's reply", block(video, state)]))
        return 0
    elif status == "approved":
        return next_(video, argparse.Namespace(stage=None))
    return opening(video, state)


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
    if after == "02" and len([f for f in (video / "voice").glob("*") if f.is_file()]) < 2:
        print(f"the script is approved; stage 02 starts from the voice and its timing file, as Rafat sends them, in {video / 'voice'}: then this command again")
        return 0
    state.begin(after, state.approved(after) + 1, "in_progress")
    return opening(video, state)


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
    state["tool"] = paths.commit()
    state.begin("01", 1, "in_progress")
    return video


def run() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("new")
    p.add_argument("video_id", metavar="video-id")
    p.add_argument("summary", type=Path)
    p.set_defaults(fn=open_, stage=None)
    for name, fn in (("open", open_), ("close", close), ("next", next_)):
        p = sub.add_parser(name)
        p.add_argument("video")
        p.set_defaults(fn=fn)
        p.add_argument("stage", nargs=None if name == "close" else "?", choices=STAGES)
        if name == "open":
            p.add_argument("--images", nargs="+", type=Path, metavar="image")
    p = sub.add_parser("wait")
    p.add_argument("video")
    p.set_defaults(fn=wait)
    a = ap.parse_args()
    video = new(a.video_id, a.summary.expanduser()) if a.cmd == "new" else paths.video(unpacked(a.video) if a.cmd == "open" else a.video)
    return record.timed(video, f"stage.py {a.cmd}" + (f" {a.stage}" if getattr(a, "stage", None) else ""), a.fn, video, a)


if __name__ == "__main__":
    paths.main(run)
