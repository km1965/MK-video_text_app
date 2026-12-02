@echo off
cd /d "%~dp0"
if exist "dist\VideoTextStudioPro.exe" (
    start "" "dist\VideoTextStudioPro.exe"
    exit /b 0
)
echo Executable introuvable : dist\VideoTextStudioPro.exe
echo Construisez-le avec : powershell -ExecutionPolicy Bypass -File .\build_exe.ps1
pause
