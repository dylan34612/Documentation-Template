#!/usr/bin/env python3
"""Create a note without a transcript — typed capture, personal or work.

For when there is nothing to transcribe: a journal entry, an idea, a reading
note, or a meeting you took by hand. Produces the same front matter the rest of
the pipeline reads, so it lands in the same corpus and the same search.

Usage:
  python tools/new_note.py "Thinking about the ingestion split" --type idea
  python tools/new_note.py "Standup" --type meeting --domain orders --attendees "Dylan, Sam"
  python tools/new_note.py "Designing Data-Intensive Applications ch. 5" --type reading --open

Writes: Notes/{YYYY}/{YYYY-MM-DD}-{slug}.md
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from datetime import date, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ingest_transcript import NOTE_TYPES, slugify, split_csv, yaml_list, yaml_scalar  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[1]
NOTES_DIR = REPO_ROOT / "Notes"

WORK_TYPES = {"meeting", "call", "interview"}

WORK_BODY = """## Notes

-

## Decisions

| Decision | Owner | Rationale |
|---|---|---|
| _none recorded_ |  |  |

## Action items

| Action | Owner | Due |
|---|---|---|
| _none recorded_ |  |  |

## Open questions

- _none recorded_

## Systems and artifacts mentioned

- _none recorded_

## Promotion checklist

- [ ] Domain details / discovery page
- [ ] Architecture design decisions
- [ ] Status blockers / next
- [ ] ADR for any durable decision above
"""

PERSONAL_BODY = """## Notes

-

## Decisions

| Decision | Owner | Rationale |
|---|---|---|
| _none recorded_ |  |  |

## Action items

| Action | Owner | Due |
|---|---|---|
| _none recorded_ |  |  |

## Open questions

- _none recorded_

## References mentioned

- _none recorded_

## Follow-up

- [ ] Anything here worth writing up properly?
- [ ] Anything here that is really a task?
"""


def open_in_editor(path: Path) -> None:
    editor = os.environ.get("EDITOR") or os.environ.get("VISUAL")
    try:
        if editor:
            subprocess.run([editor, str(path)], check=False)
        elif sys.platform == "win32":
            os.startfile(str(path))  # type: ignore[attr-defined]
        elif sys.platform == "darwin":
            subprocess.run(["open", str(path)], check=False)
        else:
            subprocess.run(["xdg-open", str(path)], check=False)
    except OSError as e:
        print(f"  (could not open an editor: {e})", file=sys.stderr)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("title", help="Note title")
    parser.add_argument("--type", dest="note_type", default="journal", choices=NOTE_TYPES)
    parser.add_argument("--date", dest="note_date", help="YYYY-MM-DD (default: today)")
    parser.add_argument("--domain", default="", help="Domain slug or personal topic")
    parser.add_argument("--attendees", help="Comma-separated people")
    parser.add_argument("--tags", help="Comma-separated tags")
    parser.add_argument("--open", action="store_true", help="Open the note in your editor")
    parser.add_argument("--force", action="store_true", help="Overwrite an existing note")
    args = parser.parse_args()

    note_date = (
        datetime.strptime(args.note_date, "%Y-%m-%d").date().isoformat()
        if args.note_date
        else date.today().isoformat()
    )
    slug = slugify(args.title, fallback="note")
    is_work = args.note_type in WORK_TYPES
    people_label = "Attendees" if is_work else "People"
    attendees = split_csv(args.attendees)

    note = f"""---
type: {args.note_type}
date: {note_date}
title: {yaml_scalar(args.title)}
slug: {slug}
domain: {yaml_scalar(args.domain)}
attendees: {yaml_list(attendees)}
tags: {yaml_list(split_csv(args.tags))}
systems: []
source: "typed"
duration_minutes: 
transcript: ""
decisions_count: 0
actions_count: 0
promoted: false
---
# {args.title}

**Date:** {note_date}  **Domain:** {args.domain or "_unassigned_"}  **{people_label}:** {", ".join(attendees) or "_n/a_"}

{WORK_BODY if is_work else PERSONAL_BODY}"""

    path = NOTES_DIR / note_date[:4] / f"{note_date}-{slug}.md"
    if path.exists() and not args.force:
        print(f"Already exists: {path.relative_to(REPO_ROOT)} (use --force)", file=sys.stderr)
        return 1
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(note, encoding="utf-8")
    print(f"Wrote {path.relative_to(REPO_ROOT)}")

    if args.open:
        open_in_editor(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
