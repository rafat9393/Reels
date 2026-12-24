#!/usr/bin/env python3
"""The reel's icons, from the open libraries and the web (stage 03), and its drawings, built in VectorCraft (stage 04). The choice is
always made by looking.

  python3 tools/vectors.py search  <video>                # what matches the words of each icon, by number
  python3 tools/vectors.py preview <video>                # the likely ones of each at their real size: vectors/sheet.png
  python3 tools/vectors.py pick    <video>                # the choices
  python3 tools/vectors.py inspect <video> N03 4          # what candidate 4 of N03 holds: its shapes, ids and colours
  python3 tools/vectors.py draw    <video>                # the drawings and edited icons from their scripts: vectors/look.png
  python3 tools/vectors.py board   <video> --version 1    # every choice on vectors/board-v1.png, for gates 3 and 4

Each works on all it finds, or on what --need N03,N07 names, and what stops one need does not stop the others.

ICONS: vectors/icons.json, which the executor writes and adds to:
  {"N03": {"meaning": "...", "q": "word,word", "libs": "lucide", "size": 96, "surface": "#rrggbb", "ink": "#rrggbb",
           "only": [2, 5, 9], "choose": 5, "why": "...", "rejected": "..."}, "N07": {...}}
  search   q and libs: libraries of tools/libraries.json, or iconify, openverse or wikimedia. A changed q or libs adds to the list
  preview  size (px on the frame), surface (the colour of what carries the icon), ink (the colour of an icon drawn in currentColor;
           colour artwork keeps its own), "alt" and "alt_ink" for a second surface, and only (without it, the whole list)
  pick     choose, why and rejected; it takes only a candidate drawn in the last preview, unchanged since
A photo of a real subject: its files in vectors/N05/candidates/, and in icons.json "photos": {"a.jpg": "<the page it is from>", ...}
in place of q and libs. FAIL: a photo with fewer pixels than its size.

DRAWINGS: vectors/N01/edit/N01.jsonl, a step a line (# starts a comment): {"command": ..., "params": {...}}. "as": "shape" names what a
step makes ("as": ["a", "b"] for several), and "@shape" is its id in any later step. draw builds the scripts newer than their drawing,
or whose icons are; exports each, checks and splits its moving parts (part-<name>, pivot-<name>), draws it in AniCraft too, and makes
it the need's choice.
  Pictures as exported: look.png (the image the drawing is made over, the drawing, its outlines over the image, and the two at arm's
  length), in the drawing's folder, or in vectors/ for several at once (look-p2.png...); drawing.png at full size; rig/rig-sheet.png,
  every part turned about its pivot. A part of the frame larger: tools/images.py grid --at.
  FAIL: a drawing with no image in images/ (tools/images.py), or with an image for a scene that its script does not name; a step or
  parameter VectorCraft does not have; text, a raster image or a filter in the drawing; whatever AniCraft draws otherwise than
  VectorCraft, both side by side in arrived.png; two pivots at one point, a pivot off its part, a child with none or with one
  outside its parent.
  Lines that are no step:
    {"scene": "S05", "without": ["inner"], "x": 600, "y": 900, "zoom": 160}   one for each scene of a drawing that carries several,
        each with its picture: the parts not on the stage in it, and where the camera stands (as in tools/scene.py)
    {"shared-pivot": "one,two"}     parts that truly turn about one joint
    {"outside-pivot": "three"}      parts that turn about a point off themselves
    {"from": 4, "note": "..."}   first in an icon's script: the candidate it opens instead of a new document, and what is edited. The
        edited icon joins its need's candidates; preview and pick go on from there

Once per environment (install_tools.sh runs them): vectors.py fetch-libs, vectors.py index.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import re
import shutil
from pathlib import Path

from lib import paths, record

SAYS = {"meaning", "q", "libs", "photos", "size", "surface", "ink", "alt", "alt_ink", "only", "choose", "why", "rejected"}
# a script's lines that are no step, and what each may hold beside its own value
SAID = {"scene": {"without", "x", "y", "zoom"}, "from": {"note"}, "shared-pivot": set(), "outside-pivot": set()}
SAME = 0.0005      # of the frame: about 32×32 px of a drawing may differ between VectorCraft and AniCraft
PER_PAGE, PAGE_H = 6, 1500      # so that each sheet is read at its size


def load(file: Path, otherwise=None):
    return json.loads(file.read_text(encoding="utf-8")) if file.is_file() else otherwise


def save(file: Path, what) -> None:
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(json.dumps(what, ensure_ascii=False, indent=2), encoding="utf-8")


def sha(file: Path) -> str:
    return hashlib.sha256(file.read_bytes()).hexdigest()


def each(jobs: list[tuple[str, object]]) -> int:
    """Runs each need's job by itself, and says which ones stopped."""
    failed = []
    for need, job in jobs:
        try:
            job()
        except paths.Fail as e:
            print(f"FAIL {need}: {e}", flush=True)
            failed.append(need)
    return 1 if failed else 0


