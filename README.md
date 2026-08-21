# Architecture Documentation Template

Portable personal template distilled from an enterprise data-architecture documentation site.

Use this pack when you join a new company (or start a greenfield platform) and want the **same documentation style and structure** without carrying company-specific content.

## What you get

| Layer | Purpose |
|---|---|
| **Platform hubs** | Cross-cutting topics (governance, ingestion, lifecycle, entities, status) |
| **Domain packs** | Per-business-domain folder with a fixed section contract |
| **Notes** | Meeting / decision capture — markdown source of truth |
| **Meetings archive** | Generated, searchable page per meeting (`meetings/`) |
| **Markdown templates** | ADR, tech design, status report |
| **Prompt examples** | Cursor/agent prompts to fill and maintain the site (`prompts/`) |
| **Mermaid + UI examples** | Live galleries and snippets (`examples/`) |
| **Meeting pipeline** | Transcript → note → archive → docs written from the whole corpus (`MEETING-PIPELINE.md`) |
| **Site toolkit** | Nav standardizer, search index, print CSS (`TOOLS.md`) |
| **Bootstrap script** | Replace `[[PLACEHOLDERS]]` and copy into a new working folder |

## Quick start

1. Edit `CONFIG.md` with your org/platform names (defaults are fine for a preview).
2. Apply config so placeholders resolve and the primary domain pack exists:

```powershell
python tools/apply_config.py
python tools/standardize_navbars.py
python tools/build_search_index.py --keyword-only
```

3. Open `index.html` (or use Live Server) — you should see one nav bar and real titles (not `Enterprise Data Architecture`).
4. For a clean working copy elsewhere:

```powershell
.\tools\bootstrap.ps1 -OutputPath "..\My-Architecture-Notes"
```

5. Duplicate `_domain-template/` → `{slug}-domain/` for each additional domain.

## Mental model

```
Platform (shared truths)
  ├── Home / Sitemap / Domain directory
  ├── Governance | Ingestion | Lifecycle | Entities | Status
  └── Domains
        └── {domain}/
              ├── index.html          Domain home (cards)
              ├── details/            Discovery & requirements
              ├── architecture/       Design & diagrams
              ├── data-models/        Dictionaries & contracts
              └── implementation/     Plans, checklists, dated reports
```

## Placeholders

All HTML stubs use tokens like `Your Org`, `Enterprise Data Architecture`, `example`.  
See `CONFIG.md` for the full list. The bootstrap script replaces them.

## Style conventions (keep these)

- Self-contained HTML + Mermaid CDN (no build step required)
- Sticky dark top nav; breadcrumbs under page titles
- Domain section contract: **details → architecture → data-models → implementation → reports**
- Dated status reports: `YYYY-MM-DD-{domain}-report.html` + `latest.html` pointer
- Meta tags: `domain`, `category`, `maturity` (`planned` | `in-development` | `production`)
- Info / warning / success callout boxes for status and caveats
- Prefer hub pages in nav; deep tables/reports stay under section hubs

## What this is *not*

- Not a copy of any employer’s proprietary content, logos, or data models
- Not a wiki replacement — it is a **personal / team architecture notebook** you own the structure of
- Optional extras (Unity Catalog, medallion, agentic AI, connectors) are listed in `SITE-CONTRACT.md` as add-ons when relevant

## Prompt examples

Copy-paste agent prompts live in [`prompts/`](prompts/README.md).

## Mermaid, UI & tools

- [`examples/mermaid-gallery.html`](examples/mermaid-gallery.html) — flowchart, sequence, class, ER, state, gantt, styled legend
- [`examples/ui-patterns.html`](examples/ui-patterns.html) — callouts, cards, timeline, **Ctrl/⌘K search + Ask**, print FAB
- [`examples/search-and-tools.md`](examples/search-and-tools.md) — smoke checklist
- [`TOOLS.md`](TOOLS.md) — full stack: MiniSearch, embeddings, Ask worker, nav standardizer, footer normalizer, git hooks

```powershell
pip install -r tools/requirements-search.txt   # or: pip install beautifulsoup4 lxml
python tools/build_search_index.py --keyword-only
```

## Meetings → documentation

Let an existing local notetaker record and transcribe; this repo turns the output into
documentation you can maintain.

```powershell
python tools/ingest_meeting.py "export.vtt" --domain orders --llm   # transcript → Notes/
python tools/render_meetings.py                                     # Notes/ → meetings/
python tools/corpus_context.py --query "cdc" -o pack.md             # all past meetings → context
```

Then use [`prompts/14-corpus-to-docs.md`](prompts/14-corpus-to-docs.md) to write the settled
position onto the site. Notetakers summarize one meeting; this writes docs from all of them.

Tool comparison (Hyprnote, Meetily, Vexa, Obsidian, Khoj …) and the rationale:
[`MEETING-PIPELINE.md`](MEETING-PIPELINE.md).

## Recommended first week at a new company

See `FILL-IN.md`.

## License

MIT — see [LICENSE](LICENSE).

Third-party components bundled or referenced by the site:

- [MiniSearch](https://github.com/lucaong/minisearch) 7.1.2 (MIT) — vendored at `assets/js/minisearch.min.js`
- [Mermaid](https://github.com/mermaid-js/mermaid) (MIT) — loaded from jsDelivr by the diagram pages
