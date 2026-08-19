<#
.SYNOPSIS
  Bootstrap a personal architecture-docs working copy from this template.

.EXAMPLE
  .\tools\bootstrap.ps1 -OutputPath "..\My-Architecture-Notes"
#>
[CmdletBinding()]
param(
  [Parameter(Mandatory = $true)]
  [string]$OutputPath,

  [string]$ConfigPath = ""
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
if (-not $ConfigPath) { $ConfigPath = Join-Path $root "CONFIG.md" }

if (-not (Test-Path $ConfigPath)) {
  throw "CONFIG.md not found at $ConfigPath"
}

$map = @{}
Get-Content $ConfigPath | ForEach-Object {
  if ($_ -match '^\s*([A-Z0-9_]+)=(.*)\s*$') {
    $map[$Matches[1]] = $Matches[2].Trim()
  }
}

$required = @(
  "ORG","ORG_LONG","PLATFORM_NAME","PLATFORM_SHORT","YEAR",
  "AUTHOR","PRIMARY_DOMAIN_NAME","PRIMARY_DOMAIN_SLUG","PRIMARY_DOMAIN_BLURB"
)
foreach ($k in $required) {
  if (-not $map.ContainsKey($k) -or [string]::IsNullOrWhiteSpace($map[$k])) {
    throw "Missing CONFIG value: $k"
  }
}

$slug = $map["PRIMARY_DOMAIN_SLUG"]
$map["PRIMARY_DOMAIN_FOLDER"] = "{0}-domain" -f $slug
$map["DOMAIN_NAME"] = $map["PRIMARY_DOMAIN_NAME"]
$map["DOMAIN_SLUG"] = $map["PRIMARY_DOMAIN_SLUG"]
$map["DOMAIN_BLURB"] = $map["PRIMARY_DOMAIN_BLURB"]
$map["DOMAIN_FOLDER"] = $map["PRIMARY_DOMAIN_FOLDER"]

$out = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($OutputPath)
if (Test-Path $out) {
  throw "Output path already exists: $out"
}

Write-Host "Copying template -> $out"
Copy-Item -Path $root -Destination $out -Recurse -Force

$domainSrc = Join-Path $out "_domain-template"
$domainDst = Join-Path $out $map["PRIMARY_DOMAIN_FOLDER"]
if (-not (Test-Path $domainSrc)) {
  throw "Missing _domain-template at $domainSrc"
}
Copy-Item -Path $domainSrc -Destination $domainDst -Recurse -Force

function Replace-TokensInTree([string]$basePath, [hashtable]$tokens, [string[]]$excludeDirNames) {
  $exts = @("*.html","*.md","*.css","*.js")
  foreach ($pattern in $exts) {
    Get-ChildItem -Path $basePath -Recurse -File -Filter $pattern | ForEach-Object {
      $skip = $false
      foreach ($ex in $excludeDirNames) {
        if ($_.FullName -match [regex]::Escape([IO.Path]::DirectorySeparatorChar + $ex + [IO.Path]::DirectorySeparatorChar)) {
          $skip = $true; break
        }
        if ($_.Directory.Name -eq $ex -and $ex -eq "tools") { $skip = $true; break }
      }
      if ($skip) { return }

      # Keep pristine domain shell tokens for future copies
      if ($_.FullName -match [regex]::Escape([IO.Path]::Combine($basePath, "_domain-template"))) {
        return
      }

      $text = Get-Content -Raw -Encoding UTF8 -Path $_.FullName
      foreach ($key in $tokens.Keys) {
        $token = "[[" + $key + "]]"
        $text = $text.Replace($token, $tokens[$key])
      }
      [System.IO.File]::WriteAllText($_.FullName, $text, [System.Text.UTF8Encoding]::new($false))
    }
  }
}

# Replace everywhere except tools/ scripts and the pristine _domain-template/
Replace-TokensInTree -basePath $out -tokens $map -excludeDirNames @("tools")

# Nav template must get org/platform tokens (keep {{PREFIX}} for the Python standardizer)
$navTpl = Join-Path $out "tools\nav_template.html"
if (Test-Path $navTpl) {
  $text = Get-Content -Raw -Encoding UTF8 -Path $navTpl
  foreach ($key in $map.Keys) {
    $token = "[[" + $key + "]]"
    $text = $text.Replace($token, $map[$key])
  }
  [System.IO.File]::WriteAllText($navTpl, $text, [System.Text.UTF8Encoding]::new($false))
}

Write-Host "Done."
Write-Host "Open: $(Join-Path $out 'index.html')"
Write-Host "Primary domain: $domainDst"
Write-Host "Reusable shell kept at: $domainSrc"
Write-Host "Optional: python tools/standardize_navbars.py ; python tools/build_search_index.py"
Write-Host "Next: fill discovery, then architecture; see FILL-IN.md + examples/"
