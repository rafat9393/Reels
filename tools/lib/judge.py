"""An eye other than the executor's, for what no number says: whether what «الحركة» says of a scene is seen to happen in it, and whether a large fault
is seen in it. Gemini Decision is asked, once a scene passes the tools' own checks, and answers each question with how sure it is of yes. What it
does not see stops the scene; nothing that it sees approves one.

The scenes are sent to Google's service, with the key in GEMINI_API_KEY. The key is read when it is asked, and is in no file and no message.
judged.json in the video's folder keeps the answers, so that a scene is asked about again only once it is another."""
from __future__ import annotations

import base64
import contextlib
import fcntl
import functools
import http.client
import itertools
import json
import os
import tempfile
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from lib import record
from lib.script import Act

KEY = "GEMINI_API_KEY"
SERVICE, MODEL = "https://generativelanguage.googleapis.com/v1beta/decisions", "gemini-decision-2"
SURE = 0.6             # of yes: with the two looks, right in 56 of 63 answers known of 13 scenes; no limit parts them all (project/STATUS.md)
A_MINUTE = 40_000      # tokens: a free key has 50,000
WAITS = (0, 5, 20, 65)      # s before each try: a minute's tokens are free again after the last
WAIT = 120             # s for an answer
CLOSER = 4             # frames of a clip's second in the second look; the first has one
VERSIONS = 3           # of a scene in a row, each unlike the others to the eye, that one question stops: then it holds the scene no more
BLOCKED = ("safety", "prohibited_content", "blocklist", "image_safety", "content_blocked")
SHOWN = "مشهد من فيديو عمودي مرسوم. النص المكتوب على الشاشة ليس من المشهد."
HAPPENS = "هل نرى هذا يحدث في المشهد: {}؟"
MEANT = {"true_description": "يحدث أمام العين، ويفعله ما هو مذكور نفسه.", "false_description": "لا يحدث، أو لا يكاد يُرى منه شيء، أو يفعله شيء آخر."}
# large faults, that no plan asks for: what is asked, what is no such fault, and how it is said of a scene
FAULTS = {
    "air": ("هل في المشهد شخص أو شيء واقف أو موضوع في الهواء، لا شيء تحته يحمله؟", "كل شيء على ما يحمله، أو يطير أو يسقط أو يسبح أو يُعلَّق لأن ذلك شأنه."),
    "left": ("هل في آخر المشهد قطعة انفصلت عن شيء، وبقيت معلقة في الهواء ولم تسقط؟", "لم ينفصل شيء، أو سقط ما انفصل، أو ما زال يسقط."),
    "limb": ("هل في المشهد يد أو ذراع أو ساق أو رأس بلا جسد؟", "كل عضو متصل بجسده، أو يدخل من حافة الصورة أو يختفي باقيه خلف شيء."),
    "cut": ("هل في المشهد شيء أو شخص ينقصه جزء كبير منه، كأنه مقطوع أو مثقوب؟", "كل شيء كامل، أو تقصه حافة الصورة، أو يقف أمامه غيره، أو هو مكسور لأن المشهد عن ذلك."),
}
NO_KEY = f"no {KEY} in the environment, which Rafat puts there: Gemini Decision looks at every scene with it, and without it the stage is not handed over"
SPENT: list[tuple[float, int]] = []      # when each request was made, and its tokens


class NoAnswer(Exception):
    """Why the service gave none."""


class Unfit(NoAnswer):
    """It does not take what it is asked, or how: asking again changes nothing."""


class Blocked(Exception):
    """It will not look at this scene."""


@dataclass
class Look:
    """A scene as it is shown: what is asked of it, and how it is sent."""
    sid: str
    acts: list[Act]
    of: str                                   # all that it is made from, as it is now
    version: str                              # how it stands and moves, in steps that are seen (lib/motion.py, laid)
    blocks: Callable[[bool], list[dict]]      # the input, in the first look or the closer one


# ---------- asking ----------

