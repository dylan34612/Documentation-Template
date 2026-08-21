#!/usr/bin/env python3
"""Normalize any transcript into a structured, searchable note.

Capture and speech-to-text are delegated to whatever recorder you like
(Hyprnote/anarlog, Meetily, Vexa, plain whisper.cpp ...). This script takes
whatever transcript file that tool produces and lands it in the notebook in one
consistent shape, so the whole corpus stays greppable and indexable.

Works for work meetings and personal recordings alike — set --type.

Usage:
  python tools/ingest_transcript.py rec.vtt --title "Orders ingestion sync" --domain orders
  python tools/ingest_transcript.py rec.json --llm              # structure with a local LLM
  python tools/ingest_transcript.py voice.m4a.txt --type idea   # personal voice memo

Accepts WebVTT (.vtt), SubRip (.srt), Whisper / WhisperX / notetaker JSON,
or plain text / markdown.

Writes:
  Notes/{YYYY}/{YYYY-MM-DD}-{slug}.md                 structured note (front matter + sections)
  Notes/transcripts/{YYYY}/{YYYY-MM-DD}-{slug}.txt    speaker-labelled transcript

Then:
  python tools/render_notes.py             # notes -> archive/ HTML pages
  python tools/build_search_index.py --keyword-only
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import urllib.error
import urllib.request
from datetime import date, datetime
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
NOTES_DIR = REPO_ROOT / "Notes"
TRANSCRIPT_DIR = NOTES_DIR / "transcripts"

DEFAULT_LLM_BASE_URL = os.environ.get("MEETING_LLM_BASE_URL", "http://localhost:11434/v1")
DEFAULT_LLM_MODEL = os.environ.get("MEETING_LLM_MODEL", "llama3.1:8b")
MAX_LLM_TRANSCRIPT_CHARS = 60_000

# Note types the notebook understands. `meeting` is the work default; the rest
# exist so the same pipeline carries personal capture.
# Transcript-backed types. `document` is produced by ingest_document.py instead.
NOTE_TYPES = ("meeting", "call", "interview", "journal", "idea", "reading", "lecture")

TS_RE = re.compile(r"(\d{1,2}):(\d{2}):(\d{2})[.,](\d{1,3})|(\d{1,2}):(\d{2})[.,](\d{1,3})")
VTT_VOICE_RE = re.compile(r"<v\s+([^>]+)>(.*?)(?:</v>|$)", re.S)
SPEAKER_LINE_RE = re.compile(r"^\s*(?:\[?\d{1,2}:\d{2}(?::\d{2})?\]?\s*)?([A-Z][\w .'-]{0,40}?)\s*:\s+(.*)$")
TAG_RE = re.compile(r"<[^>]+>")


# --------------------------------------------------------------------------- #
# Transcript parsing
# --------------------------------------------------------------------------- #

def _ts_to_seconds(text: str) -> float | None:
    m = TS_RE.search(text or "")
    if not m:
        return None
    if m.group(1) is not None:
        h, mm, ss, ms = m.group(1), m.group(2), m.group(3), m.group(4)
        return int(h) * 3600 + int(mm) * 60 + int(ss) + int(ms.ljust(3, "0")) / 1000.0
    mm, ss, ms = m.group(5), m.group(6), m.group(7)
    return int(mm) * 60 + int(ss) + int(ms.ljust(3, "0")) / 1000.0


def _strip_tags(text: str) -> str:
    return TAG_RE.sub("", text or "").strip()


def parse_vtt_or_srt(raw: str) -> list[dict[str, Any]]:
    segments: list[dict[str, Any]] = []
    for block in re.split(r"\n\s*\n", raw.replace("\r\n", "\n")):
        lines = [ln for ln in block.strip().split("\n") if ln.strip()]
        if not lines:
            continue
        if lines[0].strip().upper().startswith("WEBVTT"):
            lines = lines[1:]
        if not lines:
            continue
        cue_start: float | None = None
        cue_end: float | None = None
        text_lines: list[str] = []
        for line in lines:
            if "-->" in line:
                left, _, right = line.partition("-->")
                cue_start = _ts_to_seconds(left)
                cue_end = _ts_to_seconds(right)
                continue
            if cue_start is None and re.fullmatch(r"\d+", line.strip()):
                continue  # SRT cue number
            text_lines.append(line)
        if not text_lines:
            continue

        speaker = ""
        body_parts: list[str] = []
        for line in text_lines:
            voice = VTT_VOICE_RE.search(line)
            if voice:
                speaker = speaker or voice.group(1).strip()
                body_parts.append(_strip_tags(voice.group(2)))
                continue
            named = SPEAKER_LINE_RE.match(_strip_tags(line))
            if named and not body_parts:
                speaker = speaker or named.group(1).strip()
                body_parts.append(named.group(2).strip())
                continue
            body_parts.append(_strip_tags(line))

        text = " ".join(p for p in body_parts if p).strip()
        if text:
            segments.append({"start": cue_start, "end": cue_end, "speaker": speaker, "text": text})
    return segments


def _find_segment_list(data: Any) -> list[dict[str, Any]]:
    """Locate the first list of dicts that looks like transcript segments."""
    if isinstance(data, list):
        if data and isinstance(data[0], dict) and any(
            k in data[0] for k in ("text", "transcript", "content", "words")
        ):
            return data
        return []
    if isinstance(data, dict):
        for key in ("segments", "transcript", "transcripts", "results", "blocks", "utterances", "chunks"):
            found = _find_segment_list(data.get(key))
            if found:
                return found
        for value in data.values():
            found = _find_segment_list(value)
            if found:
                return found
    return []


def parse_json(raw: str) -> list[dict[str, Any]]:
    data = json.loads(raw)
    raw_segments = _find_segment_list(data)
    segments: list[dict[str, Any]] = []
    for item in raw_segments:
        if not isinstance(item, dict):
            continue
        text = ""
        for key in ("text", "transcript", "content", "sentence"):
            value = item.get(key)
            if isinstance(value, str) and value.strip():
                text = value.strip()
                break
        if not text:
            continue
        speaker = ""
        for key in ("speaker", "speaker_label", "speaker_id", "spk", "name"):
            value = item.get(key)
            if isinstance(value, (str, int)) and str(value).strip():
                speaker = str(value).strip()
                break
        start = item.get("start", item.get("start_time", item.get("offset")))
        end = item.get("end", item.get("end_time"))
        segments.append(
            {
                "start": float(start) if isinstance(start, (int, float)) else None,
                "end": float(end) if isinstance(end, (int, float)) else None,
                "speaker": speaker,
                "text": text,
            }
        )
    return segments


def parse_plain(raw: str) -> list[dict[str, Any]]:
    segments: list[dict[str, Any]] = []
    for line in raw.replace("\r\n", "\n").split("\n"):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        start = _ts_to_seconds(line)
        named = SPEAKER_LINE_RE.match(line)
        if named:
            segments.append(
                {"start": start, "end": None, "speaker": named.group(1).strip(), "text": named.group(2).strip()}
            )
        else:
            segments.append({"start": start, "end": None, "speaker": "", "text": line})
    return segments


def parse_transcript(path: Path) -> list[dict[str, Any]]:
    raw = path.read_text(encoding="utf-8", errors="replace")
    suffix = path.suffix.lower()
    if suffix == ".json":
        return parse_json(raw)
    if suffix in {".vtt", ".srt"}:
        return parse_vtt_or_srt(raw)
    if "-->" in raw[:2000]:
        return parse_vtt_or_srt(raw)
    if raw.lstrip()[:1] in {"{", "["}:
        try:
            return parse_json(raw)
        except json.JSONDecodeError:
            pass
    return parse_plain(raw)


def merge_turns(segments: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Collapse consecutive segments from the same speaker into one turn."""
    turns: list[dict[str, Any]] = []
    for seg in segments:
        text = (seg.get("text") or "").strip()
        if not text:
            continue
        speaker = (seg.get("speaker") or "").strip()
        if turns and turns[-1]["speaker"] == speaker and len(turns[-1]["text"]) < 1500:
            turns[-1]["text"] = f"{turns[-1]['text']} {text}".strip()
            if seg.get("end") is not None:
                turns[-1]["end"] = seg["end"]
            continue
        turns.append({"start": seg.get("start"), "end": seg.get("end"), "speaker": speaker, "text": text})
    return turns


