#!/usr/bin/env python3
"""The commands of a Craft program whose id holds a word, each with its parameters as the installed program describes them.

    python3 tools/commands.py vectorcraft stroke.
    python3 tools/commands.py anicraft camera.set element.set_
    python3 tools/commands.py filmcraft transition audioGain
"""
from __future__ import annotations

import argparse

from lib import paths
from lib.craft import NAMES, catalogue


def run() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("program", choices=NAMES)
    ap.add_argument("word", nargs="+")
    a = ap.parse_args()
    hits = {k: v for k, v in catalogue(a.program).items() if any(w.lower() in k.lower() for w in a.word)}
    print("\n".join(f"{k} {v}" for k, v in hits.items()) or "no command holds these words")
    return 0 if hits else 1


if __name__ == "__main__":
    paths.main(run)