# ---------- the icons ----------

class Icon:
    """What icons.json says of one need, and its folder."""

    def __init__(self, folder: Path, need: str, say: dict):
        self.need, self.say, self.dir = need, say, folder / need
        self.listed = self.dir / "candidates.json"
        self.meta = load(self.listed) or {"need": need, "searches": [], "candidates": []}

    def wants(self, *keys: str) -> None:
        if missing := [k for k in keys if self.say.get(k) in (None, "")]:
            raise paths.Fail(f"no {', '.join(missing)} in icons.json")

    def candidate(self, n) -> dict | None:
        return next((c for c in self.meta["candidates"] if c["n"] == n), None)

    def add(self, found: list[dict]) -> list[dict]:
        """The ones its list does not hold yet, numbered."""
        known, new = {(c["source"], c["id"]) for c in self.meta["candidates"]}, []
        for c in found:
            if (c["source"], c["id"]) not in known:
                known.add((c["source"], c["id"]))
                new.append({"n": len(self.meta["candidates"]) + len(new) + 1, **c})
        self.meta["candidates"] += new
        return new


def icons(video: Path, need: str | None) -> list[Icon]:
    """The icons asked for, or all of icons.json."""
    file = video / "vectors" / "icons.json"
    said = load(file)
    if not said:
        raise paths.Fail(f"no {file}: the reel's icons, each with its meaning, its words and where to look (skills/icon-sourcing/SKILL.md)")
    asked = paths.needs(need) or list(said)
    bad = [f"{n}: not in {file.name}" for n in asked if n not in said]
    bad += [f"{n}: takes no {k}, only {', '.join(sorted(SAYS))}" for n in asked if n in said for k in said[n] if k not in SAYS]
    if bad:
        raise paths.Fail(f"{file}\n" + "\n".join(bad))
    return [Icon(file.parent, n, said[n]) for n in asked]


def split(text: str) -> list[str]:
    return [x.strip().lower() for x in text.split(",") if x.strip()]


def search(video: Path, a) -> int:
    from lib import libraries

    def one(icon: Icon) -> None:
        icon.wants("meaning", *(() if icon.say.get("photos") else ("q", "libs")))
        icon.meta["meaning"] = icon.say["meaning"]
        print(f"{icon.need}  {icon.say['meaning']}")
        for name, page in (icon.say.get("photos") or {}).items():
            if not (icon.dir / "candidates" / name).is_file():
                raise paths.Fail(f"no photo {icon.dir / 'candidates' / name}")
            for c in icon.add([{"source": "photo", "id": name, "name": Path(name).stem, "style": "photo", "page": page, "candidate": f"candidates/{name}"}]):
                print(f"  {c['n']} {name}")
        terms = split(icon.say.get("q", ""))
        if re.search("[\u0600-\u06ff]", icon.say.get("q", "")):
            raise paths.Fail("search words are English, as the libraries name things; the Arabic meaning goes in meaning")
        for name in split(icon.say.get("libs", "")):
            if name not in libraries.LOCAL and name not in libraries.WEB:
                raise paths.Fail(f"libs takes no {name}, only " + "; ".join([f"{k} ({v['kind']})" for k, v in libraries.LOCAL.items()] + [f"{k} (web)" for k in libraries.WEB]))
            if any(name in s["libs"] and s["terms"] == terms for s in icon.meta["searches"]):
                print(f"  {name}: searched for these words before")
                continue
            try:
                hits = libraries.search(name, terms)
            except (OSError, ValueError, KeyError) as e:      # a web source; the others go on
                print(f"  {name}: FAILED ({type(e).__name__}: {e})")
                continue
            new = icon.add(hits)
            icon.meta["searches"].append({"on": dt.date.today().isoformat(), "libs": [name], "terms": terms})
            print(f"  {name}, {len(hits)}: " + ", ".join(f"{c['n']} {c['id']}" + (f" ({c['name']})" if c["name"] not in c["id"] else "") for c in new))
        save(icon.listed, icon.meta)
        if not icon.meta["candidates"]:
            raise paths.Fail("nothing found: other words, or another library")
    return each([(i.need, lambda i=i: one(i)) for i in icons(video, a.need)])


