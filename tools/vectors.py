#!/usr/bin/env python3
"""Find, preview and pick open-library icons for a reel, and take in the drawings made in VectorCraft (stages 03 and 04).

The method is skills/vector-sourcing/SKILL.md. This tool only gathers,
draws and records: the choice is made by looking at the preview sheet.

  # once per environment: fetch the local libraries (pinned commits, sparse) and index them
  python3 tools/vectors.py fetch-libs
  python3 tools/vectors.py index

  # one need = one folder in the video folder
  python3 tools/vectors.py search --out <video>/vectors/N03 --need N03 \
      --meaning "الوقت ينفد" --q "hourglass,timer,deadline,clock" --libs lucide   # lists what matches there; a search in
                                                          # another library adds to the same list
  python3 tools/vectors.py preview --dir <video>/vectors/N03 --only 2,5,9 --size 240 --surface "#241A3A" [--alt "#EFE6D8"] \
      [--ink "#FFFDF9"] [--alt-ink "#1C1421"]
  (--ink and --alt-ink colour line icons drawn in currentColor on each surface; colour artwork keeps its own colours)
  (six candidates a page: sheet.png, sheet-p2.png...; sheet.json lists what was drawn, and pick takes only a candidate
   drawn there whose file has not changed since)
  python3 tools/vectors.py pick --dir <video>/vectors/N03 --choose 4 --why "..." [--rejected "..."]
  # an icon edited in VectorCraft joins the same sheet (skills/vectorcraft-editing/SKILL.md)
  python3 tools/vectors.py add --dir <video>/vectors/N03 --file <video>/vectors/N03/edit/N03.svg --from 4 --note "..."
  # a drawing: runs its script edit/N01.jsonl in VectorCraft, exports it, checks and splits its moving parts
  # (tools/vector_rig_check.py, which --shared-pivot and --outside-pivot go to), and makes it the need's choice. It is looked
  # at as exported: look.png is the frame at half size and at arm's length, drawing.png the full frame.
  # A step is {"command": ..., "params": {...}}, one a line (# starts a comment); "as": "lid" names what it makes, and "@lid"
  # is its id in any later step. A drawing that carries several scenes has a line for each, and a picture for each:
  # {"scene": "S05", "without": ["cap"], "x": 600, "y": 900, "zoom": 160}: the parts not on the stage in it, and where the
  # camera stands, in the words of tools/scene.py, if it is not on the whole frame
  python3 tools/vectors.py draw --dir <video>/vectors/N01
  python3 tools/vectors.py board --dir <video>/vectors --out <video>/vectors/board-v1.png \
      --surfaces '{"N01": "#241A3A", ...}' [--inks '{"N05": "#2E6B5E"}']   # every pick for gates 3 and 4

--libs names where to look: a library of tools/libraries.json, or iconify, openverse or wikimedia on the web. A source that
fails is reported. Each candidate carries its source and its upstream path or page, and its file is taken when it is first
drawn. board draws every pick on its scene's surface in its own colours: a drawing in
currentColor takes its need's colour from --inks, or renders as the SVG does with no colour set (black).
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


def cmd_search(a):
    """What matches the words in the libraries named, best first, added to the need's list. Looking comes after (preview)."""
    out = Path(a.out).expanduser()
    outside_repo(out, "the candidates")
    terms = [t.strip().lower() for t in a.q.split(",") if t.strip()]
    if not terms:
        die("give the search words in English, separated by commas (skills/vector-sourcing/SKILL.md §2)")
    if re.search("[\u0600-\u06ff]", a.q):
        die("search words are English (the libraries name things in English); the Arabic meaning goes in --meaning")
    libs = [x.strip() for x in a.libs.split(",") if x.strip()]
    if not libs or set(libs) - {*LIBS["local"], *WEB}:
        die("--libs takes " + "; ".join([f"{k} ({v['kind']})" for k, v in LIBS["local"].items()] + [f"{k} (web)" for k in WEB]))
    root = reels_root() / "library-src"
    global CACHE
    CACHE = reels_root() / "cache" / "web"
    idx = root / "index.jsonl"
    if set(libs) & set(LIBS["local"]) and not idx.is_file():
        die(f"no local index ({idx}): run fetch-libs and index")
    rows = [json.loads(ln) for ln in idx.read_text(encoding="utf-8").splitlines() if ln.strip()] if set(libs) & set(LIBS["local"]) else []
    found, report = [], []
    for name in libs:
        if name in WEB:
            try:
                hits = WEB[name](terms)
            except Exception as e:  # noqa: BLE001 - every failure is reported by name
                report.append(f"{name}: FAILED ({type(e).__name__}: {e})")
                continue
        else:
            lib = LIBS["local"][name]
            scored = sorted(((score(r, terms), r) for r in rows if r["lib"] == name), key=lambda x: -x[0])
            hits = [{"source": name, "id": r["id"], "name": r["name"], "style": r["style"], "commit": lib["commit"],
                     "page": f"{lib['repo']}/blob/{lib['commit']}/{urllib.parse.quote(r['path'])}", "file": str(root / name / r["path"])}
                    for m, r in scored if m >= 6]
        report.append(f"{name}: {len(hits)} for {', '.join(terms)}")
        found += hits
    listed = out / "candidates.json"
    meta = json.loads(listed.read_text(encoding="utf-8")) if listed.is_file() else {"need": a.need, "searches": [], "candidates": []}
    meta["meaning"] = a.meaning
    meta["searches"].append({"on": dt.date.today().isoformat(), "libs": libs, "terms": terms, "report": report})
    known, new = {(c["source"], c["id"]) for c in meta["candidates"]}, []
    for c in found:
        if (c["source"], c["id"]) not in known:
            known.add((c["source"], c["id"]))
            new.append({"n": len(meta["candidates"]) + len(new) + 1, **c})
    meta["candidates"] += new
    out.mkdir(parents=True, exist_ok=True)
    listed.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    print("\n".join(report))
    for c in new:
        print(f"{c['n']:>2}  {c['source']}:{c['id']}" + (f"  {c['name']}" if c["name"] not in c["id"] else ""))
    print(f"candidates: {listed}")
    sys.exit(0 if new else 1)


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


