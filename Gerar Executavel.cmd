@echo off
setlocal
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" goto install_dependencies

py -3 -c "import struct,sys; assert sys.version_info >= (3,11) and struct.calcsize('P') == 8" >nul 2>&1
if not errorlevel 1 (
    py -3 -m venv .venv
    if errorlevel 1 goto build_error
    goto install_dependencies
)
python -c "import struct,sys; assert sys.version_info >= (3,11) and struct.calcsize('P') == 8" >nul 2>&1
if not errorlevel 1 (
    python -m venv .venv
    if errorlevel 1 goto build_error
    goto install_dependencies
)
for /d %%D in ("%LOCALAPPDATA%\Programs\Python\Python3*") do (
    if exist "%%~fD\python.exe" (
        "%%~fD\python.exe" -c "import struct,sys; assert sys.version_info >= (3,11) and struct.calcsize('P') == 8" >nul 2>&1
        if not errorlevel 1 (
            "%%~fD\python.exe" -m venv .venv
            if errorlevel 1 goto build_error
            goto install_dependencies
        )
    )
)
echo Instale Python 3.11 ou superior, de 64 bits, e tente novamente.
pause
exit /b 1

:install_dependencies
echo Preparando as ferramentas de geracao...
".venv\Scripts\python.exe" -m pip install -r requirements-build.txt
if errorlevel 1 goto build_error
".venv\Scripts\python.exe" -m unittest discover -s tests -q
if errorlevel 1 goto build_error
if not exist "build\tools\inno7\ISCC.exe" (
    powershell.exe -NoProfile -File tools\bootstrap_inno.ps1
    if errorlevel 1 goto build_error
)
".venv\Scripts\python.exe" tools\build_installer.py
if errorlevel 1 goto build_error
echo.
echo Concluido: dist\release\A2Checklist-Setup.exe
pause
exit /b 0

:build_error
echo Nao foi possivel gerar o executavel. Confira a mensagem acima.
pause
exit /b 1
