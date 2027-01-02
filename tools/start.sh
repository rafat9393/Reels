#!/usr/bin/env bash
# The whole start of the work in one command: the tools, and all that the stage in hand goes on from.
#
#   bash tools/start.sh <video-id> <summary.txt>     # a new video
#   bash tools/start.sh <video-id, or its .zip>      # one that was begun
#   bash tools/start.sh <video-id>.zip <image> ...   # the same, with the images that it stood for
HERE="$(cd "$(dirname "$0")" && pwd -P)"
bash "$HERE/install_tools.sh" | grep -v "^ok\|^$"
case "$#:${1:?a video-id}" in
  1:*) python3 "$HERE/stage.py" open "$1" ;;
  *.zip) python3 "$HERE/stage.py" open "$1" --images "${@:2}" ;;
  *) python3 "$HERE/stage.py" new "$1" "$2" ;;
esac