def format_clock(seconds: float | None) -> str:
    if seconds is None:
        return ""
    total = int(seconds)
    return f"{total // 3600:02d}:{(total % 3600) // 60:02d}:{total % 60:02d}"


def render_transcript(turns: list[dict[str, Any]]) -> str:
    lines: list[str] = []
    for turn in turns:
        clock = format_clock(turn.get("start"))
        speaker = turn.get("speaker") or "Speaker"
        prefix = f"[{clock}] {speaker}:" if clock else f"{speaker}:"
        lines.append(f"{prefix} {turn['text']}")
    return "\n\n".join(lines) + "\n"


# --------------------------------------------------------------------------- #
# Optional LLM structuring
# --------------------------------------------------------------------------- #

STRUCTURE_PROMPT = """You are summarizing a {kind} transcript for a personal knowledge \
notebook. Return ONLY a JSON object, no prose, with these keys:

  "title":       short descriptive title (max 8 words)
  "summary":     3-6 sentence plain summary of what was discussed and why it matters
  "topics":      array of 3-8 short topic tags (lowercase, kebab-case)
  "attendees":   array of speaker names actually present in the transcript
  "decisions":   array of {"decision": str, "owner": str, "rationale": str}
  "actions":     array of {"action": str, "owner": str, "due": str}
  "questions":   array of open questions left unresolved
  "systems":     array of named systems, tables, pipelines or services discussed

Rules:
- Never invent attendees, owners, dates or commitments that are not in the transcript.
- Use "" for an unknown owner or due date rather than guessing.
- A decision is a durable choice; an action is a task someone owns.

Transcript:
"""


