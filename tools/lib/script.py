"""The script and the scene descriptions as the tools read them (stages/01-script/script-template.md and
stages/02-scenes/scenes-template.md)."""
from __future__ import annotations

import re
from dataclasses import dataclass, field as made
from pathlib import Path

from lib.paths import newest

LINE = re.compile(r"L\d{2}-\d{2}")
SCENE = re.compile(r"S\d{2,3}")
DRAWING = re.compile(r"N\d{2,3}")
NAME = r"[a-z][a-z0-9]*(?:[-_][a-z0-9]+)*"      # a thing's name, or a part's
PART = rf"{NAME}(?:\.{NAME})*"      # what an image holds, as its drawing calls it: man, and man.head that moves by itself in it
TIME = re.compile(r"(L\d{2}-\d{2})(\.end)?([+-]\d+(?:\.\d+)?)?")      # a line of the voice: L01-02, L01-02.end, L01-02+0.3
SCRIPT_HEAD = re.compile(r"^#{1,6}\s*3\s*\.\s*الاسكربت")
MODEL = "المشهد النموذج"
SCENE_FIELDS = ("ماذا نرى", "التحول", "التكوين")


def western(s: str) -> str:
    return s.translate({**{0x0660 + i: str(i) for i in range(10)}, **{0x06F0 + i: str(i) for i in range(10)}})


def number(s: str) -> float | None:
    s = western(s).strip()
    return float(s) if re.fullmatch(r"\d+(\.\d+)?", s) else None


def norm_word(w: str) -> str:
    """A word as it is compared: without marks, with one form of alef, ya and ta marbuta, and without a joined و or ف."""
    w = re.sub("[\u064b-\u0652\u0670\u0640]", "", w)
    w = re.sub("[أإآٱ]", "ا", w).replace("ى", "ي").replace("ة", "ه").replace("ؤ", "و").replace("ئ", "ي")
    w = re.sub(r"[^\w]", "", western(w))
    return w[1:] if len(w) > 3 and w[0] in "وف" else w


def words(text: str) -> list[str]:
    return [w for w in map(norm_word, text.split()) if w]


def written(text: str) -> str:
    """A line as the screen writes it, whatever the script has: no harakat or tanween, digits 0–9, and in Arabic its own punctuation."""
    text = western(re.sub("[\u064b-\u0650\u0652\u0670]", "", text))
    if re.search("[\u0600-\u06ff]", text):
        text = re.sub(r'"([^"]*)"', r"«\1»", re.sub(r"(?<!\d),|,(?!\d)", "،", text)).replace(";", "؛").replace("?", "؟")
    return text


def shown(text: str) -> str:
    """A line as it stands on the screen: without the {keyword} braces and the // breaks."""
    return " ".join(text.replace("{", "").replace("}", "").replace("//", " ").split())


def count_words(text: str) -> int:
    return sum(1 for x in shown(text).split() if re.search(r"\w", x))


def cells(row: str) -> list[str]:
    return [c.strip() for c in row.strip().strip("|").split("|")]


def table(text: str) -> list[list[str]]:
    """The rows of every table in a text."""
    return [cells(r) for r in text.splitlines() if r.strip().startswith("|")]


def field(text: str, label: str) -> str | None:
    """The text after the colon of a «**label** (hint): text» line, or None when there is no such line."""
    m = re.search(r"^\s*(?:-\s*)?\*\*" + re.escape(label) + r"\*\*[^:\n]*:[ \t]*(.*)$", text, flags=re.M)
    return m.group(1).strip() if m else None


def filled(value: str | None) -> bool:
    return value is not None and len(words(value)) >= 3


# ---------- the script ----------

@dataclass
class Line:
    id: str
    text: str
    token: str = ""
    type: str = ""
    whole: bool = True      # its row has every cell


class Script:
    """script-v<k>.md: the lines of «## 3. الاسكربت» alone, since a round may name lines too."""

    def __init__(self, path: Path):
        self.path, self.text = path, path.read_text(encoding="utf-8")
        after, self.found = [], False
        for raw in self.text.splitlines():
            if self.found and re.match(r"^#{1,6}\s", raw.strip()):
                break
            if self.found:
                after.append(raw)
            self.found = self.found or bool(SCRIPT_HEAD.match(raw.strip()))
        self.rows = [Line(c[0], written(c[1]) if len(c) > 1 else "", c[2].strip("` ") if len(c) > 2 else "", c[3] if len(c) > 3 else "", len(c) > 3)
                     for c in table("\n".join(after)) if re.fullmatch(r"L[\d-]+", c[0])]
        self.lines = {r.id: r for r in self.rows if LINE.fullmatch(r.id) and r.whole}
        said = re.findall(r"^[-*]\s*أسماء وعناوين\s*:(.*)$", self.text, flags=re.M)
        self.names = [x.strip() for s in said for x in re.split("[؛;]", s) if x.strip() and "<" not in x]

    @property
    def order(self) -> list[str]:
        return list(self.lines)


