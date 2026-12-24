#!/usr/bin/env bash
# Install the Reels tools once into the executor's fixed tools folder (WORKFLOW.md §2.1, setup in stage 01).
#
#   bash tools/install_tools.sh            # install what is missing, then run tools_check.py
#   bash tools/install_tools.sh --check    # install nothing; only report what is there
#
# Where: the folder this repository was cloned into as tools/repo (REELS_ROOT overrides it; a clone elsewhere installs in
# $HOME/reels): the programs in tools/, the vector libraries in library-src/. Never inside a video folder.
# Needs network access. Linux x86_64 or aarch64 (the Gemini Task remote computer, or a Linux machine).
#
# Sources (official only, each checked before use):
#   VectorCraft, AniCraft and FilmCraft: GitHub releases of storytold/<app>, the Linux tar.gz, checked against the release's
#   SHA256SUMS.txt.
#   Cairo and Readex Pro: google/fonts at the pinned commit, checked against the hashes below.
#   Pillow, cairosvg and numpy (PyPI) in a venv; ffmpeg/ffprobe from the system package manager.
#   Vector libraries: tools/vectors.py fetch-libs (git, sparse, the commits pinned in tools/libraries.json).
# A step that fails is reported as missing, and the stages that need that tool stop (WORKFLOW.md §3.1).
set -u -o pipefail   # no -e: every step runs and reports; pipefail keeps a check's status through tee

HERE="$(cd "$(dirname "$0")" && pwd -P)"
case "$HERE" in
  */tools/repo/tools) CLONED="${HERE%/tools/repo/tools}" ;;
  *) CLONED="$HOME/reels" ;;
esac
export REELS_ROOT="${REELS_ROOT:-$CLONED}"
ROOT="$REELS_ROOT"
T="$ROOT/tools"
CHECK_ONLY=0
[ "${1:-}" = "--check" ] && CHECK_ONLY=1

# Pinned versions: the one place that sets them.
VECTORCRAFT_VERSION="${VECTORCRAFT_VERSION:-0.26.0}"
ANICRAFT_VERSION="${ANICRAFT_VERSION:-0.3.0}"
FILMCRAFT_VERSION="${FILMCRAFT_VERSION:-0.21.1}"
PILLOW_VERSION="13.0.0"
CAIROSVG_VERSION="2.9.1"
NUMPY_VERSION="2.5.3"
FONTS_COMMIT="ba5b6e57f9ba58c967fbe54dafb5eaa12fcc77c9"
CAIRO_SHA="667c987182391c91f4e57a2f455b1794fb5e3ee6ca4ef3383e86bb690fa9c964"
READEX_SHA="268bba7e1e8f3b14d798b3fb0e40ebaa3fc39308c9ac0020e2faf6df181cc30e"

case "$(uname -m)" in
  x86_64|amd64) ARCH=x86_64 ;;
  aarch64|arm64) ARCH=aarch64 ;;
  *) ARCH="$(uname -m)" ;;
esac

mkdir -p "$T/bin" "$T/fonts" "$T/downloads"
REPORT="$T/install-report.txt"
: >"$REPORT"
say() { echo "$*" | tee -a "$REPORT"; }
fetch() { curl -fsSL --retry 3 -o "$2" "$1"; }

install_craft() {  # app version
  local app="$1" ver="$2" dest="$T/$1/$2" base="$1-$2-linux-$ARCH"
  local url="https://github.com/storytold/$app/releases/download/v$ver"
  if [ -x "$dest/bin/$app-cli" ]; then
    ln -sf "$dest/bin/$app-cli" "$T/bin/$app-cli"
    say "ok      $app $ver already installed: $dest/bin/$app-cli"
    return 0
  fi
  if [ "$CHECK_ONLY" = 1 ]; then say "missing $app $ver"; return 1; fi
  local dl="$T/downloads/$app-$ver"
  mkdir -p "$dl"
  if ! fetch "$url/SHA256SUMS.txt" "$dl/SHA256SUMS.txt" || ! fetch "$url/$base.tar.gz" "$dl/$base.tar.gz"; then
    say "FAILED  $app $ver: download from $url failed (network access on? release asset $base.tar.gz present?)"
    return 1
  fi
  if ! (cd "$dl" && grep " \*\?$base.tar.gz\$" SHA256SUMS.txt | sha256sum -c --status -); then
    say "FAILED  $app $ver: $base.tar.gz does not match SHA256SUMS.txt; not installed"
    return 1
  fi
  mkdir -p "$dest"
  tar -xzf "$dl/$base.tar.gz" -C "$dest" --strip-components=1
  if [ ! -x "$dest/bin/$app-cli" ]; then
    say "FAILED  $app $ver: bin/$app-cli not found in the tarball"
    return 1
  fi
  ln -sf "$dest/bin/$app-cli" "$T/bin/$app-cli"
  say "ok      $app $ver installed: $dest/bin/$app-cli (sha256 checked)"
}

