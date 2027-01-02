#!/usr/bin/env python3
"""What an executor's run took, request by request, out of the streams that its service sends ("data: {...}" lines, a file for each part of a run).

  python3 lab/log.py <folder or stream> …             # a line for each request
  python3 lab/log.py <folder or stream> … --table     # for each stream: its requests, what they carry, and what they were for

Every request sends all that came before it again, so what one adds, its words and what its calls answer, is paid for as many times as there
are requests after it: that is its cost, and with what a stream begins with, paid for in each of its requests, they make the whole. A request is what its calls do: our tools run; a file of the reel written; a picture looked at; Python of its own; the tools' code
read; looking around in folders and files; an answer alone. The last four of these but the answer do not serve the reel."""
from __future__ import annotations

import argparse
import json
import re
from dataclasses import dataclass, field
from pathlib import Path

KINDS = ("tools", "written", "pictures", "own Python", "tools' code", "looking around", "answer")
ASIDE = ("own Python", "tools' code", "looking around")      # what does not serve the reel
TOOL = r"python3?\s+\S*?tools/(?:repo/tools/)?(\w+)\.py|install_tools\.sh"


@dataclass
class Step:
    """One step of a stream: a call, its result, a thought or an answer."""
    kind: str = ""
    name: str = ""
    text: str = ""
    usage: dict = field(default_factory=dict)


@dataclass
class Request:
    """What the model was sent once, and what it did then."""
    stream: str
    at: int
    usage: dict
    steps: list[Step]
    adds: int = 0
    cost: int = 0

    @property
    def tokens(self) -> int:
        return self.usage["total_input_tokens"]

    @property
    def images(self) -> int:
        return sum(m["tokens"] for m in self.usage.get("input_tokens_by_modality", []) if m["modality"] == "image")

    @property
    def calls(self) -> list[tuple[str, str]]:
        """Its calls, each as its name and what it was given."""
        out = []
        for s in self.steps:
            if s.kind.endswith("_call"):
                given = parsed(s.text)
                out.append((s.name or "bash", given.get("code") or given.get("CommandLine") or " ".join(str(given.get(k, "")) for k in ("TargetFile", "AbsolutePath", "DirectoryPath") if k in given) or s.text))
        return out

    @property
    def kind(self) -> str:
        found = {kind_of(*c) for c in self.calls} or {"answer"}
        return next(k for k in KINDS if k in found)


def parsed(text: str) -> dict:
    try:
        return json.loads(text)
    except ValueError:
        return {}


def kind_of(name: str, given: str) -> str:
    """What one call is for."""
    if re.search(r"\.(png|jpe?g|mp4)$", given) and name != "bash":
        return "pictures"
    if re.search(r"write|replace|edit", name):
        return "written"
    if name == "bash" and re.search(TOOL, re.sub(r"<<\s*'?(\w+)'?.*?^\1$", "", given, flags=re.S | re.M)) and not re.match(r"\s*(?:unset \w+;\s*)?(?:cat|sed|grep|head|wc)\b", given):
        return "tools"
    if re.search(r"write_text|json\.dump\(|\bopen\([^)]*['\"]w|>\s*\S+\.(?:md|jsonl|json)\b", given):
        return "written"
    if re.search(r"python3?\S*\s+(?:-c|-\s|-$|<<)|VPY=", given):
        return "own Python"
    if re.search(r"tools/(?:repo/tools/)?[\w/]*\.(?:py|sh)|def \w+|class \w+", given):
        return "tools' code"
    return "looking around"


def steps(file: Path) -> list[Step]:
    out: dict[int, Step] = {}
    for line in file.read_text(encoding="utf-8", errors="replace").splitlines():
        if not line.startswith("data: {"):
            continue
        d = parsed(line[6:])
        if (at := d.get("index")) is None:
            continue
        s, what = out.setdefault(at, Step()), d["event_type"]
        if what == "step.start":
            s.kind, s.name = d["step"].get("type", ""), d["step"].get("name") or ""
        if what in ("step.start", "step.delta"):
            held = d.get("step") or d.get("delta") or {}
            given = held.get("arguments") or held.get("partial_arguments") or held.get("result") or held.get("content") or held.get("text") or ""
            s.text += given if isinstance(given, str) else json.dumps(given, ensure_ascii=False) if given else ""
        elif what == "step.stop":
            s.usage = d.get("step_usage") or {}
    return [out[i] for i in sorted(out)]


