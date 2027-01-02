#!/usr/bin/env bash
# The whole start of the work in one command: the tools, and all that the stage in hand goes on from. A video goes on with the version of this
# repository that it began with.
#
#   bash tools/start.sh <video-id> <summary.txt>     # a new video
#   bash tools/start.sh <video-id, or its .zip>      # one that was begun
#   bash tools/start.sh <video-id>.zip <image> ...   # the same, with the images that it stood for
HERE="$(cd "$(dirname "$0")" && pwd -P)"

began() {  # the version that a video says in its state, in its folder or its one file
  python3 - "$1" "${REELS_ROOT:-$(case "$HERE" in */tools/repo/tools) echo "${HERE%/tools/repo/tools}" ;; *) echo "$HOME/reels" ;; esac)}" <<'PY'
import re, sys, zipfile
from pathlib import Path
given, state = Path(sys.argv[1]).expanduser(), Path(sys.argv[2], "videos", sys.argv[1], "00-state.md")
if zipfile.is_zipfile(given):
    with zipfile.ZipFile(given) as z:
        said = b"".join(z.read(n) for n in z.namelist() if re.fullmatch(r"[\w-]+/00-state\.md", n)).decode()
else:
    said = state.read_text(encoding="utf-8") if state.is_file() else ""
print(*re.findall(r"^tool: ([0-9a-f]{40})$", said, flags=re.M)[:1])
PY
}

repo() { git -C "$HERE" "$@"; }
at="$(began "${1:?a video-id}")"
if [ -n "$at" ] && [ -e "$HERE/../.git" ] && [ "$at" != "$(repo rev-parse HEAD)" ]; then
  repo cat-file -e "$at^{commit}" 2>/dev/null || repo fetch -q --unshallow origin "$at" 2>/dev/null || repo fetch -q origin "$at"
  repo reset -q --keep "$at" && exec bash "$HERE/start.sh" "$@"
fi
bash "$HERE/install_tools.sh" | grep -v "^ok\|^$"
case "$#:$1" in
  1:*) python3 "$HERE/stage.py" open "$1" ;;
  *.zip) python3 "$HERE/stage.py" open "$1" --images "${@:2}" ;;
  *) python3 "$HERE/stage.py" new "$1" "$2" ;;
esac
