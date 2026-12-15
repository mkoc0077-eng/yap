$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $Root
$Venv = Join-Path $Root ".venv"
$VenvPython = Join-Path $Venv "Scripts\python.exe"
$DataRoot = if ($env:JARVIS_DATA_DIR) { $env:JARVIS_DATA_DIR } else { Join-Path $env:LOCALAPPDATA "JARVIS" }
$LogDir = Join-Path $DataRoot "logs"
$LogFile = Join-Path $LogDir "launcher.log"
New-Item -ItemType Directory -Force -Path $LogDir | Out-Null

function Write-Step([string]$Message) {
    $line = "[{0}] [JARVIS] {1}" -f (Get-Date -Format "yyyy-MM-dd HH:mm:ss"), $Message
    Write-Host "`n$line" -ForegroundColor Cyan
    Add-Content -LiteralPath $LogFile -Value $line -Encoding UTF8
}

function Find-Python {
    $candidates = @(
        @{ Command = "py"; Args = @("-3.14") },
        @{ Command = "py"; Args = @("-3.13") },
        @{ Command = "py"; Args = @("-3.12") },
        @{ Command = "python"; Args = @() }
    )
    foreach ($candidate in $candidates) {
        try {
            $version = & $candidate.Command @($candidate.Args) --version 2>$null
            if ($LASTEXITCODE -eq 0 -and $version -match "Python 3\.(12|13|14)") {
                return @{ Command = $candidate.Command; Args = $candidate.Args }
            }
        } catch { }
    }
    throw "Python 3.12, 3.13 veya 3.14 bulunamadi. Python'u python.org adresinden kurup tekrar deneyin."
}

try {
    Write-Step "Baslatma istegi alindi. Log: $LogFile"
    if (-not (Test-Path $VenvPython)) {
        Write-Step "Ilk kurulum: Python sanal ortami olusturuluyor."
        $Python = Find-Python
        & $Python.Command @($Python.Args) -m venv $Venv
        if ($LASTEXITCODE -ne 0) { throw "Sanal Python ortami olusturulamadi." }
    }
    if (-not (Test-Path $VenvPython)) { throw ".venv icinde Python bulunamadi: $VenvPython" }

    Write-Step "Python paketleri kontrol ediliyor."
    & $VenvPython -m pip install --upgrade pip *>> $LogFile
    if ($LASTEXITCODE -ne 0) { throw "pip guncellenemedi. Ayrintilar launcher.log dosyasinda." }
    & $VenvPython -m pip install -r (Join-Path $Root "requirements.txt") *>> $LogFile
    if ($LASTEXITCODE -ne 0) { throw "Python paketleri kurulamadi. Ayrintilar launcher.log dosyasinda." }

    Write-Step "Istege bagli tarayici motorlari kontrol ediliyor."
    & $VenvPython -m playwright install chromium firefox *>> $LogFile
    if ($LASTEXITCODE -ne 0) { Write-Warning "Playwright kurulamadi; JARVIS yine de acilacak." }

    $stopFile = Join-Path $Root "STOP_JARVIS.txt"
    $env:PYTHONUNBUFFERED = "1"
    Write-Step "JARVIS watchdog ile aciliyor. Windows acik kaldigi surece yeniden baslatilir."
    while (-not (Test-Path $stopFile)) {
        & $VenvPython (Join-Path $Root "main.py") 2>&1 | Tee-Object -FilePath $LogFile -Append
        $AppCode = $LASTEXITCODE
        if (Test-Path $stopFile) { break }
        Write-Step "JARVIS kapandi (cikis kodu: $AppCode). 5 saniye icinde yeniden baslatilacak."
        Start-Sleep -Seconds 5
    }

    if (Test-Path $stopFile) {
        Remove-Item -LiteralPath $stopFile -Force -ErrorAction SilentlyContinue
        Write-Step "Durdurma dosyasi bulundu; watchdog normal olarak durduruldu."
    }
} catch {
    $detail = "[{0}] [JARVIS-ERROR] {1}`n{2}" -f (Get-Date -Format "yyyy-MM-dd HH:mm:ss"), $_.Exception.Message, $_.ScriptStackTrace
    Add-Content -LiteralPath $LogFile -Value $detail -Encoding UTF8
    Write-Host "`nJARVIS baslatilamadi veya beklenmedik sekilde kapandi." -ForegroundColor Red
    Write-Host $_.Exception.Message -ForegroundColor Red
    Write-Host "Ayrintili log: $LogFile" -ForegroundColor Yellow
    exit 1
}
