#!/usr/bin/env python3
"""Find, preview and pick open-library vectors for a reel (stages 03 and 04, stages/03-vectors/STAGE.md and stages/04-vectorcraft/STAGE.md).

The method is skills/vector-sourcing/SKILL.md. This tool only gathers,
draws and records: the choice is made by looking at the preview sheet.

  # once per environment: fetch the local libraries (pinned commits, sparse) and index them
  python3 tools/vectors.py fetch-libs --root ~/reels
  python3 tools/vectors.py index --root ~/reels

  # the registry first: was this meaning picked before?
  python3 tools/vectors.py lookup "ساعة, hourglass, time"

  # one need = one folder in the video folder
  python3 tools/vectors.py search --root ~/reels --out <video>/vectors/N03 --need N03 \
      --meaning "الوقت ينفد" --q "hourglass,timer,deadline,clock" [--per-lib 4] [--max 30] \
      [--local-only --why "<reason>"]   # the web is searched by default
  python3 tools/vectors.py preview --dir <video>/vectors/N03 --size 800 --surface "#241A3A" --alt "#EFE6D8" \
      [--ink "#FFFDF9"] [--alt-ink "#1C1421"] [--with <video>/vectors/N01/chosen.svg] [--only 2,5,9] [--out-name sheet.png]
  (a quick look at all candidates first: --size 240 --out-name sheet-all.png; then the full sheet for the shortlist: --only)
  (--ink and --alt-ink colour line icons drawn in currentColor on each surface; colour artwork keeps its own colours)
  (six candidates a page, --per-page: sheet.png, sheet-p2.png..., so each page is read at its size; sheet.json lists
   what was drawn, and pick takes only a candidate drawn on sheet.png whose file has not changed since)
  python3 tools/vectors.py pick --dir <video>/vectors/N03 --choose 4 --why "..." \
      --rejected "1: line weight too thin at 520 px; 2: ..." [--registry assets/registry.jsonl]
  # a candidate edited or drawn in VectorCraft joins the same sheet (skills/vectorcraft-editing/SKILL.md)
  python3 tools/vectors.py add --dir <video>/vectors/N03 --file <video>/vectors/N03/edit/N03.svg \
      --how edited --from 4 --note "recoloured to the reel, the left pan split off to tip"   # or --how drawn
  python3 tools/vectors.py board --video <video> --out <video>/vectors/board-v1.png \
      [--surfaces '{"N02": "#EFE6D8"}']                    # every pick on one sheet for gates 3 and 4

Local libraries: tools/libraries.json. The web (Iconify, Openverse, Wikimedia Commons) is searched with them on every
search; --local-only skips it only with a written reason, and a web source that fails is reported, never skipped
silently. Candidates are taken in turn from each source, so no library crowds out the others. Every candidate
carries its source and its upstream path or page. The sheet labels each candidate with its detail (shapes and
colours in the SVG): the pick goes by quality, not by simplicity (skills/vector-sourcing/SKILL.md §5).
board also checks the reel's picks (board-check.txt, exit 1 on FAIL): all picks from one source, or a need searched
without the web and without a reason, FAIL. Needs whose web search failed everywhere are a report line, for gate 3.
There are no warnings (Rafat, 2026-12-21): which library wins is decided on the sheet, by quality.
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
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
LIBS = json.loads((HERE / "libraries.json").read_text(encoding="utf-8"))
UA = "reels-vector-search/1.0 (open vector search)"

def die(msg: str, code: int = 2):
    print("vectors: " + msg, file=sys.stderr)
    sys.exit(code)


def outside_repo(p: Path, what: str):
    if p.resolve().is_relative_to(REPO.resolve()):
        die(f"{what} stays outside the repository (WORKFLOW.md §2): {p}")


# ---------------------------------------------------------------- fetch and index the local libraries

def git(args: list[str], cwd: Path) -> None:
    r = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError(f"git {' '.join(args)}: {r.stderr.strip()[-400:]}")


def cmd_fetch_libs(a):
    root = Path(a.root).expanduser() / "library-src"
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


def _split_camel(s: str) -> list[str]:
    return [w.lower() for w in re.findall(r"[A-Z]?[a-z]+|[A-Z]+(?![a-z])|\d+", s)]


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
    elif name == "open-peeps":
        for style in lib["styles"]:
            for s in sorted(base.glob(f"Flat Assets/{style}/*.svg")):
                add(s, f"{style}/{s.stem}", s.stem, style.lower(),
                    ["person", "people", "character", "human", "hand drawn", style.lower()])
    elif name == "open-doodles":
        for s in sorted(base.glob("web/assets/images/open-doodles/svg/*.svg")):
            words = [w for w in _split_camel(s.stem) if w != "doodle"]
            add(s, s.stem, " ".join(words), "doodle", words + ["person", "people", "character", "doodle", "hand drawn"])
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
    root = Path(a.root).expanduser() / "library-src"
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
    """GET with the cache, and up to two retries when a source answers 429 or 503 (its Retry-After, at most 30 s)."""
    import hashlib
    import time
    hit = CACHE / hashlib.sha256(url.encode()).hexdigest() if CACHE else None
    if hit and hit.is_file() and time.time() - hit.stat().st_mtime < CACHE_DAYS * 86400:
        return hit.read_bytes()
    for attempt in range(3):
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                data = r.read()
            break
        except urllib.error.HTTPError as e:
            if e.code not in (429, 503) or attempt == 2:
                raise
            wait = e.headers.get("Retry-After", "")
            time.sleep(min(30.0, float(wait) if wait.replace(".", "", 1).isdigit() else 5.0 * (attempt + 1)))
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


def online_iconify(terms, per):
    out = []
    for t in terms:
        d = http_json("https://api.iconify.design/search?" + urllib.parse.urlencode({"query": t, "limit": max(per * 3, 32)}))
        cols = d.get("collections", {})
        for full in d.get("icons", [])[: per * 3]:
            prefix, name = full.split(":", 1)
            c = cols.get(prefix, {})
            out.append({"source": "iconify", "id": full, "name": name, "style": c.get("name", prefix),
                        "page": f"https://icon-sets.iconify.design/{prefix}/{name}/",
                        "download": f"https://api.iconify.design/{prefix}/{name}.svg", "term": t})
    return out


def online_openverse(terms, per):
    out = []
    for t in terms:
        q = urllib.parse.urlencode({"q": t, "extension": "svg", "page_size": per})
        d = http_json("https://api.openverse.org/v1/images/?" + q)
        for r in d.get("results", []):
            out.append({"source": "openverse", "id": r.get("id", ""), "name": r.get("title", ""), "style": r.get("provider", ""),
                        "page": r.get("foreign_landing_url", ""), "download": r.get("url", ""), "term": t})
    return out


def online_wikimedia(terms, per):
    out, api = [], "https://commons.wikimedia.org/w/api.php?"
    for t in terms:
        s = http_json(api + urllib.parse.urlencode({"action": "query", "format": "json", "list": "search", "srnamespace": 6,
                                                    "srsearch": f"{t} filemime:image/svg+xml", "srlimit": per}))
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


def cmd_search(a):
    out = Path(a.out).expanduser()
    outside_repo(out, "the candidates")
    terms = [t.strip().lower() for t in a.q.split(",") if t.strip()]
    if len(terms) < 3:
        die("give at least 3 search words from different angles (skills/vector-sourcing/SKILL.md §3)")
    if re.search("[\u0600-\u06ff]", a.q):
        die("search words are English (the libraries name things in English); the Arabic meaning goes in --meaning")
    root = Path(a.root).expanduser() / "library-src"
    global CACHE
    CACHE = Path(a.root).expanduser() / "cache" / "web"
    idx = root / "index.jsonl"
    cand_dir = out / "candidates"
    cand_dir.mkdir(parents=True, exist_ok=True)
    found, report = [], []

    if idx.is_file():
        rows = [json.loads(l) for l in idx.read_text(encoding="utf-8").splitlines() if l.strip()]
        libs = a.libs.split(",") if a.libs else list(LIBS["local"])
        for name in libs:
            lib = LIBS["local"][name]
            hits = sorted(((score(r, terms), r) for r in rows if r["lib"] == name), key=lambda x: -x[0])
            hits = [r for s, r in hits if s >= 6][: a.per_lib]
            report.append(f"{name}: {len(hits)} candidate(s)" if hits else f"{name}: no result for {', '.join(terms)}")
            for r in hits:
                found.append({"source": name, "id": r["id"], "name": r["name"], "style": r["style"],
                              "page": f"{lib['repo']}/blob/{lib['commit']}/{urllib.parse.quote(r['path'])}", "file": str(root / name / r["path"]),
                              "commit": lib["commit"]})
    else:
        report.append(f"local index missing ({idx}); run fetch-libs and index")

    if a.local_only and not (a.why and len(a.why.split()) >= 3):
        die("--local-only needs --why with the reason the web is left out of this need")
    web = f"skipped: {a.why}" if a.local_only else "tried"
    if not a.local_only:
        for label, fn in (("iconify", online_iconify), ("openverse", online_openverse), ("wikimedia", online_wikimedia)):
            try:
                res = fn(terms, a.per_lib)
                report.append(f"{label}: {len(res)} result(s)")
                found += res
            except Exception as e:  # noqa: BLE001 - every failure is reported by name
                report.append(f"{label}: FAILED ({type(e).__name__}: {e})")

    # in turn from each source (the best hit of every source first), so the first libraries never crowd out the rest
    by_src: dict[str, list[dict]] = {}
    for c in found:
        by_src.setdefault(c["source"], []).append(c)
    kept = []
    for i in range(max((len(v) for v in by_src.values()), default=0)):
        kept += [v[i] for v in by_src.values() if i < len(v)]
    kept = kept[: a.max]
    for i, c in enumerate(kept, 1):
        safe = re.sub(r"[^\w.-]+", "_", f"{c['source']}-{c['id']}")[:80]
        dest = cand_dir / f"{i:02d}-{safe}.svg"
        try:
            data = local_candidate(c["source"], Path(c["file"]).read_bytes()) if "file" in c else http_bytes(c["download"])
            if not is_svg(data):
                raise ValueError("not an SVG (its root element is not <svg>)")
            dest.write_bytes(data)
            c["n"], c["candidate"] = i, str(dest.relative_to(out))
        except Exception as e:  # noqa: BLE001
            c["n"], c["error"] = i, f"{type(e).__name__}: {e}"
    meta = {"need": a.need, "meaning": a.meaning, "terms": terms, "searched": dt.date.today().isoformat(),
            "web": web, "report": report, "candidates": kept}
    (out / "candidates.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    print("\n".join(report))
    for c in kept:
        flag = f"  ERROR {c['error']}" if "error" in c else ""
        print(f"{c['n']:>2}  {c['source']}:{c['id']}{flag}")
    print(f"candidates: {out / 'candidates.json'}")
    sys.exit(0 if any("candidate" in c for c in kept) else 1)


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
    elif source == "open-doodles":
        # each doodle sits on a 1024x768 canvas rectangle that renders white: drop it
        data = re.sub(rb'<rect[^>]*x="0" y="0" width="1024" height="768"[^>]*?(?:/>|>\s*</rect>|>)', b"", data, count=1)
    return data


def render_svg(path: Path, px: int, ink: str | None):
    """Render an SVG so that its longest visible side is px; returns an RGBA Pillow image trimmed to its ink."""
    from PIL import Image
    data = plain_svg(path.read_bytes())
    if ink:
        data = data.replace(b"currentColor", ink.encode())
    big = px * 2
    png = None
    try:
        import cairosvg  # type: ignore
        png = cairosvg.svg2png(bytestring=data, output_width=big)
    except ImportError:
        exe = shutil.which("rsvg-convert")
        if not exe:
            die("no SVG renderer: install cairosvg (pip) or rsvg-convert (librsvg)")
        png = subprocess.run([exe, "-w", str(big), "-f", "png"], input=data, capture_output=True, check=True).stdout
    im = Image.open(io.BytesIO(png)).convert("RGBA")
    box = im.getchannel("A").getbbox()
    if box:
        im = im.crop(box)
    im.thumbnail((px, px), Image.LANCZOS)
    if max(im.size) < px:  # thin artwork: scale its longest side up to px
        r = px / max(im.size)
        im = im.resize((max(1, round(im.width * r)), max(1, round(im.height * r))), Image.LANCZOS)
    return im


def detail(path: Path) -> tuple[int, int]:
    """Shapes and colours drawn in an SVG: a rough measure of how finished it is, printed under each candidate."""
    t = path.read_text(encoding="utf-8", errors="replace")
    shapes = len(re.findall(r"<(?:path|circle|ellipse|rect|polygon|polyline|line)\b", t))
    colours = {c.lower() for c in re.findall(r"#[0-9a-fA-F]{6}\b|#[0-9a-fA-F]{3}\b", t)}
    return shapes, len(colours) + len(re.findall(r"<(?:linear|radial)Gradient\b", t))


def cmd_preview(a):
    from PIL import Image, ImageDraw, ImageFilter, ImageFont
    d = Path(a.dir).expanduser()
    meta = json.loads((d / "candidates.json").read_text(encoding="utf-8"))
    cands = [c for c in meta["candidates"] if "candidate" in c]
    if a.only:  # a shortlist after a quick look at all of them (skills/vector-sourcing/SKILL.md §4)
        keep = {int(x) for x in a.only.split(",") if x.strip().isdigit()}
        cands = [c for c in cands if c["n"] in keep]
    if not cands:
        die("no candidates to preview")
    try:
        font = ImageFont.truetype("DejaVuSans.ttf", 18)
    except OSError:
        font = ImageFont.load_default()
    import hashlib
    per = max(1, a.per_page)
    pages = [cands[i:i + per] for i in range(0, len(cands), per)]
    stem, ext = Path(a.out_name).stem, Path(a.out_name).suffix or ".png"
    for old in d.glob(f"{stem}-p*{ext}"):  # pages of an earlier, longer sheet
        old.unlink()
    drawn, failed, names = [], [], []
    for k, page in enumerate(pages, 1):
        name = a.out_name if k == 1 else f"{stem}-p{k}{ext}"
        ok, bad = draw_sheet(a, d, page, d / name, font)
        names.append(name)
        drawn += [{"n": c["n"], "candidate": c["candidate"],
                   "sha256": hashlib.sha256((d / c["candidate"]).read_bytes()).hexdigest()} for c in ok]
        failed += [c["n"] for c in bad]
    (d / f"{stem}.json").write_text(json.dumps({"pages": names, "size": a.size, "surface": a.surface, "alt": a.alt,
                                                "drawn": drawn, "failed": failed}, ensure_ascii=False, indent=2),
                                    encoding="utf-8")
    print(f"sheet: {', '.join(str(d / n) for n in names)}  ({len(drawn)} candidates drawn"
          + (f", {len(failed)} could not be drawn: {', '.join(map(str, failed))}" if failed else "")
          + f"; size {a.size} px, surface {a.surface}{', alt ' + a.alt if a.alt else ''})")


def draw_sheet(a, d: Path, cands: list, out: Path, font):
    """One page of the preview sheet: up to --per-page candidates side by side, each in the rows below. Returns the
    candidates drawn and those that could not be drawn."""
    from PIL import Image, ImageDraw, ImageFilter
    ok, bad = [], []
    size, surf, alt = a.size, a.surface, a.alt
    phone_w, phone_h = 1080 // 3, 1920 // 3
    cell = max(size, phone_w) + 40
    rows_h = [phone_h + 20, size + 20, size + 20, size // 2 + 20] + ([size + 20] if alt else [])
    label_h = 64
    W, H = cell * len(cands) + 160, label_h + sum(rows_h) + 30
    sheet = Image.new("RGB", (W, H), "#1A1225")
    dr = ImageDraw.Draw(sheet)
    row_names = ["in the 9:16 frame", "real size", "squint (blur)", "half size"] + (["second surface"] if alt else [])
    y = label_h
    for nm, h in zip(row_names, rows_h):
        dr.text((10, y + h // 2 - 9), nm, fill="#FFFDF9", font=font)
        y += h
    neighbours = [render_svg(Path(p), size // 3, a.ink) for p in a.with_ or []]
    for i, c in enumerate(cands):
        x0 = 160 + i * cell
        lab = f"{c['n']}  {c['source']}"
        try:
            im = render_svg(d / c["candidate"], size, a.ink)
        except Exception as e:  # noqa: BLE001 - one broken file must not hide the others
            dr.text((x0, 8), lab, fill="#F6C927", font=font)
            dr.text((x0, 32), f"cannot draw: {type(e).__name__}"[:34], fill="#FF7A7A", font=font)
            print(f"preview: candidate {c['n']} cannot be drawn ({type(e).__name__}: {e}); leave it out")
            bad.append(c)
            continue
        ok.append(c)
        sh, co = detail(d / c["candidate"])
        dr.text((x0, 8), f"{lab}  ·  {sh} shapes, {co} colours", fill="#F6C927", font=font)
        dr.text((x0, 32), (c["name"] or c["id"])[:34], fill="#FFFDF9", font=font)
        y = label_h
        # 1. phone frame at 1/3 scale, with the safe area of rules/REELS-FORMAT.md §2
        ph = Image.new("RGB", (phone_w, phone_h), surf)
        pd = ImageDraw.Draw(ph)
        pd.rectangle([150 // 3, 220 // 3, 930 // 3, 1480 // 3], outline="#6E6A75")
        small = im.resize((max(1, im.width // 3), max(1, im.height // 3)), Image.LANCZOS)
        ph.paste(small, ((phone_w - small.width) // 2, int(phone_h * 0.42) - small.height // 2), small)
        nx = 10
        for nb in neighbours:  # elements already picked for the same scene, at the same 1/3 scale
            ph.paste(nb, (nx, phone_h - nb.height - 20), nb)
            nx += nb.width + 10
        sheet.paste(ph, (x0, y))
        y += rows_h[0]
        # 2. real size on the surface
        bg = Image.new("RGB", (cell - 20, size), surf)
        bg.paste(im, ((bg.width - im.width) // 2, (size - im.height) // 2), im)
        sheet.paste(bg, (x0, y))
        y += rows_h[1]
        # 3. squint test
        sheet.paste(bg.filter(ImageFilter.GaussianBlur(max(2, size // 45))), (x0, y))
        y += rows_h[2]
        # 4. half size
        half = im.resize((max(1, im.width // 2), max(1, im.height // 2)), Image.LANCZOS)
        hb = Image.new("RGB", (cell - 20, size // 2), surf)
        hb.paste(half, ((hb.width - half.width) // 2, (hb.height - half.height) // 2), half)
        sheet.paste(hb, (x0, y))
        y += rows_h[3]
        # 5. second surface
        if alt:
            im2 = render_svg(d / c["candidate"], size, a.alt_ink) if a.alt_ink else im
            ab = Image.new("RGB", (cell - 20, size), alt)
            ab.paste(im2, ((ab.width - im2.width) // 2, (size - im2.height) // 2), im2)
            sheet.paste(ab, (x0, y))
    sheet.save(out)
    return ok, bad


# ---------------------------------------------------------------- pick, lookup

def cmd_add(a):
    """Put a vector edited or drawn in VectorCraft among the need's candidates, so it is previewed and picked like the rest."""
    d = Path(a.dir).expanduser()
    meta = json.loads((d / "candidates.json").read_text(encoding="utf-8"))
    src = Path(a.file).expanduser()
    if not src.is_file() or not is_svg(src.read_bytes()):
        die(f"{src} is not an SVG; export SVG from VectorCraft (skills/vectorcraft-editing/SKILL.md §4)")
    if not (src.parent / f"{src.stem}.vectorcraft").is_file():
        die(f"no {src.stem}.vectorcraft beside {src.name}: the VectorCraft file is the source and the proof (WORKFLOW.md §3.1)")
    base = None
    if a.how == "edited":
        base = {c["n"]: c for c in meta["candidates"]}.get(a.from_)
        if not base:
            die("--how edited needs --from <the candidate number it was edited from>")
    if len(a.note.split()) < 3:
        die("--note says in a sentence what was edited or drawn")
    n = max((c["n"] for c in meta["candidates"]), default=0) + 1
    dest = d / "candidates" / f"{n:02d}-vectorcraft-{a.how}.svg"
    dest.parent.mkdir(exist_ok=True)
    shutil.copyfile(src, dest)
    c = {"n": n, "source": "vectorcraft", "id": f"{a.how}-{n:02d}", "name": f"{a.how} in VectorCraft", "style": a.how,
         "page": "", "candidate": str(dest.relative_to(d)), "how": a.how, "note": a.note,
         "vectorcraft_file": str(src.with_suffix(".vectorcraft"))}
    if base:
        c["from"] = {"n": a.from_, "source": base["source"], "id": base["id"]}
    meta["candidates"].append(c)
    (d / "candidates.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"candidate {n}: {a.how} in VectorCraft -> {dest}; preview again before picking")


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
        die("preview first: a pick is made on the sheet, never from a name (skills/vector-sourcing/SKILL.md §4)")
    shown = {x["n"]: x for x in json.loads(man.read_text(encoding="utf-8")).get("drawn", [])}
    if a.choose not in shown:
        die(f"candidate {a.choose} is not drawn on sheet.png (drawn: {sorted(shown) or 'none'}): preview it, look, then pick")
    if hashlib.sha256((d / c["candidate"]).read_bytes()).hexdigest() != shown[a.choose]["sha256"]:
        die(f"candidate {a.choose} changed after sheet.png was drawn: preview again before picking")
    if len(a.why.split()) < 4 or not a.rejected.strip():
        die("--why says in a sentence why it wins, and --rejected says why each other candidate lost")
    shutil.copyfile(d / c["candidate"], d / "chosen.svg")
    rec = {"need": meta["need"], "meaning": meta["meaning"], "terms": meta["terms"], "picked": dt.date.today().isoformat(),
           "why": a.why, "rejected": a.rejected, "source": c["source"], "id": c["id"], "name": c["name"], "style": c["style"],
           "page": c.get("page", ""), "commit": c.get("commit", ""), "file": "chosen.svg",
           "web": meta.get("web", "not recorded"), "sources_seen": sorted({x["source"] for x in by_n.values()})}
    if c["source"] == "vectorcraft":
        rec.update({"how": c["how"], "from": c.get("from"), "note": c["note"], "vectorcraft_file": c["vectorcraft_file"]})
    (d / "pick.json").write_text(json.dumps(rec, ensure_ascii=False, indent=2), encoding="utf-8")
    if a.registry:
        reg = Path(a.registry)
        entry = {k: rec[k] for k in ("meaning", "terms", "source", "id", "name", "style", "page", "commit", "picked", "why")}
        entry["status"] = "picked"
        with reg.open("a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")
    print(f"picked {c['source']}:{c['id']} -> {d / 'chosen.svg'}")


def cmd_board(a):
    """Every chosen vector of the reel on one sheet, in need order, on its surface: the board of gates 3 and 4."""
    from PIL import Image, ImageDraw, ImageFont
    v = Path(a.video).expanduser()
    picks = [(p, json.loads(p.read_text(encoding="utf-8"))) for p in sorted(v.glob("vectors/*/pick.json"))]
    if not picks:
        die("no pick.json under vectors/: pick first")
    try:
        font = ImageFont.truetype("DejaVuSans.ttf", 18)
    except OSError:
        font = ImageFont.load_default()
    cell, cols = a.size + 40, min(6, len(picks))
    rows = -(-len(picks) // cols)
    sheet = Image.new("RGB", (cols * cell + 20, rows * (cell + 50) + 20), "#1A1225")
    dr = ImageDraw.Draw(sheet)
    for i, (p, rec) in enumerate(picks):
        x0, y0 = 20 + (i % cols) * cell, 20 + (i // cols) * (cell + 50)
        surf = (a.surfaces or {}).get(rec["need"], a.surface)
        bg = Image.new("RGB", (cell - 20, cell - 20), surf)
        im = render_svg(p.parent / rec["file"], a.size - 20, a.ink)
        bg.paste(im, ((bg.width - im.width) // 2, (bg.height - im.height) // 2), im)
        sheet.paste(bg, (x0, y0))
        dr.text((x0, y0 + cell - 14), f"{rec['need']}  {rec['source']}", fill="#F6C927", font=font)
        dr.text((x0, y0 + cell + 8), (rec["name"] or rec["id"])[:30], fill="#FFFDF9", font=font)
    out = Path(a.out).expanduser() if a.out else v / "vectors" / "board.png"
    sheet.save(out)
    # the reel's picks: quality across libraries and the web, not the first library's simplest drawings
    fails = []
    # a vector edited in VectorCraft counts as its library's; a drawn one as VectorCraft's
    srcs = [(rec.get("from") or {}).get("source") or rec["source"] for _, rec in picks]
    top = max(set(srcs), key=srcs.count)
    if len(picks) >= 3 and len(set(srcs)) == 1:
        fails.append(f"FAIL one library: all {len(picks)} picks come from {top}; search every library and the web and "
                     "pick the best drawing for each need (skills/vector-sourcing/SKILL.md §5)")
    web_failed = 0
    for p, rec in picks:
        meta = json.loads((p.parent / "candidates.json").read_text(encoding="utf-8")) if (p.parent / "candidates.json").is_file() else {}
        web = meta.get("web", "")
        if web != "tried" and not web.startswith("skipped:"):
            fails.append(f"FAIL {rec['need']}: searched without the web; search again (the web is on by default)")
        elif web == "tried":
            lines = [r for r in meta.get("report", []) if r.split(":")[0] in ("iconify", "openverse", "wikimedia")]
            if lines and all("FAILED" in r for r in lines):
                web_failed += 1
    rep = [f"board: {out} ({len(picks)} picks from {len(set(srcs))} source(s): "
           + ", ".join(f"{s} {srcs.count(s)}" for s in sorted(set(srcs))) + ")"]
    if web_failed:
        rep.append(f"web search failed everywhere for {web_failed} need(s): say so at gate 3")
    rep += [*fails, f"Result: {'FAIL' if fails else 'PASS'} ({len(fails)} fail)"]
    (out.parent / "board-check.txt").write_text("\n".join(rep) + "\n", encoding="utf-8")
    print("\n".join(rep))
    sys.exit(1 if fails else 0)


def cmd_lookup(a):
    reg = Path(a.registry)
    if not reg.is_file():
        print("registry empty")
        return
    terms = [t.strip().lower() for t in re.split("[,،]", a.terms) if t.strip()]
    n = 0
    for line in reg.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        e = json.loads(line)
        hay = " ".join([e.get("meaning", ""), e.get("name", ""), " ".join(e.get("terms", []))]).lower()
        if any(t in hay for t in terms):
            n += 1
            print(f"{e.get('status')}  {e['source']}:{e['id']}  «{e.get('meaning')}»  {e.get('picked')}  {e.get('why', '')[:80]}")
    if not n:
        print("no earlier pick matches; start a search")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("fetch-libs"); p.add_argument("--root", default="~/reels"); p.add_argument("--only")
    p.set_defaults(fn=cmd_fetch_libs)
    p = sub.add_parser("index"); p.add_argument("--root", default="~/reels"); p.set_defaults(fn=cmd_index)
    p = sub.add_parser("search")
    p.add_argument("--root", default="~/reels"); p.add_argument("--out", required=True); p.add_argument("--need", required=True)
    p.add_argument("--meaning", required=True); p.add_argument("--q", required=True); p.add_argument("--libs")
    p.add_argument("--local-only", action="store_true", help="leave the web out of this need; needs --why")
    p.add_argument("--why", help="the reason for --local-only")
    p.add_argument("--per-lib", type=int, default=4)
    p.add_argument("--max", type=int, default=30); p.set_defaults(fn=cmd_search)
    p = sub.add_parser("preview")
    p.add_argument("--dir", required=True); p.add_argument("--size", type=int, default=480)
    p.add_argument("--surface", default="#241A3A"); p.add_argument("--alt"); p.add_argument("--ink", default="#FFFDF9")
    p.add_argument("--alt-ink", default="#1C1421")
    p.add_argument("--with", dest="with_", action="append")
    p.add_argument("--only", help="comma-separated candidate numbers: the shortlist to draw in full")
    p.add_argument("--out-name", default="sheet.png", help="file name in --dir (sheet-all.png for the quick look)")
    p.add_argument("--per-page", type=int, default=6,
                   help="candidates on one page; more go on <name>-p2.png, -p3.png... so each page is read at its size")
    p.set_defaults(fn=cmd_preview)
    p = sub.add_parser("pick")
    p.add_argument("--dir", required=True); p.add_argument("--choose", type=int, required=True)
    p.add_argument("--why", required=True); p.add_argument("--rejected", required=True); p.add_argument("--registry")
    p.set_defaults(fn=cmd_pick)
    p = sub.add_parser("add")
    p.add_argument("--dir", required=True); p.add_argument("--file", required=True)
    p.add_argument("--how", choices=["edited", "drawn"], required=True)
    p.add_argument("--from", dest="from_", type=int, help="the candidate number an edited vector started from")
    p.add_argument("--note", required=True); p.set_defaults(fn=cmd_add)
    p = sub.add_parser("board"); p.add_argument("--video", required=True); p.add_argument("--out")
    p.add_argument("--size", type=int, default=300); p.add_argument("--surface", default="#241A3A")
    p.add_argument("--ink", default="#FFFDF9")
    p.add_argument("--surfaces", type=json.loads, help='JSON: {"N01": "#EFE6D8", ...} a surface per need')
    p.set_defaults(fn=cmd_board)
    p = sub.add_parser("lookup"); p.add_argument("terms"); p.add_argument("--registry", default=str(REPO / "assets" / "registry.jsonl"))
    p.set_defaults(fn=cmd_lookup)
    a = ap.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()
