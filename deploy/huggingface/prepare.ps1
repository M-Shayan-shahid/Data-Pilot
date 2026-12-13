# Assembles a Hugging Face Space folder for Data Pilot.
#
# Usage:
#   .\deploy\huggingface\prepare.ps1 -Target .\deploy\space
#
# The target folder is safe to upload as-is:
#   hf upload <username>/<space-name> .\deploy\space . --repo-type space

[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [string]$Target
)

$ErrorActionPreference = "Stop"

$root = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$dest = if ([IO.Path]::IsPathRooted($Target)) {
    [IO.Path]::GetFullPath($Target)
} else {
    [IO.Path]::GetFullPath((Join-Path (Get-Location) $Target))
}

New-Item -ItemType Directory -Force -Path $dest | Out-Null
New-Item -ItemType Directory -Force -Path (Join-Path $dest "web") | Out-Null
New-Item -ItemType Directory -Force -Path (Join-Path $dest "api") | Out-Null

$rootFiles = @(
    "Dockerfile",
    ".dockerignore",
    "requirements-deploy.txt",
    "agents.py",
    "auth.py",
    "cleaning.py",
    "generate_data.py",
    "graph.py",
    "storage.py",
    "tools.py",
    "tools_general.py",
    "sales.csv"
)

foreach ($file in $rootFiles) {
    Copy-Item -LiteralPath (Join-Path $root $file) -Destination $dest -Force
}

Copy-Item -Path (Join-Path $root "api\*") -Destination (Join-Path $dest "api") -Force
Get-ChildItem -LiteralPath (Join-Path $dest "api") -Directory -Filter "__pycache__" -ErrorAction SilentlyContinue |
    Remove-Item -Recurse -Force

Copy-Item -LiteralPath (Join-Path $root "web\src") -Destination (Join-Path $dest "web") -Recurse -Force

if (Test-Path (Join-Path $root "web\public")) {
    Copy-Item -LiteralPath (Join-Path $root "web\public") -Destination (Join-Path $dest "web") -Recurse -Force
}

$webFiles = @(
    "package.json",
    "package-lock.json",
    "next.config.ts",
    "next-env.d.ts",
    "postcss.config.mjs",
    "tailwind.config.ts",
    "tsconfig.json"
)

foreach ($file in $webFiles) {
    Copy-Item -LiteralPath (Join-Path $root "web\$file") -Destination (Join-Path $dest "web") -Force
}

# The Space card (YAML front matter tells Hugging Face to use Docker on port 8000).
Copy-Item -LiteralPath (Join-Path $PSScriptRoot "README.md") -Destination (Join-Path $dest "README.md") -Force

Write-Host ""
Write-Host "Space folder ready: $dest" -ForegroundColor Green
Write-Host "Upload it with:" -ForegroundColor Cyan
Write-Host "  hf upload <username>/<space-name> `"$dest`" . --repo-type space"
