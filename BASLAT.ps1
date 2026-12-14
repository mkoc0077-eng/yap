$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $Root
$Venv = Join-Path $Root ".venv"
$VenvPython = Join-Path $Venv "Scripts\python.exe"

function Write-Step([string]$Message) {
    Write-Host "`n[JARVIS] $Message" -ForegroundColor Cyan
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

Write-Host "J.A.R.V.I.S baslatiliyor..." -ForegroundColor Green

if (-not (Test-Path $VenvPython)) {
    Write-Step "Ilk kurulum: Python sanal ortami olusturuluyor."
    $Python = Find-Python
    & $Python.Command @($Python.Args) -m venv $Venv
    if ($LASTEXITCODE -ne 0) { throw "Sanal Python ortami olusturulamadi." }
}

if (-not (Test-Path $VenvPython)) {
    throw ".venv icinde Python bulunamadi: $VenvPython"
}

Write-Step "Paketler kontrol ediliyor/guncelleniyor. Ilk kurulum uzun surebilir."
& $VenvPython -m pip install --upgrade pip
if ($LASTEXITCODE -ne 0) { throw "pip guncellenemedi." }
& $VenvPython -m pip install -r (Join-Path $Root "requirements.txt")
if ($LASTEXITCODE -ne 0) { throw "Python paketleri kurulamadı. Internet baglantisini ve Python surumunu kontrol edin." }

# Browser automation is optional. A failure here must not prevent the desktop app.
Write-Step "Istege bagli tarayici motorlari kontrol ediliyor."
& $VenvPython -m playwright install chromium firefox
if ($LASTEXITCODE -ne 0) {
    Write-Warning "Playwright tarayicilari kurulamadi; JARVIS yine de acilacak."
}

Write-Step "JARVIS aciliyor. Bu pencereyi kapatmayin."
& $VenvPython (Join-Path $Root "main.py")
$AppCode = $LASTEXITCODE

if ($AppCode -ne 0) {
    throw "JARVIS kapandi veya hata verdi. Kod: $AppCode"
}
