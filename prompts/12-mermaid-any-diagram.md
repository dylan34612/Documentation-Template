# Mermaid — any diagram type

```text
Add or refresh Mermaid diagrams using examples/mermaid-gallery.html and examples/mermaid-snippets.md as the style guide.

Page to edit: {path.html}
Diagram purpose: {context | decision | sequence | components | ER | lifecycle | timeline}
Facts I know:
{systems, steps, failure modes}

Requirements:
1. Choose the right chart type from the gallery (do not invent exotic types unless needed).
2. Insert <div class="mermaid">…</div> (HTML) or a mermaid fence (Markdown).
3. Stable node ids (no spaces). Use autonumber on sequences. Include a failure alt when ops care.
4. Optional classDef legend for process/success/decision/external/error — match gallery colors.
5. Keep one idea per diagram; link additional diagrams from the section hub rather than one mega chart.
6. Ensure the page loads Mermaid CDN + assets/js/site.js (initialize is centralized there).
7. Add a short diagram-caption under the chart.

Do not invent systems I did not name.
```
