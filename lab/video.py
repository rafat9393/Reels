"""The made-up video that the lab takes through the six stages: its text and voice, its images, drawn here from flat shapes, and all that an
executor writes on the way. It is small, and has one of everything that the tools do: a place with a nearer part, joints, a part that turns at
a tilt, one that turns about its middle, a swap, copies, a scene that continues another, a camera among depths, a colour that changes, a thing that
carries another."""
from __future__ import annotations

import json
import math
import subprocess
from pathlib import Path

from PIL import Image, ImageDraw

W, H, FINE = 1080, 1920, 3
LENGTH = 61.0      # s of the voice

SUMMARY = """الطاحونة الهوائية آلة قديمة تحوّل حركة الريح إلى عمل. ظهرت أول مرة في بلاد فارس قبل نحو 1300 سنة، وكانت تدور حول محور قائم.
وفي أوروبا صار المحور أفقيًا، فارتفعت الأذرع وصارت تواجه الريح. تلتقط كل ذراع الهواء المائل فيدفعها إلى الجانب، فتدور الأذرع الأربع معًا نحو 15 دورة في الدقيقة.
ينقل محور خشبي الدوران إلى ترس كبير، ثم إلى حجر الرحى في الأسفل، فيدور الحجر العلوي أسرع من الأذرع خمس مرات.
يسقط القمح من فتحة في وسط الحجر، ويخرج دقيقًا من أطرافه. وكانت الطاحونة الواحدة تطحن نحو 100 كيلوغرام في الساعة.
وإذا اشتدت الريح طوى الطحّان القماش عن الأذرع، حتى لا يحترق الخشب من الاحتكاك.
واليوم تعمل توربينات الريح بالفكرة نفسها، لكنها تولّد الكهرباء بدل الدقيق.
"""

LINES = """L01-01 | كيف كانت {الريح} وحدها // تصنع خبز قرية كاملة // كل يوم؟ | t-quote
L01-02 | عرف الفرس هذه الآلة // البسيطة قبل نحو // 1300 سنة من اليوم. | t-body
L01-03 | كان محورها قائمًا يومها // مثل باب كبير // يدور حول نفسه. | t-body
L01-04 | ثم وضعه الأوروبيون نائمًا // فواجهت الأذرع {الهواء} مباشرة // وصارت أقوى بكثير. | t-body
L02-01 | كل ذراع مائلة قليلًا // فينزلق الهواء على وجهها // ويدفعها جانبًا. | t-body
L02-02 | هكذا تدور أربع أذرع طويلة // نحو 15 مرة في كل دقيقة. | t-body
L02-03 | والطحّان يقف تحتها // ويدير رأس الطاحونة بيده // كلما غيّرت الريح جهتها. | t-body
L03-01 | في الداخل عمود خشبي // ينزل بالحركة كلها // إلى ترس كبير مسنّن. | t-body
L03-02 | والترس يسرّع الحجر العلوي // حتى يسبق الأذرع // بخمس مرات. | t-body
L03-03 | من ثقب في منتصفه // ينزل {القمح} ببطء // بين حجرين ثقيلين. | t-body
L03-04 | وعند الحافة يخرج ناعمًا // أبيض يملأ الأكياس // واحدًا بعد آخر. | t-body
L04-01 | طاحونة واحدة // كانت تنتج // 100 كيلوغرام // في كل ساعة. | t-display
L04-02 | لكن العاصفة خطر عليها // فالخشب حين يحتك بسرعة // قد يشتعل وحده. | t-body
L04-03 | لذلك يلفّ الطحّان أشرعتها // قبل أن تقوى الريح // عليها وعليه. | t-body
L05-01 | أبراج الريح الحديثة // حفيدة تلك // الطاحونة القديمة. | t-quote
L05-02 | الأذرع نفسها والمحور نفسه // والهواء ما زال يعمل // كل يوم بلا أجر. | t-body
L05-03 | تغيّر شيء واحد فقط: // ما يخرج منها // في آخر الطريق. | t-body
L05-04 | خرج الخبز من الأولى // وتخرج {الكهرباء} اليوم // من الثانية. | t-quote"""

