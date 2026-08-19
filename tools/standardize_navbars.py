#!/usr/bin/env python3
"""Inject PLATFORM_NAV into every HTML page with correct relative asset prefixes."""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NAV_TEMPLATE = Path(__file__).resolve().parent / "nav_template.html"
SKIP_DIR_PARTS = {
    ".git",
    ".staging",
    "node_modules",
    "__pycache__",
    "_domain-template",
    "tools",
}

RE_NAV = re.compile(
    r"<!--\s*PLATFORM_NAV_START\s*-->[\s\S]*?<!--\s*PLATFORM_NAV_END\s*-->",
    re.IGNORECASE,
)
RE_BODY = re.compile(r"<body\b[^>]*>", re.IGNORECASE)
RE_HEAD = re.compile(r"</head>", re.IGNORECASE)
# Any leftover hand-written platform nav / skip-link outside the markers
RE_ORPHAN_SKIP = re.compile(
    r'\s*<a\s+class="skip-link"[^>]*>[\s\S]*?</a>\s*',
    re.IGNORECASE,
)
RE_ORPHAN_NAV = re.compile(
    r'\s*<nav\b[^>]*class="[^"]*\bplatform-nav\b[^"]*"[^>]*>[\s\S]*?</nav>\s*',
    re.IGNORECASE,
)


def rel_prefix(page: Path) -> str:
    rel = page.parent.relative_to(ROOT)
    depth = 0 if str(rel) == "." else len(rel.parts)
    return "../" * depth


def should_skip(path: Path) -> bool:
    return any(part in SKIP_DIR_PARTS for part in path.parts)


def ensure_head_assets(html: str, prefix: str) -> str:
    tags = [
        f'<link rel="stylesheet" href="{prefix}assets/css/site.css">',
        f'<link rel="stylesheet" href="{prefix}assets/css/search.css">',
        f'<link rel="stylesheet" href="{prefix}assets/css/print.css">',
        f'<script src="{prefix}assets/js/site.js" defer></script>',
        f'<script src="{prefix}assets/js/search.js" defer></script>',
    ]
    for tag in tags:
        key = tag.split('href="')[-1].split('src="')[-1].split('"')[0]
        if key and key in html:
            continue
        m = RE_HEAD.search(html)
        if not m:
            continue
        html = html[: m.start()] + tag + "\n" + html[m.start() :]
    return html


def strip_orphan_navs(html: str) -> str:
    """Remove platform-nav / skip-link outside PLATFORM_NAV markers (avoids double bars)."""
    # Work on regions outside the official bundle
    parts: list[str] = []
    last = 0
    for m in RE_NAV.finditer(html):
        outside = html[last : m.start()]
        outside = RE_ORPHAN_NAV.sub("\n", outside)
        outside = RE_ORPHAN_SKIP.sub("\n", outside)
        parts.append(outside)
        parts.append(m.group(0))
        last = m.end()
    outside = html[last:]
    outside = RE_ORPHAN_NAV.sub("\n", outside)
    outside = RE_ORPHAN_SKIP.sub("\n", outside)
    parts.append(outside)
    return "".join(parts)


def inject_nav(html: str, nav_html: str) -> str:
    html = strip_orphan_navs(html)
    if RE_NAV.search(html):
        return RE_NAV.sub(nav_html.strip(), html, count=1)
    m = RE_BODY.search(html)
    if not m:
        return html
    insert_at = m.end()
    return html[:insert_at] + "\n" + nav_html.strip() + "\n" + html[insert_at:]


def main() -> int:
    if not NAV_TEMPLATE.exists():
        print(f"Missing {NAV_TEMPLATE}", file=sys.stderr)
        return 1

    raw_template = NAV_TEMPLATE.read_text(encoding="utf-8")
    updated = 0
    for page in sorted(ROOT.rglob("*.html")):
        if should_skip(page):
            continue
        prefix = rel_prefix(page)
        nav = raw_template.replace("{{PREFIX}}", prefix)
        text = page.read_text(encoding="utf-8")
        new_text = ensure_head_assets(text, prefix)
        new_text = inject_nav(new_text, nav)
        # Collapse excessive blank lines left by stripping
        new_text = re.sub(r"\n{3,}", "\n\n", new_text)
        if new_text != text:
            page.write_text(new_text, encoding="utf-8", newline="\n")
            updated += 1
            print(f"updated {page.relative_to(ROOT)}")

    print(f"Done. Updated {updated} file(s).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
