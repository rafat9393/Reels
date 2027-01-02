"""The script and the scene descriptions as the tools read them (stages/01-script/script-template.md and
stages/02-scenes/scenes-template.md)."""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field as made
from pathlib import Path

from lib.frame import H, W
from lib.paths import newest

LINE = re.compile(r"L\d{2}-\d{2}")
SCENE = re.compile(r"S\d{2,3}")
DRAWING = re.compile(r"N\d{2,3}")
NAME = r"[a-z][a-z0-9]*(?:[-_][a-z0-9]+)*"      # a thing's name, or a part's
PART = rf"{NAME}(?:\.{NAME})*"      # what an image holds, as its drawing calls it: man, and man.head that moves by itself in it
TIME = re.compile(r"(L\d{2}-\d{2})(\.end)?([+-]\d+(?:\.\d+)?)?")      # a line of the voice: L01-02, L01-02.end, L01-02+0.3
SCRIPT_HEAD = re.compile(r"^#{1,6}\s*3\s*\.\s*الاسكربت")
MODEL = "المشهد النموذج"
SCENE_FIELDS = ("ماذا نرى", "التحول", "الصورة", "من القريب إلى البعيد", "ما يتحرك", "مكان النص")
BAND = re.compile(r"\b(top|middle|bottom)\b")      # of what the frame keeps safe for text
ARABIC = re.compile(r"[\u0621-\u064A]")
COLOUR = ("brightness", "contrast", "saturation", "hue")
NUMBER = r"[+-]?\d+(?:\.\d+)?"
# where a thing goes, how it turns or bends, and grows: a row of «الحركة» says it in these, as its script will, or how its colour changes, or what it becomes
FAR = re.compile(rf"(?P<way>[xy])\s*(?P<px>{NUMBER})|(?P<turn>{NUMBER})\s*(?:°|درجة)|×\s*(?P<size>\d+(?:\.\d+)?)"
                 rf"|(?P<colour>{'|'.join(COLOUR)})\s*(?P<by>{NUMBER})|(?P<to>{DRAWING.pattern}\.{NAME}(?:\.{NAME})*)")
LEAST = {"px": 40, "°": 8, "×": 1.1, **dict.fromkeys(COLOUR, 20)}      # less than this is not seen on a phone
AWAY = re.compile(r"(-?\d+)\s*px")      # how far behind the stage a place is, or a part of it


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
class Act:
    """A row of «الحركة»: with a line of the voice, what one thing does, and how far."""
    line: str
    name: str      # as «العناصر» names it: N02.man, N02.man.arm
    said: str      # what is seen
    how: str       # as it is written
    row: int       # of its table: what moves together is in one

    @property
    def far(self) -> list[tuple[str, float | str]]:
        """How far, each way that it is said: ("x", 300), ("y", -120), ("°", -40), ("×", 1.5), ("hue", -60), or ("to", "N02.cup-broken"), what it
        becomes; nothing where something else is written."""
        how = re.sub(r"^\s*من\b", "", western(self.how).replace("−", "-"))
        if re.search(r"[^\W_]", re.sub(r"\bو", "", FAR.sub(" ", how))):
            return []
        far = [(m["way"], float(m["px"])) if m["px"] else ("°", float(m["turn"])) if m["turn"] else ("×", float(m["size"])) if m["size"] else
                (m["colour"], float(m["by"])) if m["colour"] else ("to", m["to"]) for m in FAR.finditer(how)]
        return [] if ("×", 0.0) in far else far

    @property
    def comes(self) -> bool:
        """Whether it enters then, and comes to its place from so far."""
        return bool(re.match(r"\s*من\b", self.how))

    @property
    def size(self) -> dict[str, float]:
        """The same with no direction: of a growth, how many times, or how many times smaller."""
        far = dict(self.far)
        gone = math.hypot(far.pop("x", 0), far.pop("y", 0))
        return {**({"px": gone} if gone else {}), **{kind: max(v, 1 / v) if kind == "×" else abs(v) for kind, v in far.items() if kind != "to"}}


    @property
    def unseen(self) -> bool:
        """Whether a phone would not show it, were the thing as large as the frame."""
        size, edge = self.size, math.hypot(W, H) / 2
        goes = size.get("px", 0) + edge * (math.radians(size.get("°", 0)) + size.get("×", 1) - 1)
        return bool(size) and goes < LEAST["px"] and all(size.get(kind, 0) < LEAST[kind] for kind in COLOUR)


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
    away: dict[str, float] = made(default_factory=dict)            # of a place and its parts, those whose row says how many px behind the stage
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
    """The names in a cell, as they are written: those between `, where there are any, since what follows one may say what it is."""
    return re.findall(r"`([A-Za-z][\w.-]*)`", cell) or [x.strip(".") for x in re.findall(r"[\w.-]*[A-Za-z][\w.-]*", cell)]