FIELD = {"sky": "#8FD3E8", "sun": "#FFE08A", "far": "#5FA8A0", "hill": "#3E8C7A", "near": "#2B5F57", "path": "#3D776C"}
ROOM = {"wall": "#3A2B47", "beam": "#51395E", "window": "#F4C95D", "floor": "#7A4B3A", "board": "#8C5A45"}


# ---------- shapes: (colour, points, the part that it is of) ----------

def oval(x, y, a, b=None, turn=0.0, n=72) -> list:
    b, c, s = b or a, math.cos(math.radians(turn)), math.sin(math.radians(turn))
    return [(x + a * math.cos(t) * c - b * math.sin(t) * s, y + a * math.cos(t) * s + b * math.sin(t) * c) for t in (2 * math.pi * i / n for i in range(n))]


def turned(points, at, by) -> list:
    c, s = math.cos(math.radians(by)), math.sin(math.radians(by))
    return [(at[0] + (x - at[0]) * c - (y - at[1]) * s, at[1] + (x - at[0]) * s + (y - at[1]) * c) for x, y in points]


def mill() -> list:
    """420 × 760, its blades' hub at 210, 200."""
    out = [("#E8D9B5", [(120, 240), (300, 240), (350, 760), (70, 760)], ""), ("#CDB98C", [(230, 240), (300, 240), (350, 760), (262, 760)], ""),
           ("#9C4A3C", [(110, 250), (210, 130), (310, 250)], ""), ("#5B3A33", [(170, 620), (250, 620), (254, 760), (166, 760)], ""), ("#5B3A33", oval(205, 420, 30, 36), "")]
    for k in range(4):
        out += [("#F7F3EA", turned([(222, 180), (262, 176), (262, 20), (222, 24)], (210, 200), 90 * k + 20), "blades"),
                ("#6B4A3A", turned([(202, 200), (218, 200), (218, 8), (202, 8)], (210, 200), 90 * k + 20), "blades")]
    return out + [("#3F2C2A", oval(210, 200, 24), "blades")]


def man() -> list:
    """300 × 560: shoulder 190, 200; elbow 262, 262."""
    return [("#2F3E63", [(92, 330), (150, 330), (146, 540), (88, 540)], ""), ("#3A4C78", [(144, 330), (206, 330), (214, 540), (156, 540)], ""),
            ("#4A2C22", [(70, 530), (150, 530), (150, 560), (64, 560)], ""), ("#4A2C22", [(152, 530), (236, 530), (240, 560), (152, 560)], ""),
            ("#D9603B", [(86, 178), (206, 178), (214, 344), (84, 344)], ""), ("#B94C2C", [(86, 178), (120, 178), (122, 344), (84, 344)], ""),
            ("#E98A5A", [(178, 186), (212, 190), (282, 250), (262, 284), (176, 222)], ""), ("#F2C39B", [(262, 284), (238, 262), (256, 150), (288, 154), (284, 262)], ""),
            ("#F2C39B", oval(272, 138, 24), ""), ("#F2C39B", [(128, 150), (164, 150), (168, 184), (124, 184)], "head"), ("#F2C39B", oval(146, 104, 48, 56), "head"),
            ("#3B2620", [(96, 104), (100, 60), (134, 36), (176, 42), (198, 82), (192, 100), (168, 76), (122, 78)], "head"), ("#3B2620", oval(164, 106, 5, 7), "head")]


def sack(full: bool) -> list:
    """220 × 260."""
    top = 20 if full else 150
    return [("#D9B779", [(30, 250), (16, top + 90), (52, top + 30), (168, top + 30), (204, top + 90), (190, 250)], ""), ("#BD9859", [(150, 250), (168, top + 30), (204, top + 90), (190, 250)], ""),
            ("#8A5A33", [(70, top + 34), (82, top + 8), (140, top + 8), (152, top + 34)], "")]


