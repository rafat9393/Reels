#!/usr/bin/env python3
"""Find, preview and pick open-licence vectors for a reel (stage 02, stages/02-vectors/STAGE.md).

The method is skills/vector-sourcing/SKILL.md; the licence rules are rules/LICENSES.md. This tool only gathers,
draws and records: the choice is made by looking at the preview sheet.

  # once per environment: fetch the local libraries (pinned commits, sparse) and index them
  python3 tools/vectors.py fetch-libs --root ~/reels
  python3 tools/vectors.py index --root ~/reels

  # the registry first: was this meaning picked before?
  python3 tools/vectors.py lookup "ساعة, hourglass, time"

  # one need = one folder in the video folder
  python3 tools/vectors.py search --root ~/reels --out <video>/vectors/N03 --need N03 \
      --meaning "الوقت ينفد" --q "hourglass,timer,deadline,clock" [--online] [--per-lib 4] [--max 24]
  python3 tools/vectors.py preview --dir <video>/vectors/N03 --size 520 --surface "#0F071C" --alt "#F2DEC8" \
      [--ink "#FFFDF9"] [--alt-ink "#1C1421"] [--with <video>/vectors/N01/chosen.svg]
  (--ink and --alt-ink colour line icons drawn in currentColor on each surface; colour artwork keeps its own colours)
  python3 tools/vectors.py pick --dir <video>/vectors/N03 --choose 4 --why "..." \
      --rejected "1: line weight too thin at 520 px; 2: ..." [--registry assets/registry.jsonl]
  python3 tools/vectors.py credits --video <video>        # writes <video>/vectors/credits.md
  python3 tools/vectors.py board --video <video> --out <video>/vectors/board-v1.png \
      [--surfaces '{"N02": "#F2DEC8"}']                    # every pick on one sheet for gate 2

Local libraries and their licences: tools/libraries.json. Online sources (Iconify, Openverse, Wikimedia Commons)
are tried only with --online and only when the network reaches them; a source that fails is reported, never
skipped silently. Every candidate carries its source, its upstream path or page, its author when known and its
licence; a candidate whose licence is not on the allow list of rules/LICENSES.md is dropped and listed.
SVG rendering needs cairosvg (pip) or rsvg-convert; Pillow draws the sheet.
"""
from __future__ import annotations

import argparse
import datetime as dt
import html
import io
import json
import re
import shutil
import subprocess
import sys
import urllib.parse
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
LIBS = json.loads((HERE / "libraries.json").read_text(encoding="utf-8"))
UA = "reels-vector-search/1.0 (open-licence asset search)"

# rules/LICENSES.md §1: what may enter a reel. Keys are normalised licence ids.
ALLOWED = {
    "mit": False, "isc": False, "apache-2.0": False, "cc0": False, "pdm": False, "public domain": False,
    "cc-by": True, "cc-by-4.0": True, "cc-by-3.0": True, "cc-by-2.5": True, "cc-by-2.0": True,
}  # value: attribution required


def norm_licence(s: str) -> str:
    s = (s or "").strip().lower().replace("_", "-").replace(" ", "-")
    s = s.replace("creative-commons-attribution", "cc-by").replace("attribution", "cc-by")
    if s in ("cc0-1.0", "cc-zero", "cc0"):
        return "cc0"
    if s in ("pd", "pdm", "public-domain", "publicdomain", "pd-self", "pd-user", "pd-old"):
        return "public domain"
    if s in ("apache2", "apache-2", "apache-license-2.0", "apache-2.0"):
        return "apache-2.0"
    m = re.fullmatch(r"cc-by-?(\d\.\d)?", s)
    if m:
        return f"cc-by-{m.group(1)}" if m.group(1) else "cc-by"
    return s


def licence_ok(lic: str) -> tuple[bool, bool]:
    n = norm_licence(lic)
    if n in ALLOWED:
        return True, ALLOWED[n]
    return False, False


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
            print(f"ok      {name} {lib['commit'][:12]} ({n} svg, {lib['licence']})")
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