def described(cell: str) -> list[tuple[str, str]]:
    """The joints or the parts that a cell names, `wheel` the left wheel، و`load` the load on it, each with what it is."""
    return [(name, re.sub(r"[،,;؛\s]+و?\s*$", "", AWAY.sub("", western(said))).strip()) for name, said in re.findall(r"`([A-Za-z][\w.-]*)`([^`]*)", cell)]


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
    """scenes-v<k>.md: what the reel's scenes share, the scene table with a card for each scene, the images of what they are composed of, and
    what moves with each line of the voice."""

    def __init__(self, path: Path, order: list[str]):
        self.path, self.text = path, path.read_text(encoding="utf-8")
        parts = re.split(r"^###\s+(S\d{2,3})\b.*$", self.text, flags=re.M)
        self.head = parts[0]
        # a card ends at the next scene card or section heading
        cards = {sid: re.split(r"^#{1,2}\s", body, maxsplit=1, flags=re.M)[0] for sid, body in zip(parts[1::2], parts[2::2])}
        self.rows: list[SceneRow] = []
        self.images: dict[str, Picture] = {}
        self.acts: list[Act] = []
        for i, c in enumerate(table(self.text)):
            if SCENE.fullmatch(c[0]):
                said = next((x for x in c[1:] if LINE.match(x)), "")
                self.rows.append(SceneRow(c[0], expand(said, order), said, cards.get(c[0])))
            elif DRAWING.fullmatch(c[0]):
                self.picture(*(([*c[:3], "", *c[3:]] if len(c) < 6 else c) + [""] * 5)[:6])      # a row with a cell short has none for its joints
            elif LINE.fullmatch(c[0]):
                _, name, said, how = (c + [""] * 3)[:4]
                names, hows = latin(name) or [""], [x.strip() for x in how.replace("`", "").split("/")]      # what moves together is in one row, each as far or by its own
                self.acts += [Act(c[0], x, said, far, i) for x, far in zip(names, hows if len(hows) == len(names) else ["/".join(hows)] * len(names))]
        self.model = next(iter(SCENE.findall(field(self.head, MODEL) or "")), "")      # the scene the looks were made of

    def picture(self, name: str, thing: str, said: str, bends: str, parts: str, scene: str) -> None:
        """A row of «العناصر»."""
        p, thing = self.images.setdefault(name, Picture(name)), "".join(latin(thing)[:1])
        p.place = p.place or not thing
        if not thing:      # the place itself is as far as the farthest of it
            p.away = {name: float(px[1]) for name, cell in [("", said), *((name, cell) for name, cell in re.findall(r"`([\w.-]+)`([^`]*)", parts))] if (px := AWAY.search(western(cell)))}
            parts = AWAY.sub("", western(parts))
        p.twice += [thing or name] if thing in p.things else []
        p.joints[thing], p.things[thing] = ([f"{thing}.{x}" if thing else x for x in latin(cell)] for cell in (bends, parts))
        p.said[thing], p.moves[thing], p.scenes[thing] = said, (bends, parts), next(iter(SCENE.findall(scene)), "")

    def moves(self, sid: str) -> list[Act]:
        """What moves in a scene, in the order of its lines."""
        lines = next((s.lines or [] for s in self.rows if s.id == sid), [])
        return sorted((a for a in self.acts if a.line in lines), key=lambda a: lines.index(a.line))

    def lowered(self, before: Scenes) -> list[str]:
        """What moves here less than it did in an earlier version, or not at all with that line."""
        now = {(a.line, a.name): a for a in self.acts}
        gone = lambda was, act: not act or any(act.size.get(kind, 0) < v for kind, v in was.size.items())
        return [f"{a.line} {a.name} ({a.how}، وصار {act.how if act else 'بلا صف'})" for a in before.acts if gone(a, act := now.get((a.line, a.name)))]

    def change(self, sid: str) -> list[str]:
        """What is seen to happen in a scene: with each line, as «الحركة» says it, or, until that is written, its card's «التحول»."""
        said: dict[str, list[str]] = {}
        for a in self.moves(sid):
            said.setdefault(a.line, []).append(a.said)
        return [f"{lid}: {'؛ '.join(dict.fromkeys(x))}" for lid, x in said.items()] or [field(self.card(sid), "التحول") or ""]

    def card(self, sid: str) -> str:
        """A scene's card with its heading, without what the template says beside each of its fields."""
        m = re.search(rf"^###\s+{sid}\b.*?(?=^#{{1,3}}\s|\Z)", self.text, flags=re.M | re.S)
        return re.sub(r"^(\s*-\s*\*\*[^*\n]+\*\*)\s*\([^)\n]*\):", r"\1:", m.group(0).strip(), flags=re.M) if m else ""


def scenes_of(video: Path) -> Scenes:
    """The newest scene descriptions, over the newest script."""
    return Scenes(newest(video / "script", "scenes"), Script(newest(video / "script", "script")).order)
