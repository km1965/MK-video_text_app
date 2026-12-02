# Build de l'exécutable Windows — VideoText Studio Pro (MK Engineering)
# Usage :  powershell -ExecutionPolicy Bypass -File .\build_exe.ps1
#
# Prérequis : .venv créé et alimenté par requirements.txt, PyInstaller installé
# (.\.venv\Scripts\python.exe -m pip install pyinstaller).

$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

$python = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $python)) {
    throw "Environnement introuvable : $python. Créez-le avec : py -3.13 -m venv .venv"
}

Write-Host "== 1/3 · Régénération de l'icône MK Engineering ==" -ForegroundColor Cyan
& $python "generer_icone.py"

Write-Host "== 2/3 · Tests complets ==" -ForegroundColor Cyan
& $python "test_video_text_pro2.py"
if ($LASTEXITCODE -ne 0) {
    throw "Les tests ont échoué : build annulé."
}

Write-Host "== 3/3 · PyInstaller (onefile, fenêtre Windows) ==" -ForegroundColor Cyan
& $python -m PyInstaller `
    --noconfirm --clean --onefile --windowed `
    --name "VideoTextStudioPro" `
    --icon "icon.ico" `
    --version-file "version_info.txt" `
    --add-data "icon.ico;." `
    --collect-all customtkinter `
    --collect-all imageio_ffmpeg `
    --collect-all proglog `
    --collect-submodules moviepy `
    --collect-data moviepy `
    --hidden-import "PIL._tkinter_finder" `
    "video_text_pro2.py"
if ($LASTEXITCODE -ne 0) {
    throw "PyInstaller a échoué."
}

$exe = Join-Path $PSScriptRoot "dist\VideoTextStudioPro.exe"
if (-not (Test-Path $exe)) {
    throw "Exécutable introuvable après build : $exe"
}
$taille = [math]::Round((Get-Item $exe).Length / 1MB, 1)
Write-Host "`nOK · $exe ($taille Mo)" -ForegroundColor Green