def index_library(name: str, base: Path) -> list[dict]:
    lib = LIBS["local"][name]
    rows = []

    def add(path: Path, ident: str, title: str, style: str, tags: list[str]):
        rows.append({"lib": name, "id": ident, "name": title, "style": style,
                     "tags": sorted({t.lower() for t in tags if t}), "path": str(path.relative_to(base)),
                     "licence": lib["licence"]})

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
    name = entry["name"].lower().replace("-", " ").replace("_", " ")
    words = set(name.split())
    best = 0
    for t in terms:
        s = 0
        if t == name:
            s = 12
        elif t in words:
            s = 9
        elif t in name:
            s = 6
        if t in entry["tags"]:
            s = max(s, 7)
        elif any(t in tag for tag in entry["tags"]):
            s = max(s, 3)
        best += s
    return best


def http_json(url: str, timeout: int = 25):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def http_bytes(url: str, timeout: int = 40) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def strip_html(s: str) -> str:
    return html.unescape(re.sub(r"<[^>]+>", "", s or "")).strip()


def online_iconify(terms, per):
    out = []
    for t in terms:
        d = http_json("https://api.iconify.design/search?" + urllib.parse.urlencode({"query": t, "limit": max(per * 3, 32)}))
        cols = d.get("collections", {})
        for full in d.get("icons", [])[: per * 3]:
            prefix, name = full.split(":", 1)
            c = cols.get(prefix, {})
            lic = c.get("license", {})
            out.append({"source": "iconify", "id": full, "name": name, "style": c.get("name", prefix),
                        "licence": lic.get("spdx") or lic.get("title", "unknown"), "licence_url": lic.get("url", ""),
                        "author": (c.get("author") or {}).get("name", ""),
                        "page": f"https://icon-sets.iconify.design/{prefix}/{name}/",
                        "download": f"https://api.iconify.design/{prefix}/{name}.svg", "term": t})
    return out


