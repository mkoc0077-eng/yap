@echo off
chcp 65001 >nul
title JARVIS - Gemini baglanti teshisi
set "ROOT=%~dp0"
set "APP=%ROOT%sistem"
set "PY=%APP%\.venv\Scripts\python.exe"
if not exist "%PY%" (
  echo JARVIS kurulumu bulunamadi. Once BASLAT.bat dosyasini bir kez calistir.
  pause
  exit /b 1
)
cd /d "%APP%"
"%PY%" main.py --selftest
if exist "%APP%\jarvis_tani.log" (
  copy /Y "%APP%\jarvis_tani.log" "%USERPROFILE%\Desktop\JARVIS_GEMINI_TESHIS.txt" >nul
  echo.
  echo Rapor masaustune yazildi: JARVIS_GEMINI_TESHIS.txt
  start "" notepad "%USERPROFILE%\Desktop\JARVIS_GEMINI_TESHIS.txt"
)
pause