install_font() {  # repo-path file sha
  local path="$1" file="$2" sha="$3" dir
  dir="$(dirname "$path")"
  if [ -f "$T/fonts/$file" ] && [ "$(sha256sum "$T/fonts/$file" | cut -d' ' -f1)" = "$sha" ]; then
    say "ok      font $file (sha256 matches)"
    return 0
  fi
  if [ "$CHECK_ONLY" = 1 ]; then say "missing font $file"; return 1; fi
  local enc="${path//\[/%5B}"; enc="${enc//\]/%5D}"
  local raw="https://raw.githubusercontent.com/google/fonts/$FONTS_COMMIT"
  if ! fetch "$raw/$enc" "$T/fonts/$file.part"; then say "FAILED  font $file: download failed"; return 1; fi
  if [ "$(sha256sum "$T/fonts/$file.part" | cut -d' ' -f1)" != "$sha" ]; then
    rm -f "$T/fonts/$file.part"; say "FAILED  font $file: sha256 differs from the pinned one"; return 1
  fi
  mv "$T/fonts/$file.part" "$T/fonts/$file"
  say "ok      font $file installed (sha256 checked)"
}

say "Reels tools: $T  (arch $ARCH, $(date '+%Y-%m-%d %H:%M'))"
install_craft vectorcraft "$VECTORCRAFT_VERSION"
install_craft anicraft "$ANICRAFT_VERSION"
install_craft filmcraft "$FILMCRAFT_VERSION"
install_font "ofl/cairo/Cairo[slnt,wght].ttf" "Cairo[slnt,wght].ttf" "$CAIRO_SHA"
install_font "ofl/readexpro/ReadexPro[HEXP,wght].ttf" "ReadexPro[HEXP,wght].ttf" "$READEX_SHA"

# Pillow with libraqm, cairosvg and numpy, in a venv
PY="$T/venv/bin/python"
BASE=""   # numpy $NUMPY_VERSION needs Python 3.12 or newer
for p in python3 python3.14 python3.13 python3.12; do
  if "$p" -c 'import sys; sys.exit(sys.version_info < (3, 12))' 2>/dev/null; then BASE="$p"; break; fi
done
if [ -x "$PY" ] && "$PY" -c "import PIL, cairosvg, numpy" 2>/dev/null; then
  say "ok      Pillow, cairosvg and numpy in $T/venv"
elif [ "$CHECK_ONLY" = 1 ]; then
  say "missing venv with Pillow, cairosvg and numpy"
elif [ -z "$BASE" ]; then
  say "FAILED  no Python 3.12 or newer for Pillow, cairosvg and numpy"
elif "$BASE" -m venv "$T/venv" && "$T/venv/bin/pip" install -q "Pillow==$PILLOW_VERSION" "cairosvg==$CAIROSVG_VERSION" "numpy==$NUMPY_VERSION"; then
  say "ok      Pillow $PILLOW_VERSION, cairosvg $CAIROSVG_VERSION and numpy $NUMPY_VERSION installed in $T/venv"
else
  say "FAILED  venv or pip install failed"
fi
[ -x "$PY" ] || PY=python3

# ffmpeg from the system (needed by stages 02 and 06-08)
if command -v ffmpeg >/dev/null 2>&1 && command -v ffprobe >/dev/null 2>&1; then
  say "ok      $(ffmpeg -version | head -1)"
else
  say "missing ffmpeg/ffprobe: install them with the system package manager (apt-get install ffmpeg)"
fi

# Vector libraries
if [ "$CHECK_ONLY" = 0 ]; then
  "$PY" "$HERE/vectors.py" fetch-libs | tee -a "$REPORT"
  "$PY" "$HERE/vectors.py" index | tee -a "$REPORT"
fi

say ""
"$PY" "$HERE/tools_check.py" | tee -a "$REPORT"
exit $?   # tools_check.py's status: 1 when a tool is missing, so a failed install never reads as done
