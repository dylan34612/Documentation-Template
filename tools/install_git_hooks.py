#!/usr/bin/env python3
"""Opt-in: point this repo's core.hooksPath at .githooks (local config only)."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    hooks = REPO_ROOT / ".githooks"
    if not hooks.is_dir():
        print("Missing .githooks/", file=sys.stderr)
        sys.exit(1)
    subprocess.run(
        ["git", "config", "core.hooksPath", ".githooks"],
        cwd=REPO_ROOT,
        check=True,
    )
    print("Set local core.hooksPath=.githooks")
    print("HTML commits will refresh assets/search-index.json when possible.")
    print("Deps: pip install -r tools/requirements-search.txt")
    print("Or use: python tools/build_search_index.py --keyword-only")


if __name__ == "__main__":
    main()