def online_openverse(terms, per):
    out = []
    for t in terms:
        q = urllib.parse.urlencode({"q": t, "extension": "svg", "license": "cc0,pdm,by", "page_size": per})
        d = http_json("https://api.openverse.org/v1/images/?" + q)
        for r in d.get("results", []):
            ver = r.get("license_version") or ""
            lic = r.get("license", "")
            lic = "pdm" if lic == "pdm" else ("cc0" if lic == "cc0" else f"cc-{lic}-{ver}".rstrip("-"))
            out.append({"source": "openverse", "id": r.get("id", ""), "name": r.get("title", ""), "style": r.get("provider", ""),
                        "licence": lic, "licence_url": r.get("license_url", ""), "author": r.get("creator", ""),
                        "page": r.get("foreign_landing_url", ""), "download": r.get("url", ""),
                        "attribution_text": r.get("attribution", ""), "term": t})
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
                                                       "iiprop": "url|extmetadata", "titles": "|".join(titles)}))
        for page in info.get("query", {}).get("pages", {}).values():
            ii = (page.get("imageinfo") or [{}])[0]
            m = ii.get("extmetadata", {})
            val = lambda k: (m.get(k) or {}).get("value", "")
            out.append({"source": "wikimedia", "id": page.get("title", ""), "name": page.get("title", "").removeprefix("File:"),
                        "style": "commons", "licence": val("License") or val("LicenseShortName") or "unknown",
                        "licence_url": val("LicenseUrl"), "author": strip_html(val("Artist")),
                        "page": ii.get("descriptionurl", ""), "download": ii.get("url", ""), "term": t})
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
                found.append({"source": name, "id": r["id"], "name": r["name"], "style": r["style"], "licence": lib["licence"],
                              "licence_url": lib["licence_url"], "author": f"{name} contributors",
                              "page": f"{lib['repo']}/blob/{lib['commit']}/{urllib.parse.quote(r['path'])}", "file": str(root / name / r["path"]),
                              "commit": lib["commit"]})
    else:
        report.append(f"local index missing ({idx}); run fetch-libs and index")

    if a.online:
        for label, fn in (("iconify", online_iconify), ("openverse", online_openverse), ("wikimedia", online_wikimedia)):
            try:
                res = fn(terms, a.per_lib)
                report.append(f"{label}: {len(res)} result(s)")
                found += res
            except Exception as e:  # noqa: BLE001 - every failure is reported by name
                report.append(f"{label}: FAILED ({type(e).__name__}: {e})")

    kept, dropped = [], []
    for c in found:
        ok, attr = licence_ok(c["licence"])
        if not ok:
            dropped.append(f"{c['source']}:{c['id']} ({c['licence']})")
            continue
        c["attribution_required"] = attr
        kept.append(c)
    kept = kept[: a.max]
    for i, c in enumerate(kept, 1):
        safe = re.sub(r"[^\w.-]+", "_", f"{c['source']}-{c['id']}")[:80]
        dest = cand_dir / f"{i:02d}-{safe}.svg"
        try:
            if "file" in c:
                shutil.copyfile(c["file"], dest)
            else:
                data = http_bytes(c["download"])
                if b"<svg" not in data[:4000]:
                    raise ValueError("not an SVG")
                dest.write_bytes(data)
            c["n"], c["candidate"] = i, str(dest.relative_to(out))
        except Exception as e:  # noqa: BLE001
            c["n"], c["error"] = i, f"{type(e).__name__}: {e}"
    meta = {"need": a.need, "meaning": a.meaning, "terms": terms, "searched": dt.date.today().isoformat(),
            "report": report, "dropped_for_licence": dropped, "candidates": kept}
    (out / "candidates.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    print("\n".join(report))
    if dropped:
        print(f"dropped for licence ({len(dropped)}): " + "; ".join(dropped[:12]) + (" ..." if len(dropped) > 12 else ""))
    for c in kept:
        flag = f"  ERROR {c['error']}" if "error" in c else ""
        print(f"{c['n']:>2}  {c['source']}:{c['id']}  [{c['licence']}{', attribution' if c['attribution_required'] else ''}]{flag}")
    print(f"candidates: {out / 'candidates.json'}")
    sys.exit(0 if any("candidate" in c for c in kept) else 1)


# ---------------------------------------------------------------- render and preview

def render_svg(path: Path, px: int, ink: str | None):
    """Render an SVG so that its longest visible side is px; returns an RGBA Pillow image trimmed to its ink."""
    from PIL import Image
    data = path.read_bytes()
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


def cmd_preview(a):
    from PIL import Image, ImageDraw, ImageFilter, ImageFont
    d = Path(a.dir).expanduser()
    meta = json.loads((d / "candidates.json").read_text(encoding="utf-8"))
    cands = [c for c in meta["candidates"] if "candidate" in c]
    if not cands:
        die("no candidates to preview")
    try:
        font = ImageFont.truetype("DejaVuSans.ttf", 18)
    except OSError:
        font = ImageFont.load_default()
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
        im = render_svg(d / c["candidate"], size, a.ink)
        lab = f"{c['n']}  {c['source']}  {c['licence']}"
        dr.text((x0, 8), lab, fill="#F6C927", font=font)
        dr.text((x0, 32), (c["name"] or c["id"])[:34], fill="#FFFDF9", font=font)
        y = label_h
        # 1. phone frame at 1/3 scale, with the safe area of rules/REELS-FORMAT.md §2
        ph = Image.new("RGB", (phone_w, phone_h), surf)
        pd = ImageDraw.Draw(ph)
        pd.rectangle([80 // 3, 288 // 3, 940 // 3, 1480 // 3], outline="#6E6A75")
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
    out = d / "sheet.png"
    sheet.save(out)
    print(f"sheet: {out}  ({len(cands)} candidates, size {size} px, surface {surf}{', alt ' + alt if alt else ''})")


# ---------------------------------------------------------------- pick, credits, lookup

def cmd_pick(a):
    d = Path(a.dir).expanduser()
    meta = json.loads((d / "candidates.json").read_text(encoding="utf-8"))
    by_n = {c["n"]: c for c in meta["candidates"] if "candidate" in c}
    c = by_n.get(a.choose)
    if not c:
        die(f"no candidate {a.choose}; the sheet shows {sorted(by_n)}")
    ok, attr = licence_ok(c["licence"])
    if not ok:
        die(f"licence {c['licence']!r} is not allowed (rules/LICENSES.md §1)")
    if not (d / "sheet.png").is_file():
        die("preview first: a pick is made on the sheet, never from a name (skills/vector-sourcing/SKILL.md §4)")
    if len(a.why.split()) < 4 or not a.rejected.strip():
        die("--why says in a sentence why it wins, and --rejected says why each other candidate lost")
    shutil.copyfile(d / c["candidate"], d / "chosen.svg")
    rec = {"need": meta["need"], "meaning": meta["meaning"], "terms": meta["terms"], "picked": dt.date.today().isoformat(),
           "why": a.why, "rejected": a.rejected, "source": c["source"], "id": c["id"], "name": c["name"], "style": c["style"],
           "licence": c["licence"], "licence_url": c.get("licence_url", ""), "attribution_required": attr,
           "author": c.get("author", ""), "page": c.get("page", ""), "commit": c.get("commit", ""),
           "attribution_text": c.get("attribution_text", ""), "file": "chosen.svg"}
    (d / "pick.json").write_text(json.dumps(rec, ensure_ascii=False, indent=2), encoding="utf-8")
    if a.registry:
        reg = Path(a.registry)
        entry = {k: rec[k] for k in ("meaning", "terms", "source", "id", "name", "style", "licence", "page", "commit", "picked", "why")}
        entry["status"] = "picked"
        with reg.open("a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")
    print(f"picked {c['source']}:{c['id']} [{c['licence']}{', attribution required' if attr else ''}] -> {d / 'chosen.svg'}")


def cmd_credits(a):
    v = Path(a.video).expanduser()
    picks = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(v.glob("vectors/*/pick.json"))]
    lines = ["# مصادر الرسوم ورخصها", "", "| الحاجة | المعنى | المصدر | العنصر | الرخصة | الإسناد مطلوب | الصفحة |", "|---|---|---|---|---|---|---|"]
    attrib = []
    for p in picks:
        lines.append(f"| {p['need']} | {p['meaning']} | {p['source']} | {p['name']} | {p['licence']} | "
                     f"{'نعم' if p['attribution_required'] else 'لا'} | {p['page']} |")
        if p["attribution_required"]:
            attrib.append(p.get("attribution_text") or f"\"{p['name']}\" by {p['author'] or 'unknown'}, {p['licence']}, {p['page']}")
    lines += ["", "## نص الإسناد للوصف", ""] + ([f"- {t}" for t in attrib] or ["لا عنصر يطلب إسنادًا."])
    out = v / "vectors" / "credits.md"
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"credits: {out} ({len(picks)} picks, {len(attrib)} need attribution)")


def cmd_board(a):
    """Every chosen vector of the reel on one sheet, in need order, on its surface: gate 2's board."""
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
        dr.text((x0, y0 + cell - 14), f"{rec['need']}  {rec['source']}  {rec['licence']}", fill="#F6C927", font=font)
        dr.text((x0, y0 + cell + 8), (rec["name"] or rec["id"])[:30], fill="#FFFDF9", font=font)
    out = Path(a.out).expanduser() if a.out else v / "vectors" / "board.png"
    sheet.save(out)
    print(f"board: {out} ({len(picks)} picks)")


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
            print(f"{e.get('status')}  {e['source']}:{e['id']}  «{e.get('meaning')}»  {e['licence']}  {e.get('picked')}  {e.get('why', '')[:80]}")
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
    p.add_argument("--online", action="store_true"); p.add_argument("--per-lib", type=int, default=4)
    p.add_argument("--max", type=int, default=24); p.set_defaults(fn=cmd_search)
    p = sub.add_parser("preview")
    p.add_argument("--dir", required=True); p.add_argument("--size", type=int, default=480)
    p.add_argument("--surface", default="#0F071C"); p.add_argument("--alt"); p.add_argument("--ink", default="#FFFDF9")
    p.add_argument("--alt-ink", default="#1C1421")
    p.add_argument("--with", dest="with_", action="append"); p.set_defaults(fn=cmd_preview)
    p = sub.add_parser("pick")
    p.add_argument("--dir", required=True); p.add_argument("--choose", type=int, required=True)
    p.add_argument("--why", required=True); p.add_argument("--rejected", required=True); p.add_argument("--registry")
    p.set_defaults(fn=cmd_pick)
    p = sub.add_parser("credits"); p.add_argument("--video", required=True); p.set_defaults(fn=cmd_credits)
    p = sub.add_parser("board"); p.add_argument("--video", required=True); p.add_argument("--out")
    p.add_argument("--size", type=int, default=300); p.add_argument("--surface", default="#0F071C")
    p.add_argument("--ink", default="#FFFDF9")
    p.add_argument("--surfaces", type=json.loads, help='JSON: {"N01": "#F2DEC8", ...} a surface per need')
    p.set_defaults(fn=cmd_board)
    p = sub.add_parser("lookup"); p.add_argument("terms"); p.add_argument("--registry", default=str(REPO / "assets" / "registry.jsonl"))
    p.set_defaults(fn=cmd_lookup)
    a = ap.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()
