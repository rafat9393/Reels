"""Where each line of text stands and in what colours: where it is read best all the time that it is up, clear of what stands or passes there and of
its detail. A line that its script puts nowhere is put by this, again each time that what is behind it comes to speak against its place."""
from __future__ import annotations

import json

import cv2
import numpy as np
from PIL import Image

from lib import asked, cards, paths, planned, record, things, view
from lib.frame import CONTRAST, FPS, TYPED_S, H, W, contrasts, hexc, letters_mask
from lib.script import scenes_of

# all that is measured of a frame is half as large as it is
K = 0.25        # of a frame's size, to tell where things pass
CLEAR = 24      # px about a line that what stands in the scene stays out of


def settle(sc: planned.Scene) -> dict[str, list[str]]:
    """Writes the place and the colours of each line that its script puts nowhere, which stays as it was while it is read there; and answers with the
    other places of each."""
    from lib import guides
    if not (image := guides.find(sc.video, sc.sid)) or (plan := planned.Plan(sc, put=False)).errors or not plan.unput:
        return {}
    kept, script = planned.text_put(sc), planned.newest_script(sc.video)
    behind = {name: said for name, said in plan.sources().items() if name != str(planned.text_file(sc).relative_to(sc.video))}
    made = record.short(f"{behind} {guides.digest(image)} {sc.voice} {sc.frames} {[script.lines[d['text']].text for d, *_ in plan.unput]}")
    if made == kept.get("of"):
        return {}
    now, others, last = {"of": made}, {}, None
    light, dark, vivid = colours(guides.fitted(image))
    kept_for = asked.band(scenes_of(sc.video), script, sc.sid)
    for d, a, b in plan.unput:
        lid, line = d["text"], script.lines[d["text"]]
        card, typed = cards.make(line, light, light, unit="").image, min(a + round(TYPED_S * FPS), b - 1)
        frames = {f: view.frame(plan, f, text=False, k=0.5) for f in sorted({a, typed, (a + b) // 2, b - 1, *(m for m in plan.moments() if a < m < b)})}
        (low, high, drawn), passing = seen([*frames.values()]), crowd(plan, a, b - 1)
        was, near = kept.get(lid, {}), lambda x, y: float(share(passing, card, x, y))
        holds = lambda x, y, ink, accent=None, on=0.0: len(stood(card, x, y, (ink, accent or ink), low, high)) == 2 and near(x, y) <= on + 0.01
        if not (was and was["ink"] == d.get("ink", was["ink"]) and holds(**was)):
            tries, places = [(inks, spare) for inks in ([(d["ink"],)] if "ink" in d else [(light, dark), ("#FFFFFF", "#000000")]) for spare in (0.5, 0)], []
            for some in ([*frames.values()], [im for f, im in frames.items() if f >= typed]):      # all the time, or at least from when it is typed whole
                low, high, drawn = (low, high, drawn) if len(some) == len(frames) else seen(some)
                for inks, spare in tries:
                    places = places or spots(card, low, high, passing + 8 * drawn, inks, last, spare, kept_for)
                if places:
                    break
            places = places or [(0.0, (W / 2, 420.0), light)]      # with none, its line says so when it is drawn
            (_, (x, y), ink), *more = places
            accent = next(iter(stood(card, x, y, vivid(ink), low, high)), ink)
            was = {"x": x, "y": y, "ink": ink, **({"accent": accent} if "{" in line.text else {}), "on": round(near(x, y), 3)}
            if more:
                others[lid] = [f"x {x:g}, y {y:g}, {ink}" for _, (x, y), ink in more]
        now[lid], last = was, was["ink"]
    paths.whole(planned.text_file(sc), json.dumps(now, indent=1) + "\n")
    return others


def stood(card: Image.Image, x: float, y: float, inks, low: np.ndarray, high: np.ndarray) -> list[str]:
    """Which of these colours a card's letters are read in there."""
    under = cards.halved(np.asarray(letters_mask(card, *cards.corner(card, x, y))))
    low, high = low[under], high[under]
    return [c for c in inks if read(c, low, high).min() >= CONTRAST]


def share(passing: np.ndarray, card: Image.Image, x: float, y: float) -> float:
    """How much of a card, and of what is CLEAR about it, things stand in or pass."""
    a, b, c, d = card.getchannel("A").getbbox()
    left, top = x - card.width / 2, y - card.height / 2
    return passing[int(max(top + b - CLEAR, 0)) // 2:int(top + d + CLEAR) // 2, int(max(left + a - CLEAR, 0)) // 2:int(left + c + CLEAR) // 2].mean()


def seen(frames: list[Image.Image]) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Of the frame at some moments: how dark and how bright each point of it gets, with what is beside it, and how much detail lies about it."""
    lit, beside = [bright(im) for im in frames], np.ones((5, 5), np.uint8)
    return cv2.erode(np.min(lit, 0), beside), cv2.dilate(np.max(lit, 0), beside), np.mean([detail(im) for im in frames], 0)


def spots(card: Image.Image, low: np.ndarray, high: np.ndarray, busy: np.ndarray, inks: tuple, last: str | None, spare: float,
          band: tuple[int, int] | None = None) -> list[tuple[float, tuple, str]]:
    """Where a card is read in one of these colours, three places at most, the best first: what speaks against each, its middle and its colour. last:
    the colour of the line before it, which it keeps where it can. spare: of contrast, over the least. band: the part of the frame that its scene
    keeps for it."""
    found = []
    out_of = lambda y: 0.0 if not band else 0.3 * ((y < band[0] + card.height / 2 - 60) | (y > band[1] - card.height / 2 + 60))
    for ink in inks:
        cost = lambda x, y: against(busy, card, x, y) - 0.1 * (ink == last) + out_of(y)
        found += [(float(cost(x, y)[0, 0]), (x, y), ink) for x, y in cards.places(card, read(ink, low, high) < CONTRAST + spare, cost)]
    found.sort()
    return [p for i, p in enumerate(found) if not any(abs(p[1][0] - q[1][0]) < card.width and abs(p[1][1] - q[1][1]) < card.height for q in found[:i])][:3]


def readable(sc: planned.Scene) -> dict[str, list[int]]:
    """How high in a scene's image each of its lines would be read, in px from its top."""
    from lib import guides
    whole, script = guides.fitted(guides.find(sc.video, sc.sid)), planned.newest_script(sc.video)
    light, dark, _ = colours(whole)
    low, high, busy = seen([whole.reduce(2)])
    return {lid: [round(y) for _, (_, y), _ in spots(cards.make(script.lines[lid], light, light, unit="").image, low, high, busy, (light, dark), None, 0)] for lid in sc.lines}


def bright(im: Image.Image) -> np.ndarray:
    """How bright each point of a picture is, 0 to 1, as contrast is measured."""
    return 1.05 / contrasts(im, "#FFFFFF")[0] - 0.05


def read(ink: str, low, high):
    """The contrast of a colour, at its worst, on what goes from so dark to so bright."""
    own = float(bright(Image.new("RGB", (1, 1), ink))[0, 0])
    ratio = lambda a, b: (np.maximum(a, b) + 0.05) / (np.minimum(a, b) + 0.05)
    return np.where((low <= own) & (own <= high), 1.0, np.minimum(ratio(own, low), ratio(own, high)))


def against(busy: np.ndarray, card: Image.Image, x, y) -> np.ndarray:
    """What speaks against a place of a card: how much lies under it and close about it, and then how far it is from the middle."""
    total = np.pad(busy.cumsum(0).cumsum(1), ((1, 0), (1, 0)))
    x, y = np.atleast_1d(x), np.atleast_2d(y)

    def mean(by: int) -> np.ndarray:
        x0, x1, y0, y1 = (np.clip(v, 0, m).astype(int) // 2 for v, m in ((x - card.width / 2 - by, W), (x + card.width / 2 + by, W), (y - card.height / 2 - by, H), (y + card.height / 2 + by, H)))
        return (total[y1, x1] - total[y0, x1] - total[y1, x0] + total[y0, x0]) / ((x1 - x0) * (y1 - y0))
    return mean(0) + 0.5 * mean(80) + abs(x - W / 2) / 4000


def detail(im: Image.Image) -> np.ndarray:
    """How much changes about each point of a frame, 0 to 1."""
    a = cv2.GaussianBlur(np.asarray(im.convert("L"), np.float32), (0, 0), 2)
    return np.minimum(np.abs(cv2.Sobel(a, cv2.CV_32F, 0, 1, ksize=1)) / 2 + np.abs(cv2.Sobel(a, cv2.CV_32F, 1, 0, ksize=1)) / 2, 12) / 12


def crowd(plan: planned.Plan, a: int, b: int) -> np.ndarray:
    """Where the scene's things stand or pass between two frames."""
    out = Image.new("RGBA", (round(W * K), round(H * K)))
    for f in range(a, b + 1, FPS // 3):
        for e in plan.elements.values():
            if not e.piece.joint and not things.held(plan.scene.video, e.piece.of).place and (m := plan.matrix(e, f)):
                view.put(out, e.at(f)[0], (*(K * v for v in m),), 1, plan.bent(e, f))
    return np.asarray(out.getchannel("A").resize((W // 2, H // 2)), np.float32) / 255


def colours(im: Image.Image):
    """An image's lightest and darkest colour, each light and dark enough for text, and what gives its most vivid ones, made to stand out as one of
    these does."""
    px = np.asarray(im.reduce(8)).reshape(-1, 3).astype(float)
    bright = px[np.argsort(px.min(1) - px.max(1))[:len(px) // 50]]      # its most vivid fiftieth

    def few(px: np.ndarray, n: int) -> list[tuple]:
        small = Image.fromarray(np.uint8(px)[None]).quantize(n, Image.Quantize.MEDIANCUT)
        return [tuple(small.getpalette()[3 * i:3 * i + 3]) for _, i in small.getcolors()]
    held, strong = few(px, 24), few(bright, 6)
    lum = lambda c: 0.2126 * (c[0] / 255) ** 2.2 + 0.7152 * (c[1] / 255) ** 2.2 + 0.0722 * (c[2] / 255) ** 2.2
    mix = lambda c, to, t: tuple(v + (to - v) * t for v in c)
    light = next(c for t in np.arange(0, 1.01, 0.1) if lum(c := mix(max(held, key=lum), 255, t)) >= 0.8)
    dark = next(c for t in np.arange(0, 1.01, 0.1) if lum(c := mix(min(held, key=lum), 0, t)) <= 0.02)

    def vivid(ink: str) -> list[str]:
        up = ink == hexc(light)
        own = light if up else dark
        out = [mix(c, 255 if up else 0, t) for t in np.arange(0, 0.71, 0.05) for c in sorted(strong, key=lambda c: min(c) - max(c))]
        return [hexc(c) for c in out if sum(abs(a - b) for a, b in zip(c, own)) > 90]      # told from the rest of its line
    return hexc(light), hexc(dark), vivid
