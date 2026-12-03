<#
.SYNOPSIS
    Starts a Cloudflare quick tunnel for the TrendPilot app on http://127.0.0.1:8080
    and prints the public HTTPS URL.
#>
[CmdletBinding()]
param(
    [string]$LocalUrl = "http://127.0.0.1:8080",
    # "http2" is required on networks that block outbound QUIC/UDP 7844.
    [string]$Protocol = "http2",
    [int]$TimeoutSeconds = 60
)

$ErrorActionPreference = "Stop"
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$exe = Join-Path $here "cloudflared.exe"
$log = Join-Path $here "tunnel.log"

if (-not (Test-Path $exe)) {
    throw "cloudflared.exe not found at $exe. Download it first: https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-windows-amd64.exe"
}

# 1. Kill any old cloudflared process.
Get-Process -Name "cloudflared" -ErrorAction SilentlyContinue | ForEach-Object {
    Write-Host "Stopping old cloudflared (PID $($_.Id))..."
    Stop-Process -Id $_.Id -Force -ErrorAction SilentlyContinue
}
Start-Sleep -Seconds 2

# 2. Clear the log and start the tunnel in the background.
if (Test-Path $log) { Remove-Item $log -Force }
Write-Host "Starting cloudflared tunnel -> $LocalUrl"
$proc = Start-Process -FilePath $exe `
    -ArgumentList @("tunnel", "--no-autoupdate", "--protocol", $Protocol, "--url", $LocalUrl) `
    -WorkingDirectory $here `
    -RedirectStandardOutput $log `
    -RedirectStandardError "$log.err" `
    -PassThru -WindowStyle Hidden

# 3. Wait for the public URL to appear in the log.
$deadline = (Get-Date).AddSeconds($TimeoutSeconds)
$url = $null
while ((Get-Date) -lt $deadline) {
    Start-Sleep -Seconds 2
    $text = ""
    foreach ($f in @($log, "$log.err")) {
        if (Test-Path $f) { $text += (Get-Content -Path $f -Raw -ErrorAction SilentlyContinue) }
    }
    $m = [regex]::Match($text, 'https://[a-z0-9-]+\.trycloudflare\.com')
    if ($m.Success) { $url = $m.Value; break }
    if ($proc.HasExited) { throw "cloudflared exited early (code $($proc.ExitCode)). See $log and $log.err" }
}

if (-not $url) {
    throw "Timed out after ${TimeoutSeconds}s waiting for a trycloudflare.com URL. See $log and $log.err"
}

Write-Host ""
Write-Host "Public URL: $url"
Write-Host "Health:     $url/api/health"
Write-Host "Dashboard:  $url/"
Write-Host "PID:        $($proc.Id)   (stop with: Stop-Process -Id $($proc.Id))"
Write-Host "Log:        $log"
$url
