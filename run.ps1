# Starts the FastAPI backend and the Next.js frontend together.
# Usage:  .\run.ps1
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $root

$python = if (Test-Path ".\venv\Scripts\python.exe") { Join-Path $root "venv\Scripts\python.exe" } else { "python" }

if (-not (Test-Path ".\.env")) {
    Write-Host "No .env found. Copy .env.example to .env and add GROQ_API_KEY before chatting." -ForegroundColor Yellow
}

Write-Host "Starting FastAPI  ->  http://127.0.0.1:8000/docs" -ForegroundColor Cyan
$apiArgs = "-NoExit", "-Command", "Set-Location '$root'; & '$python' -m uvicorn api.main:app --reload --port 8000"
Start-Process powershell -ArgumentList $apiArgs | Out-Null

Set-Location (Join-Path $root "web")
if (-not (Test-Path "node_modules")) {
    Write-Host "Installing frontend dependencies (first run only)..." -ForegroundColor Cyan
    npm install
}

Write-Host "Starting Next.js  ->  http://localhost:3000" -ForegroundColor Cyan
npm run dev
