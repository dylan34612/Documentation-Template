# Site contract

Rules that keep the documentation site consistent as it grows.

## Layers

1. **Platform** — truths that apply across domains (root `*.html`)
2. **Domain** — business/data slice under `{slug}-domain/`
3. **Section hubs** — `architecture/`, `data-models/`, `details/`, `implementation/`
4. **Deep pages** — diagrams, dictionaries, dated reports (linked from hubs, not top nav)

## Required domain folder shape

```
{slug}-domain/
  index.html
  details/
    discovery.html          # or {slug}.html
  architecture/
    index.html
  data-models/
    index.html
  implementation/
    index.html
    reports/
      index.html
      latest.html
      YYYY-MM-DD-{slug}-report.html   # as needed
```

Optional add-ons (only if the platform uses them):

- `architecture/medallion-details.html`
- `architecture/catalog-strategy.html`
- `theoretical-flows/`
- `implementation/timeline.html`
- `implementation/game-plan.html`
- SQL / blob / API contract trees under `data-models/`

## Navigation rules

1. Keep a single platform nav pattern on every page (see stubs).
2. Top bar = hubs only (Home, Domains, Governance, Ingestion, Lifecycle, Entities, Status, Archive).
3. Domain deep links live under the Domains dropdown or domain home cards.
4. Breadcrumbs on every page: `Home / … / Current`.
5. Relative asset prefixes: `assets/` at root, `../assets/` one level down, `../../assets/` two levels, etc.
6. Do not link to pages that do not exist.

## Page anatomy

Every HTML page should include:

- `<meta name="category" …>` — `platform` | `domain-home` | `architecture` | `data-models` | `details` | `implementation` | `report` | `note`
- Domain pages: `<meta name="domain" content="{slug}">`
- Domain pages: `<meta name="maturity" content="planned|in-development|production">`
- Title: `{Page} — Enterprise Data Architecture`
- Sticky nav → header (h1 + one-liner + breadcrumb) → content → footer

## Callout boxes

| Class | Use |
|---|---|
| `.info-box` | Context / how to read this page |
| `.success-box` | Current healthy status |
| `.warning-box` | Risks, blockers, caveats |

## Naming

| Thing | Convention |
|---|---|
| Domain folder | `kebab-case` + `-domain` (e.g. `orders-domain`) |
| Report file | `YYYY-MM-DD-{slug}-report.html` |
| Note | `Notes/{YYYY}/{YYYY-MM-DD}-{slug}.md` |
| Document note | `Notes/documents/{slug}.md` |
| Archive page | `archive/{YYYY}/{YYYY-MM-DD}-{slug}.html` *(generated — never hand-edit)* |
| Mermaid ids | stable, no spaces |
| Internal anchors | kebab-case |

## Discovery surfaces to update when adding a domain

1. Domain folder + section stubs
2. `domain-directory.html`
3. `sitemap.html`
4. Domains dropdown on platform nav (all pages — or re-run a future standardizer)
5. Platform `index.html` “Active domains” list if present

## Optional platform hubs (add when needed)

- Schema drift strategy
- Catalog / metastore strategy
- Connectors
- Alerting & monitoring
- Ontology / shared vocabulary
- Agentic / AI enablement
- Data management / retention

## Generated pages

`archive/**` is written by `tools/render_notes.py` from markdown in `Notes/`. Generated pages
carry `<!-- generated-by: tools/render_notes.py -->`; edit the note and re-run the renderer
instead of editing the page. See `NOTES-PIPELINE.md`.

## Mermaid & tooling

- Prefer chart types shown in `examples/mermaid-gallery.html`
- Snippets: `examples/mermaid-snippets.md`
- UI chrome: `examples/ui-patterns.html`
- Maintainer commands: `TOOLS.md` (`standardize_navbars.py`, `build_search_index.py`)
