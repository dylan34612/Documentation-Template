#!/usr/bin/env python3
"""One command to take a fresh clone to a working notebook.

Run this after cloning the template anywhere you need it. Everything it does is
idempotent — re-run it any time to bring a notebook back to a known-good state.

Usage:
  python tools/setup.py                       # work profile, no optional deps
  python tools/setup.py --profile personal    # personal knowledge base
  python tools/setup.py --with-deps           # also install search + document extractors
  python tools/setup.py --obsidian            # scaffold Notes/ as an Obsidian vault
  python tools/setup.py --all                 # deps + hooks + obsidian

Steps: folders → config → nav → note templates → archive → search index → git hooks.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
TOOLS = REPO_ROOT / "tools"
NOTES = REPO_ROOT / "Notes"

CORPUS_DIRS = [
    NOTES / "transcripts",
    NOTES / "documents" / "text",
    NOTES / "adrs",
    REPO_ROOT / "inbox",
]

PROFILES = {
    "work": {
        "blurb": "architecture / engineering notebook",
        "types": "meeting, call, interview",
        "next": [
            "Record a meeting with a local notetaker (see NOTES-PIPELINE.md)",
            'python tools/ingest_transcript.py "export.vtt" --domain <slug> --llm',
            'python tools/corpus_context.py --query "<topic>" -o pack.md',
            "Use prompts/14-corpus-to-docs.md to write the settled position onto the site",
        ],
    },
    "personal": {
        "blurb": "personal knowledge base",
        "types": "journal, idea, reading, lecture",
        "next": [
            'python tools/new_note.py "First entry" --type journal --open',
            "python tools/ingest_document.py --dir inbox --recursive",
            'python tools/corpus_context.py --query "<topic>"',
            "python tools/doc_freshness.py    # what have you outgrown?",
        ],
    },
}

OBSIDIAN_APP_JSON = {
    "alwaysUpdateLinks": True,
    "newLinkFormat": "relative",
    "useMarkdownLinks": True,
    "attachmentFolderPath": "attachments",
    "showFrontmatter": True,
}
OBSIDIAN_APPEARANCE_JSON = {"theme": "obsidian"}


def run(label: str, argv: list[str], optional: bool = False) -> bool:
    print(f"\n▸ {label}")
    try:
        result = subprocess.run(argv, cwd=REPO_ROOT, capture_output=True, text=True, timeout=900)
    except (subprocess.SubprocessError, OSError) as e:
        print(f"  ! {e}")
        return False
    output = (result.stdout or "").strip()
    if output:
        print("\n".join(f"  {line}" for line in output.split("\n")[-8:]))
    if result.returncode != 0:
        detail = (result.stderr or "").strip().split("\n")[-3:]
        print("  ! " + " / ".join(d for d in detail if d) or "  ! failed")
        if not optional:
            print(f"  (step '{label}' failed — continuing, fix and re-run)")
        return False
    return True


def ensure_dirs() -> None:
    print("\n▸ Corpus folders")
    for path in CORPUS_DIRS:
        path.mkdir(parents=True, exist_ok=True)
        print(f"  {path.relative_to(REPO_ROOT).as_posix()}/")
    gitkeep = REPO_ROOT / "inbox" / ".gitkeep"
    if not gitkeep.exists():
        gitkeep.write_text(
            "Drop documents here, then: python tools/ingest_document.py --dir inbox --recursive\n",
            encoding="utf-8",
        )


def scaffold_obsidian() -> None:
    print("\n▸ Obsidian vault scaffold")
    config = NOTES / ".obsidian"
    config.mkdir(parents=True, exist_ok=True)
    for name, payload in (("app.json", OBSIDIAN_APP_JSON), ("appearance.json", OBSIDIAN_APPEARANCE_JSON)):
        target = config / name
        if target.exists():
            print(f"  kept existing {name}")
            continue
        target.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        print(f"  wrote .obsidian/{name}")
    (NOTES / "attachments").mkdir(exist_ok=True)
    print("  Open Obsidian → 'Open folder as vault' → select Notes/")
    print("  Community plugins to add by hand: see OBSIDIAN.md")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--profile", choices=sorted(PROFILES), default="work")
    parser.add_argument("--with-deps", action="store_true", help="pip install search + document extractors")
    parser.add_argument("--obsidian", action="store_true", help="Scaffold Notes/ as an Obsidian vault")
    parser.add_argument("--hooks", action="store_true", help="Install the git hooks")
    parser.add_argument("--all", action="store_true", help="--with-deps --obsidian --hooks")
    parser.add_argument("--skip-index", action="store_true", help="Do not rebuild the search index")
    args = parser.parse_args()

    if args.all:
        args.with_deps = args.obsidian = args.hooks = True

    profile = PROFILES[args.profile]
    python = sys.executable or "python"

    print(f"Setting up a {profile['blurb']} in {REPO_ROOT}")
    print(f"Note types for this profile: {profile['types']}")

    ensure_dirs()

    if args.with_deps:
        for name in ("requirements-search.txt", "requirements-ingest.txt"):
            requirements = TOOLS / name
            if requirements.exists():
                run(f"Installing {name}", [python, "-m", "pip", "install", "-q", "-r", str(requirements)], optional=True)

    run("Applying CONFIG.md", [python, str(TOOLS / "apply_config.py")])
    run("Standardizing navigation", [python, str(TOOLS / "standardize_navbars.py")])
    run("Rendering the archive", [python, str(TOOLS / "render_notes.py")])

    if not args.skip_index:
        indexed = run(
            "Building the search index",
            [python, str(TOOLS / "build_search_index.py"), "--keyword-only"],
            optional=True,
        )
        if not indexed:
            print("  (search index needs: pip install -r tools/requirements-search.txt)")

    if args.obsidian:
        scaffold_obsidian()
    if args.hooks:
        run("Installing git hooks", [python, str(TOOLS / "install_git_hooks.py")], optional=True)

    print("\n" + "─" * 62)
    print("Ready. Open index.html in a browser.\n")
    print("Next:")
    for i, step in enumerate(profile["next"], start=1):
        print(f"  {i}. {step}")
    print("\nFull pipeline docs: NOTES-PIPELINE.md   ·   Tooling: TOOLS.md")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
