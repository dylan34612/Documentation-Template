<#
.SYNOPSIS
  One-command setup for this notebook on Windows.

.EXAMPLE
  .\tools\setup.ps1
  .\tools\setup.ps1 -Profile personal -All
#>
[CmdletBinding()]
param(
  [ValidateSet("work", "personal")][string]$Profile = "work",
  [switch]$WithDeps,
  [switch]$Obsidian,
  [switch]$Hooks,
  [switch]$All
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)

$python = "python"
if (-not (Get-Command $python -ErrorAction SilentlyContinue)) { $python = "py" }
if (-not (Get-Command $python -ErrorAction SilentlyContinue)) {
  throw "Python 3 not found on PATH. Install it from https://python.org and re-run."
}

$argv = @((Join-Path $root "tools\setup.py"), "--profile", $Profile)
if ($WithDeps) { $argv += "--with-deps" }
if ($Obsidian) { $argv += "--obsidian" }
if ($Hooks)    { $argv += "--hooks" }
if ($All)      { $argv += "--all" }

& $python @argv
