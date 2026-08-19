# New domain checklist

Use when adding a domain beyond the primary one created by bootstrap.

1. Copy `_domain-template/` → `{slug}-domain/`
2. Inside the new folder, replace:
   - `[[DOMAIN_NAME]]` → display name
   - `[[DOMAIN_SLUG]]` → kebab slug
   - `[[DOMAIN_BLURB]]` → one-liner
   - (Platform tokens like `[[ORG]]` / `[[PLATFORM_NAME]]` should already be filled if you ran `apply_config.py` or bootstrap; if cloning from the pristine `_domain-template` before that, replace those too.)
3. Set `<meta name="maturity">` on the domain home (`planned` | `in-development` | `production`).
4. Update discovery surfaces:
   - [ ] `domain-directory.html` (card)
   - [ ] `sitemap.html` (links)
   - [ ] Domains dropdown on platform pages
   - [ ] `status.html` domain health table
   - [ ] Platform `index.html` domains section
5. Fill `details/discovery.html` before deep architecture work.
6. When implementation starts: add `YYYY-MM-DD-{slug}-report.html` and refresh `reports/latest.html`.