def cart() -> list:
    """560 × 400, its wheel a circle at a tilt about 390, 270."""
    out = [("#7A4630", [(40, 120), (500, 120), (470, 230), (80, 230)], ""), ("#93583C", [(40, 120), (500, 120), (494, 150), (48, 150)], ""), ("#5A3324", [(10, 176), (90, 184), (90, 204), (10, 196)], ""),
           ("#4A2A20", oval(390, 270, 96, 116, 8), "wheel"), ("#C98B52", oval(390, 270, 78, 96, 8), "wheel")]
    out += [("#4A2A20", [(390 + r * (78 * math.cos(t + d) * .99 - 96 * math.sin(t + d) * .139), 270 + r * (78 * math.cos(t + d) * .139 + 96 * math.sin(t + d) * .99)) for r, d in ((1.03, -.07), (1.03, .07), (0, 0))], "wheel")
            for t in (2 * math.pi * k / 8 for k in range(8))]
    return out + [("#2E1A16", oval(390, 270, 20, 24, 8), "wheel")]


def stone() -> list:
    """520 × 360: a millstone under another, seen from above."""
    return [("#6F6A75", oval(260, 250, 240, 96), ""), ("#8E8896", oval(260, 220, 240, 96), ""), ("#A9A3B2", oval(260, 150, 220, 88), "top"), ("#C9C3D1", oval(260, 130, 220, 88), "top"),
            ("#8E8896", [(70, 126), (210, 130), (210, 142), (74, 144)], "top"), ("#4B4654", oval(260, 130, 44, 18), "top")]


def bird() -> list:
    """160 × 90."""
    return [("#22304A", [(4, 30), (50, 16), (80, 46), (110, 16), (156, 30), (112, 40), (80, 74), (48, 40)], "")]


def tower() -> list:
    """420 × 900, its hub at 210, 210."""
    out = [("#F3F6F8", [(196, 210), (224, 210), (240, 900), (180, 900)], ""), ("#CBD5DB", [(212, 210), (224, 210), (240, 900), (214, 900)], "")]
    out += [("#FFFFFF", turned([(200, 204), (220, 204), (226, 120), (211, 6), (198, 120)], (210, 210), 120 * k + 12), "blades") for k in range(3)]
    return out + [("#9DB0BA", oval(210, 210, 22), "blades")]


THINGS = {"mill": (mill(), 420, 760), "man": (man(), 300, 560), "sack-full": (sack(True), 220, 260), "sack-empty": (sack(False), 220, 260), "cart": (cart(), 560, 400),
          "stone": (stone(), 520, 360), "bird": (bird(), 160, 90), "tower": (tower(), 420, 900)}


def field_() -> list:
    return [(FIELD["sky"], [(0, 0), (W, 0), (W, H), (0, H)], ""), (FIELD["sun"], oval(840, 420, 90), ""), (FIELD["far"], [(0, 1120), (260, 1010), (560, 1090), (820, 980), (W, 1060), (W, H), (0, H)], ""),
            (FIELD["hill"], [(0, 1290), (420, 1180), (W, 1260), (W, H), (0, H)], ""), (FIELD["near"], [(0, 1600), (360, 1520), (760, 1560), (W, 1500), (W, H), (0, H)], "near"),
            (FIELD["path"], [(300, H), (430, 1640), (520, 1640), (620, H)], "near")]


def room() -> list:
    return [(ROOM["wall"], [(0, 0), (W, 0), (W, H), (0, H)], ""), (ROOM["beam"], [(0, 180), (W, 180), (W, 250), (0, 250)], ""), (ROOM["beam"], [(470, 250), (560, 250), (560, 980), (470, 980)], ""),
            (ROOM["window"], [(770, 800), (950, 800), (950, 1040), (770, 1040)], ""), (ROOM["floor"], [(0, 1330), (W, 1330), (W, H), (0, H)], "floor"), (ROOM["board"], [(0, 1480), (W, 1480), (W, 1500), (0, 1500)], "floor")]


# each image of elements: a place, or its things with their corner and their size in it
PLACES = {"N01": field_(), "N03": room()}
APART = {"N02": {"mill": (40, 60, 0.85), "man": (430, 80, 1.0), "bird": (800, 300, 1.4), "cart": (40, 790, 0.9)},
         "N04": {"stone": (580, 810, 0.9), "sack-full": (60, 1250, 1.2), "sack-empty": (380, 1250, 1.2), "tower": (710, 1160, 0.8)}}
