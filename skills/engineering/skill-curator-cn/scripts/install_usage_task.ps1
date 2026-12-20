# Register a visible, per-user Task Scheduler entry. No service or elevation required.
[CmdletBinding()]
param(
    [switch]$Remove,
    [ValidateRange(1, 1440)][int]$Minutes = 5,
    [string]$Python = ''
)
$ErrorActionPreference = 'Stop'
$taskName = 'Personal-Skill-Usage-Sync'
$marker = 'skill-curator-cn | local usage'
$old = Get-ScheduledTask -TaskName $taskName -TaskPath '\' -ErrorAction SilentlyContinue
if ($old -and -not $old.Description.StartsWith($marker)) {
    throw 'An unrelated Task Scheduler entry already uses this name.'
}
if ($Remove) {
    if ($old) { Unregister-ScheduledTask -TaskName $taskName -TaskPath '\' -Confirm:$false }
    return
}
$script = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot 'skill_usage_stats.py')).Path
if (-not $Python) { $Python = (Get-Command python.exe -CommandType Application | Select-Object -First 1).Source }
$version = & $Python -B -c "import sys;print(int(sys.version_info >= (3, 10)))"
if ($LASTEXITCODE -ne 0 -or $version -ne '1') { throw 'Python 3.10+ is required.' }
$pythonw = Join-Path (Split-Path -Parent $Python) 'pythonw.exe'
if (-not (Test-Path -LiteralPath $pythonw -PathType Leaf)) { throw 'pythonw.exe is missing next to python.exe.' }
$action = New-ScheduledTaskAction -Execute $pythonw -Argument ('-B -X utf8 "' + $script + '" sync') -WorkingDirectory $env:USERPROFILE
$repeat = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes($Minutes) -RepetitionInterval (New-TimeSpan -Minutes $Minutes)
$user = [System.Security.Principal.WindowsIdentity]::GetCurrent().Name
$principal = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Limited
$settings = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Minutes 10)
Register-ScheduledTask -TaskName $taskName -TaskPath '\' -Description "$marker | refresh local metadata and dashboard every $Minutes minutes while signed in" -Action $action -Principal $principal -Trigger $repeat -Settings $settings -Force | Out-Null
Start-ScheduledTask -TaskName $taskName -TaskPath '\'
Get-ScheduledTask -TaskName $taskName -TaskPath '\' | Select-Object TaskName,State,Description
