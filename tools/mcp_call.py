#!/usr/bin/env python3
"""A Craft program's MCP server for an executor that cannot attach one: a session on what a script built, to try a value before it is
written in the script (stages 04 and 06 to 08). One session a program stays open between calls.

  python3 tools/mcp_call.py start <video> vectorcraft N03     # on vectors/N03/edit/N03.vectorcraft
  python3 tools/mcp_call.py start <video> anicraft S03        # on scenes/S03/scene.anicraft
  python3 tools/mcp_call.py start <video> filmcraft           # on edit/reel.fcproj
  python3 tools/mcp_call.py tools anicraft                    # its tools, with what each takes
  python3 tools/mcp_call.py call  anicraft anicraft_run '{"command": "camera.set", "params": {"frame": 30, "zoom": 140}}'
  python3 tools/mcp_call.py call  anicraft anicraft_render '{"frame": 30}'
  python3 tools/mcp_call.py stop  anicraft

The session works on its own copy: start again after every build, which closes the one before. Pictures go to renders/ beside the
document. Every call is a line of <program>-calls.jsonl there (call #12 is line 12), and one that the program refuses is
written in learned.md, with what the same command passes with next.
An answer is printed whole. FAIL (exit 1): the program refused the call, its command does not take a parameter as written, or its
picture or file is not whole.
"""
from __future__ import annotations

import argparse
import json
import socket
import socketserver
import subprocess
import sys
import threading
import time
from pathlib import Path

from lib import paths, record

PROGRAMS = ("vectorcraft", "anicraft", "filmcraft")


def places(name: str) -> tuple[Path, Path]:
    """A session's socket, and what it runs on."""
    folder = paths.root().resolve() / "tmp" / "mcp"
    return folder / f"{name}.sock", folder / f"{name}.json"


def document(video: Path, name: str, what: str | None) -> Path:
    if name != "filmcraft" and not what:
        raise paths.Fail(f"{name} opens one {'drawing: N03' if name == 'vectorcraft' else 'scene: S03'}")
    file = {"vectorcraft": video / "vectors" / f"{what}" / "edit" / f"{what}.vectorcraft", "anicraft": video / "scenes" / f"{what}" / "scene.anicraft",
            "filmcraft": video / "edit" / "reel.fcproj"}[name]
    if not file.is_file():
        raise paths.Fail(f"no {file}: build it first")
    return file


# ---------- the session, in the background ----------

def opened(name: str, file: Path):
    """The program's server on a document. VectorCraft and AniCraft read inside the video and write in renders/ alone."""
    from lib.mcp import Session
    renders, video = file.parent / "renders", paths.video(file)
    renders.mkdir(exist_ok=True)
    roots = ["--automation-read-root", str(video), "--automation-write-root", str(renders)]
    options = {"vectorcraft": ["--headless", *roots], "anicraft": [*roots, str(file)], "filmcraft": []}[name]
    session = Session([paths.program(name), "mcp", *options], 600, renders / f"{name}.err")
    if name != "anicraft":
        got = session.call("command_run", {"id": "file.open", "params": {"path": str(file)}})
        if got["isError"]:
            raise paths.Fail(f"{name} did not open {file}: {got['text']}")
    return session


def serve(name: str, file: Path) -> int:
    session, (sock, meta), log = opened(name, file), places(name), file.with_name(f"{name}-calls.jsonl")
    video, where = paths.video(file), f"{file.parent.parent.name if name == 'vectorcraft' else file.parent.name} (MCP)"

    def answer(asked: dict) -> dict:
        from lib import craft
        if "tool" not in asked:
            return {"value": session.request("tools/list", {}).get("tools", [])}
        n = len(log.read_text(encoding="utf-8").splitlines()) + 1 if log.is_file() else 1
        did, params = asked["arguments"].get("command") or asked["arguments"].get("id"), asked["arguments"].get("params") or {}
        wrong = craft.unfit(name, did, params) if isinstance(did, str) else ""
        got = {"isError": True, "text": wrong, "value": None, "images": [], "partial": []} if wrong else \
            session.call(asked["tool"], asked["arguments"], file.parent / "renders", f"call{n:03d}")
        with log.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps({"n": n, "time": time.strftime("%Y-%m-%d %H:%M:%S"), **asked, **got}, ensure_ascii=False) + "\n")
        # a tool that runs a command is written down by that command
        if got["isError"]:
            record.failed(video, craft.NAMES[name], did or asked["tool"], params if did else asked["arguments"], got["text"], where)
        else:
            record.passed(video, craft.NAMES[name], where, [(did or asked["tool"], params if did else asked["arguments"])], whole=False)
        return {"n": n, **got}

    class Handler(socketserver.StreamRequestHandler):
        def handle(self):
            asked = json.loads(self.rfile.readline() or b"{}")
            try:
                said = threading.Thread(target=server.shutdown, daemon=True).start() or {} if asked.get("stop") else answer(asked)
            except paths.Fail as e:
                said = {"error": str(e)}
            self.wfile.write((json.dumps(said, ensure_ascii=False) + "\n").encode("utf-8"))
    sock.unlink(missing_ok=True)
    server = socketserver.UnixStreamServer(str(sock), Handler)
    meta.write_text(json.dumps({"on": str(file), "log": str(log)}), encoding="utf-8")
    try:
        server.serve_forever()
    finally:
        session.close()
        sock.unlink(missing_ok=True)
        meta.unlink(missing_ok=True)
    return 0


