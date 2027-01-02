#!/usr/bin/env python3
"""In how many of a reel's seconds something is seen to move on a phone, its camera and its text aside: a thing, a joint or a part that is on the frame,
and whose farthest corner goes within the second at least as far as a row of «الحركة» has to say (lib/script.py, LEAST). What only comes, goes or
changes to another is not counted, as the plan's own check does not count it.

  python3 lab/seen.py <video's folder>      # with REELS_ROOT, as the tools take it; its drawings are made (vectors.py draw)"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from lib import paths  # noqa: E402


def run() -> int:
    from lib import motion, planned
    from lib.frame import FPS
    from lib.script import LEAST
    seen = whole = 0
    for sc in planned.scenes(Path(sys.argv[1]).resolve(), []):
        plan, n = planned.Plan(sc), max(round(sc.frames / FPS), 1)
        far = [max((motion.got(plan, e, s * FPS, min((s + 1) * FPS, sc.frames))["edge"] for e in plan.elements.values()), default=0) for s in range(n)]
        moves = sum(px >= LEAST["px"] for px in far)
        seen, whole = seen + moves, whole + n
        print(f"{sc.sid}: {moves} of {n} s; px in each: {' '.join(f'{px:.0f}' for px in far)}", flush=True)
    print(f"the reel: {seen} of {whole} s")
    return 0


if __name__ == "__main__":
    paths.main(run)