def requests(file: Path) -> list[Request]:
    """A request's own steps are those from the one that carries its usage to the next such one."""
    out: list[Request] = []
    for at, s in enumerate(steps(file)):
        if s.usage.get("total_input_tokens"):
            out.append(Request(file.stem.removeprefix("stream-"), at, s.usage, []))
        if out:
            out[-1].steps.append(s)
    for k, (r, after) in enumerate(zip(out, out[1:]), 1):
        r.adds = after.tokens - r.tokens
        r.cost = r.adds * (len(out) - k)
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("streams", nargs="+", type=Path)
    ap.add_argument("--table", action="store_true")
    a = ap.parse_args()
    files = [f for p in a.streams for f in (sorted(p.glob("stream-*.log")) if p.is_dir() else [p])]
    runs = {f.stem.removeprefix("stream-"): requests(f) for f in files}
    told = {name: [r.tokens for r in run] for name, run in runs.items()}
    for name, had in told.items():      # a stream that broke off and was sent again from its start
        if again := [n for n, of in told.items() if len(of) > len(had) and of[:len(had)] == had]:
            print(f"{name} is how {again[0]} begins: counted once")
            runs.pop(name)
    if not a.table:
        for run in runs.values():
            for n, r in enumerate(run, 1):
                print(f"{r.stream:>4} {n:3} {r.tokens / 1e3:7.1f}K, adds {r.adds / 1e3:5.1f}K, which cost {r.cost / 1e3:5.0f}K  pictures {r.images / 1e3:5.1f}K  cached {r.usage.get('total_cached_tokens', 0) / 1e3:5.1f}K  {r.kind:14} "
                      + " | ".join(re.sub(r"\s+", " ", f"{n_}: {g}")[:110] for n_, g in r.calls[:4]))
        return
    whole = [r for run in runs.values() for r in run]
    print("| stream | requests | input | of it pictures | cached | begins at | ends at | out |\n|---|---|---|---|---|---|---|---|")
    line = lambda name, run: (f"| {name} | {len(run)} | {sum(r.tokens for r in run) / 1e6:.2f}M | {sum(r.images for r in run) / 1e6:.2f}M | {sum(r.usage.get('total_cached_tokens', 0) for r in run) / 1e6:.2f}M | "
                              f"{run[0].tokens / 1e3:.1f}K | {run[-1].tokens / 1e3:.1f}K | {sum(r.usage.get('total_output_tokens', 0) + r.usage.get('total_thought_tokens', 0) for r in run) / 1e3:.1f}K |")
    print("\n".join(line(name, run) for name, run in runs.items() if run))
    print(line("all", whole))
    print("\n| what for | " + " | ".join(runs) + " | all | input | what they add cost |\n|---|" + "---|" * (len(runs) + 3))
    for kind in KINDS:
        print(f"| {kind} | " + " | ".join(str(sum(r.kind == kind for r in run)) for run in runs.values()) + f" | {sum(r.kind == kind for r in whole)} | {sum(r.tokens for r in whole if r.kind == kind) / 1e6:.2f}M | {sum(r.cost for r in whole if r.kind == kind) / 1e6:.2f}M |")
    print("| begins with | " + " | ".join(f"{run[0].tokens / 1e3:.0f}K" for run in runs.values()) + f" | | | {sum(run[0].tokens * len(run) for run in runs.values()) / 1e6:.2f}M |")
    aside = [r for r in whole if r.kind in ASIDE]
    print(f"\nnot for the reel: {len(aside)} of {len(whole)} requests, {sum(r.tokens for r in aside) / 1e6:.2f}M of {sum(r.tokens for r in whole) / 1e6:.2f}M")


if __name__ == "__main__":
    main()
