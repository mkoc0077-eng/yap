@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
title J.A.R.V.I.S - Kurulum
powershell.exe -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%~dp0KURULUM.ps1"
set "EXIT_CODE=%ERRORLEVEL%"
if not "%EXIT_CODE%"=="0" (
    echo.
    echo Kurulum tamamlanamadi. Hata kodu: %EXIT_CODE%
    pause
)
endlocal & exit /b %EXIT_CODE%
