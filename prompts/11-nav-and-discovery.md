# Nav and discovery wiring

```text
I added or will add this public page:

Path: {relative/path.html}
Title: {title}
Kind: {platform hub | domain section | deep page | report}
Domain (if any): {slug}

Wire discovery correctly:
1. sitemap.html entry
2. domain-directory.html card if it is a new domain home
3. Domains dropdown / section cards on the domain home if it is a new section hub
4. Parent hub link (architecture/index, data-models/index, implementation/index, or platform index)
5. status.html only if it is a domain health / report surface

Do not add deep SQL/dictionary/report pages to the top bar.
Confirm no broken relative asset prefixes (../ vs ../../).
Show a checklist of links updated when done.
```