def cmd_preview(a):
    from PIL import Image, ImageDraw, ImageFilter, ImageFont
    d = Path(a.dir).expanduser()
    meta = json.loads((d / "candidates.json").read_text(encoding="utf-8"))
    cands = meta["candidates"]
    if a.only:  # a shortlist, or an edited icon beside the one it came from
        keep = {int(x) for x in a.only.split(",") if x.strip().isdigit()}
        cands = [c for c in cands if c["n"] in keep]
    if not cands:
        die("no candidates to preview")
    try:
        font = ImageFont.truetype("DejaVuSans.ttf", 18)
    except OSError:
        font = ImageFont.load_default()
    import hashlib
    pages = [cands[i:i + PER_PAGE] for i in range(0, len(cands), PER_PAGE)]
    for old in d.glob("sheet-p*.png"):  # pages of an earlier, longer sheet
        old.unlink()
    drawn, failed, names = [], [], []
    for k, page in enumerate(pages, 1):
        name = "sheet.png" if k == 1 else f"sheet-p{k}.png"
        ok, bad = draw_sheet(a, d, page, d / name, font)
        names.append(name)
        drawn += [{"n": c["n"], "candidate": c["candidate"],
                   "sha256": hashlib.sha256((d / c["candidate"]).read_bytes()).hexdigest()} for c in ok]
        failed += [c["n"] for c in bad]
    (d / "candidates.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    (d / "sheet.json").write_text(json.dumps({"pages": names, "size": a.size, "surface": a.surface, "alt": a.alt,
                                                "drawn": drawn, "failed": failed}, ensure_ascii=False, indent=2),
                                    encoding="utf-8")
    print(f"sheet: {', '.join(str(d / n) for n in names)}  ({len(drawn)} candidates drawn"
          + (f", {len(failed)} could not be drawn: {', '.join(map(str, failed))}" if failed else "")
          + f"; size {a.size} px, surface {a.surface}{', alt ' + a.alt if a.alt else ''})")


