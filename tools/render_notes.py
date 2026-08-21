#!/usr/bin/env python3
"""Render notes in Notes/ into the browsable archive/ HTML pages.

Notes are the source of truth (git-friendly, greppable, easy to hand-edit).
This script projects them into the same static-site shape as the rest of the
notebook so they are linkable, printable and picked up by build_search_index.py.

Handles every note type — meetings, calls, journals, ideas, reading notes.

Usage:
  python tools/render_notes.py
  python tools/render_notes.py --no-clean     # keep pages whose note was deleted

Reads:  Notes/**/*.md with a recognized `type:` in front matter
Writes: archive/index.html
        archive/{YYYY}/{YYYY-MM-DD}-{slug}.html
"""

from __future__ import annotations

import argparse
import html
import os
import re
from pathlib import Path
from typing import Any

NOTE_TYPES = (
    "meeting", "call", "interview", "journal", "idea", "reading", "lecture", "document",
)
WORK_TYPES = {"meeting", "call", "interview"}

REPO_ROOT = Path(__file__).resolve().parents[1]
NOTES_DIR = REPO_ROOT / "Notes"
ARCHIVE_DIR = REPO_ROOT / "archive"
NAV_TEMPLATE = REPO_ROOT / "tools" / "nav_template.html"

PLATFORM_NAME = "Enterprise Data Architecture"
ORG_LONG = "Your Org — Enterprise Data & Analytics"
YEAR = "2026"
GENERATED_MARK = "<!-- generated-by: tools/render_notes.py -->"

INLINE_CODE_RE = re.compile(r"`([^`]+)`")
BOLD_RE = re.compile(r"\*\*([^*]+)\*\*")
EM_RE = re.compile(r"(?<![\w*])_([^_]+)_(?![\w*])")
LINK_RE = re.compile(r"\[([^\]]+)\]\(([^)]+)\)")
LIST_RE = re.compile(r"^[-*]\s+(.*)$")
CHECKBOX_RE = re.compile(r"^\[([ xX])\]\s*(.*)$")
HEADING_RE = re.compile(r"^(#{1,6})\s+(.*)$")


# --------------------------------------------------------------------------- #
# Front matter
# --------------------------------------------------------------------------- #

def parse_front_matter(text: str) -> tuple[dict[str, Any], str]:
    """Parse the flat YAML subset written by the ingest tools."""
    if not text.lstrip().startswith("---"):
        return {}, text
    body = text.lstrip()
    end = body.find("\n---", 3)
    if end == -1:
        return {}, text
    raw_front = body[3:end]
    remainder = body[end + 4 :].lstrip("\n")

    data: dict[str, Any] = {}
    for line in raw_front.split("\n"):
        line = line.strip()
        if not line or line.startswith("#") or ":" not in line:
            continue
        key, _, value = line.partition(":")
        key = key.strip()
        value = value.strip()
        if value.startswith("[") and value.endswith("]"):
            items = re.findall(r'"([^"]*)"|\'([^\']*)\'|([^,\[\]]+)', value[1:-1])
            data[key] = [
                cleaned
                for a, b, c in items
                if (cleaned := (a or b or c).strip().strip('"').strip("'"))
            ]
        elif len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            data[key] = value[1:-1]
        elif value in {"true", "false"}:
            data[key] = value == "true"
        else:
            data[key] = value
    return data, remainder


# --------------------------------------------------------------------------- #
# Markdown subset -> HTML
# --------------------------------------------------------------------------- #

def render_inline(text: str) -> str:
    out = html.escape(text, quote=False)
    out = INLINE_CODE_RE.sub(lambda m: f"<code>{m.group(1)}</code>", out)
    out = LINK_RE.sub(lambda m: f'<a href="{html.escape(m.group(2), quote=True)}">{m.group(1)}</a>', out)
    out = BOLD_RE.sub(lambda m: f"<strong>{m.group(1)}</strong>", out)
    out = EM_RE.sub(lambda m: f"<em>{m.group(1)}</em>", out)
    return out


def _render_table(rows: list[str]) -> str:
    def cells(row: str) -> list[str]:
        return [c.strip() for c in row.strip().strip("|").split("|")]

    header = cells(rows[0])
    body_rows = [cells(r) for r in rows[2:]] if len(rows) > 2 else []
    out = ["<table>", "<thead><tr>"]
    out += [f"<th>{render_inline(c)}</th>" for c in header]
    out.append("</tr></thead>")
    out.append("<tbody>")
    for row in body_rows:
        if not any(c for c in row):
            continue
        out.append("<tr>" + "".join(f"<td>{render_inline(c)}</td>" for c in row) + "</tr>")
    out += ["</tbody>", "</table>"]
    return "\n".join(out)


