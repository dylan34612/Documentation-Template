# Search / Ask — smoke checklist

After tooling is installed:

1. `pip install beautifulsoup4 lxml` (minimum) or full `pip install -r tools/requirements-search.txt`
2. `python tools/build_search_index.py --keyword-only`
3. Open `examples/ui-patterns.html` via Live Server (or double-click after index JS is written)
4. Press **Ctrl/⌘ K** — Search modal opens
5. Type `governance` — hits appear (MiniSearch)
6. Switch to **Ask** tab — extractive answer works without the LLM; abstractive downloads model on first use
7. Confirm print FAB bottom-right and Save PDF / print stylesheet
8. `python tools/standardize_navbars.py` — nav search icon calls `openSiteSearch()`

See [TOOLS.md](../TOOLS.md) and [prompts/13-run-site-tools.md](../prompts/13-run-site-tools.md).
