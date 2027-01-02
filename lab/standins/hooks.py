"""What every process of the lab's Python starts with (run.py puts it in that Python's .pth): the two services that the tools ask over the
network answer from here, nothing else on the network is reached, and the packages that the lab has are taken for the pinned ones."""
from __future__ import annotations

import importlib.abc
import importlib.util
import io
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
LOG, CUT = os.environ.get("LAB_LOG"), os.environ.get("LAB_CUT", "")      # CUT: a service that does not answer


def noted(**said) -> None:
    """A line in the log of what the stand-ins were asked, for the command that is run now."""
    if LOG:
        with open(LOG, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(said, ensure_ascii=False) + "\n")


class After(importlib.abc.MetaPathFinder):
    """Changes a module once it is imported."""

    def __init__(self, **do):
        self.do = {name.replace("__", "."): what for name, what in do.items()}

    def find_spec(self, name, path, target=None):
        if name not in self.do:
            return None
        do = self.do.pop(name)
        if spec := importlib.util.find_spec(name):
            run = spec.loader.exec_module

            def exec_module(module):
                run(module)
                do(module)
            spec.loader.exec_module = exec_module
        return spec


class Answer(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()


def judged(body: dict) -> dict:
    """Gemini Decision: yes to what a plan asks for, no to a fault, but for what LAB_JUDGE says, {"air": 0.9}."""
    said = json.loads(os.environ.get("LAB_JUDGE", "{}"))
    noted(program="Gemini Decision", questions=len(body["questions"]), bytes=len(json.dumps(body)), kinds=[b["type"] for b in body["input"]])
    return {"answers": {q: {"noul": said.get(q, 0.9 if "-" in q else 0.1)} for q in body["questions"]}, "usage": {"total_input_tokens": 1}}


def found(body: dict) -> dict:
    """SAM 3: the outlines that the made-up video knows of its own parts, or those of the file that LAB_OUTLINES names, as real.py has them."""
    if file := os.environ.get("LAB_OUTLINES"):
        of = json.loads(Path(file).read_text(encoding="utf-8")).get(body["id"], {})
    else:
        sys.path.insert(0, str(HERE.parent))
        import video
        of = {word: [[0.9, lines]] for word, lines in video.outlines().get(body["id"], {}).items()}
    noted(program="SAM 3", words=len(body["prompts"]))
    return {"prompt_results": [{"echo": {"text": p["text"]}, "predictions": [{"confidence": sure, "masks": lines} for sure, lines in of.get(p["text"], [])]} for p in body["prompts"]]}


def services(module) -> None:
    def urlopen(request, *_, **__):
        url = request if isinstance(request, str) else request.full_url
        for part, answer in (("/decisions", judged), ("/sam3/", found)):
            if CUT and CUT in url:
                raise TimeoutError("the network is cut")
            if part in url:
                return Answer(json.dumps(answer(json.loads(request.data))).encode())
        raise OSError(f"the lab reaches no network: {url}")
    module.urlopen = urlopen


def versions(module) -> None:
    module.re = type("re", (), {"M": 0, "findall": staticmethod(lambda *_, **__: [])})


if importlib.util.find_spec("cairosvg") is None:
    sys.path.append(str(HERE / "no-cairosvg"))
sys.meta_path.insert(0, After(urllib__request=services, tools_check=versions, **({"lib__service": lambda module: setattr(module, "WAITS", (0, 0))} if CUT else {})))
