# Builds the Windows installer for CivilsPrep.ai.
# Usage (from the repository root, in PowerShell):  .\packaging\build.ps1
param([switch]$SkipTests)
$ErrorActionPreference = "Stop"
Set-Location (Split-Path $PSScriptRoot -Parent)

if (-not (Test-Path .venv)) { py -3 -m venv .venv }
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt

if (-not $SkipTests) {
    Write-Host "Running tests..."
    .\.venv\Scripts\python.exe -m pytest -q tests
    if ($LASTEXITCODE -ne 0) { throw "Tests failed" }
}

Write-Host "Building app folder with PyInstaller..."
.\.venv\Scripts\pyinstaller.exe packaging\civilsprep.spec --noconfirm --clean
if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed" }

$iscc = "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe"
if (-not (Test-Path $iscc)) { $iscc = "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe" }
if (Test-Path $iscc) {
    Write-Host "Building installer with Inno Setup..."
    & $iscc packaging\installer.iss
    Write-Host "Done: packaging\Output\CivilsPrep.ai-Setup-*.exe"
} else {
    Write-Warning "Inno Setup 6 not found. Install it (winget install JRSoftware.InnoSetup) to build Setup.exe."
    Write-Host "The portable app is ready in dist\CivilsPrep.ai\CivilsPrep.ai.exe"
}
