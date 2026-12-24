#!/usr/bin/env python3
"""Find, preview and pick open-library icons for a reel, and take in the drawings made in VectorCraft (stages 03 and 04).

The method is skills/vector-sourcing/SKILL.md. This tool only gathers,
draws and records: the choice is made by looking at the preview sheet.

  # once per environment: fetch the local libraries (pinned commits, sparse) and index them
  python3 tools/vectors.py fetch-libs
  python3 tools/vectors.py index

  # Every command below works on all it finds under --dir, or on what --need names: --need N03,N07. What stops one need does not
  # stop the others.

  # the reel's icons, from one file that the executor writes and adds to: <video>/vectors/icons.json
  python3 tools/vectors.py search --dir <video>/vectors       # what matches the words of each, by number
  python3 tools/vectors.py preview --dir <video>/vectors      # the likely ones of each at their real size: sheet.png
  python3 tools/vectors.py pick --dir <video>/vectors         # the choices
  {"N03": {"meaning": "الوقت ينفد", "q": "hourglass,timer,deadline", "libs": "lucide", "size": 96, "surface": "#F4C95D", "ink": "#1B1B3A",
           "only": [2, 5, 9], "choose": 5, "why": "...", "rejected": "..."}, "N07": {...}}
  search takes q and libs, and searches again only where one of them changed, adding to the list; preview takes only (without it,
  the whole list), size, surface (the colour of what carries the icon) and ink (the colour of an icon drawn in currentColor;
  colour artwork keeps its own), and "alt", "alt_ink" for a second surface; pick takes choose, why and rejected. Several
  icons are drawn one under another on one sheet, vectors/sheet.png (sheet-p2.png...); each folder keeps its own, and pick takes
  only a candidate drawn there whose file has not changed since.

  # the drawings, and the icons edited in VectorCraft, from their scripts (without --need: those newer than their drawing)
  python3 tools/vectors.py draw --dir <video>/vectors [--need N01,N02]
  A script is <video>/vectors/N01/edit/N01.jsonl: a step a line, {"command": ..., "params": {...}} (# starts a comment); "as": "lid"
  names what it makes, and "@lid" is its id in any later step. It runs in VectorCraft and is exported; its moving parts are checked
  and split (tools/vector_rig_check.py), and it is the need's choice. It is looked at as exported: look.png is the frame at half size and
  at arm's length, for one drawing in its folder, and for several of them together in vectors/ (look-p2.png...); drawing.png is the
  full frame. Lines that are no step:
    {"scene": "S05", "without": ["cap"], "x": 600, "y": 900, "zoom": 160}   one for each scene of a drawing that carries several,
        with a picture for each: the parts not on the stage in it, and where the camera stands, in the words of tools/scene.py
    {"shared-pivot": "hand-hour,hand-minute"}   parts that truly turn about one joint; {"outside-pivot": "pendulum"}   parts that turn
        about a point off themselves
    {"from": 4, "note": "..."}   first in an icon's script: the candidate it opens instead of a new document, and what is edited.
        The edited icon joins the candidates of its need; preview and pick go on from there

  python3 tools/vectors.py board --dir <video>/vectors --out <video>/vectors/board-v1.png      # every pick, for gates 3 and 4

libs names where to look, comma-separated: libraries of tools/libraries.json, or iconify, openverse or wikimedia on the web. A
source that fails is reported. Each candidate carries its source and its upstream path or page, and its file is taken when it is
first drawn. board draws the drawings as whole frames and every icon on its surface and in its ink from icons.json.
SVG rendering needs cairosvg (pip) or rsvg-convert; Pillow draws the sheet.
"""
from __future__ import annotations

import argparse
import datetime as dt
import io
import json
import re
import shutil
import subprocess
import sys
import unicodedata
import urllib.parse
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import record  # noqa: E402
from frame import H, W, in_repo, reels_root  # noqa: E402

LIBS = json.loads((HERE / "libraries.json").read_text(encoding="utf-8"))
UA = "reels-vector-search/1.0 (open vector search)"


def die(msg: str, code: int = 2):
    sys.stdout.flush()
    print("vectors: " + msg, file=sys.stderr)
    sys.exit(code)


def outside_repo(p: Path, what: str):
    if in_repo(p):
        die(f"{what} stays outside the repository (WORKFLOW.md §2): {p}")


# ---------------------------------------------------------------- fetch and index the local libraries

def git(args: list[str], cwd: Path) -> None:
    r = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError(f"git {' '.join(args)}: {r.stderr.strip()[-400:]}")


def cmd_fetch_libs(a):
    root = reels_root() / "library-src"
    root.mkdir(parents=True, exist_ok=True)
    names = a.only.split(",") if a.only else list(LIBS["local"])
    bad = 0
    for name in names:
        lib = LIBS["local"].get(name)
        if not lib:
            die(f"unknown library {name!r}; known: {', '.join(LIBS['local'])}")
        dest = root / name
        stamp = dest / ".reels-commit"
        if stamp.is_file() and stamp.read_text().strip() == lib["commit"]:
            print(f"ok      {name} already at {lib['commit'][:12]}")
            continue
        try:
            if dest.exists() and not (dest / ".git").is_dir():
                die(f"{dest} exists and is not a git checkout; move it away first")
            dest.mkdir(exist_ok=True)
            if not (dest / ".git").is_dir():
                git(["init", "-q"], dest)
                git(["remote", "add", "origin", lib["repo"]], dest)
            git(["config", "core.sparseCheckout", "true"], dest)
            (dest / ".git" / "info").mkdir(exist_ok=True)
            (dest / ".git" / "info" / "sparse-checkout").write_text("\n".join(lib["sparse"]) + "\n")
            git(["fetch", "-q", "--depth", "1", "--filter=blob:none", "origin", lib["commit"]], dest)
            git(["checkout", "-q", "--force", "FETCH_HEAD"], dest)
            stamp.write_text(lib["commit"] + "\n")
            n = sum(1 for _ in dest.rglob("*.svg"))
            print(f"ok      {name} {lib['commit'][:12]} ({n} svg)")
        except RuntimeError as e:
            bad += 1
            print(f"FAILED  {name}: {e}")
    sys.exit(1 if bad else 0)


def _tags_lucide(svg: Path) -> list[str]:
    j = svg.with_suffix(".json")
    if not j.is_file():
        return []
    d = json.loads(j.read_text(encoding="utf-8"))
    return [t.replace("$group:", "") for t in d.get("tags", []) + d.get("categories", [])]


