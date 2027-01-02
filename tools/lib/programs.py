"""The programs that the tools run: one that does its work and ends, one that is kept open and answers a line at a time, and, over that, an MCP
server. Each has a time to answer in, so that one that stops never stops the work for good."""
from __future__ import annotations

import base64
import contextlib
import json
import queue
import subprocess
import tempfile
import threading
from pathlib import Path

from lib.paths import Fail

LONGEST = 900      # s: far more than the longest export takes
PROTOCOL_VERSION = "2025-06-18"
FLAGS = ("warning", "warnings", "note", "skipped", "missing")   # keys by which a tool says that something needs a look


class Refused(Exception):
    """A step that a program refused: which (its place among the steps, or its line in the script), its command and what that was given."""

    def __init__(self, message: str, number: int = 0, command: str = "", params: dict | None = None):
        super().__init__(message)
        self.message, self.number, self.command, self.params = message, number, command, params or {}


def ran(argv: list[str], text: bool = True) -> subprocess.CompletedProcess:
    """A program that has ended, however it did."""
    try:
        return subprocess.run(argv, capture_output=True, timeout=LONGEST, **({"text": True, "encoding": "utf-8", "errors": "replace"} if text else {}))
    except OSError as e:
        raise Fail(f"{Path(argv[0]).name} did not start: {e}") from e
    except subprocess.TimeoutExpired:
        raise Fail(f"{Path(argv[0]).name} did not end within {LONGEST} s, and was stopped: the same command starts it again") from None


class Open:
    """A program that is kept open: a line of JSON in, a line of JSON out."""

    def __init__(self, argv: list[str], longest: float = LONGEST):
        self.name, self.longest, self.lines, self.err = Path(argv[0]).name, longest, queue.Queue(), tempfile.TemporaryFile("w+", encoding="utf-8", errors="replace")
        try:
            self.proc = subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=self.err, text=True, encoding="utf-8", errors="replace", bufsize=1)
        except OSError as e:
            raise Fail(f"{self.name} did not start: {e}") from e
        threading.Thread(target=self._reader, daemon=True).start()

    def _reader(self) -> None:
        for raw in self.proc.stdout:
            self.lines.put(raw)
        self.lines.put(None)

    def send(self, message: dict) -> None:
        with contextlib.suppress(OSError):      # one that has ended says so when its answer is read
            self.proc.stdin.write(json.dumps(message, ensure_ascii=False) + "\n")
            self.proc.stdin.flush()

    def read(self, what: str) -> dict:
        """Its next line that is an object. what: what it is doing."""
        while True:
            try:
                line = self.lines.get(timeout=self.longest)
            except queue.Empty:
                self.proc.kill()
                raise Fail(f"{self.name} did not answer {what} within {self.longest} s, and was stopped: the same command starts it again") from None
            if line is None:
                self.err.seek(0)
                raise Fail(f"{self.name} stopped at {what} (exit {self.proc.wait()}): {self.err.read().strip()[-400:] or 'no message'}")
            if isinstance(got := parsed(line), dict):      # stray text among the answers is passed over
                return got

    def close(self) -> None:
        try:
            self.proc.stdin.close()
            self.proc.wait(timeout=10)
        except (OSError, subprocess.TimeoutExpired):
            self.proc.kill()


class Server(Open):
    """One MCP server and its JSON-RPC exchange."""

    def __init__(self, argv: list[str], longest: float = LONGEST):
        super().__init__(argv, longest)
        self.next_id = 0
        self.request("initialize", {"protocolVersion": PROTOCOL_VERSION, "capabilities": {}, "clientInfo": {"name": "reels", "version": "3"}})
        self.send({"jsonrpc": "2.0", "method": "notifications/initialized"})

    def request(self, method: str, params: dict | None = None) -> dict:
        self.next_id += 1
        self.send({"jsonrpc": "2.0", "id": self.next_id, "method": method, "params": params or {}})
        while True:
            got = self.read(str((params or {}).get("name") or method))
            if "method" in got:      # a request or a notification from the server
                if "id" in got:
                    self.send({"jsonrpc": "2.0", "id": got["id"], **({"result": {}} if got["method"] == "ping" else
                               {"error": {"code": -32601, "message": "not supported by this client"}})})
            elif got.get("id") == self.next_id:
                if "error" in got:
                    raise Fail(f"{method}: {got['error'].get('message')} (error {got['error'].get('code')})")
                return got.get("result", {})

    def call(self, tool: str, arguments: dict, images: Path | None = None, stem: str = "") -> dict:
        return unpack(self.request("tools/call", {"name": tool, "arguments": arguments}), images, stem)


def parsed(text: str):
    try:
        return json.loads(text)
    except ValueError:
        return None


def _every(v):
    """Every object inside an answer, at any depth."""
    if isinstance(v, dict):
        yield v
    for x in v.values() if isinstance(v, dict) else v if isinstance(v, list) else ():
        yield from _every(x)


def flagged(answer) -> list[str]:
    """The keys in an answer by which the tool says that something needs a look."""
    return sorted({k for d in _every(answer) for k in FLAGS if d.get(k) not in (None, False, 0, "", [], {})})


def partial(answer) -> list[str]:
    """What a successful answer says is not whole in its picture or file: FilmCraft's offlineMedia, missing media drawn as a placeholder."""
    found = set()
    for d in _every(answer):
        if isinstance(d.get("offlineMedia"), list) and d["offlineMedia"]:
            names = [str(m.get("name") or m.get("path") or m) if isinstance(m, dict) else str(m) for m in d["offlineMedia"][:5]]
            found.add(f"offlineMedia: drawn as a placeholder: {', '.join(names)}")
    return sorted(found)


def unpack(result: dict, images: Path | None, stem: str) -> dict:
    """A tool's answer: its text, its value when it is JSON, its pictures saved, and what is wrong with it."""
    texts, saved = [], []
    for i, block in enumerate(result.get("content") or []):
        if block.get("type") == "text":
            texts.append(block.get("text", ""))
        elif block.get("type") == "image" and images is not None:
            images.mkdir(parents=True, exist_ok=True)
            path = images / f"{stem}-{i}.{ {'image/jpeg': 'jpg', 'image/webp': 'webp'}.get(block.get('mimeType'), 'png') }"
            path.write_bytes(base64.b64decode(block.get("data", "")))
            saved.append(path)
        else:
            texts.append(f"[{block.get('type')} block not saved]")
    text = "\n".join(texts)
    value = result.get("structuredContent", parsed(text))
    if value is None:      # JSON lines inside a longer text
        value = [x for x in map(parsed, text.splitlines()) if isinstance(x, (dict, list))] or None
    elif not text.strip():
        text = json.dumps(value, ensure_ascii=False)
    return {"isError": bool(result.get("isError")), "text": text, "value": value, "images": saved, "partial": partial(value)}
