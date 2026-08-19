# Rebuild search index when HTML docs are staged (Windows).
# Opt-in once for this repo (Git for Windows):
#   git config core.hooksPath .githooks
# And ensure pre-commit can invoke this, or use the bash pre-commit shim.

$ErrorActionPreference = "Continue"
$root = git rev-parse --show-toplevel
Set-Location $root

$staged = git diff --cached --name-only --diff-filter=ACM
$html = $staged | Where-Object { $_ -match '\.html$' }
if (-not $html) { exit 0 }

$py = Get-Command python -ErrorAction SilentlyContinue
if (-not $py) { $py = Get-Command python3 -ErrorAction SilentlyContinue }
if (-not $py) {
    Write-Host "pre-commit: python not found; skipping search index rebuild"
    exit 0
}

& $py.Source tools/build_search_index.py --incremental
if ($LASTEXITCODE -ne 0) {
    Write-Host "pre-commit: hybrid rebuild failed; trying --keyword-only"
    & $py.Source tools/build_search_index.py --keyword-only --full
}
if ($LASTEXITCODE -ne 0) {
    Write-Host "pre-commit: search index rebuild failed (continuing). Install:"
    Write-Host "  pip install -r tools/requirements-search.txt"
    exit 0
}

if (Test-Path assets/search-index.json) {
    git add assets/search-index.json
}
if (Test-Path assets/js/search-index-data.js) {
    git add assets/js/search-index-data.js
}
exit 0