def _tags_tabler(svg: Path) -> list[str]:
    head = svg.read_text(encoding="utf-8", errors="replace")[:600]
    m = re.search(r"tags:\s*\[(.*?)\]", head, re.S)
    tags = [t.strip().strip("'\"") for t in m.group(1).split(",")] if m else []
    c = re.search(r"category:\s*(.+)", head)
    return tags + ([c.group(1).strip()] if c else [])


SKIN_TONES = {"1f3fb", "1f3fc", "1f3fd", "1f3fe", "1f3ff"}


def _emoji_key(codes: list[str]) -> str:
    return "_".join(c.lower().lstrip("0") or "0" for c in codes if c.lower() != "fe0f")


def _emoji_words(root: Path) -> dict[str, tuple[str, list[str]]]:
    """Name and keywords for each emoji code sequence, from the Fluent metadata when it is fetched."""
    words = {}
    for meta in (root / "fluent-emoji").glob("assets/*/metadata.json"):
        d = json.loads(meta.read_text(encoding="utf-8"))
        tags = d.get("keywords", []) + [d.get("cldr", ""), d.get("tts", ""), d.get("group", "")]
        name = (d.get("cldr") or meta.parent.name).lower()
        for seq in [d.get("unicode", "")] + d.get("unicodeSkintones", []):
            if seq:
                words.setdefault(_emoji_key(seq.split()), (name, tags))
    return words


def _emoji_entry(codes: list[str], words: dict) -> tuple[str, list[str]] | None:
    """(name, tags) for an emoji file named by its code points; None for skin-tone variants."""
    if SKIN_TONES & {c.lower() for c in codes}:
        return None
    key = _emoji_key(codes)
    if key in words:
        return words[key]
    try:
        names = [unicodedata.name(chr(int(c, 16))).lower() for c in codes if c.lower() not in ("200d", "fe0f")]
    except (ValueError, OverflowError):
        names = []
    return (" ".join(names) or key), names


def index_library(name: str, base: Path) -> list[dict]:
    lib = LIBS["local"][name]
    rows = []

    def add(path: Path, ident: str, title: str, style: str, tags: list[str]):
        rows.append({"lib": name, "id": ident, "name": title, "style": style,
                     "tags": sorted({t.lower() for t in tags if t}), "path": str(path.relative_to(base))})

    if name == "fluent-emoji":
        for meta in sorted(base.glob("assets/*/metadata.json")):
            d = json.loads(meta.read_text(encoding="utf-8"))
            title = meta.parent.name
            tags = d.get("keywords", []) + [d.get("cldr", ""), d.get("tts", ""), d.get("group", "")]
            for style in lib["styles"]:
                svgs = sorted(meta.parent.glob(f"{style}/*.svg")) or sorted(meta.parent.glob(f"Default/{style}/*.svg"))
                for s in svgs[:1]:
                    add(s, f"{title}/{style}", title, style, tags)
    elif name == "lucide":
        for s in sorted(base.glob("icons/*.svg")):
            add(s, s.stem, s.stem, "line", _tags_lucide(s))
    elif name == "tabler":
        for style in lib["styles"]:
            for s in sorted(base.glob(f"icons/{style}/*.svg")):
                add(s, f"{style}/{s.stem}", s.stem, style, _tags_tabler(s))
    elif name == "phosphor":
        src = base / "src" / "icons.ts"
        tags_by = {}
        if src.is_file():
            t = src.read_text(encoding="utf-8")
            for m in re.finditer(r'name:\s*"([^"]+)"(.*?)tags:\s*\[(.*?)\]', t, re.S):
                tags_by[m.group(1)] = re.findall(r'"([^"]+)"', m.group(3))
        for style in lib["styles"]:
            for s in sorted(base.glob(f"raw/{style}/*.svg")):
                stem = s.stem[: -len(style) - 1] if s.stem.endswith("-" + style) else s.stem
                add(s, f"{style}/{stem}", stem, style, tags_by.get(stem, []))
    elif name == "heroicons":
        for style in lib["styles"]:
            for s in sorted(base.glob(f"optimized/24/{style}/*.svg")):
                add(s, f"{style}/{s.stem}", s.stem, style, [])
    elif name in ("noto-emoji", "twemoji"):
        words = _emoji_words(base.parent)
        pattern = "2D/svg/emoji_u*.svg" if name == "noto-emoji" else "assets/svg/*.svg"
        for s in sorted(base.glob(pattern)):
            stem = s.stem.removeprefix("emoji_u")
            codes = re.split(r"[_-]", stem)
            got = _emoji_entry(codes, words)
            if got:
                add(s, stem, got[0], "colour", got[1])
    elif name == "openmoji":
        data = base / "data" / "openmoji.json"
        meta = json.loads(data.read_text(encoding="utf-8")) if data.is_file() else []
        for e in meta:
            if e.get("skintone"):
                continue
            tags = [t.strip() for t in (e.get("tags", "") + "," + e.get("openmoji_tags", "")).split(",")]
            tags += [e.get("group", ""), e.get("subgroups", "")]
            for style in lib["styles"]:
                s = base / style / "svg" / f"{e['hexcode']}.svg"
                if s.is_file():
                    add(s, f"{style}/{e['hexcode']}", e.get("annotation") or e["hexcode"], style, tags)
    elif name == "game-icons":
        for s in sorted(base.glob("*/*.svg")):
            add(s, f"{s.parent.name}/{s.stem}", s.stem, "solid", s.stem.split("-"))
    return rows


