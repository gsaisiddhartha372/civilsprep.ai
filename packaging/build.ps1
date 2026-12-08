# Builds the Windows installer for CivilsPrep.ai.
# Usage (from the repository root, in PowerShell):  .\packaging\build.ps1
param([switch]$SkipTests)
$ErrorActionPreference = "Stop"
Set-Location (Split-Path $PSScriptRoot -Parent)

# Use the Python on PATH (GitHub's setup-python, or your own). Fall back to the
# "py" launcher asking for 3.13 explicitly, because "py -3" picks the newest
# installed Python, which may be too new for some wheels (onnxruntime).
if (-not (Test-Path .venv)) {
    if (Get-Command python -ErrorAction SilentlyContinue) { python -m venv .venv }
    else { py -3.13 -m venv .venv }
    if ($LASTEXITCODE -ne 0) { throw "Could not create the virtual environment (Python 3.11-3.13 needed)" }
}
.\.venv\Scripts\python.exe --version
.\.venv\Scripts\python.exe -m pip install --upgrade pip
if ($LASTEXITCODE -ne 0) { throw "pip upgrade failed" }
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
if ($LASTEXITCODE -ne 0) { throw "Installing requirements failed" }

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
    if ($LASTEXITCODE -ne 0) { throw "Inno Setup failed" }
    Write-Host "Done: packaging\Output\CivilsPrep.ai-Setup-*.exe"
} else {
    Write-Warning "Inno Setup 6 not found. Install it (winget install JRSoftware.InnoSetup) to build Setup.exe."
    Write-Host "The portable app is ready in dist\CivilsPrep.ai\CivilsPrep.ai.exe"
}
