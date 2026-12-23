#!/usr/bin/env python3
"""Run one command line of VectorCraft, AniCraft or FilmCraft (a script of steps, or a single command) and answer in a few
lines (WORKFLOW.md §3.2). The program's whole output goes to a results file, a proof file at the gate.

    python3 tools/craft_run.py [--show 2-9,14] <results file> -- <program> <its arguments>

    python3 tools/craft_run.py <video>/scenes/S03/scene-run.json -- anicraft-cli run --sample <video>/scenes/S03/scene.json

Prints `ok` with the number of results, then whole, one a line:
- the results --show names (the ids a script's first steps give), or the only result when there is one;
- a result that carries warnings, a note, skipped, missing or unpainted items, named in brackets.
FAIL (exit 1): the program failed, with its own message; or a step answered without an error but its output is not whole
(AniCraft's left_out, FilmCraft's offlineMedia, or a file not imported: errors).

Results are numbered as the program numbers its steps: AniCraft from 1, VectorCraft from 0 (as in "$N.id"), FilmCraft by
the line of the script. The program is looked for in ~/reels/tools/bin (REELS_ROOT), then in PATH. Standard library only.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from frame import in_repo  # noqa: E402
from mcp_call import flagged, parsed, partial  # noqa: E402
from tools_check import find  # noqa: E402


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


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--show", type=numbers, default=set(), help="steps whose results to print, e.g. 2-9,14")
    ap.add_argument("results", help="file for the program's whole output, in the video's folder")
    ap.add_argument("command", nargs=argparse.REMAINDER, help="-- program and its arguments")
    a = ap.parse_args()
    argv = a.command[1:] if a.command[:1] == ["--"] else a.command
    log = Path(a.results).expanduser()
    if not argv or in_repo(log):
        ap.error("give the program after --" if not argv else "the results file belongs in the video's folder")
    exe = find(argv[0], Path(os.environ.get("REELS_ROOT", "~/reels")).expanduser())
    if not exe:
        print(f"FAIL {argv[0]} not found (tools/install_tools.sh)", file=sys.stderr)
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
    print("\n".join(shown + [done.stderr.strip()]).strip())
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
