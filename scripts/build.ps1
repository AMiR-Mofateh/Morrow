<#
.SYNOPSIS
  Builds Morrow end to end: tests -> brand assets -> PyInstaller app -> smoke test of the built exe -> installer.

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File scripts\build.ps1
  powershell -ExecutionPolicy Bypass -File scripts\build.ps1 -SkipTests -Version 1.0.1

.NOTES
  Requires: .venv with requirements-dev.txt installed, and Inno Setup 6.6+ (ISCC.exe) either on PATH,
  in .tools\InnoSetup6, or in the default Program Files location.
#>
param(
    [switch]$SkipTests,
    [string]$Version = ""
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root
$Py = Join-Path $Root ".venv\Scripts\python.exe"
if (-not (Test-Path $Py)) { throw "Virtual environment not found. Run: python -m venv .venv; .venv\Scripts\pip install -r requirements-dev.txt" }

if (-not $Version) {
    $Version = (& $Py -c "import morrow; print(morrow.__version__)").Trim()
}
Write-Host "==> Building Morrow $Version" -ForegroundColor Cyan

if (-not $SkipTests) {
    Write-Host "==> Running tests"
    & $Py -m pytest -q -p no:cacheprovider tests
    if ($LASTEXITCODE -ne 0) { throw "Tests failed" }
}

Write-Host "==> Brand assets"
& $Py branding\build_brand.py
if ($LASTEXITCODE -ne 0) { throw "Brand build failed" }

Write-Host "==> PyInstaller"
& (Join-Path $Root ".venv\Scripts\pyinstaller.exe") packaging\morrow.spec --noconfirm --clean --distpath dist --workpath build --log-level WARN
if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed" }

Write-Host "==> Smoke test of the built executable"
$smokeDir = Join-Path $env:TEMP ("morrow-build-smoke-" + [guid]::NewGuid().ToString("N"))
$report = Join-Path $Root "build\smoke-report.json"
$p = Start-Process -FilePath "dist\Morrow\Morrow.exe" -ArgumentList @("--data-dir", "`"$smokeDir`"", "--smoke-test", "`"$report`"") -Wait -PassThru
$result = Get-Content $report -Raw | ConvertFrom-Json
Remove-Item $smokeDir -Recurse -Force -ErrorAction SilentlyContinue
if ($p.ExitCode -ne 0 -or -not $result.ok) {
    $result.steps | Where-Object { -not $_.ok } | Format-Table name, detail -AutoSize | Out-String | Write-Host
    throw "Smoke test of the built app failed (exit $($p.ExitCode))"
}
Write-Host ("    passed {0} steps, startup {1} ms, worst page switch {2} ms" -f $result.steps.Count, $result.startup_ms, $result.worst_switch_ms)

Write-Host "==> Installer"
$iscc = @(
    (Get-Command ISCC.exe -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Source),
    (Join-Path $Root ".tools\InnoSetup6\ISCC.exe"),
    "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe",
    "$env:ProgramFiles\Inno Setup 6\ISCC.exe",
    "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe"
) | Where-Object { $_ -and (Test-Path $_) } | Select-Object -First 1
if (-not $iscc) { throw "ISCC.exe (Inno Setup 6.6+) not found" }
& $iscc /Qp "/DAppVersion=$Version" installer\morrow.iss
if ($LASTEXITCODE -ne 0) { throw "Installer build failed" }

$setup = Join-Path $Root "dist\installer\Morrow-Setup-$Version.exe"
$hash = (Get-FileHash $setup -Algorithm SHA256).Hash
"$hash  Morrow-Setup-$Version.exe" | Set-Content -Encoding ascii (Join-Path $Root "dist\installer\Morrow-Setup-$Version.exe.sha256")
Write-Host "==> Done" -ForegroundColor Green
Write-Host "    App:       $Root\dist\Morrow\Morrow.exe"
Write-Host "    Installer: $setup"
Write-Host "    SHA-256:   $hash"
