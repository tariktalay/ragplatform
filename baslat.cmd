@echo off
rem Windows'ta kurar ve başlatır: çift tıkla. Asıl iş baslat.ps1 içindedir.
chcp 65001 >nul
if not exist "%~dp0baslat.ps1" (
  echo Önce ZIP dosyasını bir klasöre çıkar, sonra o klasördeki baslat.cmd dosyasını aç.
  pause
  exit /b 1
)
powershell -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%~dp0baslat.ps1" %*
set code=%errorlevel%
echo.
if not defined CI pause
exit /b %code%