def cmd_index(a):
    root = reels_root() / "library-src"
    out, report = [], []
    for name in LIBS["local"]:
        base = root / name
        if not (base / ".reels-commit").is_file():
            report.append(f"missing {name}: run fetch-libs first")
            continue
        rows = index_library(name, base)
        out += rows
        report.append(f"ok      {name}: {len(rows)} entries")
    (root / "index.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in out), encoding="utf-8")
    print("\n".join(report))
    print(f"index: {root / 'index.jsonl'} ({len(out)} entries)")
    sys.exit(1 if any(r.startswith("missing") for r in report) else 0)


# ---------------------------------------------------------------- search

def score(entry: dict, terms: list[str]) -> int:
    """A candidate's match to the search words: the whole name (12), a word of the name or its plural (9), a phrase of
    whole words in the name (6), a tag (7). A term inside a longer word ("car" in "carrot" or "scar") or inside a tag
    scores 2, and a word of a longer tag 5, so neither reaches the threshold of 6 alone."""
    name = " ".join(entry["name"].lower().replace("-", " ").replace("_", " ").split())
    words = set(name.split())
    tags = set(entry["tags"])
    best = 0
    for t in terms:
        s = 0
        if t == name:
            s = 12
        elif t in words or t + "s" in words or t + "es" in words or (t.endswith("s") and t[:-1] in words):
            s = 9
        elif " " in t and f" {t} " in f" {name} ":
            s = 6
        elif t in name:
            s = 2
        if t in tags:
            s = max(s, 7)
        elif any(t in tag.split() for tag in tags):
            s = max(s, 5)
        elif any(t in tag for tag in tags):
            s = max(s, 2)
        best += s
    return best


CACHE: Path | None = None        # <root>/cache/web, set by search: the same query or file is fetched once a week
CACHE_DAYS = 7


def _fetch(url: str, timeout: int) -> bytes:
    """GET with the cache. A source that refuses is reported by the search, which goes on with the others."""
    import hashlib
    import time
    hit = CACHE / hashlib.sha256(url.encode()).hexdigest() if CACHE else None
    if hit and hit.is_file() and time.time() - hit.stat().st_mtime < CACHE_DAYS * 86400:
        return hit.read_bytes()
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=timeout) as r:
        data = r.read()
    if hit:
        hit.parent.mkdir(parents=True, exist_ok=True)
        hit.write_bytes(data)
    return data


def http_json(url: str, timeout: int = 25):
    return json.loads(_fetch(url, timeout).decode("utf-8"))


def http_bytes(url: str, timeout: int = 40) -> bytes:
    return _fetch(url, timeout)


def is_svg(data: bytes) -> bool:
    """Whether the bytes parse as XML whose root element is <svg> (an HTML error page that mentions <svg> is not)."""
    import xml.etree.ElementTree as ET
    try:
        root = ET.fromstring(plain_svg(data))
    except ET.ParseError:
        return False
    return root.tag.rsplit("}", 1)[-1].lower() == "svg"


def online_iconify(terms):
    out = []
    for t in terms:
        d = http_json("https://api.iconify.design/search?" + urllib.parse.urlencode({"query": t, "limit": 32}))
        cols = d.get("collections", {})
        for full in d.get("icons", []):
            prefix, name = full.split(":", 1)
            c = cols.get(prefix, {})
            out.append({"source": "iconify", "id": full, "name": name, "style": c.get("name", prefix),
                        "page": f"https://icon-sets.iconify.design/{prefix}/{name}/",
                        "download": f"https://api.iconify.design/{prefix}/{name}.svg", "term": t})
    return out


def online_openverse(terms):
    out = []
    for t in terms:
        q = urllib.parse.urlencode({"q": t, "extension": "svg", "page_size": 20})
        d = http_json("https://api.openverse.org/v1/images/?" + q)
        for r in d.get("results", []):
            out.append({"source": "openverse", "id": r.get("id", ""), "name": r.get("title", ""), "style": r.get("provider", ""),
                        "page": r.get("foreign_landing_url", ""), "download": r.get("url", ""), "term": t})
    return out


def online_wikimedia(terms):
    out, api = [], "https://commons.wikimedia.org/w/api.php?"
    for t in terms:
        s = http_json(api + urllib.parse.urlencode({"action": "query", "format": "json", "list": "search", "srnamespace": 6,
                                                    "srsearch": f"{t} filemime:image/svg+xml", "srlimit": 20}))
        titles = [x["title"] for x in s.get("query", {}).get("search", [])]
        if not titles:
            continue
        info = http_json(api + urllib.parse.urlencode({"action": "query", "format": "json", "prop": "imageinfo",
                                                       "iiprop": "url", "titles": "|".join(titles)}))
        for page in info.get("query", {}).get("pages", {}).values():
            ii = (page.get("imageinfo") or [{}])[0]
            out.append({"source": "wikimedia", "id": page.get("title", ""), "name": page.get("title", "").removeprefix("File:"),
                        "style": "commons", "page": ii.get("descriptionurl", ""), "download": ii.get("url", ""), "term": t})
    return out


WEB = {"iconify": online_iconify, "openverse": online_openverse, "wikimedia": online_wikimedia}


SAYS = {"meaning", "q", "libs", "size", "surface", "ink", "alt", "alt_ink", "only", "choose", "why", "rejected"}


def icons(a, *needed: str) -> list[tuple[str, dict, Path]]:
    """What icons.json says of the icons asked for, or of all of them, each with its folder."""
    d = Path(a.dir).expanduser()
    outside_repo(d, "the candidates")
    file = d / "icons.json"
    if not file.is_file():
        die(f"no {file}: the reel's icons, each with its meaning, its words and where to look (skills/vector-sourcing/SKILL.md §2)")
    said = json.loads(file.read_text(encoding="utf-8"))
    names = [x.strip() for x in a.need.split(",")] if a.need else list(said)
    bad = [f"{n}: not in {file.name}" for n in names if n not in said]
    for n in (n for n in names if n in said):
        bad += [f"{n}: takes no {k}, only {', '.join(sorted(SAYS))}" for k in said[n] if k not in SAYS]
        bad += [f"{n}: no {k}" for k in needed if said[n].get(k) in (None, "")]
    if bad:
        die(f"{file}:\n" + "\n".join(bad))
    return [(n, said[n], d / n) for n in names]


