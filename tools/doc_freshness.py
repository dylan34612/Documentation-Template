#!/usr/bin/env python3
"""Find documentation that the corpus has moved past.

Indexing everything is only half of it — documentation goes stale silently.
This compares each page on the site against the notes, transcripts and
documents captured *since that page was last touched*, and reports the pages
with new material behind them.

It never rewrites a page. It tells you which ones to look at, and can emit a
ready-to-run prompt per page so an agent does the rewrite with the evidence
attached.

Usage:
  python tools/doc_freshness.py                      # report, worst first
  python tools/doc_freshness.py --min-hits 3         # only clearly-stale pages
  python tools/doc_freshness.py --emit-prompts out/  # one prompt file per stale page
  python tools/doc_freshness.py --page governance.html

Page dates come from git history when available, else file mtime.
"""

from __future__ import annotations

import argparse
import html
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
from corpus_context import load_corpus, score, tokenize  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[1]
SKIP_DIRS = {".git", "node_modules", "__pycache__", "tools", "_domain-template", "archive", "examples"}

TITLE_RE = re.compile(r"<title>(.*?)</title>", re.S | re.I)
H_RE = re.compile(r"<h[123][^>]*>(.*?)</h[123]>", re.S | re.I)
META_RE = re.compile(r'<meta\s+name="([^"]+)"\s+content="([^"]*)"', re.I)
TAG_RE = re.compile(r"<[^>]+>")
# Relevance floor for calling a corpus item 'behind' a page. Stub pages match
# almost anything, so this is deliberately not generous.
DEFAULT_MIN_SCORE = 8.0


def strip_tags(text: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(TAG_RE.sub(" ", text or ""))).strip()


def page_date(path: Path) -> str:
    """Last change date: git if this is a repo with history for the file, else mtime."""
    try:
        result = subprocess.run(
            ["git", "log", "-1", "--format=%cs", "--", str(path.relative_to(REPO_ROOT))],
            cwd=REPO_ROOT, capture_output=True, text=True, timeout=10,
        )
        stamp = result.stdout.strip()
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", stamp):
            return stamp
    except (subprocess.SubprocessError, OSError, ValueError):
        pass
    from datetime import date
    return date.fromtimestamp(path.stat().st_mtime).isoformat()


def page_terms(path: Path) -> tuple[str, list[str], str]:
    raw = path.read_text(encoding="utf-8", errors="replace")
    meta = {name.lower(): value for name, value in META_RE.findall(raw)}
    title = strip_tags(TITLE_RE.search(raw).group(1)) if TITLE_RE.search(raw) else path.stem
    title = re.sub(r"\s*[—-]\s*.+$", "", title).strip() or path.stem

    headings = [strip_tags(h) for h in H_RE.findall(raw)[:12]]
    words = tokenize(" ".join([title, *headings, meta.get("keywords", ""), meta.get("description", "")]))

    seen: list[str] = []
    for word in words:
        if word not in seen:
            seen.append(word)
    return title, seen[:25], meta.get("domain", "")


def collect_pages(only: str | None) -> list[Path]:
    pages: list[Path] = []
    for path in sorted(REPO_ROOT.rglob("*.html")):
        if set(path.parts) & SKIP_DIRS:
            continue
        if only and path.name != only and path.relative_to(REPO_ROOT).as_posix() != only:
            continue
        pages.append(path)
    return pages


def analyze(
    pages: list[Path], corpus: list[dict[str, Any]], min_hits: int, min_score: float
) -> list[dict[str, Any]]:
    findings: list[dict[str, Any]] = []
    for path in pages:
        title, terms, domain = page_terms(path)
        if not terms:
            continue
        touched = page_date(path)

        hits: list[tuple[float, dict[str, Any]]] = []
        for note in corpus:
            if note["date"] <= touched:
                continue
            relevance = score(note, terms)
            if domain and note["domain"] == domain:
                relevance += 6.0
            if relevance >= min_score:
                hits.append((relevance, note))

        if len(hits) < min_hits:
            continue
        hits.sort(key=lambda h: -h[0])
        findings.append(
            {
                "path": path.relative_to(REPO_ROOT).as_posix(),
                "title": title,
                "touched": touched,
                "domain": domain,
                "hits": hits[:8],
                "total": len(hits),
                "top": hits[0][0],
            }
        )
    # Strongest single match first: one page badly out of date beats three vaguely touched.
    findings.sort(key=lambda f: (-f["top"], -f["total"]))
    return findings


