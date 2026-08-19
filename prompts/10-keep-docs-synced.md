# Keep docs synced after a change

```text
I changed behavior/process in the platform or domain. Update the architecture docs in the same change.

What changed:
{summary}

Code / config touchpoints (optional):
{paths}

Find and update the canonical narrative pages (implementation hubs, architecture flows, status reports, checklists). Follow SITE-CONTRACT.md.

Rules:
- Same turn: docs with the behavior change — do not defer unless I say so.
- If you add a new public HTML page, wire domain-directory / sitemap / Domains nav.
- Match existing page style (header, breadcrumb, info/warning/success, tables, Mermaid when a flow changes).
- Skip full rewrites for typos or internal renames with no operator-visible contract change; still fix operator-facing path/artifact names.
- List every doc file you edited at the end.
```

Optional Cursor rule (save under `.cursor/rules/keep-docs-updated.mdc` in a working copy):

```markdown
---
description: Keep architecture HTML docs in sync when behavior or process changes
alwaysApply: true
---

When you change behavior, process, layout, job wiring, reporting, or coverage described in this architecture site, update the docs in the same change. Follow SITE-CONTRACT.md. Wire new public pages into sitemap, domain-directory, and Domains nav.
```
