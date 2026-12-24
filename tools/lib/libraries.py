"""The open icon libraries (tools/libraries.json): fetched once at their pinned commits, indexed, and searched by words; and the
same search on the web."""
from __future__ import annotations

import hashlib
import json
import re
import subprocess
import time
import unicodedata
import urllib.parse
import urllib.request
from pathlib import Path

from lib.paths import REPO, Fail, root
from lib.svg import plain

LOCAL = json.loads((REPO / "tools" / "libraries.json").read_text(encoding="utf-8"))["local"]
FOLDER = root() / "library-src"
INDEX = FOLDER / "index.jsonl"
CACHE = root() / "cache" / "web"      # the same query or file is fetched once a week
CACHE_S = 7 * 86400
AGENT = "reels-vector-search/1.0 (open vector search)"


# ---------- fetched ----------

def at_its_commit(name: str) -> bool:
    stamp = FOLDER / name / ".reels-commit"
    return stamp.is_file() and stamp.read_text().strip() == LOCAL[name]["commit"]


def fetch(name: str) -> int:
    """A library's icons, sparse and at the pinned commit. Answers with how many there are."""
    lib, dest = LOCAL[name], FOLDER / name

    def git(*args: str) -> None:
        ran = subprocess.run(["git", *args], cwd=dest, capture_output=True, text=True)
        if ran.returncode:
            raise Fail(f"{name}: git {args[0]}: {ran.stderr.strip()[-400:]}")
    if dest.exists() and not (dest / ".git").is_dir():
        raise Fail(f"{name}: {dest} exists and is not a git checkout; move it away first")
    dest.mkdir(parents=True, exist_ok=True)
    if not (dest / ".git").is_dir():
        git("init", "-q")
        git("remote", "add", "origin", lib["repo"])
    git("config", "core.sparseCheckout", "true")
    (dest / ".git" / "info").mkdir(exist_ok=True)
    (dest / ".git" / "info" / "sparse-checkout").write_text("\n".join(lib["sparse"]) + "\n")
    git("fetch", "-q", "--depth", "1", "--filter=blob:none", "origin", lib["commit"])
    git("checkout", "-q", "--force", "FETCH_HEAD")
    (dest / ".reels-commit").write_text(lib["commit"] + "\n")
    return sum(1 for _ in dest.rglob("*.svg"))


# ---------- indexed ----------

SKIN_TONES = {"1f3fb", "1f3fc", "1f3fd", "1f3fe", "1f3ff"}


def _json(file: Path, otherwise):
    return json.loads(file.read_text(encoding="utf-8")) if file.is_file() else otherwise


def _emoji_key(codes: list[str]) -> str:
    return "_".join(c.lower().lstrip("0") or "0" for c in codes if c.lower() != "fe0f")


def _fluent_tags(d: dict) -> list[str]:
    return d.get("keywords", []) + [d.get("cldr", ""), d.get("tts", ""), d.get("group", "")]


def _emoji_words() -> dict[str, tuple[str, list[str]]]:
    """Name and keywords for each emoji code sequence, from the Fluent metadata when it is fetched."""
    words = {}
    for meta in (FOLDER / "fluent-emoji").glob("assets/*/metadata.json"):
        d = _json(meta, {})
        for seq in filter(None, [d.get("unicode", ""), *d.get("unicodeSkintones", [])]):
            words.setdefault(_emoji_key(seq.split()), ((d.get("cldr") or meta.parent.name).lower(), _fluent_tags(d)))
    return words


def _fluent(base: Path, styles: list[str]):
    for meta in sorted(base.glob("assets/*/metadata.json")):
        title, tags = meta.parent.name, _fluent_tags(_json(meta, {}))
        for style in styles:
            for s in (sorted(meta.parent.glob(f"{style}/*.svg")) or sorted(meta.parent.glob(f"Default/{style}/*.svg")))[:1]:
                yield s, f"{title}/{style}", title, style, tags


def _lucide(base: Path, styles: list[str]):
    for s in sorted(base.glob("icons/*.svg")):
        d = _json(s.with_suffix(".json"), {})
        yield s, s.stem, s.stem, "line", [t.replace("$group:", "") for t in d.get("tags", []) + d.get("categories", [])]