def cmd_search(a):
    """What matches the words of each icon in the libraries it names, best first, added to its list. Looking comes after (preview)."""
    asked = icons(a, "meaning", "q", "libs")
    root = reels_root() / "library-src"
    global CACHE
    CACHE = reels_root() / "cache" / "web"
    split = lambda text: [x.strip().lower() for x in text.split(",") if x.strip()]
    for need, say, _ in asked:
        if re.search("[\u0600-\u06ff]", say["q"]):
            die(f"{need}: search words are English (the libraries name things in English); the Arabic meaning goes in meaning")
        if set(split(say["libs"])) - {*LIBS["local"], *WEB}:
            die(f"{need}: libs takes " + "; ".join([f"{k} ({v['kind']})" for k, v in LIBS["local"].items()] + [f"{k} (web)" for k in WEB]))
    idx, rows = root / "index.jsonl", {}
    if any(set(split(say["libs"])) & set(LIBS["local"]) for _, say, _ in asked):
        if not idx.is_file():
            die(f"no local index ({idx}): run fetch-libs and index")
        for r in (json.loads(ln) for ln in idx.read_text(encoding="utf-8").splitlines() if ln.strip()):
            rows.setdefault(r["lib"], []).append(r)
    empty = []
    for need, say, out in asked:
        terms, listed = split(say["q"]), out / "candidates.json"
        meta = json.loads(listed.read_text(encoding="utf-8")) if listed.is_file() else {"need": need, "searches": [], "candidates": []}
        meta["meaning"] = say["meaning"]
        print(f"{need}  {say['meaning']}")
        for name in split(say["libs"]):
            if any(name in s["libs"] and s["terms"] == terms for s in meta["searches"]):
                print(f"  {name}: searched for these words before")
                continue
            if name in WEB:
                try:
                    hits = WEB[name](terms)
                except Exception as e:  # noqa: BLE001 - every failure is reported by name
                    print(f"  {name}: FAILED ({type(e).__name__}: {e})")
                    continue
            else:
                lib = LIBS["local"][name]
                scored = sorted(((score(r, terms), r) for r in rows.get(name, [])), key=lambda x: -x[0])
                hits = [{"source": name, "id": r["id"], "name": r["name"], "style": r["style"], "commit": lib["commit"],
                         "page": f"{lib['repo']}/blob/{lib['commit']}/{urllib.parse.quote(r['path'])}", "file": str(root / name / r["path"])}
                        for m, r in scored if m >= 6]
            known, new = {(c["source"], c["id"]) for c in meta["candidates"]}, []
            for c in hits:
                if (c["source"], c["id"]) not in known:
                    known.add((c["source"], c["id"]))
                    new.append({"n": len(meta["candidates"]) + len(new) + 1, **c})
            meta["candidates"] += new
            meta["searches"].append({"on": dt.date.today().isoformat(), "libs": [name], "terms": terms})
            print(f"  {name}, {len(hits)}: " + ", ".join(f"{c['n']} {c['id']}" + (f" ({c['name']})" if c["name"] not in c["id"] else "") for c in new))
        if not meta["candidates"]:
            empty.append(need)
        out.mkdir(parents=True, exist_ok=True)
        listed.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    if empty:
        print(f"nothing found for {', '.join(empty)}: other words, or another library")
    sys.exit(1 if empty else 0)


def take(c: dict, d: Path) -> None:
    """The candidate's own file, copied from its library or downloaded, the first time it is drawn."""
    if "candidate" in c:
        return
    data = local_candidate(c["source"], Path(c["file"]).read_bytes()) if "file" in c else http_bytes(c["download"])
    if not is_svg(data):
        raise ValueError("not an SVG (its root element is not <svg>)")
    safe = re.sub(r"[^\w.-]+", "_", f"{c['source']}-{c['id']}")[:80]
    dest = d / "candidates" / f"{c['n']:02d}-{safe}.svg"
    dest.parent.mkdir(exist_ok=True)
    dest.write_bytes(data)
    c["candidate"] = str(dest.relative_to(d))


# ---------------------------------------------------------------- render and preview

def plain_svg(data: bytes) -> bytes:
    """Expand the entities of an internal DOCTYPE (Illustrator exports) and drop it: safe parsers refuse entities."""
    m = re.search(rb"<!DOCTYPE[^\[>]*\[(.*?)\]\s*>", data, re.S)
    if not m:
        return data
    ents = dict(re.findall(rb'<!ENTITY\s+(\w+)\s+"([^"]*)"\s*>', m.group(1)))
    body = data[: m.start()] + data[m.end():]
    return re.sub(rb"&(\w+);", lambda e: ents.get(e.group(1), e.group(0)), body)


def local_candidate(source: str, data: bytes) -> bytes:
    """The candidate file copied from a local library, ready for preview and for AniCraft."""
    data = plain_svg(data)
    if source == "game-icons":
        # a white glyph on a black square: drop the square, draw the glyph in currentColor
        data = re.sub(rb'<path d="M0 0h512v512H0z"\s*/>', b"", data, count=1)
        data = re.sub(rb'fill="#fff(?:fff)?"', b'fill="currentColor"', data)
    if not re.search(rb"""(?:fill|stroke)\s*[=:]\s*["']?\s*(?!none)[\w#]""", data):   # no colour anywhere: a glyph drawn black
        data = re.sub(rb"<svg\b", b'<svg fill="currentColor"', data, count=1)
    return data


def recoloured(data: bytes, colours: dict[str, str], name: str) -> bytes:
    """An SVG with its hex colours swapped by a map, all at once: the map VectorCraft's recolor.apply takes."""
    def full(c: str) -> str:
        c = c.lower()
        return "#" + "".join(x * 2 for x in c[1:]) if len(c) == 4 else c
    swap, used = {full(k): v for k, v in colours.items()}, set()

    def one(m):
        c = full(m.group(0).decode())
        used.add(c)
        return swap.get(c, m.group(0).decode()).encode()
    data = re.sub(rb"(?<![(\w])#(?:[0-9a-fA-F]{6}|[0-9a-fA-F]{3})\b", one, data)
    if set(swap) - used:
        die(f"recolour: {', '.join(sorted(set(swap) - used))} not in {name}; its colours: {', '.join(sorted(used))}")
    return data


def svg_png(data: bytes, width: int) -> bytes:
    # a rig's pivot circles are marks for tools/vector_rig_check.py, never part of the picture
    data = re.sub(rb'<\w+\b[^>]*\bid="pivot-[^>]*?/>', b"", data)
    try:
        import cairosvg  # type: ignore
        return cairosvg.svg2png(bytestring=data, output_width=width)
    except ImportError:
        exe = shutil.which("rsvg-convert")
        if not exe:
            die("no SVG renderer: install cairosvg (pip) or rsvg-convert (librsvg)")
        return subprocess.run([exe, "-w", str(width), "-f", "png"], input=data, capture_output=True, check=True).stdout


