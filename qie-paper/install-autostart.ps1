# Start the read-only QIE dashboard and research supervisor at user logon.
$ErrorActionPreference = "Stop"
$Root = (Resolve-Path -LiteralPath (Split-Path -Parent $PSScriptRoot)).Path
$Python = Join-Path $env:LOCALAPPDATA "QIE\.venv\Scripts\python.exe"
$TaskName = "QIE Research Dashboard"
$UserId = [System.Security.Principal.WindowsIdentity]::GetCurrent().Name
$Arguments = "qie-paper/operator_cli.py dashboard --port 48765"

if (-not (Test-Path -LiteralPath $Python)) {
    throw "QIE Python environment is missing"
}
$existing = Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
if ($existing) {
    $action = @($existing.Actions)[0]
    if ($action.Execute -ne $Python -or $action.WorkingDirectory -ne $Root -or
        $action.Arguments -ne $Arguments -or
        $existing.Principal.UserId -notin @($UserId, $env:USERNAME)) {
        throw "A task named $TaskName already exists with different execution settings"
    }
}

$action = New-ScheduledTaskAction -Execute $Python `
    -Argument $Arguments -WorkingDirectory $Root
$trigger = New-ScheduledTaskTrigger -AtLogOn -User $UserId
$principal = New-ScheduledTaskPrincipal -UserId $UserId -LogonType Interactive -RunLevel Limited
$settings = New-ScheduledTaskSettingsSet -ExecutionTimeLimit (New-TimeSpan -Seconds 0) `
    -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 2) `
    -MultipleInstances IgnoreNew -StartWhenAvailable
Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger $trigger `
    -Principal $principal -Settings $settings -Force | Out-Null
Write-Host "$TaskName registered for $UserId at logon (GET/WebSocket research only)."