def _tabler(base: Path, styles: list[str]):
    for style in styles:
        for s in sorted(base.glob(f"icons/{style}/*.svg")):
            head = s.read_text(encoding="utf-8", errors="replace")[:600]
            tags, category = re.search(r"tags:\s*\[(.*?)\]", head, re.S), re.search(r"category:\s*(.+)", head)
            yield s, f"{style}/{s.stem}", s.stem, style, ([t.strip().strip("'\"") for t in tags.group(1).split(",")] if tags else []) \
                + ([category.group(1).strip()] if category else [])


def _phosphor(base: Path, styles: list[str]):
    src = base / "src" / "icons.ts"
    said = src.read_text(encoding="utf-8") if src.is_file() else ""
    tags = {m.group(1): re.findall(r'"([^"]+)"', m.group(3)) for m in re.finditer(r'name:\s*"([^"]+)"(.*?)tags:\s*\[(.*?)\]', said, re.S)}
    for style in styles:
        for s in sorted(base.glob(f"raw/{style}/*.svg")):
            stem = s.stem.removesuffix("-" + style)
            yield s, f"{style}/{stem}", stem, style, tags.get(stem, [])


def _heroicons(base: Path, styles: list[str]):
    for style in styles:
        for s in sorted(base.glob(f"optimized/24/{style}/*.svg")):
            yield s, f"{style}/{s.stem}", s.stem, style, []


def _by_code(pattern: str):
    """Emoji files named by their code points; skin-tone variants are left out."""
    def entries(base: Path, styles: list[str]):
        words = _emoji_words()
        for s in sorted(base.glob(pattern)):
            stem = s.stem.removeprefix("emoji_u")
            codes = [c.lower() for c in re.split(r"[_-]", stem)]
            if SKIN_TONES & set(codes):
                continue
            try:
                names = [unicodedata.name(chr(int(c, 16))).lower() for c in codes if c not in ("200d", "fe0f")]
            except (ValueError, OverflowError):
                names = []
            title, tags = words.get(_emoji_key(codes)) or (" ".join(names) or _emoji_key(codes), names)
            yield s, stem, title, "colour", tags
    return entries


def _openmoji(base: Path, styles: list[str]):
    for e in _json(base / "data" / "openmoji.json", []):
        if e.get("skintone"):
            continue
        tags = [t.strip() for t in f"{e.get('tags', '')},{e.get('openmoji_tags', '')}".split(",")] + [e.get("group", ""), e.get("subgroups", "")]
        for style in styles:
            if (s := base / style / "svg" / f"{e['hexcode']}.svg").is_file():
                yield s, f"{style}/{e['hexcode']}", e.get("annotation") or e["hexcode"], style, tags


def _game_icons(base: Path, styles: list[str]):
    for s in sorted(base.glob("*/*.svg")):
        yield s, f"{s.parent.name}/{s.stem}", s.stem, "solid", s.stem.split("-")


READ = {"fluent-emoji": _fluent, "lucide": _lucide, "tabler": _tabler, "phosphor": _phosphor, "heroicons": _heroicons, "openmoji": _openmoji,
        "noto-emoji": _by_code("2D/svg/emoji_u*.svg"), "twemoji": _by_code("assets/svg/*.svg"), "game-icons": _game_icons}


def entries(name: str) -> list[dict]:
    base = FOLDER / name
    return [{"lib": name, "id": ident, "name": title, "style": style, "tags": sorted({t.lower() for t in tags if t}), "path": str(path.relative_to(base))}
            for path, ident, title, style, tags in READ[name](base, LOCAL[name].get("styles", []))]


# ---------- searched ----------

def score(entry: dict, terms: list[str]) -> int:
    """A candidate's match to the search words: the whole name (12), a word of the name or its plural (9), a phrase of
    whole words in the name (6), a tag (7). A term inside a longer word ("car" in "carrot" or "scar") or inside a tag
    scores 2, and a word of a longer tag 5, so neither reaches the threshold of 6 alone."""
    name = " ".join(entry["name"].lower().replace("-", " ").replace("_", " ").split())
    words, tags, best = set(name.split()), set(entry["tags"]), 0
    for t in terms:
        s = 12 if t == name else 9 if {t, t + "s", t + "es"} & words or (t.endswith("s") and t[:-1] in words) else \
            6 if " " in t and f" {t} " in f" {name} " else 2 if t in name else 0
        best += max(s, 7 if t in tags else 5 if any(t in tag.split() for tag in tags) else 2 if any(t in tag for tag in tags) else 0)
    return best


