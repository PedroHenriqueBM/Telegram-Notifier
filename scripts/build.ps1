# Builds the Windows executable into .\release\
# Usage: powershell -ExecutionPolicy Bypass -File scripts\build.ps1 [-SkipTests]
param([switch]$SkipTests)
$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..")

$venv = ".build-venv"
$out  = "release"
$name = "telegram-notifier-windows-x86_64.exe"

if (-not (Test-Path $venv)) { python -m venv $venv }
& "$venv\Scripts\python.exe" -m pip install -q --upgrade pip
& "$venv\Scripts\python.exe" -m pip install -q -r requirements-dev.txt

if (-not $SkipTests) {
  Write-Host ">> Running tests"
  & "$venv\Scripts\python.exe" -m pytest -q
  if ($LASTEXITCODE -ne 0) { throw "Tests failed" }
}

Write-Host ">> Building with PyInstaller"
Remove-Item -Recurse -Force build, dist -ErrorAction SilentlyContinue
& "$venv\Scripts\pyinstaller.exe" packaging\telegram-notifier.spec --noconfirm --log-level WARN
if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed" }

Write-Host ">> Smoke-testing the frozen executable"
$p = Start-Process dist\telegram-notifier.exe -ArgumentList "--selftest" -Wait -PassThru
if ($p.ExitCode -ne 0) { throw "Executable self-test failed" }

New-Item -ItemType Directory -Force $out | Out-Null
Copy-Item dist\telegram-notifier.exe "$out\$name" -Force
Write-Host ">> Done: $out\$name"