# ---------- the commands ----------

def ask(name: str, asked: dict) -> dict:
    sock, _ = places(name)
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
            s.connect(str(sock))
            s.sendall((json.dumps(asked, ensure_ascii=False) + "\n").encode("utf-8"))
            said = json.loads(s.makefile(encoding="utf-8").readline() or '{"error": "the session ended"}')
    except OSError:
        raise paths.Fail(f"no {name} session: python3 tools/mcp_call.py start <video> {name} …") from None
    if "error" in said:
        raise paths.Fail(said["error"])
    return said


def stop(name: str) -> None:
    sock, meta = places(name)
    try:
        ask(name, {"stop": True})
    except paths.Fail:      # nothing answers there
        sock.unlink(missing_ok=True)
        meta.unlink(missing_ok=True)
    for _ in range(100):
        if not sock.exists() and not meta.exists():
            return
        time.sleep(0.1)


def start(a) -> int:
    file, (sock, meta) = document(paths.video(a.video), a.program, a.what), places(a.program)
    sock.parent.mkdir(parents=True, exist_ok=True)
    stop(a.program)
    said = sock.with_suffix(".log")
    with said.open("wb") as fh:
        behind = subprocess.Popen([sys.executable, str(Path(__file__).resolve()), "_serve", a.program, str(file)], stdin=subprocess.DEVNULL, stdout=fh, stderr=fh,
                                  start_new_session=True)
    while behind.poll() is None and not meta.exists():
        time.sleep(0.05)
    if behind.poll() is not None:
        raise paths.Fail(said.read_text(encoding="utf-8", errors="replace").strip().removeprefix("FAIL ") or "the session did not start")
    print(f"ok {a.program} on {file}; calls in {file.with_name(f'{a.program}-calls.jsonl')}")
    return 0


def call(a) -> int:
    from lib.mcp import flagged
    try:
        given = json.loads(a.arguments)
    except json.JSONDecodeError as e:
        raise paths.Fail(f"the arguments are not JSON: {e}") from None
    if not isinstance(given, dict):
        raise paths.Fail('the arguments are one JSON object: {"key": "value"}')
    got = ask(a.program, {"tool": a.tool, "arguments": given})
    failed, notes = got["isError"] or got["partial"], flagged(got["value"])
    print(f"{'FAIL' if failed else 'ok'} #{got['n']} {a.tool}" + (f" ({', '.join(notes)})" if notes else "") + "".join(f"\nFAIL partial: {gap}" for gap in got["partial"]))
    for line in (*got["images"], json.dumps(got["value"], ensure_ascii=False, separators=(",", ":")) if isinstance(got["value"], (dict, list)) else got["text"]):
        print(line)
    return 1 if failed else 0


def tools(a) -> int:
    for t in ask(a.program, {})["value"]:
        print(f"{t['name']} {{{', '.join(t.get('inputSchema', {}).get('properties', {}))}}}  {' '.join(t.get('description', '').split())[:200]}")
    return 0


def run() -> int:
    if sys.argv[1:2] == ["_serve"]:
        return serve(sys.argv[2], Path(sys.argv[3]))
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name, fn in (("start", start), ("call", call), ("tools", tools), ("stop", lambda a: stop(a.program))):
        p = sub.add_parser(name)
        if name == "start":
            p.add_argument("video")
        p.add_argument("program", choices=PROGRAMS)
        if name == "start":
            p.add_argument("what", nargs="?", metavar="N03|S03")
        if name == "call":
            p.add_argument("tool")
            p.add_argument("arguments", nargs="?", default="{}", help="one JSON object")
        p.set_defaults(fn=fn)
    a = ap.parse_args()
    return a.fn(a) or 0


if __name__ == "__main__":
    paths.main(run)
