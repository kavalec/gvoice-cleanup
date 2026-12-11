<#
.SYNOPSIS
  Creates (or updates) a Windows Task Scheduler job that runs gvoice-cleanup
  once a month.

.EXAMPLE
  .\scripts\register_task.ps1
  Monthly on the 1st at 3:00 AM, using .\gvoice-cleanup.toml

.EXAMPLE
  .\scripts\register_task.ps1 -DayOfMonth 15 -Time "02:30" -DryRun
  Monthly on the 15th at 2:30 AM, counting only (nothing deleted)

.NOTES
  The job runs only while you are signed in to Windows, because Chrome needs
  your desktop to open its window on. If the computer is off or asleep at
  that time, it runs the next time you are signed in.
  To remove it:  Unregister-ScheduledTask -TaskName gvoice-cleanup
#>
param(
    [string]$TaskName = "gvoice-cleanup",
    [ValidateRange(1, 28)][int]$DayOfMonth = 1,
    [ValidatePattern('^\d{2}:\d{2}$')][string]$Time = "03:00",
    [string]$Config = "",
    [switch]$DryRun
)
$ErrorActionPreference = "Stop"

$repo = Split-Path -Parent $PSScriptRoot
$wrapper = Join-Path $PSScriptRoot "run_scheduled.cmd"
$exe = Join-Path $repo ".venv\Scripts\gvoice-cleanup.exe"
if (-not (Test-Path $exe)) {
    throw "Couldn't find $exe. Follow the install steps in the README first."
}
if (-not $Config) { $Config = Join-Path $repo "gvoice-cleanup.toml" }
if (-not (Test-Path $Config)) {
    throw "Settings file $Config not found. Run 'gvoice-cleanup init' first."
}
$Config = (Resolve-Path $Config).Path

$arguments = "--config `"$Config`""
if ($DryRun) { $arguments += " --dry-run" }

# The Task Scheduler COM API is used because New-ScheduledTaskTrigger has no
# monthly option.
$service = New-Object -ComObject "Schedule.Service"
$service.Connect()
$folder = $service.GetFolder("\")
$task = $service.NewTask(0)
$task.RegistrationInfo.Description = "Deletes old Google Voice items (gvoice-cleanup)."
$task.Settings.StartWhenAvailable = $true          # catch up after a missed run
$task.Settings.DisallowStartIfOnBatteries = $false
$task.Settings.StopIfGoingOnBatteries = $false
$task.Settings.ExecutionTimeLimit = "PT12H"        # a first big cleanup can take hours
$task.Principal.LogonType = 3                      # run as you, on your desktop

$trigger = $task.Triggers.Create(4)                # 4 = monthly
$trigger.DaysOfMonth = [int](1 -shl ($DayOfMonth - 1))
$trigger.MonthsOfYear = 0xFFF                      # every month
$start = (Get-Date).Date.Add([TimeSpan]::Parse($Time))
$trigger.StartBoundary = $start.ToString("yyyy-MM-dd'T'HH:mm:ss")

$action = $task.Actions.Create(0)                  # 0 = run a program
$action.Path = $wrapper
$action.Arguments = $arguments
$action.WorkingDirectory = $repo

$folder.RegisterTaskDefinition($TaskName, $task, 6, $null, $null, 3) | Out-Null

$what = if ($DryRun) { "count (dry run)" } else { "delete" }
Write-Host "Scheduled '$TaskName': on day $DayOfMonth of every month at $Time it will $what old items."
Write-Host "Settings: $Config"
Write-Host "Output:   $(Join-Path $repo 'logs\scheduled.txt')"
Write-Host "Try it now:  Start-ScheduledTask -TaskName $TaskName"