JOINED, GROUND = "N02-N04", "#FF00FF"      # both come as one picture
# each scene's image: its place, and its things as they stand there
SCENES = {"S01": ("N01", {"mill": (120, 660, 1.0), "man": (640, 1110, 0.8)}), "S02": ("N01", {"mill": (330, 560, 1.15), "bird": (160, 700, 0.9)}), "S03": ("N03", {"stone": (250, 1180, 1.1), "sack-full": (40, 1260, 1.0)}),
          "S04": ("N03", {"stone": (250, 1180, 1.1), "sack-full": (40, 1260, 1.0), "man": (700, 980, 1.0)}), "S05": ("N01", {"tower": (560, 560, 0.95), "cart": (60, 1290, 0.8)})}


def painted(layers: list[tuple[list, float, float, float]], ground: str = "#FFFFFF") -> Image.Image:
    im = Image.new("RGB", (W * FINE, H * FINE), ground)
    draw = ImageDraw.Draw(im)
    for shapes, x, y, k in layers:
        for colour, points, _ in shapes:
            draw.polygon([((x + k * px) * FINE, (y + k * py) * FINE) for px, py in points], fill=colour)
    return im.resize((W, H), Image.BOX)


def images() -> dict[str, Image.Image]:
    """Every image that an executor asks a generator for, by its name."""
    out = {name: painted([(shapes, 0, 0, 1)]) for name, shapes in PLACES.items()}
    out[JOINED] = painted([(THINGS[t][0], *at) for held in APART.values() for t, at in held.items()], GROUND)
    out |= {sid: painted([(PLACES[place], 0, 0, 1), *((THINGS[t][0], *at) for t, at in held.items())]) for sid, (place, held) in SCENES.items()}
    out["look-1"] = out["S01"]
    for n, order in ((2, (1, 2, 0)), (3, (2, 0, 1)), (4, (0, 2, 1))):
        out[f"look-{n}"] = Image.merge("RGB", [out["S01"].split()[k] for k in order])
    return out


def outlines() -> dict[str, dict[str, list]]:
    """Where SAM 3 would find each part of an image, by its word, in the frame's pixels."""
    out = {}
    for name, held in APART.items():
        for thing, (x, y, k) in held.items():
            for _, points, part in THINGS[thing][0]:
                if part:
                    out.setdefault(name, {}).setdefault(part, []).append([[round(x + k * px, 1), round(y + k * py, 1)] for px, py in points])
    for name, shapes in PLACES.items():
        for _, points, part in shapes:
            if part:
                out.setdefault(name, {}).setdefault(part, []).append([[min(max(px, 0), W - 1), min(max(py, 0), H - 1)] for px, py in points])
    return out


# ---------- what an executor writes ----------

def script(version: int = 1) -> str:
    rows = [[c.strip() for c in ln.split(" | ")] for ln in LINES.splitlines()]
    return "\n".join([f"# اسكربت: الطاحونة (الإصدار v{version})", "", "- أسماء وعناوين: بلاد فارس", "", "## 1. الأفكار", "", "الريح تطحن؛ المحور؛ الأذرع؛ الحجر؛ العاصفة؛ اليوم", "---", "لا شيء", "",
                      "## 2. الخطة", "", "- **الفكرة الأساسية** (R8): الريح التي صنعت الخبز تصنع الكهرباء", "- **الأسلوب والبنية**: سؤال، ثم كيف تعمل، ثم ما بقي منها", "", "## 3. الاسكربت", "",
                      "| المعرّف | السطر كما سيظهر | الحجم | النوع |", "|---|---|---|---|", *(f"| {lid} | {said} | {size} | نص |" for lid, said, size in rows), "", "## 4. الجولات", "",
                      "| الجولة | السؤال | أضعف سطر، ولماذا | ما فُعل به |", "|---|---|---|---|", "| 1 | أيها أقل فهمًا لو ظهر وحده؟ (R4) | L05-02 | صار فيه المحور |", ""])


