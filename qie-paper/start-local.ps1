# Start QIE's loopback dashboard. A QIE-owned remote hostname must be set in
# QIE_PANEL_HOST; the separate tunnel and Cloudflare Access are external controls.
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$Python = Join-Path $env:LOCALAPPDATA "QIE\.venv\Scripts\python.exe"
$Port = if ($env:QIE_PORT) { [int]$env:QIE_PORT } else { 48765 }

if (-not (Test-Path -LiteralPath $Python)) {
    throw "QIE Python environment not found at $Python"
}
$existing = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue
if ($existing) {
    throw "Port $Port is already in use; refusing to replace an unknown process"
}
$logDir = Join-Path $env:LOCALAPPDATA "QIE\runtime"
New-Item -ItemType Directory -Force -Path $logDir | Out-Null
$stdout = Join-Path $logDir "dashboard.stdout.log"
$stderr = Join-Path $logDir "dashboard.stderr.log"
$args = @("qie-paper/operator_cli.py", "dashboard", "--port", "$Port")
$operatorToken = (& $Python (Join-Path $PSScriptRoot "operator_cli.py") "operator-access-show").Trim()
if (-not $operatorToken) { throw "QIE operator token is unavailable" }
$basic = [Convert]::ToBase64String([Text.Encoding]::ASCII.GetBytes("qie:$operatorToken"))
$proc = Start-Process -FilePath $Python -ArgumentList $args -WorkingDirectory $Root `
    -RedirectStandardOutput $stdout -RedirectStandardError $stderr -WindowStyle Hidden -PassThru
Start-Sleep -Milliseconds 800
try {
    $health = Invoke-WebRequest -Uri "http://127.0.0.1:$Port/api/status" -UseBasicParsing -TimeoutSec 5 `
        -Headers @{ Authorization = "Basic $basic" }
    if ($health.StatusCode -ne 200) { throw "dashboard returned HTTP $($health.StatusCode)" }
} catch {
    Stop-Process -Id $proc.Id -Force -ErrorAction SilentlyContinue
    throw "QIE dashboard failed local health check: $($_.Exception.Message)"
}
Write-Host "QIE dashboard running on http://127.0.0.1:$Port (PID $($proc.Id))"
Write-Host "QIE panel Host allowlist: localhost, 127.0.0.1, and QIE_PANEL_HOST if set"
