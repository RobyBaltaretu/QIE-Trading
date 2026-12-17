# Stop only the QIE dashboard process recorded by its local port.
$ErrorActionPreference = "Stop"
$Port = if ($env:QIE_PORT) { [int]$env:QIE_PORT } else { 48765 }
$connections = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue
if (-not $connections) { Write-Host "QIE is not running on port $Port"; exit 0 }
foreach ($connection in $connections) {
    $process = Get-Process -Id $connection.OwningProcess -ErrorAction SilentlyContinue
    if (-not $process) { continue }
    if ($process.ProcessName -notmatch "python") {
        throw "Port $Port is owned by $($process.ProcessName), not stopping it"
    }
    Stop-Process -Id $process.Id -Force
    Write-Host "stopped QIE dashboard PID $($process.Id) on port $Port"
}
