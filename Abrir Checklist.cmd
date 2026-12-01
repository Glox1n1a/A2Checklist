@echo off
setlocal
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" goto check_dependencies

echo Preparando o ambiente do Checklist...
py -3 -c "import sys; assert sys.version_info >= (3, 11)" >nul 2>&1
if not errorlevel 1 (
    py -3 -m venv .venv
    if errorlevel 1 goto setup_error
    goto check_dependencies
)
python -c "import sys; assert sys.version_info >= (3, 11)" >nul 2>&1
if not errorlevel 1 (
    python -m venv .venv
    if errorlevel 1 goto setup_error
    goto check_dependencies
)
for /d %%D in ("%LOCALAPPDATA%\Programs\Python\Python3*") do (
    if exist "%%~fD\python.exe" (
        "%%~fD\python.exe" -c "import sys; assert sys.version_info >= (3, 11)" >nul 2>&1
        if not errorlevel 1 (
            "%%~fD\python.exe" -m venv .venv
            if errorlevel 1 goto setup_error
            goto check_dependencies
        )
    )
)
echo Instale Python 3.11 ou superior: https://www.python.org/downloads/windows/
echo Depois, abra este arquivo novamente.
pause
exit /b 1

:check_dependencies
".venv\Scripts\python.exe" -c "import PySide6.QtWidgets, PySide6.QtSvg, tzdata; from zoneinfo import ZoneInfo; ZoneInfo('America/Sao_Paulo')" >nul 2>&1
if not errorlevel 1 goto launch
echo Instalando dependencias. Esta preparacao precisa de internet uma unica vez.
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto setup_error

:launch
start "" "%~dp0.venv\Scripts\pythonw.exe" "%~dp0run.py" %*
exit /b 0

:setup_error
echo Nao foi possivel preparar o ambiente. Confira a mensagem acima.
pause
exit /b 1
