$ErrorActionPreference = "Continue"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $Root

$DataRoot = if ($env:JARVIS_DATA_DIR) { $env:JARVIS_DATA_DIR } else { Join-Path $env:LOCALAPPDATA "JARVIS" }
$LogDir = Join-Path $DataRoot "logs"
$LogFile = Join-Path $LogDir "watchdog.log"
$StopFile = Join-Path $Root "STOP_JARVIS.txt"
$Launcher = Join-Path $Root "BASLAT.ps1"
New-Item -ItemType Directory -Force -Path $LogDir | Out-Null

function Write-WatchdogLog([string]$Message) {
    $line = "[{0}] [JARVIS-WATCHDOG] {1}" -f (Get-Date -Format "yyyy-MM-dd HH:mm:ss"), $Message
    try { Add-Content -LiteralPath $LogFile -Value $line -Encoding UTF8 } catch { }
    Write-Host $line
}

Write-WatchdogLog "Dis watchdog basladi. Launcher: $Launcher"

while (-not (Test-Path $StopFile)) {
    if (-not (Test-Path $Launcher)) {
        Write-WatchdogLog "BASLAT.ps1 bulunamadi; 30 saniye sonra tekrar denenecek."
        Start-Sleep -Seconds 30
        continue
    }

    try {
        # BASLAT.ps1 kendi icinde uygulamayi izler. Bu ikinci katman,
        # PowerShell launcher'in kendisi kapanirsa onu da yeniden baslatir.
        Write-WatchdogLog "Launcher baslatiliyor."
        $launcherProcess = Start-Process -FilePath "powershell.exe" `
            -ArgumentList @("-NoLogo", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", $Launcher) `
            -WorkingDirectory $Root -PassThru -Wait
        $exitCode = $launcherProcess.ExitCode
        if (Test-Path $StopFile) { break }
        Write-WatchdogLog "Launcher kapandi (cikis kodu: $exitCode); 5 saniye sonra yeniden baslatilacak."
    }
    catch {
        Write-WatchdogLog "Launcher izlenemedi: $($_.Exception.Message)"
    }

    if (-not (Test-Path $StopFile)) {
        Start-Sleep -Seconds 5
    }
}

if (Test-Path $StopFile) {
    Remove-Item -LiteralPath $StopFile -Force -ErrorAction SilentlyContinue
    Write-WatchdogLog "STOP_JARVIS.txt bulundu; watchdog kontrollu olarak durdu."
} else {
    Write-WatchdogLog "Watchdog durdu."
}
