# Meeting corpus → documentation

Prompt 09 promotes **one** meeting. This one writes documentation from **many** — the job no
notetaker does for you. Use it when a topic has been discussed across several meetings and the
site should now state a settled position.

## 1. Assemble the context pack

```powershell
python tools/corpus_context.py --query "schema drift" --include-transcripts -o pack.md
# or scope it: --domain orders --since 2026-01-01
```

## 2. Prompt

```text
Attached is `pack.md`: a digest of everything in my notebook that touched this topic —
meetings, documents and my own notes —
with the note path beside each fact.

Write documentation from the corpus, not a meeting recap. Specifically:

1. Tell me what is SETTLED vs still OPEN. A position is settled if it was decided and never
   contradicted later; if two meetings disagree, the newer one wins — say so explicitly and
   name both dates.
2. Draft or update the page that should hold the settled position:
   - a durable technical choice        → templates/ADR.md (new ADR)
   - how a domain actually works       → {slug}-domain/architecture/index.html
   - what we know about the source     → {slug}-domain/details/discovery.html
   - what is blocked / next            → status.html
3. For every claim, cite the note path it came from as an HTML comment beside the line:
   <!-- source: Notes/2026/2026-08-14-example-ingestion-pattern-decision.md -->
4. List open questions that documentation cannot answer yet — those stay questions, not prose.

Rules:
- Never state anything the pack does not support. No inferred owners, dates or commitments.
- Obey SITE-CONTRACT.md: page anatomy, callout classes, nav rules, relative asset prefixes.
- Show me the planned file edits first; apply only what I approve.
```

## 3. After applying

```powershell
python tools/standardize_navbars.py
python tools/build_search_index.py --keyword-only
```

Then flip `promoted: false` → `true` in the front matter of the notes you drew from, so the
next pack shows what has already been written up.

## Variants

| Goal | Change |
|---|---|
| Quarterly review | `--since` the quarter start, no `--query`; ask for a themes-and-decisions narrative |
| Decision audit | `python tools/corpus_context.py --decisions`; ask which decisions never reached a doc |
| Onboarding a domain | `--domain {slug}`; ask for "what a new engineer must know", written as discovery |
| Stale-doc sweep | `python tools/doc_freshness.py --emit-prompts refresh/` writes one brief per stale page |
| Documents only | `--type document`; ask what the specs say that the site does not |