def voice(folder: Path, late: float = 0) -> None:
    """A sound as long as the reel that falls silent between its lines, and the times of these, each by how many letters it has. late: how far
    the times are off."""
    said = [ln.split(" | ") for ln in LINES.splitlines()]
    size, at, out, heard = sum(len(x[1]) for x in said), 0.2, ["id,start,end"], []
    for lid, text, _ in said:
        long = (LENGTH - 0.6) * len(text) / size
        out.append(f"{lid.strip()},{at + late:.2f},{at + long - 0.1 + late:.2f}")
        heard.append(f"between(t,{at:.2f},{at + long - 0.1:.2f})")
        at += long
    (folder / "voice.csv").write_text("\n".join(out) + "\n", encoding="utf-8")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"sine=180:duration={LENGTH}", "-af", f"tremolo=f=4:d=0.7,volume='{'+'.join(heard)}':eval=frame", str(folder / "voice.wav")], check=True)


CARDS = {"S01": ("طاحونة على تل، ورجل يرفع ذراعه نحوها", "الأذرع تدور، والرجل يرفع ذراعه ثم يخفضها", "A windmill on a hill, its arms wide open, with a man who reaches up to it",
                 "the man on the near ground, the mill on its hill behind him, far blue hills under the sky", "the arms of the mill, the man and his arm", "top, on the plain light sky"),
         "S02": ("الطاحونة من قرب وفوقها طيور", "الأذرع تسرع، والطيور تعبر السماء أمامها", "The windmill from below, larger than the hill that it stands on, as birds cross in front of it",
                 "the birds, the mill, far blue hills under the sky", "the arms of the mill, the birds", "top, on the plain light sky"),
         "S03": ("حجر الرحى في غرفته وبجانبه كيس", "الحجر العلوي يدور، والكيس يكبر ثم يُفرغ", "Two millstones on the floor of a dark room, seen a little from above, with a full sack beside them",
                 "the sack, the stones, the dark wall with one lit window", "the upper stone, the sack", "middle, on the dark wall"),
         "S04": ("الغرفة نفسها، والرجل بجانب الحجر", "الحجر يبطئ، والرجل يلوّح بذراعه، واللون يحمرّ", "The same room as the man comes in beside the stones, his arm up",
                 "the man, the stones and the sack, the dark wall", "the man and his arm, the stones", "middle, on the dark wall"),
         "S05": ("برج حديث على التل، وعربة أمامه", "شفرات البرج تدور، والعربة تمضي بعجلتها", "A tall white wind turbine on the same hill, as an old wooden cart passes before it",
                 "the cart on the near ground, the turbine on the hill, far blue hills under the sky", "the blades of the turbine, the cart and its wheel", "top, on the plain light sky")}