def take(c: dict, folder: Path) -> Path:
    """The candidate's own file, copied from its library or downloaded when it is not there."""
    from lib import libraries, svg
    if "candidate" not in c or not (folder / c["candidate"]).is_file():
        if "file" not in c and "download" not in c:
            raise ValueError(f"{folder / c['candidate']} is missing: draw its script again")
        data = libraries.as_candidate(c["source"], Path(c["file"]).read_bytes()) if "file" in c else libraries.get(c["download"])
        if not svg.is_svg(data):
            raise ValueError("not an SVG (its root element is not <svg>)")
        name = re.sub(r"[^\w.-]+", "_", f"{c['source']}-{c['id']}")[:80]
        dest = folder / "candidates" / f"{c['n']:02d}-{name}.svg"
        dest.parent.mkdir(exist_ok=True)
        dest.write_bytes(data)
        c["candidate"] = str(dest.relative_to(folder))
    return folder / c["candidate"]


def pixels(file: Path) -> int:
    """The longest side of what a photo shows."""
    from PIL import Image
    with Image.open(file) as im:
        box = im.convert("RGBA").getchannel("A").getbbox() or (0, 0, 0, 0)
    return max(box[2] - box[0], box[3] - box[1])


def on(im, ground: str, w: int, h: int):
    """A picture in the middle of a surface."""
    from PIL import Image
    out = Image.new("RGB", (w, h), ground)
    out.paste(im, ((w - im.width) // 2, (h - im.height) // 2), im)
    return out


def edge(im, ground: str, w: int, h: int):
    """Where a cut-out begins on its middle row, three times its size: a halo of its old background shows here."""
    from PIL import Image
    y = im.height // 2
    x = next((x for x in range(im.width) if im.getpixel((x, y))[3] > 127), 0)
    left, top = max(0, x - w // 6), max(0, y - h // 6)
    return on(im.crop((left, top, left + w // 3, top + h // 3)).resize((w // 3 * 3, h // 3 * 3), Image.NEAREST), ground, w, h)


def views(im, say: dict, size: int, w: int, second, photo: bool) -> list[tuple[str, object]]:
    """How a candidate is judged: on what carries it, blurred, at half its size, on a second surface, and at the edge of a cut-out."""
    from PIL import Image, ImageFilter
    real = on(im, say["surface"], w, size)
    half = im.resize((max(1, im.width // 2), max(1, im.height // 2)), Image.LANCZOS)
    return [("real size", real), ("squint", real.filter(ImageFilter.GaussianBlur(max(2, size // 45)))), ("half size", on(half, say["surface"], w, size // 2)),
            *([("second surface", on(second() if say.get("alt_ink") else im, say["alt"], w, size))] if say.get("alt") else []),
            *([("edge ×3", edge(im, say["surface"], w, size))] if photo and im.getextrema()[3][0] < 128 else [])]


def candidates_sheet(icon: Icon, cands: list[dict]) -> tuple[object, list[dict]]:
    """Candidates side by side, each in the rows it is judged by. Answers with the sheet and those that could be drawn."""
    from PIL import Image, ImageDraw
    from lib import sheets, svg
    say, size = icon.say, int(icon.say["size"])
    photos = any(c["source"] == "photo" for c in cands)
    shown = min(size, 480) if photos else size      # a photo may be as large as the frame
    w, ok, named = max(shown, 160) + 20, [], set()
    height = 70 + shown * 2 + shown // 2 + 60 + (shown + 20) * (bool(say.get("alt")) + photos)
    sheet = Image.new("RGB", (160 + len(cands) * (w + 20), height), sheets.BACK)
    draw, write = ImageDraw.Draw(sheet), lambda x, y, text, colour: draw.text((x, y), sheets.fit_text(draw, text, w, 16), fill=colour, font=sheets.font(16))
    write(10, 8, icon.need, sheets.NAME)
    for i, c in enumerate(cands):
        x, y = 160 + i * (w + 20), 70
        write(x, 8, f"{c['n']}  {c['source']}", sheets.NAME)
        try:
            file = take(c, icon.dir)
            rows = views(svg.trimmed(file, shown, say.get("ink")), say, shown, w, lambda: svg.trimmed(file, shown, say["alt_ink"]), c["source"] == "photo")
        except (OSError, ValueError, KeyError, paths.Fail) as e:      # one broken file must not hide the others
            write(x, 32, f"cannot be drawn: {type(e).__name__}", sheets.BAD)
            print(f"{icon.need}: candidate {c['n']} cannot be drawn ({type(e).__name__}: {e})")
            continue
        small = c["source"] == "photo" and pixels(file) < size
        write(x, 32, f"{pixels(file)} px, shown at {size}" if c["source"] == "photo" else c["name"] or c["id"], sheets.BAD if small else sheets.PLAIN)
        for name, picture in rows:
            if name not in named:
                named.add(name)
                write(10, y + picture.height // 2 - 9, name, sheets.PLAIN)
            sheet.paste(picture, (x, y))
            y += picture.height + 20
        ok.append(c)
    return sheet, ok


def preview(video: Path, a) -> int:
    """The candidates of every icon, each need under the other, so that they are chosen as one family."""
    from lib import sheets
    blocks, made = [], []

    def one(icon: Icon) -> None:
        icon.wants("size", "surface")
        if not icon.meta["candidates"]:
            raise paths.Fail("search first")
        only = icon.say.get("only") or [c["n"] for c in icon.meta["candidates"]]
        cands = [c for c in icon.meta["candidates"] if c["n"] in only]
        if gone := sorted(set(only) - {c["n"] for c in cands}):
            raise paths.Fail(f"no candidate {', '.join(map(str, gone))}; its list ends at {len(icon.meta['candidates'])}")
        mine = [candidates_sheet(icon, cands[k:k + PER_PAGE]) for k in range(0, len(cands), PER_PAGE)]
        made.append(sheets.stack([s for s, _ in mine], icon.dir / "sheet.png", PAGE_H))
        blocks.extend(s for s, _ in mine)
        save(icon.listed, icon.meta)
        save(icon.dir / "sheet.json", {**{k: icon.say.get(k) for k in ("size", "surface", "ink", "alt")},
                                       "drawn": [{"n": c["n"], "candidate": c["candidate"], "sha256": sha(icon.dir / c["candidate"])} for _, ok in mine for c in ok]})
    failed = each([(i.need, lambda i=i: one(i)) for i in icons(video, a.need)])
    if made:      # one icon is judged on its own sheet, several of them on one
        whole = sheets.stack(blocks, video / "vectors" / "sheet.png", PAGE_H) if len(made) > 1 else made[0]
        print(f"sheet: {', '.join(map(str, whole))}")
    return failed


def pick(video: Path, a) -> int:
    """The choices written in icons.json, each checked against the sheet it was made on."""
    from PIL import Image
    from lib import svg
    waiting = []

    def one(icon: Icon) -> None:
        n = icon.say.get("choose")
        if not n:
            return waiting.append(icon.need)
        c, shown = icon.candidate(n), {x["n"]: x["sha256"] for x in (load(icon.dir / "sheet.json") or {"drawn": []})["drawn"]}
        if not c or n not in shown:
            raise paths.Fail(f"candidate {n} is not on its sheet (drawn: {', '.join(map(str, shown)) or 'none'}): preview it, look, then pick")
        file = icon.dir / c["candidate"]
        if sha(file) != shown[n]:
            raise paths.Fail(f"candidate {n} changed after its sheet was drawn: preview again, then pick")
        icon.wants("why")
        for old in ("chosen.svg", "chosen.png"):
            (icon.dir / old).unlink(missing_ok=True)
        if c["source"] == "photo":
            if pixels(file) < int(icon.say["size"]):
                raise paths.Fail(f"the photo has {pixels(file)} px and is shown at {icon.say['size']}: a larger one")
            Image.open(file).save(icon.dir / "chosen.png")
        else:
            (icon.dir / "chosen.svg").write_bytes(svg.focused(file.read_bytes()))
        save(icon.dir / "pick.json", {"need": icon.need, "meaning": icon.meta["meaning"], "picked": dt.date.today().isoformat(), "why": icon.say["why"],
                                      "rejected": icon.say.get("rejected", ""), "file": "chosen.png" if c["source"] == "photo" else "chosen.svg",
                                      **{k: c[k] for k in ("source", "id", "name", "style", "page", "commit", "how", "from", "note", "vectorcraft_file") if c.get(k)},
                                      "searches": [{k: s[k] for k in ("libs", "terms")} for s in icon.meta["searches"]]})
        print(f"{icon.need}: {c['source']}:{c['id']}")
    failed = each([(i.need, lambda i=i: one(i)) for i in icons(video, a.need)])
    if waiting:
        print(f"nothing chosen yet: {', '.join(waiting)}")
    return failed


def inspect(video: Path, a) -> int:
    from lib import craft
    folder = video / "vectors" / a.name
    c = next((c for c in (load(folder / "candidates.json") or {"candidates": []})["candidates"] if c["n"] == a.candidate), None)
    if not c:
        raise paths.Fail(f"{a.name} has no candidate {a.candidate}")
    print(craft.inspect(take(c, folder)))
    return 0


# ---------- the drawings ----------

class Script:
    """A drawing's script: the steps as VectorCraft takes them, each name turned into the number of the step that made it, the line
    each step stands on, and what the lines that are no step say."""

    def __init__(self, file: Path):
        from lib import craft
        self.file, self.steps, self.lines, self.said, names, bad = file, [], [], {k: [] for k in SAID}, {}, []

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
        for n, raw in enumerate(file.read_text(encoding="utf-8").splitlines(), 1):
            if not raw.strip() or raw.lstrip().startswith("#"):
                continue
            try:
                d = json.loads(raw)
                kind = next((k for k in SAID if k in d), None)
                step = None if kind else {"command": d["command"], "params": ids(d.get("params", {}))}
            except (ValueError, KeyError, TypeError) as e:
                bad.append(f'line {n}: not a step {{"command": ..., "params": {{...}}}}: {type(e).__name__} {e}')
                continue
            if kind:
                if set(d) - {kind} - SAID[kind]:
                    bad.append(f"line {n}: a {kind} line takes only {', '.join(sorted(SAID[kind])) or 'its own value'} beside it")
                self.said[kind].append(d)
                continue
            if wrong := craft.unfit("vectorcraft", step["command"], step["params"]):
                bad.append(f"line {n}: {step['command']} {json.dumps(d.get('params', {}), ensure_ascii=False)}: {wrong}")
                self.refuse(step["command"], d.get("params", {}), wrong)
            where = craft.made(step["command"])
            for i, name in enumerate(d["as"] if isinstance(d.get("as"), list) else [d["as"]] if d.get("as") else []):
                names[name] = f"${len(self.steps)}." + (f"ids.{i}" if where.startswith("ids") else where)
            self.steps.append(step)
            self.lines.append(n)
        if not self.steps:
            bad.append("it has no steps")
        if bad:
            raise paths.Fail(f"{len(bad)} lines to correct in {file}; VectorCraft was not started\n" + "\n".join(bad))

    def refuse(self, command: str, params, message: str) -> None:
        record.failed(paths.video(self.file), "VectorCraft", command, params, message, self.file.stem)

    def build(self, base: Path | None = None) -> Path:
        """The drawing exported from VectorCraft, beside its script."""
        from lib import craft, svg
        out, video = self.file.with_suffix(".svg"), paths.video(self.file)
        try:
            notes = craft.draw(self.steps, [out.with_suffix(".vectorcraft"), out], self.file.with_name(f"{self.file.stem}-run.jsonl"), base)
        except craft.Refused as e:
            if not 0 <= e.number < len(self.steps):
                raise paths.Fail(f"VectorCraft: {e.message}") from e
            step = self.steps[e.number]
            self.refuse(step["command"], step["params"], e.message)
            raise paths.Fail(f"line {self.lines[e.number]}: {step['command']} {json.dumps(step['params'], ensure_ascii=False)}\n    {e.message}\n"
                             f"    takes {craft.catalogue('vectorcraft').get(step['command'])}") from e
        out.write_bytes(svg.focused(out.read_bytes()))
        record.passed(video, "VectorCraft", self.file.stem, [(s["command"], s["params"]) for s in self.steps])
        for n, answer in notes:
            at = f"line {self.lines[n]}: {self.steps[n]['command']}" if n < len(self.steps) else "its export"
            print(f"{at}: {json.dumps(answer, ensure_ascii=False)}")
        return out


def draw_icon(folder: Path, script: Script) -> None:
    """An icon edited from a candidate, beside the candidates it is picked among; edited again, it takes the same number."""
    say = script.said["from"][0]
    if len(script.said["from"]) > 1 or len(str(say.get("note", "")).split()) < 3:
        raise paths.Fail('one line {"from": <the candidate\'s number>, "note": "<in a sentence, what is edited>"}')
    icon = Icon(folder.parent, folder.name, {})
    base = icon.candidate(say["from"])
    if not base:
        raise paths.Fail(f"no candidate {say['from']} in {icon.listed}")
    out = script.build(take(base, folder))
    c = next((c for c in icon.meta["candidates"] if c.get("how") == "edited" and c["from"]["n"] == base["n"]), None)
    if not c:
        n = len(icon.meta["candidates"]) + 1
        c = {"n": n, "source": "vectorcraft", "id": f"edited-{n:02d}", "name": "edited in VectorCraft", "style": "edited", "how": "edited",
             "vectorcraft_file": f"edit/{folder.name}.vectorcraft", "from": {k: base[k] for k in ("n", "source", "id")}, "candidate": f"candidates/{n:02d}-vectorcraft-edited.svg"}
        icon.meta["candidates"].append(c)
    c["note"] = say["note"]
    shutil.copyfile(out, folder / c["candidate"])
    save(icon.listed, icon.meta)
    print(f"candidate {c['n']}, from {base['n']}: preview both, then pick")


def as_animated(folder: Path) -> str:
    """What AniCraft draws otherwise than VectorCraft, or nothing. Both pictures are in arrived.png."""
    from PIL import Image
    from lib import craft, sheets
    from lib.anicraft import shown
    from lib.frame import unlike
    from lib.stage import rig_of
    rig, name = rig_of(folder), folder.name
    ours, theirs = folder / "edit" / "vectorcraft.png", folder / "edit" / "anicraft.png"
    craft.picture(folder / "edit" / f"{name}.vectorcraft", ours)
    left = shown([rig["folder"] / rig["parts"][p]["file"] for p in rig["order"]] if rig else [folder / "edit" / f"{name}.svg"], theirs)
    with Image.open(ours) as a, Image.open(theirs) as b:
        share, box = unlike(a, b)
        sheets.pages([sheets.Tile(sheets.framed(im, 2, safe=False), label) for im, label in ((a, "VectorCraft"), (b, "AniCraft"))], folder / "arrived.png", cols=2)
    ours.unlink()
    theirs.unlink()
    lost = "".join(f"; it did not take in: {', '.join(f'{k} ×{v}' for k, v in left.items())}" if left else "")
    return f"AniCraft draws it otherwise, at x {box[0]}–{box[2]}, y {box[1]}–{box[3]} ({share:.1%} of the frame), as in {folder / 'arrived.png'}{lost}" if share > SAME else ""


def draw_scene(folder: Path, script: Script, frames: dict) -> None:
    """A drawing's pictures beside its image, its parts checked and split, and the whole of it as AniCraft will draw it. One that
    fails is still drawn, so that it can be looked at, and is not made the need's choice."""
    from lib import guides, rig, svg
    need, scenes, video = folder.name, script.said["scene"], folder.parent.parent
    views = [(view, guides.of(video, need, view and view["scene"])) for view in scenes or [None]]      # no image, no drawing
    if left := sorted({f.stem for f in (video / "images").glob(f"{need}-*")} - {f"{need}-{view['scene']}" for view in scenes}):
        raise paths.Fail(f'{", ".join(left)}: its script has no line {{"scene": ...}} for it')
    out = script.build()
    for old in (*folder.glob("drawing*.png"), *folder.glob("arrived.png"), *(folder / "edit").glob("N*.png")):
        old.unlink()
    for view, image in views:
        im = svg.frame(out, view)
        im.save(folder / (f"drawing-{view['scene']}.png" if view else "drawing.png"))
        frames[need + (f"  {view['scene']}" if view else "")] = (guides.seen(guides.fitted(image), view), im)
        if not (whole := folder / "edit" / f"{image.stem}.png").is_file():      # under the image's name, from where the image stands
            (svg.frame(out, {k: view[k] for k in ("scene", "without") if k in view}) if view else im).save(whole)
    group = lambda key: [{x.strip() for x in d[key].split(",")} for d in script.said[key]]
    ok, report = rig.check(out, folder / "rig", group("shared-pivot"), set().union(*group("outside-pivot")))
    if report:
        print(report)
    if (folder / "rig").is_dir():
        print(f"its parts turned: {folder / 'rig' / 'rig-sheet.png'}")
    if not ok:
        raise paths.Fail("it does not pass")
    if other := as_animated(folder):
        raise paths.Fail(other)
    (folder / "chosen.png").unlink(missing_ok=True)
    shutil.copyfile(out, folder / "chosen.svg")
    save(folder / "pick.json", {"need": need, "picked": dt.date.today().isoformat(), "source": "vectorcraft", "how": "drawn", "file": "chosen.svg",
                                "vectorcraft_file": f"edit/{need}.vectorcraft", "scenes": scenes})


def look(frames: dict, out: Path) -> list[Path]:
    """Every drawing beside its image: one at half its size, more at a third."""
    from lib import guides, sheets
    return sheets.pages([sheets.Tile(guides.beside(*pair, 3 if len(frames) > 1 else 2), name) for name, pair in frames.items()], out, cols=1, per=2)


def draw(video: Path, a) -> int:
    whole, when = video / "vectors", lambda p: p.stat().st_mtime if p.is_file() else 0
    scripts = {p.stem: p for p in sorted(whole.glob("N*/edit/N*.jsonl")) if p.stem == p.parent.parent.name}
    edits = {n for n, p in scripts.items() if re.search(r'^\s*\{"from"', p.read_text(encoding="utf-8"), flags=re.M)}
    # a drawing that failed has no chosen.svg, and one brought back from Drive has not all it was built into: both are still due
    done = lambda n: min(map(when, [scripts[n].with_suffix(".svg"), *([] if n in edits else [whole / n / "chosen.svg"])]))
    placed = lambda p: map(Path, re.findall(r'"path"\s*:\s*"([^"]+)"', p.read_text(encoding="utf-8")))      # the icons it carries
    asked = paths.needs(a.need) or [n for n, p in scripts.items() if done(n) < max(map(when, [p, *placed(p)]))]
    if gone := [n for n in asked if n not in scripts]:
        raise paths.Fail("no script " + ", ".join(str(whole / n / "edit" / f"{n}.jsonl") for n in gone))
    if not asked:
        raise paths.Fail("no script is newer than its drawing; --need names what to draw again")
    frames = {}

    def one(need: str) -> None:
        print(f"{need}:", flush=True)
        script = Script(scripts[need])
        draw_icon(whole / need, script) if script.said["from"] else draw_scene(whole / need, script, frames)
    failed = each([(n, lambda n=n: one(n)) for n in asked])
    if frames:      # one drawing is judged in its folder, several of them side by side
        print("look: " + ", ".join(map(str, look(frames, whole / "look.png" if len(asked) > 1 else whole / asked[0] / "look.png")))
              + "; full size: drawing*.png in each folder")
    return failed


# ---------- the board of gates 3 and 4 ----------

def board(video: Path, a) -> int:
    """Every choice of the reel: its drawings, each beside its image for every scene it carries, then the icons and photos on their
    surfaces."""
    from lib import guides, sheets, svg
    from lib.script import Scenes, Script as Words
    whole = video / "vectors"
    picks = {p.parent.name: load(p) for p in sorted(whole.glob("N*/pick.json"))}
    if not picks:
        raise paths.Fail(f"nothing is chosen yet in {whole}")
    said, frames, small = load(whole / "icons.json", {}), [], []
    for need, rec in picks.items():
        if rec.get("how") == "drawn":
            for view in rec.get("scenes") or [None]:
                image = guides.seen(guides.fitted(guides.of(video, need, view and view["scene"])), view)
                pair = [sheets.framed(im, 3, safe=False) for im in (image, svg.frame(whole / need / rec["file"], view))]
                frames.append(sheets.Tile(guides.row(pair), need + (f"  {view['scene']}" if view else "")))
        else:
            say = said.get(need, {})
            small.append(sheets.Tile(on(svg.trimmed(whole / need / rec["file"], 280, say.get("ink")), say.get("surface", "#241A3A"), 320, 320),
                                     f"{need}  {rec['source']}", rec.get("name") or rec.get("id", "")))
    out = whole / f"board-v{a.version}.png"
    sheets.stack([sheets.grid(t, cols) for t, cols in ((frames, 3), (small, 6)) if t], out)
    wanted = Scenes(paths.newest(video / "script", "scenes"), Words(paths.newest(video / "script", "script")).order)
    waiting = sorted({n for s in wanted.rows for n in s.needs} - set(picks))
    print(f"board: {out} ({len(picks)} choices)" + (f"\nno choice yet: {', '.join(waiting)}" if waiting else ""))
    return 0


# ---------- the libraries ----------

def fetch_libs() -> int:
    from lib import libraries

    def one(name: str) -> None:
        if libraries.at_its_commit(name):
            return print(f"ok      {name} is at its pinned commit")
        print(f"ok      {name}: {libraries.fetch(name)} svg")
    return each([(n, lambda n=n: one(n)) for n in libraries.LOCAL])


def index() -> int:
    from lib import libraries
    out = []

    def one(name: str) -> None:
        if not libraries.at_its_commit(name):
            raise paths.Fail("run fetch-libs first")
        rows = libraries.entries(name)
        out.extend(rows)
        print(f"ok      {name}: {len(rows)} icons")
    failed = each([(n, lambda n=n: one(n)) for n in libraries.LOCAL])
    libraries.INDEX.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in out), encoding="utf-8")
    print(f"index: {libraries.INDEX} ({len(out)} icons)")
    return failed


def run() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name, fn in (("fetch-libs", fetch_libs), ("index", index)):
        sub.add_parser(name).set_defaults(alone=fn)
    for name, fn in (("search", search), ("preview", preview), ("pick", pick), ("draw", draw), ("inspect", inspect), ("board", board)):
        p = sub.add_parser(name)
        p.add_argument("video")
        p.set_defaults(fn=fn, need=None, alone=None)
        if name == "inspect":
            p.add_argument("name", metavar="need")
            p.add_argument("candidate", type=int)
        elif name == "board":
            p.add_argument("--version", type=int, required=True, help="the board's number: vectors/board-v<version>.png")
        else:
            p.add_argument("--need", help="only these: N03,N07")
    a = ap.parse_args()
    if a.alone:      # they work on no video
        return a.alone()
    video = paths.video(a.video)
    return record.timed(video, f"vectors.py {a.cmd}" + (f" {a.need}" if a.need else ""), a.fn, video, a)


if __name__ == "__main__":
    paths.main(run)
