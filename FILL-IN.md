# Fill-in guide — new company / new platform

Work top-down. Empty stubs are fine; filled stubs beat scattered notes.

## Day 1–2: Rename and orient

- [ ] Run `tools/bootstrap.ps1` with your `CONFIG.md` values
- [ ] Pin `prompts/00-system-context.md` as Cursor context or a project rule
- [ ] Optionally run `prompts/01-bootstrap-platform.md` with your rough notes
- [ ] Replace logo placeholders in `assets/` (or remove brand `<img>` tags)
- [ ] Write a 5–10 sentence platform purpose on `index.html`
- [ ] List known systems on `entities.html` (even if rough)
- [ ] Browse `examples/mermaid-gallery.html` and `examples/ui-patterns.html` once so diagram/UI conventions are familiar
- [ ] Optionally run `python tools/build_search_index.py` after first pages are filled

## Week 1: Map domains

- [ ] Identify 2–5 business/data domains
- [ ] Add each to `domain-directory.html` and the Domains dropdown
- [ ] For each domain, copy `_domain-template/` → `{slug}-domain/` (or use `prompts/02-new-domain.md`)
- [ ] Fill domain `details/discovery.html`: stakeholders, sources, consumers, risks (or `prompts/03-fill-discovery.md`)
- [ ] Mark maturity: `planned` | `in-development` | `production`

## Week 2: Shared playbooks

- [ ] `governance.html` — ownership, access model, quality bars, review cadences
- [ ] `ingestion-strategies.html` — snapshot / CDC / API / file patterns you actually use
- [ ] `status.html` — one-pager of what’s live vs blocked
- [ ] Start `Notes/` with meeting notes using the meeting template

## Ongoing: Domain depth

Per domain, deepen in this order:

1. **Details** — problem, scope, non-goals, interfaces
2. **Architecture** — context diagram + 1–2 sequence/flow Mermaid diagrams
3. **Data models** — glossary + key tables/contracts (link out if huge)
4. **Implementation** — checklist / timeline / game plan
5. **Reports** — dated status HTML every sprint or milestone

## Decision hygiene

- Non-trivial choices → `templates/ADR.md` (copy into `Notes/adrs/` or domain `architecture/`)
- Feature/system designs → `templates/TECH-DESIGN.md`
- Never leave “TBD forever” — either fill, link, or delete the stub

## Personal portability checklist (when you leave)

- [ ] Confirm this folder has **no** employer confidential data, schemas, or credentials
- [ ] Keep only structure, your generic playbooks, and anonymized patterns
- [ ] Re-bootstrap at the next company from a clean copy of this template
