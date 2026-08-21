#!/usr/bin/env python3
"""Index documents into the same corpus as notes and transcripts.

The point of the notebook is one retrieval surface over *everything* you have:
meetings you recorded, notes you typed, and the documents people sent you.
This pulls text out of a file (or a whole folder) and lands it in `Notes/` in
the same shape as everything else, so one query reaches all of it.

Usage:
  python tools/ingest_document.py spec.pdf --domain orders --tags "spec, vendor"
  python tools/ingest_document.py --dir ./inbox --recursive          # bulk index a folder
  python tools/ingest_document.py report.docx --llm                  # summarize on the way in

Supported: .pdf .docx .pptx .xlsx .md .txt .html .htm .csv .vtt .srt .json
Optional extractors:  pip install -r tools/requirements-ingest.txt

Writes:
  Notes/documents/{slug}.md              document note (front matter + summary)
  Notes/documents/text/{slug}.txt        extracted plain text
"""

from __future__ import annotations

import argparse
import html as html_mod
import json
import re
import sys
from datetime import date
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ingest_transcript import (  # noqa: E402
    DEFAULT_LLM_BASE_URL,
    DEFAULT_LLM_MODEL,
    slugify,
    split_csv,
    structure_with_llm,
    yaml_list,
    yaml_scalar,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
DOCS_DIR = REPO_ROOT / "Notes" / "documents"
TEXT_DIR = DOCS_DIR / "text"

TEXT_SUFFIXES = {".md", ".txt", ".csv", ".vtt", ".srt", ".json"}
HTML_SUFFIXES = {".html", ".htm"}
SUPPORTED = TEXT_SUFFIXES | HTML_SUFFIXES | {".pdf", ".docx", ".pptx", ".xlsx"}

MAX_EXCERPT_CHARS = 1500
TAG_RE = re.compile(r"<[^>]+>")
SCRIPT_RE = re.compile(r"<(script|style)[^>]*>.*?</\1>", re.S | re.I)


class MissingExtractor(RuntimeError):
    """Raised when the optional library for a file type is not installed."""


# --------------------------------------------------------------------------- #
# Extractors
# --------------------------------------------------------------------------- #

def extract_pdf(path: Path) -> str:
    try:
        from pypdf import PdfReader
    except ImportError as e:
        raise MissingExtractor("pypdf (pip install pypdf)") from e
    reader = PdfReader(str(path))
    return "\n\n".join((page.extract_text() or "") for page in reader.pages)


def extract_docx(path: Path) -> str:
    try:
        import docx
    except ImportError as e:
        raise MissingExtractor("python-docx (pip install python-docx)") from e
    document = docx.Document(str(path))
    parts = [p.text for p in document.paragraphs if p.text.strip()]
    for table in document.tables:
        for row in table.rows:
            cells = [c.text.strip() for c in row.cells]
            if any(cells):
                parts.append(" | ".join(cells))
    return "\n".join(parts)


def extract_pptx(path: Path) -> str:
    try:
        from pptx import Presentation
    except ImportError as e:
        raise MissingExtractor("python-pptx (pip install python-pptx)") from e
    parts: list[str] = []
    for i, slide in enumerate(Presentation(str(path)).slides, start=1):
        parts.append(f"--- Slide {i} ---")
        for shape in slide.shapes:
            if shape.has_text_frame and shape.text_frame.text.strip():
                parts.append(shape.text_frame.text.strip())
    return "\n".join(parts)


def extract_xlsx(path: Path) -> str:
    try:
        from openpyxl import load_workbook
    except ImportError as e:
        raise MissingExtractor("openpyxl (pip install openpyxl)") from e
    parts: list[str] = []
    workbook = load_workbook(str(path), read_only=True, data_only=True)
    for sheet in workbook.worksheets:
        parts.append(f"--- Sheet: {sheet.title} ---")
        for row in sheet.iter_rows(values_only=True):
            cells = [str(c) for c in row if c is not None]
            if cells:
                parts.append(" | ".join(cells))
    return "\n".join(parts)


def extract_html(path: Path) -> str:
    raw = path.read_text(encoding="utf-8", errors="replace")
    raw = SCRIPT_RE.sub(" ", raw)
    text = TAG_RE.sub(" ", raw)
    return re.sub(r"\n\s*\n\s*\n+", "\n\n", html_mod.unescape(text))


def extract_text(path: Path) -> str:
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        return extract_pdf(path)
    if suffix == ".docx":
        return extract_docx(path)
    if suffix == ".pptx":
        return extract_pptx(path)
    if suffix == ".xlsx":
        return extract_xlsx(path)
    if suffix in HTML_SUFFIXES:
        return extract_html(path)
    if suffix == ".json":
        try:
            data = json.loads(path.read_text(encoding="utf-8", errors="replace"))
            return json.dumps(data, indent=2)[:200_000]
        except json.JSONDecodeError:
            pass
    return path.read_text(encoding="utf-8", errors="replace")


# --------------------------------------------------------------------------- #
# Note building
# --------------------------------------------------------------------------- #

def clean(text: str) -> str:
    text = re.sub(r"[ \t]+", " ", text or "")
    text = re.sub(r"\n\s*\n\s*\n+", "\n\n", text)
    return text.strip()


def build_document_note(
    *,
    title: str,
    slug: str,
    doc_date: str,
    source_path: Path,
    domain: str,
    tags: list[str],
    text: str,
    text_rel: str,
    structured: dict[str, Any],
) -> str:
    words = len(text.split())
    summary = str(structured.get("summary") or "").strip()
    topics = [str(t) for t in (structured.get("topics") or [])]
    systems = [str(s) for s in (structured.get("systems") or [])]
    excerpt = clean(text)[:MAX_EXCERPT_CHARS]

    front_matter = "\n".join(
        [
            "---",
            "type: document",
            f"date: {doc_date}",
            f"title: {yaml_scalar(title)}",
            f"slug: {slug}",
            f"domain: {yaml_scalar(domain)}",
            "attendees: []",
            f"tags: {yaml_list(tags or topics)}",
            f"systems: {yaml_list(systems)}",
            f"source: {yaml_scalar(source_path.name)}",
            f"source_path: {yaml_scalar(str(source_path))}",
            f"format: {source_path.suffix.lstrip('.').lower()}",
            f"words: {words}",
            f"text_file: {yaml_scalar(text_rel)}",
            "decisions_count: 0",
            "actions_count: 0",
            "promoted: false",
            "---",
        ]
    )

    return front_matter + f"""
# {title}

**Indexed:** {doc_date}  **Source:** `{source_path.name}`  **Length:** {words:,} words

## Summary

{summary or "_Run with --llm to summarize, or write one here._"}

## Excerpt

```
{excerpt}{"…" if len(clean(text)) > MAX_EXCERPT_CHARS else ""}
```

## Full text

[Extracted text]({text_rel})

## Follow-up

- [ ] Does this change anything the site currently states?
- [ ] Worth linking from a domain or platform page?
"""


DOC_PROMPT_KIND = "document"


def infer_title(path: Path, text: str) -> str:
    """Prefer a title the document declares over the filename."""
    heading = re.search(r"^#\s+(.+)$", text, re.M)
    if heading and len(heading.group(1).strip()) > 2:
        return heading.group(1).strip()
    for line in text.split("\n"):
        line = line.strip()
        if 3 < len(line) < 120:
            return line
    return path.stem.replace("_", " ").replace("-", " ").strip()


def ingest_one(path: Path, args: argparse.Namespace) -> bool:
    if path.suffix.lower() not in SUPPORTED:
        print(f"  skip {path.name}: unsupported type")
        return False

    try:
        raw_text = extract_text(path)
    except MissingExtractor as e:
        print(f"  skip {path.name}: needs {e}", file=sys.stderr)
        return False
    except Exception as e:  # a corrupt or password-protected file should not stop a bulk run
        print(f"  skip {path.name}: extraction failed ({e})", file=sys.stderr)
        return False

    text = clean(raw_text)
    if len(text) < 40:
        print(f"  skip {path.name}: no extractable text (scanned image? needs OCR)")
        return False

    title = args.title or infer_title(path, text)
    slug = slugify(title, fallback=slugify(path.stem))
    doc_date = args.doc_date or date.fromtimestamp(path.stat().st_mtime).isoformat()

    note_path = DOCS_DIR / f"{slug}.md"
    text_path = TEXT_DIR / f"{slug}.txt"
    if note_path.exists() and not args.force:
        print(f"  skip {path.name}: already indexed (use --force)")
        return False

    structured: dict[str, Any] = {}
    if args.llm:
        print(f"  → summarizing {path.name} …", flush=True)
        structured = structure_with_llm(text, args.llm_base_url, args.llm_model, kind=DOC_PROMPT_KIND)

    note = build_document_note(
        title=title,
        slug=slug,
        doc_date=doc_date,
        source_path=path,
        domain=args.domain,
        tags=split_csv(args.tags),
        text=text,
        text_rel=f"text/{slug}.txt",
        structured=structured,
    )

    if args.dry_run:
        print(f"--- would write Notes/documents/{slug}.md ({len(text.split()):,} words) ---")
        return True

    DOCS_DIR.mkdir(parents=True, exist_ok=True)
    TEXT_DIR.mkdir(parents=True, exist_ok=True)
    note_path.write_text(note, encoding="utf-8")
    text_path.write_text(text, encoding="utf-8")
    print(f"  indexed {path.name} → Notes/documents/{slug}.md")
    return True


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("document", nargs="?", type=Path, help="File to index")
    parser.add_argument("--dir", type=Path, help="Index every supported file in this folder")
    parser.add_argument("--recursive", action="store_true", help="With --dir, recurse into subfolders")
    parser.add_argument("--title", help="Override the title (single file only)")
    parser.add_argument("--date", dest="doc_date", help="Override the date YYYY-MM-DD")
    parser.add_argument("--domain", default="", help="Domain slug or topic")
    parser.add_argument("--tags", help="Comma-separated tags")
    parser.add_argument("--llm", action="store_true", help="Summarize via an OpenAI-compatible LLM")
    parser.add_argument("--llm-base-url", default=DEFAULT_LLM_BASE_URL)
    parser.add_argument("--llm-model", default=DEFAULT_LLM_MODEL)
    parser.add_argument("--force", action="store_true", help="Re-index files already indexed")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    if not args.document and not args.dir:
        parser.error("give a file, or --dir to bulk index a folder")
    if args.dir and args.title:
        parser.error("--title applies to a single file only")

    targets: list[Path] = []
    if args.document:
        if not args.document.exists():
            print(f"Not found: {args.document}", file=sys.stderr)
            return 1
        targets.append(args.document)
    if args.dir:
        if not args.dir.is_dir():
            print(f"Not a folder: {args.dir}", file=sys.stderr)
            return 1
        pattern = "**/*" if args.recursive else "*"
        targets += sorted(
            p for p in args.dir.glob(pattern) if p.is_file() and p.suffix.lower() in SUPPORTED
        )

    if not targets:
        print("Nothing to index.", file=sys.stderr)
        return 1

    print(f"Indexing {len(targets)} file(s) …")
    indexed = sum(1 for path in targets if ingest_one(path, args))
    print(f"Indexed {indexed} of {len(targets)} file(s)")
    if indexed and not args.dry_run:
        print("Next: python tools/render_notes.py && python tools/build_search_index.py --keyword-only")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
