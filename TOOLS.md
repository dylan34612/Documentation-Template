# Site tools

Scripts and assets that make a static architecture notebook scale like a full enterprise docs site.

## Quick install

```powershell
# Optional but recommended for hybrid search (MiniSearch + embeddings + Ask)
pip install -r tools/requirements-search.txt

# Resolve [[PLACEHOLDERS]] from CONFIG.md (required before browsing the template)
python tools/apply_config.py

# Keep PLATFORM_NAV consistent (also strips duplicate nav bars)
# 1) edit tools/nav_template.html
# 2) run:
python tools/standardize_navbars.py

# Fast path (keyword / MiniSearch only — no ML download)
python tools/build_search_index.py --keyword-only

# Full hybrid index (embeddings + related pages)
python tools/build_search_index.py --full

# Normalize footers (brand + last-updated marker)
python tools/normalize_footers.py

# Opt-in git hook to rebuild search on HTML commits
python tools/install_git_hooks.py
```

## Browser assets

| File | Role |
|---|---|
| `assets/css/site.css` | Layout, nav, cards, callouts, timeline, Mermaid frame |
| `assets/css/search.css` | Search + Ask modal (Ctrl/⌘K) |
| `assets/css/print.css` | Save-as-PDF FAB styles + print layout |
| `assets/js/site.js` | Mobile nav, Mermaid init, print FAB, scroll-top, last-updated |
| `assets/js/search.js` | Hybrid search UI: MiniSearch + embeddings + Ask tab |
| `assets/js/minisearch.min.js` | Local MiniSearch (CDN fallback) |
| `assets/js/ask-worker.js` | Local abstractive Ask (Transformers.js in a worker) |
| `assets/search-index.json` | Built index (fetch under http) |
| `assets/js/search-index-data.js` | Same index as `window.__SITE_SEARCH_INDEX__` (works under `file://`) |

Every page should include (depth-adjusted `../`):

```html
<link rel="stylesheet" href="assets/css/site.css">
<link rel="stylesheet" href="assets/css/search.css">
<link rel="stylesheet" href="assets/css/print.css">
<script src="https://cdn.jsdelivr.net/npm/mermaid@10/dist/mermaid.min.js"></script>
<script src="assets/js/site.js" defer></script>
<script src="assets/js/search.js" defer></script>
```

Nav search button should call `openSiteSearch()` (see `tools/nav_template.html`).

## Search features (same stack as the enterprise site)

| Mode | What it does |
|---|---|
| **Search tab** | MiniSearch keyword + optional embedding cosine; synonyms + intent boosts |
| **Ask tab** | Answers from retrieved chunks — extractive / hybrid / abstractive (local LLM, no API) |
| **Related** | Pages related by embedding similarity |
| **Keyboard** | Ctrl/⌘K open, Esc close, arrow keys navigate |

First Ask/abstractive run downloads a small in-browser model (~250MB once, cached).

## Maintainer scripts

| Script | Purpose |
|---|---|
| `tools/apply_config.py` | Fill `[[TOKENS]]` from CONFIG.md + create primary domain pack |
| `tools/bootstrap.ps1` | Clone template + replace `[[PLACEHOLDERS]]` |
| `tools/standardize_navbars.py` | Inject PLATFORM_NAV + ensure CSS/JS head includes |
| `tools/build_search_index.py` | Build hybrid or `--keyword-only` index |
| `tools/normalize_footers.py` | Brand line + `.last-updated` markers |
| `tools/install_git_hooks.py` | Point `core.hooksPath` at `.githooks/` |
| `tools/setup.py` | One-command setup of a fresh clone (`.ps1` / `.sh` wrappers alongside) |
| `tools/ingest_transcript.py` | Transcript (VTT/SRT/JSON/text) → structured note in `Notes/` |
| `tools/ingest_document.py` | PDF / Word / PowerPoint / Excel / HTML / text → indexed note |
| `tools/new_note.py` | Typed note, no transcript — journals, ideas, reading |
| `tools/render_notes.py` | Notes → browsable `archive/` pages |
| `tools/corpus_context.py` | Cross-corpus context pack / decision ledger for doc writing |
| `tools/doc_freshness.py` | Pages the corpus has moved past, with refresh prompts |
| `.githooks/pre-commit` | Rebuild + stage search index when HTML is committed |

## Conventions

1. Edit Domains/nav once in `tools/nav_template.html`, then re-run the standardizer
2. Re-run the search indexer after adding/renaming public HTML pages
3. Prefer `--keyword-only` on laptops without ML deps; upgrade to full hybrid when ready
4. Extend `SYNONYMS` / `ENTRY_POINTS` / `INTENT_PAGE_BOOSTS` in `build_search_index.py` for your org

## Notes pipeline

```powershell
python tools/setup.py --all                                        # fresh clone → working notebook

python tools/ingest_transcript.py export.vtt --domain orders --llm # recording → Notes/
python tools/ingest_document.py --dir inbox --recursive            # documents → Notes/
python tools/new_note.py "Title" --type journal --open             # typed capture → Notes/
python tools/render_notes.py                                       # Notes/ → archive/
python tools/corpus_context.py --query "cdc" -o pack.md            # corpus → agent context
python tools/corpus_context.py --decisions                         # decision ledger
python tools/doc_freshness.py --emit-prompts refresh/              # stale pages + briefs
```

Stdlib only, except document extractors (`pip install -r tools/requirements-ingest.txt` for
PDF/Word/PowerPoint/Excel — text, markdown, HTML and CSV need nothing). `--llm` talks to any
OpenAI-compatible endpoint and defaults to Ollama at `http://localhost:11434/v1`.

Full rationale and tool comparison: [`NOTES-PIPELINE.md`](NOTES-PIPELINE.md).
Obsidian and email: [`OBSIDIAN.md`](OBSIDIAN.md).

## Mermaid

Defaults live in `site.js`. Chart catalog: `examples/mermaid-gallery.html`.