AS_IN = {"S04": "S01: the man؛ S03: the room"}
RANGES = {"S01": "L01-01..L01-04", "S02": "L02-01..L02-03", "S03": "L03-01..L03-04", "S04": "L04-01..L04-03", "S05": "L05-01..L05-04"}
ELEMENTS = """| N01 | | the hills under the sky, 900 px | لا شيء | `near` the near ground 0 px | S01 |
| N03 | | the empty mill room, 600 px | لا شيء | `floor` the floor 0 px | S03 |
| N02 | `mill` | the stone windmill, complete | لا شيء | `blades` the four arms | S01 |
| N02 | `man` | the miller, standing, his arm up | `arm` the raised arm، و`arm.hand` its forearm | `head` the head | S01 |
| N02 | `bird` | a bird with its wings spread | لا شيء | لا شيء | S02 |
| N02 | `cart` | the wooden cart, complete | لا شيء | `wheel` the wheel | S05 |
| N04 | `stone` | the two millstones, one on the other | لا شيء | `top` the upper stone | S03 |
| N04 | `sack-full` | the sack, full | لا شيء | لا شيء | S03 |
| N04 | `sack-empty` | the same sack, empty | لا شيء | لا شيء | S03 |
| N04 | `tower` | the wind turbine, complete | لا شيء | `blades` its blades | S05 |"""
MOTION = """| L01-01 | `N02.mill.blades` | أذرع الطاحونة تبدأ الدوران | 60° |
| L01-02 | `N02.man.arm` | الرجل يرفع ذراعه | -50° |
| L01-02 | `N02.man.arm.hand` | كفه تميل مع ذراعه | -40° |
| L01-03 | `N02.mill.blades` | الأذرع تدور حول نفسها | 60° |
| L01-04 | `N02.man` | الرجل يقترب من الطاحونة | x -170 |
| L01-04 | `N02.man.head` | رأسه يرتفع نحوها | -12° |
| L02-01 | `N02.bird` | الطيور تعبر السماء | x 420 وy -60 |
| L02-02 | `N02.mill.blades` | الأذرع تدور أسرع | 180° |
| L02-03 | `N02.mill` | الطاحونة تكبر ونحن نقترب | ×1.2 |
| L03-01 | `N04.stone.top` | الحجر العلوي يبدأ الدوران | 90° |
| L03-02 | `N04.stone.top` | الحجر العلوي يسرع | 200° |
| L03-03 | `N04.sack-full` | الكيس يُرفع فوق الحجر | y -150 |
| L03-04 | `N04.sack-full` | الكيس يهبط وقد فرغ | y 130، و`N04.sack-empty` |
| L04-01 | `N02.man` | الرجل يدخل من اليمين | من x 340 |
| L04-02 | `N04.stone` | الحجر يسخن فيحمرّ | saturation 60 |
| L04-03 | `N02.man.arm` | الرجل يخفض ذراعه | 65° |
| L05-01 | `N04.tower.blades` | شفرات البرج تدور | 90° |
| L05-02 | `N02.cart` | العربة تمضي إلى اليمين | x 170 |
| L05-02 | `N02.cart.wheel` | عجلتها تدور | 120° |
| L05-03 | `N04.tower.blades` | الشفرات تسرع | 180° |
| L05-04 | `N02.cart` | العربة تبتعد | x 130 |"""


def scenes(whole: bool, version: int = 1) -> str:
    """The scene descriptions: the ideas alone, or with their elements and their motion."""
    out = [f"# المشاهد: الطاحونة (الإصدار v{version}، من الاسكربت v1)", "", "- **الجولات** (الأفكار، ثم صور المشاهد، ثم عناصرها، ثم المشاهد مركّبة): الأفكار: أضعفها S04 لأنه ساكن، فصار الحجر يحمرّ", "",
           "## 0. ما يجمع الريل (`rules/DESIGN.md` §1)", "", "- **المشهد النموذج** (الذي تُولَّد له الأنماط الأربعة): S01", "- **الأنماط** (بالإنجليزية: ألوان كل منها، ثم `|` وتكوينه إن خالف تكوين البطاقة):",
           "  - look-1: sky blue, deep green, warm orange", "  - look-2: pink dusk, violet, cream | from much closer", "  - look-3: pale gold, teal, rust", "  - look-4: night blue, silver, amber",
           "- **الهوية** (ألوان النمط المختار بكلماتها): sky blue, deep green, warm orange", "- **جو الموسيقى**: هادئ ثم أسرع قليلًا", "", "## 1. جدول المشاهد", "", "| المشهد | الأسطر |", "|---|---|",
           *(f"| {sid} | {lines} |" for sid, lines in RANGES.items()), "", "## 2. المشاهد", ""]
    for sid, (seen, change, image, near, moving, text) in CARDS.items():
        out += [f"### {sid}: مشهد", "", f"- **ماذا نرى** (ما يدور عنه الكلام): {seen}", f"- **التحول** (ماذا يحدث له مع كل سطر): {change}", f"- **الصورة** (المشهد في أقوى لحظاته): {image}", f"- **من القريب إلى البعيد**: {near}",
                f"- **ما يتحرك**: {moving}", f"- **مكان النص**: {text}", *([f"- **كما في**: {AS_IN[sid]}"] if sid in AS_IN else []), ""]
    if whole:
        out += ["## 3. العناصر", "", "| الصورة | الشيء | ما هو | مفاصله | أجزاؤه | من مشهد |", "|---|---|---|---|---|---|", ELEMENTS, "",
                "## 4. الحركة", "", "| السطر | ما يتحرك | ماذا نراه يفعل | كم |", "|---|---|---|---|", MOTION, ""]
    return "\n".join(out)