def seen_in(data: bytes, view: dict) -> bytes:
    """A drawing as one of its scenes shows it: the parts not on the stage left out, and the camera's part of it on the frame."""
    import xml.etree.ElementTree as ET
    ET.register_namespace("", "http://www.w3.org/2000/svg")
    ET.register_namespace("xlink", "http://www.w3.org/1999/xlink")
    root = ET.fromstring(data)
    gone = {f"part-{name}" for name in view.get("without", [])}
    known = {el.get("id") for el in root.iter()}
    if gone - known:
        die(f"{view.get('scene', 'a look')}: without names no part {', '.join(sorted(x[5:] for x in gone - known))}")
    for parent in list(root.iter()):
        for el in [x for x in parent if x.get("id") in gone]:
            parent.remove(el)
    k = 100 / view.get("zoom", 100)
    w, h = W * k, H * k
    root.set("viewBox", f"{view.get('x', W / 2) - w / 2:g} {view.get('y', H / 2) - h / 2:g} {w:g} {h:g}")
    root.set("width", str(W))
    root.set("height", str(H))
    return ET.tostring(root)


def render_frame(path: Path, colours: dict[str, str] | None = None, view: dict | None = None):
    """A whole-frame drawing as it stands on its 1080×1920 artboard, or as one of its scenes shows it."""
    from PIL import Image
    data = path.read_bytes()
    if colours:
        data = recoloured(data, colours, path.name)
    if view:
        data = seen_in(data, view)
    im = Image.open(io.BytesIO(svg_png(data, W))).convert("RGBA")
    if im.size != (W, H):
        die(f"{path} is {im.width}×{im.height} at {W} wide, not a {W}×{H} frame (skills/vectorcraft-editing/SKILL.md §4)")
    return im


def scene_frame(drawing: Path, scene: str | None, colours: dict[str, str] | None = None):
    """A need's drawing (its folder vectors/N03, or another version of it as a file there) as one of the scenes it carries
    shows it; or the photo of a real subject, filling the frame."""
    from PIL import Image, ImageOps
    if drawing.is_dir():
        drawing = next((p for p in (drawing / "chosen.png", drawing / "chosen.svg") if p.is_file()), drawing / "chosen.svg")
    if not drawing.is_file():
        die(f"no {drawing}", 1)
    if drawing.suffix.lower() != ".svg":
        with Image.open(drawing) as im:
            return ImageOps.fit(im.convert("RGBA"), (W, H), Image.LANCZOS)
    pick = next((p for p in (drawing.parent / "pick.json", drawing.parent.parent / "pick.json") if p.is_file()), None)
    views = {v["scene"]: v for v in json.loads(pick.read_text(encoding="utf-8")).get("scenes") or []} if pick else {}
    if scene and views and scene not in views:
        die(f"{pick.parent.name} carries no {scene}; it carries {', '.join(views)}", 1)
    return render_frame(drawing, colours, views.get(scene))


def render_svg(path: Path, px: int, ink: str | None, colours: dict[str, str] | None = None):
    """Render a pick (an SVG, or the photo of a real subject) so that its longest visible side is px; returns an RGBA
    Pillow image trimmed to its ink."""
    from PIL import Image
    if path.suffix.lower() != ".svg":
        im = Image.open(path).convert("RGBA")
    else:
        data = plain_svg(path.read_bytes())
        if ink:
            data = data.replace(b"currentColor", ink.encode())
        if colours:
            data = recoloured(data, colours, path.name)
        im = Image.open(io.BytesIO(svg_png(data, px * 2))).convert("RGBA")
    box = im.getchannel("A").getbbox()
    if box:
        im = im.crop(box)
    im.thumbnail((px, px), Image.LANCZOS)
    if max(im.size) < px:  # thin artwork: scale its longest side up to px
        r = px / max(im.size)
        im = im.resize((max(1, round(im.width * r)), max(1, round(im.height * r))), Image.LANCZOS)
    return im


PER_PAGE = 6     # so each page is read at its size
PAGE_H = 1500


def small_font():
    from PIL import ImageFont
    try:
        return ImageFont.truetype("DejaVuSans.ttf", 18)
    except OSError:
        return ImageFont.load_default()


