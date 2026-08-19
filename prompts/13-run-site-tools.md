# Run site tools

```text
Maintain this architecture notebook’s tooling per TOOLS.md.

Install (once):
  pip install -r tools/requirements-search.txt
  # or minimal: pip install beautifulsoup4 lxml

Tasks (run only what applies):
1. Domains/nav hubs changed → edit tools/nav_template.html →
   python tools/standardize_navbars.py
2. Added/renamed public HTML →
   python tools/build_search_index.py --keyword-only
   (or --full for hybrid embeddings + related pages)
3. Footers inconsistent →
   python tools/normalize_footers.py
4. New git repo →
   python tools/install_git_hooks.py
5. Smoke-check examples/ui-patterns.html and examples/search-and-tools.md:
   Ctrl/⌘K search, Ask tab, print FAB

Confirm pages include site.css, search.css, print.css, site.js, search.js
with correct ../ depth. Report commands run and files changed.
Do not commit unless I ask.
```
