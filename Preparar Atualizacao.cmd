@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo Prepare o ambiente conforme o README antes de continuar.
    pause
    exit /b 1
)
".venv\Scripts\python.exe" -m pip install -r requirements-build.txt
if errorlevel 1 goto failed
if not exist "build\tools\inno7\ISCC.exe" (
    powershell.exe -NoProfile -File tools\bootstrap_inno.ps1
    if errorlevel 1 goto failed
)
".venv\Scripts\python.exe" -X utf8 tools\prepare_update.py
if errorlevel 1 goto failed
echo Arquivos preparados em dist\release. Nada foi publicado.
pause
exit /b 0
:failed
echo A preparacao falhou. Nenhuma publicacao foi realizada.
pause
exit /b 1
