"""What the images are asked for with: the whole description of each, from the scene's card, the rows of «العناصر» and the style that all of them
share (skills/scene-design/prompts.md), and which images go to the generator with it, in their order."""
from __future__ import annotations

import functools
import re
from dataclasses import dataclass
from pathlib import Path

from lib import paths
from lib.frame import H, SAFE, W
from lib.script import ARABIC, BAND, Scenes, Script, described, field

MOST, FROM = 7, 3      # things on one image, and the scenes that they come from: so many came out whole and in their order
SAYS = {"scene": "الصورة", "near": "من القريب إلى البعيد", "moving": "ما يتحرك", "text": "مكان النص"}
FACES = {"person": "People have simple readable faces.", "thing": "Objects have no faces."}


@dataclass
class Asked:
    """An image to ask for."""
    name: str          # S02, N03, or N04-N22: the things of several, which are parted once it is there
    with_: list[str]   # the images that go with it: names of the reel's own, or what a real photo is of
    text: str


@functools.cache
def forms() -> dict[str, str]:
    said = (paths.REPO / "skills" / "scene-design" / "prompts.md").read_text(encoding="utf-8")
    return dict(re.findall(r"^## (\w+)\n+```text\n(.*?)```", said, flags=re.M | re.S))


def written(kind: str, **says) -> str:
    """A description with all that it says of its own; a line of it goes where that is empty."""
    def form(text: str, says: dict) -> str:
        return "\n".join(line.format(**says) for line in text.strip().split("\n") if all(says.get(x) for x in re.findall(r"\{(\w+)\}", line)))
    return form(forms()["every"], {"faces": " ".join(FACES.values()), **says, "own": form(forms()[kind], says)})


def band(table: Scenes, script: Script, sid: str) -> tuple[int, int] | None:
    """From where to where down the frame a scene keeps its text, as its card says and as high as its highest line needs, with room about it."""
    from lib import cards
    if not (m := BAND.search(field(table.card(sid), SAYS["text"]) or "")):
        return None
    high = max(cards.room(script.lines[lid])[1] for lid in next(s.lines for s in table.rows if s.id == sid)) + 80
    top = {"top": SAFE[1], "middle": (SAFE[1] + SAFE[3] - high) // 2, "bottom": SAFE[3] - high}[m[0]]
    return top, top + high


def colours(table: Scenes, look: str = "") -> tuple[str, str]:
    """The colours of the reel, or of one of its four looks, as the head of the scenes' file says them; and how that look is composed otherwise."""
    said = (re.search(rf"^\s*-\s*{look}\s*:[ \t]*(.*)$", table.head, flags=re.M) or [""] * 2)[1] if look else field(table.head, "الهوية") or ""
    own, _, other = said.partition("|")
    return own.strip(" `."), other.strip(" `.")


def scene(table: Scenes, script: Script, sid: str, look: str = "") -> Asked:
    """A scene whole, or one of the looks of the model scene."""
    from lib import cards
    card, row = table.card(sid), next(s for s in table.rows if s.id == sid)
    says = {k: (field(card, label) or "").strip(" .") for k, label in SAYS.items()}
    top, bottom = band(table, script, sid) or (SAFE[1], SAFE[1])
    (own, other), with_, same, faces = colours(table, look), [] if look else [table.model], [], dict(FACES)
    for said in re.split(r"[;؛]", field(card, "كما في") or ""):
        if m := re.fullmatch(r"\s*(S\d{2,3}|person|thing)\s*:\s*(.+?)\s*", said):
            with_.append(m[1] if m[1] not in FACES else f"a real picture of {m[2]}")
            same.append(f"Same {m[2]} as in reference image {len(with_)}." if m[1] not in FACES else
                        f"A recognizable likeness of {m[2]} as in reference image {len(with_)}, drawn in this same flat style.")
            faces.pop(m[1], None)
    says["scene"] += f". Composed otherwise: {other}." if other else "."
    wide = max(cards.room(script.lines[lid])[0] for lid in row.lines)
    text = written("scene", **says | {"text": BAND.sub("", says["text"], count=1).strip(" ,،:.")}, style="" if look else 1, same=" ".join(same), faces=" ".join(faces.values()), colors=own,
                   top=round(100 * top / H), bottom=round(100 * bottom / H), wide=min(round(100 * (wide + 60) / W), 90))
    return Asked(look or sid, with_, text)


def called(said: str) -> str:
    """What a row calls a thing: its first words, without what follows them."""
    return re.split(r"[,;:(]", said)[0].strip()


def place(table: Scenes, name: str) -> Asked:
    """A place without the things that the scenes take from its image."""
    p = table.images[name]
    sid = p.scenes[""]
    gone = [called(q.said[x]) for q in table.images.values() if not q.place for x, of in q.scenes.items() if of == sid]
    return Asked(name, [sid], written("place", scene=f"the place in reference image 1 without {', '.join(dict.fromkeys(gone))}." if gone else "the place in reference image 1, exactly as it is there.", colors=colours(table)[0]))


def things(video: Path, table: Scenes, names: list[str]) -> Asked:
    """The things of an image, or of several, apart on one ground."""
    from lib.things import ground
    of, rows = list(dict.fromkeys(sid for n in names for sid in table.images[n].scenes.values())), []
    for p in (table.images[n] for n in names):
        for x, said in p.said.items():
            inner = [called(what).removeprefix("the ") or name for cell in p.moves[x] for name, what in described(cell)]
            rows.append(f"{len(rows) + 1}. {said.strip(' .')}, as in reference image {of.index(p.scenes[x]) + 1}" + (f", its {', its '.join(inner)} clear of the rest of it" if inner else "") + ".")
    return Asked("-".join(names), of, written("things", scene=f"{len(rows)} separate items, in rows from left to right: {' '.join(rows)}", ground=ground(video, *names), colors=colours(table)[0]))


def together(table: Scenes, names: list[str]) -> list[list[str]]:
    """These images of things, so that each picture to be made holds the things of as many as it has room for."""
    out: list[list[str]] = []
    held = lambda some: sum(len(table.images[n].things) for n in some)
    of = lambda some: {sid for n in some for sid in table.images[n].scenes.values()}
    for name in sorted(names, key=lambda n: -held([n])):
        if room := next((some for some in out if held([*some, name]) <= MOST and len(of([*some, name])) <= FROM), None):
            room.append(name)
        else:
            out.append([name])
    return sorted((sorted(some) for some in out), key=lambda some: some[0])


def asked(video: Path, table: Scenes, script: Script, names: list[str]) -> list[Asked]:
    """These of the reel's images, as they are to be asked for."""
    apart = [n for n in names if n in table.images and not table.images[n].place]
    return [*(scene(table, script, table.model, n) for n in names if n.startswith("look-")), *(scene(table, script, n) for n in names if n.startswith("S")),
            *(place(table, n) for n in names if n in table.images and n not in apart), *(things(video, table, some) for some in together(table, apart))]


def unsaid(table: Scenes) -> list[str]:
    """What the scenes' cards leave out that their images are asked for with."""
    out = []
    for s in (s for s in table.rows if s.card is not None):
        says = {label: field(s.card, label) or "" for label in SAYS.values()}
        out += [f"{s.id}: «{label}» is what the generator reads, in English" for label, said in says.items() if ARABIC.search(said)]
        if says[SAYS["text"]] and not BAND.search(says[SAYS["text"]]):
            out.append(f"{s.id}: «{SAYS['text']}» names no top, middle or bottom of the frame")
    return out
