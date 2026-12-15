$ErrorActionPreference = "Stop"
$Source = Split-Path -Parent $MyInvocation.MyCommand.Path
$InstallRoot = Join-Path $env:LOCALAPPDATA "JARVIS-App"
$ProfileRoot = Join-Path $env:LOCALAPPDATA "JARVIS"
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

# Migrate data from a DEBUG=true source checkout only when the installed
# profile does not already contain that data. Never overwrite newer profile
# files: this makes reinstall/update safe while preventing an empty install
# from appearing to erase the old conversations and memory.
$profileItems = @("config", "memory", "databases", "tasks", "plugins", "logs")
foreach ($name in $profileItems) {
    $oldPath = Join-Path $Source $name
    $newPath = Join-Path $ProfileRoot $name
    if ((Test-Path $oldPath) -and -not (Test-Path $newPath)) {
        New-Item -ItemType Directory -Force -Path $ProfileRoot | Out-Null
        Copy-Item -LiteralPath $oldPath -Destination $newPath -Recurse -Force
        Write-Host "Eski profil tasindi: $name" -ForegroundColor Yellow
    }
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

# Start the outer watchdog for the current Windows user at every logon. The
# watchdog supervises the launcher, and the launcher supervises the app.
$taskName = "JARVIS - Emir - Auto Start"
$ps = (Get-Command powershell.exe).Source
$watchdog = Join-Path $InstallRoot "WATCHDOG.ps1"
if (-not (Test-Path $watchdog)) { throw "Kurulumdan sonra WATCHDOG.ps1 bulunamadi." }
$action = New-ScheduledTaskAction -Execute $ps -Argument "-NoLogo -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$watchdog`""
$trigger = New-ScheduledTaskTrigger -AtLogOn -User "$env:USERDOMAIN\$env:USERNAME"
$settings = New-ScheduledTaskSettingsSet -RestartCount 999 -RestartInterval (New-TimeSpan -Minutes 1) -ExecutionTimeLimit ([TimeSpan]::Zero) -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
Register-ScheduledTask -TaskName $taskName -Action $action -Trigger $trigger -Settings $settings -Force | Out-Null
Start-ScheduledTask -TaskName $taskName

Write-Host "Otomatik baslatma ve iki katmanli watchdog kaydedildi: $taskName" -ForegroundColor Green
Write-Host "JARVIS kapanirsa launcher, launcher kapanirsa Windows gorevi yeniden baslatacak." -ForegroundColor Green
Write-Host "Ilk kurulum ve paketler simdi hazirlaniyor..." -ForegroundColor Cyan
