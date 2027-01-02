"""What the tools ask over the network, at a service with a key of its own: a request, tried again where the network was cut or the service was
busy."""
from __future__ import annotations

import http.client
import json
import time
import urllib.error
import urllib.request
from collections.abc import Callable

WAITS = (0, 5, 20, 65)      # s before each try: a minute's quota is free again after the last
DOWN: set[str] = set()      # services that gave none in this command after every try: the next is asked once


class NoAnswer(Exception):
    """Why the service gave none. code: HTTP's; kind and said: how the service itself names it, and its own words."""

    def __init__(self, why: str, code: int = 0, kind: str = "", said: str = ""):
        super().__init__(why)
        self.code, self.kind, self.said = code, kind, said

    @property
    def final(self) -> bool:
        """Whether asking again changes nothing."""
        return 400 <= self.code < 500 and self.code != 429


def ask(url: str, body: dict, headers: dict[str, str], key: str, longest: float, before: Callable[[], None] = lambda: None) -> dict:
    """The answer of a service to a request in JSON. key: it is in one of the headers, and is never in what is said of a refusal; before: what each
    try waits for."""
    request, why = urllib.request.Request(url, json.dumps(body).encode(), {"Content-Type": "application/json", "Accept": "application/json", **headers}), None
    for wait in WAITS[:1] if url in DOWN else WAITS:
        time.sleep(wait)
        before()
        try:
            with urllib.request.urlopen(request, timeout=longest) as answer:
                DOWN.discard(url)
                return json.load(answer)
        except urllib.error.HTTPError as e:
            why = refused(e, key)
            if why.final:
                raise why from None
        except (OSError, http.client.HTTPException, ValueError) as e:
            reason = e.reason if type(e) is urllib.error.URLError else e
            why = NoAnswer(f"{type(reason).__name__} {getattr(reason, 'errno', None) or ''}".strip())
    DOWN.add(url)
    raise why


def refused(e: urllib.error.HTTPError, key: str) -> NoAnswer:
    try:
        error = json.loads(e.read())["error"]
        kind, said = str(error.get("code", "")), str(error.get("message", "")).replace(key, "***")[:200]
    except (OSError, http.client.HTTPException, ValueError, KeyError, TypeError, AttributeError):
        kind = said = ""
    return NoAnswer(f"HTTP {e.code} {said}".strip(), e.code, kind, said)
