# Bootstrap configuration

Fill these values, then run `tools/apply_config.py` (preview) or `tools/bootstrap.ps1` (new copy).

Tokens in HTML use double brackets, e.g. `ORG` → `[[ORG]]` in pages before apply/bootstrap.

| Token | Example | Notes |
|---|---|---|
| ORG | Acme Corp | Short company / org name |
| ORG_LONG | Acme Corporation Data Platform | Footer / legal-style name |
| PLATFORM_NAME | Acme Enterprise Data Architecture | Nav product label + titles |
| PLATFORM_SHORT | Acme EDA | Compact label in the nav mark |
| YEAR | 2026 | Footer year |
| AUTHOR | Your Name | Optional owner line |
| PRIMARY_DOMAIN_NAME | Orders Domain | First example domain display name |
| PRIMARY_DOMAIN_SLUG | orders | Folder becomes `orders-domain` |
| PRIMARY_DOMAIN_BLURB | Order capture through fulfillment analytics | One-liner |
| PRIMARY_DOMAIN_FOLDER | *(derived)* | Set automatically |
| DOMAIN_NAME / DOMAIN_SLUG / DOMAIN_BLURB | *(derived)* | Filled in the primary domain pack; left as tokens in `_domain-template/` |

## Values (edit me)

```
ORG=Your Org
ORG_LONG=Your Org — Enterprise Data & Analytics
PLATFORM_NAME=Enterprise Data Architecture
PLATFORM_SHORT=EDA
YEAR=2026
AUTHOR=Your Name
PRIMARY_DOMAIN_NAME=Example Domain
PRIMARY_DOMAIN_SLUG=example
PRIMARY_DOMAIN_BLURB=Replace with the first domain you will document
```
