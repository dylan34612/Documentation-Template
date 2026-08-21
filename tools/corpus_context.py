#!/usr/bin/env python3
"""Assemble a context pack from the whole note corpus.

This is the piece no off-the-shelf notetaker gives you: notetakers summarize
*one* meeting, but documentation is written from *many*. Point this at a topic
and it returns a compact, citation-carrying digest of every relevant meeting —
small enough to paste into an agent prompt, structured enough to write from.

Usage:
  python tools/corpus_context.py --query "cdc ingestion"
  python tools/corpus_context.py --domain orders --since 2026-01-01
  python tools/corpus_context.py --decisions                    # decision ledger, all meetings
  python tools/corpus_context.py --query "schema drift" --include-transcripts -o pack.md
  python tools/corpus_context.py --type journal --since 2026-01-01   # personal notes only

Reads:  Notes/**/*.md with a recognized `type:` in front matter (+ linked transcripts)
Writes: markdown (default) or JSON, to stdout or --output
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
from render_notes import NOTE_TYPES, parse_front_matter  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[1]
NOTES_DIR = REPO_ROOT / "Notes"

WORD_RE = re.compile(r"[a-z0-9_]+")
STOPWORDS = {
    "the", "a", "an", "and", "or", "of", "to", "in", "for", "on", "is", "are",
    "was", "were", "we", "our", "it", "that", "this", "with", "as", "by", "be",
}
FIELD_WEIGHTS = {"title": 5.0, "tags": 3.0, "systems": 3.0, "domain": 3.0, "summary": 2.0, "body": 1.0}
TRANSCRIPT_WINDOW = 400
MAX_TRANSCRIPT_EXCERPTS = 3


def tokenize(text: str) -> list[str]:
    return [w for w in WORD_RE.findall((text or "").lower()) if w not in STOPWORDS and len(w) > 1]


# --------------------------------------------------------------------------- #
# Note loading
# --------------------------------------------------------------------------- #

def section(body: str, heading: str) -> str:
    """Return the markdown under a `## heading`, up to the next `## `."""
    match = re.search(rf"^##\s+{re.escape(heading)}\s*$", body, re.M | re.I)
    if not match:
        return ""
    rest = body[match.end():]
    nxt = re.search(r"^##\s+", rest, re.M)
    return (rest[: nxt.start()] if nxt else rest).strip()


def parse_table(markdown: str) -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    lines = [ln.strip() for ln in markdown.split("\n") if ln.strip().startswith("|")]
    if len(lines) < 2:
        return rows
    header = [c.strip().lower() for c in lines[0].strip("|").split("|")]
    for line in lines[2:]:
        cells = [c.strip() for c in line.strip("|").split("|")]
        if not any(cells) or not cells[0] or cells[0].startswith("_"):
            continue
        rows.append({header[i]: cells[i] for i in range(min(len(header), len(cells)))})
    return rows


def parse_bullets(markdown: str) -> list[str]:
    out: list[str] = []
    for line in markdown.split("\n"):
        line = line.strip()
        if line.startswith(("- ", "* ")):
            item = line[2:].strip()
            if item and not (item.startswith("_") and item.endswith("_")):
                out.append(item)
    return out


def _first_real(*candidates: str) -> str:
    """Return the first section that is not an italic placeholder like _none yet_."""
    for text in candidates:
        stripped = (text or "").strip()
        if stripped and not (stripped.startswith("_") and stripped.endswith("_")):
            return stripped
    return ""


def load_corpus() -> list[dict[str, Any]]:
    meetings: list[dict[str, Any]] = []
    if not NOTES_DIR.exists():
        return meetings
    for path in sorted(NOTES_DIR.rglob("*.md")):
        text = path.read_text(encoding="utf-8", errors="replace")
        front, body = parse_front_matter(text)
        note_type = str(front.get("type") or "")
        if note_type not in NOTE_TYPES:
            continue
        transcript_path: Path | None = None
        rel = str(front.get("transcript") or front.get("text_file") or "")
        if rel:
            candidate = (path.parent / rel).resolve()
            if candidate.exists():
                transcript_path = candidate
        meetings.append(
            {
                "path": path,
                "rel_path": path.relative_to(REPO_ROOT).as_posix(),
                "note_type": note_type,
                "date": str(front.get("date") or ""),
                "title": str(front.get("title") or path.stem),
                "domain": str(front.get("domain") or ""),
                "tags": [str(t) for t in (front.get("tags") or [])],
                "systems": [str(s) for s in (front.get("systems") or [])],
                "attendees": [str(a) for a in (front.get("attendees") or [])],
                "summary": _first_real(section(body, "Summary"), section(body, "Excerpt")),
                "decisions": parse_table(section(body, "Decisions")),
                "actions": parse_table(section(body, "Action items")),
                "questions": parse_bullets(section(body, "Open questions")),
                "body": body,
                "transcript_path": transcript_path,
            }
        )
    meetings.sort(key=lambda m: m["date"], reverse=True)
    return meetings


# --------------------------------------------------------------------------- #
# Scoring
# --------------------------------------------------------------------------- #

def score(meeting: dict[str, Any], query_terms: list[str]) -> float:
    if not query_terms:
        return 1.0
    fields = {
        "title": meeting["title"],
        "tags": " ".join(meeting["tags"]),
        "systems": " ".join(meeting["systems"]),
        "domain": meeting["domain"],
        "summary": meeting["summary"],
        "body": meeting["body"],
    }
    total = 0.0
    for field, weight in FIELD_WEIGHTS.items():
        tokens = tokenize(fields.get(field, ""))
        if not tokens:
            continue
        counts: dict[str, int] = {}
        for token in tokens:
            counts[token] = counts.get(token, 0) + 1
        for term in query_terms:
            hits = counts.get(term, 0)
            if not hits:
                hits = sum(c for t, c in counts.items() if term in t)
                hits = min(hits, 3)
            if hits:
                total += weight * (1.0 + (hits - 1) * 0.3)
    return total


def transcript_excerpts(meeting: dict[str, Any], query_terms: list[str]) -> list[str]:
    path = meeting.get("transcript_path")
    if not path or not query_terms:
        return []
    text = path.read_text(encoding="utf-8", errors="replace")
    lower = text.lower()
    excerpts: list[str] = []
    used: list[tuple[int, int]] = []
    for term in query_terms:
        for match in re.finditer(re.escape(term), lower):
            start = max(0, match.start() - TRANSCRIPT_WINDOW // 2)
            end = min(len(text), match.end() + TRANSCRIPT_WINDOW // 2)
            if any(start < u_end and end > u_start for u_start, u_end in used):
                continue
            used.append((start, end))
            snippet = re.sub(r"\s+", " ", text[start:end]).strip()
            excerpts.append(f"…{snippet}…")
            if len(excerpts) >= MAX_TRANSCRIPT_EXCERPTS:
                return excerpts
    return excerpts


# --------------------------------------------------------------------------- #
# Rendering
# --------------------------------------------------------------------------- #

def render_decision_ledger(meetings: list[dict[str, Any]]) -> str:
    lines = [
        "# Decision ledger",
        "",
        "Every decision recorded across the note corpus, newest first.",
        "",
        "| Date | Decision | Owner | Domain | Source |",
        "|---|---|---|---|---|",
    ]
    count = 0
    for meeting in meetings:
        for row in meeting["decisions"]:
            decision = row.get("decision", "")
            if not decision:
                continue
            count += 1
            lines.append(
                f"| {meeting['date']} | {decision} | {row.get('owner', '') or '—'} "
                f"| {meeting['domain'] or '—'} | `{meeting['rel_path']}` |"
            )
    if not count:
        lines.append("| — | _no decisions recorded yet_ | — | — | — |")
    lines += ["", f"_{count} decision(s) across {len(meetings)} note(s)._"]
    return "\n".join(lines)


def render_pack(
    meetings: list[dict[str, Any]],
    query: str,
    query_terms: list[str],
    include_transcripts: bool,
    total_corpus: int,
) -> str:
    header = [
        "# Meeting context pack",
        "",
        f"**Query:** {query or '(everything)'}  ",
        f"**Notes included:** {len(meetings)} of {total_corpus} in corpus  ",
        f"**Date range:** {meetings[-1]['date'] if meetings else '—'} → {meetings[0]['date'] if meetings else '—'}",
        "",
        "> Written for an agent: every claim below is attributable to the note path given.",
        "> Cite the note path when you use a fact. Do not assert anything not present here.",
        "",
    ]

    open_actions: list[str] = []
    open_questions: list[str] = []
    for meeting in meetings:
        for row in meeting["actions"]:
            action = row.get("action", "")
            if action:
                open_actions.append(
                    f"- {action} — **{row.get('owner') or 'unassigned'}**"
                    f"{', due ' + row['due'] if row.get('due') else ''} "
                    f"({meeting['date']}, `{meeting['rel_path']}`)"
                )
        for question in meeting["questions"]:
            open_questions.append(f"- {question} ({meeting['date']}, `{meeting['rel_path']}`)")

    body = [render_decision_ledger(meetings).replace("# Decision ledger", "## Decisions across the corpus"), ""]

    body += ["## Outstanding actions", ""]
    body += open_actions or ["_none recorded_"]
    body += ["", "## Open questions", ""]
    body += open_questions or ["_none recorded_"]
    body += ["", "## Notes", ""]

    for meeting in meetings:
        body.append(f"### {meeting['date']} — {meeting['title']}")
        meta = [f"`{meeting['rel_path']}`", f"type: {meeting['note_type']}"]
        if meeting["domain"]:
            meta.append(f"domain: {meeting['domain']}")
        if meeting["attendees"]:
            meta.append("attendees: " + ", ".join(meeting["attendees"]))
        if meeting["tags"]:
            meta.append("tags: " + ", ".join(meeting["tags"]))
        body += ["", " · ".join(meta), ""]
        if meeting["summary"]:
            body += [meeting["summary"], ""]
        if meeting["systems"]:
            body += ["**Systems:** " + ", ".join(meeting["systems"]), ""]
        if include_transcripts:
            for excerpt in transcript_excerpts(meeting, query_terms):
                body += [f"> {excerpt}", ""]

    return "\n".join(header + body).rstrip() + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--query", default="", help="Topic to retrieve (keyword scored across notes)")
    parser.add_argument("--domain", default="", help="Restrict to one domain slug")
    parser.add_argument(
        "--type", dest="note_type", default="", choices=("",) + NOTE_TYPES,
        help="Restrict to one note type (e.g. meeting, journal, idea)",
    )
    parser.add_argument("--since", default="", help="Only meetings on/after YYYY-MM-DD")
    parser.add_argument("--until", default="", help="Only meetings on/before YYYY-MM-DD")
    parser.add_argument("--limit", type=int, default=20, help="Max meetings in the pack (default 20)")
    parser.add_argument("--decisions", action="store_true", help="Emit only the decision ledger")
    parser.add_argument("--include-transcripts", action="store_true", help="Include matching transcript excerpts")
    parser.add_argument("--format", choices=["markdown", "json"], default="markdown")
    parser.add_argument("-o", "--output", type=Path, help="Write to a file instead of stdout")
    args = parser.parse_args()

    corpus = load_corpus()
    total_corpus = len(corpus)
    if not corpus:
        print("No notes found in Notes/. Ingest one with tools/ingest_transcript.py.", file=sys.stderr)
        return 1

    selected = corpus
    if args.domain:
        selected = [m for m in selected if m["domain"] == args.domain]
    if args.note_type:
        selected = [m for m in selected if m["note_type"] == args.note_type]
    if args.since:
        selected = [m for m in selected if m["date"] >= args.since]
    if args.until:
        selected = [m for m in selected if m["date"] <= args.until]

    query_terms = tokenize(args.query)
    if query_terms:
        scored = [(score(m, query_terms), m) for m in selected]
        selected = [m for s, m in sorted(scored, key=lambda x: (-x[0], x[1]["date"])) if s > 0]
    selected = selected[: args.limit]
    selected.sort(key=lambda m: m["date"], reverse=True)

    if not selected:
        print("No notes matched those filters.", file=sys.stderr)
        return 1

    if args.format == "json":
        payload = [
            {k: v for k, v in m.items() if k not in {"path", "body", "transcript_path"}}
            for m in selected
        ]
        out = json.dumps(payload, indent=2)
    elif args.decisions:
        out = render_decision_ledger(selected)
    else:
        out = render_pack(selected, args.query, query_terms, args.include_transcripts, total_corpus)

    if args.output:
        args.output.write_text(out, encoding="utf-8")
        print(f"Wrote {args.output} ({len(selected)} note(s))", file=sys.stderr)
    else:
        print(out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