def cmd_preview(a):
    """The candidates of every icon, each need under the other, so that they are chosen as one family."""
    import hashlib
    from PIL import Image
    font, sheets, failed, bad = small_font(), {}, [], []
    for need, say, d in icons(a, "size", "surface"):
        if not (d / "candidates.json").is_file():
            bad.append(f"{need}: search first")
            continue
        meta = json.loads((d / "candidates.json").read_text(encoding="utf-8"))
        only = say.get("only") or [c["n"] for c in meta["candidates"]]
        cands = [c for c in meta["candidates"] if c["n"] in only]
        if gone := sorted(set(only) - {c["n"] for c in cands}):
            bad.append(f"{need}: no candidate {', '.join(map(str, gone))}; its list ends at {len(meta['candidates'])}")
            continue
        for old in d.glob("sheet*.png"):
            old.unlink()
        drawn = []
        for k in range(0, len(cands), PER_PAGE):
            page = d / ("sheet.png" if not k else f"sheet-p{k // PER_PAGE + 1}.png")
            ok = draw_sheet(need, say, d, cands[k:k + PER_PAGE], page, font)
            sheets.setdefault(need, []).append(page)
            drawn += [{"n": c["n"], "candidate": c["candidate"], "sha256": hashlib.sha256((d / c["candidate"]).read_bytes()).hexdigest()} for c in ok]
        failed += [f"{need}.{c['n']}" for c in cands if c["n"] not in {x["n"] for x in drawn}]
        (d / "candidates.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
        (d / "sheet.json").write_text(json.dumps({**{k: say.get(k) for k in ("size", "surface", "ink", "alt")}, "drawn": drawn},
                                                 ensure_ascii=False, indent=2), encoding="utf-8")
    names = [p for pages in sheets.values() for p in pages]
    if len(sheets) > 1:      # one icon is judged on its own sheet, several of them on one
        whole, pages = Path(a.dir).expanduser(), [[]]
        for b in map(Image.open, names):
            if pages[-1] and sum(x.height for x in pages[-1]) + b.height > PAGE_H:
                pages.append([])
            pages[-1].append(b)
        for old in whole.glob("sheet*.png"):
            old.unlink()
        names = []
        for k, page in enumerate(pages, 1):
            sheet, y = Image.new("RGB", (max(b.width for b in page), sum(b.height for b in page)), "#1A1225"), 0
            for b in page:
                sheet.paste(b, (0, y))
                y += b.height
            names.append(whole / ("sheet.png" if k == 1 else f"sheet-p{k}.png"))
            sheet.save(names[-1])
    if names:
        print(f"sheet: {', '.join(map(str, names))}" + (f"; could not be drawn: {', '.join(failed)}" if failed else ""))
    print("\n".join(f"FAIL {b}" for b in bad), end="\n" if bad else "")
    sys.exit(1 if bad else 0)


def draw_sheet(need: str, say: dict, d: Path, cands: list, out: Path, font) -> list:
    """One page of a need's sheet: up to PER_PAGE candidates side by side, each in the rows below. Returns the ones drawn."""
    from PIL import Image, ImageDraw, ImageFilter
    ok = []
    size, surf, alt, ink = int(say["size"]), say["surface"], say.get("alt"), say.get("ink")
    cell = max(size, 160) + 40
    rows_h = [size + 20, size + 20, size // 2 + 20] + ([size + 20] if alt else [])
    label_h = 64
    sheet = Image.new("RGB", (cell * len(cands) + 160, label_h + sum(rows_h) + 30), "#1A1225")
    dr = ImageDraw.Draw(sheet)
    dr.text((10, 8), need, fill="#F6C927", font=font)
    row_names = ["real size", "squint (blur)", "half size"] + (["second surface"] if alt else [])
    y = label_h
    for nm, h in zip(row_names, rows_h):
        dr.text((10, y + h // 2 - 9), nm, fill="#FFFDF9", font=font)
        y += h
    for i, c in enumerate(cands):
        x0 = 160 + i * cell
        lab = f"{c['n']}  {c['source']}"
        try:
            take(c, d)
            im = render_svg(d / c["candidate"], size, ink)
        except Exception as e:  # noqa: BLE001 - one broken file must not hide the others
            dr.text((x0, 8), lab, fill="#F6C927", font=font)
            dr.text((x0, 32), f"cannot draw: {type(e).__name__}"[:34], fill="#FF7A7A", font=font)
            print(f"{need}: candidate {c['n']} cannot be drawn ({type(e).__name__}: {e})")
            continue
        ok.append(c)
        dr.text((x0, 8), lab, fill="#F6C927", font=font)
        dr.text((x0, 32), (c["name"] or c["id"])[:17], fill="#FFFDF9", font=font)
        y = label_h
        # 1. real size on the surface
        bg = Image.new("RGB", (cell - 20, size), surf)
        bg.paste(im, ((bg.width - im.width) // 2, (size - im.height) // 2), im)
        sheet.paste(bg, (x0, y))
        y += rows_h[0]
        # 2. squint test
        sheet.paste(bg.filter(ImageFilter.GaussianBlur(max(2, size // 45))), (x0, y))
        y += rows_h[1]
        # 3. half size
        half = im.resize((max(1, im.width // 2), max(1, im.height // 2)), Image.LANCZOS)
        hb = Image.new("RGB", (cell - 20, size // 2), surf)
        hb.paste(half, ((hb.width - half.width) // 2, (hb.height - half.height) // 2), half)
        sheet.paste(hb, (x0, y))
        y += rows_h[2]
        # 4. second surface
        if alt:
            im2 = render_svg(d / c["candidate"], size, say["alt_ink"]) if say.get("alt_ink") else im
            ab = Image.new("RGB", (cell - 20, size), alt)
            ab.paste(im2, ((ab.width - im2.width) // 2, (size - im2.height) // 2), im2)
            sheet.paste(ab, (x0, y))
    sheet.save(out)
    return ok


# ---------------------------------------------------------------- draw, pick, board

SAID = {"scene": {"without", "x", "y", "zoom"}, "from": {"note"}, "shared-pivot": set(), "outside-pivot": set()}      # a script's lines that are no step


def numbered(script: Path) -> tuple[list[dict], list[int], dict[str, list[dict]]]:
    """The script's steps as VectorCraft takes them, each name turned into the number of the step that made it ("$N.id"), the
    line each step stands on, and the lines that are no step, by what they say."""
    steps, lines, said, names, bad = [], [], {k: [] for k in SAID}, {}, []

    def ids(v):
        if isinstance(v, dict):
            return {k: ids(x) for k, x in v.items()}
        if isinstance(v, list):
            return [ids(x) for x in v]
        if isinstance(v, str) and v.startswith("@"):
            if v[1:] not in names:
                bad.append(f"line {n}: nothing before it is named {v[1:]}")
            return names.get(v[1:], v)
        return v
    for n, raw in enumerate(script.read_text(encoding="utf-8").splitlines(), 1):
        if not raw.strip() or raw.lstrip().startswith("#"):
            continue
        try:
            d = json.loads(raw)
            if kind := next((k for k in SAID if k in d), None):
                if set(d) - {kind} - SAID[kind]:
                    bad.append(f"line {n}: a {kind} line takes only {', '.join(sorted(SAID[kind])) or 'its own value'} beside it")
                said[kind].append(d)
                continue
            step = {"command": d["command"], "params": ids(d.get("params", {}))}
        except (json.JSONDecodeError, KeyError, TypeError) as e:
            bad.append(f'line {n}: not a step {{"command": ..., "params": {{...}}}}: {type(e).__name__} {e}')
            continue
        if d.get("as"):      # a copy answers with a list of ids
            names[d["as"]] = f"${len(steps)}." + ("ids.0" if d["command"] in ("edit.duplicate", "object.transformEach") else "id")
        steps.append(step)
        lines.append(n)
    if bad:
        die(f"{script.name}, VectorCraft was not started:\n" + "\n".join(bad), 1)
    return steps, lines, said


def look(frames: dict, out: Path) -> list[Path]:
    """Frames as they are first judged, each with the same at arm's length beside it: one at half its size, more at a third, six
    a page."""
    from PIL import Image, ImageDraw
    k, per = (3, 6) if len(frames) > 1 else (2, 1)
    step, row, named, pages = W // k + W // (3 * k) + 40, H // k + 50, list(frames.items()), []
    for old in out.parent.glob(f"{out.stem}*.png"):
        old.unlink()
    for p in range(0, len(named), per):
        page = named[p:p + per]
        sheet = Image.new("RGB", (min(3, len(page)) * step + 20, -(-len(page) // 3) * row + 20), "#1A1225")
        dr, font = ImageDraw.Draw(sheet), small_font()
        for i, (name, frame) in enumerate(page):
            x, y = 20 + i % 3 * step, 20 + i // 3 * row
            for size, at in ((k, x), (3 * k, x + 10 + W // k)):
                small = frame.resize((W // size, H // size), Image.LANCZOS)
                sheet.paste(small, (at, y), small)
            dr.text((x, y + H // k + 8), name, fill="#F6C927", font=font)
        pages.append(out if not p else out.with_name(f"{out.stem}-p{p // per + 1}.png"))
        sheet.save(pages[-1])
    return pages


def cmd_draw(a):
    """One build of each drawing, from its script to the pictures it is judged on. Each is built by itself, so what stops one
    does not stop the others."""
    whole = Path(a.dir).expanduser().resolve()
    outside_repo(whole, "the drawings")
    scripts = {p.stem: p for p in sorted(whole.glob("N*/edit/N*.jsonl")) if p.stem == p.parent.parent.name}
    when = lambda p: p.stat().st_mtime if p.is_file() else 0
    asked = [x.strip() for x in a.need.split(",")] if a.need else [n for n, p in scripts.items() if when(p.with_suffix(".svg")) < when(p)]
    if gone := [n for n in asked if n not in scripts]:
        die("no script " + ", ".join(str(whole / n / "edit" / f"{n}.jsonl") for n in gone) + ": the drawing's steps, one a line (skills/vectorcraft-editing/SKILL.md §4)")
    if not asked:
        die("no script here is newer than its drawing; --need names what to draw again")
    frames, failed = {}, []
    for need in asked:
        print(f"{need}:", flush=True)
        try:
            drawn = draw(whole / need, scripts[need])
        except (SystemExit, Exception) as e:  # noqa: BLE001 - one broken drawing must not hide the others
            if not isinstance(e, SystemExit):
                print(f"{type(e).__name__}: {e}")
            drawn = {}, False
        frames.update(drawn[0])
        failed += [] if drawn[1] else [need]
    if frames:      # one drawing is judged in its folder, several of them side by side
        out = whole / "look.png" if len(asked) > 1 else whole / asked[0] / "look.png"
        print("look: " + ", ".join(map(str, look(frames, out))) + "; full size: drawing*.png in each folder")
    if failed:
        print(f"FAIL {', '.join(failed)}")
    sys.exit(1 if failed else 0)


def draw(d: Path, script: Path) -> tuple[dict, bool]:
    """A drawing's frames, and whether it passed. One that fails its check is not made the need's choice, but is still drawn, so
    that it can be looked at. An icon edited from a candidate joins its need's list instead (preview and pick go on from there)."""
    edit, need, svg = d / "edit", d.name, script.with_suffix(".svg")
    steps, lines, said = numbered(script)
    base = edited(d, said["from"]) if said["from"] else None
    given = edit / f"{need}-steps.jsonl"
    given.write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in steps), encoding="utf-8")
    ran = subprocess.run([sys.executable, str(HERE / "craft_run.py"), str(edit / f"{need}-run.jsonl"), "--", "vectorcraft-cli", "run",
                          *(["--in", str(d / base["candidate"])] if base else []), "--commands", str(given),
                          "--export", str(svg.with_suffix(".vectorcraft")), "--export", str(svg)], capture_output=True, text=True)
    given.unlink()
    at = lambda m: m.group(0) + (f", line {lines[int(m.group(1))]} of {script.name}" if int(m.group(1)) < len(lines) else "")
    print(re.sub(r"\bstep (\d+)", at, (ran.stdout + ran.stderr).strip()), flush=True)
    if ran.returncode:
        return {}, False
    if base:
        join(d, svg, base, said["from"][0]["note"])
        return {}, True
    scenes = said["scene"]
    for old in d.glob("drawing*.png"):
        old.unlink()
    frames = {f"drawing-{v['scene']}.png": render_frame(svg, view=v) for v in scenes} or {"drawing.png": render_frame(svg)}
    for name, frame in frames.items():
        frame.save(d / name)
    named = {need + (f"  {v['scene']}" if v else ""): frame for v, frame in zip(scenes or [None], frames.values())}
    shutil.rmtree(d / "rig", ignore_errors=True)
    if b'id="part-' in svg.read_bytes():
        flags = [x for key, group in (("shared-pivot", ";"), ("outside-pivot", ",")) if said[key] for x in (f"--{key}", group.join(v[key] for v in said[key]))]
        rig = subprocess.run([sys.executable, str(HERE / "vector_rig_check.py"), str(svg), "--out", str(d / "rig"), *flags], capture_output=True, text=True)
        print("\n".join(ln for ln in (rig.stdout + rig.stderr).splitlines() if not ln.startswith(("pose sheet", "split for"))).strip())
        print(f"its parts turned: {d / 'rig' / 'rig-sheet.png'}", flush=True)
        if rig.returncode:
            return named, False
    shutil.copyfile(svg, d / "chosen.svg")
    (d / "pick.json").write_text(json.dumps({"need": need, "picked": dt.date.today().isoformat(), "source": "vectorcraft", "how": "drawn",
                                             "file": "chosen.svg", "vectorcraft_file": str(svg.with_suffix(".vectorcraft")), "scenes": scenes},
                                            ensure_ascii=False, indent=2), encoding="utf-8")
    return named, True


def edited(d: Path, said: list[dict]) -> dict:
    """The candidate an icon's script starts from, with its file."""
    say = said[0]
    if len(said) > 1 or len(str(say.get("note", "")).split()) < 3:
        die('one line {"from": <the candidate\'s number>, "note": "<in a sentence, what is edited>"}', 1)
    meta = json.loads((d / "candidates.json").read_text(encoding="utf-8")) if (d / "candidates.json").is_file() else {"candidates": []}
    base = next((c for c in meta["candidates"] if c["n"] == say["from"]), None)
    if not base or "candidate" not in base:
        die(f"no candidate {say['from']} that preview has drawn in {d}", 1)
    return base


def join(d: Path, svg: Path, base: dict, note: str) -> None:
    """The edited icon beside the candidates it is picked among; edited again, it takes the same number."""
    meta = json.loads((d / "candidates.json").read_text(encoding="utf-8"))
    c = next((c for c in meta["candidates"] if c.get("how") == "edited" and c["from"]["n"] == base["n"]), None)
    if not c:
        c = {"n": len(meta["candidates"]) + 1, "source": "vectorcraft", "name": "edited in VectorCraft", "style": "edited", "page": "", "how": "edited",
             "vectorcraft_file": str(svg.with_suffix(".vectorcraft")), "from": {k: base[k] for k in ("n", "source", "id")}}
        c.update({"id": f"edited-{c['n']:02d}", "candidate": f"candidates/{c['n']:02d}-vectorcraft-edited.svg"})
        meta["candidates"].append(c)
    c["note"] = note
    shutil.copyfile(svg, d / c["candidate"])
    (d / "candidates.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"candidate {c['n']}, from {base['n']}: preview both, then pick", flush=True)


def cmd_pick(a):
    """The choices written in icons.json, each checked against the sheet it was made on."""
    import hashlib
    bad, waiting = [], []
    for need, say, d in icons(a):
        if not say.get("choose"):
            waiting.append(need)
            continue
        meta = json.loads((d / "candidates.json").read_text(encoding="utf-8")) if (d / "candidates.json").is_file() else {"candidates": []}
        shown = {x["n"]: x for x in json.loads((d / "sheet.json").read_text(encoding="utf-8"))["drawn"]} if (d / "sheet.json").is_file() else {}
        c = next((c for c in meta["candidates"] if c["n"] == say["choose"]), None)
        if not c or say["choose"] not in shown:
            bad.append(f"{need}: candidate {say['choose']} is not on its sheet (drawn: {', '.join(map(str, shown)) or 'none'}): preview it, look, then pick")
        elif hashlib.sha256((d / c["candidate"]).read_bytes()).hexdigest() != shown[say["choose"]]["sha256"]:
            bad.append(f"{need}: candidate {say['choose']} changed after its sheet was drawn: preview again, then pick")
        elif not str(say.get("why", "")).strip():
            bad.append(f"{need}: why says why this candidate was picked")
        else:
            shutil.copyfile(d / c["candidate"], d / "chosen.svg")
            rec = {"need": need, "meaning": meta["meaning"], "picked": dt.date.today().isoformat(), "why": say["why"], "rejected": say.get("rejected", ""),
                   "source": c["source"], "id": c["id"], "name": c["name"], "style": c["style"], "page": c.get("page", ""), "commit": c.get("commit", ""),
                   "file": "chosen.svg", "searches": [{k: x[k] for k in ("libs", "terms")} for x in meta["searches"]]}
            if c["source"] == "vectorcraft":
                rec.update({"how": c["how"], "from": c.get("from"), "note": c["note"], "vectorcraft_file": c["vectorcraft_file"]})
            (d / "pick.json").write_text(json.dumps(rec, ensure_ascii=False, indent=2), encoding="utf-8")
            print(f"{need}: {c['source']}:{c['id']}")
    if waiting:
        print(f"nothing chosen yet: {', '.join(waiting)}")
    print("\n".join(f"FAIL {b}" for b in bad), end="\n" if bad else "")
    sys.exit(1 if bad else 0)


def cmd_board(a):
    """Every chosen vector of the reel on one sheet, in need order, on its scene's surface and in its own colours: the
    board of gates 3 and 4. The drawings come first, a 9:16 frame at a third of its size for every scene each carries; then the
    icons, on the surface and in the ink icons.json gives them."""
    from PIL import Image, ImageDraw
    d = Path(a.dir).expanduser()
    picks = [(p, json.loads(p.read_text(encoding="utf-8"))) for p in sorted(d.glob("*/pick.json"))]
    if not picks:
        die(f"no pick.json in the folders of {d}: pick first")
    font = small_font()
    said = json.loads((d / "icons.json").read_text(encoding="utf-8")) if (d / "icons.json").is_file() else {}
    frames = [(p, rec, v) for p, rec in picks if rec.get("how") == "drawn" for v in rec.get("scenes") or [None]]
    small = [x for x in picks if x[1].get("how") != "drawn"]
    fw, fh = W // 3, H // 3
    fcols, cell, cols = min(5, len(frames)), 340, min(6, len(small))
    top = 20 + (-(-len(frames) // fcols) * (fh + 50) if frames else 0)
    sheet = Image.new("RGB", (max(fcols * (fw + 20), cols * cell) + 20,
                              top + (-(-len(small) // cols) * (cell + 50) if small else 0)), "#1A1225")
    dr = ImageDraw.Draw(sheet)
    for i, (p, rec, view) in enumerate(frames):
        x0, y0 = 20 + (i % fcols) * (fw + 20), 20 + (i // fcols) * (fh + 50)
        bg = Image.new("RGB", (W, H), "#1A1225")
        im = render_frame(p.parent / rec["file"], view=view)
        bg.paste(im, (0, 0), im)
        sheet.paste(bg.resize((fw, fh), Image.LANCZOS), (x0, y0))
        dr.text((x0, y0 + fh + 8), rec["need"] + (f"  {view['scene']}" if view else "  drawn"), fill="#F6C927", font=font)
    for i, (p, rec) in enumerate(small):
        say = said.get(rec["need"], {})
        x0, y0 = 20 + (i % cols) * cell, top + (i // cols) * (cell + 50)
        bg = Image.new("RGB", (cell - 20, cell - 20), say.get("surface", "#241A3A"))
        im = render_svg(p.parent / rec["file"], cell - 60, say.get("ink"))
        bg.paste(im, ((bg.width - im.width) // 2, (bg.height - im.height) // 2), im)
        sheet.paste(bg, (x0, y0))
        dr.text((x0, y0 + cell - 14), f"{rec['need']}  {rec['source']}", fill="#F6C927", font=font)
        dr.text((x0, y0 + cell + 8), (rec.get("name") or rec.get("id", ""))[:30], fill="#FFFDF9", font=font)
    out = Path(a.out).expanduser() if a.out else d / "board.png"
    sheet.save(out)
    print(f"board: {out} ({len(picks)} picks)")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("fetch-libs"); p.add_argument("--only")
    p.set_defaults(fn=cmd_fetch_libs)
    p = sub.add_parser("index"); p.set_defaults(fn=cmd_index)
    for name, fn in (("search", cmd_search), ("preview", cmd_preview), ("pick", cmd_pick), ("draw", cmd_draw)):
        p = sub.add_parser(name)
        p.add_argument("--dir", required=True, help="the folder of the needs' folders, <video>/vectors")
        p.add_argument("--need", help="only these, comma-separated: N03,N07")
        p.set_defaults(fn=fn)
    p = sub.add_parser("board"); p.add_argument("--dir", required=True, help="the folder of the needs' folders"); p.add_argument("--out")
    p.set_defaults(fn=cmd_board)
    a = ap.parse_args()
    if a.cmd in ("fetch-libs", "index"):      # they work on no video
        return a.fn(a)
    with record.timed(a.dir, f"vectors.py {a.cmd} {getattr(a, 'need', None) or Path(a.dir).name}"):
        a.fn(a)


if __name__ == "__main__":
    main()