def texts(sid: str, **own: dict) -> list[dict]:
    """A scene's lines, each put by the tool but for what its script says of it."""
    return [{"text": lid, **own.get(lid.replace("-", "_"), {})} for lid in (ln.split(" ")[0] for ln in LINES.splitlines()) if lid.startswith(f"L{sid[1:]}-")]


# the scenes as the executor leaves them: what stands in each, and what it does
COMPOSED = {
    "S01": [{"add": "N01", "depth": {"N01": 900, "near": 0}}, {"add": "N02.mill", "depth": 400}, {"add": "N02.man", "on": "N01.near"}, *texts("S01"),
            {"move": "camera", "at": 0, "for": 9, "from": {"x": 560, "zoom": 112}, "to": {"x": 520, "zoom": 106}, "ease": "SineInOut"}, {"sound": "صرير خشب", "at": 0.4}],
    "S02": [{"add": "N01", "depth": {"N01": 900, "near": 0}}, {"add": "N02.mill", "depth": 300}, {"add": "N02.bird", "as": "flock", "x": [200, 330, 250], "y": [760, 820, 900], "size": [130, 110, 90], "at": 0.3, "each": 0.15},
            *texts("S02", L02_03={"x": 540, "y": 350, "ink": "#10243A"}), {"move": "flock", "at": 0.5, "for": 3.6, "by": {"x": 420, "y": -60}, "each": 0.1, "ease": "SineInOut"}],
    "S03": [{"add": "N03", "depth": {"N03": 600, "floor": 0}}, {"add": "N04.stone", "on": "N03.floor"}, {"add": "N04.sack-full", "behind": "N04.stone"}, *texts("S03"),
            {"swap": "N04.sack-full", "to": "N04.sack-empty", "at": "L03-04+0.4"}, {"sound": "حجر على حجر", "at": "L03-02"}],
    "S04": [{"continue": "S03"}, {"add": "N02.man", "x": 900, "y": 1270, "size": 560, "at": 0}, *texts("S04"),
            {"move": "N02.man", "at": 0.2, "for": 1.6, "from": {"x": 1240}, "to": {"x": 900}, "ease": "CubicOut"}],
    "S05": [{"add": "N01", "depth": {"N01": 900, "near": 0}}, {"add": "N04.tower", "depth": 500}, {"add": "N02.cart", "on": "N01.near"}, {"add": "N04.sack-full", "x": 210, "y": 1312, "size": 170, "on": "N02.cart"}, *texts("S05"),
            {"move": "N02.cart", "at": "L05-02", "for": 2.4, "by": {"x": 170}, "ease": "SineInOut"}, {"sound": "عجلة على حصى", "at": "L05-02+0.2"}]}
MOVED = {
    "S01": [{"move": "N02.mill.blades", "at": 0.3, "for": 3.0, "by": {"rotation": 75}, "ease": "SineIn"}, {"move": {"N02.man.arm": [{"rotation": -50}, {"rotation": -4}], "N02.man.arm.hand": [{"rotation": -40}, {}]}, "at": "L01-02+0.1", "for": [1.6, 1.4], "ease": "SineInOut"},
            {"move": "N02.mill.blades", "at": "L01-03+0.1", "for": 2.4, "by": {"rotation": 90}}, {"move": {"N02.man": {"x": -170}, "N02.man.head": {"rotation": -12}}, "at": "L01-04", "for": 4.2, "ease": "SineOut"}],
    "S02": [{"move": "N02.mill.blades", "at": "L02-02", "for": 3.0, "by": {"rotation": 400}, "ease": "SineInOut"}, {"move": "N02.mill", "at": "L02-03", "for": 3.8, "by": {"scale": 1.2}}],
    "S03": [{"move": "N04.stone.top", "at": "L03-01", "for": 2.6, "by": {"rotation": 110}, "ease": "SineIn"}, {"move": "N04.stone.top", "at": "L03-02+0.1", "for": 2.6, "by": {"rotation": 220}},
            {"move": "N04.sack-full", "at": "L03-03", "for": 3.0, "by": {"y": -150}, "ease": "SineInOut"}, {"move": "N04.sack-full", "at": "L03-04+0.5", "for": 2.8, "by": {"y": 130}}],
    "S04": [{"cmd": "symbol.set_kind", "params": {"symbol": "@N04.stone#symbol", "kind": "movie_clip"}}, {"cmd": "timeline.goto", "params": {"frame": 0}}, {"cmd": "layer.select", "params": {"layer": "@N04.stone", "select": True}},
            {"cmd": "element.set_filters", "params": {"filters": [{"type": "adjust_color", "saturation": 0}]}}, {"cmd": "timeline.insert_keyframe", "params": {"layer": "@N04.stone", "frame": 190}}, {"cmd": "timeline.goto", "params": {"frame": 190}},
            {"cmd": "element.set_filters", "params": {"filters": [{"type": "adjust_color", "saturation": 70}]}}, {"move": "N02.man.arm", "at": "L04-03", "for": 3.0, "by": {"rotation": 65}, "ease": "SineOut"}],
    "S05": [{"move": "N04.tower.blades", "at": 0.1, "for": 3.0, "by": {"rotation": 120}}, {"move": "N02.cart.wheel", "at": "L05-02", "for": 2.4, "by": {"rotation": 140}, "ease": "SineInOut"},
            {"move": "N04.tower.blades", "at": "L05-03", "for": 3.4, "by": {"rotation": 210}}, {"move": "N02.cart", "at": "L05-04", "for": 3.2, "by": {"x": 130}, "ease": "SineIn"}]}


