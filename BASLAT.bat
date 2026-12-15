@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
title J.A.R.V.I.S - Emir

powershell.exe -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%~dp0BASLAT.ps1"
set "EXIT_CODE=%ERRORLEVEL%"

if not "%EXIT_CODE%"=="0" (
    echo.
    echo JARVIS baslatilamadi. Hata kodu: %EXIT_CODE%
    echo Ayrintili kayit: %%LOCALAPPDATA%%\JARVIS\logs\launcher.log
    echo Bu pencereyi kapatmadan yukaridaki mesaji kontrol edin.
    pause
)
endlocal & exit /b %EXIT_CODE%
