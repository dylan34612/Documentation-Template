# New domain pack

```text
Add a new domain to this architecture site.

Display name: {DOMAIN_NAME}
Slug: {slug}          # folder will be {slug}-domain
Blurb: {one sentence}
Maturity: {planned | in-development | production}
Known context:
{stakeholders, sources, consumers, risks — bullets}

Steps:
1. Copy _domain-template/ → {slug}-domain/
2. Replace [[DOMAIN_NAME]], [[DOMAIN_SLUG]], [[DOMAIN_BLURB]] (and any leftover platform tokens) inside that folder.
3. Set meta maturity on the domain home.
4. Fill details/discovery.html from my context; leave unknowns as placeholders.
5. Leave architecture/data-models/implementation as honest stubs unless I provided enough to draft.
6. Update discovery surfaces per templates/NEW-DOMAIN-CHECKLIST.md:
   - domain-directory.html
   - sitemap.html
   - Domains dropdown on platform pages (index, status, governance, etc.)
   - status.html domain health table

Do not create pages outside the domain contract. Match existing HTML style.
```