def render_markdown(text: str, skip_h1: bool = True) -> str:
    lines = text.replace("\r\n", "\n").split("\n")
    out: list[str] = []
    buffer_list: list[str] = []
    buffer_table: list[str] = []
    buffer_para: list[str] = []

    def flush_list() -> None:
        if buffer_list:
            out.append("<ul>\n" + "\n".join(buffer_list) + "\n</ul>")
            buffer_list.clear()

    def flush_table() -> None:
        if buffer_table:
            out.append(_render_table(buffer_table))
            buffer_table.clear()

    def flush_para() -> None:
        if buffer_para:
            out.append(f"<p>{render_inline(' '.join(buffer_para))}</p>")
            buffer_para.clear()

    def flush_all() -> None:
        flush_list()
        flush_table()
        flush_para()

    for line in lines:
        stripped = line.strip()

        if not stripped:
            flush_all()
            continue

        heading = HEADING_RE.match(stripped)
        if heading:
            flush_all()
            level = len(heading.group(1))
            if level == 1 and skip_h1:
                continue
            out.append(f"<h{level}>{render_inline(heading.group(2))}</h{level}>")
            continue

        if stripped.startswith("|") and stripped.endswith("|"):
            flush_list()
            flush_para()
            buffer_table.append(stripped)
            continue
        flush_table()

        item = LIST_RE.match(stripped)
        if item:
            flush_para()
            content = item.group(1)
            checkbox = CHECKBOX_RE.match(content)
            if checkbox:
                mark = "☑" if checkbox.group(1).lower() == "x" else "☐"
                buffer_list.append(f"<li>{mark} {render_inline(checkbox.group(2))}</li>")
            else:
                buffer_list.append(f"<li>{render_inline(content)}</li>")
            continue
        flush_list()

        buffer_para.append(stripped)

    flush_all()
    return "\n".join(out)


# --------------------------------------------------------------------------- #
# Page shell
# --------------------------------------------------------------------------- #

def load_nav(prefix: str) -> str:
    if not NAV_TEMPLATE.exists():
        return ""
    return NAV_TEMPLATE.read_text(encoding="utf-8").replace("{{PREFIX}}", prefix)


def page_shell(
    *,
    prefix: str,
    title: str,
    category: str,
    subtitle: str,
    breadcrumb: str,
    content: str,
    extra_meta: str = "",
) -> str:
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <meta name="category" content="{category}">
{extra_meta}  <title>{html.escape(title)} — {PLATFORM_NAME}</title>
  <link rel="stylesheet" href="{prefix}assets/css/site.css">
  <link rel="stylesheet" href="{prefix}assets/css/search.css">
  <link rel="stylesheet" href="{prefix}assets/css/print.css">
  <script src="{prefix}assets/js/site.js" defer></script>
  <script src="{prefix}assets/js/search.js" defer></script>
</head>
<body>
{GENERATED_MARK}
{load_nav(prefix)}
<main id="main-content" class="container">
    <header>
      <div class="breadcrumb">{breadcrumb}</div>
      <h1>{html.escape(title)}</h1>
      <p>{subtitle}</p>
    </header>

    <div class="content">
{content}
    </div>
  </main>

  <footer>
    <p><strong>{ORG_LONG}</strong></p>
    <p>{PLATFORM_NAME} | {YEAR}</p>
  </footer>
