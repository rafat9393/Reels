#!/usr/bin/env bash
# Installs what the reels are made with, at the versions of tools/pins.env, then checks it all with tools_check.py. What is there
# already is not installed again.
#
#   bash tools/install_tools.sh
#
# Where: the folder this repository was cloned into as tools/repo, or REELS_ROOT, or ~/reels (as lib/paths.py finds it): the programs in
# tools/, the icon libraries in library-src/. Never in a video's folder.
# Needs: Linux x86_64 or aarch64, the network, curl, git, Python 3.12 or newer, ffmpeg.
# From: VectorCraft, AniCraft and FilmCraft, the GitHub releases of storytold/<app>, checked against each release's SHA256SUMS.txt; Cairo
# and Readex Pro, google/fonts at the pinned commit, checked against pins.env; Pillow, cairosvg and numpy, PyPI, in a venv; the icon
# libraries, git at the commits of libraries.json.
# Each line says ok or FAILED. Exit 1 when something is missing.
set -u -o pipefail      # no -e: every part is tried and reported

HERE="$(cd "$(dirname "$0")" && pwd -P)"
case "$HERE" in
  */tools/repo/tools) CLONED="${HERE%/tools/repo/tools}" ;;
  *) CLONED="$HOME/reels" ;;
esac
export REELS_ROOT="${REELS_ROOT:-$CLONED}"
T="$REELS_ROOT/tools"
. "$HERE/pins.env"
case "$(uname -m)" in arm64) ARCH=aarch64 ;; amd64) ARCH=x86_64 ;; *) ARCH="$(uname -m)" ;; esac
mkdir -p "$T/bin" "$T/fonts"

fetch() { curl -fsSL --retry 3 -o "$2" "$1"; }

craft() {  # app version
  local app="$1" ver="$2" file="$1-$2-linux-$ARCH.tar.gz" dest="$T/$1/$2" dl
  if [ ! -x "$dest/bin/$app-cli" ]; then
    dl="$(mktemp -d "$T/.$app.XXXXXX")"
    for f in SHA256SUMS.txt "$file"; do
      fetch "https://github.com/storytold/$app/releases/download/v$ver/$f" "$dl/$f" || { echo "FAILED  $app $ver: no $f in its release"; rm -rf "$dl"; return; }
    done
    if ! (cd "$dl" && grep " \*\?$file\$" SHA256SUMS.txt | sha256sum -c --status -); then
      echo "FAILED  $app $ver: $file does not match its SHA256SUMS.txt"; rm -rf "$dl"; return
    fi
    mkdir -p "$dl/new" "$T/$app" && tar -xzf "$dl/$file" -C "$dl/new" --strip-components=1 && [ -x "$dl/new/bin/$app-cli" ] && rm -rf "$dest" && mv "$dl/new" "$dest" \
      || { echo "FAILED  $app $ver: $file did not unpack to bin/$app-cli"; rm -rf "$dl"; return; }
    rm -rf "$dl"
  fi
  ln -sf "$dest/bin/$app-cli" "$T/bin/$app-cli"
  echo "ok      $app $ver"
}

font() {  # path in google/fonts, sha256
  local file="$T/fonts/${1##*/}" at="${1//\[/%5B}"
  if ! echo "$2  $file" | sha256sum -c --status - 2>/dev/null; then
    fetch "https://raw.githubusercontent.com/google/fonts/$FONTS_COMMIT/${at//\]/%5D}" "$file.part" || { echo "FAILED  font ${1##*/}: no download"; return; }
    echo "$2  $file.part" | sha256sum -c --status - || { rm -f "$file.part"; echo "FAILED  font ${1##*/}: not the pinned file"; return; }
    mv "$file.part" "$file"
  fi
  echo "ok      font ${1##*/}"
}

python_packages() {
  local want="Pillow==$PILLOW_VERSION cairosvg==$CAIROSVG_VERSION numpy==$NUMPY_VERSION" py="$T/venv/bin/python" p
  if [ ! -x "$py" ]; then
    for p in python3 python3.14 python3.13 python3.12; do
      "$p" -c 'import sys; sys.exit(sys.version_info < (3, 12))' 2>/dev/null && { "$p" -m venv "$T/venv" || true; break; }
    done
  fi
  [ -x "$py" ] || { echo "FAILED  no venv: it needs Python 3.12 or newer, with its venv module"; return; }
  # shellcheck disable=SC2086
  "$py" -m pip install -q --disable-pip-version-check $want && echo "ok      $want" || echo "FAILED  pip install $want"
}

echo "into $T ($ARCH)"
craft vectorcraft "$VECTORCRAFT_VERSION" &
craft anicraft "$ANICRAFT_VERSION" &
craft filmcraft "$FILMCRAFT_VERSION" &
font "ofl/cairo/Cairo[slnt,wght].ttf" "$CAIRO_SHA" &
font "ofl/readexpro/ReadexPro[HEXP,wght].ttf" "$READEX_SHA" &
python_packages &
wait
command -v ffmpeg >/dev/null && command -v ffprobe >/dev/null || echo "FAILED  no ffmpeg: install it with the system's package manager (apt-get install -y ffmpeg)"
python3 "$HERE/vectors.py" fetch-libs && python3 "$HERE/vectors.py" index

echo
python3 "$HERE/tools_check.py"