def scene(sid: str) -> str:
    return "".join(json.dumps(d, ensure_ascii=False) + "\n" for d in [*COMPOSED[sid], *MOVED[sid]])


# what the opening of stage 03 leaves to be filled in: where a part turns, in its thing's own numbers, and where a joint bends and ends
AXES = {"mill.blades": (210, 200), "man.head": (146, 176), "tower.blades": (210, 210)}
JOINTS = {"man.arm": ((192, 206), (264, 262)), "man.arm.hand": ((264, 262), (272, 120))}
CIRCLES = {"cart.wheel": oval(390, 270, 110, 128, 8, 14), "stone.top": oval(260, 130, 226, 94, n=16)}


def drawing(name: str, begun: str) -> str:
    """A drawing's script with its joints and its axes filled in."""
    def at(part: str, p) -> list:
        x, y, k = APART[name][part.partition(".")[0]]
        return [round(x + k * p[0], 1), round(y + k * p[1], 1)]
    out = []
    for d in map(json.loads, begun.splitlines()):
        part = d.get("part") or d["joint"]
        if part in CIRCLES:      # a wheel is found by its circle alone; the stone's upper half by its shapes, and turns in the circle
            d = {"part": part, **({"shapes": d["shapes"]} if part == "stone.top" else {}), "turns": "M" + " L".join("{} {}".format(*at(part, p)) for p in CIRCLES[part]) + " Z"}
        elif part in AXES:
            d["pivot"] = at(part, AXES[part])
        elif part in JOINTS:
            d["at"], d["to"] = (at(part, p) for p in JOINTS[part])
        out.append(d)
    return "".join(json.dumps(d) + "\n" for d in out)


REEL = [{"id": "file.import", "params": {"paths": ["edit/music/bed.wav"]}, "as": "bed"}, {"id": "timeline.place", "params": {"item": "@bed", "track": "A2", "frame": 0, "duration": {"frame": round(LENGTH * 30)}}, "as": "music"},
        {"id": "clip.audioGain", "params": {"clips": ["@music"], "mode": "set", "db": -18}}, {"id": "clip.audioGain", "params": {"clips": ["@sounds"], "mode": "set", "db": -8}},
        {"id": "sequence.applyAudioTransition", "params": {"clip": "@music", "edge": "out", "frames": 45}}]
PACKAGE = "# حزمة النشر: الطاحونة\n\n## العناوين\n\n1. كيف صنعت الريح خبز قرية؟\n2. الطاحونة\n3. من الخبز إلى الكهرباء\n\n## الوصف\n\nآلة واحدة عمرها 1300 سنة.\n\n## الغلاف\n\n- 4.0: الرجل والطاحونة\n- 31.5: الحجر يدور\n- 50: البرج والعربة\n"