</body>
</html>
"""


# --------------------------------------------------------------------------- #
# Collection
# --------------------------------------------------------------------------- #

def collect_notes() -> list[dict[str, Any]]:
    notes: list[dict[str, Any]] = []
    for path in sorted(NOTES_DIR.rglob("*.md")):
        text = path.read_text(encoding="utf-8", errors="replace")
        front, body = parse_front_matter(text)
        note_type = str(front.get("type") or "")
        if note_type not in NOTE_TYPES:
            continue
        meeting_date = str(front.get("date") or "")
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", meeting_date):
            print(f"  ! skipping {path.name}: missing or malformed `date` front matter")
            continue
        slug = str(front.get("slug") or path.stem)
        notes.append(
            {
                "path": path,
                "front": front,
                "note_type": note_type,
                "body": body,
                "date": meeting_date,
                "year": meeting_date[:4],
                "slug": slug,
                "title": str(front.get("title") or slug.replace("-", " ").title()),
                "domain": str(front.get("domain") or ""),
                "tags": front.get("tags") or [],
                "attendees": front.get("attendees") or [],
                "out": ARCHIVE_DIR / meeting_date[:4] / f"{meeting_date}-{slug}.html",
                "people_label": "Attendees" if note_type in WORK_TYPES else "People",
            }
        )
    notes.sort(key=lambda n: (n["date"], n["slug"]), reverse=True)
    return notes


def rebase_body_link(body: str, note: dict[str, Any]) -> str:
    """Body-text links are stored relative to the note; re-base them to the page."""
    rel = str(note["front"].get("transcript") or note["front"].get("text_file") or "")
    if not rel:
        return body
    target = (note["path"].parent / rel).resolve()
    if not target.exists():
        return body.replace(f"]({rel})", f"]({rel} \"missing transcript\")")
    new_rel = os.path.relpath(target, note["out"].parent).replace("\\", "/")
    return body.replace(f"]({rel})", f"]({new_rel})")


def render_note_page(note: dict[str, Any]) -> str:
    front = note["front"]
    prefix = "../../"
    attendees = ", ".join(note["attendees"]) or "unknown"
    note_type = note["note_type"]
    tags = "".join(
        f'<span class="maturity planned">{html.escape(str(t))}</span> ' for t in note["tags"]
    )
    source = str(front.get("source") or "")
    duration = str(front.get("duration_minutes") or "").strip()
    if duration in {"0", ""}:
        duration = ""

    meta_box = f"""      <div class="info-box">
        <p><strong>Date:</strong> {note['date']}
           &nbsp;·&nbsp; <strong>Domain:</strong> {html.escape(note['domain'] or 'unassigned')}
           &nbsp;·&nbsp; <strong>Type:</strong> {html.escape(note_type)}
           &nbsp;·&nbsp; <strong>{note["people_label"]}:</strong> {html.escape(attendees)}
           {f"&nbsp;·&nbsp; <strong>Length:</strong> {html.escape(duration)} min" if duration else ""}
           {f"&nbsp;·&nbsp; <strong>Captured with:</strong> {html.escape(source)}" if source else ""}</p>
        {f"<p>{tags}</p>" if tags else ""}
      </div>"""

    # Drop the note's h1 and the repeated meta line; the header and box cover them.
    body = re.sub(r"^\s*\*\*Date:\*\*.*$", "", note["body"], count=1, flags=re.M)
    body = rebase_body_link(body, note)
    content = meta_box + "\n" + render_markdown(body)

    extra_meta = f'  <meta name="date" content="{note["date"]}">\n'
    extra_meta += f'  <meta name="note-type" content="{html.escape(note_type, quote=True)}">\n'
    if note["domain"]:
        extra_meta += f'  <meta name="domain" content="{html.escape(note["domain"], quote=True)}">\n'
    if note["tags"]:
        extra_meta += f'  <meta name="keywords" content="{html.escape(", ".join(str(t) for t in note["tags"]), quote=True)}">\n'

    breadcrumb = (
        f'<a href="{prefix}index.html">Home</a> / '
        f'<a href="{prefix}archive/index.html">Archive</a> / {html.escape(note["title"])}'
    )
    return page_shell(
        prefix=prefix,
        title=note["title"],
        category="note",
        subtitle=f"{note_type.title()} note captured {note['date']}. Source of truth: "
        f'<code>{html.escape(note["path"].relative_to(REPO_ROOT).as_posix())}</code>.',
        breadcrumb=breadcrumb,
        content=content,
        extra_meta=extra_meta,
    )


def render_hub(notes: list[dict[str, Any]]) -> str:
    prefix = "../"
    domains = sorted({n["domain"] for n in notes if n["domain"]})
    types = sorted({n["note_type"] for n in notes})
    domain_options = "".join(
        f'<option value="{html.escape(d, quote=True)}">{html.escape(d)}</option>' for d in domains
    )
    type_options = "".join(
        f'<option value="{html.escape(ty, quote=True)}">{html.escape(ty)}</option>' for ty in types
    )

    rows: list[str] = []
    for note in notes:
        href = f"{note['year']}/{note['date']}-{note['slug']}.html"
        tags = ", ".join(str(t) for t in note["tags"][:4])
        haystack = " ".join(
            [note["title"], tags, " ".join(str(a) for a in note["attendees"]), note["note_type"]]
        ).lower()
        rows.append(
            f'        <tr data-domain="{html.escape(note["domain"], quote=True)}" '
            f'data-type="{html.escape(note["note_type"], quote=True)}" '
            f'data-search="{html.escape(haystack, quote=True)}">'
            f'<td>{note["date"]}</td>'
            f'<td><a href="{href}">{html.escape(note["title"])}</a></td>'
            f'<td>{html.escape(note["note_type"])}</td>'
            f'<td>{html.escape(note["domain"] or "—")}</td>'
            f'<td>{html.escape(tags or "—")}</td>'
            f'<td>{note["front"].get("decisions_count") or "0"}</td>'
            f'<td>{note["front"].get("actions_count") or "0"}</td>'
            "</tr>"
        )

    table_body = "\n".join(rows) if rows else '        <tr><td colspan="7">Nothing ingested yet.</td></tr>'

    content = f"""      <div class="info-box">
        <p>Every captured note, newest first — meetings, calls, journals, ideas, reading.
        These pages are <strong>generated</strong> from markdown in <code>Notes/</code> by
        <code>tools/render_notes.py</code> — edit the note, not the page. This archive is the
        retrieval corpus; durable conclusions belong on the platform and domain pages.</p>
      </div>

      <h2>Filter</h2>
      <p>
        <input type="search" id="note-filter" placeholder="Filter by title, tag or person…"
               aria-label="Filter notes" style="padding:.5rem;min-width:18rem;">
        <select id="note-type" aria-label="Filter by type" style="padding:.5rem;">
          <option value="">All types</option>{type_options}
        </select>
        <select id="note-domain" aria-label="Filter by domain" style="padding:.5rem;">
          <option value="">All domains</option>{domain_options}
        </select>
      </p>

      <h2>Notes</h2>
      <table id="note-table">
        <thead><tr><th>Date</th><th>Title</th><th>Type</th><th>Domain</th><th>Tags</th><th>Decisions</th><th>Actions</th></tr></thead>
        <tbody>
{table_body}
        </tbody>
      </table>

      <h2>Working the corpus</h2>
      <ul>
        <li><strong>Find one thing:</strong> Ctrl/⌘K site search covers these pages once the index is rebuilt.</li>
        <li><strong>Ask across notes:</strong> <code>python tools/corpus_context.py --query "cdc"</code> assembles a context pack.</li>
        <li><strong>Promote to docs:</strong> see <code>prompts/14-corpus-to-docs.md</code>.</li>
      </ul>

