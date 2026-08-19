#!/usr/bin/env python3
"""
Apply CONFIG.md [[TOKEN]] values across the site so the template is previewable.

Skips: tools/, _domain-template/ (keeps DOMAIN_* tokens for cloning).
Also derives PRIMARY_DOMAIN_FOLDER and DOMAIN_* from the primary domain.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "CONFIG.md"
SKIP_DIR_PARTS = {".git", "node_modules", "__pycache__", "tools", "_domain-template"}
SKIP_FILES = {
    "CONFIG.md",
    "README.md",
    "TOOLS.md",
    "SITE-CONTRACT.md",
    "FILL-IN.md",
}


def load_config() -> dict[str, str]:
    text = CONFIG.read_text(encoding="utf-8")
    cfg: dict[str, str] = {}
    for line in text.splitlines():
        m = re.match(r"^\s*([A-Z0-9_]+)=(.*)\s*$", line)
        if m:
            cfg[m.group(1)] = m.group(2).strip()
    required = [
        "ORG",
        "ORG_LONG",
        "PLATFORM_NAME",
        "PLATFORM_SHORT",
        "YEAR",
        "AUTHOR",
        "PRIMARY_DOMAIN_NAME",
        "PRIMARY_DOMAIN_SLUG",
        "PRIMARY_DOMAIN_BLURB",
    ]
    missing = [k for k in required if not cfg.get(k)]
    if missing:
        raise SystemExit(f"CONFIG.md missing: {', '.join(missing)}")
    slug = cfg["PRIMARY_DOMAIN_SLUG"]
    cfg["PRIMARY_DOMAIN_FOLDER"] = f"{slug}-domain"
    cfg["DOMAIN_NAME"] = cfg["PRIMARY_DOMAIN_NAME"]
    cfg["DOMAIN_SLUG"] = cfg["PRIMARY_DOMAIN_SLUG"]
    cfg["DOMAIN_BLURB"] = cfg["PRIMARY_DOMAIN_BLURB"]
    cfg["DOMAIN_FOLDER"] = cfg["PRIMARY_DOMAIN_FOLDER"]
    return cfg


def should_skip(path: Path) -> bool:
    return any(part in SKIP_DIR_PARTS for part in path.parts)


def apply_tokens(text: str, cfg: dict[str, str]) -> str:
    for key, val in cfg.items():
        text = text.replace(f"[[{key}]]", val)
    return text


def main() -> int:
    cfg = load_config()

    # Ensure primary domain folder exists for preview (from pristine shell)
    domain_src = ROOT / "_domain-template"
    domain_dst = ROOT / cfg["PRIMARY_DOMAIN_FOLDER"]
    if domain_src.is_dir() and not domain_dst.exists():
        import shutil

        shutil.copytree(domain_src, domain_dst)
        print(f"created {domain_dst.relative_to(ROOT)} from _domain-template")

    updated = 0
    for path in sorted(ROOT.rglob("*")):
        if not path.is_file():
            continue
        if path.suffix.lower() not in {".html", ".md", ".css", ".js"}:
            continue
        if should_skip(path):
            continue
        if path.name in SKIP_FILES:
            continue
        if "prompts" in path.parts or "templates" in path.parts:
            # Keep instructional [[TOKEN]] / {brace} examples intact
            continue
        original = path.read_text(encoding="utf-8")
        new = apply_tokens(original, cfg)
        if new != original:
            path.write_text(new, encoding="utf-8", newline="\n")
            updated += 1
            print(f"updated {path.relative_to(ROOT)}")

    # Nav template must also get tokens (lives under tools/)
    nav = ROOT / "tools" / "nav_template.html"
    if nav.exists():
        original = nav.read_text(encoding="utf-8")
        new = apply_tokens(original, cfg)
        if new != original:
            nav.write_text(new, encoding="utf-8", newline="\n")
            updated += 1
            print(f"updated {nav.relative_to(ROOT)}")

    # Fill DOMAIN_* inside the primary domain pack (not the pristine _domain-template)
    if domain_dst.is_dir():
        for path in sorted(domain_dst.rglob("*")):
            if not path.is_file() or path.suffix.lower() not in {".html", ".md"}:
                continue
            original = path.read_text(encoding="utf-8")
            new = apply_tokens(original, cfg)
            if new != original:
                path.write_text(new, encoding="utf-8", newline="\n")
                updated += 1
                print(f"updated {path.relative_to(ROOT)}")

    print(f"Done. Updated {updated} file(s).")
    print(f"Platform: {cfg['PLATFORM_NAME']} ({cfg['PLATFORM_SHORT']})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