# ---------- the scenes ----------

@dataclass
class Picture:
    """An image of what the scenes are composed of, from its rows under «العناصر»: a place, or things apart on one ground in the order they
    are asked for."""
    name: str
    things: dict[str, list[str]] = made(default_factory=dict)      # each with the parts of it that are drawn apart, man: [man.head]; a place is ""
    joints: dict[str, list[str]] = made(default_factory=dict)      # and with those where it bends, man: [man.arm, man.arm.hand]
    said: dict[str, str] = made(default_factory=dict)              # what each is
    moves: dict[str, tuple] = made(default_factory=dict)           # what its row says of its joints and of its parts, or that it has none
    scenes: dict[str, str] = made(default_factory=dict)            # the scene whose image each is made from
    place: bool = False
    twice: list[str] = made(default_factory=list)

    @property
    def inner(self) -> list[str]:
        """What moves by itself in what it holds, joints and parts."""
        return [p for thing, parts in self.things.items() for p in (*self.joints[thing], *parts)]


@dataclass
class SceneRow:
    """A row of the scene table and the card under «### S01: …»."""
    id: str
    lines: list[str] | None      # None: a range that does not run forward through the script
    said: str
    card: str | None = None


def within(name: str, names) -> str | None:
    """The nearest of these names that one lies in: man.arm for man.arm.hand."""
    while name := name.rpartition(".")[0]:
        if name in names:
            return name
    return None


def latin(cell: str) -> list[str]:
    """The names in a cell, as they are written."""
    return [x.strip(".") for x in re.findall(r"[\w.-]*[A-Za-z][\w.-]*", cell)]


def expand(spec: str, order: list[str]) -> list[str] | None:
    """The lines a scene names: L01-01..L01-03, L02-01."""
    out = []
    for part in filter(None, map(str.strip, re.split("[,،]", spec))):
        a, dots, b = (x.strip() for x in part.partition(".."))
        if not dots:
            out.append(part)
        elif a not in order or b not in order or order.index(a) > order.index(b):
            return None
        else:
            out += order[order.index(a):order.index(b) + 1]
    return out


class Scenes:
    """scenes-v<k>.md: what the reel's scenes share, the scene table with a card for each scene, and the images of what they are composed of."""

    def __init__(self, path: Path, order: list[str]):
        self.path, self.text = path, path.read_text(encoding="utf-8")
        parts = re.split(r"^###\s+(S\d{2,3})\b.*$", self.text, flags=re.M)
        self.head = parts[0]
        # a card ends at the next scene card or section heading
        cards = {sid: re.split(r"^#{1,2}\s", body, maxsplit=1, flags=re.M)[0] for sid, body in zip(parts[1::2], parts[2::2])}
        self.rows: list[SceneRow] = []
        self.images: dict[str, Picture] = {}
        for c in table(self.text):
            if SCENE.fullmatch(c[0]):
                said = next((x for x in c[1:] if LINE.match(x)), "")
                self.rows.append(SceneRow(c[0], expand(said, order), said, cards.get(c[0])))
            elif DRAWING.fullmatch(c[0]):
                self.picture(*(([*c[:3], "", *c[3:]] if len(c) < 6 else c) + [""] * 5)[:6])      # a row with a cell short has none for its joints
        self.model = next(iter(SCENE.findall(field(self.head, MODEL) or "")), "")      # the scene the looks were made of

    def picture(self, name: str, thing: str, said: str, bends: str, parts: str, scene: str) -> None:
        """A row of «العناصر»."""
        p, thing = self.images.setdefault(name, Picture(name)), "".join(latin(thing)[:1])
        p.place = p.place or not thing
        p.twice += [thing or name] if thing in p.things else []
        p.joints[thing], p.things[thing] = ([f"{thing}.{x}" if thing else x for x in latin(cell)] for cell in (bends, parts))
        p.said[thing], p.moves[thing], p.scenes[thing] = said, (bends, parts), next(iter(SCENE.findall(scene)), "")

    def card(self, sid: str) -> str:
        """A scene's card with its heading, without what the template says beside each of its fields."""
        m = re.search(rf"^###\s+{sid}\b.*?(?=^#{{1,3}}\s|\Z)", self.text, flags=re.M | re.S)
        return re.sub(r"^(\s*-\s*\*\*[^*\n]+\*\*)\s*\([^)\n]*\):", r"\1:", m.group(0).strip(), flags=re.M) if m else ""


def scenes_of(video: Path) -> Scenes:
    """The newest scene descriptions, over the newest script."""
    return Scenes(newest(video / "script", "scenes"), Script(newest(video / "script", "script")).order)