<script>
(function () {{
  var box = document.getElementById('note-filter');
  var typeSel = document.getElementById('note-type');
  var domainSel = document.getElementById('note-domain');
  var rows = Array.prototype.slice.call(
    document.querySelectorAll('#note-table tbody tr')
  );
  function apply() {{
    var q = (box.value || '').toLowerCase().trim();
    var ty = typeSel.value;
    var d = domainSel.value;
    rows.forEach(function (row) {{
      var hitText = !q || (row.getAttribute('data-search') || '').indexOf(q) !== -1;
      var hitType = !ty || row.getAttribute('data-type') === ty;
      var hitDomain = !d || row.getAttribute('data-domain') === d;
      row.style.display = hitText && hitType && hitDomain ? '' : 'none';
    }});
  }}
  if (box && typeSel && domainSel) {{
    box.addEventListener('input', apply);
    typeSel.addEventListener('change', apply);
    domainSel.addEventListener('change', apply);
  }}
}})();
</script>"""

    return page_shell(
        prefix=prefix,
        title="Archive",
        category="platform",
        subtitle=f"{len(notes)} captured note{'' if len(notes) == 1 else 's'} — the raw material behind the documentation.",
        breadcrumb=f'<a href="{prefix}index.html">Home</a> / Archive',
        content=content,
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument(
        "--no-clean", dest="clean", action="store_false",
        help="Keep generated pages whose note is gone (default: remove them, so the\n"
             "archive always mirrors Notes/)",
    )
    args = parser.parse_args()

    notes = collect_notes()
    ARCHIVE_DIR.mkdir(parents=True, exist_ok=True)

    expected: set[Path] = {ARCHIVE_DIR / "index.html"}
    for note in notes:
        note["out"].parent.mkdir(parents=True, exist_ok=True)
        note["out"].write_text(render_note_page(note), encoding="utf-8")
        expected.add(note["out"])

    (ARCHIVE_DIR / "index.html").write_text(render_hub(notes), encoding="utf-8")
    print(f"Rendered {len(notes)} note page(s) + archive/index.html")

    if args.clean:
        removed = 0
        for page in ARCHIVE_DIR.rglob("*.html"):
            if page in expected:
                continue
            if GENERATED_MARK in page.read_text(encoding="utf-8", errors="replace"):
                page.unlink()
                removed += 1
        if removed:
            print(f"Removed {removed} stale generated page(s)")

    print("Next: python tools/build_search_index.py --keyword-only")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
