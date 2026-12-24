"""An MCP server over stdio, from the client's side: a session, and what its answers say."""
from __future__ import annotations

import base64
import json
import queue
import subprocess
import threading
import time
from pathlib import Path

from lib.paths import Fail

PROTOCOL_VERSION = "2025-06-18"
FLAGS = ("warning", "warnings", "note", "skipped", "missing", "unpainted")   # keys by which a tool says that something needs a look


class Session:
    """One MCP server process and its JSON-RPC exchange."""

    def __init__(self, argv: list[str], timeout: float, errors: Path | None = None):
        self.timeout, self.next_id = timeout, 0
        self.lines: queue.Queue[str | None] = queue.Queue()
        err = errors.open("ab") if errors else subprocess.DEVNULL
        try:
            self.proc = subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=err)
        except OSError as e:
            raise Fail(f"{argv[0]} did not start: {e}") from e
        threading.Thread(target=self._reader, daemon=True).start()
        self.info = self.request("initialize", {"protocolVersion": PROTOCOL_VERSION, "capabilities": {},
                                                "clientInfo": {"name": "reels", "version": "3"}}).get("serverInfo", {})
        self._send({"jsonrpc": "2.0", "method": "notifications/initialized"})

    def _reader(self) -> None:
        for raw in self.proc.stdout:
            self.lines.put(raw.decode("utf-8", "replace"))
        self.lines.put(None)

    def _send(self, message: dict) -> None:
        try:
            self.proc.stdin.write((json.dumps(message, ensure_ascii=False) + "\n").encode("utf-8"))
            self.proc.stdin.flush()
        except OSError as e:
            raise Fail(f"the server closed its input: {e}") from e

    def request(self, method: str, params: dict | None = None) -> dict:
        self.next_id += 1
        self._send({"jsonrpc": "2.0", "id": self.next_id, "method": method, "params": params or {}})
        deadline = time.monotonic() + self.timeout
        while True:
            try:
                line = self.lines.get(timeout=max(0.0, deadline - time.monotonic()))
            except queue.Empty:
                raise Fail(f"{method}: no answer within {self.timeout:.0f} s") from None
            if line is None:
                raise Fail(f"{method}: the server exited (code {self.proc.poll()})")
            got = parsed(line)
            if not isinstance(got, dict):
                continue      # stdout should carry only protocol lines; stray text is passed over
            if "method" in got:      # a request or a notification from the server
                if "id" in got:
                    self._send({"jsonrpc": "2.0", "id": got["id"], **({"result": {}} if got["method"] == "ping" else
                                {"error": {"code": -32601, "message": "not supported by this client"}})})
            elif got.get("id") == self.next_id:
                if "error" in got:
                    raise Fail(f"{method}: {got['error'].get('message')} (error {got['error'].get('code')})")
                return got.get("result", {})

    def call(self, tool: str, arguments: dict, images: Path | None = None, stem: str = "") -> dict:
        return unpack(self.request("tools/call", {"name": tool, "arguments": arguments}), images, stem)

    def tools(self) -> list[str]:
        names, cursor = [], None
        while True:
            got = self.request("tools/list", {"cursor": cursor} if cursor else {})
            names += [t.get("name", "?") for t in got.get("tools", [])]
            cursor = got.get("nextCursor")
            if not cursor:
                return names

    def close(self) -> None:
        try:
            self.proc.stdin.close()
            self.proc.wait(timeout=10)
        except (OSError, subprocess.TimeoutExpired):
            self.proc.kill()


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


def partial(answer, text: str = "") -> list[str]:
    """What a successful answer says was left out of its output: AniCraft's left_out (a frame drawn in part) and FilmCraft's
    offlineMedia (missing media drawn as a placeholder). The call succeeded, but its picture or file is not whole."""
    found = {"left_out: part of the artwork was not drawn" for d in _every(answer) if d.get("left_out") is True}
    for d in _every(answer):
        if isinstance(d.get("offlineMedia"), list) and d["offlineMedia"]:
            names = [str(m.get("name") or m.get("path") or m) if isinstance(m, dict) else str(m) for m in d["offlineMedia"][:5]]
            found.add(f"offlineMedia: drawn as a placeholder: {', '.join(names)}")
    if "Not the whole frame" in text:      # anicraft_render's caption for a frame cut short
        found.add("left_out: the rendered frame is not whole")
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
            saved.append(str(path))
        else:
            texts.append(f"[{block.get('type')} block not saved]")
    text = "\n".join(texts)
    value = result.get("structuredContent", parsed(text))
    if value is None:      # JSON lines inside a longer text
        value = [x for x in map(parsed, text.splitlines()) if isinstance(x, (dict, list))] or None
    elif not text.strip():
        text = json.dumps(value, ensure_ascii=False)
    return {"isError": bool(result.get("isError")), "text": text, "value": value, "images": saved, "partial": partial(value, text)}
