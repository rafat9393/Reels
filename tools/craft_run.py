#!/usr/bin/env python3
"""Run one command line of VectorCraft or FilmCraft (a script of steps, or a single command) and answer in a few lines
(WORKFLOW.md §3.2). The program's whole output goes to a results file, a proof file at the gate.

    python3 tools/craft_run.py [--show 2-9,14] <results file> -- <program> <its arguments>
    python3 tools/craft_run.py --params <program> <word> ...      # the commands whose id holds a word, with their parameters

    python3 tools/craft_run.py <video>/edit/reel-run.jsonl -- filmcraft-cli --save-as <video>/edit/reel.fcproj run <video>/edit/reel.jsonl
    python3 tools/craft_run.py --params anicraft-cli camera.set element.set_

Prints `ok` with the number of results, then whole, one a line:
- the results --show names (the ids a script's first steps give), or the only result when there is one;
- a result that carries warnings, a note, skipped, missing or unpainted items, named in brackets.
FAIL (exit 1): the program failed, with its own message and the refused command's parameters; or a step answered without an
error but its output is not whole (AniCraft's left_out, FilmCraft's offlineMedia, or a file not imported: errors); or, before
VectorCraft starts, every step of its script with a command it does not have, or a parameter that command does not take:
VectorCraft 0.26.0 ignores such a parameter of paint.setStroke and others, and says nothing.

Results are numbered as the program numbers its steps: VectorCraft from 0 (as in "$N.id"), FilmCraft by the line of the
script. Every run is written in the video's time.log, and a refused command in its learned.md (tools/record.py). The program
is looked for where tools/install_tools.sh put it, then in PATH. Standard library only.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import record  # noqa: E402
from frame import find  # noqa: E402
from mcp_call import flagged, parsed, partial  # noqa: E402


def results(text: str) -> list[tuple[int, str, object]]:
    """(number, command, result) of every step, from the three shapes the programs print."""
    lines = [parsed(line) for line in text.splitlines() if line.strip()]
    if lines and all(isinstance(e, dict) and ("line" in e or "step" in e) for e in lines):
        out = []
        for e in lines:
            if "line" in e:                          # FilmCraft: {"line", "id", "ok", "result" | "error"}
                out.append((e["line"], e.get("id", ""), e["result"] if e.get("ok") else {"error": e.get("error")}))
            elif e["step"] != "open":                # VectorCraft: {"step", "command", "result"}; the opened file is no step
                out.append((len(out), e.get("command", e["step"]), e.get("result")))
        return out
    whole = parsed(text)
    if isinstance(whole, list):                      # AniCraft's run: an array
        return [(i, "", r) for i, r in enumerate(whole, 1)]
    return [] if whole is None else [(1, "", whole)]   # one command


def numbers(spec: str) -> set[int]:
    out: set[int] = set()
    for part in filter(None, spec.split(",")):
        a, _, b = part.partition("-")
        out |= set(range(int(a), int(b or a) + 1))
    return out


def catalogue(exe: str) -> dict[str, str]:
    """Every command of a program with its parameters, as its own `commands` prints them."""
    flag = ["--json"] if "filmcraft" in exe else []
    listed = parsed(subprocess.run([exe, "commands", *flag], capture_output=True, text=True, encoding="utf-8").stdout)
    rows = listed if isinstance(listed, list) else next((v for v in (listed or {}).values() if isinstance(v, list)), [])
    return {c["id"]: c["params"] if isinstance(c.get("params"), str) else json.dumps(c.get("params"), ensure_ascii=False) for c in rows}


def parts(text: str, at: str) -> list[str]:
    """The text split at a character that stands outside brackets and quotes."""
    out, depth, quote, last = [], 0, "", 0
    for i, c in enumerate(text):
        if quote:
            quote = "" if c == quote else quote
        elif c in "\"`":
            quote = c
        elif c in "{[(":
            depth += 1
        elif c in "}])":
            depth -= 1
        elif c == at and not depth:
            out.append(text[last:i])
            last = i + 1
    return [*out, text[last:]]


def takes(listed: dict[str, str], command: str, deep: int = 0) -> set[str] | None:
    """The parameters of a VectorCraft command, read from its description as VectorCraft itself reads the ones it checks
    (crates/engine/src/cmd/params.rs): {name?|title?: ..., width?: pt, ...as another.command}. None: any."""
    text, keys = listed[command].strip(), set()
    if not text.startswith("{") or deep > 4:
        return None
    while text.startswith("{"):
        whole = parts(text.replace("}", "}\0"), "\0")[0].replace("\0", "")      # its first object, to the brace that closes it
        text = re.sub(r"^\s*(or |\| ?)(?=\{)", "", text[len(whole):])
        for entry in filter(None, map(str.strip, parts(whole[1:-1], ","))):
            if entry.startswith("…"):      # the parameters of the commands it names
                named = [w for w in (x.strip(".,;:()`'") for x in re.findall(r"\b(?:as|of) (\S+)", entry)) if w in listed]
                more = [takes(listed, w, deep + 1) for w in named]
                if not more or None in more:
                    return None
                keys.update(*more)
                continue
            noted = False      # a?|b?: note names two, and in a?: x|y the y is a value
            for one in parts(entry, "|"):
                m = re.match(r"\s*([A-Za-z_]\w*)\s*(\??)\s*(.?)", one)
                if m and (not noted or m.group(2) or m.group(3) == ":"):
                    keys.add(m.group(1))
                noted = noted or bool(re.search("[:=(]", one))
    return keys


def ignored(exe: str, script: Path) -> list[tuple[int, str, object, str]]:
    """(number, command, parameters, what is wrong) of the steps VectorCraft would not carry out as they are written."""
    listed, out = catalogue(exe), []
    for n, x in enumerate(parsed(ln) for ln in script.read_text(encoding="utf-8").splitlines() if ln.strip()):
        command, params = x.get("command") or x.get("id"), x.get("params") or {}
        if command not in listed:
            out.append((n, command, params, "VectorCraft has no such command"))
        elif (known := takes(listed, command)) is not None and (unknown := sorted(set(params) - known)):
            out.append((n, command, params, f"it takes no {', '.join(unknown)}, only {', '.join(sorted(known)) or 'nothing'}"))
    return out


def refused(message: str, argv: list[str]) -> tuple[str, object]:
    """The command a failed script stopped at and its parameters, from the program's message and the script itself."""
    m = re.search(r"(?:step|line) (\d+)[ :(]+(\w+\.[\w.]+)", message)
    if not m:
        return "", {}
    for a in argv:
        f = Path(a)
        if f.suffix == ".jsonl" and f.is_file():
            steps = [parsed(ln) for ln in f.read_text(encoding="utf-8").splitlines() if ln.strip()]
            hits = [x for x in steps if isinstance(x, dict) and m.group(2) in (x.get("command"), x.get("id"))]
            n = int(m.group(1))
            at = next((steps[i] for i in (n, n - 1) if 0 <= i < len(steps) and steps[i] in hits), hits[0] if hits else {})
            return m.group(2), at.get("params", {})
    return m.group(2), {}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--show", type=numbers, default=set(), help="steps whose results to print, e.g. 2-9,14")
    ap.add_argument("--params", nargs="+", metavar=("PROGRAM", "WORD"), help="print the commands whose id holds a word")
    ap.add_argument("results", nargs="?", help="file for the program's whole output, in the video's folder")
    ap.add_argument("command", nargs=argparse.REMAINDER, help="-- program and its arguments")
    a = ap.parse_args()
    if a.params:
        exe = find(a.params[0])
        if not exe:
            sys.exit(f"FAIL {a.params[0]} not found (tools/install_tools.sh)")
        hits = {k: v for k, v in catalogue(exe).items() if any(w.lower() in k.lower() for w in a.params[1:])}
        print("\n".join(f"{k} {v}" for k, v in hits.items()) or "no command holds these words")
        return 0 if hits else 1
    argv = a.command[1:] if a.command[:1] == ["--"] else a.command
    log = Path(a.results or "").expanduser()
    if not argv:
        ap.error("give the results file, then the program after --")
    exe = find(argv[0])
    if not exe:
        print(f"FAIL {argv[0]} not found (tools/install_tools.sh)", file=sys.stderr)
        return 1
    began, video = time.time(), record.video_root(log)
    program, where = Path(exe).name.removesuffix("-cli"), log.stem.removesuffix("-run")
    script = next((Path(x) for x in argv if x.endswith(".jsonl") and Path(x).is_file()), None)
    wrong = ignored(exe, script) if script and program == "vectorcraft" else []
    if wrong:
        print(f"FAIL {len(wrong)} steps to correct; VectorCraft was not started")
        for n, command, params, why in wrong:
            print(f"step {n}: {command} {json.dumps(params, ensure_ascii=False)}: {why}")
            record.failed(video, program, command, params, why, where)
        record.log_time(video, f"craft_run.py {where}: the script", began, False)
        return 1
    done = subprocess.run([exe, *argv[1:]], capture_output=True, text=True, encoding="utf-8", errors="replace")
    log.parent.mkdir(parents=True, exist_ok=True)
    log.write_text(done.stdout, encoding="utf-8")

    rows, bad, shown = results(done.stdout), done.returncode != 0, []
    for n, command, r in rows:
        gaps = partial({"structuredContent": r}, "")
        if isinstance(r, dict):
            gaps += [str(e) for e in r.get("errors") or []] + ([str(r["error"])] if r.get("error") else [])
        flags = flagged({"structured": r})
        bad = bad or bool(gaps)
        if gaps or flags or n in a.show or len(rows) == 1:
            head = ("FAIL " if gaps else "") + f"#{n}" + (f" {command}" if command else "") + (f" ({', '.join(flags)})" if flags else "")
            shown.append(f"{head}: " + ("; ".join(gaps) if gaps else json.dumps(r, ensure_ascii=False, separators=(",", ":"))))
    print(("FAIL" if bad else "ok") + f" {len(rows)} results -> {log}" + (f" (exit {done.returncode})" if done.returncode else ""))
    message = done.stderr.strip() or next((str(r["error"]) for *_, r in rows if isinstance(r, dict) and r.get("error")), "")
    if done.returncode:
        command, params = refused(message, argv)
        if not command:      # FilmCraft names the refused line in its output, not in its message
            line, command = next(((n, c) for n, c, r in rows if isinstance(r, dict) and r.get("error")), (0, ""))
            params = refused(f"line {line}: {command}", argv)[1] if command else {}
        if command:
            shown.append(f"{command} takes {catalogue(exe).get(command, 'nothing: there is no such command')}")
            record.failed(video, program, command, params, message, where)
    elif not bad:
        steps = [parsed(ln) for ln in script.read_text(encoding="utf-8").splitlines() if ln.strip()] if script else []
        record.passed(video, program, where, [(x.get("command") or x.get("id"), x.get("params", {})) for x in steps if isinstance(x, dict)])
    record.log_time(video, f"craft_run.py {where}: {program} {' '.join(x for x in argv[1:3] if not x.startswith(('-', '/')))}".rstrip(), began, not bad)
    print("\n".join([*shown, done.stderr.strip()]).strip())
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
