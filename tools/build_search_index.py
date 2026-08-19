#!/usr/bin/env python3
"""
Build / incrementally refresh assets/search-index.json for site-wide hybrid search.

Usage:
  python tools/build_search_index.py                 # incremental if index exists
  python tools/build_search_index.py --full
  python tools/build_search_index.py --keyword-only  # MiniSearch only (no embeddings)

Hybrid mode: pip install -r tools/requirements-search.txt
Keyword-only: beautifulsoup4 + lxml (in the same requirements file).

Writes:
  assets/search-index.json
  assets/js/search-index-data.js   # file:// friendly (window.__SITE_SEARCH_INDEX__)
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
INDEX_PATH = REPO_ROOT / "assets" / "search-index.json"
INDEX_JS_PATH = REPO_ROOT / "assets" / "js" / "search-index-data.js"
MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"
EMBED_DIM = 384
RELATED_K = 6
MAX_BODY_CHARS = 6000
MAX_CHUNK_CHARS = 1200
MAX_CHUNKS_PER_PAGE = 12
MEGA_PAGE_BODY_CHARS = 800
SKIP_DIR_PARTS = {
    ".staging",
    ".vs",
    "node_modules",
    ".git",
    "__pycache__",
    ".cursor",
    "tools",
    "_domain-template",
}

MEGA_NAME_RE = re.compile(r"(schema|dictionary|datadefinition).*\.html$", re.I)

SYNONYMS: dict[str, list[str]] = {
    "bronze": ["medallion", "raw layer", "landing"],
    "silver": ["medallion", "conformed", "cleaned"],
    "gold": ["medallion", "curated", "serving"],
    "medallion": ["bronze", "silver", "gold"],
    "cdc": ["change data capture", "incremental", "changelog"],
    "recon": ["reconciliation", "row count", "data quality"],
    "reconciliation": ["recon", "source recon"],
    "dq": ["data quality", "quality gate", "validation"],
    "data quality": ["dq", "quality gate", "validation", "recon"],
    "quality": ["data quality", "dq", "quality gate"],
    "validate": ["validation", "recon", "data quality", "quality gate"],
    "schema contract": ["schema drift", "contract review"],
    "schema drift": ["schema contract", "evolution"],
    "ingestion": ["ingest", "landing", "pipeline"],
    "governance": ["access", "ownership", "catalog"],
    "lifecycle": ["deployment", "promote", "release"],
    "adr": ["architecture decision", "decision record"],
}

INTENT_PAGE_BOOSTS: dict[str, list[str]] = {
    "dq": ["governance", "implementation", "audit"],
    "quality": ["governance", "implementation"],
    "recon": ["implementation", "data-models"],
    "validate": ["implementation", "governance"],
    "ingest": ["ingestion-strategies", "architecture"],
    "govern": ["governance", "entities"],
}

ENTRY_POINTS = [
    {"path": "index.html", "title": "Home", "blurb": "Platform landing"},
    {"path": "sitemap.html", "title": "Sitemap", "blurb": "Browse all documentation"},
    {"path": "domain-directory.html", "title": "Domain directory", "blurb": "Active and planned domains"},
    {"path": "governance.html", "title": "Governance", "blurb": "Ownership and access"},
    {"path": "ingestion-strategies.html", "title": "Ingestion", "blurb": "Ingestion playbook"},
    {"path": "deployment-lifecycle.html", "title": "Lifecycle", "blurb": "Deploy and promote"},
    {"path": "entities.html", "title": "Entities", "blurb": "Shared business objects"},
    {"path": "status.html", "title": "Status", "blurb": "Platform pulse"},
    {"path": "examples/mermaid-gallery.html", "title": "Mermaid gallery", "blurb": "Diagram patterns"},
    {"path": "examples/ui-patterns.html", "title": "UI patterns", "blurb": "Callouts, timeline, search"},
]


def _should_skip(path: Path) -> bool:
    parts = set(path.parts)
    if parts & SKIP_DIR_PARTS:
        return True
    return False


def _posix_rel(path: Path) -> str:
    return path.relative_to(REPO_ROOT).as_posix()


def _meta_content(soup: Any, name: str) -> str:
    tag = soup.find("meta", attrs={"name": name})
    if not tag:
        return ""
    return (tag.get("content") or "").strip()


def _clean_text(text: str) -> str:
    text = re.sub(r"\s+", " ", text or "").strip()
    return text


def _hash_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def extract_page(path: Path) -> dict[str, Any] | None:
    try:
        from bs4 import BeautifulSoup
    except ImportError as e:
        raise SystemExit(
            "Missing deps. Install with:\n  pip install -r tools/requirements-search.txt\n"
            f"({e})"
        ) from e

    raw = path.read_text(encoding="utf-8", errors="replace")
    soup = BeautifulSoup(raw, "lxml")

    # Drop chrome / scripts / styles from text extraction
    for tag in soup(["script", "style", "nav", "noscript"]):
        tag.decompose()

    title = _clean_text(soup.title.get_text() if soup.title else "")
    h1 = soup.find("h1")
    h1_text = _clean_text(h1.get_text()) if h1 else ""
    if not title and not h1_text:
        title = path.stem.replace("-", " ").replace("_", " ").title()
    display_title = h1_text or re.sub(
        r"\s*[—\-]\s*.+$", "", title, flags=re.I
    ).strip() or title

    description = _meta_content(soup, "description")
    domain = _meta_content(soup, "domain")
    category = _meta_content(soup, "category")

    crumb = soup.select_one(".breadcrumb")
    breadcrumb = _clean_text(crumb.get_text(" › ")) if crumb else ""

    content = soup.select_one(".content") or soup.select_one("main") or soup.body
    if content is None:
        return None

    is_mega = bool(MEGA_NAME_RE.search(path.name)) or path.stat().st_size > 800_000
    body_cap = MEGA_PAGE_BODY_CHARS if is_mega else MAX_BODY_CHARS

    chunks: list[dict[str, Any]] = []
    headings = content.find_all(re.compile(r"^h[1-3]$", re.I))
    if headings and not is_mega:
        for i, heading in enumerate(headings[:MAX_CHUNKS_PER_PAGE]):
            parts = [_clean_text(heading.get_text())]
            for sib in heading.next_siblings:
                if getattr(sib, "name", None) and re.match(r"^h[1-3]$", sib.name or "", re.I):
                    break
                if getattr(sib, "get_text", None):
                    t = _clean_text(sib.get_text(" "))
                    if t:
                        parts.append(t)
                if sum(len(p) for p in parts) > MAX_CHUNK_CHARS:
                    break
            text = _clean_text(" ".join(parts))[:MAX_CHUNK_CHARS]
            if len(text) < 40:
                continue
            chunks.append(
                {
                    "heading": _clean_text(heading.get_text())[:200],
                    "text": text,
                    "hash": _hash_text(text),
                }
            )
    else:
        body = _clean_text(content.get_text(" "))[:body_cap]
        if body:
            chunks.append(
                {
                    "heading": display_title,
                    "text": body,
                    "hash": _hash_text(body),
                }
            )

    if not chunks:
        fallback = _clean_text(f"{display_title} {description} {breadcrumb}")[:MAX_CHUNK_CHARS]
        if not fallback:
            return None
        chunks.append({"heading": display_title, "text": fallback, "hash": _hash_text(fallback)})

    body_preview = _clean_text(content.get_text(" "))[:400]

    # Same-site outbound links (for related boost later if needed)
    links: list[str] = []
    for a in content.find_all("a", href=True):
        href = (a.get("href") or "").strip()
        if not href or href.startswith(("#", "http://", "https://", "mailto:", "javascript:")):
            continue
        href = href.split("#")[0].split("?")[0]
        if href.endswith(".html"):
            # Resolve relative to this page
            try:
                resolved = (path.parent / href).resolve()
                if REPO_ROOT in resolved.parents or resolved == REPO_ROOT:
                    rel = resolved.relative_to(REPO_ROOT).as_posix()
                    if rel not in links:
                        links.append(rel)
            except Exception:
                continue
        if len(links) >= 30:
            break

    page_hash_src = "|".join(
        [display_title, description, domain, category, breadcrumb]
        + [c["hash"] for c in chunks]
    )
    return {
        "path": _posix_rel(path),
        "title": display_title,
        "description": description,
        "domain": domain,
        "category": category,
        "breadcrumb": breadcrumb,
        "body_preview": body_preview,
        "links": links,
        "chunks": chunks,
        "content_hash": _hash_text(page_hash_src),
        "is_mega": is_mega,
    }


def _mean_vector(vectors: list[list[float]]) -> list[float]:
    if not vectors:
        return [0.0] * EMBED_DIM
    dim = len(vectors[0])
    out = [0.0] * dim
    for v in vectors:
        for i, x in enumerate(v):
            out[i] += x
    n = float(len(vectors))
    out = [x / n for x in out]
    # L2 normalize
    norm = math.sqrt(sum(x * x for x in out)) or 1.0
    return [x / norm for x in out]


def _quantize(vec: list[float], ndigits: int = 4) -> list[float]:
    return [round(float(x), ndigits) for x in vec]


def _cosine(a: list[float], b: list[float]) -> float:
    # Both assumed L2-normalized
    return float(sum(x * y for x, y in zip(a, b)))


def load_existing_index() -> dict[str, Any]:
    if not INDEX_PATH.exists():
        return {}
    try:
        return json.loads(INDEX_PATH.read_text(encoding="utf-8"))
    except Exception:
        return {}


def get_model():
    try:
        from sentence_transformers import SentenceTransformer
    except ImportError as e:
        raise SystemExit(
            "Missing sentence-transformers. Install with:\n"
            "  pip install -r tools/requirements-search.txt\n"
            "Or rebuild with --keyword-only.\n"
            f"({e})"
        ) from e
    print(f"Loading embedding model {MODEL_NAME} …", flush=True)
    return SentenceTransformer(MODEL_NAME)


def build_index(incremental: bool = True, keyword_only: bool = False) -> None:
    html_files = sorted(
        p
        for p in REPO_ROOT.rglob("*.html")
        if not _should_skip(p) and p.is_file()
    )
    print(f"Scanning {len(html_files)} HTML files …", flush=True)

    extracted: list[dict[str, Any]] = []
    for path in html_files:
        page = extract_page(path)
        if page:
            extracted.append(page)

    existing = load_existing_index() if incremental else {}
    old_pages = {p["path"]: p for p in existing.get("pages", [])}
    old_chunks = {c["id"]: c for c in existing.get("chunks", [])}

    # Map old chunk embeddings by chunk id
    pages_out: list[dict[str, Any]] = []
    chunks_out: list[dict[str, Any]] = []
    to_embed: list[tuple[str, str]] = []  # (chunk_id, text)

    for page in extracted:
        path = page["path"]
        old = old_pages.get(path)
        reuse = (
            incremental
            and old
            and old.get("content_hash") == page["content_hash"]
            and old.get("embedding")
        )

        page_rec = {
            "id": path,
            "path": path,
            "title": page["title"],
            "description": page["description"],
            "domain": page["domain"],
            "category": page["category"],
            "breadcrumb": page["breadcrumb"],
            "body_preview": page["body_preview"],
            "links": page["links"],
            "content_hash": page["content_hash"],
            "is_mega": page["is_mega"],
            "tags": " ".join(
                filter(
                    None,
                    [
                        page["domain"],
                        page["category"],
                        page["breadcrumb"],
                        page["title"],
                    ],
                )
            ),
        }

        chunk_ids: list[str] = []
        chunk_vecs: list[list[float]] = []

        for i, ch in enumerate(page["chunks"]):
            cid = f"{path}#{i}"
            chunk_ids.append(cid)
            old_c = old_chunks.get(cid)
            if (
                reuse
                and old_c
                and old_c.get("hash") == ch["hash"]
                and old_c.get("embedding")
            ):
                emb = old_c["embedding"]
                chunks_out.append(
                    {
                        "id": cid,
                        "page_id": path,
                        "heading": ch["heading"],
                        "text": ch["text"],
                        "hash": ch["hash"],
                        "embedding": emb,
                    }
                )
                chunk_vecs.append(emb)
            elif (
                incremental
                and old_c
                and old_c.get("hash") == ch["hash"]
                and old_c.get("embedding")
            ):
                emb = old_c["embedding"]
                chunks_out.append(
                    {
                        "id": cid,
                        "page_id": path,
                        "heading": ch["heading"],
                        "text": ch["text"],
                        "hash": ch["hash"],
                        "embedding": emb,
                    }
                )
                chunk_vecs.append(emb)
            else:
                chunks_out.append(
                    {
                        "id": cid,
                        "page_id": path,
                        "heading": ch["heading"],
                        "text": ch["text"],
                        "hash": ch["hash"],
                        "embedding": None,
                    }
                )
                to_embed.append((cid, f"{page['title']}. {ch['heading']}. {ch['text']}"))

        if reuse and old.get("embedding") and not any(c["embedding"] is None for c in chunks_out if c["page_id"] == path):
            page_rec["embedding"] = old["embedding"]
        else:
            page_rec["embedding"] = None
            page_rec["_chunk_ids"] = chunk_ids

        pages_out.append(page_rec)

    # Embed missing chunks (skip in keyword-only mode)
    if keyword_only:
        print("Keyword-only mode: skipping embeddings (MiniSearch still works).", flush=True)
        for ch in chunks_out:
            if ch.get("embedding") is None:
                ch["embedding"] = []
        for page_rec in pages_out:
            if page_rec.get("embedding") is None:
                page_rec["embedding"] = []
    elif to_embed:
        model = get_model()
        texts = [t for _, t in to_embed]
        print(f"Embedding {len(texts)} chunk(s) …", flush=True)
        vectors = model.encode(texts, normalize_embeddings=True, show_progress_bar=True)
        by_id = {cid: _quantize(list(map(float, vec))) for (cid, _), vec in zip(to_embed, vectors)}
        for ch in chunks_out:
            if ch["embedding"] is None:
                ch["embedding"] = by_id[ch["id"]]
    else:
        print("No new chunks to embed.", flush=True)

    # Page-level mean embeddings
    chunks_by_page: dict[str, list[list[float]]] = {}
    for ch in chunks_out:
        chunks_by_page.setdefault(ch["page_id"], []).append(ch["embedding"])

    for page in pages_out:
        if page.get("embedding"):
            continue
        if keyword_only:
            page["embedding"] = []
            page.pop("_chunk_ids", None)
            continue
        page["embedding"] = _quantize(_mean_vector(chunks_by_page.get(page["path"], [])))
        page.pop("_chunk_ids", None)

    # Related pages (cosine on page embeddings + light domain/link boost)
    related: dict[str, list[dict[str, Any]]] = {}
    for i, a in enumerate(pages_out):
        scored: list[tuple[float, dict[str, Any]]] = []
        for j, b in enumerate(pages_out):
            if i == j:
                continue
            if not a.get("embedding") or not b.get("embedding"): continue
            score = _cosine(a["embedding"], b["embedding"])
            if a.get("domain") and a.get("domain") == b.get("domain"):
                score += 0.04
            if b["path"] in (a.get("links") or []):
                score += 0.06
            scored.append(
                (
                    score,
                    {
                        "path": b["path"],
                        "title": b["title"],
                        "domain": b.get("domain") or "",
                        "score": round(score, 4),
                    },
                )
            )
        scored.sort(key=lambda x: x[0], reverse=True)
        related[a["path"]] = [item for _, item in scored[:RELATED_K]]

    # Strip heavy fields from pages for client? Keep embeddings on pages + chunks.
    for page in pages_out:
        page.pop("links", None)

    index = {
        "version": 1,
        "model": None if keyword_only else MODEL_NAME,
        "dim": 0 if keyword_only else EMBED_DIM,
        "keyword_only": keyword_only,
        "built_at": datetime.now(timezone.utc).isoformat(),
        "page_count": len(pages_out),
        "chunk_count": len(chunks_out),
        "synonyms": SYNONYMS,
        "intent_boosts": INTENT_PAGE_BOOSTS,
        "entry_points": ENTRY_POINTS,
        "pages": pages_out,
        "chunks": chunks_out,
        "related": related,
    }

    INDEX_PATH.parent.mkdir(parents=True, exist_ok=True)
    INDEX_JS_PATH.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(index, ensure_ascii=False, separators=(",", ":"))
    INDEX_PATH.write_text(payload, encoding="utf-8")
    # Assign on window so search.js can load via <script> under file:// and http.
    INDEX_JS_PATH.write_text(
        "window.__SITE_SEARCH_INDEX__=" + payload + ";\n",
        encoding="utf-8",
    )
    size_mb = INDEX_PATH.stat().st_size / (1024 * 1024)
    print(
        f"Wrote {INDEX_PATH.relative_to(REPO_ROOT)} + "
        f"{INDEX_JS_PATH.relative_to(REPO_ROOT)} "
        f"({len(pages_out)} pages, {len(chunks_out)} chunks, {size_mb:.2f} MB)",
        flush=True,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Build site search index")
    parser.add_argument(
        "--incremental",
        action="store_true",
        help="Reuse embeddings for unchanged pages/chunks",
    )
    parser.add_argument(
        "--full",
        action="store_true",
        help="Force full re-embed (default if no flags: incremental if index exists else full)",
    )
    parser.add_argument(
        "--keyword-only",
        action="store_true",
        help="Skip sentence-transformers; build MiniSearch-friendly index only",
    )
    args = parser.parse_args()
    if args.full:
        incremental = False
    elif args.incremental:
        incremental = True
    else:
        incremental = INDEX_PATH.exists() and not args.keyword_only
    try:
        build_index(incremental=incremental, keyword_only=args.keyword_only)
    except KeyboardInterrupt:
        sys.exit(130)


if __name__ == "__main__":
    main()