def structure_with_llm(
    transcript: str, base_url: str, model: str, kind: str = "meeting", timeout: int = 300
) -> dict[str, Any]:
    prompt = STRUCTURE_PROMPT.format(kind=kind) + transcript[:MAX_LLM_TRANSCRIPT_CHARS]
    payload = {
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0.1,
        "stream": False,
    }
    request = urllib.request.Request(
        base_url.rstrip("/") + "/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    api_key = os.environ.get("MEETING_LLM_API_KEY")
    if api_key:
        request.add_header("Authorization", f"Bearer {api_key}")

    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            body = json.loads(response.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError) as e:
        print(f"  ! LLM call failed ({e}); writing note with empty sections.", file=sys.stderr)
        return {}

    content = ""
    try:
        content = body["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError):
        print("  ! Unexpected LLM response shape; writing note with empty sections.", file=sys.stderr)
        return {}

    match = re.search(r"\{.*\}", content, re.S)
    if not match:
        print("  ! LLM did not return JSON; writing note with empty sections.", file=sys.stderr)
        return {}
    try:
        parsed = json.loads(match.group(0))
    except json.JSONDecodeError:
        print("  ! LLM returned invalid JSON; writing note with empty sections.", file=sys.stderr)
        return {}
    return parsed if isinstance(parsed, dict) else {}


# --------------------------------------------------------------------------- #
# Note rendering
# --------------------------------------------------------------------------- #

def slugify(text: str, fallback: str = "meeting") -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", (text or "").lower()).strip("-")
    return slug[:60] or fallback


def yaml_list(values: list[str]) -> str:
    cleaned = [str(v).replace('"', "'").strip() for v in values if str(v).strip()]
    return "[" + ", ".join(f'"{v}"' for v in cleaned) + "]"


def yaml_scalar(value: str) -> str:
    return '"' + str(value or "").replace('"', "'").strip() + '"'


def _rows(items: list[dict[str, Any]], columns: list[str], empty: str) -> str:
    header = "| " + " | ".join(c.title() for c in columns) + " |"
    divider = "|" + "|".join("---" for _ in columns) + "|"
    if not items:
        return f"{header}\n{divider}\n| {empty} | " + " | ".join("" for _ in columns[1:]) + " |"
    lines = [header, divider]
    for item in items:
        if not isinstance(item, dict):
            item = {columns[0]: str(item)}
        cells = [str(item.get(c, "") or "").replace("|", "\\|").strip() for c in columns]
        if not cells[0]:
            continue
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines)


def _bullets(items: list[str], empty: str) -> str:
    cleaned = [str(i).strip() for i in items if str(i).strip()]
    if not cleaned:
        return f"- _{empty}_"
    return "\n".join(f"- {i}" for i in cleaned)


def build_note(
    *,
    note_type: str,
    meeting_date: str,
    title: str,
    slug: str,
    attendees: list[str],
    domain: str,
    tags: list[str],
    source: str,
    duration_minutes: int | None,
    transcript_rel: str,
    structured: dict[str, Any],
) -> str:
    summary = str(structured.get("summary") or "").strip()
    decisions = structured.get("decisions") or []
    actions = structured.get("actions") or []
    questions = structured.get("questions") or []
    systems = structured.get("systems") or []

    front_matter = "\n".join(
        [
            "---",
            f"type: {note_type}",
            f"date: {meeting_date}",
            f"title: {yaml_scalar(title)}",
            f"slug: {slug}",
            f"domain: {yaml_scalar(domain)}",
            f"attendees: {yaml_list(attendees)}",
            f"tags: {yaml_list(tags)}",
            f"systems: {yaml_list([str(s) for s in systems])}",
            f"source: {yaml_scalar(source)}",
            f"duration_minutes: {duration_minutes if duration_minutes is not None else ''}",
            f"transcript: {yaml_scalar(transcript_rel)}",
            f"decisions_count: {len([d for d in decisions if isinstance(d, dict) and d.get('decision')])}",
            f"actions_count: {len([a for a in actions if isinstance(a, dict) and a.get('action')])}",
            f"promoted: false",
            "---",
        ]
    )

    is_work = note_type in {"meeting", "call", "interview"}
    people_label = "Attendees" if is_work else "People"
    systems_label = "Systems and artifacts mentioned" if is_work else "References mentioned"
    checklist_label = "Promotion checklist" if is_work else "Follow-up"
    checklist = (
        "- [ ] Domain details / discovery page\n"
        "- [ ] Architecture design decisions\n"
        "- [ ] Status blockers / next\n"
        "- [ ] ADR for any durable decision above"
        if is_work
        else "- [ ] Anything here worth writing up properly?\n"
        "- [ ] Anything here that is really a task?"
    )
    body = f"""
# {title}

**Date:** {meeting_date}  **Domain:** {domain or "_unassigned_"}  **{people_label}:** {", ".join(attendees) or "_unknown_"}

## Summary

{summary or "_Run with --llm, or summarize by hand. The transcript is linked below._"}

## Decisions

{_rows([d for d in decisions if isinstance(d, dict)], ["decision", "owner", "rationale"], "_none recorded_")}

## Action items

{_rows([a for a in actions if isinstance(a, dict)], ["action", "owner", "due"], "_none recorded_")}

## Open questions

{_bullets([str(q) for q in questions], "none recorded")}

## {systems_label}

{_bullets([str(s) for s in systems], "none recorded")}

## Transcript

[Full speaker-labelled transcript]({transcript_rel})

## {checklist_label}

{checklist}
"""
    return front_matter + body


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #

def infer_date(path: Path, override: str | None) -> str:
    if override:
        return datetime.strptime(override, "%Y-%m-%d").date().isoformat()
    match = re.search(r"(20\d{2})[-_]?(\d{2})[-_]?(\d{2})", path.name)
    if match:
        try:
            return date(int(match.group(1)), int(match.group(2)), int(match.group(3))).isoformat()
        except ValueError:
            pass
    return date.fromtimestamp(path.stat().st_mtime).isoformat()


def split_csv(value: str | None) -> list[str]:
    if not value:
        return []
    return [part.strip() for part in value.split(",") if part.strip()]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("transcript", type=Path, help="Transcript file (.vtt, .srt, .json, .txt, .md)")
    parser.add_argument("--title", help="Meeting title (defaults to the LLM's title, then the filename)")
    parser.add_argument("--date", dest="meeting_date", help="Meeting date YYYY-MM-DD (default: from filename or mtime)")
    parser.add_argument(
        "--type", dest="note_type", default="meeting", choices=NOTE_TYPES,
        help="Note type (default: meeting). Personal capture: journal, idea, reading, lecture",
    )
    parser.add_argument("--domain", default="", help="Domain slug or personal topic this note belongs to")
    parser.add_argument("--attendees", help="Comma-separated attendee names")
    parser.add_argument("--tags", help="Comma-separated tags")
    parser.add_argument("--source", default="", help="Recorder that produced the transcript (e.g. hyprnote, meetily)")
    parser.add_argument("--llm", action="store_true", help="Structure the note with an OpenAI-compatible LLM")
    parser.add_argument("--llm-base-url", default=DEFAULT_LLM_BASE_URL, help=f"default: {DEFAULT_LLM_BASE_URL}")
    parser.add_argument("--llm-model", default=DEFAULT_LLM_MODEL, help=f"default: {DEFAULT_LLM_MODEL}")
    parser.add_argument("--force", action="store_true", help="Overwrite an existing note for the same date + slug")
    parser.add_argument("--dry-run", action="store_true", help="Print what would be written and exit")
    args = parser.parse_args()

    if not args.transcript.exists():
        print(f"Transcript not found: {args.transcript}", file=sys.stderr)
        return 1

    segments = parse_transcript(args.transcript)
    turns = merge_turns(segments)
    if not turns:
        print(f"No transcript text parsed from {args.transcript}", file=sys.stderr)
        return 1

    transcript_text = render_transcript(turns)
    meeting_date = infer_date(args.transcript, args.meeting_date)
    year = meeting_date[:4]

    structured: dict[str, Any] = {}
    if args.llm:
        print(f"  → structuring with {args.llm_model} at {args.llm_base_url} …", flush=True)
        structured = structure_with_llm(
            transcript_text, args.llm_base_url, args.llm_model, kind=args.note_type
        )

    title = args.title or str(structured.get("title") or "").strip() or args.transcript.stem.replace("_", " ").replace("-", " ").title()
    slug = slugify(title, fallback=slugify(args.transcript.stem))

    attendees = split_csv(args.attendees)
    if not attendees:
        attendees = [str(a).strip() for a in (structured.get("attendees") or []) if str(a).strip()]
    if not attendees:
        attendees = sorted({t["speaker"] for t in turns if t["speaker"]})

    tags = split_csv(args.tags) or [str(t).strip() for t in (structured.get("topics") or []) if str(t).strip()]

    ends = [t["end"] for t in turns if t.get("end") is not None]
    starts = [t["start"] for t in turns if t.get("start") is not None]
    duration_minutes = int((max(ends) - min(starts)) / 60) if ends and starts else None

    note_path = NOTES_DIR / year / f"{meeting_date}-{slug}.md"
    transcript_path = TRANSCRIPT_DIR / year / f"{meeting_date}-{slug}.txt"
    transcript_rel = os.path.relpath(transcript_path, note_path.parent).replace("\\", "/")

    note = build_note(
        note_type=args.note_type,
        meeting_date=meeting_date,
        title=title,
        slug=slug,
        attendees=attendees,
        domain=args.domain,
        tags=tags,
        source=args.source,
        duration_minutes=duration_minutes,
        transcript_rel=transcript_rel,
        structured=structured,
    )

    if args.dry_run:
        print(f"--- would write {note_path.relative_to(REPO_ROOT)} ---")
        print(note)
        print(f"--- would write {transcript_path.relative_to(REPO_ROOT)} ({len(turns)} turns) ---")
        return 0

    if note_path.exists() and not args.force:
        print(f"Refusing to overwrite {note_path.relative_to(REPO_ROOT)} (use --force)", file=sys.stderr)
        return 1

    note_path.parent.mkdir(parents=True, exist_ok=True)
    transcript_path.parent.mkdir(parents=True, exist_ok=True)
    note_path.write_text(note, encoding="utf-8")
    transcript_path.write_text(transcript_text, encoding="utf-8")

    print(f"Wrote {note_path.relative_to(REPO_ROOT)}")
    print(f"Wrote {transcript_path.relative_to(REPO_ROOT)} ({len(turns)} turns)")
    print("Next: python tools/render_notes.py && python tools/build_search_index.py --keyword-only")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
