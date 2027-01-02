"""run.py's last look at the scenes: the moments that AniCraft drew of each from its steps, beside the same frames as its plan has them. A line that
is being typed is left out, since the plan has it whole from its start."""
import sys
from pathlib import Path

repo, video = map(Path, sys.argv[1:])
sys.path.insert(0, str(repo / "tools"))
from PIL import Image  # noqa: E402

from lib import planned, view  # noqa: E402
from lib.frame import unlike  # noqa: E402

MOST = 0.004      # of the frame: what two ways to draw the same edges differ by
for sc in planned.scenes(video, []):
    plan, far = planned.Plan(sc), []
    between = [(t["start"] - 1, t["start"] + len(t["steps"]) * t["each"]) for t in plan.texts]
    for file in sorted((sc.dir / "renders").glob("f[0-9]*.png")):
        f = int(file.stem[1:])
        if not any(a < f < b for a, b in between):
            with Image.open(file) as im:
                far.append((unlike(im, view.frame(plan, f))[0], f))
    worst = max(far, default=(1.0, None))
    print(f"{'FAIL' if worst[0] > MOST else 'ok  '} {sc.sid}: its steps draw {worst[0]:.2%} of frame {worst[1]} otherwise than its plan, {MOST:.1%} at most, in {len(far)} of its moments")
