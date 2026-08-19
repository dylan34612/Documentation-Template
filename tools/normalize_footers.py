#!/usr/bin/env python3
"""Normalize footers: brand line + empty last-updated marker for JS fill."""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# Prefer bootstrapped brand from a simple marker file, else placeholder-friendly default
BRAND_DEFAULT = "Enterprise Data & Analytics"
CONFIG = ROOT / "CONFIG.md"

FOOTER_RE = re.compile(r"(?is)<footer\b[^>]*>(?P<inner>[\s\S]*?)</footer>")
LAST_UPDATED_P_RE = re.compile(
    r"""(?is)
    <p\b(?P<attrs>[^>]*)>
        \s*Last\s+Updated\s*:\s*[^<]*
    </p>
    """,
    re.VERBOSE,
)


def resolve_brand() -> str:
    if CONFIG.exists():
        for line in CONFIG.read_text(encoding="utf-8").splitlines():
            if line.startswith("ORG_LONG="):
                val = line.split("=", 1)[1].strip()
                if val and "[[" not in val and val != "Your Org — Enterprise Data & Analytics":
                    # After bootstrap ORG_LONG is real; before bootstrap keep default
                    if not val.startswith("Your Org"):
                        return val
                if val and not val.startswith("Your ") and "[[" not in val:
                    return val
    # Try reading brand from index footer if already replaced
    index = ROOT / "index.html"
    if index.exists():
        m = re.search(r"<footer>[\s\S]*?<strong>([^<]+)</strong>", index.read_text(encoding="utf-8"))
        if m:
            return m.group(1).strip()
    return BRAND_DEFAULT


def normalize_footer_block(html: str, brand: str) -> str:
    def _rewrite(match: re.Match) -> str:
        inner = match.group("inner")

        def _replace_last_updated(m: re.Match) -> str:
            full = m.group(0)
            leading_ws = re.match(r"(?s)\A(\s*)<p\b", full)
            indent = leading_ws.group(1) if leading_ws else ""
            return f'{indent}<p class="last-updated"></p>'

        inner2 = LAST_UPDATED_P_RE.sub(_replace_last_updated, inner)
        inner2 = re.sub(
            r'(?is)<p\b([^>]*\bclass\s*=\s*"[^"]*\blast-updated\b[^"]*"[^>]*)>\s*[^<]*\s*</p>',
            r'<p class="last-updated"></p>',
            inner2,
        )

        if brand not in inner2:
            indent_match = re.search(r"(?m)^(?P<indent>\s*)\S", inner2)
            indent = indent_match.group("indent") if indent_match else "    "
            inner2 = f"{indent}<p><strong>{brand}</strong></p>\n" + inner2.lstrip("\n")

        if not re.search(r"(?is)\blast-updated\b", inner2):
            indent_match = re.search(r"(?m)^(?P<indent>\s*)<p\b", inner2)
            indent = indent_match.group("indent") if indent_match else "    "
            suffix = "\n" if inner2.endswith("\n") else "\n"
            inner2 = inner2.rstrip() + f'{suffix}{indent}<p class="last-updated"></p>\n'

        return match.group(0).replace(match.group("inner"), inner2)

    return FOOTER_RE.sub(_rewrite, html)


def main() -> int:
    brand = resolve_brand()
    updated = 0
    for path in sorted(ROOT.rglob("*.html")):
        if any(x in path.parts for x in {".git", "node_modules", "tools", "_domain-template"}):
            continue
        original = path.read_text(encoding="utf-8", errors="ignore")
        new = normalize_footer_block(original, brand)
        if new != original:
            path.write_text(new, encoding="utf-8", newline="\n")
            updated += 1
            print(f"updated {path.relative_to(ROOT)}")
    print(f"Done. Updated {updated} file(s). Brand={brand!r}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
