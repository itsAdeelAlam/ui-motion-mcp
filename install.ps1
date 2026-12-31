# Windows bootstrap. No package installation without an affirmative answer or -Yes.
param([switch]$DryRun, [switch]$Yes, [switch]$Test, [switch]$Dev, [string[]]$Client, [switch]$NoSkills)
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
function Approve([string]$Question) {
    if ($DryRun) { Write-Host 'DRY RUN: no changes made.'; return $false }
    if ($Yes) { Write-Host 'Approved with -Yes.'; return $true }
    $answer = Read-Host "$Question [y/N]"
    return ($answer -match '^(y|yes)$')
}
function Find-Python {
    # Probing the Windows Store alias or modern py launcher can trigger an
    # unrequested download, so only execute actual interpreter paths.
    $candidates = @()
    foreach ($candidate in @('python', 'python3', 'python3.14', 'python3.13', 'python3.12', 'python3.11', 'python3.10')) {
        $resolved = Get-Command $candidate -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
        if ($resolved -and $resolved.Source -notlike '*\Microsoft\WindowsApps\*') {
            $candidates += $resolved.Source
        }
    }
    if ($env:LOCALAPPDATA) {
        $base = Join-Path $env:LOCALAPPDATA 'Programs\Python'
        if (Test-Path -LiteralPath $base) {
            $candidates += @(Get-ChildItem -LiteralPath $base -Directory | ForEach-Object { Join-Path $_.FullName 'python.exe' })
        }
    }
    foreach ($candidate in ($candidates | Select-Object -Unique)) {
        if (Test-Path -LiteralPath $candidate -PathType Leaf) {
            try {
                $result = & $candidate -I -c "import sys; print(sys.executable); sys.exit(sys.version_info < (3,10))" 2>$null
                if ($LASTEXITCODE -eq 0 -and $result) {
                    $p = $result | Select-Object -Last 1
                    if ((Test-Path -LiteralPath $p -PathType Leaf) -and (Has-Venv $p)) { return $p }
                }
            } catch {}
        }
    }
    return $null
}
function Has-Venv($Python) {
    if (-not $Python) { return $false }
    try { & $Python -I -c 'import venv, ensurepip' 2>$null; return ($LASTEXITCODE -eq 0) } catch { return $false }
}
function Has-FFmpeg {
    return (Get-Command ffmpeg.exe -CommandType Application -ErrorAction SilentlyContinue) -and
           (Get-Command ffprobe.exe -CommandType Application -ErrorAction SilentlyContinue)
}
$links = Join-Path $env:LOCALAPPDATA 'Microsoft\WinGet\Links'
if (-not (Has-FFmpeg) -and (Test-Path -LiteralPath $links -PathType Container)) {
    $env:Path = "$env:Path;$links"
}
$python = Find-Python
$needPython = -not $python
$needFFmpeg = -not (Has-FFmpeg)
Write-Host "UI Motion MCP - Windows installer"
Write-Host "Python: $python"
Write-Host "FFmpeg missing: $needFFmpeg"
$packages = @()
if ($needPython) { $packages += 'Python.Python.3.12' }
if ($needFFmpeg) { $packages += 'Gyan.FFmpeg' }
if ($packages.Count -gt 0) {
    if (-not (Get-Command winget -ErrorAction SilentlyContinue)) {
        Write-Host 'WinGet is required for automatic system dependency installation. Install App Installer through Microsoft or install Python/FFmpeg manually.'; exit 1
    }
    Write-Host 'Proposed WinGet operations (package agreements will be accepted if you approve):'
    $options = @('--exact', '--source', 'winget', '--scope', 'user', '--silent',
                 '--disable-interactivity', '--accept-package-agreements', '--accept-source-agreements')
    foreach ($package in $packages) { Write-Host "  winget install --id $package $options" }
    if (-not (Approve 'Install the missing system dependencies?')) {
        if ($DryRun) { Write-Host 'Next phase would prepare a private per-user environment (-Dev uses this folder).' }
        exit 0
    }
    foreach ($package in $packages) {
        & winget install --id $package @options
        if ($LASTEXITCODE -ne 0) { throw "WinGet installation failed for $package (exit code $LASTEXITCODE)." }
    }
    # Pick up new per-user packages without switching to a different
    # machine-wide Python when only FFmpeg was missing.
    $userPath = [Environment]::GetEnvironmentVariable('Path','User')
    $env:Path = "$env:Path;$links;$userPath"
    if ($needPython) { $python = Find-Python }
    if (-not $python -or -not (Has-FFmpeg)) {
        Write-Host 'Open a new PowerShell window after installation, then rerun this script.'; exit 1
    }
}
$flags = @()
if ($DryRun) { $flags += '--dry-run' }
if ($Yes) { $flags += '--yes' }
if ($Test) { $flags += '--test' }
if ($Dev) { $flags += '--dev' }
if ($NoSkills) { $flags += '--no-skills' }
foreach ($name in $Client) { $flags += @('--client', $name) }
& $python -I (Join-Path $PSScriptRoot 'installer.py') @flags
exit $LASTEXITCODE
