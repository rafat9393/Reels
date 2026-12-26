"""The numbers of a text, in digits or in Arabic words. The screen writes them in digits (rules/ARABIC-TEXT.md)."""
from __future__ import annotations

import re

from lib.script import western


def _plain(w: str) -> str:
    w = re.sub("[\u064b-\u0652\u0670\u0640]", "", w)
    return re.sub("[أإآٱ]", "ا", w).replace("ى", "ي").replace("ة", "ه")


_STEMS = {"ثلاث": 3, "اربع": 4, "خمس": 5, "ست": 6, "سبع": 7, "ثمان": 8, "ثماني": 8, "تسع": 9}
WORDS = {"واحد": ("unit", 1), "واحده": ("unit", 1), "اثنان": ("unit", 2), "اثنين": ("unit", 2), "اثنتان": ("unit", 2), "اثنتين": ("unit", 2),
         "ثلاثه": ("unit", 3), "اربعه": ("unit", 4), "خمسه": ("unit", 5), "سته": ("unit", 6), "سبعه": ("unit", 7), "ثمانيه": ("unit", 8),
         "تسعه": ("unit", 9), "عشر": ("unit", 10), "عشره": ("unit", 10),
         "احد": ("teen", 1), "احدي": ("teen", 1), "اثنا": ("teen", 2), "اثني": ("teen", 2), "اثنتا": ("teen", 2), "اثنتي": ("teen", 2),
         "عشرون": ("tens", 20), "عشرين": ("tens", 20), "ستون": ("tens", 60), "ستين": ("tens", 60), "ثمانون": ("tens", 80), "ثمانين": ("tens", 80),
         "مئه": ("hund", 100), "مائه": ("hund", 100), "مايه": ("hund", 100), "مئتان": ("hund", 200), "مئتين": ("hund", 200), "مائتان": ("hund", 200),
         "مائتين": ("hund", 200), "مئتي": ("hund", 200), "مائتي": ("hund", 200),
         "الف": ("big", 1000), "الفا": ("big", 1000), "الاف": ("big", 1000), "الفان": ("big2", 1000), "الفين": ("big2", 1000), "الفي": ("big2", 1000),
         "مليون": ("big", 10 ** 6), "مليونا": ("big", 10 ** 6), "ملايين": ("big", 10 ** 6), "مليونان": ("big2", 10 ** 6), "مليونين": ("big2", 10 ** 6),
         "مليار": ("big", 10 ** 9), "مليارا": ("big", 10 ** 9), "مليارات": ("big", 10 ** 9)}
for _s, _v in _STEMS.items():
    for _word, _means in ((_s, ("unit", _v)), (_s + "ون", ("tens", _v * 10)), (_s + "ين", ("tens", _v * 10)),
                          (_s + "مئه", ("hund", _v * 100)), (_s + "مائه", ("hund", _v * 100))):
        WORDS.setdefault(_word, _means)


def _word(tok: str):
    if tok in WORDS:
        return WORDS[tok]
    for p in ("و", "وب", "ب", "ل", "وال", "ال", "بال", "لل"):
        rest = tok[len(p):]
        if tok.startswith(p) and rest in WORDS and len(rest) >= 3:
            return None if "ال" in p and WORDS[rest][0] == "hund" else WORDS[rest]      # «بالمئة»: percent, not a hundred
    return None


def _run(toks: list[str], i: int) -> tuple[int, int]:
    """The number that starts at a word, and the word after it."""
    total, cur, j = 0, 0, i
    while j < len(toks) and (now := _word(toks[j])):
        kind, v = now
        ten_next = j + 1 < len(toks) and _word(toks[j + 1]) == ("unit", 10)
        if kind == "teen" or (kind == "unit" and ten_next and v < 10):      # أحد عشر، خمسة عشر
            if cur % 100 or not ten_next:
                break
            cur, j = cur + v + 10, j + 2
            continue
        if kind == "unit" and not cur % 100:      # a unit after a unit or a tens starts a new number
            cur += v
        elif kind == "tens" and cur % 100 < 10:
            cur += v
        elif kind == "hund" and v == 100 and 0 < cur < 10:      # ثلاث مئة
            cur *= 100
        elif kind == "hund" and not cur:
            cur = v
        elif kind in ("big", "big2"):
            total, cur = total + (cur or 1) * v * (2 if kind == "big2" and not cur else 1), 0
        else:
            break
        j += 1
    return total + cur, j


def spoken_numbers(text: str) -> set[str]:
    """«خمسة وعشرون» → 25, «ثلاثة آلاف» → 3000, «بين خمس وسبع» → 5 and 7, «سبع ساعات ونصف» → 7.5, «عشرة أجزاء من مئة» → 0.1."""
    toks, found = [_plain(w) for w in re.split(r"[^\w]+", text) if w], set()
    for i in range(1, len(toks) - 2):
        if toks[i] in ("جزء", "جزءا", "جزءين", "جزءان", "اجزاء") and toks[i + 1] == "من" and (whole := _word(toks[i + 2])):
            top = _word(toks[i - 1])
            if top and top[0] in ("unit", "tens"):
                found.add(f"{top[1] / {'hund': 100, 'big': 1000}.get(whole[0], whole[1]):g}")
    i = 0
    while i < len(toks):
        n, after = _run(toks, i)
        if n:
            found.add(str(n))
            if {"ونصف", "نصف"} & set(toks[after:after + 2]):
                found.add(f"{n}.5")
        i = max(after, i + 1)
    return found | {m + ".5" for m in re.findall(r"(\d+)\s*ونصف", western(text))}


def digits(text: str) -> set[str]:
    return {f"{float(n):.12g}" for n in re.findall(r"\d+(?:\.\d+)?", western(text))}


def amounts(text: str) -> set[str]:
    """Every number of a text as it is said: also «ساعتان»، «الضعف»، «ثلاثة أضعاف»، «نصف», and not «واحد», which seldom counts."""
    said = " ".join(_plain(w) for w in re.split(r"[^\w]+", text) if w)
    found = digits(text) | spoken_numbers(text) - {"1"} | set(re.findall(r"\b(?:و|ب|ل|ال|بال)*(نصف|ثلث|ربع|ضعف|اضعاف)(?:ي|ين|ان)?\b", said))
    return found | ({"2"} if re.search(r"\b(?:و|ب|ل|ال|بال)*(?:ساعت|ليلت|دقيقت|ثانيت|سنت|مرت|يوم|اسبوع|شهر|عام|قرن)(?:ين|ان)\b", said) else set())
