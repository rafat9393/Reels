#!/usr/bin/env bash
# The whole start of the work in one command: the tools, WORKFLOW.md, and all that the stage in hand goes on from.
#
#   bash tools/start.sh <video-id> <summary.txt>     # a new video
#   bash tools/start.sh <video-id>                   # one that has its folder
HERE="$(cd "$(dirname "$0")" && pwd -P)"
bash "$HERE/install_tools.sh" | grep -v "^ok\|^$"
if [ $# -gt 1 ]; then python3 "$HERE/stage.py" new "$1" "$2" --workflow; else python3 "$HERE/stage.py" open "${1:?a video-id}" --workflow; fi
