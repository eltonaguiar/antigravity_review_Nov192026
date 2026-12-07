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
    $candidates = @(
        @("py", "-3.14"),
        @("py", "-3"),
        @("python")
    )
    foreach ($candidate in $candidates) {
        $exe = $candidate[0]
        $baseArgs = @()
        if ($candidate.Length -gt 1) { $baseArgs = $candidate[1..($candidate.Length - 1)] }
        try {
            $probeArgs = $baseArgs + @("-c", "import yfinance,sys;print(sys.executable)")
            $probe = & $exe @probeArgs 2>$null
            if ($LASTEXITCODE -eq 0 -and $probe) {
                return [pscustomobject]@{ Exe = $exe; ArgList = $baseArgs; Path = ($probe | Select-Object -Last 1) }
            }
        } catch { }
    }
    throw "No Python interpreter with yfinance found (needs yfinance + pandas)."
}

$py = Resolve-Python
[Console]::Error.WriteLine("using python: $($py.Path)")
$runArgs = @()
$runArgs += $py.ArgList
$runArgs += @("tools/refresh_pipeline.py", "--watchdog", "--render-page", "--commit", "--commit-pages")
& $py.Exe @runArgs
exit $LASTEXITCODE
