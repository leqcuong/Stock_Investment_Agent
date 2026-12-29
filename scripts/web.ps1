<#
.SYNOPSIS
  Start or stop the local screens (ai-scanner ui) in the background.
.EXAMPLE
  .\scripts\web.ps1 start            # start and open the browser
  .\scripts\web.ps1 start -NoBrowser
  .\scripts\web.ps1 stop
  .\scripts\web.ps1 restart
  .\scripts\web.ps1 status
  .\scripts\web.ps1 start -Port 8800 # use the same -Port for stop and status
#>
[CmdletBinding()]
param(
    [Parameter(Position = 0)]
    [ValidateSet('start', 'stop', 'restart', 'status')]
    [string]$Action = 'start',
    [ValidateRange(1, 65535)]
    [int]$Port = 8765,
    [string]$Config,
    [switch]$NoBrowser
)

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$exe = Join-Path $root '.venv\Scripts\ai-scanner.exe'
$logDir = Join-Path $root 'logs'
$outLog = Join-Path $logDir "web_$Port.log"
$errLog = Join-Path $logDir "web_$Port.err"
$url = "http://127.0.0.1:$Port/board"

function Get-PortOwner {
    # Every process listening on the port, with a flag telling whether it is our server.
    $ids = @(Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue |
            Select-Object -ExpandProperty OwningProcess -Unique)
    foreach ($id in $ids) {
        $p = Get-CimInstance Win32_Process -Filter "ProcessId=$id"
        [pscustomobject]@{
            Id     = $id
            Name   = $p.Name
            IsOurs = [bool]($p.CommandLine -match 'ai-scanner(\.exe)?"?\s+ui(\s|$)')
        }
    }
}

function Assert-NotForeign($owners) {
    $other = @($owners | Where-Object { -not $_.IsOurs })
    if ($other.Count) {
        throw "Port $Port is used by another program: $($other[0].Name) (PID $($other[0].Id)). It was left alone; use -Port for another port."
    }
}

function Start-Web {
    $owners = @(Get-PortOwner)
    Assert-NotForeign $owners
    if ($owners.Count) {
        Write-Host "Already running at $url (PID $($owners.Id -join ', '))"
    }
    else {
        if (-not (Test-Path -LiteralPath $exe)) { throw "Not found: $exe. Install the package into .venv first (pip install -e .)." }
        New-Item -ItemType Directory -Force -Path $logDir | Out-Null
        $arguments = "ui --port $Port"
        if ($Config) { $arguments += " --config `"$((Resolve-Path -LiteralPath $Config).ProviderPath)`"" }
        $proc = Start-Process -FilePath $exe -ArgumentList $arguments -WorkingDirectory $root -WindowStyle Hidden `
            -RedirectStandardOutput $outLog -RedirectStandardError $errLog -PassThru

        $deadline = (Get-Date).AddSeconds(30)
        do {
            Start-Sleep -Milliseconds 300
            $owners = @(Get-PortOwner | Where-Object { $_.IsOurs })
        } until ($owners.Count -or $proc.HasExited -or (Get-Date) -gt $deadline)

        if (-not $owners.Count) {
            Get-Content -LiteralPath $errLog -Tail 15 | Write-Host
            throw "The web server did not start. See $errLog"
        }
        Write-Host "Started at $url (PID $($owners.Id -join ', '))"
    }
    if (-not $NoBrowser) { Start-Process $url }
}

function Stop-Web {
    $owners = @(Get-PortOwner)
    Assert-NotForeign $owners
    if (-not $owners.Count) { Write-Host "Not running on port $Port"; return }
    foreach ($o in $owners) { Stop-Process -Id $o.Id -Force }

    $deadline = (Get-Date).AddSeconds(10)
    while (@(Get-PortOwner).Count) {
        if ((Get-Date) -gt $deadline) { throw "Port $Port is still in use after 10 seconds." }
        Start-Sleep -Milliseconds 200
    }
    Write-Host "Stopped (port $Port)"
}

function Show-Status {
    $owners = @(Get-PortOwner)
    Assert-NotForeign $owners
    if ($owners.Count) { Write-Host "Running at $url (PID $($owners.Id -join ', '))" }
    else { Write-Host "Not running on port $Port" }
}

try {
    switch ($Action) {
        'start' { Start-Web }
        'stop' { Stop-Web }
        'restart' { Stop-Web; Start-Web }
        'status' { Show-Status }
    }
}
catch {
    Write-Host $_.Exception.Message -ForegroundColor Red
    exit 1
}
