#!/usr/bin/env python3
"""Regenerate packaging/icon.png from the same procedural surface used in-game."""

from __future__ import annotations

import argparse
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

import pygame  # noqa: E402
from game_icon import make_icon  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "packaging" / "icon.png")
    parser.add_argument("--size", type=int, default=512)
    args = parser.parse_args(argv)
    if args.size < 64:
        parser.error("--size must be at least 64")
    pygame.init()
    try:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        pygame.image.save(make_icon(args.size), os.fspath(args.output))
    finally:
        pygame.quit()
    print(f"Wrote {args.output} ({args.size}x{args.size})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
