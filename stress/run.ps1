param(
    [string]$HostUrl = 'http://127.0.0.1:8000',
    [int]$Users = 5,
    [int]$SpawnRate = 1,
    [string]$Duration = '2m'
)

$ErrorActionPreference = 'Stop'
if (-not $env:STRESS_ACCOUNTS) {
    throw 'Set STRESS_ACCOUNTS to one or more username:password pairs.'
}

$root = Split-Path -Parent $PSScriptRoot
$python = Join-Path $root '.venv\Scripts\python.exe'
$results = Join-Path $PSScriptRoot 'results'
New-Item -ItemType Directory -Force -Path $results | Out-Null
$prefix = Join-Path $results (Get-Date -Format 'yyyyMMdd_HHmmss')

& $python -m locust -f (Join-Path $PSScriptRoot 'locustfile.py') `
    --host $HostUrl --headless --users $Users --spawn-rate $SpawnRate `
    --run-time $Duration --csv $prefix --html "$prefix.html"
if ($LASTEXITCODE -ne 0) { throw "Locust exited with code $LASTEXITCODE" }
Write-Host "Reports: $prefix*.csv and $prefix.html"