def questions(acts: list[Act]) -> dict[str, dict]:
    """What is asked of a scene, each by its key: every row of its «الحركة», in the plan's own words, and the faults."""
    ask = lambda said, yes_no: {"type": "noul", "instructions": said, "criteria": yes_no}
    return {**{f"{line}-{i}": ask(HAPPENS.format(said.strip(" .؟")), MEANT) for i, (line, said) in enumerate(dict.fromkeys((a.line, a.said) for a in acts), 1)},
            **{name: ask(said, {"true_description": "نعم، ويُرى ذلك بوضوح.", "false_description": no}) for name, (said, no) in FAULTS.items()}}


def block(kind: str, data: bytes, mime: str, **more) -> dict:
    return {"type": kind, "data": base64.b64encode(data).decode(), "mime_type": mime, "resolution": "high", **more}


def clip(data: bytes, closer: bool) -> list[dict]:
    return [block("video", data, "video/mp4", **({"processing": {"type": "static", "fps": CLOSER}} if closer else {}))]


def pictures(frames: list[bytes], closer: bool) -> list[dict]:
    size = {"resolution": "ultra_high"} if closer else {}
    return [{"type": "text", "text": "صور منه بترتيبها، من أوله إلى آخره."}, *(block("image", x, "image/jpeg") | size for x in frames)]


def answered(blocks: list[dict], asked: dict[str, dict]) -> dict[str, float]:
    """How sure the service is of yes to each question."""
    body = json.dumps({"model": MODEL, "input": [{"type": "text", "text": SHOWN}, *blocks], "questions": asked}).encode()
    request = urllib.request.Request(SERVICE, body, {"Content-Type": "application/json", "x-goog-api-key": key(), "User-Agent": "scene-tools/1.0"})
    why, lately = "", lambda: [n for t, n in SPENT if time.time() - t < 60]
    for wait in WAITS:
        time.sleep(wait)
        while (spent := lately()) and sum(spent) + max(n for _, n in SPENT) > A_MINUTE:
            time.sleep(1)
        try:
            with urllib.request.urlopen(request, timeout=WAIT) as answer:
                said = json.load(answer)
            SPENT.append((time.time(), said.get("usage", {}).get("total_input_tokens", 0)))
            return {q: float(said["answers"][q]["noul"]) for q in asked}
        except urllib.error.HTTPError as e:
            try:
                error = json.loads(e.read())["error"]
                code, text = str(error.get("code", "")), str(error.get("message", "")).replace(key(), "***")[:200]
            except (OSError, http.client.HTTPException, ValueError, KeyError, TypeError, AttributeError):
                code = text = ""
            why = f"HTTP {e.code} {text}".strip()
            if code in BLOCKED:
                raise Blocked from None
            if e.code in (401, 403) or "api key" in text.lower():
                raise NoAnswer(f"the key in {KEY} is not taken, {why}") from None
            if e.code < 500 and e.code != 429:
                raise Unfit(why) from None
        except (OSError, http.client.HTTPException, ValueError, KeyError, TypeError) as e:
            reason = e.reason if type(e) is urllib.error.URLError else e
            why = f"{type(reason).__name__} {getattr(reason, 'errno', None) or ''}".strip()
    raise NoAnswer(why)


def key() -> str:
    return os.environ.get(KEY, "").strip()


def stopped(q: str, sure: list[float]) -> bool:
    """Whether every look at a scene says no to what should happen in it, or yes to a fault."""
    return all((p >= SURE) == (q in FAULTS) for p in sure)


def judged(blocks: Callable[[bool], list[dict]], asked: dict[str, dict]) -> dict[str, list[float]]:
    """A scene's answers; what the first look would stop is looked at again, closer."""
    out = {q: [p] for q, p in answered(blocks(False), asked).items()}
    if again := {q: asked[q] for q, sure in out.items() if stopped(q, sure)}:
        with contextlib.suppress(Unfit, Blocked):
            for q, p in answered(blocks(True), again).items():
                out[q].append(p)
    return out


# ---------- what is kept of it ----------

