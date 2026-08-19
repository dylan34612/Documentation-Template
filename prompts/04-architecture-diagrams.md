# Architecture diagrams

```text
Update {slug}-domain/architecture/index.html.

Context:
{how data moves, key systems, environments}

Use examples/mermaid-gallery.html and examples/mermaid-snippets.md as the style guide.

Produce:
1. One context Mermaid flowchart (sources → landing → curated → consumers).
2. One sequence diagram for the primary happy path (autonumber + failure alt if relevant).
3. Optionally classDiagram for component responsibilities or erDiagram for entities.
4. A short “Design decisions” list with links to ADR files if they exist under Notes/adrs/.

Rules:
- Use mermaid CDN already on the page; class="mermaid"; site.js initializes Mermaid.
- Stable node ids; no spaces in ids.
- Do not invent systems I did not name — group unknowns as ExternalSystem or TBD.
- Keep prose minimal; diagrams carry the story.
- If the page needs a new deep page (e.g. layering.html), create it only if necessary and link it as a card from the hub; update sitemap.
```