def draw_sheet(a, d: Path, cands: list, out: Path, font):
    """One page of the preview sheet: up to PER_PAGE candidates side by side, each in the rows below. Returns the
    candidates drawn and those that could not be drawn."""
    from PIL import Image, ImageDraw, ImageFilter
    ok, bad = [], []
    size, surf, alt = a.size, a.surface, a.alt
    cell = max(size, 240) + 40
    rows_h = [size + 20, size + 20, size // 2 + 20] + ([size + 20] if alt else [])
    label_h = 64
    sheet = Image.new("RGB", (cell * len(cands) + 160, label_h + sum(rows_h) + 30), "#1A1225")
    dr = ImageDraw.Draw(sheet)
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
            im = render_svg(d / c["candidate"], size, a.ink)
        except Exception as e:  # noqa: BLE001 - one broken file must not hide the others
            dr.text((x0, 8), lab, fill="#F6C927", font=font)
            dr.text((x0, 32), f"cannot draw: {type(e).__name__}"[:34], fill="#FF7A7A", font=font)
            print(f"preview: candidate {c['n']} cannot be drawn ({type(e).__name__}: {e}); leave it out")
            bad.append(c)
            continue
        ok.append(c)
        dr.text((x0, 8), lab, fill="#F6C927", font=font)
        dr.text((x0, 32), (c["name"] or c["id"])[:34], fill="#FFFDF9", font=font)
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
            im2 = render_svg(d / c["candidate"], size, a.alt_ink) if a.alt_ink else im
            ab = Image.new("RGB", (cell - 20, size), alt)
            ab.paste(im2, ((ab.width - im2.width) // 2, (size - im2.height) // 2), im2)
            sheet.paste(ab, (x0, y))
    sheet.save(out)
    return ok, bad


# ---------------------------------------------------------------- draw, add, pick, board

def numbered(script: Path) -> tuple[list[dict], list[int], list[dict]]:
    """The script's steps as VectorCraft takes them, each name turned into the number of the step that made it ("$N.id"), the
    line each step stands on, and the scenes the drawing carries."""
    steps, lines, scenes, names, bad = [], [], [], {}, []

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
            if "scene" in d:
                if set(d) - {"scene", "without", "x", "y", "zoom"}:
                    bad.append(f"line {n}: a scene takes without, x, y and zoom")
                scenes.append(d)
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
    return steps, lines, scenes


def cmd_draw(a):
    """One build of a drawing, from its script to the pictures it is judged on. A drawing that fails its check is not made the
    need's choice, but is still drawn, so that it can be looked at."""
    from PIL import Image
    d = Path(a.dir).expanduser().resolve()
    outside_repo(d, "the drawing")
    edit, need = d / "edit", d.name
    script, svg = edit / f"{need}.jsonl", edit / f"{need}.svg"
    if not script.is_file():
        die(f"no {script}: the drawing's steps, one a line (skills/vectorcraft-editing/SKILL.md §4)")
    steps, lines, scenes = numbered(script)
    given = edit / f"{need}-steps.jsonl"
    given.write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in steps), encoding="utf-8")
    ran = subprocess.run([sys.executable, str(HERE / "craft_run.py"), str(edit / f"{need}-run.jsonl"), "--", "vectorcraft-cli", "run", "--commands",
                          str(given), "--export", str(edit / f"{need}.vectorcraft"), "--export", str(svg)], capture_output=True, text=True)
    given.unlink()
    at = lambda m: m.group(0) + (f", line {lines[int(m.group(1))]} of {script.name}" if int(m.group(1)) < len(lines) else "")
    print(re.sub(r"\bstep (\d+)", at, (ran.stdout + ran.stderr).strip()))
    if ran.returncode:
        sys.exit(1)
    for old in d.glob("drawing*.png"):
        old.unlink()
    frames = {f"drawing-{v['scene']}.png": render_frame(svg, view=v) for v in scenes} or {"drawing.png": render_frame(svg)}
    k = 3 if len(frames) > 1 else 2      # each frame, and beside it the same at arm's length
    step, row = W // k + W // (3 * k) + 40, H // k + 20
    look = Image.new("RGB", (min(3, len(frames)) * step + 20, -(-len(frames) // 3) * row + 20), "#1A1225")
    for i, (name, frame) in enumerate(frames.items()):
        frame.save(d / name)
        for size, x in ((k, 20 + i % 3 * step), (3 * k, 30 + i % 3 * step + W // k)):
            small = frame.resize((W // size, H // size), Image.LANCZOS)
            look.paste(small, (x, 20 + i // 3 * row), small)
    look.save(d / "look.png")
    pictures = f"look: {d / 'look.png'}; full size: {', '.join(str(d / x) for x in frames)}"
    shutil.rmtree(d / "rig", ignore_errors=True)
    if b'id="part-' in svg.read_bytes():
        flags = [x for name in ("shared_pivot", "outside_pivot") if getattr(a, name) for x in ("--" + name.replace("_", "-"), getattr(a, name))]
        rig = subprocess.run([sys.executable, str(HERE / "vector_rig_check.py"), str(svg), "--out", str(d / "rig"), *flags], capture_output=True, text=True)
        print("\n".join(ln for ln in (rig.stdout + rig.stderr).splitlines() if not ln.startswith(("pose sheet", "split for"))).strip())
        pictures += f"; its parts turned: {d / 'rig' / 'rig-sheet.png'}"
        if rig.returncode:
            print(pictures)
            sys.exit(1)
    shutil.copyfile(svg, d / "chosen.svg")
    (d / "pick.json").write_text(json.dumps({"need": need, "picked": dt.date.today().isoformat(), "source": "vectorcraft", "how": "drawn",
                                             "file": "chosen.svg", "vectorcraft_file": str(svg.with_suffix(".vectorcraft")), "scenes": scenes},
                                            ensure_ascii=False, indent=2), encoding="utf-8")
    print(pictures)


def cmd_add(a):
    """Take an icon edited in VectorCraft into its need, beside the candidates it is picked among."""
    d = Path(a.dir).expanduser()
    src = Path(a.file).expanduser()
    if not src.is_file() or not is_svg(src.read_bytes()):
        die(f"{src} is not an SVG; export SVG from VectorCraft (skills/vectorcraft-editing/SKILL.md §5)")
    if not (src.parent / f"{src.stem}.vectorcraft").is_file():
        die(f"no {src.stem}.vectorcraft beside {src.name}: the VectorCraft file is the source and the proof (WORKFLOW.md §3.1)")
    if len(a.note.split()) < 3:
        die("--note says in a sentence what was edited")
    meta = json.loads((d / "candidates.json").read_text(encoding="utf-8"))
    base = {c["n"]: c for c in meta["candidates"]}.get(a.from_)
    if not base:
        die(f"no candidate {a.from_} to have been edited from")
    n = max((c["n"] for c in meta["candidates"]), default=0) + 1
    dest = d / "candidates" / f"{n:02d}-vectorcraft-edited.svg"
    dest.parent.mkdir(exist_ok=True)
    shutil.copyfile(src, dest)
    c = {"n": n, "source": "vectorcraft", "id": f"edited-{n:02d}", "name": "edited in VectorCraft", "style": "edited",
         "page": "", "candidate": str(dest.relative_to(d)), "how": "edited", "note": a.note,
         "vectorcraft_file": str(src.with_suffix(".vectorcraft")),
         "from": {"n": a.from_, "source": base["source"], "id": base["id"]}}
    meta["candidates"].append(c)
    (d / "candidates.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"candidate {n}: edited in VectorCraft -> {dest}; preview again before picking")


def cmd_pick(a):
    d = Path(a.dir).expanduser()
    meta = json.loads((d / "candidates.json").read_text(encoding="utf-8"))
    by_n = {c["n"]: c for c in meta["candidates"] if "candidate" in c}
    c = by_n.get(a.choose)
    if not c:
        die(f"no candidate {a.choose}; the sheet shows {sorted(by_n)}")
    import hashlib
    man = d / "sheet.json"
    if not (d / "sheet.png").is_file() or not man.is_file():
        die("preview first: a pick is made on the sheet, never from a name (skills/vector-sourcing/SKILL.md §3)")
    shown = {x["n"]: x for x in json.loads(man.read_text(encoding="utf-8")).get("drawn", [])}
    if a.choose not in shown:
        die(f"candidate {a.choose} is not drawn on sheet.png (drawn: {sorted(shown) or 'none'}): preview it, look, then pick")
    if hashlib.sha256((d / c["candidate"]).read_bytes()).hexdigest() != shown[a.choose]["sha256"]:
        die(f"candidate {a.choose} changed after sheet.png was drawn: preview again before picking")
    if not a.why.strip():
        die("--why says why this candidate was picked")
    shutil.copyfile(d / c["candidate"], d / "chosen.svg")
    rec = {"need": meta["need"], "meaning": meta["meaning"], "picked": dt.date.today().isoformat(),
           "why": a.why, "rejected": a.rejected or "", "source": c["source"], "id": c["id"], "name": c["name"], "style": c["style"],
           "page": c.get("page", ""), "commit": c.get("commit", ""), "file": "chosen.svg",
           "searches": [{k: x[k] for k in ("libs", "terms")} for x in meta["searches"]]}
    if c["source"] == "vectorcraft":
        rec.update({"how": c["how"], "from": c.get("from"), "note": c["note"], "vectorcraft_file": c["vectorcraft_file"]})
    (d / "pick.json").write_text(json.dumps(rec, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"picked {c['source']}:{c['id']} -> {d / 'chosen.svg'}")


def cmd_board(a):
    """Every chosen vector of the reel on one sheet, in need order, on its scene's surface and in its own colours: the
    board of gates 3 and 4. The drawings come first, a 9:16 frame at a third of its size for every scene each carries; then the
    icons, one in currentColor in its need's colour from --inks, or rendered with none set."""
    from PIL import Image, ImageDraw, ImageFont
    d = Path(a.dir).expanduser()
    picks = [(p, json.loads(p.read_text(encoding="utf-8"))) for p in sorted(d.glob("*/pick.json"))]
    if not picks:
        die(f"no pick.json in the folders of {d}: pick first")
    try:
        font = ImageFont.truetype("DejaVuSans.ttf", 18)
    except OSError:
        font = ImageFont.load_default()
    frames = [(p, rec, v) for p, rec in picks if rec.get("how") == "drawn" for v in rec.get("scenes") or [None]]
    icons = [x for x in picks if x[1].get("how") != "drawn"]
    fw, fh = W // 3, H // 3
    fcols, cell, cols = min(5, len(frames)), a.size + 40, min(6, len(icons))
    top = 20 + (-(-len(frames) // fcols) * (fh + 50) if frames else 0)
    sheet = Image.new("RGB", (max(fcols * (fw + 20), cols * cell) + 20,
                              top + (-(-len(icons) // cols) * (cell + 50) if icons else 0)), "#1A1225")
    dr = ImageDraw.Draw(sheet)
    for i, (p, rec, view) in enumerate(frames):
        x0, y0 = 20 + (i % fcols) * (fw + 20), 20 + (i // fcols) * (fh + 50)
        bg = Image.new("RGB", (W, H), (a.surfaces or {}).get(rec["need"], a.surface))
        im = render_frame(p.parent / rec["file"], view=view)
        bg.paste(im, (0, 0), im)
        sheet.paste(bg.resize((fw, fh), Image.LANCZOS), (x0, y0))
        dr.text((x0, y0 + fh + 8), rec["need"] + (f"  {view['scene']}" if view else "  drawn"), fill="#F6C927", font=font)
    for i, (p, rec) in enumerate(icons):
        x0, y0 = 20 + (i % cols) * cell, top + (i // cols) * (cell + 50)
        bg = Image.new("RGB", (cell - 20, cell - 20), (a.surfaces or {}).get(rec["need"], a.surface))
        im = render_svg(p.parent / rec["file"], a.size - 20, (a.inks or {}).get(rec["need"]))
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
    p = sub.add_parser("search")
    p.add_argument("--out", required=True); p.add_argument("--need", required=True)
    p.add_argument("--meaning", required=True); p.add_argument("--q", required=True)
    p.add_argument("--libs", required=True, help="where to look, comma-separated: libraries of libraries.json, iconify, openverse, wikimedia")
    p.set_defaults(fn=cmd_search)
    p = sub.add_parser("preview")
    p.add_argument("--dir", required=True); p.add_argument("--size", type=int, default=480)
    p.add_argument("--surface", default="#241A3A"); p.add_argument("--alt"); p.add_argument("--ink", default="#FFFDF9")
    p.add_argument("--alt-ink", default="#1C1421")
    p.add_argument("--only", help="comma-separated candidate numbers to draw")
    p.set_defaults(fn=cmd_preview)
    p = sub.add_parser("pick")
    p.add_argument("--dir", required=True); p.add_argument("--choose", type=int, required=True)
    p.add_argument("--why", required=True); p.add_argument("--rejected")
    p.set_defaults(fn=cmd_pick)
    p = sub.add_parser("add")
    p.add_argument("--dir", required=True); p.add_argument("--file", required=True)
    p.add_argument("--from", dest="from_", type=int, required=True, help="the candidate number it started from")
    p.add_argument("--note", required=True); p.set_defaults(fn=cmd_add)
    p = sub.add_parser("draw"); p.add_argument("--dir", required=True)
    p.add_argument("--shared-pivot"); p.add_argument("--outside-pivot"); p.set_defaults(fn=cmd_draw)
    p = sub.add_parser("board"); p.add_argument("--dir", required=True, help="the folder of the needs' folders"); p.add_argument("--out")
    p.add_argument("--size", type=int, default=300); p.add_argument("--surface", default="#241A3A")
    p.add_argument("--surfaces", type=json.loads, help='JSON: {"N01": "#EFE6D8", ...} a surface per need')
    p.add_argument("--inks", type=json.loads, help='JSON: {"N05": "#2E6B5E", ...} a colour for a need drawn in currentColor')
    p.set_defaults(fn=cmd_board)
    a = ap.parse_args()
    if a.cmd in ("fetch-libs", "index"):      # they work on no video
        return a.fn(a)
    folder = Path(getattr(a, "dir", None) or a.out)
    with record.timed(folder, f"vectors.py {a.cmd} {folder.name}"):
        a.fn(a)


if __name__ == "__main__":
    main()
