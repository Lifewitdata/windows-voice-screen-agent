# Build SamAI.exe on Windows. Run from sam-ai root with .venv active.
$ErrorActionPreference = "Stop"
Set-Location (Split-Path $PSScriptRoot -Parent)
pip install pyinstaller
pyinstaller --noconfirm packaging/SamAI.spec
if (-not (Test-Path "dist/SamAI/SamAI.exe")) { throw "Build failed: dist/SamAI/SamAI.exe not created" }
Copy-Item .env.example dist/SamAI/.env.example -Force
Write-Host "Done: dist\SamAI\SamAI.exe  (copy your .env next to SamAI.exe, then double-click)"