def local(name: str, terms: list[str]) -> list[dict]:
    """What matches in one library, best first."""
    lib = LOCAL[name]
    if not INDEX.is_file():
        raise Fail(f"no index of the libraries ({INDEX}): vectors.py index")
    rows = [r for r in map(json.loads, filter(None, INDEX.read_text(encoding="utf-8").splitlines())) if r["lib"] == name]
    found = sorted(((score(r, terms), r) for r in rows), key=lambda x: -x[0])
    return [{"source": name, "id": r["id"], "name": r["name"], "style": r["style"], "commit": lib["commit"],
             "page": f"{lib['repo']}/blob/{lib['commit']}/{urllib.parse.quote(r['path'])}", "file": str(FOLDER / name / r["path"])}
            for s, r in found if s >= 6]


def get(url: str) -> bytes:
    """GET with the cache. A source that refuses is reported by the search, which goes on with the others."""
    hit = CACHE / hashlib.sha256(url.encode()).hexdigest()
    if hit.is_file() and time.time() - hit.stat().st_mtime < CACHE_S:
        return hit.read_bytes()
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": AGENT}), timeout=40) as r:
        data = r.read()
    hit.parent.mkdir(parents=True, exist_ok=True)
    hit.write_bytes(data)
    return data


def _ask(url: str, **query):
    return json.loads(get(f"{url}?{urllib.parse.urlencode(query)}").decode("utf-8"))


def iconify(term: str) -> list[dict]:
    d = _ask("https://api.iconify.design/search", query=term, limit=32)
    out = []
    for full in d.get("icons", []):
        prefix, name = full.split(":", 1)
        out.append({"source": "iconify", "id": full, "name": name, "style": d.get("collections", {}).get(prefix, {}).get("name", prefix),
                    "page": f"https://icon-sets.iconify.design/{prefix}/{name}/", "download": f"https://api.iconify.design/{prefix}/{name}.svg"})
    return out


def openverse(term: str) -> list[dict]:
    d = _ask("https://api.openverse.org/v1/images/", q=term, extension="svg", page_size=20)
    return [{"source": "openverse", "id": r.get("id", ""), "name": r.get("title", ""), "style": r.get("provider", ""),
             "page": r.get("foreign_landing_url", ""), "download": r.get("url", "")} for r in d.get("results", [])]


def wikimedia(term: str) -> list[dict]:
    api, say = "https://commons.wikimedia.org/w/api.php", {"action": "query", "format": "json"}
    found = _ask(api, **say, list="search", srnamespace=6, srsearch=f"{term} filemime:image/svg+xml", srlimit=20)
    titles = [x["title"] for x in found.get("query", {}).get("search", [])]
    pages = _ask(api, **say, prop="imageinfo", iiprop="url", titles="|".join(titles)).get("query", {}).get("pages", {}).values() if titles else []
    info = [(p, (p.get("imageinfo") or [{}])[0]) for p in pages]
    return [{"source": "wikimedia", "id": p.get("title", ""), "name": p.get("title", "").removeprefix("File:"), "style": "commons",
             "page": i.get("descriptionurl", ""), "download": i.get("url", "")} for p, i in info]


WEB = {"iconify": iconify, "openverse": openverse, "wikimedia": wikimedia}


def search(name: str, terms: list[str]) -> list[dict]:
    """What matches the words in one library or web source."""
    return local(name, terms) if name in LOCAL else [{**c, "term": t} for t in terms for c in WEB[name](t)]


def as_candidate(source: str, data: bytes) -> bytes:
    """A library's file, ready to be drawn and to go into VectorCraft."""
    data = plain(data)
    if source == "game-icons":      # a white glyph on a black square: drop the square, draw the glyph in currentColor
        data = re.sub(rb'<path d="M0 0h512v512H0z"\s*/>', b"", data, count=1)
        data = re.sub(rb'fill="#fff(?:fff)?"', b'fill="currentColor"', data)
    if not re.search(rb"""(?:fill|stroke)\s*[=:]\s*["']?\s*(?!none)[\w#]""", data):   # no colour anywhere: a glyph drawn black
        data = re.sub(rb"<svg\b", b'<svg fill="currentColor"', data, count=1)
    return data
