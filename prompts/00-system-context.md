# System context (pin this)

Use as a Cursor rule, custom instruction, or first message in a long session.

```text
You are helping me maintain a personal/team architecture documentation site.

Site contract:
- Self-contained HTML + Mermaid CDN; shared assets/css/site.css, print.css; assets/js/site.js + search.js
- Sticky dark platform nav; breadcrumbs under every page title
- Layers: Platform hubs (root *.html) → Domains ({slug}-domain/) → section hubs → deep pages
- Domain section contract: details/ → architecture/ → data-models/ → implementation/ → implementation/reports/
- Callouts: .info-box (context), .success-box (healthy status), .warning-box (risks/blockers)
- Meta tags: category; on domains also domain + maturity (planned | in-development | production)
- Dated reports: YYYY-MM-DD-{slug}-report.html; keep reports/latest.html current
- Prefer hub pages in top nav; do not link to pages that do not exist
- Mermaid: match examples/mermaid-gallery.html (flowchart, sequence, class, ER, state, gantt, legend colors)
- After nav hub changes: python tools/standardize_navbars.py
- After new public pages: python tools/build_search_index.py
- Match existing stub tone: concise, tables for structured facts, placeholders only when truly unknown
- Never invent confidential schemas, credentials, or employer-proprietary details
- When adding a public page, update domain-directory.html, sitemap.html, and Domains nav as needed

Read SITE-CONTRACT.md, TOOLS.md, and FILL-IN.md before large structural edits.
Edit files in place; do not create a parallel docs system.
```
