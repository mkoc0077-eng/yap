$ErrorActionPreference = "Stop"
$Source = Split-Path -Parent $MyInvocation.MyCommand.Path
$InstallRoot = Join-Path $env:LOCALAPPDATA "JARVIS-App"
$Desktop = [Environment]::GetFolderPath("Desktop")
$ShortcutPath = Join-Path $Desktop "JARVIS.lnk"

Write-Host "J.A.R.V.I.S kalici kurulumu basliyor..." -ForegroundColor Cyan
New-Item -ItemType Directory -Force -Path $InstallRoot | Out-Null

$excluded = @(".git", ".venv", ".pytest_cache", "__pycache__", "*.pyc")
Get-ChildItem -LiteralPath $Source -Force | Where-Object {
    $name = $_.Name
    -not ($excluded -contains $name) -and -not ($name -like "*.pyc")
} | ForEach-Object {
    Copy-Item -LiteralPath $_.FullName -Destination $InstallRoot -Recurse -Force
}

# Source mode with DEBUG=false keeps memory, credentials, conversations and logs
# in %LOCALAPPDATA%\JARVIS, separate from replaceable application files.
Set-Content -LiteralPath (Join-Path $InstallRoot ".env") -Value "DEBUG=false" -Encoding UTF8

$launcher = Join-Path $InstallRoot "BASLAT.bat"
if (-not (Test-Path $launcher)) { throw "Kurulumdan sonra BASLAT.bat bulunamadi." }

$shell = New-Object -ComObject WScript.Shell
$link = $shell.CreateShortcut($ShortcutPath)
$link.TargetPath = $launcher
$link.WorkingDirectory = $InstallRoot
$link.Description = "J.A.R.V.I.S - Emir'in bilgisayar asistani"
$link.IconLocation = "$env:SystemRoot\System32\SHELL32.dll,1"
$link.Save()

Write-Host "Dosyalar kuruldu: $InstallRoot" -ForegroundColor Green
Write-Host "Masaustu kisayolu olusturuldu: $ShortcutPath" -ForegroundColor Green

# Start JARVIS for the current Windows user at every logon. The launcher itself
# contains the watchdog, so a process crash is restarted while Windows is on.
$taskName = "JARVIS - Emir - Auto Start"
$ps = (Get-Command powershell.exe).Source
$action = New-ScheduledTaskAction -Execute $ps -Argument "-NoLogo -NoProfile -ExecutionPolicy Bypass -WindowStyle Minimized -File `"$(Join-Path $InstallRoot 'BASLAT.ps1')`""
$trigger = New-ScheduledTaskTrigger -AtLogOn -User "$env:USERDOMAIN\$env:USERNAME"
$settings = New-ScheduledTaskSettingsSet -RestartCount 999 -RestartInterval (New-TimeSpan -Minutes 1) -ExecutionTimeLimit ([TimeSpan]::Zero) -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
Register-ScheduledTask -TaskName $taskName -Action $action -Trigger $trigger -Settings $settings -Force | Out-Null
Start-ScheduledTask -TaskName $taskName

Write-Host "Otomatik baslatma gorevi kaydedildi: $taskName" -ForegroundColor Green
Write-Host "JARVIS Windows acildiginda otomatik baslayacak ve kapanirsa yeniden acilacak." -ForegroundColor Green
Write-Host "Ilk kurulum ve paketler simdi hazirlaniyor..." -ForegroundColor Cyan
