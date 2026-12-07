# Local scheduler fallback + dead-man's switch for the data-refresh pipeline.
# Committed so the local path is reproducible, not a one-off command in a shell.
#
# Normal case: the GitHub Actions workflow is healthy, the published heartbeat is
# young, and this script exits immediately (refresh_pipeline.py --watchdog).
# Failure case: the CI schedule died or the runner is blocked, so this host takes
# over - refresh, verify, commit, push - and exits non-zero if anything fails,
# which is what the hermes cron job reports.
#
# Usage: powershell -NoProfile -ExecutionPolicy Bypass -File tools\run_refresh_local.ps1
$ErrorActionPreference = "Stop"
$repo = Split-Path -Parent $PSScriptRoot
Set-Location $repo

function Resolve-Python {
    foreach ($candidate in @("py -3.14", "py -3", "python")) {
        try {
            $parts = $candidate.Split(" ")
            $exe = $parts[0]
            $args = @()
            if ($parts.Length -gt 1) { $args = @($parts[1..($parts.Length - 1)]) }
            $probe = & $exe @args -c "import yfinance,sys;print(sys.executable)" 2>$null
            if ($LASTEXITCODE -eq 0 -and $probe) { return @{ Exe = $exe; Args = $args; Path = ($probe | Select-Object -Last 1) } }
        } catch { }
    }
    throw "No Python interpreter with yfinance found (needs yfinance + pandas)."
}

$py = Resolve-Python
Write-Host "using python: $($py.Path)"
& $py.Exe @py.Args "tools/refresh_pipeline.py" --watchdog --render-page --commit --commit-pages
exit $LASTEXITCODE