def book(video: Path, sid: str = "", mine: list[dict] | None = None) -> dict[str, list[dict]]:
    """judged.json: what each scene was answered, in order, the last as it is now; with a scene, its answers are written first. Several
    commands may write at once."""
    file = video / "judged.json"
    if not sid and not file.is_file():
        return {}
    with open(file, "a+", encoding="utf-8") as fh:
        fcntl.flock(fh, fcntl.LOCK_EX)
        fh.seek(0)
        whole = json.loads(fh.read() or "{}")
        if sid:
            whole[sid] = mine
            fh.seek(0)
            fh.truncate()
            fh.write(json.dumps(whole, ensure_ascii=False, indent=1))
    return whole


def held(mine: list[dict], now: dict) -> dict[str, list[float]]:
    """The questions that stop a scene as it is now: not one that has stopped enough versions of it in a row."""
    worn = lambda said: len({x["version"] for x in itertools.takewhile(lambda x: said in x["stops"].values(), reversed(mine))}) >= VERSIONS
    return {q: now["answers"][q] for q, said in now["stops"].items() if not worn(said)}


def stops(video: Path, looks: list[Look]) -> list[str]:
    """What stops these scenes, each with its question and the answer to it. Nothing where the service will not look at one."""
    whole, out = book(video), []
    for look in looks:
        mine, asked = whole.get(look.sid, []), questions(look.acts)
        of = record.short(look.of + json.dumps(asked, ensure_ascii=False))
        if not (now := next((x for x in mine if x["of"] == of), None)):
            if not key():
                return [*out, NO_KEY]
            began, failed = time.time(), ""
            try:
                answers = judged(look.blocks, asked)
            except Blocked:
                answers = {}
            except NoAnswer as e:
                failed = f": no answer, {e}"
                return [*out, f"{look.sid}: Gemini Decision gave no answer, {e}: the same command asks about it again, and about those after it"]
            finally:
                record.log_time(video, f"Gemini Decision {look.sid}{failed}", began, not failed)
            now = {"of": of, "version": record.short(look.version), "answers": answers, "stops": {q: asked[q]["instructions"] for q, sure in answers.items() if stopped(q, sure)}}
            mine.append(now)
        mine.append(mine.pop(mine.index(now)))
        book(video, look.sid, mine)
        out += [f"{look.sid}: «{now['stops'][q]}» Gemini Decision says {'yes' if q in FAULTS else 'no'} ({' and '.join(f'{p:.2f}' for p in sure)} of yes)" for q, sure in held(mine, now).items()]
    return out


def unsettled(video: Path, sids: list[str]) -> dict[str, list[str] | None]:
    """The scenes that went on without its yes: the questions that stopped one until they held it no more, or None where it would not look."""
    whole, out = book(video), {}
    for sid in sids:
        if mine := whole.get(sid):
            now = mine[-1]
            if not now["answers"]:
                out[sid] = None
            elif worn := [said for q, said in now["stops"].items() if q not in held(mine, now)]:
                out[sid] = worn
    return out


# ---------- the scenes as they are shown ----------

def moving(video: Path, scenes: list, acts: Callable[[str], list[Act]]) -> list[str]:
    """What stops these scenes, each as the clip of its full-size frames, without the voice: it would say what should be seen."""
    from lib import media, motion, stage

    def look(sc) -> Look:
        made: list[bytes] = []

        def blocks(closer: bool) -> list[dict]:
            if not made:
                with tempfile.TemporaryDirectory() as tmp:
                    media.preview(sc.drawn(), file := Path(tmp) / "scene.mp4")
                    made.append(file.read_bytes())
            return clip(made[0], closer)
        return Look(sc.sid, acts(sc.sid), *motion.laid(stage.Plan(sc)), blocks)
    return stops(video, [look(sc) for sc in scenes])


def still(video: Path, shown: dict[str, tuple[tuple[str, str], list[bytes]]]) -> list[str]:
    """What stops these scenes before they move, each by what it is (lib/motion.py, laid) and frames of it: the faults alone are asked."""
    return stops(video, [Look(sid, [], *said, functools.partial(pictures, frames)) for sid, (said, frames) in shown.items()])
