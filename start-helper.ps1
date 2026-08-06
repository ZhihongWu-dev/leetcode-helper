$ErrorActionPreference = "Stop"
$workspace = Split-Path -Parent $MyInvocation.MyCommand.Path
$manifest = Get-Content (Join-Path $workspace "browser-extension\manifest.json") -Raw | ConvertFrom-Json
$expectedVersion = $manifest.version
$agentPath = (Resolve-Path (Join-Path $workspace "agent.py")).Path
$healthUrl = "http://127.0.0.1:8765/api/health"

function Get-HelperHealth {
    try { return Invoke-RestMethod -Uri $healthUrl -TimeoutSec 2 }
    catch { return $null }
}

$health = Get-HelperHealth
if ($health -and $health.version -eq $expectedVersion) { exit 0 }

$listener = Get-NetTCPConnection -LocalPort 8765 -State Listen -ErrorAction SilentlyContinue
if ($listener) {
    $process = Get-CimInstance Win32_Process -Filter "ProcessId = $($listener.OwningProcess)"
    $normalizedCommand = ($process.CommandLine -replace '"', '').ToLowerInvariant()
    if (-not ($normalizedCommand.Contains($agentPath.ToLowerInvariant()) -and $normalizedCommand.Contains("--serve"))) {
        exit 3
    }
    Stop-Process -Id $listener.OwningProcess -Force
    Start-Sleep -Milliseconds 500
}

$python = (Get-Command python.exe).Source
$stdout = Join-Path $workspace "data\server.log"
$stderr = Join-Path $workspace "data\server-error.log"
Start-Process -FilePath $python -ArgumentList @("-u", "`"$agentPath`"", "--serve") -WorkingDirectory $workspace -WindowStyle Hidden -RedirectStandardOutput $stdout -RedirectStandardError $stderr

$deadline = (Get-Date).AddSeconds(10)
do {
    Start-Sleep -Milliseconds 300
    $health = Get-HelperHealth
} until (($health -and $health.version -eq $expectedVersion) -or (Get-Date) -gt $deadline)

if ($health -and $health.version -eq $expectedVersion) { exit 10 }
exit 4