def render_report(findings: list[dict[str, Any]], corpus_size: int) -> str:
    if not findings:
        return f"No stale pages found against {corpus_size} corpus item(s)."
    lines = [
        f"# Documentation freshness",
        "",
        f"{len(findings)} page(s) have corpus material newer than their last edit.",
        "",
    ]
    for finding in findings:
        lines.append(f"## {finding['title']}  —  `{finding['path']}`")
        lines.append("")
        lines.append(
            f"Last touched **{finding['touched']}** · **{finding['total']}** newer item(s) behind it "
            f"· top relevance **{finding['top']:.0f}**"
        )
        lines.append("")
        for relevance, note in finding["hits"]:
            lines.append(
                f"- `{note['date']}` **{note['title']}** ({note['note_type']}) "
                f"— relevance {relevance:.0f} — `{note['rel_path']}`"
            )
        lines.append("")
    return "\n".join(lines)


PROMPT_TEMPLATE = """# Refresh: {title}

Page: `{path}` (last touched {touched})

{count} item(s) have entered the corpus since this page was last edited. Assemble the
evidence and update the page:

```powershell
python tools/corpus_context.py --query "{query}" -o pack.md
```

Then:

1. Read `pack.md` and `{path}` side by side.
2. List, first, what the page now gets WRONG or omits — with the note path for each.
3. Apply only the changes the pack supports. Do not restate the meetings; write the
   settled position, per `prompts/14-corpus-to-docs.md`.
4. Obey `SITE-CONTRACT.md` for page anatomy, callouts and nav.
5. Leave anything still unresolved as an open question, not as prose.

Newer corpus items behind this page:

{items}
"""


def emit_prompts(findings: list[dict[str, Any]], out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    for finding in findings:
        slug = re.sub(r"[^a-z0-9]+", "-", finding["path"].lower()).strip("-")
        items = "\n".join(
            f"- `{note['rel_path']}` — {note['title']} ({note['date']})"
            for _, note in finding["hits"]
        )
        query = " ".join(tokenize(finding["title"])[:5]) or finding["title"]
        (out_dir / f"{slug}.md").write_text(
            PROMPT_TEMPLATE.format(
                title=finding["title"], path=finding["path"], touched=finding["touched"],
                count=finding["total"], query=query, items=items,
            ),
            encoding="utf-8",
        )
    print(f"Wrote {len(findings)} prompt(s) to {out_dir}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--page", help="Check a single page (filename or repo-relative path)")
    parser.add_argument("--min-hits", type=int, default=1, help="Minimum newer items to report a page (default 1)")
    parser.add_argument(
        "--min-score", type=float, default=DEFAULT_MIN_SCORE,
        help=f"Relevance floor for counting an item (default {DEFAULT_MIN_SCORE:g}; lower = noisier)",
    )
    parser.add_argument("--emit-prompts", type=Path, metavar="DIR", help="Write a refresh prompt per stale page")
    parser.add_argument("-o", "--output", type=Path, help="Write the report to a file")
    args = parser.parse_args()

    corpus = load_corpus()
    if not corpus:
        print("Corpus is empty — ingest something first.", file=sys.stderr)
        return 1

    pages = collect_pages(args.page)
    if not pages:
        print("No pages matched.", file=sys.stderr)
        return 1

    findings = analyze(pages, corpus, args.min_hits, args.min_score)
    report = render_report(findings, len(corpus))

    if args.output:
        args.output.write_text(report, encoding="utf-8")
        print(f"Wrote {args.output}")
    else:
        print(report)

    if args.emit_prompts:
        emit_prompts(findings, args.emit_prompts)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
