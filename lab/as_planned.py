"""run.py's last look at the scenes: the moments that AniCraft drew of each from its steps, beside the same frames as its plan has them. A line that
is being typed and a move with an easing are left out, since the plan has a line whole from its start, and a move go evenly."""
import sys
from pathlib import Path

repo, video = map(Path, sys.argv[1:])
sys.path.insert(0, str(repo / "tools"))
from PIL import Image  # noqa: E402

from lib import stage, view  # noqa: E402
from lib.frame import unlike  # noqa: E402

MOST = 0.004      # of the frame: what two ways to draw the same edges differ by
for sc in stage.scenes(video, []):
    plan, far = stage.Plan(sc), []
    between = [(f0, f1) for moves in (*(e.moves for e in plan.elements.values()), plan.camera_moves) for _, f0, f1, *_, ease in moves if ease]
    between += [(t["start"] - 1, t["start"] + len(t["steps"]) * t["each"]) for t in plan.texts]
    for file in sorted((sc.dir / "renders").glob("f[0-9]*.png")):
        f = int(file.stem[1:])
        if not any(a < f < b for a, b in between):
            with Image.open(file) as im:
                far.append((unlike(im, view.frame(plan, f))[0], f))
    worst = max(far, default=(1.0, None))
    print(f"{'FAIL' if worst[0] > MOST else 'ok  '} {sc.sid}: its steps draw {worst[0]:.2%} of frame {worst[1]} otherwise than its plan, {MOST:.1%} at most, in {len(far)} of its moments")
